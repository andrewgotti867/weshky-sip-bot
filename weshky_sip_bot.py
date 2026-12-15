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
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone TEXT,
            message TEXT,
            received_at TEXT
        )
    """)
    conn.commit()
    conn.close()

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
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("📱 Get Free Number", callback_data="menu_country")],
        [InlineKeyboardButton("📩 Message Log", callback_data="log")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    text = (
        "**GRINCH LTE**\n"
        "Free SMS Receiver\n\n"
        "Uses public temporary numbers.\n"
        "Anyone can see messages on these numbers."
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
        phone = data[4:]
        context.user_data["current_number"] = phone
        keyboard = [[InlineKeyboardButton("🔄 Check SMS", callback_data=f"check_{phone}")]]
        await query.message.reply_text(
            f"Number selected:\n`{phone}`\n\n"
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

def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    print("GRINCH LTE Free SMS Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
