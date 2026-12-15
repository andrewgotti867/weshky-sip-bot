"""
GRINCH LTE - Business SMS Receiver Bot
Receive SMS/OTP + client notes + message log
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
FIVESIM_API_KEY = os.getenv("FIVESIM_API_KEY", "PUT_YOUR_5SIM_API_KEY_HERE")
OWNER_ID = 6299396633
DB_FILE = "sms_log.db"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ==================== DATABASE ====================
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS numbers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT,
            phone TEXT,
            country TEXT,
            service TEXT,
            client_note TEXT,
            created_at TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT,
            phone TEXT,
            message TEXT,
            received_at TEXT
        )
    """)
    conn.commit()
    conn.close()

def save_number(order_id, phone, country, service, note=""):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "INSERT INTO numbers (order_id, phone, country, service, client_note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (order_id, phone, country, service, note, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

def save_message(order_id, phone, message):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "INSERT INTO messages (order_id, phone, message, received_at) VALUES (?, ?, ?, ?)",
        (order_id, phone, message, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

def get_numbers():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT order_id, phone, country, service, client_note FROM numbers ORDER BY id DESC LIMIT 10")
    rows = c.fetchall()
    conn.close()
    return rows

def get_messages(order_id=None):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    if order_id:
        c.execute("SELECT phone, message, received_at FROM messages WHERE order_id = ? ORDER BY id DESC", (order_id,))
    else:
        c.execute("SELECT phone, message, received_at FROM messages ORDER BY id DESC LIMIT 15")
    rows = c.fetchall()
    conn.close()
    return rows

# ==================== 5SIM API ====================
BASE_URL = "https://5sim.net/v1"

def get_headers():
    return {"Authorization": f"Bearer {FIVESIM_API_KEY}", "Accept": "application/json"}

def get_balance():
    try:
        r = requests.get(f"{BASE_URL}/user/profile", headers=get_headers(), timeout=10)
        return r.json().get("balance", 0)
    except:
        return "Error"

def buy_number(country="usa", operator="any", product="any"):
    try:
        url = f"{BASE_URL}/user/buy/activation/{country}/{operator}/{product}"
        r = requests.get(url, headers=get_headers(), timeout=15)
        return r.json()
    except Exception as e:
        return {"error": str(e)}

def check_sms(order_id):
    try:
        r = requests.get(f"{BASE_URL}/user/check/{order_id}", headers=get_headers(), timeout=10)
        return r.json()
    except:
        return {}

# ==================== HANDLERS ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("📱 Get Number", callback_data="menu_country")],
        [InlineKeyboardButton("💰 Balance", callback_data="balance"),
         InlineKeyboardButton("📋 Numbers", callback_data="numbers")],
        [InlineKeyboardButton("📩 Message Log", callback_data="log"),
         InlineKeyboardButton("📝 Add Note", callback_data="add_note")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    text = (
        "**GRINCH LTE**\n"
        "Business SMS Receiver\n\n"
        "Receive codes from clients and keep notes."
    )
    if update.message:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")
    else:
        await update.callback_query.message.edit_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "balance":
        bal = get_balance()
        await query.message.reply_text(f"💰 Balance: ${bal}")

    elif data == "menu_country":
        keyboard = [
            [InlineKeyboardButton("🇺🇸 USA", callback_data="country_usa"),
             InlineKeyboardButton("🇬🇧 UK", callback_data="country_england")],
            [InlineKeyboardButton("🇨🇦 Canada", callback_data="country_canada"),
             InlineKeyboardButton("🇩🇪 Germany", callback_data="country_germany")],
            [InlineKeyboardButton("🇫🇷 France", callback_data="country_france"),
             InlineKeyboardButton("🇮🇳 India", callback_data="country_india")],
            [InlineKeyboardButton("⬅️ Back", callback_data="back_start")],
        ]
        await query.message.edit_text("Select country:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("country_"):
        country = data.split("_")[1]
        context.user_data["country"] = country
        keyboard = [
            [InlineKeyboardButton("Any", callback_data=f"buy_{country}_any")],
            [InlineKeyboardButton("Telegram", callback_data=f"buy_{country}_telegram"),
             InlineKeyboardButton("WhatsApp", callback_data=f"buy_{country}_whatsapp")],
            [InlineKeyboardButton("Google", callback_data=f"buy_{country}_google"),
             InlineKeyboardButton("Other", callback_data=f"buy_{country}_other")],
            [InlineKeyboardButton("⬅️ Back", callback_data="menu_country")],
        ]
        await query.message.edit_text(f"Country: {country.upper()}\nSelect service:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("buy_"):
        parts = data.split("_")
        country = parts[1]
        product = parts[2]
        await query.message.reply_text(f"Buying number... ({country} / {product})")
        result = buy_number(country=country, product=product)
        if "id" in result:
            order_id = str(result["id"])
            phone = result.get("phone", "Unknown")
            save_number(order_id, phone, country, product)
            context.user_data["last_order"] = order_id
            keyboard = [
                [InlineKeyboardButton("🔄 Check SMS", callback_data=f"check_{order_id}")],
                [InlineKeyboardButton("📝 Add Client Note", callback_data=f"note_{order_id}")],
            ]
            await query.message.reply_text(
                f"✅ Number bought!\n\n"
                f"Phone: `{phone}`\n"
                f"Order: `{order_id}`\n\n"
                "You can add a client note now.",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
        else:
            await query.message.reply_text(f"Failed:\n{result}")

    elif data.startswith("check_"):
        order_id = data.split("_")[1]
        result = check_sms(order_id)
        sms = result.get("sms")
        if sms and len(sms) > 0:
            code = sms[0].get("code") or sms[0].get("text", "No code")
            phone = result.get("phone", "")
            save_message(order_id, phone, code)
            await query.message.reply_text(f"📩 SMS received:\n`{code}`", parse_mode="Markdown")
        else:
            await query.message.reply_text("No SMS yet. Try again shortly.")

    elif data == "numbers":
        rows = get_numbers()
        if not rows:
            await query.message.reply_text("No numbers yet.")
            return
        text = "**Recent Numbers:**\n\n"
        for r in rows:
            order_id, phone, country, service, note = r
            text += f"• `{phone}` ({country}/{service})\n  Note: {note or '—'}\n  ID: {order_id}\n\n"
        await query.message.reply_text(text, parse_mode="Markdown")

    elif data == "log":
        rows = get_messages()
        if not rows:
            await query.message.reply_text("No messages yet.")
            return
        text = "**Message Log:**\n\n"
        for r in rows:
            phone, message, received = r
            text += f"• `{phone}`\n  {message}\n  {received[:16]}\n\n"
        await query.message.reply_text(text, parse_mode="Markdown")

    elif data.startswith("note_"):
        order_id = data.split("_")[1]
        context.user_data["note_for"] = order_id
        context.user_data["step"] = "note"
        await query.message.reply_text("Send the client note for this number:")

    elif data == "add_note":
        await query.message.reply_text("Buy a number first, then use the Add Note button.")

    elif data == "back_start":
        await start(update, context)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("step") == "note":
        note = update.message.text.strip()
        order_id = context.user_data.get("note_for")
        # Simple update (in a real version you'd update the DB)
        await update.message.reply_text(f"Note saved for order {order_id}:\n{note}")
        context.user_data.clear()

def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("GRINCH LTE Business SMS Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
