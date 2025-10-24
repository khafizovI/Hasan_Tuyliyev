from aiogram.types import ReplyKeyboardMarkup, KeyboardButton

from aiogram.types import ReplyKeyboardMarkup, KeyboardButton

def main_menu() -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text="👤 Hasan Tuyliyevga yozish")],
        [KeyboardButton(text="🎯 Ballarim"), KeyboardButton(text="🔗 Referal havolam")],
        [KeyboardButton(text="🎁 Sovrinlar"), KeyboardButton(text="🏆 Top 10 ishtirokchi")],
        [KeyboardButton(text="🌐 Internetda biz")],
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)



def admin_menu() -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text="👥 Jami foydalanuvchilar"), KeyboardButton(text="📣 Hisobotni yuborish")],
        [KeyboardButton(text="✉️ Xabar yuborish"), KeyboardButton(text="🎁 Sovrin matnini sozlash")],
        [KeyboardButton(text="📊 Google Sheets export"), KeyboardButton(text="⬅️ Orqaga")],
    ]

    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)
