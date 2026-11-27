"""Rasm, ovoz va video yasash. Hamma qadam xato bo'lsa zaxira yo'liga o'tadi, shuning uchun video doim chiqadi."""
import asyncio
import io
import logging
import math
import os
import random
import re
import shutil
import tempfile
from urllib.parse import quote

import aiohttp
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import config

log = logging.getLogger("media")
W, H, FPS = config.W, config.H, config.FPS
STYLES = {
    "multfilm": "children's cartoon illustration, vibrant colors, cute characters, soft lighting",
    "pixar": "3d animated movie still, pixar style, cute characters, cinematic lighting",
    "anime": "anime style illustration, studio ghibli inspired, soft colors, detailed background",
    "kitob": "watercolor children's storybook illustration, warm pastel colors",
    "plastilin": "claymation plasticine style, handmade look, bright colors",
}
SUFFIX = ", vertical composition, no text"
VOICES = {"female": "uz-UZ-MadinaNeural", "male": "uz-UZ-SardorNeural"}
MOTIONS = ["zoom_in", "pan_l", "zoom_out", "pan_r", "pan_up", "pan_down"]


def ffmpeg() -> str:
    p = shutil.which("ffmpeg")
    if p:
        return p
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


async def run(*args) -> str:
    p = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    out, err = await p.communicate()
    if p.returncode != 0:
        raise RuntimeError("ffmpeg xatosi: " + err.decode("utf-8", "ignore")[-400:])
    return err.decode("utf-8", "ignore")


async def duration(path: str) -> float:
    p = await asyncio.create_subprocess_exec(ffmpeg(), "-i", path, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    _, err = await p.communicate()
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", err.decode("utf-8", "ignore"))
    return (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) if m else 0.0


# ---------------- rasm ----------------
def font(size: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    try:
        return ImageFont.load_default(size=size)       # Pillow 10.1+: o'lchamli o'rnatilgan shrift
    except TypeError:
        return ImageFont.load_default()


def ascii_text(t: str) -> str:
    return t.replace("ʻ", "'").replace("ʼ", "'").replace("’", "'").replace("‘", "'").replace("`", "'")


def fallback_scene(idx: int, seed: int) -> Image.Image:
    """Internet bo'lmasa: o'zimiz chizgan oddiy multfilm manzara (osmon, tog', quyosh, kulgichi qahramon)."""
    rnd = random.Random(seed * 31 + idx)
    top = [(120, 200, 255), (255, 190, 150), (170, 150, 255), (140, 230, 200)][idx % 4]
    img = Image.new("RGB", (W, H), top)
    d = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(c * (1 - k) + 255 * k * 0.9) for c in top))
    d.ellipse((W - 250, 120, W - 90, 280), fill=(255, 225, 90))
    for i in range(3):
        x, y = rnd.randint(0, W - 200), rnd.randint(250, 520)
        for dx, dy, r in ((0, 0, 60), (55, -20, 70), (115, 5, 55)):
            d.ellipse((x + dx - r, y + dy - r // 2, x + dx + r, y + dy + r // 2 + 20), fill=(255, 255, 255))
    d.ellipse((-200, 820, W + 200, 1500), fill=(90, 200, 110))
    d.ellipse((-300, 960, W // 2, 1600), fill=(60, 170, 90))
    cx, cy = rnd.randint(260, 460), 760
    body = [(255, 140, 90), (120, 160, 255), (255, 120, 180), (255, 200, 80)][idx % 4]
    d.ellipse((cx - 120, cy - 20, cx + 120, cy + 300), fill=body)
    d.ellipse((cx - 130, cy - 170, cx + 130, cy + 90), fill=(255, 224, 189))
    for ex in (-48, 48):
        d.ellipse((cx + ex - 24, cy - 85, cx + ex + 24, cy - 35), fill="white")
        d.ellipse((cx + ex - 10, cy - 72, cx + ex + 12, cy - 48), fill=(40, 40, 60))
    d.arc((cx - 55, cy - 40, cx + 55, cy + 35), 15, 165, fill=(160, 60, 60), width=8)
    d.ellipse((cx - 100, cy - 30, cx - 60, cy), fill=(255, 170, 170))
    d.ellipse((cx + 60, cy - 30, cx + 100, cy), fill=(255, 170, 170))
    return img.filter(ImageFilter.GaussianBlur(0.6))


async def fetch_image(prompt: str, idx: int, seed: int, style: str = "multfilm") -> Image.Image:
    url = "https://image.pollinations.ai/prompt/" + quote(STYLES.get(style, STYLES["multfilm"]) + ", " + prompt + SUFFIX)
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=100)) as s:
            async with s.get(url, params={"width": W, "height": H, "seed": seed + idx, "nologo": "true"}) as r:
                if r.status == 200:
                    im = Image.open(io.BytesIO(await r.read())).convert("RGB")
                    return im
    except Exception as e:
        log.warning("rasm AI xatosi (%s), zaxira rasm", e)
    return fallback_scene(idx, seed)


def fit_cover(im: Image.Image, w: int, h: int) -> Image.Image:
    k = max(w / im.width, h / im.height)
    im = im.resize((math.ceil(im.width * k), math.ceil(im.height * k)), Image.LANCZOS)
    return im.crop(((im.width - w) // 2, (im.height - h) // 2, (im.width - w) // 2 + w, (im.height - h) // 2 + h))


def caption(text: str) -> Image.Image:
    """Pastdagi yozuv (subtitr) — shaffof qatlam. Zoomdan keyin ustiga qo'yiladi, shuning uchun chetlari kesilmaydi."""
    f = font(40)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    words, lines, cur = ascii_text(text).split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= W - 110:
            cur = t
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    lh = 54
    box_h = lh * len(lines) + 36
    y0 = H - 170 - box_h
    d.rounded_rectangle((30, y0, W - 30, y0 + box_h), 28, fill=(0, 0, 0, 150))
    for i, ln in enumerate(lines):
        tw = d.textlength(ln, font=f)
        d.text(((W - tw) / 2, y0 + 18 + i * lh), ln, font=f, fill="white", stroke_width=2, stroke_fill=(0, 0, 0))
    return lay


def label_layer(text: str) -> Image.Image:
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    f = font(30)
    tw = d.textlength(text, font=f)
    d.rounded_rectangle((30, 40, 30 + tw + 40, 96), 14, fill=(0, 0, 0, 200))
    d.text((50, 48), text, font=f, fill="white")
    return lay


# ---------------- ovoz ----------------
async def tts(text: str, path: str, voice: str = "") -> bool:
    try:
        import edge_tts
        await asyncio.wait_for(edge_tts.Communicate(text, voice or config.TTS_VOICE, rate="-5%").save(path), 60)
        return os.path.exists(path) and os.path.getsize(path) > 1000
    except Exception as e:
        log.warning("ovoz xatosi: %s", e)
        return False


# ---------------- video ----------------
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "96k", "-ar", "24000", "-ac", "1"]


def motion_filter(idx: int, dur: float) -> str:
    """Har sahnaga boshqacha harakat: yaqinlashish, uzoqlashish, 4 tomonga siljish."""
    m = MOTIONS[idx % len(MOTIONS)]
    n = max(1, int(dur * FPS))
    if m in ("zoom_in", "zoom_out"):
        z = f"1+0.18*on/{n}" if m == "zoom_in" else f"1.18-0.18*on/{n}"
        return f"scale={int(W*1.5)}:{int(H*1.5)},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS}"
    big = f"scale={int(W*1.2)}:{int(H*1.2)}"
    t = f"t/{dur:.2f}"
    if m == "pan_l":
        return f"{big},crop={W}:{H}:x='(iw-ow)*(1-{t})':y='(ih-oh)/2'"
    if m == "pan_r":
        return f"{big},crop={W}:{H}:x='(iw-ow)*{t}':y='(ih-oh)/2'"
    if m == "pan_up":
        return f"{big},crop={W}:{H}:x='(iw-ow)/2':y='(ih-oh)*(1-{t})'"
    return f"{big},crop={W}:{H}:x='(iw-ow)/2':y='(ih-oh)*{t}'"


async def _encode(inputs: list, chain: str, audio_idx: int, overlay_idx, dur: float, out: str):
    """chain: [0:v] ga qo'llanadigan filtr zanjiri. overlay_idx berilsa — yozuv qatlami ustiga qo'yiladi."""
    fc = f"[0:v]{chain}[bg];"
    fc += f"[bg][{overlay_idx}:v]overlay=0:0,format=yuv420p[v]" if overlay_idx is not None else "[bg]format=yuv420p[v]"
    await run(ffmpeg(), "-y", *inputs, "-filter_complex", fc, "-map", "[v]", "-map", f"{audio_idx}:a", "-t", f"{dur:.2f}", *ENC, "-shortest", out)


def _audio_in(audio: str):
    return ["-i", audio] if audio else ["-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono"]


async def clip_from_image(img_path: str, audio: str, dur: float, out: str, idx: int, overlay: str = ""):
    """Rasm -> harakatlanuvchi klip (6 xil harakat), ovoz bilan (ovoz yo'q bo'lsa jimlik)."""
    ins = ["-loop", "1", "-framerate", str(FPS), "-i", img_path]
    ov = None
    if overlay:
        ins += ["-loop", "1", "-framerate", str(FPS), "-i", overlay]; ov = 1
    ins += _audio_in(audio)
    await _encode(ins, motion_filter(idx, dur), 2 if overlay else 1, ov, dur, out)


async def clip_from_video(src: str, audio: str, dur: float, out: str, overlay: str = ""):
    """AI yasagan klip -> 9:16, ovoz uzunligiga moslanadi (qisqa bo'lsa sekinlatiladi, keyin oxirgi kadr ushlanadi)."""
    cd = await duration(src) or dur
    ratio = min(1.6, dur / cd) if cd < dur else 1.0
    chain = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}"
    if ratio > 1.01:
        chain += f",setpts=PTS*{ratio:.3f}"
    chain += f",tpad=stop_mode=clone:stop_duration={dur:.2f}"
    ins = ["-i", src]
    ov = None
    if overlay:
        ins += ["-loop", "1", "-framerate", str(FPS), "-i", overlay]; ov = 1
    ins += _audio_in(audio)
    await _encode(ins, chain, 2 if overlay else 1, ov, dur, out)


async def has_audio(path: str) -> bool:
    p = await asyncio.create_subprocess_exec(ffmpeg(), "-i", path, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    _, err = await p.communicate()
    return "Audio:" in err.decode("utf-8", "ignore")


async def ad_clip(ad, tmp: str, out: str) -> bool:
    """Admin reklamasi (rasm / GIF / MP4) -> 5-8 soniyalik klip."""
    try:
        src = os.path.join(tmp, "ad_src")
        open(src, "wb").write(bytes(ad["data"]))
        vf = f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,format=yuv420p"
        if ad["mime"] in ("video/mp4", "image/gif"):
            aud = ["-map", "0:v", "-map", "0:a"] if (ad["mime"] == "video/mp4" and await has_audio(src)) else ["-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-map", "0:v", "-map", "1:a"]
            await run(ffmpeg(), "-y", "-i", src, *( [] ), *aud, "-vf", vf, "-t", "8", *ENC, "-shortest", out)
        else:
            im = fit_cover(Image.open(io.BytesIO(bytes(ad["data"]))).convert("RGB"), W, H)
            p, lp = os.path.join(tmp, "ad.png"), os.path.join(tmp, "ad_l.png")
            im.save(p); label_layer("REKLAMA").save(lp)
            await clip_from_image(p, "", 5.0, out, 0, lp)
        return True
    except Exception as e:
        log.warning("reklama klipi yasalmadi: %s", e)
        return False


async def build_video(story: dict, ad=None, progress=None, seed: int = None, opts: dict = None) -> dict:
    """Qaytaradi: {"path", "duration", "dir", "ai_clips"}. Chaqiruvchi oxirida shutil.rmtree(dir) qiladi.
    opts: secs (sahna uzunligi 5-8), voice (auto|female|male), style."""
    import providers
    opts = opts or {}
    secs = max(5, min(8, int(opts.get("secs", 6))))
    style, vmode = opts.get("style", "multfilm"), opts.get("voice", "auto")
    seed = seed if seed is not None else random.randint(1, 10**6)
    tmp = tempfile.mkdtemp(prefix="mult_")
    note = progress or (lambda t: asyncio.sleep(0))
    clips, scenes, ai_n = [], story["scenes"], 0
    for i, sc in enumerate(scenes):
        head = f"Sahna {i + 1}/{len(scenes)}"
        await note(f"{head}: rasm chizilmoqda…")
        im = fit_cover(await fetch_image(sc["image"], i, seed, style), W, H)
        png = os.path.join(tmp, f"s{i}.png")
        im.save(png)
        cap_png = os.path.join(tmp, f"s{i}_c.png")
        caption(sc["text"]).save(cap_png)
        await note(f"{head}: ovoz yozilmoqda…")
        who = sc.get("who", "narrator")
        voice = VOICES["female"] if vmode == "female" else VOICES["male"] if vmode == "male" else (VOICES["male"] if who == "male" else VOICES["female"])
        mp3 = os.path.join(tmp, f"s{i}.mp3")
        ok = await tts(sc["text"], mp3, voice)
        vdur = (await duration(mp3)) if ok else 0
        dur = max(float(secs), vdur + 0.5) if ok else max(float(secs), len(sc["text"]) / 13)
        out = os.path.join(tmp, f"c{i}.mp4")
        ai = os.path.join(tmp, f"ai{i}.mp4")
        used_ai = False
        if await providers.animate(sc["image"] + ", " + STYLES.get(style, ""), png, secs, ai, lambda t, h=head: note(f"{h}: {t}")):
            try:
                await clip_from_video(ai, mp3 if ok else "", dur, out, cap_png)
                used_ai = True; ai_n += 1
            except Exception as e:
                log.warning("AI klipni moslab bo'lmadi: %s", e)
        if not used_ai:
            await note(f"{head}: animatsiya yasalmoqda…")
            await clip_from_image(png, mp3 if ok else "", dur, out, i, cap_png)
        clips.append(out)
        if ad and i == len(scenes) // 2 - 1:                    # reklama videoning o'rtasida
            await note("Reklama qo'shilmoqda…")
            ac = os.path.join(tmp, "ad.mp4")
            if await ad_clip(ad, tmp, ac):
                clips.append(ac)
    await note("Video yig'ilmoqda…")
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join(f"file '{c}'\n" for c in clips))
    final = os.path.join(tmp, "final.mp4")
    await run(ffmpeg(), "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", final)
    return {"path": final, "duration": await duration(final), "dir": tmp, "ai_clips": ai_n}
