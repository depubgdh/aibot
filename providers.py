"""Bepul AI video: Hugging Face Space'lar zanjiri (gradio_client). Birinchisi ishlamasa — keyingisi, hammasi ishlamasa False
qaytadi va media.py shu sahnani o'zi animatsiya qiladi. Space'ning API'si oldindan noma'lum bo'lgani uchun u /info orqali o'qilib, parametrlar nomiga qarab to'ldiriladi."""
import asyncio
import json
import logging
import os
import shutil
import tempfile

import db

log = logging.getLogger("providers")
NEG = "blurry, distorted, deformed, text, watermark, low quality"
IMG_COMPONENTS = ("image", "file", "video", "imageeditor")


def spaces() -> list:
    try:
        v = json.loads(db.get("spaces") or "[]")
        return [s.strip() for s in v if isinstance(s, str) and s.strip()]
    except Exception:
        return []


def _is_img(p: dict) -> bool:
    c = str(p.get("component", "")).lower()
    t = json.dumps(p.get("python_type", ""), default=str).lower()
    return c in IMG_COMPONENTS or "filepath" in t or "url" in t


def pick_endpoint(info: dict, has_image: bool):
    """Mos endpoint: rasmdan video (i2v) afzal, bo'lmasa matndan video (t2v). Qaytaradi (api_name, parametrlar) yoki None."""
    eps = (info or {}).get("named_endpoints") or {}
    def score(name, ep):
        n = name.lower()
        ps = ep.get("parameters", [])
        has_prompt = any(any(k in (p.get("parameter_name") or p.get("label") or "").lower() for k in ("prompt", "text", "description")) for p in ps)
        has_img = any(_is_img(p) for p in ps)
        sc = 0
        if has_image and (has_img or any(k in n for k in ("i2v", "image_to_video", "img2vid", "image2video"))):
            sc += 10
        if (not has_image) and any(k in n for k in ("t2v", "text_to_video", "text2video")):
            sc += 10
        if has_prompt:
            sc += 3
        if any(k in n for k in ("video", "generate", "predict")):
            sc += 2
        if has_img and not has_image:
            sc -= 20                                   # rasm kerak, lekin bizda yo'q
        if any(k in n for k in ("upscale", "extend", "examples", "load", "reset", "clear", "lora")):
            sc -= 8
        return sc
    best = max(eps.items(), key=lambda kv: score(*kv), default=None)
    if not best or score(*best) < 3:
        return None
    return best[0], best[1].get("parameters", [])


def build_args(params: list, prompt: str, image_path, secs: int, minimal=False):
    """Parametrlarni nomiga qarab to'ldiradi (kwargs). minimal=True: faqat prompt va rasm, qolgani standart."""
    from gradio_client import handle_file
    kw, img_used = {}, False
    for p in params:
        name = p.get("parameter_name") or p.get("label") or ""
        low = name.lower()
        has_def = p.get("parameter_has_default", False)
        if _is_img(p) and not img_used and image_path and "audio" not in low:
            kw[name] = handle_file(image_path); img_used = True
        elif "negative" in low:
            kw[name] = NEG
        elif any(k in low for k in ("prompt", "text", "description", "caption")):
            kw[name] = prompt
        elif not minimal and any(k in low for k in ("duration", "seconds", "length")) and not any(k in low for k in ("frame", "step")):
            kw[name] = secs
        elif has_def:
            continue                                    # standart qiymatni Space o'zi qo'yadi
        elif "seed" in low:
            kw[name] = 42
        elif "randomize" in low:
            kw[name] = True
    return kw


def find_video(res):
    """Natijadan video fayl yo'lini topadi (tuple/dict/str — hamma ko'rinishda)."""
    if isinstance(res, str):
        return res if res.lower().endswith((".mp4", ".webm", ".mov")) and os.path.exists(res) else None
    if isinstance(res, dict):
        for k in ("video", "path", "value", "name"):
            if k in res:
                r = find_video(res[k])
                if r:
                    return r
        for v in res.values():
            r = find_video(v)
            if r:
                return r
    if isinstance(res, (list, tuple)):
        for v in res:
            r = find_video(v)
            if r:
                return r
    return None


def _sync_animate(space: str, prompt: str, image_path, secs: int, out: str, token: str) -> bool:
    from gradio_client import Client
    kw = {"hf_token": token} if token else {}
    client = Client(space, verbose=False, **kw)
    info = client.view_api(return_format="dict", print_info=False)
    ep = pick_endpoint(info, bool(image_path))
    if not ep and image_path:
        ep = pick_endpoint(info, False)
        image_path = None
    if not ep:
        raise RuntimeError("mos endpoint topilmadi")
    api_name, params = ep
    last = None
    for minimal in (False, True):                       # avval to'liq, xato bo'lsa faqat prompt+rasm
        try:
            res = client.predict(api_name=api_name, **build_args(params, prompt, image_path, secs, minimal))
            v = find_video(res)
            if v:
                shutil.copy(v, out)
                return True
            last = RuntimeError("natijada video yo'q")
        except Exception as e:
            last = e
            if "quota" in str(e).lower() or "limit" in str(e).lower():
                break
    raise last or RuntimeError("noma'lum xato")


async def animate(prompt: str, image_path, secs: int, out: str, status=None) -> bool:
    """Space'larni ketma-ket sinaydi. True — `out` faylida video bor."""
    if db.get("free_ai") != "1":
        return False
    token = db.get("hf_token")
    for sp in spaces():
        try:
            if status:
                await status(f"AI video: {sp}")
            ok = await asyncio.wait_for(asyncio.to_thread(_sync_animate, sp, prompt, image_path, secs, out, token), 300)
            if ok and os.path.exists(out) and os.path.getsize(out) > 5000:
                return True
        except Exception as e:
            log.warning("Space %s ishlamadi: %s", sp, str(e)[:200])
    return False


async def test_space(space: str) -> dict:
    """Mini App'dagi «Tekshirish»: Space'ga ulanadi va qaysi endpoint tanlanishini ko'rsatadi (video yasamaydi — kvotani sarflamaydi)."""
    def run():
        from gradio_client import Client
        tok = db.get("hf_token")
        c = Client(space, verbose=False, **({"hf_token": tok} if tok else {}))
        info = c.view_api(return_format="dict", print_info=False)
        ep = pick_endpoint(info, True)
        return {"ok": bool(ep), "endpoint": ep[0] if ep else "", "endpoints": list((info.get("named_endpoints") or {}).keys())[:8],
                "params": [(p.get("parameter_name") or p.get("label")) for p in (ep[1] if ep else [])][:12]}
    try:
        return await asyncio.wait_for(asyncio.to_thread(run), 90)
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}
