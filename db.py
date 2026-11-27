"""SQLite: sozlamalar, mavzular, reklama, yaratilgan videolar."""
import random
import sqlite3
import time

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS topics(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, used INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS media(key TEXT PRIMARY KEY, mime TEXT, data BLOB, ver INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS videos(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, topic TEXT, file_id TEXT, created REAL, posted INTEGER DEFAULT 0);
"""
BUILTIN_TOPICS = [
    "Mehribon quyon va yo'qolgan sabzi", "Kichkina mushuk va katta yomg'ir", "Do'stlik haqida: ayiq va ari", "Qo'zichoq tungi o'rmonda",
    "Halol bo'lish: tulki va baliqchi", "Kichkina robot do'st qidiradi", "Dinozavr bola maktabga boradi", "Oy va yulduzlar o'yini",
    "Fil bolasi va kichkina sichqon", "Sehrli qalam chizgan dunyo", "Bog'bon bobo va gul urug'i", "Kit va dengiz sirlari",
    "Uchar gilam sayohati", "Mushuk bilan it do'st bo'ldi", "Tog'dagi kichkina qor odam", "Pingvin issiq o'lkaga boradi",
    "Karamli bog'dagi sehrli qurtcha", "Kichkina yulduzcha yo'lini yo'qotdi", "Boyqush bobo ertagi", "Tulki va uzum",
]
DEFAULTS = {"voice": "auto", "style": "multfilm", "scenes": "6", "secs": "6", "free_ai": "1", "hf_token": "", "llm_url": "", "llm_key": "", "llm_model": "",
            "spaces": '["Lightricks/LTX-Video-Distilled", "Gojoosama/ltx-video-i2v"]', "enabled": "0", "post_time": config.POST_TIME, "channel": config.CHANNEL_ID, "last_post": "", "ad_url": "", "ad_text": "Batafsil", "tries": "0"}


def connect():
    con = sqlite3.connect(config.DB_PATH, timeout=15, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def _q(sql, args=(), one=False):
    con = connect()
    try:
        cur = con.execute(sql, args)
        return cur.fetchone() if one else cur.fetchall()
    finally:
        con.close()


def _x(sql, args=()):
    con = connect()
    try:
        return con.execute(sql, args).lastrowid
    finally:
        con.close()


def init_db():
    con = connect()
    try:
        con.executescript(SCHEMA)
    finally:
        con.close()


def get(k: str) -> str:
    r = _q("SELECT v FROM settings WHERE k=?", (k,), one=True)
    return r["v"] if r else DEFAULTS.get(k, "")


def put(k: str, v: str):
    _x("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))


# mavzular
def topic_add(text: str) -> int:
    return _x("INSERT INTO topics(text) VALUES(?)", (text.strip()[:200],))


def topics():
    return [dict(r) for r in _q("SELECT * FROM topics ORDER BY used, id")]


def topic_del(tid: int):
    _x("DELETE FROM topics WHERE id=?", (tid,))


def pick_topic() -> str:
    r = _q("SELECT id,text FROM topics WHERE used=0 ORDER BY id LIMIT 1", one=True)
    if r:
        _x("UPDATE topics SET used=1 WHERE id=?", (r["id"],))
        return r["text"]
    if _q("SELECT COUNT(*) c FROM topics WHERE used=1", one=True)["c"] and not _q("SELECT 1 FROM topics WHERE used=0", one=True):
        pass
    return random.choice(BUILTIN_TOPICS)


# reklama
def ad_save(mime: str, data: bytes):
    _x("INSERT INTO media(key,mime,data,ver) VALUES('ad',?,?,1) ON CONFLICT(key) DO UPDATE SET mime=excluded.mime,data=excluded.data,ver=ver+1", (mime, data))


def ad_get():
    return _q("SELECT mime,data FROM media WHERE key='ad'", one=True)


def ad_clear():
    _x("DELETE FROM media WHERE key='ad'")
    put("ad_url", "")


# videolar
def video_add(title: str, topic: str, file_id: str) -> int:
    return _x("INSERT INTO videos(title,topic,file_id,created) VALUES(?,?,?,?)", (title, topic, file_id, time.time()))


def video_get(vid: int):
    return _q("SELECT * FROM videos WHERE id=?", (vid,), one=True)


def video_posted(vid: int):
    _x("UPDATE videos SET posted=1 WHERE id=?", (vid,))


def stats():
    return {"videos": _q("SELECT COUNT(*) c FROM videos", one=True)["c"], "posted": _q("SELECT COUNT(*) c FROM videos WHERE posted=1", one=True)["c"],
            "topics": _q("SELECT COUNT(*) c FROM topics WHERE used=0", one=True)["c"]}
