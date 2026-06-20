import asyncio
import os
import sys
import json, requests, sqlite3
from dotenv import load_dotenv
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (ApplicationBuilder, CommandHandler, MessageHandler, 
                         CallbackQueryHandler, filters, ContextTypes)

load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
SARVAM_API_KEY = os.getenv("SARVAM_API_KEY")
# ===== DATABASE FUNCTIONS =====

def get_active_crops():
    """Get list of active crops"""
    conn = sqlite3.connect('kheti_tracker.db')
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT khet_name, fasal_name FROM Khet_Fasal WHERE status = 'Active'")
    crops = cursor.fetchall()
    conn.close()
    return crops

def get_dashboard_report():
    """Get dashboard summary"""
    conn = sqlite3.connect('kheti_tracker.db')
    cursor = conn.cursor()
    cursor.execute("SELECT khet_name, fasal_name, sowing_date FROM Khet_Fasal WHERE status = 'Active'")
    active_crops = cursor.fetchall()
    conn.close()
    
    if not active_crops:
        return "⚠️ **Khet khali hai!** Pehle koi fasal add karein."
        
    report = "🌱 **Aapke Khet ki Status:**\n\n"
    for khet, fasal, sowing_date_str in active_crops:
        sowing_date = datetime.strptime(sowing_date_str, '%Y-%m-%d').date()
        today = datetime.now().date()
        days_passed = (today - sowing_date).days
        report += f"🌾 {khet}: {fasal} ({days_passed} din)\n"
    return report

def get_expense_report(khet_name=None, fasal_name=None):
    """Get expense summary"""
    conn = sqlite3.connect('kheti_tracker.db')
    cursor = conn.cursor()
    
    if khet_name and fasal_name:
        cursor.execute("""SELECT category, SUM(amount), COUNT(*) 
                         FROM Expense 
                         WHERE khet_name=? AND fasal_name=?
                         GROUP BY category""", (khet_name, fasal_name))
    else:
        cursor.execute("""SELECT category, SUM(amount), COUNT(*) 
                         FROM Expense 
                         GROUP BY category""")
    
    expenses = cursor.fetchall()
    
    cursor.execute("SELECT SUM(amount) FROM Expense")
    total = cursor.fetchone()[0] or 0
    
    conn.close()
    
    if not expenses:
        return "📭 Koi kharcha nahi likha hai."
    
    report = "💰 **Kharche ka Breakdown:**\n\n"
    for category, amount, count in expenses:
        report += f"📌 {category}: ₹{amount} ({count} entries)\n"
    report += f"\n**Total: ₹{total}**"
    return report

# ===== SMART SARVAM PARSING =====

def smart_parse_with_sarvam(user_text, action_type):
    """Use Sarvam to intelligently parse user input"""
    
    if action_type == "new_crop":
        prompt = f"""User likha: "{user_text}"

Task: Extract kheti details for NEW CROP
Return ONLY valid JSON:
{{
    "action": "new_crop",
    "khet_name": "field name",
    "fasal_name": "crop name"
}}

Examples:
- "Baadi mein cotton lagaya" → {{"action": "new_crop", "khet_name": "Baadi", "fasal_name": "cotton"}}
- "North field mein wheat" → {{"action": "new_crop", "khet_name": "North field", "fasal_name": "wheat"}}"""
    
    elif action_type == "expense":
        prompt = f"""User likha: "{user_text}"

Task: Extract EXPENSE details
Return ONLY valid JSON:
{{
    "action": "expense",
    "khet_name": "field name",
    "fasal_name": "crop name",
    "category": "seed/fertilizer/water/labor/equipment/other",
    "item": "item name",
    "amount": number,
    "vendor_name": "seller name or 'unknown'",
    "payment_type": "cash/online/check"
}}

Examples:
- "5000 lagya bhain par Baadi mein" → {{"action": "expense", "khet_name": "Baadi", "fasal_name": "cotton", "category": "fertilizer", "item": "bhain", "amount": 5000, "vendor_name": "unknown", "payment_type": "cash"}}"""
    
    else:
        prompt = f"""User likha: "{user_text}"
        
Task: Samjho user kya pooch raha hai aur helpful reply de.
Hinglish mein likho."""
    
    payload = {
        "model": "sarvam-30b",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3  # Low temperature for structured output
    }
    headers = {
        "Authorization": f"Bearer {SARVAM_API_KEY}",
        "Content-Type": "application/json"
    }
    
    try:
        response = requests.post(
            "https://api.sarvam.ai/v1/chat/completions",
            json=payload,
            headers=headers,
            timeout=30
        )
        
        if response.status_code != 200:
            return None
        
        content = response.json()['choices'][0]['message']['content']
        
        # Clean JSON
        json_str = content.replace('```json', '').replace('```', '').strip()
        data = json.loads(json_str)
        return data
    
    except Exception as e:
        print(f"Sarvam Error: {e}")
        return None

# ===== BOT HANDLERS =====

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start command with menu"""
    chat_id = update.message.chat_id
    
    keyboard = [
        [InlineKeyboardButton("🌱 Nai Fasal Add Karo", callback_data="add_crop")],
        [InlineKeyboardButton("💰 Kharcha Add Karo", callback_data="add_expense")],
        [InlineKeyboardButton("📊 Dashboard Dekho", callback_data="view_dashboard")],
        [InlineKeyboardButton("💰 Kharche ka Report", callback_data="view_expenses")]
    ]
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    message = """🌾 **KHETI TRACKER - SARVAM AI MODE** 🤖

Apne khet ke kharche aur fasal track karne ke liye!

**Kya karna chahte ho?**"""
    
    await context.bot.send_message(
        chat_id=chat_id,
        text=message,
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle button clicks"""
    query = update.callback_query
    chat_id = query.message.chat_id
    
    await query.answer()
    
    if query.data == "add_crop":
        await context.bot.send_message(
            chat_id=chat_id,
            text="🌱 **Nai Fasal Add Karo**\n\nLikho: 'Baadi mein cotton lagaya'\n\nFormat:\n'[Khet name] mein [Crop name]'"
        )
        context.user_data['mode'] = 'add_crop'
    
    elif query.data == "add_expense":
        await context.bot.send_message(
            chat_id=chat_id,
            text="💰 **Kharcha Add Karo**\n\nLikho: '5000 lagya bhain par Baadi mein'\n\nFormat:\n'[Amount] [Item] [Khet name]' ya freely likho!"
        )
        context.user_data['mode'] = 'add_expense'
    
    elif query.data == "view_dashboard":
        report = get_dashboard_report()
        await context.bot.send_message(
            chat_id=chat_id,
            text=report,
            parse_mode='Markdown'
        )
    
    elif query.data == "view_expenses":
        report = get_expense_report()
        await context.bot.send_message(
            chat_id=chat_id,
            text=report,
            parse_mode='Markdown'
        )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle text messages"""
    user_text = update.message.text
    chat_id = update.message.chat_id
    mode = context.user_data.get('mode', 'free')
    
    # Processing message
    processing_msg = await context.bot.send_message(
        chat_id=chat_id,
        text="⏳ Sarvam AI process kar raha hai..."
    )
    
    try:
        # Determine action type
        if mode == 'add_crop' or 'lagaya' in user_text.lower() or 'khet' in user_text.lower():
            action_type = 'new_crop'
        elif mode == 'add_expense' or any(x in user_text.lower() for x in ['lagya', '₹', 'rupees', 'kharcha']):
            action_type = 'expense'
        else:
            action_type = 'query'
        
        # Parse with Sarvam
        data = smart_parse_with_sarvam(user_text, action_type)
        
        if not data:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=processing_msg.message_id,
                text="❌ Samajh nahi aya! Dobara try karo."
            )
            context.user_data['mode'] = 'free'
            return
        
        conn = sqlite3.connect('kheti_tracker.db')
        cursor = conn.cursor()
        
        # Handle different actions
        if data.get("action") == "new_crop":
            cursor.execute(
                "INSERT INTO Khet_Fasal (khet_name, fasal_name, sowing_date, status) VALUES (?, ?, ?, 'Active')",
                (data['khet_name'], data['fasal_name'], datetime.now().strftime('%Y-%m-%d'))
            )
            conn.commit()
            
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=processing_msg.message_id,
                text=f"✅ **Fasal Add Ho Gayi!**\n\n🌾 {data['khet_name']}: {data['fasal_name']}\n📅 {datetime.now().strftime('%d %b %Y')}"
            )
            context.user_data['mode'] = 'free'
        
        elif data.get("action") == "expense":
            # Validate amount
            try:
                amount = int(data.get('amount', 0))
                if amount <= 0:
                    raise ValueError("Amount must be positive")
            except:
                await context.bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=processing_msg.message_id,
                    text="❌ Amount galat hai! Sirf number likho (e.g., 5000)"
                )
                conn.close()
                return
            
            cursor.execute(
                """INSERT INTO Expense 
                   (date, khet_name, fasal_name, category, item, amount, vendor_name, payment_type) 
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (datetime.now().strftime('%Y-%m-%d'),
                 data.get('khet_name', 'Unknown'),
                 data.get('fasal_name', 'Unknown'),
                 data.get('category', 'other'),
                 data.get('item', 'Unknown'),
                 amount,
                 data.get('vendor_name', 'Unknown'),
                 data.get('payment_type', 'cash'))
            )
            conn.commit()
            
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=processing_msg.message_id,
                text=f"""✅ **Kharcha Save Ho Gaya!**

📌 Category: {data.get('category', 'other')}
💰 Amount: ₹{amount}
🌾 Crop: {data.get('fasal_name', 'Unknown')}"""
            )
            context.user_data['mode'] = 'free'
        
        conn.close()
    
    except Exception as e:
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=processing_msg.message_id,
            text=f"❌ Error: {str(e)}\n\nDobara try karo!"
        )

def main():
    """Start bot"""
    print("🚀 Sarvam AI Bot Chal Raha Hai...")
    
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    
    # Handlers
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    print("✅ Bot ready! Messages ke liye waiting...")
    app.run_polling()

if __name__ == '__main__':
    main()