import asyncio
import os
import html
import logging
import json
import tempfile
from datetime import datetime, timedelta, time as dtime
from typing import Optional

from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, FSInputFile
from aiogram.filters import CommandStart, Command
from aiogram.filters.command import CommandObject
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode, ChatMemberStatus
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.filters import StateFilter

from config import (
    BOT_TOKEN,
    ADMIN_IDS,
    DATABASE_PATH,
    REWARDS_TEXT,
    CHANNEL_ID,
    SUBSCRIPTION_TEXT,
    TAPLINK_URL,
    REPORT_CHAT_ID,
    DAILY_REPORT_ENABLED,
    DAILY_REPORT_HOUR,
    DAILY_REPORT_MINUTE,
)
from db import Database
from keyboards import main_menu, admin_menu


router = Router()
db = Database(DATABASE_PATH)
BOT_USERNAME: str = "@testeruzb7_bot"
_report_task: Optional[asyncio.Task] = None

# Support mapping: (admin_chat_id, bot_message_id) -> user_id
support_map: dict[tuple[int, int], int] = {}

class SupportForm(StatesGroup):
    waiting_text = State()

class BroadcastForm(StatesGroup):
    waiting_content = State()

class PrizeForm(StatesGroup):
    waiting_text = State()

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def get_ref_link(user_id: int) -> str:
    return f"https://t.me/{BOT_USERNAME}?start={user_id}"

def build_subscribe_kb() -> InlineKeyboardMarkup:
    join_url: str | None = None
    if CHANNEL_ID:
        ch = str(CHANNEL_ID)
        if ch.startswith("@"):
            join_url = f"https://t.me/{ch.lstrip('@')}"
    # Fallback to SUBSCRIPTION_TEXT if it looks like a link (e.g., private invite)
    if not join_url and SUBSCRIPTION_TEXT and str(SUBSCRIPTION_TEXT).startswith("http"):
        join_url = str(SUBSCRIPTION_TEXT)

    rows: list[list[InlineKeyboardButton]] = []
    if join_url:
        rows.append([InlineKeyboardButton(text="🔔 Kanalga obuna bo‘lish", url=join_url)])
    rows.append([InlineKeyboardButton(text="✅ A'zo bo'ldim", callback_data="check_sub")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def is_user_subscribed(bot: Bot, user_id: int) -> bool:
    """Return True if user is a member/admin/creator of CHANNEL_ID."""
    if not CHANNEL_ID:
        return True
    ch = CHANNEL_ID
    try:
        chat_id_or_username = int(ch) if isinstance(ch, str) and ch.lstrip("-").isdigit() else ch
        member = await bot.get_chat_member(chat_id_or_username, user_id)
        status = getattr(member, "status", None)
        return status not in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}
    except Exception:
        # Cannot verify -> treat as not subscribed
        return False


async def ensure_subscribed(message: Message) -> bool:
    # Admins bypass the gate
    if is_admin(message.from_user.id):
        return True
    ok = await is_user_subscribed(message.bot, message.from_user.id)
    if ok:
        return True
    # Use SUBSCRIPTION_TEXT as a message only if it's not a URL; otherwise default text
    prompt = (
        SUBSCRIPTION_TEXT
        if SUBSCRIPTION_TEXT and not str(SUBSCRIPTION_TEXT).startswith("http")
        else "Botdan foydalanish uchun kanalga obuna bo‘ling va so‘ng \"✅ A'zo bo'ldim\" tugmasini bosing."
    )
    await message.answer(prompt, reply_markup=build_subscribe_kb())
    return False


@router.callback_query(F.data == "check_sub")
async def on_check_sub(cb: CallbackQuery) -> None:
    ok = await is_user_subscribed(cb.bot, cb.from_user.id)
    if ok or is_admin(cb.from_user.id):
        # Award channel join bonus if not already given
        bonus_awarded = await db.award_channel_join_bonus(cb.from_user.id)
        
        await cb.answer("Obuna tasdiqlandi!", show_alert=False)
        try:
            if bonus_awarded:
                await cb.message.edit_text(
                    "Rahmat! Endi botdan foydalanishingiz mumkin.\n"
                    "🎉 Kanalga obuna bo'lganingiz uchun 1 ball oldingiz!\n\n"
                    "💡 Qo'shimcha ball olish uchun:\n"
                    "🔗 Referal havolangizni do'stlaringizga ulashing\n"
                    "👥 Har bir yangi foydalanuvchi uchun 1 ball oling!"
                )
            else:
                await cb.message.edit_text(
                    "Rahmat! Endi botdan foydalanishingiz mumkin.\n\n"
                    "💡 Ball olish uchun:\n"
                    "🔗 Referal havolangizni do'stlaringizga ulashing\n"
                    "👥 Har bir yangi foydalanuvchi uchun 1 ball oling!"
                )
        except Exception:
            pass
        await cb.message.answer("Asosiy menyu:", reply_markup=main_menu())
    else:
        await cb.answer("Hali obuna bo'lmadingiz. Iltimos, kanalga obuna bo'ling.", show_alert=True)


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject) -> None:
    user = message.from_user
    referrer_id = None

    if command.args:
        try:
            rid = int(command.args)
            if rid != user.id:
                referrer_id = rid
        except ValueError:
            pass

    # Create or update user first (allows referral tracking even before subscription)
    created = await db.ensure_user(
        id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
        referrer_id=referrer_id,
    )

    # If this is a new user and came via referral, notify the referrer
    if created and referrer_id:
        try:
            display = f"@{user.username}" if user.username else (user.first_name or "Foydalanuvchi")
            safe_display = html.escape(display)
            new_points = await db.get_total_points(referrer_id)
            await message.bot.send_message(
                referrer_id,
                f"Tabriklaymiz! Sizning havolangiz orqali yangi foydalanuvchi qo‘shildi: {safe_display}.\n"
                f"Jami ballaringiz: <b>{new_points}</b>"
            )
        except Exception as e:
            logging.warning("Referrer %s ga xabar yuborilmadi: %s", referrer_id, e)

    # Subscription gate
    ok = await ensure_subscribed(message)
    if not ok:
        return
    kb = main_menu()
    text = f"""Assalomu alaykum,
Matematik Hasan Tuyliyev tomonidan @hasantuyliyev kanalida tashkil qilinayotgan \"Matematika olamiga sayohat 1.0 \" konkursida ishtirok etayotganingizdan mamnunmiz. 

Shaxsiy referal havolangiz:
<code>{get_ref_link(user.id)}</code> 🔗

Bu orqali siz matematika targ'ibotiga hissa qo'shishingiz mumkin bo‘ladi."""
    await message.answer(text, reply_markup=kb)


async def compose_report() -> str:
    total = await db.total_users()
    new24 = await db.new_users_last_24h()
    rows = await db.get_top_referrers(limit=20)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        "📊 Kunlik hisobot",
        f"🕒 {now_str}",
        "",
        f"👥 Jami foydalanuvchilar: <b>{total}</b>",
        f"🆕 Oxirgi 24 soat ichida qo‘shilganlar: <b>{new24}</b>",
    ]

    if rows:
        lines.append("")
        lines.append("🏆 Eng yaxshi 20 ishtirokchi:")
        for idx, (uid, username, first, last, cnt) in enumerate(rows, start=1):
            display = f"@{username}" if username else (first or "Foydalanuvchi")
            safe_display = html.escape(display)
            lines.append(f"{idx}. {safe_display} — {cnt}")
    else:
        lines.append("")
        lines.append("Hozircha referal natijalari yo‘q.")

    return "\n".join(lines)

@router.message(F.text == "🎁 Sovrinlar")
async def on_rewards(message: Message) -> None:
    if not await ensure_subscribed(message):
        return
    text = await db.get_setting("prize_text")
    if not text:
        text = REWARDS_TEXT
    await message.answer(text)




@router.message(Command("admin"))
async def on_admin_command(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    await message.answer("Admin paneli:", reply_markup=admin_menu())


@router.message(F.text == "⬅️ Orqaga")
async def on_back(message: Message) -> None:
    await message.answer("Asosiy menyuga qaytdik.", reply_markup=main_menu())


@router.message(F.text == "🏆 Eng yaxshi 20 ishtirokchi")
async def on_top20(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    rows = await db.get_top_referrers(limit=20)
    if not rows:
        await message.answer("Hozircha referallar yo‘q.")
        return

    lines = []
    for idx, (uid, username, first, last, cnt) in enumerate(rows, start=1):
        display = f"@{username}" if username else (first or "")
        if not display:
            display = f"Foydalanuvchi {uid}"
        # Escape any special HTML chars since default parse mode is HTML
        safe_display = html.escape(display)
        lines.append(f"{idx}. {safe_display} — {cnt}")

    await message.answer("Eng yaxshi 20:\n" + "\n".join(lines))


@router.message(F.text == "🏆 Top 10 ishtirokchi")
async def on_top10_users(message: Message) -> None:
    if not await ensure_subscribed(message):
        return
    
    rows = await db.get_top_referrers(limit=10)
    if not rows:
        await message.answer("Hozircha ishtirokchilar yo'q.")
        return

    lines = ["🏆 <b>Top 10 ishtirokchi:</b>\n"]
    for idx, (uid, username, first, last, cnt) in enumerate(rows, start=1):
        display = f"@{username}" if username else (first or "")
        if not display:
            display = f"Foydalanuvchi {uid}"
        # Escape any special HTML chars since default parse mode is HTML
        safe_display = html.escape(display)
        
        # Add medals for top 3
        if idx == 1:
            medal = "🥇"
        elif idx == 2:
            medal = "🥈"
        elif idx == 3:
            medal = "🥉"
        else:
            medal = f"{idx}."
            
        lines.append(f"{medal} {safe_display} — <b>{cnt}</b> ball")

    await message.answer("\n".join(lines))


@router.message(F.text == "👥 Jami foydalanuvchilar")
async def on_total_users(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    total = await db.total_users()
    new24 = await db.new_users_last_24h()
    top_users = await db.get_top_referrers(limit=5)
    
    lines = [
        f"👥 <b>Jami foydalanuvchilar:</b> {total}",
        f"🆕 <b>Oxirgi 24 soatda:</b> {new24}",
        ""
    ]
    
    if top_users:
        lines.append("🏆 <b>Top 5 ishtirokchi:</b>")
        for idx, (uid, username, first, last, cnt) in enumerate(top_users, start=1):
            display = f"@{username}" if username else (first or f"User {uid}")
            safe_display = html.escape(display)
            lines.append(f"{idx}. {safe_display} — {cnt} ball")
    
    await message.answer("\n".join(lines))
@router.message(F.text == "📊 Ballarim")
async def on_my_points(message: Message) -> None:
    if not await ensure_subscribed(message):
        return
    points = await db.get_total_points(message.from_user.id)
    await message.answer(f"Ballaringiz: <b>{points}</b>")



@router.message(F.text == "✉️ Xabar yuborish")
async def broadcast_start(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.set_state(BroadcastForm.waiting_content)
    await message.answer("Xabaringizni yuboring. Matn yoki rasm (caption bilan). Bekor qilish uchun /cancel yuboring.")

@router.message(Command("cancel"))
async def cancel_any_state(message: Message, state: FSMContext) -> None:
    st = await state.get_state()
    if st is None:
        return
    if not is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer("Bekor qilindi.")

@router.message(StateFilter(BroadcastForm.waiting_content), F.photo)
async def broadcast_photo(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    file_id = message.photo[-1].file_id
    caption = message.caption
    ok = 0
    fail = 0
    user_ids = await db.get_all_user_ids()
    for uid in user_ids:
        try:
            await message.bot.send_photo(uid, file_id, caption=caption)
            ok += 1
        except Exception:
            fail += 1
    await message.answer(f"Yuborildi: <b>{ok}</b>, xatolik: <b>{fail}</b>")
    await state.clear()

@router.message(StateFilter(BroadcastForm.waiting_content), F.text)
async def broadcast_text(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    ok = 0
    fail = 0
    user_ids = await db.get_all_user_ids()
    for uid in user_ids:
        try:
            await message.bot.send_message(uid, message.text)
            ok += 1
        except Exception:
            fail += 1
    await message.answer(f"Yuborildi: <b>{ok}</b>, xatolik: <b>{fail}</b>")
    await state.clear()
@router.message(F.text == "🔗 Referal havolam")
async def on_my_link(message: Message) -> None:
    if not await ensure_subscribed(message):
        return
    await message.answer(f"Shaxsiy havolangiz:\n<code>{get_ref_link(message.from_user.id)}</code>")


@router.message(F.text == "📸 Instagram")
async def on_instagram(message: Message) -> None:
    url = "https://www.instagram.com/hasantuyliyev?igsh=MWVjNzNqdWFodXN2ag%3D%3D&utm_source=qr"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Instagramga o‘tish", url=url)]])
    await message.answer("Instagram sahifam:", reply_markup=kb)


@router.message(F.text == "✈️ Telegram")
async def on_telegram(message: Message) -> None:
    url = "https://t.me/hasantuyliyev"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Telegramga o‘tish", url=url)]])
    await message.answer("Telegram kanalim/akkauntim:", reply_markup=kb)


@router.message(F.text == "▶️ YouTube")
async def on_youtube(message: Message) -> None:
    url1 = "https://youtube.com/@hasantuyliyev?si=nilpp-e5YerjPQOJ"
    url2 = "https://youtube.com/@ilmsohili_tv?si=Pa52A2vFywAJQVAU"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="YouTube — Hasan Tuyliyev", url=url1)],
            [InlineKeyboardButton(text="YouTube — Ilm sohili Tv", url=url2)],
        ]
    )
    await message.answer("YouTube kanallarim:", reply_markup=kb)


@router.message(F.text == "📘 Facebook")
async def on_facebook(message: Message) -> None:
    # Taplink sahifasida alohida Facebook havolasi topilmadi.
    taplink = "https://taplink.cc/hasantuyliyev"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Taplink", url=taplink)]])
    await message.answer("Facebook havolasi hozircha mavjud emas. Taplink orqali boshqa ijtimoiy tarmoqlarga o‘ting:", reply_markup=kb)


@router.message(F.text == "👤 Hasan Tuyliyevga yozish")
async def support_start(message: Message, state: FSMContext) -> None:
    if not await ensure_subscribed(message):
        return
    await state.set_state(SupportForm.waiting_text)
    await message.answer("Iltimos, xabaringizni yozing. Hasan Tuyliyevga yuboramiz. Javobni shu chatda olasiz.")


@router.message(StateFilter(SupportForm.waiting_text), F.text)
async def support_receive(message: Message, state: FSMContext) -> None:
    user = message.from_user
    name = user.full_name or "Foydalanuvchi"
    mention = f"<a href=\"tg://user?id={user.id}\">{html.escape(name)}</a>"
    text_to_admin = (
        f"📨 Yangi xabar {mention} (ID: <code>{user.id}</code>) dan:\n\n"
        f"<b>{html.escape(message.text)}</b>\n\n"
        "Ushbu xabarga reply qilib javob yuboring."
    )
    try:
        if REPORT_CHAT_ID is not None:
            sent = await message.bot.send_message(REPORT_CHAT_ID, text_to_admin)
            support_map[(REPORT_CHAT_ID, sent.message_id)] = user.id
        else:
            for admin_id in ADMIN_IDS:
                try:
                    sent = await message.bot.send_message(admin_id, text_to_admin)
                    support_map[(admin_id, sent.message_id)] = user.id
                except Exception as e:
                    logging.warning("Admin %s ga xabar yuborilmadi: %s", admin_id, e)
    except Exception as e:
        logging.exception("Support xabarini yuborishda xatolik: %s", e)
    finally:
        await state.clear()

@router.message(F.reply_to_message, F.text)
async def support_admin_reply(message: Message) -> None:
    # Only allow admins to relay replies
    if not is_admin(message.from_user.id):
        return
    key = (message.chat.id, message.reply_to_message.message_id)
    user_id = support_map.get(key)
    if not user_id:
        return
    try:
        await message.bot.send_message(user_id, f"👨‍💼 Admin javobi:\n{html.escape(message.text)}")
        await message.answer("Javob foydalanuvchiga yuborildi.")
    except Exception as e:
        await message.answer(f"Yuborilmadi: {html.escape(str(e))}")


@router.message(Command("chatid"))
async def send_chat_id(message: Message) -> None:
    chat = message.chat
    await message.answer(
        f"Chat ID: <code>{chat.id}</code>\nTuri: <b>{chat.type}</b>\nNomi: {html.escape(chat.title or '-') }"
    )


@router.message(Command("report_here"))
async def on_report_here(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    txt = await compose_report()
    try:
        await message.bot.send_message(message.chat.id, txt)
        if message.chat.id != message.from_user.id:
            await message.answer("Hisobot shu chatga yuborildi.")
    except Exception as e:
        await message.answer(f"Hisobot yuborilmadi: {html.escape(str(e))}")


@router.message(F.text == "📣 Hisobotni yuborish")
async def on_send_report_button(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    if REPORT_CHAT_ID is None:
        await message.answer("REPORT_CHAT_ID sozlanmagan. Iltimos, .env faylida o‘rnating.")
        return
    txt = await compose_report()
    try:
        await message.bot.send_message(REPORT_CHAT_ID, txt)
        await message.answer("Hisobot guruhga yuborildi.")
    except Exception as e:
        await message.answer(f"Hisobot yuborilmadi: {html.escape(str(e))}")


@router.message(Command("report"))
async def on_report_cmd(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    if REPORT_CHAT_ID is None:
        await message.answer("REPORT_CHAT_ID sozlanmagan. Iltimos, .env faylida o‘rnating.")
        return
    txt = await compose_report()
    try:
        await message.bot.send_message(REPORT_CHAT_ID, txt)
        await message.answer("Hisobot guruhga yuborildi.")
    except Exception as e:
        await message.answer(f"Hisobot yuborilmadi: {html.escape(str(e))}")


@router.message(F.text == "📊 Google Sheets export")
async def on_google_sheets_export(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    
    try:
        # Get all users data
        users_data = await db.get_all_users_data()
        total_users = len(users_data)
        
        if not users_data:
            await message.answer("Foydalanuvchilar ma'lumotlari topilmadi.")
            return
        
        # Create CSV content
        csv_lines = [
            "User ID,Username,First Name,Last Name,Referrer ID,Joined At,Referral Count,Total Points"
        ]
        
        for user_id, username, first_name, last_name, referrer_id, joined_at, referral_count, total_points in users_data:
            # Clean data for CSV
            username_clean = (username or "").replace(",", ";")
            first_name_clean = (first_name or "").replace(",", ";")
            last_name_clean = (last_name or "").replace(",", ";")
            referrer_str = str(referrer_id) if referrer_id else ""
            
            csv_lines.append(
                f"{user_id},{username_clean},{first_name_clean},{last_name_clean},"
                f"{referrer_str},{joined_at},{referral_count},{total_points}"
            )
        
        csv_content = "\n".join(csv_lines)
        
        # Create temporary file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as temp_file:
            temp_file.write(csv_content)
            temp_file_path = temp_file.name
        
        try:
            # Send file to admin
            filename = f"users_export_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
            document = FSInputFile(temp_file_path, filename=filename)
            await message.bot.send_document(
                message.chat.id,
                document,
                caption=f"📊 <b>Barcha foydalanuvchilar ma'lumotlari</b>\n\n"
                       f"👥 Jami: <b>{total_users}</b> foydalanuvchi\n"
                       f"📅 Sana: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
                       f"💡 Bu faylni Google Sheets'ga import qilishingiz mumkin"
            )
            await message.answer("✅ Foydalanuvchilar ma'lumotlari muvaffaqiyatli eksport qilindi!")
            
        finally:
            # Clean up temporary file
            try:
                os.unlink(temp_file_path)
            except:
                pass
                
    except Exception as e:
        logging.exception("Google Sheets export error: %s", e)
        await message.answer(f"❌ Eksport qilishda xatolik yuz berdi: {html.escape(str(e))}")


@router.message(Command("clear_admin_points"))
async def clear_admin_points(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    
    try:
        cleared_count = 0
        failed_count = 0
        
        for admin_id in ADMIN_IDS:
            success = await db.clear_user_points(admin_id)
            if success:
                cleared_count += 1
            else:
                failed_count += 1
        
        await message.answer(
            f"🔄 <b>Admin ballarini tozalash natijasi:</b>\n\n"
            f"✅ Muvaffaqiyatli tozalandi: <b>{cleared_count}</b> admin\n"
            f"❌ Xatolik: <b>{failed_count}</b> admin\n\n"
            f"📊 Barcha admin ballar 0 ga qaytarildi"
        )
        
    except Exception as e:
        logging.exception("Clear admin points error: %s", e)
        await message.answer(f"❌ Admin ballarini tozalashda xatolik: {html.escape(str(e))}")


@router.message(F.text == "🎁 Sovrin matnini sozlash")
async def admin_prize_edit_start(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.set_state(PrizeForm.waiting_text)
    await message.answer("Yangi sovrinlar matnini yuboring. Bekor qilish uchun /cancel yuboring.")

@router.message(StateFilter(PrizeForm.waiting_text), F.text)
async def admin_prize_edit_save(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await db.set_setting("prize_text", message.text)
    await message.answer("Sovrinlar matni saqlandi.")

@router.message(F.text == "✅ A'zo bo'ldim")
async def on_subscribe(message: Message) -> None:
    if not await ensure_subscribed(message):
        return

@router.message(F.text == "🎯 Ballarim")
async def on_my_points_alt(message: Message) -> None:
    if not await ensure_subscribed(message):
        return
    points = await db.get_total_points(message.from_user.id)
    await message.answer(f"Ballaringiz: {points}")

@router.message(F.text == "🌐 Internetda biz")
async def on_internet_btn(message: Message) -> None:
    if not await ensure_subscribed(message):
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Taplink", url=TAPLINK_URL)]])
    await message.answer("Bizning sahifalar:", reply_markup=kb)

async def on_startup(bot: Bot) -> None:
    # Ensure DB directory exists
    os.makedirs(os.path.dirname(DATABASE_PATH) or ".", exist_ok=True)
    await db.connect()
    me = await bot.get_me()
    global BOT_USERNAME
    BOT_USERNAME = me.username
    logging.info("Bot started as @%s", BOT_USERNAME)
 
    global _report_task
    if DAILY_REPORT_ENABLED and REPORT_CHAT_ID is not None:
        async def report_loop():
            while True:
                now = datetime.now()
                target = now.replace(hour=DAILY_REPORT_HOUR, minute=DAILY_REPORT_MINUTE, second=0, microsecond=0)
                if target <= now:
                    target = target + timedelta(days=1)
                wait_seconds = (target - now).total_seconds()
                try:
                    await asyncio.sleep(wait_seconds)
                    txt = await compose_report()
                    await bot.send_message(REPORT_CHAT_ID, txt)
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logging.exception("Daily report failed: %s", e)

        _report_task = asyncio.create_task(report_loop())


async def on_shutdown(bot: Bot) -> None:
    global _report_task
    if _report_task and not _report_task.done():
        _report_task.cancel()
        try:
            await _report_task
        except Exception:
            pass
    await db.close()
    logging.info("Bot stopped.")


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)

    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())








