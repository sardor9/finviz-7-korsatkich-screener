"""
Finviz 7 Ko'rsatkich Screener (buyruq qatori versiyasi, tuzatilgan)

Ko'rsatkichlar: P/E, EPS o'sishi, Qarz/Kapital, Narx/Erkin pul oqimi, ROE,
Sof foyda marjasi, Tushum o'sishi (5 yil).

ISHLATISH:
    python finviz_7_korsatkich_screener.py
    python finviz_7_korsatkich_screener.py --pe 20 --roe 20 --top 15
    python finviz_7_korsatkich_screener.py --sector Technology --cap "+Large (over $10bln)"

Filtr qiymatlari Finviz'ning qat'iy qadamlariga yaxlitlanadi
(masalan, --pe 22 -> 20). Filtrni o'chirish uchun: --pe any
"""
import argparse
import csv
import sys

import screener_core as core


def parse_value(text):
    return None if text == "any" else float(text)


def main():
    p = argparse.ArgumentParser(description="Finviz 7-ko'rsatkich aksiya screener")
    for spec in core.SPECS:
        p.add_argument(f"--{spec.id}", default=str(spec.default), type=str,
                       help=f"{spec.label} (default: {spec.default}; 'any' = o'chirish)")
    p.add_argument("--sector", default="any", help=f"Sektor: {', '.join(core.SECTORS)}")
    p.add_argument("--cap", default="any", help=f"Market cap: {', '.join(core.MARKET_CAPS)}")
    p.add_argument("--top", type=int, default=20, help="Nechta aksiya ko'rsatilsin")
    p.add_argument("--out", default="finviz_natija.csv", help="CSV fayl nomi")
    args = p.parse_args()

    params = {s.id: parse_value(getattr(args, s.id)) for s in core.SPECS}
    params["sector"], params["cap"] = args.sector, args.cap

    try:
        filters = core.build_filters(params)
    except ValueError as exc:
        sys.exit(f"Xato: {exc}")

    print("Filtrlar:")
    for k, v in filters.items():
        print(f"  {k}: {v}")
    print("\nFinviz'dan ma'lumot olinmoqda...\n")

    result = core.screen(params, limit=max(args.top, 1))
    rows = result["rows"][: args.top]
    if not rows:
        print("Hech narsa topilmadi. Filtrlarni yumshating (masalan --pe 40).")
        return

    cols = ["ticker", "company", "sector", "price", "pe", "eps_g", "de", "pfcf",
            "roe", "margin", "sales5", "score"]
    print(f"{'Tiker':<7}{'Kompaniya':<28}{'P/E':>7}{'EPS%':>8}{'D/E':>7}{'P/FCF':>8}"
          f"{'ROE%':>8}{'Marja%':>8}{'Sales5y%':>10}{'Ball':>7}")

    def f(v, d=1):
        return "-" if v is None else f"{v:.{d}f}"

    for r in rows:
        print(f"{r['ticker']:<7}{r['company'][:26]:<28}{f(r['pe']):>7}{f(r['eps_g']):>8}"
              f"{f(r['de'], 2):>7}{f(r['pfcf']):>8}{f(r['roe']):>8}{f(r['margin']):>8}"
              f"{f(r['sales5']):>10}{f(r['score']):>7}")

    # utf-8-sig: Excel'da kirill/o'zbek harflari to'g'ri ochiladi
    with open(args.out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"\nNatija saqlandi: {args.out}  ({result['asof']})")
    print("ESLATMA: bu faqat dastlabki saralash. Har bir kompaniyani alohida o'rganing.")


if __name__ == "__main__":
    main()
