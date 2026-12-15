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

# Simple Cee-lo rooms
cee_lo_rooms = {}  # room_id: {"players": [uid1, uid2], "bets": {}, "rolls": {}}

def roll_cee_lo():
    return sorted([random.randint(1, 6) for _ in range(3)], reverse=True)

def cee_lo_score(dice):
    # Basic scoring: triples win, 4-5-6 wins, 1-2-3 loses, pairs use the single
    if dice[0] == dice[1] == dice[2]:
        return 100 + dice[0]  # triple
    if dice == [6, 5, 4]:
        return 99
    if dice == [3, 2, 1]:
        return 0
    if dice[0] == dice[1]:
        return dice[2]
    if dice[1] == dice[2]:
        return dice[0]
    return 1  # point
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance - ? WHERE user_id = ? AND balance >= ?",
              (amount, user_id, amount))
    ok = c.rowcount > 0
    conn.commit()
    conn.close()
    return ok

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    bal = get_balance(user.id)
    keyboard = [
        [InlineKeyboardButton("📱 Get Number", callback_data="get_number")],
        [InlineKeyboardButton("🎰 Casino", callback_data="casino")],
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

    elif data == "casino":
        keyboard = [
            [InlineKeyboardButton("🪙 Coin Flip", callback_data="game_coin")],
            [InlineKeyboardButton("🎲 Dice", callback_data="game_dice")],
            [InlineKeyboardButton("🀄 Cee-lo", callback_data="game_ceelo")],
            [InlineKeyboardButton("⬅️ Back", callback_data="back")],
        ]
        await query.message.edit_text("🎰 Casino\nChoose a game:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data == "game_ceelo":
        keyboard = [
            [InlineKeyboardButton("Create Room $5", callback_data="ceelo_create_5")],
            [InlineKeyboardButton("Create Room $10", callback_data="ceelo_create_10")],
            [InlineKeyboardButton("Join Room", callback_data="ceelo_join")],
            [InlineKeyboardButton("⬅️ Back", callback_data="casino")],
        ]
        await query.message.edit_text("🀄 Cee-lo\nPlay against someone:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("ceelo_create_"):
        bet = float(data.split("_")[2])
        if not deduct_balance(uid, bet):
            await query.message.reply_text("Not enough balance.")
            return
        room_id = f"room_{uid}_{int(datetime.now().timestamp())}"
        cee_lo_rooms[room_id] = {"players": [uid], "bet": bet, "rolls": {}}
        await query.message.reply_text(
            f"🀄 Room created!\nRoom ID: `{room_id}`\nBet: ${bet:.2f}\n\n"
            "Share the Room ID with your opponent.",
            parse_mode="Markdown"
        )

    elif data == "ceelo_join":
        context.user_data["step"] = "join_ceelo"
        await query.message.reply_text("Send the Room ID to join:")

    elif data.startswith("ceelo_roll_"):
        room_id = data[11:]
        room = cee_lo_rooms.get(room_id)
        if not room or uid not in room["players"]:
            await query.message.reply_text("Invalid room.")
            return
        if uid in room["rolls"]:
            await query.message.reply_text("You already rolled.")
            return
        dice = roll_cee_lo()
        room["rolls"][uid] = dice
        await query.message.reply_text(f"You rolled: {dice}")
        if len(room["rolls"]) == 2:
            # Both rolled, determine winner
            p1, p2 = room["players"]
            s1 = cee_lo_score(room["rolls"][p1])
            s2 = cee_lo_score(room["rolls"][p2])
            bet = room["bet"]
            if s1 > s2:
                add_balance(p1, bet * 2)
                await query.message.reply_text(f"🎉 Player {p1} wins ${bet*2:.2f}!")
            elif s2 > s1:
                add_balance(p2, bet * 2)
                await query.message.reply_text(f"🎉 Player {p2} wins ${bet*2:.2f}!")
            else:
                add_balance(p1, bet)
                add_balance(p2, bet)
                await query.message.reply_text("🤝 Tie! Bets returned.")
            del cee_lo_rooms[room_id]

    elif data == "game_coin":
        keyboard = [
            [InlineKeyboardButton("Heads $1", callback_data="flip_1_h"),
             InlineKeyboardButton("Tails $1", callback_data="flip_1_t")],
            [InlineKeyboardButton("Heads $5", callback_data="flip_5_h"),
             InlineKeyboardButton("Tails $5", callback_data="flip_5_t")],
            [InlineKeyboardButton("⬅️ Back", callback_data="casino")],
        ]
        await query.message.edit_text("🪙 Coin Flip\nPick your bet:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("flip_"):
        parts = data.split("_")
        bet = float(parts[1])
        choice = parts[2]
        if not deduct_balance(uid, bet):
            await query.message.reply_text("Not enough balance.")
            return
        result = random.choice(["h", "t"])
        if result == choice:
            win = bet * 2
            add_balance(uid, win)
            await query.message.reply_text(f"🎉 You won! +${win:.2f}\nBalance: ${get_balance(uid):.2f}")
        else:
            await query.message.reply_text(f"😔 You lost ${bet:.2f}\nBalance: ${get_balance(uid):.2f}")

    elif data == "game_dice":
        keyboard = [
            [InlineKeyboardButton("Bet $1", callback_data="dice_1"),
             InlineKeyboardButton("Bet $5", callback_data="dice_5")],
            [InlineKeyboardButton("⬅️ Back", callback_data="casino")],
        ]
        await query.message.edit_text("🎲 Dice\nRoll over 3 to win 2x:", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("dice_"):
        bet = float(data.split("_")[1])
        if not deduct_balance(uid, bet):
            await query.message.reply_text("Not enough balance.")
            return
        roll = random.randint(1, 6)
        if roll > 3:
            win = bet * 2
            add_balance(uid, win)
            await query.message.reply_text(f"🎲 Rolled {roll}! You won +${win:.2f}\nBalance: ${get_balance(uid):.2f}")
        else:
            await query.message.reply_text(f"🎲 Rolled {roll}. You lost ${bet:.2f}\nBalance: ${get_balance(uid):.2f}")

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

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    text = update.message.text.strip()

    if context.user_data.get("step") == "join_ceelo":
        room = cee_lo_rooms.get(text)
        if not room or len(room["players"]) >= 2:
            await update.message.reply_text("Room not found or full.")
            context.user_data["step"] = None
            return
        if not deduct_balance(uid, room["bet"]):
            await update.message.reply_text("Not enough balance.")
            return
        room["players"].append(uid)
        context.user_data["step"] = None
        keyboard = [[InlineKeyboardButton("🎲 Roll", callback_data=f"ceelo_roll_{text}")]]
        await update.message.reply_text(
            f"Joined room! Bet: ${room['bet']:.2f}\nBoth players tap Roll.",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return

def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addbal", addbal))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    print("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
