"""
GRINCH LTE Sportsbook
"""

import os
import logging
import sqlite3
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

BOT_TOKEN = os.getenv("BOT_TOKEN", "9030061048:AAHghgMLMLexExfhPldfdNskq3gLkfBJ1wM")
OWNER_ID = 6299396633
DB_FILE = "sportsbook.db"

CRYPTO_WALLETS = {
    "BTC": "32oE7hRJDreYWgYzz58KxozCuxJkcbipbu",
    "SOL": "9BbAnicRLpzWfDH9Z2qmD9DLHNKvDLQ5s6PiU69yEWrB",
    "LTC": "LSfUxNRwZBNwcYayqVBLVmSJG3YaJKN1Af",
    "CASHAPP": "https://cash.app/$acegotti20",
}

import requests

LIVE2SPORT_URL = "https://live2sport.com/api/v1/matches"

def fetch_live_games(sport="basketball"):
    """Pull upcoming games from Live2Sport."""
    try:
        # Map common names
        sport_map = {
            "nfl": "football",
            "nba": "basketball",
            "mlb": "baseball",
            "nhl": "hockey",
            "soccer": "soccer",
            "ufc": "mma",
        }
        api_sport = sport_map.get(sport.lower(), sport)
        params = {"sport": api_sport, "status": "prematch", "limit": 15}
        r = requests.get(LIVE2SPORT_URL, params=params, timeout=15)
        data = r.json()
        matches = data.get("matches", []) if isinstance(data, dict) else data
        games = {}
        for i, m in enumerate(matches[:10]):
            home = m.get("home") or m.get("home_team") or "Team A"
            away = m.get("away") or m.get("away_team") or "Team B"
            if home == "Team A" and away == "Team B":
                continue
            gid = f"{sport}_{i}"
            games[gid] = {
                "sport": sport.upper(),
                "team1": str(home)[:20],
                "team2": str(away)[:20],
                "odds1": -110,
                "odds2": -110,
            }
        return games
    except Exception as e:
        logger.error(f"Live2Sport error: {e}")
        return {}

# Default games so something always shows
GAMES = {
    "nba1": {"sport": "NBA", "team1": "Lakers", "team2": "Celtics", "odds1": -110, "odds2": -110},
    "nfl1": {"sport": "NFL", "team1": "Chiefs", "team2": "Bills", "odds1": -150, "odds2": +130},
}

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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
    if odds > 0:
        return amount * (odds / 100)
    else:
        return amount * (100 / abs(odds))

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    bal = get_balance(user.id)
    keyboard = [
        [InlineKeyboardButton("🏈 NFL", callback_data="sport_nfl"),
         InlineKeyboardButton("🏀 NBA", callback_data="sport_nba")],
        [InlineKeyboardButton("⚾ MLB", callback_data="sport_mlb"),
         InlineKeyboardButton("🏒 NHL", callback_data="sport_nhl")],
        [InlineKeyboardButton("⚽ Soccer", callback_data="sport_soccer"),
         InlineKeyboardButton("🥊 UFC", callback_data="sport_ufc")],
        [InlineKeyboardButton("💰 Balance", callback_data="balance"),
         InlineKeyboardButton("📋 My Bets", callback_data="mybets")],
        [InlineKeyboardButton("💳 Top Up", callback_data="topup")],
    ]
    text = f"**GRINCH LTE Sportsbook**\n\nBalance: **${bal:.2f}**"
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    uid = query.from_user.id

    if data == "balance":
        await query.message.reply_text(f"💰 Balance: ${get_balance(uid):.2f}")

    elif data == "mybets":
        bets = get_user_bets(uid)
        if not bets:
            await query.message.reply_text("No bets yet.")
            return
        text = "**Your Bets:**\n\n"
        for b in bets:
            game_id, pick, amount, odds, status = b
            game = GAMES.get(game_id, {})
            teams = f"{game.get('team1', '?')} vs {game.get('team2', '?')}"
            text += f"• {teams}\n  Pick: {pick} | ${amount:.2f} ({odds:+d}) | {status}\n\n"
        await query.message.reply_text(text, parse_mode="Markdown")

    elif data == "topup":
        keyboard = [
            [InlineKeyboardButton("$10", callback_data="amt_10"),
             InlineKeyboardButton("$25", callback_data="amt_25")],
            [InlineKeyboardButton("$50", callback_data="amt_50"),
             InlineKeyboardButton("$100", callback_data="amt_100")],
            [InlineKeyboardButton("⬅️ Back", callback_data="back")],
        ]
        await query.message.edit_text("Select amount:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("amt_"):
        amount = data.split("_")[1]
        keyboard = []
        for coin in CRYPTO_WALLETS:
            keyboard.append([InlineKeyboardButton(coin, callback_data=f"coin_{coin}_{amount}")])
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="topup")])
        await query.message.edit_text(f"Amount: ${amount}\nSelect payment:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("coin_"):
        parts = data.split("_")
        coin = parts[1]
        amount = parts[2]
        address = CRYPTO_WALLETS.get(coin, "")
        if coin == "CASHAPP":
            await query.message.reply_text(f"**Pay ${amount}**\n\n{address}", parse_mode="Markdown")
        else:
            await query.message.reply_text(f"**Pay ${amount} with {coin}**\n\n`{address}`", parse_mode="Markdown")

    elif data.startswith("sport_"):
        sport = data.split("_")[1]
        # Try to load fresh games for this sport
        fresh = fetch_live_games(sport)
        if fresh:
            GAMES.update(fresh)
        keyboard = []
        for gid, g in GAMES.items():
            if g["sport"].lower() == sport:
                label = f"{g['team1']} ({g['odds1']:+d}) vs {g['team2']} ({g['odds2']:+d})"
                keyboard.append([InlineKeyboardButton(label, callback_data=f"game_{gid}")])
        if not keyboard:
            keyboard.append([InlineKeyboardButton("No games right now", callback_data="back")])
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="back")])
        await query.message.edit_text(f"**{sport.upper()} Games:**", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

    elif data.startswith("game_"):
        gid = data[5:]
        g = GAMES.get(gid)
        if not g:
            return
        keyboard = [
            [InlineKeyboardButton(f"{g['team1']} ({g['odds1']:+d})", callback_data=f"pick_{gid}_{g['team1']}")],
            [InlineKeyboardButton(f"{g['team2']} ({g['odds2']:+d})", callback_data=f"pick_{gid}_{g['team2']}")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"sport_{g['sport'].lower()}")],
        ]
        await query.message.edit_text(
            f"**{g['team1']} vs {g['team2']}**\n\nPick a team:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )

    elif data.startswith("pick_"):
        parts = data.split("_")
        gid = parts[1]
        pick = parts[2]
        g = GAMES.get(gid)
        if not g:
            return
        odds = g["odds1"] if pick == g["team1"] else g["odds2"]
        context.user_data["bet"] = {"gid": gid, "pick": pick, "odds": odds}
        keyboard = [
            [InlineKeyboardButton("$5", callback_data="betamt_5"),
             InlineKeyboardButton("$10", callback_data="betamt_10")],
            [InlineKeyboardButton("$25", callback_data="betamt_25"),
             InlineKeyboardButton("$50", callback_data="betamt_50")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"game_{gid}")],
        ]
        await query.message.edit_text(
            f"Betting on **{pick}** ({odds:+d})\n\nSelect amount:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )

    elif data.startswith("betamt_"):
        amount = float(data.split("_")[1])
        bet = context.user_data.get("bet")
        if not bet:
            await query.message.reply_text("Bet expired. Start over.")
            return
        if not deduct_balance(uid, amount):
            await query.message.reply_text("Not enough balance.")
            return
        place_bet(uid, bet["gid"], bet["pick"], amount, bet["odds"])
        payout = calc_payout(amount, bet["odds"])
        await query.message.reply_text(
            f"✅ Bet placed!\n\n"
            f"Pick: {bet['pick']}\n"
            f"Amount: ${amount:.2f}\n"
            f"Odds: {bet['odds']:+d}\n"
            f"To win: ${payout:.2f}\n\n"
            f"Balance: ${get_balance(uid):.2f}"
        )
        context.user_data.pop("bet", None)

    elif data == "back":
        await start(update, context)

async def addbal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("Owner only.")
        return
    if len(context.args) != 2:
        await update.message.reply_text("Usage: /addbal <user_id> <amount>")
        return
    try:
        uid = int(context.args[0])
        amt = float(context.args[1])
        add_balance(uid, amt)
        await update.message.reply_text(f"Added ${amt:.2f} to {uid}")
    except:
        await update.message.reply_text("Invalid input.")

async def addgame(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("Owner only.")
        return
    # Usage: /addgame nfl_new NFL Team1 Team2 -150 +130
    if len(context.args) != 6:
        await update.message.reply_text(
            "Usage:\n/addgame <id> <sport> <team1> <team2> <odds1> <odds2>\n"
            "Example:\n/addgame nfl_w15 NFL Chiefs Bills -150 +130"
        )
        return
    try:
        gid = context.args[0]
        sport = context.args[1].upper()
        team1 = context.args[2]
        team2 = context.args[3]
        odds1 = int(context.args[4])
        odds2 = int(context.args[5])
        GAMES[gid] = {"sport": sport, "team1": team1, "team2": team2, "odds1": odds1, "odds2": odds2}
        await update.message.reply_text(f"✅ Game added: {team1} vs {team2}")
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")

async def refresh_games(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("Owner only.")
        return
    global GAMES
    sport = context.args[0] if context.args else "basketball"
    new_games = fetch_live_games(sport)
    if new_games:
        GAMES = new_games
        await update.message.reply_text(f"✅ Loaded {len(GAMES)} {sport} games from Live2Sport.")
    else:
        await update.message.reply_text("Could not load games. Try again later.")

def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addbal", addbal))
    app.add_handler(CommandHandler("addgame", addgame))
    app.add_handler(CommandHandler("refresh", refresh_games))
    app.add_handler(CallbackQueryHandler(button))
    print("GRINCH LTE Sportsbook is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
