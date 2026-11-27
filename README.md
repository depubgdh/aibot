# Kunlik multfilm boti (v2, Mini App bilan)

Bot har kuni kanalga multfilm joylaydi. Mini App'da videoni o'zingiz tasvirlab yasatasiz.

## Qanday ishlaydi (hammasi bepul)
1. Hikoya: bepul matn AI (Pollinations) yoki o'zingiz kiritgan OpenAI-mos xizmat (Groq va b.). Ishlamasa tayyor shablon.
2. Rasm: Pollinations (bepul). Ishlamasa o'zimizning chizilgan sahna.
3. Animatsiya: Hugging Face Space'lar ketma-ket sinaladi (Mini App > Sozlamalar). Hammasi band/kvota tugagan bo'lsa, sahna ffmpeg bilan jonlantiriladi (zoom/pan).
4. Ovoz: edge-tts (uz-UZ Madina/Sardor), har sahnaga o'z joyida.
5. ffmpeg hammasini bitta 720x1280 videoga yig'adi; o'rtasiga reklama qo'shiladi.

Eslatma: bepul HF Space'larning kvotasi kichik va ba'zan ishlamaydi; Space nomlari ham o'zgarishi mumkin. Sozlamalarda «tekshirish» tugmasi bor, o'zingiz boshqa Space qo'shishingiz mumkin. Hugging Face tokenini (bepul, read) FAQAT Mini App sozlamalariga kiriting, chatga yubormang.

## Render
- Build: `pip install -r requirements.txt`, Start: `python main.py`
- Env: BOT_TOKEN, ADMIN_IDS (vergul bilan), WEBAPP_URL (Render https manzili), ixtiyoriy CHANNEL_ID, POST_TIME, TZ_HOURS
- Bepul Render uxlab qoladi: UptimeRobot bilan `/health` ni har 5 daqiqada ping qiling, aks holda kunlik joylash o'tib ketadi.
- Sozlamalar zaxirasi adminga pin qilingan `multbot-backup.sqlite3` faylida; yangi deployda fayl yuborsangiz tiklanadi.
- Kanalga joylash uchun botni kanalga admin qiling.

## Mahalliy sinash
`DEV=1` qo'ying, brauzerda `/?dev=1` oching (faqat sinash uchun, serverda yoqmang).
