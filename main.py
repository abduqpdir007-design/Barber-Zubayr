import asyncio
import hashlib
import html
import logging
import os
import re
import sys
from datetime import date, timedelta
from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatMemberStatus, ParseMode
from aiogram.exceptions import TelegramConflictError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand,
    BotCommandScopeAllPrivateChats,
    BotCommandScopeChat,
    BotCommandScopeDefault,
    CallbackQuery,
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    MenuButtonCommands,
    MenuButtonDefault,
    Message,
    ReplyKeyboardMarkup,
    Update,
    User,
)

from config import BarberConfig, load_config
from database import BarberDatabase, now_tashkent

logger = logging.getLogger("zubayir_barber")
router = Router(name="zubayir_barber")

WEEKDAYS = {
    "uz": ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"],
    "ru": ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"],
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
}
MONTHS = {
    "uz": ["", "yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentyabr", "oktyabr", "noyabr", "dekabr"],
    "ru": ["", "января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"],
    "en": ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
}

UI: dict[str, dict[str, str]] = {
    "uz": {
        "choose_lang": (
            "💈 <b>BARBER 110 ZUBAYR</b> rasmiy botiga xush kelibsiz!\n"
            "Iltimos, tilni tanlang / Выберите язык / Select language:"
        ),
        "welcome": (
            "💈 <b>Assalomu alaykum! {name}</b> sartaroshining onlayn navbat botiga xush kelibsiz!\n\n"
            "✂️ Bo'sh vaqtlarni ko'rib o'zingizga qulay soatga yozilishingiz mumkin.\n"
            "📞 {name} tel: <code>{phone}</code>{ch_line}\n\n"
            "👇 Quyidagi menyudan tanlang:"
        ),
        "btn_book": "✂️ Navbatga yozilish (Bo'sh vaqtlar)",
        "btn_prices": "💰 Xizmatlar va narxlar",
        "btn_my": "📋 Mening navbatim",
        "btn_contacts": "📞 Zubayr aka & Kanal",
        "btn_lang": "🌐 Tilni o'zgartirish",
        "btn_cancel": "❌ Bekor qilish",
        "btn_share_phone": "📱 Telefon raqamimni yuborish",
        "pick_service": "✂️ <b>1-qadam: Xizmat turini tanlang:</b>",
        "pick_day": "✂️ Xizmat: <b>{srv}</b> ({price})\n\n📅 <b>2-qadam: Qaysi kunga yozilmoqchisiz?</b>",
        "pick_time": (
            "✂️ Xizmat: <b>{srv}</b> ({price})\n"
            "📅 Kun: <b>{day}</b>\n\n"
            "🕒 <b>3-qadam: Vaqtni tanlang:</b>\n"
            "🟢 — <i>Bo'sh vaqt</i>   |   🔴 🔒 — <i>Band qilingan</i>"
        ),
        "back_srv": "⬅️ Xizmatlarga qaytish",
        "back_days": "⬅️ Kunlarga qaytish",
        "free_cnt": "{n} ta bo'sh",
        "day_full": "Band",
        "slot_taken_alert": "🔴 Soat {t} allaqachon band qilingan (🔒)! Iltimos, 🟢 yashil rangdagi bo'sh vaqtni tanlang.",
        "day_full_alert": "🔴 Bu kunda barcha vaqtlar band. Boshqa kunni tanlang!",
        "ask_name": "🕒 Tanlangan vaqt: <b>{day}, soat {time}</b>\n\n👤 <b>Ismingizni kiriting</b> (yoki pastdagi tugmani bosing):",
        "ask_phone": (
            "📞 <b>Telefon raqamingizni qoldiring (majburiy):</b>\n\n"
            "<i>Kelmay qolish holatining oldini olish va Zubayr aka siz bilan bog'lana olishi uchun pastdagi tugmani bosing yoki raqamingizni yozing:</i>"
        ),
        "bad_phone": "❗️ Iltimos, to'g'ri telefon raqam kiriting (masalan: <code>+998 90 123 45 67</code> yoki pastdagi tugmani bosing):",
        "cancelled": "🏠 Navbat olish bekor qilindi.",
        "booked_ok": (
            "✅ <b>Navbatingiz muvaffaqiyatli yozildi! (#{id})</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "💈 Sartarosh: <b>{name}</b>\n"
            "✂️ Xizmat: <b>{srv}</b> ({price})\n"
            "📅 Kun: <b>{day}</b>\n"
            "🕒 Soat: <b>{time}</b>\n"
            "📞 Sizning raqamingiz: <code>{cphone}</code>\n"
            "☎️ {name} tel: <code>{bphone}</code>\n\n"
            "<i>Iltimos, o'z vaqtida keling. Mabodo kela olmasangiz, pastdagi tugma orqali oldindan bekor qiling:</i>"
        ),
        "btn_cancel_bk": "❌ Bora olmasam navbatni bekor qilish",
        "no_bookings": "📭 Sizda hozircha faol navbat yo'q.",
        "prices_title": "💈 <b>{name} — Xizmatlar va Narxlar:</b>\n━━━━━━━━━━━━━━━━━━━━",
        "btn_book_inline": "✂️ Onlayn navbatga yozilish",
        "today": "Bugun",
        "tomorrow": "Ertaga",
    },
    "ru": {
        "choose_lang": "💈 Добро пожаловать в бот <b>BARBER 110 ZUBAYR</b>!\nПожалуйста, выберите язык:",
        "welcome": (
            "💈 <b>Здравствуйте!</b> Добро пожаловать в бот онлайн-записи к барберу <b>{name}</b>!\n\n"
            "✂️ Выберите удобный день и свободное время для записи.\n"
            "📞 Тел. {name}: <code>{phone}</code>{ch_line}\n\n"
            "👇 Выберите нужный раздел:"
        ),
        "btn_book": "✂️ Записаться (Свободное время)",
        "btn_prices": "💰 Услуги и цены",
        "btn_my": "📋 Моя запись",
        "btn_contacts": "📞 Контакты и Канал",
        "btn_lang": "🌐 Сменить язык",
        "btn_cancel": "❌ Отмена",
        "btn_share_phone": "📱 Отправить мой номер телефона",
        "pick_service": "✂️ <b>Шаг 1: Выберите услугу:</b>",
        "pick_day": "✂️ Услуга: <b>{srv}</b> ({price})\n\n📅 <b>Шаг 2: Выберите день записи:</b>",
        "pick_time": (
            "✂️ Услуга: <b>{srv}</b> ({price})\n"
            "📅 День: <b>{day}</b>\n\n"
            "🕒 <b>Шаг 3: Выберите время:</b>\n"
            "🟢 — <i>Свободно</i>   |   🔴 🔒 — <i>Занято</i>"
        ),
        "back_srv": "⬅️ Назад к услугам",
        "back_days": "⬅️ Назад к датам",
        "free_cnt": "свободно: {n}",
        "day_full": "Занято",
        "slot_taken_alert": "🔴 Время {t} уже занято (🔒)! Пожалуйста, выберите 🟢 зелёное свободное время.",
        "day_full_alert": "🔴 На этот день все часы заняты. Выберите другой день!",
        "ask_name": "🕒 Выбранное время: <b>{day}, в {time}</b>\n\n👤 <b>Введите ваше имя</b> (или нажмите кнопку ниже):",
        "ask_phone": (
            "📞 <b>Оставьте ваш номер телефона (обязательно):</b>\n\n"
            "<i>Нажмите кнопку ниже или напишите номер вручную для подтверждения записи:</i>"
        ),
        "bad_phone": "❗️ Пожалуйста, введите корректный номер телефона (например: <code>+998 90 123 45 67</code>):",
        "cancelled": "🏠 Запись отменена.",
        "booked_ok": (
            "✅ <b>Вы успешно записаны! (#{id})</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "💈 Барбер: <b>{name}</b>\n"
            "✂️ Услуга: <b>{srv}</b> ({price})\n"
            "📅 День: <b>{day}</b>\n"
            "🕒 Время: <b>{time}</b>\n"
            "📞 Ваш номер: <code>{cphone}</code>\n"
            "☎️ Тел. барбера: <code>{bphone}</code>\n\n"
            "<i>Если ваши планы изменятся, пожалуйста, отмените запись заранее кнопкой ниже:</i>"
        ),
        "btn_cancel_bk": "❌ Отменить запись",
        "no_bookings": "📭 У вас пока нет активных записей.",
        "prices_title": "💈 <b>{name} — Услуги и цены:</b>\n━━━━━━━━━━━━━━━━━━━━",
        "btn_book_inline": "✂️ Записаться онлайн",
        "today": "Сегодня",
        "tomorrow": "Завтра",
    },
    "en": {
        "choose_lang": "💈 Welcome to <b>BARBER 110 ZUBAYR</b>!\nPlease select your language:",
        "welcome": (
            "💈 <b>Welcome!</b> Book your appointment online with <b>{name}</b>!\n\n"
            "✂️ Check live available slots and reserve your time in seconds.\n"
            "📞 Phone: <code>{phone}</code>{ch_line}\n\n"
            "👇 Choose an option below:"
        ),
        "btn_book": "✂️ Book Appointment (Free Slots)",
        "btn_prices": "💰 Services & Prices",
        "btn_my": "📋 My Booking",
        "btn_contacts": "📞 Contacts & Channel",
        "btn_lang": "🌐 Change Language",
        "btn_cancel": "❌ Cancel",
        "btn_share_phone": "📱 Share My Phone Number",
        "pick_service": "✂️ <b>Step 1: Choose a service:</b>",
        "pick_day": "✂️ Service: <b>{srv}</b> ({price})\n\n📅 <b>Step 2: Choose a day:</b>",
        "pick_time": (
            "✂️ Service: <b>{srv}</b> ({price})\n"
            "📅 Date: <b>{day}</b>\n\n"
            "🕒 <b>Step 3: Choose a time slot:</b>\n"
            "🟢 — <i>Available</i>   |   🔴 🔒 — <i>Booked</i>"
        ),
        "back_srv": "⬅️ Back to services",
        "back_days": "⬅️ Back to days",
        "free_cnt": "{n} open",
        "day_full": "Full",
        "slot_taken_alert": "🔴 {t} is already booked (🔒)! Please pick a 🟢 green available time slot.",
        "day_full_alert": "🔴 All slots on this day are booked. Please pick another day!",
        "ask_name": "🕒 Selected slot: <b>{day} at {time}</b>\n\n👤 <b>Enter your name</b> (or tap below):",
        "ask_phone": (
            "📞 <b>Please leave your phone number (required):</b>\n\n"
            "<i>Tap the button below or type your phone number to confirm your booking:</i>"
        ),
        "bad_phone": "❗️ Please enter a valid phone number (e.g. <code>+998 90 123 45 67</code>):",
        "cancelled": "🏠 Booking cancelled.",
        "booked_ok": (
            "✅ <b>Your appointment is confirmed! (#{id})</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "💈 Barber: <b>{name}</b>\n"
            "✂️ Service: <b>{srv}</b> ({price})\n"
            "📅 Date: <b>{day}</b>\n"
            "🕒 Time: <b>{time}</b>\n"
            "📞 Your phone: <code>{cphone}</code>\n"
            "☎️ Barber phone: <code>{bphone}</code>\n\n"
            "<i>If you cannot make it, please cancel in advance using the button below:</i>"
        ),
        "btn_cancel_bk": "❌ Cancel appointment",
        "no_bookings": "📭 You have no active appointments.",
        "prices_title": "💈 <b>{name} — Services & Prices:</b>\n━━━━━━━━━━━━━━━━━━━━",
        "btn_book_inline": "✂️ Book Online Now",
        "today": "Today",
        "tomorrow": "Tomorrow",
    },
}


class BookingSG(StatesGroup):
    waiting_name = State()
    waiting_phone = State()


class AdminSG(StatesGroup):
    waiting_phone = State()
    waiting_channel = State()
    waiting_work_slots = State()
    waiting_new_admin = State()


def human_date(date_str: str, lang: str = "uz") -> str:
    lg = lang if lang in {"uz", "ru", "en"} else "uz"
    today = now_tashkent().date()
    try:
        y, m, d = (int(x) for x in date_str.split("-"))
        dt = date(y, m, d)
    except Exception:
        return date_str
    wd = WEEKDAYS[lg][dt.weekday()]
    label = f"{d} {MONTHS[lg][m]} ({wd})" if lg != "uz" else f"{d}-{MONTHS['uz'][m]} ({wd})"
    if dt == today:
        return f"{UI[lg]['today']}, {label}"
    if dt == today + timedelta(days=1):
        return f"{UI[lg]['tomorrow']}, {label}"
    return label


def clean_phone_number(raw: str) -> str | None:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 9:
        return f"+998 {digits[:2]} {digits[2:5]} {digits[5:7]} {digits[7:9]}"
    if len(digits) == 12 and digits.startswith("998"):
        d = digits[3:]
        return f"+998 {d[:2]} {d[2:5]} {d[5:7]} {d[7:9]}"
    if 10 <= len(digits) <= 15:
        return f"+{digits}"
    return None


def lang_picker_inline() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🇺🇿 O'zbek tili", callback_data="lang:uz")],
            [InlineKeyboardButton(text="🇷🇺 Русский язык", callback_data="lang:ru")],
            [InlineKeyboardButton(text="🇬🇧 English", callback_data="lang:en")],
        ]
    )


def client_main_menu(lang: str = "uz") -> ReplyKeyboardMarkup:
    t = UI.get(lang, UI["uz"])
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t["btn_book"])],
            [KeyboardButton(text=t["btn_prices"]), KeyboardButton(text=t["btn_my"])],
            [KeyboardButton(text=t["btn_contacts"]), KeyboardButton(text=t["btn_lang"])],
        ],
        resize_keyboard=True,
    )


def phone_share_keyboard(lang: str, saved_phone: str = "") -> ReplyKeyboardMarkup:
    t = UI.get(lang, UI["uz"])
    rows: list[list[KeyboardButton]] = [
        [KeyboardButton(text=t["btn_share_phone"], request_contact=True)]
    ]
    if saved_phone:
        rows.append([KeyboardButton(text=f"✅ {saved_phone}")])
    rows.append([KeyboardButton(text=t["btn_cancel"])])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, one_time_keyboard=True)


def match_menu_action(text: str) -> tuple[str, str] | None:
    stripped = (text or "").strip()
    keys = {
        "btn_book": "book",
        "btn_prices": "prices",
        "btn_my": "my",
        "btn_contacts": "contacts",
        "btn_lang": "lang",
        "btn_cancel": "cancel",
    }
    for lg, d in UI.items():
        for k, act in keys.items():
            if stripped == d.get(k):
                return act, lg
    return None


def srv_title_price(srv: dict, lang: str) -> tuple[str, str]:
    lg = lang if lang in {"uz", "ru", "en"} else "uz"
    return str(srv[f"title_{lg}"]), str(srv[f"price_{lg}"])


async def check_and_sync_admin(
    user: User | None, config: BarberConfig, db: BarberDatabase, bot: Bot | None = None
) -> bool:
    if not user:
        return False
    uname = (user.username or "").strip().lstrip("@")
    is_adm = (
        user.id in config.admin_ids
        or (uname and uname.lower() in {u.lower() for u in config.admin_usernames})
        or await db.is_admin(user.id, uname)
    )
    if is_adm:
        await db.register_admin(user.id, uname, user.full_name or "")
        if bot is not None:
            try:
                await bot.set_my_commands(
                    commands=[
                        BotCommand(command="start", description="✂️ Asosiy menyu"),
                        BotCommand(command="admin", description="👑 Zubayr aka boshqaruv paneli"),
                    ],
                    scope=BotCommandScopeChat(chat_id=user.id),
                )
                await bot.set_chat_menu_button(chat_id=user.id, menu_button=MenuButtonCommands())
            except Exception:
                pass
        return True
    return False


async def notify_all_barber_admins(
    bot: Bot,
    db: BarberDatabase,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    for aid in await db.get_all_admin_ids():
        if aid <= 0:
            continue
        try:
            await bot.send_message(chat_id=aid, text=text, reply_markup=reply_markup)
        except Exception as exc:
            logger.debug("Admin (%s) xabar yuborish xatosi: %s", aid, exc)


async def get_barber_profile(db: BarberDatabase, config: BarberConfig) -> dict[str, str]:
    phone = await db.get_setting("barber_phone", config.default_phone)
    channel = await db.get_setting("barber_channel", config.default_channel)
    channel_id = await db.get_setting("barber_channel_id", "")
    return {
        "name": config.barber_name,
        "phone": phone,
        "channel": channel,
        "channel_id": channel_id,
    }


def _channel_url(raw_ch: str) -> str:
    c = raw_ch.strip()
    if not c:
        return ""
    if c.startswith("https://t.me/") or c.startswith("http://t.me/"):
        return c
    return f"https://t.me/{c.lstrip('@')}"


# ==================== KANAL AVTO-ULASH ====================
@router.my_chat_member()
async def on_bot_channel_admin(
    event: ChatMemberUpdated, bot: Bot, db: BarberDatabase
) -> None:
    if event.chat.type != "channel":
        return
    if event.new_chat_member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
        await db.set_setting("barber_channel_id", str(event.chat.id))
        if event.chat.username:
            await db.set_setting("barber_channel", f"@{event.chat.username}")
        await notify_all_barber_admins(
            bot,
            db,
            f"✅ <b>«{html.escape(event.chat.title or 'Kanal')}»</b> Telegram kanali botga ulandi!",
        )


@router.channel_post()
async def on_channel_post(message: Message, db: BarberDatabase) -> None:
    await db.set_setting("barber_channel_id", str(message.chat.id))
    if message.chat.username:
        await db.set_setting("barber_channel", f"@{message.chat.username}")


# ==================== 1. /START VA 3 TA TIL TANLASH ====================
async def _send_welcome(target_msg: Message, lang: str, db: BarberDatabase, config: BarberConfig) -> None:
    prof = await get_barber_profile(db, config)
    ch_url = _channel_url(prof["channel"])
    ch_line = (
        f"\n📢 Telegram: <a href='{html.escape(ch_url)}'>{html.escape(prof['channel'])}</a>"
        if ch_url
        else ""
    )
    t = UI.get(lang, UI["uz"])
    await target_msg.answer(
        t["welcome"].format(
            name=html.escape(prof["name"]),
            phone=html.escape(prof["phone"]),
            ch_line=ch_line,
        ),
        reply_markup=client_main_menu(lang),
        disable_web_page_preview=True,
    )


@router.message(CommandStart(), F.chat.type == "private")
async def cmd_start(
    message: Message,
    bot: Bot,
    db: BarberDatabase,
    config: BarberConfig,
    state: FSMContext,
) -> None:
    await state.clear()
    if not message.from_user:
        return
    await db.upsert_client(
        message.from_user.id,
        message.from_user.full_name or "",
        message.from_user.username or "",
    )
    await check_and_sync_admin(message.from_user, config, db, bot=bot)

    saved_lang = await db.get_client_lang(message.from_user.id)
    if not saved_lang:
        await message.answer(
            UI["uz"]["choose_lang"],
            reply_markup=lang_picker_inline(),
        )
        return

    await _send_welcome(message, saved_lang, db, config)


@router.callback_query(F.data.startswith("lang:"))
async def cb_pick_language(
    callback: CallbackQuery, db: BarberDatabase, config: BarberConfig, state: FSMContext
) -> None:
    await state.clear()
    lg = callback.data.split(":", 1)[1]
    if lg not in {"uz", "ru", "en"}:
        lg = "uz"
    await db.set_client_lang(callback.from_user.id, lg)
    await callback.answer()
    if callback.message:
        try:
            await callback.message.delete()
        except Exception:
            pass
        await _send_welcome(callback.message, lg, db, config)


# ==================== 2. XIZMAT TANLASH -> KUN -> 🟢 BO'SH / 🔴 BAND SOATLAR -> TELEFON QOLDIRISH ====================
async def _show_services_picker(
    target_msg: Message, user_id: int, db: BarberDatabase, edit: bool = False
) -> None:
    lang = (await db.get_client_lang(user_id)) or "uz"
    services = await db.get_services()
    rows: list[list[InlineKeyboardButton]] = []
    for s in services:
        title, price = srv_title_price(s, lang)
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"✂️ {title} — {price}",
                    callback_data=f"bksrv:{s['id']}",
                )
            ]
        )
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    txt = UI[lang]["pick_service"]
    if edit:
        await target_msg.edit_text(txt, reply_markup=kb)
    else:
        await target_msg.answer(txt, reply_markup=kb)


@router.callback_query(F.data == "bk_start")
async def cb_start_booking_inline(
    callback: CallbackQuery, db: BarberDatabase, state: FSMContext
) -> None:
    await state.clear()
    await callback.answer()
    if callback.message:
        await _show_services_picker(callback.message, callback.from_user.id, db, edit=False)


@router.callback_query(F.data == "bk_back_srv")
async def cb_back_srv(callback: CallbackQuery, db: BarberDatabase) -> None:
    await callback.answer()
    if callback.message:
        await _show_services_picker(callback.message, callback.from_user.id, db, edit=True)


@router.callback_query(F.data.startswith("bksrv:"))
async def cb_pick_service(callback: CallbackQuery, db: BarberDatabase) -> None:
    lang = (await db.get_client_lang(callback.from_user.id)) or "uz"
    t = UI[lang]
    srv_id = int(callback.data.split(":", 1)[1])
    srv = await db.get_service(srv_id)
    if not srv:
        await callback.answer("Error", show_alert=True)
        return

    title, price = srv_title_price(srv, lang)
    today = now_tashkent().date()
    rows: list[list[InlineKeyboardButton]] = []
    for offset in range(7):
        d_obj = today + timedelta(days=offset)
        d_str = d_obj.strftime("%Y-%m-%d")
        free = await db.get_free_slots_for_date(d_str)
        lbl = human_date(d_str, lang)
        if free:
            cnt_txt = t["free_cnt"].format(n=len(free))
            btn_txt = f"🟢 {lbl} — {cnt_txt}"
            cb_d = f"bkday:{srv_id}:{d_str}"
        else:
            btn_txt = f"🔴 {lbl} — {t['day_full']}"
            cb_d = "bkfull"
        rows.append([InlineKeyboardButton(text=btn_txt, callback_data=cb_d)])

    rows.append([InlineKeyboardButton(text=t["back_srv"], callback_data="bk_back_srv")])
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            t["pick_day"].format(srv=html.escape(title), price=html.escape(price)),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )


@router.callback_query(F.data == "bkfull")
async def cb_day_full(callback: CallbackQuery, db: BarberDatabase) -> None:
    lang = (await db.get_client_lang(callback.from_user.id)) or "uz"
    await callback.answer(UI[lang]["day_full_alert"], show_alert=True)


@router.callback_query(F.data.startswith("bktaken:"))
async def cb_slot_already_taken(callback: CallbackQuery, db: BarberDatabase) -> None:
    lang = (await db.get_client_lang(callback.from_user.id)) or "uz"
    t_str = callback.data.split(":", 1)[1]
    await callback.answer(
        UI[lang]["slot_taken_alert"].format(t=t_str),
        show_alert=True,
    )


@router.callback_query(F.data.startswith("bkday:"))
async def cb_pick_day(callback: CallbackQuery, db: BarberDatabase) -> None:
    lang = (await db.get_client_lang(callback.from_user.id)) or "uz"
    t = UI[lang]
    _, srv_s, d_str = callback.data.split(":")
    srv_id = int(srv_s)
    srv = await db.get_service(srv_id)
    slots_status = await db.get_day_slots_status(d_str)
    if not srv or not slots_status:
        await callback.answer(t["day_full_alert"], show_alert=True)
        return

    title, price = srv_title_price(srv, lang)
    rows: list[list[InlineKeyboardButton]] = []
    cur_row: list[InlineKeyboardButton] = []
    for t_str, status in slots_status:
        if status == "free":
            # Bo'sh vaqt — yashil 🟢
            cur_row.append(
                InlineKeyboardButton(
                    text=f"🟢 {t_str}",
                    callback_data=f"bktm:{srv_id}:{d_str}:{t_str}",
                )
            )
        else:
            # Yozilgan (band) vaqt — qizil 🔴 va qulf 🔒 bilan aniq ko'rinib turadi!
            cur_row.append(
                InlineKeyboardButton(
                    text=f"🔴 {t_str} 🔒",
                    callback_data=f"bktaken:{t_str}",
                )
            )
        if len(cur_row) == 3:
            rows.append(cur_row)
            cur_row = []
    if cur_row:
        rows.append(cur_row)

    rows.append([InlineKeyboardButton(text=t["back_days"], callback_data=f"bksrv:{srv_id}")])
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            t["pick_time"].format(
                srv=html.escape(title),
                price=html.escape(price),
                day=html.escape(human_date(d_str, lang)),
            ),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )


@router.callback_query(F.data.startswith("bktm:"))
async def cb_pick_time_slot(
    callback: CallbackQuery, db: BarberDatabase, state: FSMContext
) -> None:
    lang = (await db.get_client_lang(callback.from_user.id)) or "uz"
    t = UI[lang]
    parts = callback.data.split(":", 3)
    srv_id = int(parts[1])
    d_str = parts[2]
    t_str = parts[3]

    free = await db.get_free_slots_for_date(d_str)
    if t_str not in free:
        await callback.answer(t["slot_taken_alert"].format(t=t_str), show_alert=True)
        return

    client = await db.upsert_client(
        callback.from_user.id,
        callback.from_user.full_name or "",
        callback.from_user.username or "",
    )
    await state.update_data(
        srv_id=srv_id,
        book_date=d_str,
        book_time=t_str,
        lang=lang,
        saved_phone=client.get("phone") or "",
    )
    await state.set_state(BookingSG.waiting_name)
    await callback.answer()
    if callback.message:
        default_name = (callback.from_user.full_name or "").strip()
        kb_rows = []
        if default_name:
            kb_rows.append([KeyboardButton(text=default_name)])
        kb_rows.append([KeyboardButton(text=t["btn_cancel"])])
        await callback.message.answer(
            t["ask_name"].format(
                day=html.escape(human_date(d_str, lang)),
                time=html.escape(t_str),
            ),
            reply_markup=ReplyKeyboardMarkup(keyboard=kb_rows, resize_keyboard=True, one_time_keyboard=True),
        )


@router.message(BookingSG.waiting_name, F.chat.type == "private")
async def step_booking_name(message: Message, db: BarberDatabase, state: FSMContext) -> None:
    data = await state.get_data()
    lang = data.get("lang") or (await db.get_client_lang(message.from_user.id)) or "uz"
    t = UI[lang]
    txt = (message.text or "").strip()
    act = match_menu_action(txt)
    if not txt or (act and act[0] == "cancel"):
        await state.clear()
        await message.answer(t["cancelled"], reply_markup=client_main_menu(lang))
        return
    await state.update_data(client_name=txt[:80])
    await state.set_state(BookingSG.waiting_phone)
    await message.answer(
        t["ask_phone"],
        reply_markup=phone_share_keyboard(lang, data.get("saved_phone", "")),
    )


@router.message(BookingSG.waiting_phone, F.chat.type == "private")
async def step_booking_phone_and_save(
    message: Message,
    bot: Bot,
    db: BarberDatabase,
    config: BarberConfig,
    state: FSMContext,
) -> None:
    data = await state.get_data()
    lang = data.get("lang") or "uz"
    t = UI[lang]
    raw_txt = (message.text or "").strip()
    act = match_menu_action(raw_txt)
    if act and act[0] == "cancel":
        await state.clear()
        await message.answer(t["cancelled"], reply_markup=client_main_menu(lang))
        return

    phone: str | None = None
    if message.contact and message.contact.phone_number:
        phone = clean_phone_number(message.contact.phone_number)
    elif raw_txt:
        phone = clean_phone_number(raw_txt.removeprefix("✅").strip())

    if not phone:
        await message.answer(
            t["bad_phone"],
            reply_markup=phone_share_keyboard(lang, data.get("saved_phone", "")),
        )
        return

    await state.clear()
    if not message.from_user:
        return

    srv_id = int(data["srv_id"])
    srv = await db.get_service(srv_id)
    if not srv:
        await message.answer(t["cancelled"], reply_markup=client_main_menu(lang))
        return

    srv_title_client, srv_price_client = srv_title_price(srv, lang)
    srv_title_uz, srv_price_uz = srv_title_price(srv, "uz")

    c_name = data["client_name"]
    b_date = data["book_date"]
    b_time = data["book_time"]

    await db.upsert_client(
        message.from_user.id,
        c_name,
        message.from_user.username or "",
        phone,
    )

    booking_id = await db.create_booking(
        client_id=message.from_user.id,
        client_name=c_name,
        client_phone=phone,
        service_title=srv_title_uz,
        service_price=srv_price_uz,
        book_date=b_date,
        book_time=b_time,
    )
    if booking_id is None:
        await message.answer(
            t["slot_taken_alert"].format(t=b_time),
            reply_markup=client_main_menu(lang),
        )
        await _show_services_picker(message, message.from_user.id, db, edit=False)
        return

    prof = await get_barber_profile(db, config)
    cancel_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t["btn_cancel_bk"],
                    callback_data=f"cl_canc:{booking_id}",
                )
            ]
        ]
    )
    await message.answer(
        t["booked_ok"].format(
            id=booking_id,
            name=html.escape(prof["name"]),
            srv=html.escape(srv_title_client),
            price=html.escape(srv_price_client),
            day=html.escape(human_date(b_date, lang)),
            time=html.escape(b_time),
            cphone=html.escape(phone),
            bphone=html.escape(prof["phone"]),
        ),
        reply_markup=client_main_menu(lang),
    )
    await message.answer("👇", reply_markup=cancel_kb)

    # Zubayr akaga va adminga o'zbek tilida barcha ma'lumot + mijoz telefoni boradi!
    u_tag = f" (@{html.escape(message.from_user.username)})" if message.from_user.username else ""
    adm_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Yakunlandi",
                    callback_data=f"adm_bk:done:{booking_id}",
                ),
                InlineKeyboardButton(
                    text="❌ Bekor qilish (joyni ochish)",
                    callback_data=f"adm_bk:cancel:{booking_id}",
                ),
            ]
        ]
    )
    await notify_all_barber_admins(
        bot,
        db,
        text=(
            f"🆕 <b>YANGI MIJOZ YOZILDI! (#{booking_id})</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"✂️ Xizmat: <b>{html.escape(srv_title_uz)}</b> ({html.escape(srv_price_uz)})\n"
            f"📅 Kun: <b>{html.escape(human_date(b_date, 'uz'))}</b>\n"
            f"🕒 Soat: <b>{html.escape(b_time)}</b>\n"
            f"👤 Mijoz: <a href='tg://user?id={message.from_user.id}'>{html.escape(c_name)}</a>{u_tag}\n"
            f"📞 Mijoz tel: <code>{html.escape(phone)}</code>"
        ),
        reply_markup=adm_kb,
    )


# ==================== 3. MIJOZ BEKOR QILISHI VA TASDIQLASHI ====================
@router.callback_query(F.data.startswith("cl_ok:"))
async def cb_client_confirm_coming(
    callback: CallbackQuery, bot: Bot, db: BarberDatabase
) -> None:
    bid = int(callback.data.split(":", 1)[1])
    row = await db.get_booking(bid)
    if not row or row["status"] != "active":
        await callback.answer("OK", show_alert=True)
        return
    await callback.answer("✅", show_alert=True)
    if callback.message:
        try:
            await callback.message.edit_text(f"✅ <b>{html.escape(row['book_time'])} — OK!</b>")
        except Exception:
            pass
    await notify_all_barber_admins(
        bot,
        db,
        f"✅ Mijoz <b>{html.escape(row['client_name'])}</b> (<code>{html.escape(row['client_phone'])}</code>) "
        f"soat <b>{html.escape(row['book_time'])}</b> ga kelishini tasdiqladi!",
    )


@router.callback_query(F.data.startswith("cl_canc:"))
async def cb_client_cancel_booking(
    callback: CallbackQuery, bot: Bot, db: BarberDatabase
) -> None:
    bid = int(callback.data.split(":", 1)[1])
    row = await db.get_booking(bid)
    if not row or row["client_id"] != callback.from_user.id or row["status"] != "active":
        await callback.answer("⚠️", show_alert=True)
        return

    await db.update_booking_status(bid, "cancelled_by_client")
    await callback.answer("✅", show_alert=True)
    if callback.message:
        try:
            await callback.message.edit_text(f"❌ #{bid} ({html.escape(row['book_time'])})")
        except Exception:
            pass

    await notify_all_barber_admins(
        bot,
        db,
        f"🔄 Mijoz <b>{html.escape(row['client_name'])}</b> (<code>{html.escape(row['client_phone'])}</code>) "
        f"<b>{html.escape(human_date(row['book_date'], 'uz'))} soat {html.escape(row['book_time'])}</b> dagi navbatini bekor qildi — <b>bu soat yana 🟢 BO'SH!</b>",
    )


# ==================== 4. ZUBAYR AKA BOSHQARUV PANELI (/ADMIN) ====================
def admin_dashboard_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📅 Bugungi yozilganlar", callback_data="adm:day:0"),
                InlineKeyboardButton(text="📆 Ertangi yozilganlar", callback_data="adm:day:1"),
            ],
            [
                InlineKeyboardButton(text="⏸ Soatni band qilish / Dam olish", callback_data="adm:busy_menu"),
            ],
            [
                InlineKeyboardButton(text="📢 Telegram kanalni ulash", callback_data="adm:set_ch"),
                InlineKeyboardButton(text="📢 Kanalga bo'sh vaqt chiqarish", callback_data="adm:post_free"),
            ],
            [
                InlineKeyboardButton(text="📞 Tel raqamni o'zgartirish", callback_data="adm:set_phone"),
                InlineKeyboardButton(text="🕒 Ish soatlarini sozlash", callback_data="adm:set_slots"),
            ],
            [
                InlineKeyboardButton(text="👤 Zubayr akani Admin qilish", callback_data="adm:add_admin"),
            ],
        ]
    )


@router.message(Command("admin", "panel"), F.chat.type == "private")
async def cmd_barber_admin(
    message: Message, bot: Bot, db: BarberDatabase, config: BarberConfig, state: FSMContext
) -> None:
    if not await check_and_sync_admin(message.from_user, config, db, bot=bot):
        return
    await state.clear()
    prof = await get_barber_profile(db, config)
    today_s = now_tashkent().strftime("%Y-%m-%d")
    rows = await db.get_bookings_for_date(today_s)
    active_c = sum(1 for r in rows if r["status"] == "active")
    await message.answer(
        f"👑 <b>{html.escape(prof['name'])} — Boshqaruv Paneli</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📞 Zubayr aka tel: <code>{html.escape(prof['phone'])}</code>\n"
        f"📢 Telegram kanal: <b>{html.escape(prof['channel'] or 'Hali ulanmagan')}</b>\n"
        f"📅 Bugun yozilgan mijozlar: <b>{active_c} ta</b>",
        reply_markup=admin_dashboard_kb(),
    )


@router.callback_query(F.data.startswith("adm_bk:"))
async def cb_admin_booking_action(
    callback: CallbackQuery, bot: Bot, db: BarberDatabase, config: BarberConfig
) -> None:
    if not await check_and_sync_admin(callback.from_user, config, db, bot=bot):
        await callback.answer("⛔️", show_alert=True)
        return
    _, act, bid_s = callback.data.split(":")
    bid = int(bid_s)
    row = await db.get_booking(bid)
    if not row:
        await callback.answer("Topilmadi.", show_alert=True)
        return

    if act == "done":
        await db.update_booking_status(bid, "completed")
        await callback.answer("✅ Yakunlandi!", show_alert=True)
    elif act == "cancel":
        await db.update_booking_status(bid, "cancelled_by_barber")
        await callback.answer("❌ Bekor qilindi va soat yana 🟢 bo'shatildi!", show_alert=True)
        if row["client_id"] > 0:
            prof = await get_barber_profile(db, config)
            try:
                await bot.send_message(
                    chat_id=row["client_id"],
                    text=(
                        f"⚠️ Uzr, <b>{html.escape(human_date(row['book_date'], 'uz'))} soat {html.escape(row['book_time'])}</b> dagi navbatingiz "
                        f"bekor qilindi. Boshqa bo'sh vaqt tanlashingiz yoki <code>{html.escape(prof['phone'])}</code> ga qo'ng'iroq qilishingiz mumkin."
                    ),
                )
            except Exception:
                pass

    if callback.message:
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass


@router.callback_query(F.data.startswith("adm:day:"))
async def cb_admin_view_day_schedule(
    callback: CallbackQuery, bot: Bot, db: BarberDatabase, config: BarberConfig
) -> None:
    if not await check_and_sync_admin(callback.from_user, config, db, bot=bot):
        return
    offset = int(callback.data.split(":")[2])
    d_str = (now_tashkent().date() + timedelta(days=offset)).strftime("%Y-%m-%d")
    rows = await db.get_bookings_for_date(d_str)
    free = await db.get_free_slots_for_date(d_str)
    await callback.answer()
    if not callback.message:
        return

    lines = [f"📅 <b>{html.escape(human_date(d_str, 'uz'))} jadvali:</b>\n━━━━━━━━━━━━━━━━━━━━"]
    if not rows:
        lines.append("📭 Hozircha yozilgan mijoz yo'q.")
    else:
        for r in rows:
            st = "🔴 Band" if r["status"] == "busy_manual" else ("✔️ Yakunlangan" if r["status"] == "completed" else "🕒 Kutilyapti")
            srv_info = f" | {html.escape(r['service_title'])}" if r.get("service_title") else ""
            lines.append(
                f"• <b>{html.escape(r['book_time'])}</b> — {html.escape(r['client_name'])}{srv_info} | 📞 <code>{html.escape(r['client_phone'])}</code> [{st}]"
            )
    lines.append(f"\n🟢 <b>Bo'sh soatlar ({len(free)} ta):</b> " + (", ".join(free) if free else "Yo'q"))
    await callback.message.answer("\n".join(lines))


@router.callback_query(F.data == "adm:busy_menu")
async def cb_admin_busy_menu(
    callback: CallbackQuery, bot: Bot, db: BarberDatabase, config: BarberConfig
) -> None:
    if not await check_and_sync_admin(callback.from_user, config, db, bot=bot):
        return
    today = now_tashkent().date()
    rows: list[list[InlineKeyboardButton]] = []
    for offset in range(3):
        d_str = (today + timedelta(days=offset)).strftime("%Y-%m-%d")
        is_blk = await db.is_day_blocked(d_str)
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🕒 Soat yopish: {human_date(d_str, 'uz')}",
                    callback_data=f"adm_bday:{d_str}",
                ),
                InlineKeyboardButton(
                    text=("🟢 Kunni ochish" if is_blk else "🔴 Dam olish kuni"),
                    callback_data=f"adm_tday:{d_str}",
                ),
            ]
        )
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            "⏸ <b>Soatni 🔴 band qilish yoki dam olish kuni belgilash:</b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )


@router.callback_query(F.data.startswith("adm_tday:"))
async def cb_admin_toggle_day(
    callback: CallbackQuery, bot: Bot, db: BarberDatabase, config: BarberConfig
) -> None:
    if not await check_and_sync_admin(callback.from_user, config, db, bot=bot):
        return
    d_str = callback.data.split(":", 1)[1]
    now_blk = await db.toggle_block_day(d_str)
    await callback.answer(
        f"🔴 {human_date(d_str, 'uz')} yopildi!" if now_blk else f"🟢 {human_date(d_str, 'uz')} ochildi!",
        show_alert=True,
    )


@router.callback_query(F.data.startswith("adm_bday:"))
async def cb_admin_pick_slot_to_block(
    callback: CallbackQuery, bot: Bot, db: BarberDatabase, config: BarberConfig
) -> None:
    if not await check_and_sync_admin(callback.from_user, config, db, bot=bot):
        return
    d_str = callback.data.split(":", 1)[1]
    free = await db.get_free_slots_for_date(d_str)
    if not free:
        await callback.answer("Bu kunda bo'sh soat yo'q.", show_alert=True)
        return
    rows: list[list[InlineKeyboardButton]] = []
    cur: list[InlineKeyboardButton] = []
    for t_s in free:
        cur.append(InlineKeyboardButton(text=f"🔴 {t_s} yopish", callback_data=f"adm_bslot:{d_str}:{t_s}"))
        if len(cur) == 3:
            rows.append(cur)
            cur = []
    if cur:
        rows.append(cur)
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            f"🕒 <b>{html.escape(human_date(d_str, 'uz'))}</b> — qaysi soatni 🔴 band qilamiz?",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )


@router.callback_query(F.data.startswith("adm_bslot:"))
async def cb_admin_lock_slot(
    callback: CallbackQuery, bot: Bot, db: BarberDatabase, config: BarberConfig
) -> None:
    if not await check_and_sync_admin(callback.from_user, config, db, bot=bot):
        return
    parts = callback.data.split(":", 2)
    d_str, t_str = parts[1], parts[2]
    await db.create_booking(
        client_id=0,
        client_name="Band (Zubayr aka)",
        client_phone="-",
        service_title="Band",
        service_price="",
        book_date=d_str,
        book_time=t_str,
        status="busy_manual",
    )
    await callback.answer(f"🔴 {t_str} band qilindi (🔒)!", show_alert=True)


@router.callback_query(F.data == "adm:post_free")
async def cb_admin_post_free_to_channel(
    callback: CallbackQuery, bot: Bot, db: BarberDatabase, config: BarberConfig
) -> None:
    if not await check_and_sync_admin(callback.from_user, config, db, bot=bot):
        return
    prof = await get_barber_profile(db, config)
    target_ch = prof["channel_id"] or prof["channel"]
    if not target_ch:
        await callback.answer(
            "Avval «📢 Telegram kanalni ulash» tugmasidan kanalni kiriting va botni kanalga Admin qiling!",
            show_alert=True,
        )
        return

    today_s = now_tashkent().date().strftime("%Y-%m-%d")
    tom_s = (now_tashkent().date() + timedelta(days=1)).strftime("%Y-%m-%d")
    free_today = await db.get_free_slots_for_date(today_s)
    free_tom = await db.get_free_slots_for_date(tom_s)
    me = await bot.get_me()

    post = (
        f"💈 <b>BARBER 110 ZUBAYR — Bo'sh vaqtlar:</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📅 <b>Bugun:</b> " + (", ".join(f"🟢 {x}" for x in free_today) if free_today else "🔴 Band") + "\n"
        f"📆 <b>Ertaga:</b> " + (", ".join(f"🟢 {x}" for x in free_tom) if free_tom else "🔴 Band") + "\n\n"
        f"📞 Tel: <code>{html.escape(prof['phone'])}</code>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✂️ Onlayn navbatga yozilish",
                    url=f"https://t.me/{me.username}?start=book",
                )
            ]
        ]
    )
    try:
        ch_ref = int(target_ch) if target_ch.lstrip("-").isdigit() else ("@" + target_ch.lstrip("@").split("/")[-1])
        await bot.send_message(chat_id=ch_ref, text=post, reply_markup=kb)
        await callback.answer("✅ Kanalga bo'sh vaqtlar joylandi!", show_alert=True)
    except Exception as exc:
        await callback.answer(f"Xatolik (bot kanalda Admin ekanini tekshiring): {str(exc)[:120]}", show_alert=True)


@router.callback_query(F.data == "adm:set_phone")
async def cb_adm_set_phone(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminSG.waiting_phone)
    await callback.answer()
    if callback.message:
        await callback.message.answer("📞 <b>Zubayr akaning yangi telefon raqamini yozing:</b>")


@router.message(AdminSG.waiting_phone, F.chat.type == "private")
async def step_adm_save_phone(
    message: Message, bot: Bot, db: BarberDatabase, config: BarberConfig, state: FSMContext
) -> None:
    if not await check_and_sync_admin(message.from_user, config, db, bot=bot) or not message.text:
        return
    await state.clear()
    await db.set_setting("barber_phone", message.text.strip())
    await message.answer(f"✅ Telefon raqam yangilandi: <code>{html.escape(message.text.strip())}</code>")


@router.callback_query(F.data == "adm:set_ch")
async def cb_adm_set_ch(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminSG.waiting_channel)
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            "📢 <b>Telegram kanalning @username yoki https://t.me/... silkasini yozing:</b>"
        )


@router.message(AdminSG.waiting_channel, F.chat.type == "private")
async def step_adm_save_ch(
    message: Message, bot: Bot, db: BarberDatabase, config: BarberConfig, state: FSMContext
) -> None:
    if not await check_and_sync_admin(message.from_user, config, db, bot=bot) or not message.text:
        return
    await state.clear()
    await db.set_setting("barber_channel", message.text.strip())
    await message.answer(f"✅ Telegram kanal ulandi: <b>{html.escape(message.text.strip())}</b>")


@router.callback_query(F.data == "adm:set_slots")
async def cb_adm_set_slots(callback: CallbackQuery, db: BarberDatabase, state: FSMContext) -> None:
    cur = ", ".join(await db.get_work_slots())
    await state.set_state(AdminSG.waiting_work_slots)
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            f"🕒 Hozirgi ish soatlari:\n<code>{cur}</code>\n\n"
            "Yangi soatlarni vergul bilan yozing:"
        )


@router.message(AdminSG.waiting_work_slots, F.chat.type == "private")
async def step_adm_save_slots(
    message: Message, bot: Bot, db: BarberDatabase, config: BarberConfig, state: FSMContext
) -> None:
    if not await check_and_sync_admin(message.from_user, config, db, bot=bot) or not message.text:
        return
    await state.clear()
    await db.set_setting("work_slots", message.text.strip())
    await message.answer("✅ Ish soatlari yangilandi!")


@router.callback_query(F.data == "adm:add_admin")
async def cb_adm_add_admin(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminSG.waiting_new_admin)
    await callback.answer()
    if callback.message:
        await callback.message.answer("👤 <b>Zubayr akaning Telegram @username ini yoki ID raqamini yozing:</b>")


@router.message(AdminSG.waiting_new_admin, F.chat.type == "private")
async def step_adm_save_admin(
    message: Message, bot: Bot, db: BarberDatabase, config: BarberConfig, state: FSMContext
) -> None:
    if not await check_and_sync_admin(message.from_user, config, db, bot=bot) or not message.text:
        return
    await state.clear()
    raw = message.text.strip()
    if raw.isdigit():
        await db.register_admin(int(raw))
        lbl = f"ID <code>{raw}</code>"
    else:
        uname = raw.lstrip("@").split("/")[-1]
        await db.add_allowed_admin_username(uname)
        lbl = f"<b>@{html.escape(uname)}</b>"
    await message.answer(
        f"✅ {lbl} Admin sifatida qo'shildi! Zubayr aka botga kirib 1 marta <b>/start</b> bosishi bilan barcha navbatlar unga ham boradi."
    )


# ==================== 5. ASOSIY MENYU MATN TUGMALARI (3 TILDA) ====================
@router.message(F.chat.type == "private")
async def handle_menu_text(
    message: Message,
    db: BarberDatabase,
    config: BarberConfig,
    state: FSMContext,
) -> None:
    if not message.from_user or not message.text:
        return
    matched = match_menu_action(message.text)
    if not matched:
        lang = await db.get_client_lang(message.from_user.id)
        if not lang:
            await message.answer(UI["uz"]["choose_lang"], reply_markup=lang_picker_inline())
        return

    action, btn_lang = matched
    lang = (await db.get_client_lang(message.from_user.id)) or btn_lang
    await state.clear()

    if action == "lang":
        await message.answer(UI[lang]["choose_lang"], reply_markup=lang_picker_inline())
        return

    if action == "book":
        await _show_services_picker(message, message.from_user.id, db, edit=False)
        return

    if action == "prices":
        prof = await get_barber_profile(db, config)
        services = await db.get_services()
        lines = [UI[lang]["prices_title"].format(name=html.escape(prof["name"]))]
        for s in services:
            title, price = srv_title_price(s, lang)
            lines.append(f"✂️ <b>{html.escape(title)}</b> — <code>{html.escape(price)}</code>")
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=UI[lang]["btn_book_inline"], callback_data="bk_start")]
            ]
        )
        await message.answer("\n".join(lines), reply_markup=kb)
        return

    if action == "my":
        rows = await db.get_client_active_bookings(message.from_user.id)
        if not rows:
            await message.answer(UI[lang]["no_bookings"])
            return
        prof = await get_barber_profile(db, config)
        for r in rows:
            kb = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text=UI[lang]["btn_cancel_bk"],
                            callback_data=f"cl_canc:{r['id']}",
                        )
                    ]
                ]
            )
            srv_ln = f"✂️ <b>{html.escape(r['service_title'])}</b> ({html.escape(r['service_price'])})\n" if r.get("service_title") else ""
            await message.answer(
                f"📋 <b>#{r['id']}</b>\n"
                f"{srv_ln}"
                f"📅 <b>{html.escape(human_date(r['book_date'], lang))}</b> — <b>{html.escape(r['book_time'])}</b>\n"
                f"📞 <code>{html.escape(r['client_phone'])}</code>\n"
                f"☎️ {html.escape(prof['name'])}: <code>{html.escape(prof['phone'])}</code>",
                reply_markup=kb,
            )
        return

    if action == "contacts":
        prof = await get_barber_profile(db, config)
        ch_url = _channel_url(prof["channel"])
        rows_kb: list[list[InlineKeyboardButton]] = []
        if ch_url:
            rows_kb.append([InlineKeyboardButton(text=f"📢 {prof['name']} — Telegram", url=ch_url)])
        rows_kb.append([InlineKeyboardButton(text=UI[lang]["btn_book_inline"], callback_data="bk_start")])
        await message.answer(
            f"💈 <b>BARBER 110 ZUBAYR</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"☎️ <b>Tel:</b> <code>{html.escape(prof['phone'])}</code>\n"
            + (f"📢 <b>Telegram:</b> <a href='{html.escape(ch_url)}'>{html.escape(prof['channel'])}</a>\n" if ch_url else ""),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows_kb),
            disable_web_page_preview=True,
        )


# ==================== 6. 1 SOAT OLDIN ESLATMA ====================
async def reminder_background_worker(bot: Bot, db: BarberDatabase, config: BarberConfig) -> None:
    while True:
        try:
            due_1h = await db.get_due_1h_reminders()
            prof = await get_barber_profile(db, config)
            for row in due_1h:
                if row["client_id"] <= 0:
                    continue
                kb = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(text="✅ OK", callback_data=f"cl_ok:{row['id']}"),
                            InlineKeyboardButton(text="❌", callback_data=f"cl_canc:{row['id']}"),
                        ]
                    ]
                )
                try:
                    await bot.send_message(
                        chat_id=row["client_id"],
                        text=(
                            f"⏰ <b>{html.escape(prof['name'])} — {html.escape(row['book_time'])}</b>\n"
                            f"☎️ <code>{html.escape(prof['phone'])}</code>"
                        ),
                        reply_markup=kb,
                    )
                except Exception:
                    pass
        except Exception as exc:
            logger.debug("Reminder xatosi: %s", exc)
        await asyncio.sleep(60)


# ==================== 7. WEBHOOK + POLLING 24/7 SERVER ====================
def get_webhook_base_url() -> str:
    explicit = os.getenv("WEBHOOK_URL", "").strip().rstrip("/")
    if explicit.startswith("https://"):
        return explicit
    railway_dom = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip().rstrip("/")
    if railway_dom:
        return f"https://{railway_dom}"
    return ""


async def run_webhook_server(bot: Bot, dp: Dispatcher, config: BarberConfig) -> None:
    base_url = get_webhook_base_url()
    secret = hashlib.sha256(f"barber_wh_{config.bot_token}".encode("utf-8")).hexdigest()[:28]
    wh_path = f"/tg/barber/{secret}"
    wh_url = f"{base_url}{wh_path}"

    async def handle_wh(request: web.Request) -> web.Response:
        if request.headers.get("X-Telegram-Bot-Api-Secret-Token") != secret:
            return web.Response(status=403)
        raw = await request.json()
        upd = Update.model_validate(raw, context={"bot": bot})
        asyncio.create_task(dp.feed_update(bot, upd))
        return web.Response(text="OK")

    async def handle_health(_req: web.Request) -> web.Response:
        return web.Response(text="OK")

    app = web.Application()
    app.router.add_get("/", handle_health)
    app.router.add_get("/health", handle_health)
    app.router.add_post(wh_path, handle_wh)

    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", "8080"))
    await web.TCPSite(runner, "0.0.0.0", port).start()

    await bot.set_webhook(
        url=wh_url,
        secret_token=secret,
        allowed_updates=["message", "callback_query", "my_chat_member", "channel_post"],
        drop_pending_updates=False,
    )
    logger.info("Barber 110 Zubayr Webhook ishga tushdi: %s (port=%s)", base_url, port)
    while True:
        await asyncio.sleep(3600)


async def init_barber_bot_instance(config: BarberConfig) -> tuple[Bot, Dispatcher, BarberDatabase]:
    db = BarberDatabase(config.db_path)
    await db.init(
        seed_admin_ids=config.admin_ids,
        seed_usernames=config.admin_usernames,
        default_phone=config.default_phone,
    )
    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp["config"] = config
    dp["db"] = db
    dp.include_router(router)

    asyncio.create_task(reminder_background_worker(bot, db, config))

    for scope in (BotCommandScopeDefault(), BotCommandScopeAllPrivateChats()):
        try:
            await bot.set_my_commands(
                commands=[BotCommand(command="start", description="✂️ Start / Til / Язык")],
                scope=scope,
            )
        except Exception:
            pass
    try:
        await bot.set_chat_menu_button(menu_button=MenuButtonDefault())
    except Exception:
        pass

    for aid in await db.get_all_admin_ids():
        try:
            await bot.set_my_commands(
                commands=[
                    BotCommand(command="start", description="✂️ Asosiy menyu"),
                    BotCommand(command="admin", description="👑 Zubayr aka boshqaruv paneli"),
                ],
                scope=BotCommandScopeChat(chat_id=aid),
            )
        except Exception:
            pass

    try:
        await bot.set_my_short_description(
            short_description=f"💈 BARBER 110 ZUBAYR — Onlayn navbat (UZ | RU | EN) • {config.default_phone}"
        )
        await bot.set_my_description(
            description=(
                "💈 BARBER 110 ZUBAYR — Onlayn navbat boti!\n\n"
                "🇺🇿 Bo'sh vaqtlarni ko'rish va yozilish\n"
                "🇷🇺 Онлайн-запись на стрижку\n"
                "🇬🇧 Online barbershop booking\n"
                f"📞 {config.default_phone}\n\n"
                "👇 «START» tugmasini bosing!"
            )
        )
    except Exception:
        pass

    return bot, dp, db


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        stream=sys.stdout,
    )
    config = load_config()
    bot, dp, _ = await init_barber_bot_instance(config)
    me = await bot.get_me()
    logger.info("BARBER 110 ZUBAYR v3 (3-Lang + 6 Prices) ishga tushdi: @%s (Tel: %s)", me.username, config.default_phone)

    if get_webhook_base_url():
        await run_webhook_server(bot, dp, config)
        return

    await bot.delete_webhook(drop_pending_updates=False)
    while True:
        try:
            await dp.start_polling(
                bot,
                allowed_updates=["message", "callback_query", "my_chat_member", "channel_post"],
                handle_signals=False,
            )
            break
        except TelegramConflictError:
            logger.warning("Boshqa nusxa bilan to'qnashuv, 5s kutilmoqda...")
            await asyncio.sleep(5)
        except Exception as exc:
            logger.exception("Polling uzildi, 5s dan so'ng qayta ulanadi: %s", exc)
            await asyncio.sleep(5)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        print("Zubayir Barber Bot to'xtatildi.")
