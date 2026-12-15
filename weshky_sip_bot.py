"""
Weshky-style SIP Telegram Bot (starter)
Run with: python bot.py
"""

import logging
import sqlite3
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import os
# ==================== CONFIG ====================
BOT_TOKEN = os.getenv("BOT_TOKEN", "9030061048:AAHghgMLMLexExfhPldfdNskq3gLkfBJ1wM")  # Prefers environment variable
DB_FILE = "sip_accounts.db"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ==================== DATABASE ====================
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT,
            username TEXT NOT NULL,
            password TEXT NOT NULL,
            server TEXT NOT NULL,
            port INTEGER DEFAULT 5060,
            created_at TEXT
        )
    """)
    conn.commit()
    conn.close()

def add_account(user_id, name, username, password, server, port=5060):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "INSERT INTO accounts (user_id, name, username, password, server, port, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, name, username, password, server, port, datetime.now().isoformat())
    )
    conn.commit()
    account_id = c.lastrowid
    conn.close()
    return account_id

def get_accounts(user_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT id, name, username, server, port FROM accounts WHERE user_id = ?", (user_id,))
    rows = c.fetchall()
    conn.close()
    return rows

def delete_account(user_id, account_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM accounts WHERE id = ? AND user_id = ?", (account_id, user_id))
    deleted = c.rowcount > 0
    conn.commit()
    conn.close()
    return deleted

# ==================== HANDLERS ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = (
        f"👋 Welcome {user.first_name}!\n\n"
        "This is a **SIP Account Manager Bot** (Weshky-style).\n\n"
        "Commands:\n"
        "/add – Add a new SIP account\n"
        "/list – List your accounts\n"
        "/delete – Delete an account\n"
        "/help – Show help\n\n"
        "⚠️ Note: Real calls require a SIP provider (Asterisk, FreeSWITCH, or a VoIP service)."
    )
    await update.message.reply_text(text, parse_mode="Markdown")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "**Available Commands**\n\n"
        "/add – Add SIP account\n"
        "/list – View saved accounts\n"
        "/delete – Remove an account\n"
        "/start – Restart bot\n\n"
        "To add an account, just type `/add` and follow the steps."
    )
    await update.message.reply_text(text, parse_mode="Markdown")

async def add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    context.user_data["step"] = "name"
    await update.message.reply_text(
        "Let's add a SIP account.\n\n"
        "What name do you want to give this account? (e.g. `Work`, `Home`)"
    )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    step = context.user_data.get("step")
    if not step:
        return

    text = update.message.text.strip()

    if step == "name":
        context.user_data["name"] = text
        context.user_data["step"] = "username"
        await update.message.reply_text("SIP Username / Extension:")

    elif step == "username":
        context.user_data["username"] = text
        context.user_data["step"] = "password"
        await update.message.reply_text("SIP Password:")

    elif step == "password":
        context.user_data["password"] = text
        context.user_data["step"] = "server"
        await update.message.reply_text("SIP Server (e.g. `sip.example.com` or IP):")

    elif step == "server":
        context.user_data["server"] = text
        context.user_data["step"] = "port"
        await update.message.reply_text("Port (press send with `5060` for default):")

    elif step == "port":
        try:
            port = int(text) if text else 5060
        except:
            port = 5060

        user_id = update.effective_user.id
        acc_id = add_account(
            user_id,
            context.user_data.get("name"),
            context.user_data.get("username"),
            context.user_data.get("password"),
            context.user_data.get("server"),
            port
        )

        context.user_data.clear()
        await update.message.reply_text(
            f"✅ Account saved! (ID: {acc_id})\n\n"
            f"Name: {context.user_data.get('name', '—')}\n"
            f"Server: {context.user_data.get('server')}:{port}\n\n"
            "Use /list to see all your accounts."
        )

async def list_accounts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    accounts = get_accounts(user_id)

    if not accounts:
        await update.message.reply_text("You have no SIP accounts yet. Use /add to create one.")
        return

    lines = ["**Your SIP Accounts:**\n"]
    for acc in accounts:
        acc_id, name, username, server, port = acc
        lines.append(f"• **{name or 'Unnamed'}** (ID: {acc_id})\n  `{username}` @ `{server}:{port}`")

    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

async def delete_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    accounts = get_accounts(user_id)

    if not accounts:
        await update.message.reply_text("No accounts to delete.")
        return

    keyboard = []
    for acc in accounts:
        acc_id, name, username, server, port = acc
        label = f"{name or username} ({server})"
        keyboard.append([InlineKeyboardButton(label, callback_data=f"del_{acc_id}")])

    keyboard.append([InlineKeyboardButton("❌ Cancel", callback_data="del_cancel")])
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text("Select an account to delete:", reply_markup=reply_markup)

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data
    user_id = query.from_user.id

    if data == "del_cancel":
        await query.edit_message_text("Cancelled.")
        return

    if data.startswith("del_"):
        acc_id = int(data.split("_")[1])
        if delete_account(user_id, acc_id):
            await query.edit_message_text(f"✅ Account {acc_id} deleted.")
        else:
            await query.edit_message_text("Could not delete account.")

def main():
    init_db()

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("add", add_start))
    app.add_handler(CommandHandler("list", list_accounts))
    app.add_handler(CommandHandler("delete", delete_start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
