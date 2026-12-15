"""
GRINCH LTE Bot - Clean working version
"""

import os
import logging
import sqlite3
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters

BOT_TOKEN = os.getenv("BOT_TOKEN", "9030061048:AAHghgMLMLexExfhPldfdNskq3gLkfBJ1wM")
OWNER_ID = 6299396633
DB_FILE = "bot.db"
NUMBER_PRICE = 0.50

CRYPTO_WALLETS = {
    "BTC": "32oE7hRJDreYWgYzz58KxozCuxJkcbipbu",
    "SOL": "9BbAnicRLpzWfDH9Z2qmD9DLHNKvDLQ5s6PiU69yEWrB",
    "LTC": "LSfUxNRwZBNwcYayqVBLVmSJG3YaJKN1Af",
}

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance REAL DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS payments (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount REAL, status TEXT DEFAULT 'pending')")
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

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    bal = get_balance(user.id)
    keyboard = [
        [InlineKeyboardButton("📱 Get Number", callback_data="get_number")],
        [InlineKeyboardButton("💰 Balance", callback_data="balance"),
         InlineKeyboardButton("💳 Top Up", callback_data="topup")],
    ]
    text = f"**GRINCH LTE**\n\nBalance: **${bal:.2f}**\nPrice: **${NUMBER_PRICE:.2f}**"
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    uid = query.from_user.id

    if data == "balance":
        await query.message.reply_text(f"💰 Balance: ${get_balance(uid):.2f}")

    elif data == "topup":
        keyboard = [
            [InlineKeyboardButton("$5", callback_data="amt_5"),
             InlineKeyboardButton("$10", callback_data="amt_10")],
            [InlineKeyboardButton("$20", callback_data="amt_20"),
             InlineKeyboardButton("$50", callback_data="amt_50")],
            [InlineKeyboardButton("⬅️ Back", callback_data="back")],
        ]
        await query.message.edit_text("Select amount:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("amt_"):
        amount = data.split("_")[1]
        keyboard = []
        for coin in CRYPTO_WALLETS:
            keyboard.append([InlineKeyboardButton(coin, callback_data=f"coin_{coin}_{amount}")])
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="topup")])
        await query.message.edit_text(f"Amount: ${amount}\nSelect crypto:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("coin_"):
        parts = data.split("_")
        coin = parts[1]
        amount = parts[2]
        address = CRYPTO_WALLETS.get(coin, "")
        await query.message.reply_text(
            f"Send ${amount} of {coin} to:\n`{address}`\n\nThen message the owner with your TXID.",
            parse_mode="Markdown"
        )

    elif data == "get_number":
        await query.message.reply_text("Number feature coming soon.")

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

def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addbal", addbal))
    app.add_handler(CallbackQueryHandler(button))
    print("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
