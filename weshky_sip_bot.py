import os
import re
import asyncio
import logging
import sqlite3
import smtplib
import requests
from datetime import datetime
from email.message import EmailMessage
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

# ==========================================
# CONFIGURATION
# ==========================================
BOT_TOKEN = os.getenv("BOT_TOKEN")
OWNER_ID = 6299396633
DB_FILE = os.getenv("DB_FILE", "sportsbook.db")
GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")
EMAIL_PRICE = 1.00
LIVE2SPORT_URL = "https://live2sport.com/api/v1/matches"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
email_sessions = {}

# ==========================================
# CRYPTO WALLETS
# ==========================================
CRYPTO_WALLETS = {
    "BTC": "32oE7hRJDreYWgYzz58KxozCuxJkcbipbu",
    "SOL": "9BbAnicRLpzWfDH9Z2qmD9DLHNKvDLQ5s6PiU69yEWrB",
    "LTC": "LSfUxNRwZBNwcYayqVBLVmSJG3YaJKN1Af",
    "CASHAPP": "https://cash.app/$acegotti20",
}

# ==========================================
# DATABASE
# ==========================================
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            balance REAL DEFAULT 0
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS bets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            game_id TEXT,
            pick TEXT,
            amount REAL,
            odds INTEGER,
            status TEXT DEFAULT 'open',
            created_at TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS email_transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            recipient TEXT,
            subject TEXT,
            amount REAL,
            status TEXT,
            created_at TEXT
        )
    """)
    conn.commit()
    conn.close()

def get_balance(user_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    return float(row[0]) if row else 0.0

def add_balance(user_id, amount):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 0)", (user_id,))
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

def deduct_balance(user_id, amount):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        UPDATE users
        SET balance = balance - ?
        WHERE user_id = ? AND balance >= ?
    """, (amount, user_id, amount))
    success = c.rowcount > 0
    conn.commit()
    conn.close()
    return success

def record_email(user_id, recipient, subject, amount, status):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        INSERT INTO email_transactions
        (user_id, recipient, subject, amount, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (user_id, recipient, subject, amount, status, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def get_user_bets(user_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        SELECT game_id, pick, amount, odds, status
        FROM bets
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT 10
    """, (user_id,))
    rows = c.fetchall()
    conn.close()
    return rows

def place_bet(user_id, game_id, pick, amount, odds):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        INSERT INTO bets
        (user_id, game_id, pick, amount, odds, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (user_id, game_id, pick, amount, odds, datetime.now().isoformat()))
    conn.commit()
    conn.close()

# ==========================================
# SPORTS API
# ==========================================
def american_odds(decimal_odds):
    if not decimal_odds or decimal_odds <= 1:
        return -110
    if decimal_odds >= 2.0:
        return int(round((decimal_odds - 1) * 100))
    return int(round(-100 / (decimal_odds - 1)))

def fetch_live_games(sport="basketball"):
    sport_map = {
        "nfl": "american-football",
        "nba": "basketball",
        "mlb": "baseball",
        "nhl": "hockey",
        "soccer": "soccer",
        "ufc": "mma",
    }
    try:
        api_sport = sport_map.get(sport.lower(), sport)
        params = {"sport": api_sport, "status": "prematch", "limit": 15}
        response = requests.get(LIVE2SPORT_URL, params=params, timeout=15)
        response.raise_for_status()
        data = response.json()
        matches = data.get("matches", []) if isinstance(data, dict) else data

        games = {}
        for i, match in enumerate(matches[:10]):
            home = match.get("home_team") or "Team A"
            away = match.get("away_team") or "Team B"
            if home == "Team A" and away == "Team B":
                continue

            odds = match.get("market_odds") or {}
            odds1 = american_odds(odds.get("home"))
            odds2 = american_odds(odds.get("away"))

            gid = f"{sport}_{i}"
            games[gid] = {
                "sport": sport.upper(),
                "team1": str(home)[:25],
                "team2": str(away)[:25],
                "odds1": odds1,
                "odds2": odds2,
            }
        return games
    except Exception as error:
        logger.error(f"Sports API error: {error}")
        return {}

# ==========================================
# PAYOUT CALCULATOR
# ==========================================
def calc_payout(amount, odds):
    if odds > 0:
        return amount * (odds / 100)
    return amount * (100 / abs(odds))

# ==========================================
# GMAIL SYSTEM
# ==========================================
def send_notification(recipient, subject, body):
    if not GMAIL_ADDRESS or not GMAIL_APP_PASSWORD:
        raise RuntimeError("Gmail is not configured.")
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = GMAIL_ADDRESS
    message["To"] = recipient
    message.set_content(body)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
        server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
        server.send_message(message)

def valid_email(address):
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", address))

async def email_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not GMAIL_ADDRESS or not GMAIL_APP_PASSWORD:
        await update.message.reply_text("Gmail is not configured. Contact the administrator.")
        return
    if len(context.args) < 2:
        await update.message.reply_text("Usage:\n\n/email recipient@gmail.com Subject | Message")
        return
    content = " ".join(context.args)
    if "|" not in content:
        await update.message.reply_text("Separate the subject and message with |")
        return
    header, body = content.split("|", 1)
    parts = header.strip().split(maxsplit=1)
    if len(parts) != 2:
        await update.message.reply_text("Please provide a recipient and subject.")
        return
    recipient, subject = parts
    if not valid_email(recipient):
        await update.message.reply_text("Invalid email address.")
        return
    if not body.strip():
        await update.message.reply_text("The message cannot be empty.")
        return
    if get_balance(uid) < EMAIL_PRICE:
        await update.message.reply_text("Insufficient balance.\n\nA notification costs $1.00.")
        return
    email_sessions[uid] = {
        "recipient": recipient,
        "subject": subject,
        "body": body.strip()
    }
    keyboard = [[
        InlineKeyboardButton("Confirm $1.00", callback_data="email_confirm"),
        InlineKeyboardButton("Cancel", callback_data="email_cancel")
    ]]
    await update.message.reply_text(
        f"EMAIL NOTIFICATION\n\n"
        f"Recipient: {recipient}\n"
        f"Subject: {subject}\n"
        f"Charge: $1.00\n\n"
        f"Confirm that the recipient agreed to receive this notification.\n\n"
        f"Current balance: ${get_balance(uid):.2f}",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def email_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    if uid not in email_sessions:
        await query.message.reply_text("Email request expired.")
        return
    if query.data == "email_cancel":
        email_sessions.pop(uid, None)
        await query.message.reply_text("Email operation cancelled.")
        return
    session = email_sessions[uid]
    if not deduct_balance(uid, EMAIL_PRICE):
        email_sessions.pop(uid, None)
        await query.message.reply_text("Insufficient balance.")
        return
    email_sessions.pop(uid, None)
    try:
        await asyncio.to_thread(
            send_notification,
            session["recipient"],
            session["subject"],
            session["body"]
        )
        record_email(uid, session["recipient"], session["subject"], EMAIL_PRICE, "sent")
        await query.message.reply_text(
            "NOTIFICATION SENT\n\n"
            f"Recipient: {session['recipient']}\n"
            "Charge: $1.00\n"
            f"Remaining balance: ${get_balance(uid):.2f}"
        )
    except Exception as error:
        logger.exception("Gmail delivery failed")
        add_balance(uid, EMAIL_PRICE)
        record_email(uid, session["recipient"], session["subject"], EMAIL_PRICE, "failed_refunded")
        await query.message.reply_text(
            "Email delivery failed.\n"
            "Your $1.00 has been refunded.\n\n"
            f"Error: {str(error)[:300]}"
        )

async def email_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    configured = bool(GMAIL_ADDRESS and GMAIL_APP_PASSWORD)
    await update.message.reply_text(
        "GMAIL STATUS\n\n"
        f"Configured: {'Yes' if configured else 'No'}\n"
        f"Sender: {GMAIL_ADDRESS or 'Not configured'}"
    )

async def stop_email(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    email_sessions.pop(uid, None)
    await update.message.reply_text("Pending email operation cancelled.")

# ==========================================
# START / MENU
# ==========================================
def main_menu_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("NFL", callback_data="sport_nfl"),
         InlineKeyboardButton("NBA", callback_data="sport_nba")],
        [InlineKeyboardButton("MLB", callback_data="sport_mlb"),
         InlineKeyboardButton("NHL", callback_data="sport_nhl")],
        [InlineKeyboardButton("Soccer", callback_data="sport_soccer"),
         InlineKeyboardButton("UFC", callback_data="sport_ufc")],
        [InlineKeyboardButton("Balance", callback_data="balance"),
         InlineKeyboardButton("My Bets", callback_data="mybets")],
        [InlineKeyboardButton("Top
