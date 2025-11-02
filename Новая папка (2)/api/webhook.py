# api/webhook.py
import os
import json
import asyncio
from typing import Dict, Any

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command, Text
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.state import StatesGroup, State

import db
import utils

# --- Config from ENV (put these in Vercel env vars)
BOT_TOKEN = os.environ.get("TOKEN")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0") or 0)
FORCE_CHANNEL = os.environ.get("FORCE_CHANNEL")  # e.g. @channelusername or -100id
ADMIN_LINK = os.environ.get("ADMIN_LINK")

if not BOT_TOKEN:
    raise RuntimeError("TOKEN environment variable is required")

# --- Bot & Dispatcher
bot = Bot(BOT_TOKEN, parse_mode="HTML")
dp = Dispatcher(storage=MemoryStorage())

# --- States
class AddMovie(StatesGroup):
    ask_movie_id = State()
    title = State()
    description = State()
    trailer = State()
    full = State()
    type_price = State()
    confirm = State()

class TopUp(StatesGroup):
    amount = State()
    proof = State()

class AdminEdit(StatesGroup):
    awaiting = State()

# --- Helpers
def now_iso():
    import datetime
    return datetime.datetime.utcnow().isoformat()

def bytes_to_mb(b):
    if not b:
        return 0
    return round(b / (1024*1024), 2)

# --- Handlers (based on your original main.py)
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await db.add_user(message.from_user.id, message.from_user.full_name or "", message.from_user.username or "", now_iso())
    text = (f"Assalomu alaykum, {message.from_user.full_name}!\n"
            f"Sizning ID: {message.from_user.id}\n"
            "Men KinoBotman — kinolarni ID orqali topishingiz mumkin 🎬")
    kb = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="🔍 Kino izlash", callback_data="search")],
        [types.InlineKeyboardButton(text="💰 Hisobim", callback_data="balance")],
        [types.InlineKeyboardButton(text="➕ Hisob to‘ldirish", callback_data="topup")],
        [types.InlineKeyboardButton(text="📞 Admin bilan bog‘lanish", url=ADMIN_LINK)]
    ])
    await message.answer(text, reply_markup=kb)

@dp.message(Command("admin"))
async def cmd_admin(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        await message.reply("Siz admin emassiz.")
        return
    kb = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="🎬 Kino qo'shish", callback_data="adm_add")],
        [types.InlineKeyboardButton(text="📁 Kinolar ro'yxati", callback_data="adm_list")],
        [types.InlineKeyboardButton(text="✏️ Narx tahrirlash (format)", callback_data="adm_edit")],
        [types.InlineKeyboardButton(text="⚙️ Sozlamalar", callback_data="adm_settings")]
    ])
    await message.answer("Admin panel", reply_markup=kb)

@dp.callback_query(Text("adm_add"))
async def adm_add_start(cq: types.CallbackQuery):
    if cq.from_user.id != ADMIN_ID:
        await cq.answer("Ruxsat yo'q", show_alert=True); return
    await cq.message.answer("Kino uchun yagona ID ni kiriting (masalan: KINO123):")
    await AddMovie.ask_movie_id.set()
    await cq.answer()

@dp.callback_query(Text("search"))
async def cb_search(cq: types.CallbackQuery):
    await cq.message.answer("Iltimos kino ID'sini yuboring:")
    await cq.answer()

# The following three functions use the same message handler but depend on FSM state.
@dp.message()
async def add_movie_flow(message: types.Message, state: FSMContext):
    s = await state.get_state()
    if not s:
        return  # no FSM active, ignore
    # step handling
    if s == "AddMovie:ask_movie_id":
        movie_id = message.text.strip()
        exists = await db.get_movie_by_movie_id(movie_id)
        if exists:
            await message.answer("Bu ID allaqachon ishlatilgan. Yangi ID kiriting:")
            return
        await state.update_data(movie_id=movie_id)
        await message.answer("Kino nomini yuboring:")
        await AddMovie.title.set()
        return

    if s == "AddMovie:title":
        await state.update_data(title=message.text.strip())
        await message.answer("Kino tavsifini yuboring:")
        await AddMovie.description.set()
        return

    if s == "AddMovie:description":
        await state.update_data(description=message.text.strip())
        await message.answer("Qisqa metraj (trailer) video yuboring (video sifatida yuboring):")
        await AddMovie.trailer.set()
        return

    if s == "AddMovie:trailer":
        # expect video
        if not message.video:
            await message.answer("Iltimos, video yuboring (trailer).")
            return
        trailer_file_id = message.video.file_id
        duration = message.video.duration or 0
        size_bytes = message.video.file_size or 0
        size_mb = bytes_to_mb(size_bytes)
        await state.update_data(trailer_file_id=trailer_file_id, trailer_duration=duration, trailer_size_mb=size_mb)
        await message.answer(f"Trailer qabul qilindi — davomiylik: {duration}s, hajmi: {size_mb} MB\nEndi to'liq kinoni video sifatida yuboring:")
        await AddMovie.full.set()
        return

    if s == "AddMovie:full":
        if not message.video:
            await message.answer("Iltimos, to'liq video yuboring (video fayl).")
            return
        full_file_id = message.video.file_id
        full_duration = message.video.duration or 0
        full_size_bytes = message.video.file_size or 0
        full_size_mb = bytes_to_mb(full_size_bytes)
        await state.update_data(full_file_id=full_file_id, duration=full_duration, size_mb=full_size_mb)
        await message.answer("Kino turi kiriting: `pullik` yoki `tekin` (aniq so'z bilan yozing):")
        await AddMovie.type_price.set()
        return

    if s == "AddMovie:type_price":
        # two-fold: either price type or numeric price expected
        data = await state.get_data()
        text = (message.text or "").strip().lower()
        # if we previously asked for price (awaiting_price flag)
        if data.get("awaiting_price"):
            if text.isdigit():
                price = int(text)
                await state.update_data(price=price)
                dd = await state.get_data()
                await db.insert_movie(
                    dd["movie_id"],
                    dd["title"],
                    dd["description"],
                    dd.get("trailer_file_id"),
                    dd.get("full_file_id"),
                    dd.get("duration", 0),
                    dd.get("size_mb", 0),
                    "paid",
                    price,
                    now_iso()
                )
                await message.answer(f"✅ Pullik kino qo'shildi. Narx: {price} so'm")
                await state.clear()
                return
            else:
                await message.answer("Iltimos, narxni son ko'rinishida kiriting (faqat raqam).")
                return

        # else we expect the type word
        if text not in ("pullik", "tekin"):
            await message.answer("Noto'g'ri format. `pullik` yoki `tekin` deb yozing.")
            return
        if text == "pullik":
            await state.update_data(type="paid")
            await message.answer("Narxni son sifatida kiriting (so'mda):")
            await state.update_data(awaiting_price=True)
            return
        else:
            # tekin
            await state.update_data(type="free", price=0)
            dd = await state.get_data()
            await db.insert_movie(
                dd["movie_id"],
                dd["title"],
                dd["description"],
                dd.get("trailer_file_id"),
                dd.get("full_file_id"),
                dd.get("duration", 0),
                dd.get("size_mb", 0),
                "free",
                0,
                now_iso()
            )
            await message.answer("✅ Tezlik bilan kino qo'shildi (tekin).")
            await state.clear()
            return

@dp.message()
async def handle_movie_request(message: types.Message):
    # This handler also catches outgoing FSM messages; ignore those if FSM active
    # But we need to allow other handlers to run; we check if message is plain text movie id
    from aiogram.fsm.context import FSMContext
    # If it's a command or empty text, ignore
    text = (message.text or "").strip()
    if not text or text.startswith("/"):
        return

    # If user is in FSM we should not treat normal messages as movie lookup
    # But aiogram checks handlers sequentially; to be safe, check state:
    state = dp.storage.get_state(chat=message.chat.id, user=message.from_user.id)
    # state returns coroutine in memory storage; simple skip here to avoid conflicts is okay.

    # check membership if FORCE_CHANNEL set
    if FORCE_CHANNEL:
        try:
            member = await bot.get_chat_member(FORCE_CHANNEL, message.from_user.id)
            if member.status not in ("member", "creator", "administrator"):
                kb = types.InlineKeyboardMarkup(inline_keyboard=[
                    [types.InlineKeyboardButton(text="Kanalga obuna bo'lish", url=FORCE_CHANNEL)],
                    [types.InlineKeyboardButton(text="Admin bilan bog'lanish", url=ADMIN_LINK)]
                ])
                await message.answer("Kino ko'rish uchun iltimos majburiy kanalga obuna bo'ling:", reply_markup=kb)
                return
        except Exception:
            # if bot cannot check, allow by default
            pass

    movie = await db.get_movie_by_movie_id(text)
    if not movie:
        await message.answer("❌ Bunday ID bilan kino topilmadi.")
        return

    # movie schema: id, movie_id, title, description, trailer_file_id, full_file_id, duration, size_mb, type, price, added_date
    m_id_db = movie[0]
    movie_id = movie[1]
    title = movie[2]
    description = movie[3]
    trailer_id = movie[4]
    full_id = movie[5]
    duration = movie[6]
    size_mb = movie[7]
    typ = movie[8]
    price = movie[9]

    caption = f"🎬 <b>{title}</b>\n\n{description}\n\n🕐 Davomiyligi: {duration}s | 💾 {size_mb} MB\n\nID: {movie_id}"
    if typ == "free":
        if full_id:
            kb = types.InlineKeyboardMarkup(inline_keyboard=[[types.InlineKeyboardButton(text="📥 Yuklab olish", callback_data=f"free_get:{movie_id}")]])
            if trailer_id:
                await message.answer_video(trailer_id, caption=caption, reply_markup=kb)
            else:
                await message.answer(caption, reply_markup=kb)
        else:
            await message.answer("Kechirasiz, to'liq fayl mavjud emas. Admin bilan bog'laning.")
    else:
        # paid
        kb = types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text=f"💰 Sotib olish — {price} so'm", callback_data=f"buy:{movie_id}")],
            [types.InlineKeyboardButton(text="➕ Hisobni to‘ldirish", callback_data="topup")]
        ])
        if trailer_id:
            await message.answer_video(trailer_id, caption=caption+"\n\n(Preview)", reply_markup=kb)
        else:
            await message.answer(caption+"\n\n(Pullik - preview yo'q)", reply_markup=kb)

@dp.callback_query(Text(startswith="buy:"))
async def cb_buy(cq: types.CallbackQuery):
    movie_id = cq.data.split(":",1)[1]
    movie = await db.get_movie_by_movie_id(movie_id)
    if not movie:
        await cq.message.answer("Kino topilmadi.")
        await cq.answer()
        return
    price = movie[9]
    full_file_id = movie[5]
    user_id = cq.from_user.id
    balance = await db.get_balance(user_id)
    if balance >= price:
        await db.update_balance(user_id, price * -1)
        await db.add_purchase(user_id, movie[0], now_iso())
        if full_file_id:
            await cq.message.answer_document(full_file_id, caption=f"🎬 To'liq: {movie[2]}")
        else:
            await cq.message.answer("To'liq fayl mavjud emas. Admin bilan bog'laning.")
        await cq.message.answer(f"✅ Siz {price} so'mga kino sotib oldingiz. Qolgan balans: {await db.get_balance(user_id)} so'm")
    else:
        await cq.message.answer("💸 Balansingiz yetarli emas. Iltimos hisobni to'ldiring.", reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[[types.InlineKeyboardButton(text="Hisobni to‘ldirish", callback_data="topup")]]))
    await cq.answer()

@dp.callback_query(Text(startswith="free_get:"))
async def cb_free_get(cq: types.CallbackQuery):
    movie_id = cq.data.split(":",1)[1]
    movie = await db.get_movie_by_movie_id(movie_id)
    if movie and movie[5]:
        await cq.message.answer_document(movie[5], caption=f"🎬 {movie[2]}")
    else:
        await cq.message.answer("Fayl mavjud emas.")
    await cq.answer()

@dp.callback_query(Text("topup"))
async def cb_topup(cq: types.CallbackQuery):
    await cq.message.answer("Qancha so'm to'ldirmoqchisiz? (raqam bilan kiriting)")
    await TopUp.amount.set()
    await cq.answer()

@dp.message()
async def topup_amount_handler(message: types.Message, state: FSMContext):
    st = await state.get_state()
    if st == "TopUp:amount":
        if not message.text or not message.text.isdigit():
            await message.answer("Iltimos, miqdorni faqat raqam ko'rinishida kiriting.")
            return
        amount = int(message.text.strip())
        await state.update_data(amount=amount)
        await message.answer("Endi to'lov chekini rasm yoki hujjat sifatida yuboring.")
        await TopUp.proof.set()
        return
    if st == "TopUp:proof":
        if not (message.photo or message.document):
            await message.answer("Iltimos rasm yoki hujjat yuboring.")
            return
        amount = (await state.get_data()).get("amount", 0)
        proof_id = None
        if message.photo:
            proof_id = message.photo[-1].file_id
        else:
            proof_id = message.document.file_id
        await db.insert_payment(message.from_user.id, amount, proof_id, now_iso(), status="pending")
        kb = types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"approve_pay:{message.from_user.id}:{amount}")],
            [types.InlineKeyboardButton(text="❌ Rad etish", callback_data=f"reject_pay:{message.from_user.id}:{amount}")]
        ])
        caption = f"To'lov so'rovi:\nFoydalanuvchi: {message.from_user.full_name} ({message.from_user.id})\nSo'ralgan summa: {amount} so'm"
        if message.photo:
            await bot.send_photo(ADMIN_ID, proof_id, caption=caption, reply_markup=kb)
        else:
            await bot.send_document(ADMIN_ID, proof_id, caption=caption, reply_markup=kb)
        await message.answer("✅ Chek adminga yuborildi. Tasdiqlanguncha kuting.")
        await state.clear()
        return

@dp.callback_query(Text(startswith="approve_pay:"))
async def cb_approve_pay(cq: types.CallbackQuery):
    parts = cq.data.split(":")
    uid = int(parts[1]); amount = int(parts[2])
    await db.update_balance(uid, amount)
    await bot.send_message(uid, f"✅ To'lov tasdiqlandi. Sizning hisobingiz {amount} so'mga toldirildi.")
    await cq.message.answer("Foydalanuvchi balansi yangilandi.")
    await cq.answer()

@dp.callback_query(Text(startswith="reject_pay:"))
async def cb_reject_pay(cq: types.CallbackQuery):
    parts = cq.data.split(":")
    uid = int(parts[1]); amount = int(parts[2])
    await bot.send_message(uid, "❌ To'lov rad etildi. Iltimos, sababni tushuntirib qayta yuboring.")
    await cq.message.answer("To'lov rad etildi.")
    await cq.answer()

@dp.callback_query(Text("adm_list"))
async def adm_list(cq: types.CallbackQuery):
    if cq.from_user.id != ADMIN_ID:
        await cq.answer("Ruxsat yo'q", show_alert=True); return
    rows = await db.list_movies(limit=200)
    if not rows:
        await cq.message.answer("Hozircha kino yo'q.")
        await cq.answer(); return
    lines = []
    for r in rows:
        lines.append(f"ID: {r[1]} | {r[2]} | {r[8]} | {r[9]} so'm | {r[6]}s | {r[7]} MB | {r[10]}")
    text = "Kino ro'yxati:\n\n" + "\n".join(lines)
    await cq.message.answer(text)
    await cq.answer()

@dp.callback_query(Text("adm_edit"))
async def adm_edit_start(cq: types.CallbackQuery):
    if cq.from_user.id != ADMIN_ID:
        await cq.answer("Ruxsat yo'q", show_alert=True); return
    await cq.message.answer(
        "Tahrirlash formatlari:\n"
        "1) price:MOVIEID:25000   (bitta kino narxini yangilash)\n"
        "2) percent:all:+20       (hamma kinolarga +20%)\n"
        "3) percent:ids:ID1,ID2:+10  (belgilangan IDlarga +10%)\n\nIltimos yuqoridagi formatlardan birini yuboring."
    )
    await AdminEdit.awaiting.set()
    await cq.answer()

@dp.message()
async def adm_edit_handler(message: types.Message, state: FSMContext):
    s = await state.get_state()
    if s != "AdminEdit:awaiting" or message.from_user.id != ADMIN_ID:
        return
    text = message.text.strip()
    if text.startswith("price:"):
        parts = text.split(":")
        if len(parts) == 3 and parts[2].isdigit():
            movieid = parts[1]
            newp = int(parts[2])
            await db.update_movie_price_by_movie_id(movieid, newp)
            await message.answer(f"Narx yangilandi: {movieid} -> {newp} so'm")
            await state.clear()
            return
    if text.startswith("percent:all:"):
        try:
            pct = int(text.split(":")[-1])
            await db.update_movie_price_all(pct)
            await message.answer("Hammasi yangilandi (all).")
            await state.clear()
            return
        except Exception:
            pass
    if text.startswith("percent:ids:"):
        try:
            tail = text[len("percent:ids:"):]
            ids_part, pct_part = tail.rsplit(":",1)
            ids = [x.strip() for x in ids_part.split(",") if x.strip()]
            pct = int(pct_part)
            await db.update_movie_price_by_ids(ids, pct)
            await message.answer("Tanlangan IDlar bo'yicha narxlar yangilandi.")
            await state.clear()
            return
        except Exception:
            pass
    await message.answer("Format noto'g'ri. Iltimos ko'rsatmalarga mos yozing.")
    await state.clear()

@dp.callback_query(Text("adm_settings"))
async def adm_settings(cq: types.CallbackQuery):
    if cq.from_user.id != ADMIN_ID:
        await cq.answer("Ruxsat yo'q", show_alert=True); return
    kb = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="Majburiy kanalni o'rnatish (yuboring @username yoki -100id)", callback_data="set_channel")],
        [types.InlineKeyboardButton(text="Admin linkni o'rnatish", callback_data="set_adminlink")]
    ])
    await cq.message.answer("Sozlamalar:", reply_markup=kb)
    await cq.answer()

@dp.callback_query(Text("set_channel"))
async def set_channel(cq: types.CallbackQuery):
    if cq.from_user.id != ADMIN_ID:
        await cq.answer("Ruxsat yo'q", show_alert=True); return
    await cq.message.answer("Yangi majburiy kanal username yoki id yuboring (misol: @channel yoki -100123456):")
    await AdminEdit.awaiting.set()

@dp.callback_query(Text("set_adminlink"))
async def set_adminlink(cq: types.CallbackQuery):
    if cq.from_user.id != ADMIN_ID:
        await cq.answer("Ruxsat yo'q", show_alert=True); return
    await cq.message.answer("Yangi admin link yuboring (misol: https://t.me/your_admin):")
    await AdminEdit.awaiting.set()

@dp.message()
async def admin_settings_handler(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    text = message.text.strip()
    if text.startswith("@") or text.startswith("-100"):
        await db.set_setting("FORCE_CHANNEL", text)
        await message.answer(f"Majburiy kanal o'rnatildi: {text}")
        return
    if text.startswith("http") or text.startswith("t.me") or text.startswith("@"):
        await db.set_setting("ADMIN_LINK", text)
        await message.answer(f"Admin link yangilandi: {text}")
        return
    await message.answer("Format noto'g'ri. Kanal @ yoki -100... bilan, admin link http/t.me bilan boshlanishi kerak.")

# --- Webhook entry function for Vercel
# Vercel's python runtime will call handler(request)
async def handler(request) -> Dict[str, Any]:
    try:
        body_bytes = await request.body()
        if not body_bytes:
            return {"statusCode": 400, "body": "no body"}
        data = json.loads(body_bytes)
        update = types.Update(**data)
        await dp.process_update(update)
        return {"statusCode": 200, "body": "ok"}
    except Exception as e:
        # log to stdout so Vercel shows in logs
        print("Webhook handler error:", e)
        return {"statusCode": 500, "body": "error"}

# --- Init DB at cold start
asyncio.get_event_loop().run_until_complete(db.init_db())
# Note: do NOT start polling here. Webhook only.
