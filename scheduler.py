"""Kunlik avtomatik joylash: belgilangan vaqtda (Toshkent) bitta multfilm."""
import asyncio
import logging
import time
from datetime import datetime, timedelta

import config
import db
import jobs

log = logging.getLogger("scheduler")


def now_local():
    return datetime.utcnow() + timedelta(hours=config.TZ_HOURS)


def parse_time(s: str):
    try:
        h, m = s.strip().split(":")
        h, m = int(h), int(m)
        return (h, m) if 0 <= h < 24 and 0 <= m < 60 else None
    except Exception:
        return None


async def loop(bot):
    nxt = 0.0
    while True:
        await asyncio.sleep(30)
        try:
            if db.get("enabled") != "1" or not db.get("channel") or time.time() < nxt:
                continue
            n = now_local()
            today = n.strftime("%Y-%m-%d")
            hm = parse_time(db.get("post_time")) or (18, 0)
            if db.get("last_post") == today or (n.hour, n.minute) < hm:
                continue
            topic = db.pick_topic()
            try:
                await jobs.auto_post(bot, topic)
                db.put("last_post", today)
                db.put("fails", "0")
                for a in config.ADMIN_IDS:
                    await bot.send_message(a, f"Bugungi multfilm kanalga joylandi.\nMavzu: {topic}")
            except Exception as e:
                fails = int(db.get("fails") or 0) + 1
                db.put("fails", str(fails))
                log.exception("kunlik joylash xatosi")
                nxt = time.time() + 600                      # 10 daqiqadan keyin qayta uriniladi
                if fails >= 3:
                    db.put("last_post", today)               # bugun to'xtatiladi
                    db.put("fails", "0")
                for a in config.ADMIN_IDS:
                    await bot.send_message(a, f"Kunlik multfilm yasalmadi ({fails}-urinish): {str(e)[:200]}" + (" Bugun to'xtatildi." if fails >= 3 else " 10 daqiqadan keyin qayta uriniladi."))
        except Exception:
            log.exception("scheduler")
