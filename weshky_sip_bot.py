import os
import asyncio
import logging
import sqlite3
import requests
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

# ==========================================
# CONFIGURATION
# ==========================================
BOT_TOKEN = os.getenv("BOT_TOKEN")
OWNER_ID = 6299396633
DB_FILE = os.getenv("DB_FILE", "sportsbook.db")
LIVE2SPORT_URL = "https://live2sport.com/api/v1/matches"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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
        [InlineKeyboardButton("Top Up", callback_data="topup")]
    ])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    balance = get_balance(user.id)
    text = f"GRINCH LTE SPORTSBOOK\n\nBalance: ${balance:.2f}"
    await update.message.reply_text(text, reply_markup=main_menu_keyboard())

async def show_main_menu(query):
    balance = get_balance(query.from_user.id)
    text = f"GRINCH LTE SPORTSBOOK\n\nBalance: ${balance:.2f}"
    await query.message.edit_text(text, reply_markup=main_menu_keyboard())

# ==========================================
# BUTTON HANDLER
# ==========================================
async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    uid = query.from_user.id

    if data == "balance":
        await query.message.reply_text(f"Balance: ${get_balance(uid):.2f}")

    elif data == "mybets":
        bets = get_user_bets(uid)
        if not bets:
            await query.message.reply_text("No bets yet.")
            return
        text = "YOUR BETS\n\n"
        for bet in bets:
            gid, pick, amount, odds, status = bet
            text += f"Pick: {pick}\nAmount: ${amount:.2f}\nOdds: {odds:+d}\nStatus: {status}\n\n"
        await query.message.reply_text(text)

    elif data == "topup":
        keyboard = [
            [InlineKeyboardButton("$10", callback_data="amt_10"),
             InlineKeyboardButton("$25", callback_data="amt_25")],
            [InlineKeyboardButton("$50", callback_data="amt_50"),
             InlineKeyboardButton("$100", callback_data="amt_100")],
            [InlineKeyboardButton("Back", callback_data="back")]
        ]
        await query.message.edit_text("Select amount:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("amt_"):
        amount = data.split("_")[1]
        keyboard = []
        for coin in CRYPTO_WALLETS:
            keyboard.append([InlineKeyboardButton(coin, callback_data=f"coin_{coin}_{amount}")])
        keyboard.append([InlineKeyboardButton("Back", callback_data="topup")])
        await query.message.edit_text(f"Amount: ${amount}\nSelect payment:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("coin_"):
        parts = data.split("_")
        coin = parts[1]
        amount = parts[2]
        address = CRYPTO_WALLETS.get(coin, "")
        if coin == "CASHAPP":
            await query.message.reply_text(f"Pay ${amount}\n\n{address}")
        else:
            await query.message.reply_text(f"Pay ${amount} with {coin}\n\n`{address}`", parse_mode="Markdown")

    elif data.startswith("sport_"):
        sport = data.split("_")[1]
        games = await asyncio.to_thread(fetch_live_games, sport)
        keyboard = []
        for gid, game in games.items():
            label = f"{game['team1']} ({game['odds1']:+d}) vs {game['team2']} ({game['odds2']:+d})"
            keyboard.append([InlineKeyboardButton(label[:60], callback_data=f"game_{gid}")])
        if not keyboard:
            keyboard.append([InlineKeyboardButton("No games right now", callback_data="back")])
        keyboard.append([InlineKeyboardButton("Back", callback_data="back")])
        context.user_data["games"] = games
        await query.message.edit_text(f"{sport.upper()} GAMES", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("game_"):
        gid = data[5:]
        games = context.user_data.get("games", {})
        game = games.get(gid)
        if not game:
            await query.message.reply_text("Game expired. Start over.")
            return
        keyboard = [
            [InlineKeyboardButton(f"{game['team1']} ({game['odds1']:+d})", callback_data=f"pick_{gid}_1")],
            [InlineKeyboardButton(f"{game['team2']} ({game['odds2']:+d})", callback_data=f"pick_{gid}_2")],
            [InlineKeyboardButton("Back", callback_data=f"sport_{game['sport'].lower()}")]
        ]
        await query.message.edit_text(f"{game['team1']} vs {game['team2']}\n\nPick a team:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("pick_"):
        parts = data.split("_")
        gid = "_".join(parts[1:-1])
        selection = parts[-1]
        games = context.user_data.get("games", {})
        game = games.get(gid)
        if not game:
            await query.message.reply_
