# Finviz 7 ko'rsatkichli aksiya skrineri

Finviz ma'lumotlari asosida aksiyalarni 7 ta fundamental ko'rsatkich bo'yicha saralaydigan vosita.
Ikki usulda ishlaydi: **veb-sahifa** (brauzerda) va **buyruq qatori** (CLI).

| # | Ko'rsatkich | Ma'nosi |
|---|-------------|---------|
| 1 | P/E | Narx / foyda |
| 2 | EPS o'sishi | Bir aksiyaga foydaning shu yilgi o'sishi |
| 3 | Qarz / kapital | Qarz yuki |
| 4 | P/FCF | Narx / erkin pul oqimi |
| 5 | ROE | O'z kapitali rentabelligi |
| 6 | Sof foyda marjasi | Tushumdan sof foyda ulushi |
| 7 | Tushum o'sishi (5 yil) | Savdo hajmining o'sish sur'ati |

Har bir aksiyaga 0-100 oralig'ida **sifat balli** beriladi (7 ko'rsatkichning o'rtachasi,
kamida 5 tasi mavjud bo'lsa). Bu dastlabki saralash uchun, investitsiya maslahati emas.

## Fayllar

| Fayl | Vazifasi |
|------|----------|
| `app.py` | Flask veb-ilova (sahifa + API) |
| `screener_core.py` | Filtrlar, Finviz so'rovi va ball hisobi (umumiy mantiq) |
| `finviz_7_korsatkich_screener.py` | Buyruq qatori versiyasi |
| `requirements.txt` | Kerakli kutubxonalar |

## O'rnatish (virtual muhit bilan)

Python 3.10 yoki yangiroq kerak. Loyiha papkasida:

**Windows (PowerShell):**
```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
Agar `Activate.ps1` ruxsat bermasa, bir marta shuni ishga tushiring:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

**Windows (CMD):**
```bat
python -m venv venv
venv\Scripts\activate.bat
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Muhit faol bo'lsa, terminal boshida `(venv)` ko'rinadi. Chiqish uchun: `deactivate`.

## Veb-sahifani ishga tushirish

```bash
python app.py
```

Brauzerda oching: <http://127.0.0.1:5000>

Filtrlarni tanlab **"Skrinerni ishga tushirish"** tugmasini bosing. Finviz'dan ma'lumot olish
10-30 soniya olishi mumkin. Bir xil so'rovlar 10 daqiqa davomida keshdan beriladi.

Sozlamalar (ixtiyoriy):

| O'zgaruvchi | Default | Izoh |
|-------------|---------|------|
| `PORT` | `5000` | Server porti |
| `HOST` | `127.0.0.1` | Faqat shu kompyuterdan ochiladi. Tarmoqqa ochish uchun `0.0.0.0` (ehtiyot bo'ling) |

Masalan, PowerShell'da: `$env:PORT=8080; python app.py`

## Buyruq qatori (CLI)

```bash
python finviz_7_korsatkich_screener.py
python finviz_7_korsatkich_screener.py --pe 20 --roe 20 --top 15
python finviz_7_korsatkich_screener.py --sector Technology --cap "+Large (over $10bln)"
python finviz_7_korsatkich_screener.py --pfcf any      # filtrni o'chirish
```

Natija jadval ko'rinishida chiqadi va `finviz_natija.csv` fayliga saqlanadi.

Filtr qiymatlari Finviz'ning qat'iy qadamlariga yaxlitlanadi (masalan `--pe 22` -> 20):

| Filtr | Ruxsat etilgan qiymatlar |
|-------|--------------------------|
| `--pe` (ko'pi bilan) | 5, 10, 15 ... 50 |
| `--eps` (kamida, %) | 0 (musbat), 5, 10 ... 30 |
| `--de` (ko'pi bilan) | 0.1, 0.2 ... 1.0 |
| `--pfcf` (ko'pi bilan) | 5, 10 ... 50, 60, 70 ... 100 |
| `--roe` (kamida, %) | 5, 10 ... 50 |
| `--margin` (kamida, %) | 5, 10 ... 50 |
| `--sales` (kamida, %) | 0 (musbat), 5, 10 ... 30 |

## Muammolar

- **"Finviz'dan ma'lumot olib bo'lmadi"**: Finviz so'rovlarni cheklashi mumkin. 1-2 daqiqa kutib,
  qayta urinib ko'ring. Internet aloqasini ham tekshiring.
- **"Kerakli ustunlar topilmadi"**: Finviz sahifa tuzilmasini o'zgartirgan bo'lishi mumkin.
  `pip install -U finvizfinance` qiling. Yordam bermasa, xabardagi ustunlar ro'yxati bilan Issue oching.
- **Hech narsa topilmadi**: filtrlarni yumshating (masalan P/E ni 40 ga, ROE ni 10% ga).

## Ogohlantirish

Vosita ochiq Finviz sahifalaridan foydalanadi. Ma'lumotlar kechikishi yoki xato bo'lishi mumkin.
Ball oddiy formula bo'yicha hisoblanadi, shuning uchun yakuniy qaror qilishdan oldin har bir
kompaniyani alohida o'rganing.

## GitHub'ga yuklash

`venv/` papkasi `.gitignore` orqali chiqarib tashlangan: u GitHub'ga yuklanmaydi va
boshqa kompyuterda `requirements.txt` dan qayta yaratiladi.

```bash
git init
git add .
git commit -m "Finviz 7 ko'rsatkichli skriner"
git branch -M main
git remote add origin https://github.com/sardor9/finviz-screener.git
git push -u origin main
```
