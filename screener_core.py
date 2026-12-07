"""
Finviz 7 ko'rsatkich screener - umumiy mantiq (veb va CLI uchun).

Asl skriptdagi xatolar bu yerda tuzatilgan:
  1. Finviz filtrlari faqat qat'iy qadamlarni qabul qiladi (P/E: 5, 10, 15 ...).
     Ixtiyoriy son kiritilsa finvizfinance xato beradi. Endi qiymat eng yaqin
     ruxsat etilgan qadamga keltiriladi va ro'yxat bilan tekshiriladi.
  2. finvizfinance foizlarni kasrga aylantirib beradi (25% -> 0.25). Eski kod
     buni 0-40 shkalasida baholagani uchun ROE, marja va o'sish deyarli 0 ball olardi.
  3. "Sales Q/Q" Financial ko'rinishida yo'q edi -> ustun NaN bo'lib, butun ball
     NaN chiqardi. Endi 5 yillik tushum o'sishi (docstringdagi 7-ko'rsatkich) olinadi.
  4. Bitta ko'rsatkich yo'q bo'lsa butun ball yo'qolardi. Endi mavjud
     ko'rsatkichlar bo'yicha o'rtacha olinadi (kamida 5 ta bo'lsa).
  5. Valuation + Financial + Overview uchun 3 ta alohida so'rov o'rniga
     bitta "Custom" ko'rinish ishlatiladi (tezroq, Finviz'ni kamroq yuklaydi).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from finvizfinance.constants import filter_dict
from finvizfinance.screener.custom import Custom

# Finviz "Custom" ko'rinishidagi ustun raqamlari
# 1 Ticker, 2 Company, 3 Sector, 4 Industry, 6 Market Cap, 7 P/E, 13 P/FCF,
# 17 EPS this Y, 21 Sales past 5Y, 33 ROE, 38 Debt/Eq, 41 Profit M, 65 Price, 66 Change
COLUMN_IDS = [1, 2, 3, 4, 6, 7, 13, 17, 21, 33, 38, 41, 65, 66]

# Finviz sarlavhalari turli ko'rinishda kelishi mumkin; hammasini bitta nomga keltiramiz.
ALIASES = {
    "ticker": "ticker",
    "company": "company",
    "sector": "sector",
    "industry": "industry",
    "marketcap": "mcap",
    "price": "price",
    "change": "change",
    "pe": "pe",
    "pfcf": "pfcf",
    "pfreecashflow": "pfcf",
    "epsthisy": "eps_g",
    "epsgrowththisyear": "eps_g",
    "salespast5y": "sales5",
    "salesgrowthpast5years": "sales5",
    "roe": "roe",
    "returnonequity": "roe",
    "debteq": "de",
    "totaldebtequity": "de",
    "profitm": "margin",
    "netprofitmargin": "margin",
}
REQUIRED = ["ticker", "pe", "pfcf", "eps_g", "sales5", "roe", "de", "margin"]


# --------------------------------------------------------------------------
# Filtrlar
# --------------------------------------------------------------------------
def _steps(a: float, b: float, s: float) -> list[float]:
    out, v = [], a
    while v <= b + 1e-9:
        out.append(round(v, 2))
        v += s
    return out


def _under(v: float) -> str:
    return f"Under {v:g}"


def _growth(v: float) -> str:
    return "Positive (>0%)" if v == 0 else f"Over {v:g}%"


@dataclass(frozen=True)
class Spec:
    id: str
    finviz_key: str
    label: str
    hint: str
    values: list[float]
    default: float | None
    fmt: Callable[[float], str] = field(repr=False)


SPECS: list[Spec] = [
    Spec("pe", "P/E", "P/E - ko'pi bilan", "Narx / foyda. Past bo'lsa arzonroq.",
         _steps(5, 50, 5), 25, _under),
    Spec("eps", "EPS growththis year", "EPS o'sishi (shu yil) - kamida",
         "0 = shunchaki musbat bo'lsin.", [0, 5, 10, 15, 20, 25, 30], 0, _growth),
    Spec("de", "Debt/Equity", "Qarz / kapital - ko'pi bilan",
         "Past bo'lsa qarz yuki kam.", _steps(0.1, 1.0, 0.1), 1.0, _under),
    Spec("pfcf", "Price/Free Cash Flow", "Narx / erkin pul oqimi - ko'pi bilan",
         "Past bo'lsa pul oqimi narxga nisbatan kuchli.",
         _steps(5, 50, 5) + _steps(60, 100, 10), 30, _under),
    Spec("roe", "Return on Equity", "ROE (%) - kamida",
         "O'z kapitalidan olinayotgan foyda.", _steps(5, 50, 5), 15,
         lambda v: f"Over +{v:g}%"),
    Spec("margin", "Net Profit Margin", "Sof foyda marjasi (%) - kamida",
         "Tushumning qancha qismi sof foydaga aylanadi.", _steps(5, 50, 5), 10,
         lambda v: f"Over {v:g}%"),
    Spec("sales", "Sales growthpast 5 years", "Tushum o'sishi (5 yil) - kamida",
         "0 = shunchaki musbat bo'lsin.", [0, 5, 10, 15, 20, 25, 30], 0, _growth),
]
SPEC_BY_ID = {s.id: s for s in SPECS}


def _valid_options(key: str) -> list[str]:
    return [o for o in filter_dict[key]["option"].keys() if o != "Any"]


SECTORS = _valid_options("Sector")
MARKET_CAPS = _valid_options("Market Cap.")


def snap(value: float, choices: list[float]) -> float:
    """Kiritilgan sonni eng yaqin ruxsat etilgan qadamga keltiradi."""
    return min(choices, key=lambda c: abs(c - value))


def build_filters(params: dict) -> dict[str, str]:
    """params: {'pe': 25, 'roe': None, 'sector': 'Technology', ...}
    None yoki 'any' - filtr o'chirilgan. Natija finvizfinance uchun tayyor lug'at."""
    filters: dict[str, str] = {}
    for spec in SPECS:
        raw = params.get(spec.id)
        if raw is None or raw == "any":
            continue
        value = snap(float(raw), spec.values)
        text = spec.fmt(value)
        if text not in filter_dict[spec.finviz_key]["option"]:
            raise ValueError(f"Finviz '{spec.finviz_key}' uchun '{text}' qiymatini qabul qilmaydi")
        filters[spec.finviz_key] = text

    sector = params.get("sector")
    if sector and sector != "any":
        if sector not in SECTORS:
            raise ValueError("Noto'g'ri sektor")
        filters["Sector"] = sector

    cap = params.get("cap")
    if cap and cap != "any":
        if cap not in MARKET_CAPS:
            raise ValueError("Noto'g'ri market cap qiymati")
        filters["Market Cap."] = cap
    return filters


# --------------------------------------------------------------------------
# Ma'lumot olish
# --------------------------------------------------------------------------
def fetch_frame(filters: dict[str, str], limit: int = 100):
    """Finviz'dan filtrlangan aksiyalarni bitta so'rov-oqimda oladi
    (eng katta market cap'lilar birinchi)."""
    scr = Custom()
    scr.set_filter(filters_dict=filters)
    return scr.screener_view(
        order="Market Cap.",
        ascend=False,
        limit=limit,
        verbose=0,
        columns=list(COLUMN_IDS),
        sleep_sec=1,
    )


def normalize_frame(df):
    """Ustun nomlarini bir xil ko'rinishga keltiradi va kerakli ustunlarni tekshiradi."""
    rename = {}
    for col in df.columns:
        key = re.sub(r"[^a-z0-9]", "", str(col).lower())
        if key in ALIASES and ALIASES[key] not in rename.values():
            rename[col] = ALIASES[key]
    df = df.rename(columns=rename)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise RuntimeError(
            f"Finviz javobida kerakli ustunlar topilmadi: {missing}. "
            f"Kelgan ustunlar: {list(df.columns)}"
        )
    return df


def _num(x):
    """Qiymatni float'ga o'giradi; bo'sh/'-'/NaN -> None."""
    if x is None:
        return None
    if isinstance(x, str):
        s = x.strip().replace(",", "").rstrip("%")
        if s in ("", "-"):
            return None
        try:
            return float(s)
        except ValueError:
            return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def _pct(x):
    """Foiz qiymatini 0-100 shkalasiga keltiradi.
    finvizfinance kasr beradi (0.25) -> 25.0; matn bo'lsa ('25.3%') -> 25.3."""
    if isinstance(x, str):
        return _num(x)
    v = _num(x)
    return None if v is None else v * 100.0


# --------------------------------------------------------------------------
# Sifat balli (0-100)
# --------------------------------------------------------------------------
# kalit, nomi, quyi chegara, yuqori chegara, "yuqori yaxshimi?"
METRICS = [
    ("pe", "P/E", 0, 40, False),
    ("eps_g", "EPS o'sishi", 0, 40, True),
    ("de", "Qarz/kapital", 0, 1.5, False),
    ("pfcf", "P/FCF", 0, 40, False),
    ("roe", "ROE", 0, 40, True),
    ("margin", "Sof marja", 0, 30, True),
    ("sales5", "Tushum o'sishi (5y)", 0, 25, True),
]
MIN_METRICS = 5


def _norm(x, lo, hi, higher_better):
    if x is None:
        return None
    x = min(max(x, lo), hi)
    s = (x - lo) / (hi - lo) * 100.0
    return s if higher_better else 100.0 - s


def quality_score(vals: dict):
    """7 ta ko'rsatkich bo'yicha o'rtacha ball. Kamida MIN_METRICS ta bo'lmasa None."""
    parts = {}
    for key, _label, lo, hi, hb in METRICS:
        v = vals.get(key)
        if key in ("pe", "pfcf") and v is not None and v <= 0:
            v = None  # manfiy P/E va P/FCF ma'nosiz
        parts[key] = _norm(v, lo, hi, hb)
    have = [p for p in parts.values() if p is not None]
    if len(have) < MIN_METRICS:
        return None, parts
    return round(sum(have) / len(have), 1), parts


def frame_to_rows(df) -> list[dict]:
    df = normalize_frame(df)
    rows = []
    for rec in df.to_dict("records"):
        vals = {
            "pe": _num(rec.get("pe")),
            "eps_g": _pct(rec.get("eps_g")),
            "de": _num(rec.get("de")),
            "pfcf": _num(rec.get("pfcf")),
            "roe": _pct(rec.get("roe")),
            "margin": _pct(rec.get("margin")),
            "sales5": _pct(rec.get("sales5")),
        }
        score, parts = quality_score(vals)
        change = _pct(rec.get("change"))
        rows.append({
            "ticker": str(rec.get("ticker", "")).strip(),
            "company": str(rec.get("company", "") or ""),
            "sector": str(rec.get("sector", "") or ""),
            "industry": str(rec.get("industry", "") or ""),
            "mcap": _num(rec.get("mcap")),
            "price": _num(rec.get("price")),
            "change": change,
            **vals,
            "score": score,
            "parts": {k: (None if v is None else round(v, 1)) for k, v in parts.items()},
        })
    rows.sort(key=lambda r: (r["score"] is None, -(r["score"] or 0)))
    return rows


def screen(params: dict, limit: int = 100) -> dict:
    filters = build_filters(params)
    df = fetch_frame(filters, limit=limit)
    rows = [] if df is None or len(df) == 0 else frame_to_rows(df)
    return {
        "asof": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "filters": filters,
        "count": len(rows),
        "rows": rows,
    }
