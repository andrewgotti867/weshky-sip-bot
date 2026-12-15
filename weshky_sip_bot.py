"""
GRINCH LTE - SMS/OTP Receiver Bot (starter)
Uses 5sim API (you need an API key)
"""

import os
import logging
import requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

# ==================== CONFIG ====================
BOT_TOKEN = os.getenv("BOT_TOKEN", "9030061048:AAHghgMLMLexExfhPldfdNskq3gLkfBJ1wM")
FIVESIM_API_KEY = os.getenv("FIVESIM_API_KEY", "PUT_YOUR_5SIM_API_KEY_HERE")  # Get from 5sim.net
OWNER_ID = 6299396633

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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
    user = update.effective_user
    keyboard = [
        [InlineKeyboardButton("📱 Get Number", callback_data="get_number")],
        [InlineKeyboardButton("💰 Balance", callback_data="balance")],
        [InlineKeyboardButton("📋 My Orders", callback_data="orders")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    text = (
        f"**GRINCH LTE**\n"
        f"SMS / OTP Receiver\n\n"
        f"Welcome, {user.first_name or 'User'}\n"
        f"User ID: `{user.id}`\n\n"
        "Get temporary numbers to receive SMS codes."
    )
    await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "balance":
        bal = get_balance()
        await query.message.reply_text(f"💰 Balance: ${bal}")

    elif data == "get_number":
        await query.message.reply_text("Buying a number... (USA / any)")
        result = buy_number()
        if "id" in result:
            order_id = result["id"]
            phone = result.get("phone", "Unknown")
            context.user_data["last_order"] = order_id
            keyboard = [[InlineKeyboardButton("🔄 Check SMS", callback_data=f"check_{order_id}")]]
            await query.message.reply_text(
                f"✅ Number bought!\n\n"
                f"Phone: `{phone}`\n"
                f"Order ID: `{order_id}`\n\n"
                "Use the button below to check for SMS.",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
        else:
            await query.message.reply_text(f"Failed to buy number:\n{result}")

    elif data.startswith("check_"):
        order_id = data.split("_")[1]
        result = check_sms(order_id)
        sms = result.get("sms")
        if sms and len(sms) > 0:
            code = sms[0].get("code") or sms[0].get("text", "No code")
            await query.message.reply_text(f"📩 SMS received:\n`{code}`", parse_mode="Markdown")
        else:
            await query.message.reply_text("No SMS yet. Try again in a few seconds.")

    elif data == "orders":
        await query.message.reply_text("Orders list coming soon.")

def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    print("GRINCH LTE SMS Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
