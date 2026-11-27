"""Mini App API (faqat admin). Barcha yo'llar POST /api/<yo'l>, tanada init_data."""
import base64
import json
import re
import time

import auth
import backup
import config
import db
import jobs
import media
import providers
import scheduler


class ApiError(Exception):
    def __init__(self, status, code, msg=""):
        super().__init__(code)
        self.status, self.code, self.msg = status, code, msg or code


ROUTES = {}
BOT = {"bot": None}


def route(path):
    def deco(fn):
        ROUTES[path] = fn
        return fn
    return deco


async def dispatch(path, body, dev_user=None):
    fn = ROUTES.get(path)
    if not fn:
        raise ApiError(404, "not_found")
    if config.DEV and dev_user:
        uid = dev_user
    else:
        a = auth.verify(body.get("init_data", ""))
        if not a:
            raise ApiError(401, "auth", "Mini App'ni Telegram ichidan oching")
        uid = a["user"]["id"]
    if uid not in config.ADMIN_IDS:
        raise ApiError(403, "forbidden", "Bu panel faqat admin uchun")
    try:
        return await fn({"uid": uid, "bot": BOT["bot"]}, body)
    except db.sqlite3.Error as e:
        raise ApiError(500, "db", str(e))


def _state():
    g = db.get
    ad = db.ad_get()
    try:
        topics = [t for t in db.topics() if not t["used"]][:30]
    except Exception:
        topics = []
    return {
        "enabled": g("enabled") == "1", "post_time": g("post_time"), "channel": g("channel"), "channel_title": g("channel_title"),
        "defaults": jobs.default_opts(), "styles": list(media.STYLES), "free_ai": g("free_ai") == "1", "hf_token_set": bool(g("hf_token")),
        "spaces": providers.spaces(), "llm_url": g("llm_url"), "llm_model": g("llm_model"), "llm_key_set": bool(g("llm_key")),
        "ad": {"has": bool(ad), "mime": ad["mime"] if ad else "", "url": g("ad_url"), "text": g("ad_text")},
        "topics": topics, "stats": db.stats(), "busy": jobs.LOCK.locked(),
    }


@route("me")
async def api_me(c, d):
    return _state()


@route("job/start")
async def api_job_start(c, d):
    topic = (d.get("prompt") or "").strip()[:1500] or db.pick_topic()
    o = jobs.clean_opts(d.get("opts") or {})
    if jobs.LOCK.locked() or any(j["state"] in ("queued", "running") for j in jobs.JOBS.values()):
        raise ApiError(409, "busy", "Hozir boshqa video yasalmoqda, tugashini kuting")
    for k in ("scenes", "secs", "voice", "style"):          # tanlangan qiymatlar kunlik avtomatik video uchun ham standart bo'ladi
        db.put(k, str(o[k]))
    return {"job": jobs.start(c["bot"], c["uid"], topic, o), "topic": topic}


@route("job/status")
async def api_job_status(c, d):
    j = jobs.JOBS.get(str(d.get("job")))
    if not j:
        raise ApiError(404, "no_job", "Vazifa topilmadi")
    return {k: j[k] for k in ("state", "text", "pct", "vid", "error")} | {"ai": j.get("ai", 0)}


@route("videos")
async def api_videos(c, d):
    rows = db._q("SELECT id,title,topic,created,posted FROM videos ORDER BY id DESC LIMIT 40")
    return {"items": [dict(r) for r in rows]}


@route("video/send")
async def api_video_send(c, d):
    v = db.video_get(int(d.get("id", 0)))
    if not v:
        raise ApiError(404, "none", "Video topilmadi")
    await c["bot"].send_video(c["uid"], v["file_id"], caption=jobs.caption(v["title"]), supports_streaming=True)
    return {"ok": True}


@route("video/post")
async def api_video_post(c, d):
    if not await jobs.publish(c["bot"], int(d.get("id", 0))):
        raise ApiError(400, "no_channel", "Kanal tanlanmagan")
    return {"ok": True}


@route("video/delete")
async def api_video_delete(c, d):
    db._x("DELETE FROM videos WHERE id=?", (int(d.get("id", 0)),))
    return {"ok": True}


SETTABLE = {"voice": ("auto", "female", "male"), "style": tuple(media.STYLES)}
TEXT_KEYS = ("llm_url", "llm_model", "ad_text", "ad_url")


@route("settings/save")
async def api_settings_save(c, d):
    v = d.get("values") or {}
    if "enabled" in v:
        db.put("enabled", "1" if v["enabled"] else "0")
    if "post_time" in v:
        if not scheduler.parse_time(str(v["post_time"])):
            raise ApiError(400, "bad_time", "Vaqt 18:00 ko'rinishida bo'lsin")
        h, m = scheduler.parse_time(str(v["post_time"]))
        db.put("post_time", f"{h:02d}:{m:02d}")
    if "free_ai" in v:
        db.put("free_ai", "1" if v["free_ai"] else "0")
    if "spaces" in v:
        sp = [s.strip() for s in v["spaces"] if isinstance(s, str) and re.match(r"^[\w.-]+/[\w.-]+$", s.strip())][:8]
        db.put("spaces", json.dumps(sp))
    for k in TEXT_KEYS:
        if k in v:
            db.put(k, str(v[k]).strip()[:300])
    for k in ("hf_token", "llm_key"):                       # bo'sh yuborilsa o'zgarmaydi; o'chirish uchun "__clear__"
        if v.get(k):
            db.put(k, "" if v[k] == "__clear__" else str(v[k]).strip()[:300])
    return _state()


@route("topic/add")
async def api_topic_add(c, d):
    for ln in str(d.get("text", "")).splitlines():
        if ln.strip():
            db.topic_add(ln)
    return _state()


@route("topic/del")
async def api_topic_del(c, d):
    db.topic_del(int(d.get("id", 0)))
    return _state()


@route("ad/save")
async def api_ad_save(c, d):
    if d.get("data"):
        mime = d.get("mime")
        if mime not in ("image/jpeg", "image/png", "image/gif", "video/mp4"):
            raise ApiError(400, "bad_type", "Rasm, GIF yoki MP4 yuboring")
        raw = base64.b64decode(d["data"])
        if len(raw) > 8_000_000:
            raise ApiError(400, "big", "Fayl 8 MB dan oshmasin")
        db.ad_save(mime, raw)
    if not db.ad_get():
        raise ApiError(400, "no_file", "Avval reklama faylini tanlang")
    url = str(d.get("url", "")).strip()
    if url and not re.match(r"^https?://", url):
        raise ApiError(400, "bad_url", "Havola https:// bilan boshlansin")
    db.put("ad_url", url)
    db.put("ad_text", str(d.get("text", "")).strip()[:40] or "Batafsil")
    return _state()


@route("ad/clear")
async def api_ad_clear(c, d):
    db.ad_clear()
    return _state()


@route("channel/set")
async def api_channel_set(c, d):
    ref = str(d.get("ref", "")).strip()
    m = re.search(r"(?:t\.me/|@)([A-Za-z]\w{3,})", ref)
    ref = ("@" + m.group(1)) if m else (int(ref) if re.match(r"^-?\d{5,}$", ref) else None)
    if ref is None:
        raise ApiError(400, "bad_ref", "@username yoki ID yozing")
    try:
        cid, title = await jobs.resolve_channel(c["bot"], ref)
    except Exception as e:
        raise ApiError(400, "chan", str(e) if isinstance(e, ValueError) else "Kanal topilmadi yoki bot unda admin emas")
    db.put("channel", str(cid))
    db.put("channel_title", title)
    return _state()


@route("spaces/test")
async def api_spaces_test(c, d):
    return await providers.test_space(str(d.get("space", "")).strip())


@route("backup")
async def api_backup(c, d):
    r = await backup.run_once(force=True)
    if r != "ok":
        raise ApiError(500, "backup", "Zaxira yuborilmadi (" + r + ")")
    return {"ok": True}
