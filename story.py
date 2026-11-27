"""Hikoya: AI (ixtiyoriy) yoki tayyor shablon. Natija: {"title", "scenes":[{"text","image"}]} (o'zbekcha matn, inglizcha rasm tavsifi)."""
import json
import logging
import re
from urllib.parse import quote

import aiohttp

import config
import db

log = logging.getLogger("story")
PROMPT = """Qisqa multfilm hikoyasi yoz. Foydalanuvchi tavsifi/mavzusi: {topic}
Aniq {n} ta sahna bo'lsin. Har sahna taxminan {secs} soniya: "text" — o'zbek tilida (lotin), {words} so'zdan oshmasin, sodda; "who" — kim gapiradi: "narrator", "male" yoki "female"; "image" — shu sahnaning INGLIZCHA vizual tasviri (qahramonlar tashqi ko'rinishi har sahnada bir xil bo'lsin, harakat ham tasvirlansin).
Faqat JSON qaytar: {{"title":"...","scenes":[{{"text":"...","who":"narrator","image":"..."}}]}}"""


def _extract(txt: str):
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except Exception:
        return None
    sc = [s for s in d.get("scenes", []) if isinstance(s, dict) and s.get("text") and s.get("image")]
    if len(sc) < 3:
        return None
    return {"title": str(d.get("title") or "Multfilm")[:80], "scenes": [{"text": str(s["text"])[:260], "who": s.get("who") if s.get("who") in ("narrator", "male", "female") else "narrator", "image": str(s["image"])[:300]} for s in sc[:8]]}


async def _llm(prompt: str):
    timeout = aiohttp.ClientTimeout(total=70)
    async with aiohttp.ClientSession(timeout=timeout) as s:
        url, key, model = (db.get("llm_url") or config.LLM_URL).rstrip("/"), db.get("llm_key") or config.LLM_KEY, db.get("llm_model") or config.LLM_MODEL
        if url and key and model:
            async with s.post(url + "/chat/completions", headers={"Authorization": "Bearer " + key},
                              json={"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.9}) as r:
                j = await r.json()
                return j["choices"][0]["message"]["content"]
        async with s.get("https://text.pollinations.ai/" + quote(prompt), params={"model": "openai"}) as r:   # kalitsiz, bepul
            return await r.text()


def template(topic: str) -> dict:
    t = topic.strip().rstrip(".")
    return {"title": t[:80], "scenes": [
        {"text": f"Bir bor ekan, bir yo'q ekan. {t} haqida mana shunday ertak bor.", "image": f"cute cartoon hero, {t}, sunny meadow, colorful children's book style"},
        {"text": "Kichkina qahramonimiz har kuni yangi narsa o'rganishni juda yaxshi ko'rar edi.", "image": f"same cute cartoon hero smiling and exploring, {t}, bright colors"},
        {"text": "Bir kuni u kutilmagan muammoga duch keldi va nima qilishni bilmay qoldi.", "image": f"same cartoon hero looks worried, {t}, soft evening light"},
        {"text": "Shunda yaxshi do'sti yordamga keldi. Birgalikda hamma narsa osonlashdi!", "image": f"cartoon hero with a friendly animal friend helping together, {t}, warm colors"},
        {"text": "Ular birga topishib, muammoni hal qilishdi va juda xursand bo'lishdi.", "image": f"happy cartoon hero and friend celebrating, confetti, {t}"},
        {"text": "Do'stlik va mehr hamma narsadan kuchli. Ertak shu yerda tugadi!", "image": f"cartoon hero and friend waving goodbye at sunset, {t}, cozy"},
    ]}


def fit_scenes(st: dict, n: int) -> dict:
    sc = st["scenes"]
    if len(sc) > n:
        sc = sc[:n - 1] + [sc[-1]]
    while len(sc) < n:                                      # kam bo'lsa o'rtadagi sahna takrorlanadi (boshqa tasvir bilan)
        sc.insert(len(sc) - 1, {**sc[len(sc) // 2], "image": sc[len(sc) // 2]["image"] + ", different angle, close-up"})
    st["scenes"] = sc
    return st


async def make_story(topic: str, n: int = 6, secs: int = 6) -> dict:
    try:
        st = _extract(await _llm(PROMPT.format(topic=topic, n=n, secs=secs, words=int(secs * 2.2))))
        if st:
            return fit_scenes(st, n)
        log.warning("AI hikoyasi noto'g'ri formatda, shablon ishlatildi")
    except Exception as e:
        log.warning("hikoya AI xatosi: %s", e)
    return fit_scenes(template(topic), n)
