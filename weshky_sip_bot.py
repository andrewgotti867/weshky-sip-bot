"""
GRINCH LTE - SMS Receiver Bot
Balance system + free public numbers
"""

import os
import logging
import requests
import sqlite3
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

# ==================== CONFIG ====================
BOT_TOKEN = os.getenv("BOT_TOKEN", "9030061048:AAHghgMLMLexExfhPldfdNskq3gLkfBJ1wM")
OWNER_ID = 6299396633
DB_FILE = "sms_log.db"
API_BASE = "https://getvirtualphonenumber.com/api/v1"
NUMBER_PRICE = 0.50

CRYPTO_WALLETS = {
    "BTC": "32oE7hRJDreYWgYzz58KxozCuxJkcbipbu",
    "SOL": "9BbAnicRLpzWfDH9Z2qmD9DLHNKvDLQ5s6PiU69yEWrB",
    "LTC": "LSfUxNRwZBNwcYayqVBLVmSJG3YaJKN1Af",
    "ETH": "0xYourEthereumAddressHere",
    "USDT_TRC20": "TYourTronAddressHere",
}

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ==================== DATABASE ====================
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
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount REAL,
            status TEXT DEFAULT 'pending',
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

def create_payment(user_id, amount):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "INSERT INTO payments (user_id, amount, status, created_at) VALUES (?, ?, 'pending', ?)",
        (user_id, amount, datetime.now().isoformat())
    )
    pid = c.lastrowid
    conn.commit()
    conn.close()
    return pid

def approve_payment(pid):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT user_id, amount, status FROM payments WHERE id = ?", (pid,))
    row = c.fetchone()
    if not row or row[2] != "pending":
        conn.close()
        return False
    user_id, amount = row[0], row[1]
    c.execute("UPDATE payments SET status = 'approved' WHERE id = ?", (pid,))
    c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 0)", (user_id,))
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()
    return True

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

def save_message(phone, message):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT INTO messages (phone, message, received_at) VALUES (?, ?, ?)",
              (phone, message, datetime.now().isoformat()))
    conn.commit()
    conn.close()

# ==================== API ====================
def fetch_numbers(country="US"):
    try:
        r = requests.get(f"{API_BASE}/numbers?country={country}", timeout=10)
        data = r.json()
        return data.get("numbers", []) if isinstance(data, dict) else []
    except Exception as e:
        logger.error(f"API error: {e}")
        return []

def fetch_sms(number):
    try:
        r = requests.get(f"{API_BASE}/sms?number={number}&limit=5", timeout=10)
        data = r.json()
        return data.get("sms", []) if isinstance(data, dict) else []
    except Exception as e:
        logger.error(f"SMS error: {e}")
        return []

# ==================== HANDLERS ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    balance = get_balance(user.id)

    keyboard = [
        [InlineKeyboardButton("📱 Get Number", callback_data="menu_country")],
        [
            InlineKeyboardButton("💰 Balance", callback_data="balance"),
            InlineKeyboardButton("💳 Top Up", callback_data="topup"),
        ],
        [InlineKeyboardButton("📩 Message Log", callback_data="log")],
    ]
    markup = InlineKeyboardMarkup(keyboard)

    text = (
        f"**GRINCH LTE**\n\n"
        f"Balance: **${balance:.2f}**\n"
        f"Price: **${NUMBER_PRICE:.2f}** per number\n\n"
        "Select an option below."
    )
    await update.message.reply_text(text, reply_markup=markup, parse_mode="Markdown")

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    user_id = query.from_user.id

    if data == "balance":
        bal = get_balance(user_id)
        await query.message.reply_text(f"💰 Your balance: **${bal:.2f}**", parse_mode="Markdown")

    elif data == "topup":
        keyboard = [
            [InlineKeyboardButton("$5", callback_data="top_5"),
             InlineKeyboardButton("$10", callback_data="top_10")],
            [InlineKeyboardButton("$20", callback_data="top_20"),
             InlineKeyboardButton("$50", callback_data="top_50")],
            [InlineKeyboardButton("⬅️ Back", callback_data="back")],
        ]
        await query.message.edit_text(
            "Select amount to top up:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif data.startswith("top_"):
        amount = float(data.split("_")[1])
        context.user_data["pending_amount"] = amount
        keyboard = []
        for coin in CRYPTO_WALLETS.keys():
            keyboard.append([InlineKeyboardButton(coin, callback_data=f"pay_{coin}_{amount}")])
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="topup")])
        await query.message.edit_text(
            f"Amount: **${amount:.2f}**\n\nSelect which crypto you will pay with:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )

    elif data.startswith("pay_"):
        parts = data.split("_")
        coin = parts[1]
        amount = float(parts[2])
        address = CRYPTO_WALLETS.get(coin, "Unknown")
        pid = create_payment(user_id, amount)

        text = (
            f"**Payment Request #{pid}**\n"
            f"Amount: **${amount:.2f}**\n"
            f"Crypto: **{coin}**\n"
            f"Status: **Pending Approval**\n\n"
            f"Send **${amount:.2f}** worth of {coin} to:\n"
            f"`{address}`\n\n"
            f"After you pay, reply with your TXID.\n"
            f"Payment ID: `{pid}`"
        )
        await query.message.reply_text(text, parse_mode="Markdown")

        # Notify owner
        try:
            await context.bot.send_message(
                chat_id=OWNER_ID,
                text=(
                    f"💰 **New Payment Request**\n\n"
                    f"Payment ID: `{pid}`\n"
                    f"User ID: `{user_id}`\n"
                    f"Amount: **${amount:.2f}**\n"
                    f"Crypto: **{coin}**\n"
                    f"Status: Pending\n\n"
                    f"Approve with:\n`/approve {pid}`"
                ),
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.error(f"Could not notify owner: {e}")

    elif data == "menu_country":
        keyboard = [
            [InlineKeyboardButton("🇺🇸 USA", callback_data="c_US"),
             InlineKeyboardButton("🇬🇧 UK", callback_data="c_GB")],
            [InlineKeyboardButton("🇨🇦 Canada", callback_data="c_CA"),
             InlineKeyboardButton("🇩🇪 Germany", callback_data="c_DE")],
            [InlineKeyboardButton("⬅️ Back", callback_data="back")],
        ]
        await query.message.edit_text("Select country:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("c_"):
        if get_balance(user_id) < NUMBER_PRICE:
            await query.message.reply_text(
                f"Not enough balance.\nBalance: ${get_balance(user_id):.2f}\nPrice: ${NUMBER_PRICE:.2f}"
            )
            return
        country = data[2:]
        numbers = fetch_numbers(country)
        if not numbers:
            await query.message.reply_text("No numbers available right now.")
            return
        keyboard = []
        for n in numbers[:6]:
            phone = n.get("number") or n.get("phone") or ""
            if phone:
                keyboard.append([InlineKeyboardButton(phone, callback_data=f"n_{phone}")])
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="menu_country")])
        await query.message.edit_text(f"Numbers ({country}):", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("n_"):
        if not deduct_balance(user_id, NUMBER_PRICE):
            await query.message.reply_text("Not enough balance.")
            return
        phone = data[2:]
        keyboard = [[InlineKeyboardButton("🔄 Check SMS", callback_data=f"s_{phone}")]]
        await query.message.reply_text(
            f"✅ Number: `{phone}`\n${NUMBER_PRICE:.2f} deducted.\n\nTap to check for SMS.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )

    elif data.startswith("s_"):
        phone = data[2:]
        msgs = fetch_sms(phone)
        if msgs:
            text = msgs[0].get("text") or msgs[0].get("message") or "No text"
            save_message(phone, text)
            await query.message.reply_text(f"📩 SMS:\n`{text}`", parse_mode="Markdown")
        else:
            await query.message.reply_text("No SMS yet.")

    elif data == "log":
        await query.message.reply_text("Message log coming soon.")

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
    except Exception:
        await update.message.reply_text("Invalid input.")

async def approve_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("Owner only.")
        return
    if len(context.args) != 1:
        await update.message.reply_text("Usage: /approve <payment_id>")
        return
    try:
        pid = int(context.args[0])
        if approve_payment(pid):
            await update.message.reply_text(f"✅ Payment #{pid} approved. Balance added.")
        else:
            await update.message.reply_text(f"Could not approve #{pid} (already approved or not found).")
    except Exception:
        await update.message.reply_text("Invalid payment ID.")

def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addbal", addbal))
    app.add_handler(CommandHandler("approve", approve_cmd))
    app.add_handler(CallbackQueryHandler(button))
    print("GRINCH LTE Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
