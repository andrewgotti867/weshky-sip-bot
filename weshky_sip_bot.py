"""
GRINCH LTE Bot - Clean working version
"""

import requests

API_BASE = "https://getvirtualphonenumber.com/api/v1"

def fetch_numbers(country="US"):
    try:
        r = requests.get(f"{API_BASE}/numbers?country={country}", timeout=10)
        data = r.json()
        return data.get("numbers", []) if isinstance(data, dict) else []
    except:
        return []

def fetch_sms(number):
    try:
        r = requests.get(f"{API_BASE}/sms?number={number}&limit=5", timeout=10)
        data = r.json()
        return data.get("sms", []) if isinstance(data, dict) else []
    except:
        return []

BOT_TOKEN = os.getenv("BOT_TOKEN", "9030061048:AAHghgMLMLexExfhPldfdNskq3gLkfBJ1wM")
OWNER_ID = 6299396633
DB_FILE = "bot.db"
NUMBER_PRICE = 0.50

CRYPTO_WALLETS = {
    "BTC": "32oE7hRJDreYWgYzz58KxozCuxJkcbipbu",
    "SOL": "9BbAnicRLpzWfDH9Z2qmD9DLHNKvDLQ5s6PiU69yEWrB",
    "LTC": "LSfUxNRwZBNwcYayqVBLVmSJG3YaJKN1Af",
    "CASHAPP": "https://cash.app/$acegotti20",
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

        if coin == "CASHAPP":
            await query.message.reply_text(
                f"**Pay ${amount} with Cash App**\n\n"
                f"Send to:\n{address}\n\n"
                "After paying, send a screenshot to the owner.",
                parse_mode="Markdown"
            )
        else:
            # Crypto with address + quick links
            links = f"Coinbase: https://commerce.coinbase.com/checkout?address={address}"
            await query.message.reply_text(
                f"**Pay ${amount} with {coin}**\n\n"
                f"Address:\n`{address}`\n\n"
                f"**Pay via:**\n{links}\n\n"
                "After paying, send your TXID to the owner.",
                parse_mode="Markdown"
            )

    elif data == "get_number":
        keyboard = [
            [InlineKeyboardButton("🇺🇸 USA", callback_data="c_US"),
             InlineKeyboardButton("🇬🇧 UK", callback_data="c_GB")],
            [InlineKeyboardButton("🇨🇦 Canada", callback_data="c_CA"),
             InlineKeyboardButton("🇩🇪 Germany", callback_data="c_DE")],
            [InlineKeyboardButton("⬅️ Back", callback_data="back")],
        ]
        await query.message.edit_text("Select country:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("c_"):
        if get_balance(uid) < NUMBER_PRICE:
            await query.message.reply_text(f"Not enough balance.\nBalance: ${get_balance(uid):.2f}")
            return
        country = data[2:]
        numbers = fetch_numbers(country)
        if not numbers:
            await query.message.reply_text("No numbers available.")
            return
        keyboard = []
        for n in numbers[:5]:
            phone = n.get("number") or n.get("phone") or ""
            if phone:
                keyboard.append([InlineKeyboardButton(phone, callback_data=f"n_{phone}")])
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="get_number")])
        await query.message.edit_text(f"Numbers ({country}):", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("n_"):
        phone = data[2:]
        # Deduct balance
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("UPDATE users SET balance = balance - ? WHERE user_id = ? AND balance >= ?",
                  (NUMBER_PRICE, uid, NUMBER_PRICE))
        if c.rowcount == 0:
            conn.close()
            await query.message.reply_text("Not enough balance.")
            return
        conn.commit()
        conn.close()
        keyboard = [[InlineKeyboardButton("🔄 Check SMS", callback_data=f"s_{phone}")]]
        await query.message.reply_text(
            f"✅ Number: `{phone}`\n${NUMBER_PRICE:.2f} deducted.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )

    elif data.startswith("s_"):
        phone = data[2:]
        msgs = fetch_sms(phone)
        if msgs:
            text = msgs[0].get("text") or msgs[0].get("message") or "No text"
            await query.message.reply_text(f"📩 SMS:\n`{text}`", parse_mode="Markdown")
        else:
            await query.message.reply_text("No SMS yet.")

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
