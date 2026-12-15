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
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters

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

def check_txid_on_chain(txid, coin):
    """Basic check if TXID exists on the blockchain (free public APIs)."""
    try:
        if coin in ("BTC", "LTC"):
            # BlockCypher free API
            url = f"https://api.blockcypher.com/v1/{coin.lower()}/main/txs/{txid}"
            r = requests.get(url, timeout=10)
            if r.status_code == 200:
                data = r.json()
                return data.get("confirmations", 0) >= 1
        elif coin == "ETH":
            # Etherscan free API (no key needed for basic check)
            url = f"https://api.etherscan.io/api?module=proxy&action=eth_getTransactionByHash&txhash={txid}"
            r = requests.get(url, timeout=10)
            if r.status_code == 200:
                data = r.json()
                return data.get("result") is not None
        elif coin == "SOL":
            # Solana public RPC
            url = "https://api.mainnet-beta.solana.com"
            payload = {"jsonrpc": "2.0", "id": 1, "method": "getTransaction", "params": [txid, {"encoding": "json"}]}
            r = requests.post(url, json=payload, timeout=10)
            if r.status_code == 200:
                data = r.json()
                return data.get("result") is not None
    except Exception as e:
        logger.error(f"Chain check error: {e}")
    return False
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("UPDATE payments SET status = 'paid', created_at = created_at WHERE id = ? AND status = 'pending'", (pid,))
    # Store TXID in a simple way (you can expand the table later)
    ok = c.rowcount > 0
    conn.commit()
    conn.close()
    return ok

def get_payment(pid):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT user_id, amount, status FROM payments WHERE id = ?", (pid,))
    row = c.fetchone()
    conn.close()
    return row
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
            [InlineKeyboardButton("✏️ Custom Amount", callback_data="custom_amount")],
            [InlineKeyboardButton("⬅️ Back", callback_data="back")],
        ]
        await query.message.edit_text(
            "Select amount to top up:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif data == "custom_amount":
        context.user_data["step"] = "custom_amount"
        await query.message.reply_text("Send the amount you want to top up (example: 15 or 25.50):")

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

        # Coinbase payment link (user can pay via Coinbase)
        coinbase_link = f"https://commerce.coinbase.com/checkout?address={address}&amount={amount}&currency={coin}"

        text = (
            f"**Payment Request #{pid}**\n"
            f"Amount: **${amount:.2f}**\n"
            f"Crypto: **{coin}**\n"
            f"Status: **Pending Approval**\n\n"
            f"Pay with Coinbase:\n{coinbase_link}\n\n"
            f"Or send manually to:\n`{address}`\n\n"
            f"After you pay, reply with your TXID.\n"
            f"Payment ID: `{pid}`"
        )
        keyboard = [[InlineKeyboardButton("✅ I Paid", callback_data=f"paid_{pid}")]]
        await query.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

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

    elif data.startswith("paid_"):
        pid = int(data.split("_")[1])
        context.user_data["waiting_txid"] = pid
        await query.message.reply_text(
            f"Payment #{pid} marked as paid.\n\n"
            "Now send your **TXID** (transaction hash) so the bot can confirm it."
        )

    elif data == "back":
        # Return to main menu
        balance = get_balance(user_id)
        keyboard = [
            [InlineKeyboardButton("📱 Get Number", callback_data="menu_country")],
            [
                InlineKeyboardButton("💰 Balance", callback_data="balance"),
                InlineKeyboardButton("💳 Top Up", callback_data="topup"),
            ],
            [InlineKeyboardButton("📩 Message Log", callback_data="log")],
        ]
        text = (
            f"**GRINCH LTE**\n\n"
            f"Balance: **${balance:.2f}**\n"
            f"Price: **${NUMBER_PRICE:.2f}** per number\n\n"
            "Select an option below."
        )
        await query.message.edit_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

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

def get_pending_payments():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT id, user_id, amount FROM payments WHERE status = 'pending'")
    rows = c.fetchall()
    conn.close()
    return rows

async def check_payments_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("Owner only.")
        return
    pending = get_pending_payments()
    if not pending:
        await update.message.reply_text("No pending payments.")
        return
    text = "**Pending Payments:**\n\n"
    for pid, uid, amt in pending:
        text += f"#{pid} — User `{uid}` — ${amt:.2f}\n"
    text += "\nApprove with /approve <id>"
    await update.message.reply_text(text, parse_mode="Markdown")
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

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    # Custom amount
    if context.user_data.get("step") == "custom_amount":
        try:
            amount = float(update.message.text.strip())
            if amount < 1:
                await update.message.reply_text("Minimum is $1.")
                return
            context.user_data["pending_amount"] = amount
            context.user_data["step"] = None
            keyboard = []
            for coin in CRYPTO_WALLETS.keys():
                keyboard.append([InlineKeyboardButton(coin, callback_data=f"pay_{coin}_{amount}")])
            keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="topup")])
            await update.message.reply_text(
                f"Amount: **${amount:.2f}**\n\nSelect which crypto you will pay with:",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
        except ValueError:
            await update.message.reply_text("Please send a valid number (example: 15).")
        return

    # TXID submission
    if context.user_data.get("waiting_txid"):
        pid = context.user_data["waiting_txid"]
        txid = update.message.text.strip()
        context.user_data["waiting_txid"] = None

        # Get payment info
        payment = get_payment(pid)
        if not payment:
            await update.message.reply_text("Payment not found.")
            return
        _, amount, status = payment

        # Try to auto-confirm on chain
        # We need to know which coin — for now check common ones
        confirmed = False
        for coin in CRYPTO_WALLETS.keys():
            if check_txid_on_chain(txid, coin):
                confirmed = True
                break

        if confirmed:
            if approve_payment(pid):
                await update.message.reply_text(
                    f"✅ Payment #{pid} confirmed on the blockchain!\n"
                    f"${amount:.2f} has been added to your balance."
                )
                try:
                    await context.bot.send_message(
                        chat_id=OWNER_ID,
                        text=f"✅ Auto-confirmed Payment #{pid} (TXID: `{txid}`)",
                        parse_mode="Markdown"
                    )
                except:
                    pass
            else:
                await update.message.reply_text("Payment already processed.")
        else:
            mark_paid(pid)
            await update.message.reply_text(
                f"TXID received for Payment #{pid}.\n"
                "Could not auto-confirm yet. The owner will review it."
            )
            try:
                await context.bot.send_message(
                    chat_id=OWNER_ID,
                    text=(
                        f"📨 **TXID Submitted** (needs review)\n\n"
                        f"Payment ID: `{pid}`\n"
                        f"User ID: `{user_id}`\n"
                        f"TXID: `{txid}`\n\n"
                        f"Approve with:\n`/approve {pid}`"
                    ),
                    parse_mode="Markdown"
                )
            except Exception as e:
                logger.error(f"Notify failed: {e}")
        return

def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addbal", addbal))
    app.add_handler(CommandHandler("approve", approve_cmd))
    app.add_handler(CommandHandler("pending", check_payments_cmd))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    print("GRINCH LTE Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
