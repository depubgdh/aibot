"""Admin boti: panel tugmalari + buyruqlar. Oddiy foydalanuvchilarga faqat qisqa ma'lumot."""
import asyncio
import io
import logging
import re

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo

import backup
import config
import db
import jobs
import scheduler
import tgapi

router = Router()
log = logging.getLogger("bot")
pending = {}            # admin_id -> kutilayotgan amal: gen | time | chan | tadd | ad


def admin(uid: int) -> bool:
    return uid in config.ADMIN_IDS


def kb(*rows):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=d) for t, d in r] for r in rows])


def panel_text() -> str:
    s = db.stats()
    return ("Kunlik multfilm boti\n\n"
            f"Kunlik joylash: {'yoqilgan' if db.get('enabled') == '1' else 'o‘chirilgan'}\n"
            f"Vaqt: {db.get('post_time')} (Toshkent)\n"
            f"Kanal: {db.get('channel') or 'tanlanmagan'}\n"
            f"Reklama: {'bor' if db.ad_get() else 'yo‘q'}" + (f" · havola: {db.get('ad_url')}" if db.get("ad_url") else "") + "\n"
            f"Yaratilgan videolar: {s['videos']} · kanalga joylangan: {s['posted']}\n"
            f"Navbatdagi mavzular: {s['topics']} (tugasa, tayyor mavzulardan tanlanadi)")


def panel_kb():
    on = db.get("enabled") == "1"
    app_row = [[InlineKeyboardButton(text="Mini App’ni ochish", web_app=WebAppInfo(url=config.WEBAPP_URL))]] if config.WEBAPP_URL else []
    base = kb([("Hozir video yasash", "p:gen")], [("Kunlik: o‘chirish" if on else "Kunlik: yoqish", "p:toggle"), ("Vaqt", "p:time")],
              [("Kanal", "p:chan"), ("Mavzular", "p:topics")], [("Reklama", "p:ad"), ("Reklamani o‘chirish", "p:adoff")])
    return InlineKeyboardMarkup(inline_keyboard=app_row + base.inline_keyboard)


@router.message(Command("start", "panel"))
async def start(m: Message):
    pending.pop(m.from_user.id, None)
    if not admin(m.from_user.id):
        return await m.answer("Bu bot har kuni kanalga yangi multfilm joylaydi.")
    await m.answer(panel_text(), reply_markup=panel_kb())


@router.message(Command("yasa"))
async def cmd_gen(m: Message):
    if admin(m.from_user.id):
        await generate(m, (m.text or "").partition(" ")[2].strip())


async def generate(m: Message, topic: str):
    if jobs.LOCK.locked():
        return await m.answer("Hozir boshqa video yasalmoqda, kuting.")
    topic = topic if topic and topic.lower() not in ("tasodifiy", "random") else db.pick_topic()
    st = await m.answer(f"Mavzu: {topic}\nVideo yasalmoqda (bir necha daqiqa)…")

    async def prog(t):
        try:
            await st.edit_text(f"Mavzu: {topic}\n{t}")
        except Exception:
            pass
    try:
        r = await jobs.produce(m.bot, topic, m.chat.id, prog)
    except Exception as e:
        log.exception("video yasash xatosi")
        return await m.answer(f"Video yasalmadi: {str(e)[:300]}")
    try:
        await st.delete()
    except Exception:
        pass
    await m.answer("Tayyor. Kanalga joylaymizmi?" if db.get("channel") else "Tayyor. (Kanal tanlanmagan: panelda «Kanal» ni bosing.)",
                   reply_markup=kb([("Kanalga joylash", f"pub:{r['vid']}")]) if db.get("channel") else None)


@router.callback_query(F.data.startswith("p:") | F.data.startswith("pub:") | F.data.startswith("td:"))
async def cb(c: CallbackQuery):
    uid = c.from_user.id
    if not admin(uid):
        return await c.answer()
    d = c.data
    await c.answer()
    msg = c.message
    if d.startswith("pub:"):
        ok = await jobs.publish(c.bot, int(d[4:]))
        return await msg.answer("Kanalga joylandi." if ok else "Joylab bo‘lmadi (kanal tanlanganmi va bot admin-mi?)")
    if d.startswith("td:"):
        db.topic_del(int(d[3:]))
        return await show_topics(msg)
    a = d[2:]
    if a == "gen":
        pending[uid] = "gen"
        await msg.answer("Multfilm mavzusini yozing. Masalan: «Kichkina robot do‘st qidiradi». Yoki «tasodifiy» deb yozing.")
    elif a == "toggle":
        db.put("enabled", "0" if db.get("enabled") == "1" else "1")
        if db.get("enabled") == "1" and not db.get("channel"):
            await msg.answer("Diqqat: kanal tanlanmagan, avval «Kanal» ni bosing.")
        await msg.edit_text(panel_text(), reply_markup=panel_kb())
    elif a == "time":
        pending[uid] = "time"
        await msg.answer("Har kuni qaysi vaqtda joylansin? Soat:daqiqa ko‘rinishida yozing (Toshkent vaqti), masalan 18:00")
    elif a == "chan":
        pending[uid] = "chan"
        await msg.answer("Kanalni tanlang: avval botni kanalga ADMIN qiling (xabar yuborish huquqi bilan), keyin kanal @username ini yozing yoki kanaldan bitta xabarni shu yerga forward qiling.")
    elif a == "topics":
        await show_topics(msg)
    elif a == "tadd":
        pending[uid] = "tadd"
        await msg.answer("Yangi mavzu(lar)ni yozing. Bir nechta bo‘lsa, har birini yangi qatordan yozing.")
    elif a == "ad":
        pending[uid] = "ad"
        await msg.answer("Reklamani yuboring: rasm, GIF yoki video (20 MB gacha). Izohiga havolani yozing, masalan:\nhttps://t.me/kanalim Kanalga o‘ting\nReklama videoning o‘rtasida chiqadi, havola esa tagidagi tugmada bo‘ladi.")
    elif a == "adoff":
        db.ad_clear()
        await msg.answer("Reklama o‘chirildi.")


async def show_topics(msg: Message):
    ts = [t for t in db.topics() if not t["used"]][:15]
    rows = [[InlineKeyboardButton(text=f"✕ {t['text'][:40]}", callback_data=f"td:{t['id']}")] for t in ts]
    rows.append([InlineKeyboardButton(text="Mavzu qo‘shish", callback_data="p:tadd")])
    await msg.answer("Navbatdagi mavzular (kunlik video shu tartibda yasaladi):" if ts else "Navbatda mavzu yo‘q — tayyor mavzulardan tasodifiy tanlanadi.",
                     reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.message(F.chat.type == "private", F.document, F.document.file_name.startswith("multbot-backup"))
async def restore(m: Message):
    if not admin(m.from_user.id):
        return
    data, _ = await tgapi.download_file(m.document.file_id, raw=True)
    if data and backup.install(data):
        db.init_db()
        await m.answer("Sozlamalar zaxiradan tiklandi.")
    else:
        await m.answer("Zaxira faylini o‘qib bo‘lmadi.")


@router.message(F.chat.type == "private", F.photo | F.video | F.animation)
async def got_media(m: Message):
    if not admin(m.from_user.id) or pending.get(m.from_user.id) != "ad":
        return
    if m.photo:
        f, mime = m.photo[-1], "image/jpeg"
    elif m.video:
        f, mime = m.video, "video/mp4"
    else:
        f, mime = m.animation, "video/mp4"
    if (getattr(f, "file_size", 0) or 0) > 20 * 1024 * 1024:
        return await m.answer("Fayl 20 MB dan katta. Kichikroq yuboring.")
    buf = io.BytesIO()
    await m.bot.download(f, destination=buf)
    db.ad_save(mime, buf.getvalue())
    cap = (m.caption or "").strip()
    u = re.search(r"https?://\S+", cap)
    db.put("ad_url", u.group(0) if u else "")
    txt = cap.replace(u.group(0), "").strip() if u else ""
    db.put("ad_text", txt[:40] or "Batafsil")
    pending.pop(m.from_user.id, None)
    await m.answer("Reklama saqlandi." + ("" if u else " (Havola yozilmadi, tugma chiqmaydi.)"), reply_markup=panel_kb())


@router.message(F.chat.type == "private", F.text | F.forward_origin)
async def text(m: Message):
    uid = m.from_user.id
    if not admin(uid):
        return
    act = pending.get(uid)
    t = (m.text or "").strip()
    if act == "gen":
        pending.pop(uid, None)
        return await generate(m, t)
    if act == "time":
        if not scheduler.parse_time(t):
            return await m.answer("Vaqtni 18:00 ko‘rinishida yozing.")
        h, mi = scheduler.parse_time(t)
        db.put("post_time", f"{h:02d}:{mi:02d}")
        pending.pop(uid, None)
        return await m.answer(f"Vaqt: {h:02d}:{mi:02d}", reply_markup=panel_kb())
    if act == "tadd":
        n = 0
        for ln in t.splitlines():
            if ln.strip():
                db.topic_add(ln); n += 1
        pending.pop(uid, None)
        return await m.answer(f"{n} ta mavzu qo‘shildi.", reply_markup=panel_kb())
    if act == "chan":
        ref = None
        fo = getattr(m, "forward_origin", None)
        if fo is not None and getattr(fo, "chat", None) is not None:
            ref = fo.chat.id
        else:
            mm = re.search(r"(?:t\.me/|@)([A-Za-z]\w{3,})", t)
            ref = ("@" + mm.group(1)) if mm else (int(t) if re.match(r"^-?\d{5,}$", t) else None)
        if ref is None:
            return await m.answer("Kanal @username ini yozing yoki kanaldan xabar forward qiling.")
        try:
            ch = await m.bot.get_chat(ref)
            me = await m.bot.get_me()
            mem = await m.bot.get_chat_member(ch.id, me.id)
            ok = mem.status in ("administrator", "creator") and (getattr(mem, "can_post_messages", True) is not False)
        except Exception as e:
            log.warning("kanalni tekshirib bo'lmadi: %s", e)
            ok, ch = False, None
        if not ok:
            return await m.answer("Bot bu kanalda admin emas yoki kanal topilmadi. Botni kanalga admin qiling (xabar yuborish huquqi bilan) va qayta urinib ko‘ring.")
        db.put("channel", str(ch.id))
        db.put("channel_title", ch.title or "")
        pending.pop(uid, None)
        return await m.answer(f"Kanal tanlandi: {ch.title}", reply_markup=panel_kb())
    await m.answer(panel_text(), reply_markup=panel_kb())
