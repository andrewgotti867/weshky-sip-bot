"""
GRINCH LTE - Free SMS Receiver Bot
Uses free public numbers API (getvirtualphonenumber.com)
"""

import os
import logging
import requests
import sqlite3
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters

# ==================== CONFIG ====================
BOT_TOKEN = os.getenv("BOT_TOKEN", "9030061048:AAHghgMLMLexExfhPldfdNskq3gLkfBJ1wM")
OWNER_ID = 6299396633
DB_FILE = "sms_log.db"
API_BASE = "https://getvirtualphonenumber.com/api/v1"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ==================== DATABASE ====================
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            balance REAL DEFAULT 0,
            created_at TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone TEXT,
            message TEXT,
            received_at TEXT
        )
    """)
    conn.commit()
    conn.close()

def get_user_balance(user_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0.0

def add_balance(user_id, amount):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, balance, created_at) VALUES (?, 0, ?)",
              (user_id, datetime.now().isoformat()))
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

def deduct_balance(user_id, amount):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance - ? WHERE user_id = ? AND balance >= ?",
              (amount, user_id, amount))
    success = c.rowcount > 0
    conn.commit()
    conn.close()
    return success

def save_message(phone, message):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "INSERT INTO messages (phone, message, received_at) VALUES (?, ?, ?)",
        (phone, message, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

def get_messages():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT phone, message, received_at FROM messages ORDER BY id DESC LIMIT 15")
    rows = c.fetchall()
    conn.close()
    return rows

# ==================== FREE API ====================
def get_numbers(country="US"):
    try:
        r = requests.get(f"{API_BASE}/numbers?country={country}", timeout=10)
        return r.json().get("numbers", [])
    except:
        return []

def get_sms(number):
    try:
        r = requests.get(f"{API_BASE}/sms?number={number}&limit=5", timeout=10)
        return r.json().get("sms", [])
    except:
        return []

# ==================== HANDLERS ====================
# Crypto wallets (change these to your own)
CRYPTO_WALLETS = {
    "BTC": "bc1qyourbitcoinaddresshere",
    "ETH": "0xYourEthereumAddressHere",
    "USDT_TRC20": "TYourTronAddressHere",
    "LTC": "ltc1qyourlitecoinaddresshere",
}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    balance = get_user_balance(user.id)
    keyboard = [
        [InlineKeyboardButton("📱 Get Free Number", callback_data="menu_country")],
        [InlineKeyboardButton("💰 My Balance", callback_data="my_balance"),
         InlineKeyboardButton("💳 Top Up", callback_data="topup")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    text = (
        f"**GRINCH LTE**\n"
        f"SMS Receiver\n\n"
        f"Balance: **${balance:.2f}**\n"
        f"Price per number: **${NUMBER_PRICE:.2f}**\n\n"
        "Uses public temporary numbers."
    )
    if update.message:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")
    else:
        await update.callback_query.message.edit_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "menu_country":
        keyboard = [
            [InlineKeyboardButton("🇺🇸 USA", callback_data="country_US"),
             InlineKeyboardButton("🇬🇧 UK", callback_data="country_GB")],
            [InlineKeyboardButton("🇨🇦 Canada", callback_data="country_CA"),
             InlineKeyboardButton("🇩🇪 Germany", callback_data="country_DE")],
            [InlineKeyboardButton("⬅️ Back", callback_data="back_start")],
        ]
        await query.message.edit_text("Select country:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("country_"):
        user_id = query.from_user.id
        balance = get_user_balance(user_id)
        if balance < NUMBER_PRICE:
            await query.message.reply_text(
                f"Not enough balance.\n"
                f"Your balance: ${balance:.2f}\n"
                f"Price: ${NUMBER_PRICE:.2f}\n\n"
                "Contact the owner to top up."
            )
            return
        country = data.split("_")[1]
        numbers = get_numbers(country)
        if not numbers:
            await query.message.reply_text("No numbers available right now. Try another country.")
            return

        keyboard = []
        for num in numbers[:6]:
            phone = num.get("number") or num.get("phone")
            if phone:
                keyboard.append([InlineKeyboardButton(phone, callback_data=f"num_{phone}")])
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="menu_country")])
        await query.message.edit_text(f"Available numbers ({country}):", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("num_"):
        user_id = query.from_user.id
        if not deduct_balance(user_id, NUMBER_PRICE):
            await query.message.reply_text("Not enough balance.")
            return
        phone = data[4:]
        context.user_data["current_number"] = phone
        keyboard = [[InlineKeyboardButton("🔄 Check SMS", callback_data=f"check_{phone}")]]
        await query.message.reply_text(
            f"Number selected:\n`{phone}`\n\n"
            f"${NUMBER_PRICE:.2f} deducted.\n"
            "Give this number to your client, then tap Check SMS.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )

    elif data.startswith("check_"):
        phone = data[6:]
        messages = get_sms(phone)
        if messages:
            latest = messages[0]
            text = latest.get("text") or latest.get("message") or "No text"
            save_message(phone, text)
            await query.message.reply_text(f"📩 Latest SMS:\n`{text}`", parse_mode="Markdown")
        else:
            await query.message.reply_text("No SMS yet on this number.")

    elif data == "topup":
        text = "**Top Up with Crypto**\n\nSend payment to one of these addresses, then contact the owner with your TXID:\n\n"
        for coin, address in CRYPTO_WALLETS.items():
            text += f"**{coin}**\n`{address}`\n\n"
        text += "After payment, send the owner your User ID and TXID so they can add your balance."
        await query.message.reply_text(text, parse_mode="Markdown")

    elif data == "my_balance":
        bal = get_user_balance(query.from_user.id)
        await query.message.reply_text(f"💰 Your balance: ${bal:.2f}")

    elif data == "log":
        rows = get_messages()
        if not rows:
            await query.message.reply_text("No messages saved yet.")
            return
        text = "**Message Log:**\n\n"
        for r in rows:
            phone, message, received = r
            text += f"• `{phone}`\n  {message[:100]}\n  {received[:16]}\n\n"
        await query.message.reply_text(text, parse_mode="Markdown")

    elif data == "back_start":
        await start(update, context)

async def addbal_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("Only the owner can use this.")
        return
    if len(context.args) != 2:
        await update.message.reply_text("Usage: /addbal <user_id> <amount>")
        return
    try:
        uid = int(context.args[0])
        amount = float(context.args[1])
        add_balance(uid, amount)
        await update.message.reply_text(f"Added ${amount:.2f} to user {uid}")
    except:
        await update.message.reply_text("Invalid user ID or amount.")

def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addbal", addbal_command))
    app.add_handler(CallbackQueryHandler(button_handler))
    print("GRINCH LTE SMS Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
