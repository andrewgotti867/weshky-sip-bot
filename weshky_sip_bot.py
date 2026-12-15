import os
import logging
import sqlite3
import requests
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

BOT_TOKEN = os.getenv("BOT_TOKEN", "9030061048:AAHghgMLMLexExfhPldfdNskq3gLkfBJ1wM")
OWNER_ID = 6299396633
DB_FILE = "sportsbook.db"
LIVE2SPORT_URL = "https://live2sport.com/api/v1/matches"

CRYPTO_WALLETS = {
    "BTC": "32oE7hRJDreYWgYzz58KxozCuxJkcbipbu",
    "SOL": "9BbAnicRLpzWfDH9Z2qmD9DLHNKvDLQ5s6PiU69yEWrB",
    "LTC": "LSfUxNRwZBNwcYayqVBLVmSJG3YaJKN1Af",
    "CASHAPP": "https://cash.app/$acegotti20",
}

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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
        r = requests.get(LIVE2SPORT_URL, params=params, timeout=15)
        r.raise_for_status()
        data = r.json()
        matches = data.get("matches", []) if isinstance(data, dict) else data
        games = {}
        for i, m in enumerate(matches[:10]):
            home = m.get("home_team") or "Team A"
            away = m.get("away_team") or "Team B"
            if home == "Team A" and away == "Team B":
                continue
            odds = m.get("market_odds") or {}
            gid = f"{sport}_{i}"
            games[gid] = {
                "sport": sport.upper(),
                "team1": str(home)[:25],
                "team2": str(away)[:25],
                "odds1": american_odds(odds.get("home")),
                "odds2": american_odds(odds.get("away")),
            }
        return games
    except Exception as e:
        logger.error(f"Live2Sport error: {e}")
        return {}

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance REAL DEFAULT 0)")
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
    c.execute("UPDATE users SET balance = balance - ? WHERE user_id = ? AND balance >= ?",
              (amount, user_id, amount))
    ok = c.rowcount > 0
    conn.commit()
    conn.close()
    return ok

def place_bet(user_id, game_id, pick, amount, odds):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "INSERT INTO bets (user_id, game_id, pick, amount, odds, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, game_id, pick, amount, odds, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

def get_user_bets(user_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT game_id, pick, amount, odds, status FROM bets WHERE user_id = ? ORDER BY id DESC LIMIT 10", (user_id,))
    rows = c.fetchall()
    conn.close()
    return rows

def calc_payout(amount, odds):
