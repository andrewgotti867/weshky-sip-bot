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
    keyboard = [
        [InlineKeyboardButton("📞 Dial Now", callback_data="dial")],
        [
            InlineKeyboardButton("🌐 Routes", callback_data="routes"),
            InlineKeyboardButton("⚙️ Settings", callback_data="settings"),
        ],
        [
            InlineKeyboardButton("💰 Top Up", callback_data="topup"),
            InlineKeyboardButton("👥 Refer & Earn", callback_data="refer"),
        ],
        [InlineKeyboardButton("📱 SMS", callback_data="sms"),
         InlineKeyboardButton("🎧 Support", callback_data="support")],
        [InlineKeyboardButton("👑 Plans", callback_data="plans")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    text = (
        f"**Weshky SIP**\n"
        f"Welcome back, {user.first_name or 'User'}\n\n"
        f"💼 Balance  **$0.00**\n"
        f"🌐 Route  VIP-Manual USA\n"
        f"📋 Caller ID  Not set\n"
        f"🔢 DTMF  Disabled\n"
        f"# User ID  `{user.id}`"
    )

    if update.message:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")
    else:
        await update.callback_query.message.edit_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data

    if data == "dial":
        await query.message.reply_text("📞 Dial feature coming soon.\nYou need a SIP provider connected to place real calls.")
    elif data == "routes":
        await query.message.reply_text("🌐 Available Routes:\n• VIP-Manual USA\n• Premium\n• Standard\n\n(More routes when SIP provider is connected)")
    elif data == "settings":
        await query.message.reply_text("⚙️ Settings\nUse /add to add a SIP account\nUse /list to view accounts")
    elif data == "topup":
        await query.message.reply_text("💰 Top Up\nBalance system coming soon.")
    elif data == "refer":
        await query.message.reply_text("👥 Refer & Earn\nComing soon.")
    elif data == "sms":
        await query.message.reply_text("📱 SMS feature coming soon.")
    elif data == "support":
        await query.message.reply_text("🎧 Support\nContact the admin or check /help")
    elif data == "plans":
        await query.message.reply_text("👑 Plans\nComing soon.")
    elif data == "back":
        await start(update, context)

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

    # Menu buttons
    if data == "dial":
        await query.message.reply_text("📞 Dial feature coming soon.\nYou need a SIP provider connected to place real calls.")
        return
    elif data == "routes":
        await query.message.reply_text("🌐 Available Routes:\n• VIP-Manual USA\n• Premium\n• Standard")
        return
    elif data == "settings":
        await query.message.reply_text("⚙️ Settings\nUse /add to add a SIP account\nUse /list to view accounts")
        return
    elif data == "topup":
        await query.message.reply_text("💰 Top Up\nBalance system coming soon.")
        return
    elif data == "refer":
        await query.message.reply_text("👥 Refer & Earn\nComing soon.")
        return
    elif data == "sms":
        await query.message.reply_text("📱 SMS feature coming soon.")
        return
    elif data == "support":
        await query.message.reply_text("🎧 Support\nType /help or contact admin.")
        return
    elif data == "plans":
        await query.message.reply_text("👑 Plans\nComing soon.")
        return

    # Delete buttons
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
