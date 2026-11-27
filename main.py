"""Ishga tushirish: bot (polling) + kunlik jadval + kichik veb-server (Render uchun) bitta jarayonda."""
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiohttp import web

import backup
import bot as bot_mod
import pathlib
import webapi
import config
import db
import scheduler


ROOT = pathlib.Path(__file__).parent


async def health(_):
    return web.Response(text="Multfilm boti ishlayapti", content_type="text/plain")


async def index(_):
    return web.Response(text=(ROOT / "index.html").read_text(encoding="utf-8"), content_type="text/html", headers={"Cache-Control": "no-store"})


async def api(request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    dev = int(request.headers["X-Dev-User"]) if config.DEV and request.headers.get("X-Dev-User", "").isdigit() else None
    try:
        res = await webapi.dispatch(request.match_info["path"], body, dev)
        return web.json_response(res, dumps=lambda o: __import__("json").dumps(o, default=str))
    except webapi.ApiError as e:
        return web.json_response({"error": e.code, "message": e.msg}, status=e.status)


async def main():
    logging.basicConfig(level=logging.INFO)
    if not config.BOT_TOKEN or not config.ADMIN_IDS:
        raise SystemExit("BOT_TOKEN va ADMIN_IDS ni sozlang (.env.example ga qarang)")
    bot = Bot(config.BOT_TOKEN)
    await backup.restore_if_empty()
    db.init_db()
    webapi.BOT["bot"] = bot
    app = web.Application(client_max_size=12 * 1024 * 1024)
    app.router.add_get("/", index)
    app.router.add_get("/health", health)
    app.router.add_post("/api/{path:.+}", api)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", config.PORT).start()
    asyncio.create_task(scheduler.loop(bot))
    asyncio.create_task(backup.loop())
    dp = Dispatcher()
    dp.include_router(bot_mod.router)
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
