import os
import re
import asyncio
import logging
import sqlite3
import smtplib
import requests
from datetime import datetime
from email.message import EmailMessage
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes
)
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
# DEFAULT GAMES
# ==========================================
GAMES = {
    "nba1": {
        "sport": "NBA",
        "team1": "Lakers",
        "team2": "Celtics",
        "odds1": -110,
        "odds2": -110
    },
    "nfl1": {
        "sport": "NFL",
        "team1": "Chiefs",
        "team2": "Bills",
        "odds1": -150,
        "odds2": 130
    },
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
    c.execute(
        "SELECT balance FROM users WHERE user_id = ?",
        (user_id,)
    )
    row = c.fetchone()
    conn.close()
    return float(row[0]) if row else 0.0
def add_balance(user_id, amount):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 0)",
        (user_id,)
    )
    c.execute(
        "UPDATE users SET balance = balance + ? WHERE user_id = ?",
        (amount, user_id)
    )
    conn.commit()
    conn.close()
def deduct_balance(user_id, amount):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        """
        UPDATE users
        SET balance = balance - ?
        WHERE user_id = ? AND balance >= ?
        """,
        (amount, user_id, amount)
    )
    success = c.rowcount > 0
    conn.commit()
    conn.close()
    return success
def record_email(user_id, recipient, subject, amount, status):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        """
        INSERT INTO email_transactions
        (user_id, recipient, subject, amount, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            recipient,
            subject,
            amount,
            status,
            datetime.now().isoformat()
        )
    )
    conn.commit()
    conn.close()
def get_user_bets(user_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        """
        SELECT game_id, pick, amount, odds, status
        FROM bets
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT 10
        """,
        (user_id,)
    )
    rows = c.fetchall()
    conn.close()
    return rows
def place_bet(user_id, game_id, pick, amount, odds):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        """
        INSERT INTO bets
        (user_id, game_id, pick, amount, odds, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            game_id,
            pick,
            amount,
            odds,
            datetime.now().isoformat()
        )
    )
    conn.commit()
    conn.close()
# ==========================================
# SPORTS API
# ==========================================
def fetch_live_games(sport="basketball"):
    sport_map = {
        "nfl": "football",
        "nba": "basketball",
        "mlb": "baseball",
        "nhl": "hockey",
        "soccer": "soccer",
        "ufc": "mma",
    }
    try:
        api_sport = sport_map.get(sport.lower(), sport)
        params = {
            "sport": api_sport,
            "status": "prematch",
            "limit": 15
        }
        response = requests.get(
            LIVE2SPORT_URL,
            params=params,
            timeout=15
        )
        response.raise_for_status()
        data = response.json()
        matches = (
            data.get("matches", [])
            if isinstance(data, dict)
            else data
        )
        games = {}
        for i, match in enumerate(matches[:10]):
            home = (
                match.get("home")
                or match.get("home_team")
                or "Team A"
            )
            away = (
                match.get("away")
                or match.get("away_team")
                or "Team B"
            )
            if home == "Team A" and away == "Team B":
                continue
            gid = f"{sport}_{i}"
            games[gid] = {
                "sport": sport.upper(),
                "team1": str(home)[:20],
                "team2": str(away)[:20],
                "odds1": -110,
                "odds2": -110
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
    with smtplib.SMTP_SSL(
        "smtp.gmail.com",
        465,
        timeout=30
    ) as server:
        server.login(
            GMAIL_ADDRESS,
            GMAIL_APP_PASSWORD
        )
        server.send_message(message)
def valid_email(address):
    return bool(
        re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            address
        )
    )
async def email_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    uid = update.effective_user.id
    if not GMAIL_ADDRESS or not GMAIL_APP_PASSWORD:
        await update.message.reply_text(
            "Gmail is not configured. Contact the administrator."
        )
        return
    if len(context.args) < 2:
        await update.message.reply_text(
            "Usage:\n\n"
            "/email recipient@gmail.com Subject | Message"
        )
        return
    content = " ".join(context.args)
    if "|" not in content:
        await update.message.reply_text(
            "Separate the subject and message with |"
        )
        return
    header, body = content.split("|", 1)
    parts = header.strip().split(maxsplit=1)
    if len(parts) != 2:
        await update.message.reply_text(
            "Please provide a recipient and subject."
        )
        return
    recipient, subject = parts
    if not valid_email(recipient):
        await update.message.reply_text(
            "Invalid email address."
        )
        return
    if not body.strip():
        await update.message.reply_text(
            "The message cannot be empty."
        )
        return
    if get_balance(uid) < EMAIL_PRICE:
        await update.message.reply_text(
            "Insufficient balance.\n\n"
            "A notification costs $1.00."
        )
        return
    email_sessions[uid] = {
        "recipient": recipient,
        "subject": subject,
        "body": body.strip()
    }
    keyboard = [[
        InlineKeyboardButton(
            "Confirm $1.00",
            callback_data="email_confirm"
        ),
        InlineKeyboardButton(
            "Cancel",
            callback_data="email_cancel"
        )
    ]]
    await update.message.reply_text(
        f"EMAIL NOTIFICATION\n\n"
        f"Recipient: {recipient}\n"
        f"Subject: {subject}\n"
        f"Charge: $1.00\n\n"
        f"Confirm that the recipient agreed to receive "
        f"this notification.\n\n"
        f"Current balance: ${get_balance(uid):.2f}",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
async def email_confirmation(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    if uid not in email_sessions:
        await query.message.reply_text(
            "Email request expired."
        )
        return
    if query.data == "email_cancel":
        email_sessions.pop(uid, None)
        await query.message.reply_text(
            "Email operation cancelled."
        )
        return
    session = email_sessions[uid]
    if not deduct_balance(uid, EMAIL_PRICE):
        email_sessions.pop(uid, None)
        await query.message.reply_text(
            "Insufficient balance."
        )
        return
    email_sessions.pop(uid, None)
    try:
        await asyncio.to_thread(
            send_notification,
            session["recipient"],
            session["subject"],
            session["body"]
        )
        record_email(
            uid,
            session["recipient"],
            session["subject"],
            EMAIL_PRICE,
            "sent"
        )
        await query.message.reply_text(
            "NOTIFICATION SENT\n\n"
            f"Recipient: {session['recipient']}\n"
            "Charge: $1.00\n"
            f"Remaining balance: ${get_balance(uid):.2f}"
        )
    except Exception as error:
        logger.exception("Gmail delivery failed")
        add_balance(uid, EMAIL_PRICE)
        record_email(
            uid,
            session["recipient"],
            session["subject"],
            EMAIL_PRICE,
            "failed_refunded"
        )
        await query.message.reply_text(
            "Email delivery failed.\n"
            "Your $1.00 has been refunded.\n\n"
            f"Error: {str(error)[:300]}"
        )
async def email_status(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    configured = bool(
        GMAIL_ADDRESS and GMAIL_APP_PASSWORD
    )
    await update.message.reply_text(
        "GMAIL STATUS\n\n"
        f"Configured: {'Yes' if configured else 'No'}\n"
        f"Sender: {GMAIL_ADDRESS or 'Not configured'}"
    )
async def stop_email(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    uid = update.effective_user.id
    email_sessions.pop(uid, None)
    await update.message.reply_text(
        "Pending email operation cancelled."
    )
# ==========================================
# START COMMAND
# ==========================================
async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    user = update.effective_user
    balance = get_balance(user.id)
    keyboard = [
        [
            InlineKeyboardButton(
                "NFL",
                callback_data="sport_nfl"
            ),
            InlineKeyboardButton(
                "NBA",
                callback_data="sport_nba"
            )
        ],
        [
            InlineKeyboardButton(
                "MLB",
                callback_data="sport_mlb"
            ),
            InlineKeyboardButton(
                "NHL",
                callback_data="sport_nhl"
            )
        ],
        [
            InlineKeyboardButton(
                "Soccer",
                callback_data="sport_soccer"
            ),
            InlineKeyboardButton(
                "UFC",
                callback_data="sport_ufc"
            )
        ],
        [
            InlineKeyboardButton(
                "Balance",
                callback_data="balance"
            ),
            InlineKeyboardButton(
                "My Bets",
                callback_data="mybets"
            )
        ],
        [
            InlineKeyboardButton(
                "Top Up",
                callback_data="topup"
            )
        ]
    ]
    text = (
        "GRINCH LTE SPORTSBOOK\n\n"
        f"Balance: ${balance:.2f}"
    )
    await update.message.reply_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
# ==========================================
# BUTTON HANDLER
# ==========================================
async def button(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()
    data = query.data
    uid = query.from_user.id
    if data == "balance":
        await query.message.reply_text(
            f"Balance: ${get_balance(uid):.2f}"
        )
    elif data == "mybets":
        bets = get_user_bets(uid)
        if not bets:
            await query.message.reply_text(
                "No bets yet."
            )
            return
        text = "YOUR BETS\n\n"
        for bet in bets:
            gid, pick, amount, odds, status = bet
            game = GAMES.get(gid, {})
            teams = (
                f"{game.get('team1', '?')} vs "
                f"{game.get('team2', '?')}"
            )
            text += (
                f"{teams}\n"
                f"Pick: {pick}\n"
                f"Amount: ${amount:.2f}\n"
                f"Odds: {odds:+d}\n"
                f"Status: {status}\n\n"
            )
        await query.message.reply_text(text)
    elif data == "topup":
        keyboard = [
            [
                InlineKeyboardButton(
                    "$10",
                    callback_data="amt_10"
                ),
                InlineKeyboardButton(
                    "$25",
                    callback_data="amt_25"
                )
            ],
            [
                InlineKeyboardButton(
                    "$50",
                    callback_data="amt_50"
                ),
                InlineKeyboardButton(
                    "$100",
                    callback_data="amt_100"
                )
            ],
            [
                InlineKeyboardButton(
                    "Back",
                    callback_data="back"
                )
            ]
        ]
        await query.message.edit_text(
            "Select amount:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    elif data.startswith("amt_"):
        amount = data.split("_")[1]
        keyboard = []
        for coin in CRYPTO_WALLETS:
            keyboard.append([
                InlineKeyboardButton(
                    coin,
                    callback_data=f"coin_{coin}_{amount}"
                )
            ])
        keyboard.append([
            InlineKeyboardButton(
                "Back",
                callback_data="topup"
            )
        ])
        await query.message.edit_text(
            f"Amount: ${amount}\nSelect payment:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    elif data.startswith("coin_"):
        parts = data.split("_")
        coin = parts[1]
        amount = parts[2]
        address = CRYPTO_WALLETS.get(coin, "")
        if coin == "CASHAPP":
            await query.message.reply_text(
                f"Pay ${amount}\n\n{address}"
            )
        else:
            await query.message.reply_text(
                f"Pay ${amount} with {coin}\n\n"
                f"`{address}`",
                parse_mode="Markdown"
            )
    elif data.startswith("sport_"):
        sport = data.split("_")[1]
        fresh = await asyncio.to_thread(
            fetch_live_games,
            sport
        )
        if fresh:
            GAMES.update(fresh)
        keyboard = []
        for gid, game in GAMES.items():
            if game["sport"].lower() == sport:
                label = (
                    f"{game['team1']} "
                    f"({game['odds1']:+d}) vs "
                    f"{game['team2']} "
                    f"({game['odds2']:+d})"
                )
                keyboard.append([
                    InlineKeyboardButton(
                        label[:60],
                        callback_data=f"game_{gid}"
                    )
                ])
        if not keyboard:
            keyboard.append([
                InlineKeyboardButton(
                    "No games right now",
                    callback_data="back"
                )
            ])
        keyboard.append([
            InlineKeyboardButton(
                "Back",
                callback_data="back"
            )
        ])
        await query.message.edit_text(
            f"{sport.upper()} GAMES",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    elif data.startswith("game_"):
        gid = data[5:]
        game = GAMES.get(gid)
        if not game:
            return
        keyboard = [
            [
                InlineKeyboardButton(
                    f"{game['team1']} ({game['odds1']:+d})",
                    callback_data=f"pick_{gid}_1"
                )
            ],
            [
                InlineKeyboardButton(
                    f"{game['team2']} ({game['odds2']:+d})",
                    callback_data=f"pick_{gid}_2"
                )
            ],
            [
                InlineKeyboardButton(
                    "Back",
                    callback_data=f"sport_{game['sport'].lower()}"
                )
            ]
        ]
        await query.message.edit_text(
            f"{game['team1']} vs {game['team2']}\n\n"
            "Pick a team:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    elif data.startswith("pick_"):
        parts = data.split("_")
        gid = "_".join(parts[1:-1])
        selection = parts[-1]
        game = GAMES.get(gid)
        if not game:
            return
        pick = (
            game["team1"]
            if selection == "1"
            else game["team2"]
        )
        odds = (
            game["odds1"]
            if selection == "1"
            else game["odds2"]
        )
        context.user_data["bet"] = {
            "gid": gid,
            "pick": pick,
            "odds": odds
        }
        keyboard = [
            [
                InlineKeyboardButton(
                    "$5",
                    callback_data="betamt_5"
                ),
                InlineKeyboardButton(
                    "$10",
                    callback_data="betamt_10"
                )
            ],
            [
                InlineKeyboardButton(
                    "$25",
                    callback_data="betamt_25"
                ),
                InlineKeyboardButton(
                    "$50",
                    callback_data="betamt_50"
                )
            ],
            [
                InlineKeyboardButton(
                    "Back",
                    callback_data=f"game_{gid}"
                )
            ]
        ]
        await query.message.edit_text(
            f"Betting on {pick} ({odds:+d})\n\n"
            "Select amount:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    elif data.startswith("betamt_"):
        amount = float(data.split("_")[1])
        bet = context.user_data.get("bet")
        if not bet:
            await query.message.reply_text(
                "Bet expired. Start over."
            )
            return
        if not deduct_balance(uid, amount):
            await query.message.reply_text(
                "Not enough balance."
            )
            return
        place_bet(
            uid,
            bet["gid"],
            bet["pick"],
            amount,
            bet["odds"]
        )
        payout = calc_payout(
            amount,
            bet["odds"]
        )
        await query.message.reply_text(
            "BET PLACED!\n\n"
            f"Pick: {bet['pick']}\n"
            f"Amount: ${amount:.2f}\n"
            f"Odds: {bet['odds']:+d}\n"
            f"Potential profit: ${payout:.2f}\n\n"
            f"Balance: ${get_balance(uid):.2f}"
        )
        context.user_data.pop("bet", None)
    elif data == "back":
        await query.message.reply_text(
            "Use /start to return to the main menu."
        )
# ==========================================
# ADMIN COMMANDS
# ==========================================
async def addbal(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text(
            "Owner only."
        )
        return
    if len(context.args) != 2:
        await update.message.reply_text(
            "Usage: /addbal user_id amount"
        )
        return
    try:
        uid = int(context.args[0])
        amount = float(context.args[1])
        if amount <= 0:
            raise ValueError("Amount must be positive.")
        add_balance(uid, amount)
        await update.message.reply_text(
            f"Added ${amount:.2f} to user {uid}."
        )
    except Exception:
        await update.message.reply_text(
            "Invalid input."
        )
async def addgame(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text(
            "Owner only."
        )
        return
    if len(context.args) != 6:
        await update.message.reply_text(
            "/addgame id sport team1 team2 odds1 odds2"
        )
        return
    try:
        gid = context.args[0]
        sport = context.args[1].upper()
        team1 = context.args[2]
        team2 = context.args[3]
        odds1 = int(context.args[4])
        odds2 = int(context.args[5])
        GAMES[gid] = {
            "sport": sport,
            "team1": team1,
            "team2": team2,
            "odds1": odds1,
            "odds2": odds2
        }
        await update.message.reply_text(
            f"Game added: {team1} vs {team2}"
        )
    except Exception as error:
        await update.message.reply_text(
            f"Error: {error}"
        )
async def refresh_games(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text(
            "Owner only."
        )
        return
    sport = (
        context.args[0]
        if context.args
        else "basketball"
    )
    new_games = await asyncio.to_thread(
        fetch_live_games,
        sport
    )
    if new_games:
        GAMES.update(new_games)
        await update.message.reply_text(
            f"Loaded {len(new_games)} {sport} games."
        )
    else:
        await update.message.reply_text(
            "Could not load games. Try again later."
        )
# ==========================================
# MAIN
# ==========================================
def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is missing from Railway.")
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    # Main commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addbal", addbal))
    app.add_handler(CommandHandler("addgame", addgame))
    app.add_handler(CommandHandler("refresh", refresh_games))
    # Gmail commands
    app.add_handler(CommandHandler("email", email_command))
    app.add_handler(CommandHandler("emailstatus", email_status))
    app.add_handler(CommandHandler("stopemail", stop_email))
    # Email callbacks MUST be registered before general callbacks.
    app.add_handler(
        CallbackQueryHandler(
            email_confirmation,
            pattern="^email_(confirm|cancel)$"
        )
    )
    # Sportsbook buttons
    app.add_handler(
        CallbackQueryHandler(button)
    )
    logger.info("GRINCH LTE Sportsbook is running.")
    app.run_polling()
if __name__ == "__main__":
    main()
