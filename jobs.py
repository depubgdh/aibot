"""Video yasab yuborish (qo'lda ham, kunlik avtomatik ham shu yerdan)."""
import asyncio
import logging
import re
import shutil
import time

from aiogram import Bot
from aiogram.types import FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup

import db
import media
import story

log = logging.getLogger("jobs")
LOCK = asyncio.Lock()                      # bir vaqtda faqat bitta video (server kuchsiz bo'lishi mumkin)
TAGS = "#multfilm #bolalar #ertak #multfilmlar"


def caption(title: str) -> str:
    return f"🎬 {title}\n\n{TAGS}"[:1000]


def channel_kb():
    url = db.get("ad_url")
    if url:
        return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=db.get("ad_text") or "Batafsil", url=url)]])
    return None


def default_opts() -> dict:
    g = db.get
    return {"scenes": int(g("scenes") or 6), "secs": int(g("secs") or 6), "voice": g("voice") or "auto", "style": g("style") or "multfilm", "ad": True}


def clean_opts(o: dict) -> dict:
    d = default_opts()
    try:
        d["scenes"] = max(3, min(8, int(o.get("scenes", d["scenes"]))))
        d["secs"] = max(5, min(8, int(o.get("secs", d["secs"]))))
    except (TypeError, ValueError):
        pass
    d["voice"] = o.get("voice") if o.get("voice") in ("auto", "female", "male") else d["voice"]
    d["style"] = o.get("style") if o.get("style") in media.STYLES else d["style"]
    d["ad"] = bool(o.get("ad", True))
    d["post"] = bool(o.get("post", False))
    return d


async def produce(bot: Bot, topic: str, target, progress=None, kb=None, opts: dict = None) -> dict:
    """Hikoya -> video -> `target` chatiga yuboradi. Qaytaradi: {"vid", "file_id", "title", "ai_clips"}."""
    o = opts or default_opts()
    async with LOCK:
        st = await story.make_story(topic, o["scenes"], o["secs"])
        r = await media.build_video(st, db.ad_get() if o.get("ad", True) else None, progress, opts=o)
        try:
            msg = await bot.send_video(target, FSInputFile(r["path"], filename="multfilm.mp4"), caption=caption(st["title"]), reply_markup=kb,
                                       width=media.W, height=media.H, duration=int(r["duration"]), supports_streaming=True)
        finally:
            shutil.rmtree(r["dir"], ignore_errors=True)
        vid = db.video_add(st["title"], topic, msg.video.file_id)
        return {"vid": vid, "file_id": msg.video.file_id, "title": st["title"], "ai_clips": r.get("ai_clips", 0)}


async def publish(bot: Bot, vid: int) -> bool:
    """Tayyor videoni kanalga joylaydi."""
    v = db.video_get(vid)
    ch = db.get("channel")
    if not v or not ch:
        return False
    await bot.send_video(ch, v["file_id"], caption=caption(v["title"]), reply_markup=channel_kb(), supports_streaming=True)
    db.video_posted(vid)
    return True


async def auto_post(bot: Bot, topic: str) -> bool:
    """Kunlik avtomatik: video yasab to'g'ridan-to'g'ri kanalga joylaydi."""
    r = await produce(bot, topic, db.get("channel"), kb=channel_kb())
    db.video_posted(r["vid"])
    return True


# ---------------- Mini App uchun fon vazifalar ----------------
JOBS = {}


def _pct(text: str, o: dict) -> int:
    m = re.search(r"Sahna (\d+)/(\d+)", text)
    if m:
        return int((int(m.group(1)) - 1) / int(m.group(2)) * 88) + 3
    return 93 if "yig'il" in text else 5


def start(bot: Bot, uid: int, topic: str, opts: dict) -> str:
    o = clean_opts(opts)
    jid = f"{int(time.time() * 1000)}"
    JOBS[jid] = {"state": "queued", "text": "Navbatda…", "pct": 1, "uid": uid, "vid": 0, "error": "", "t": time.time()}
    for k in [k for k, v in JOBS.items() if time.time() - v["t"] > 3600]:
        JOBS.pop(k, None)

    async def prog(t):
        JOBS[jid].update(state="running", text=t, pct=_pct(t, o))

    async def run():
        try:
            r = await produce(bot, topic, uid, prog, None, o)
            if o.get("post") and db.get("channel"):
                await publish(bot, r["vid"])
            JOBS[jid].update(state="done", text="Tayyor", pct=100, vid=r["vid"], ai=r["ai_clips"])
        except Exception as e:
            log.exception("job xatosi")
            JOBS[jid].update(state="error", error=str(e)[:300], text="Xato")
    asyncio.create_task(run())
    return jid


async def resolve_channel(bot: Bot, ref) -> tuple:
    """@username / ID -> (chat_id, title); bot u yerda admin bo'lishi shart."""
    ch = await bot.get_chat(ref)
    me = await bot.get_me()
    mem = await bot.get_chat_member(ch.id, me.id)
    if mem.status not in ("administrator", "creator") or getattr(mem, "can_post_messages", True) is False:
        raise ValueError("Bot bu kanalda admin emas (xabar yuborish huquqi kerak)")
    return ch.id, ch.title or str(ch.id)
