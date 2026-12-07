"""
Finviz 7 ko'rsatkich screener - veb ilova.

Ishga tushirish:
    pip install -r requirements.txt
    python app.py
Keyin brauzerda oching: http://127.0.0.1:5000

Nega server kerak? Brauzer Finviz'ga to'g'ridan-to'g'ri so'rov yubora olmaydi (CORS),
shuning uchun so'rovni shu Python server yuboradi, sahifa esa serverdan JSON oladi.
"""
from __future__ import annotations

import logging
import os
import secrets
import threading
import time

from flask import Flask, Response, jsonify, request

import screener_core as core

app = Flask(__name__)
log = logging.getLogger("screener")

CACHE_TTL = 600          # bir xil so'rovlar 10 daqiqa keshdan olinadi
CACHE_MAX = 50
MIN_GAP = 3.0            # Finviz'ga ketma-ket so'rovlar orasidagi minimal pauza (soniya)
TOP_CHOICES = [10, 20, 50, 100]

_cache: dict[tuple, tuple[float, dict]] = {}
_lock = threading.Lock()
_last_call = 0.0


# --------------------------------------------------------------------------
# Xavfsizlik sarlavhalari (CSP nonce bilan)
# --------------------------------------------------------------------------
@app.after_request
def security_headers(resp: Response):
    nonce = getattr(request, "csp_nonce", None)
    if nonce:
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            f"script-src 'self' 'nonce-{nonce}'; "
            f"style-src 'self' 'nonce-{nonce}' https://fonts.googleapis.com; "
            "font-src https://fonts.gstatic.com; "
            "img-src 'self' data:; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


# --------------------------------------------------------------------------
# Yo'nalishlar
# --------------------------------------------------------------------------
@app.get("/")
def index():
    request.csp_nonce = secrets.token_urlsafe(16)
    html = PAGE.replace("__NONCE__", request.csp_nonce)
    return Response(html, mimetype="text/html")


@app.get("/api/options")
def options():
    return jsonify({
        "specs": [
            {
                "id": s.id,
                "label": s.label,
                "hint": s.hint,
                "default": s.default,
                "values": [{"v": v, "label": _value_label(s, v)} for v in s.values],
            }
            for s in core.SPECS
        ],
        "sectors": core.SECTORS,
        "caps": core.MARKET_CAPS,
        "top": TOP_CHOICES,
        "metrics": [{"key": k, "label": lbl} for k, lbl, *_ in core.METRICS],
    })


def _value_label(spec: core.Spec, v: float) -> str:
    if spec.id in ("eps", "sales"):
        return "musbat" if v == 0 else f"{v:g}%"
    if spec.id in ("roe", "margin"):
        return f"{v:g}%"
    return f"{v:g}"


@app.get("/api/screen")
def api_screen():
    global _last_call

    params: dict = {}
    for spec in core.SPECS:
        raw = request.args.get(spec.id, "any")
        if raw == "any":
            params[spec.id] = None
            continue
        try:
            params[spec.id] = float(raw)
        except ValueError:
            return jsonify(error=f"'{spec.id}' qiymati noto'g'ri"), 400
    params["sector"] = request.args.get("sector", "any")
    params["cap"] = request.args.get("cap", "any")

    try:
        top = int(request.args.get("top", "20"))
    except ValueError:
        return jsonify(error="'top' butun son bo'lishi kerak"), 400
    top = min(max(top, 1), max(TOP_CHOICES))

    try:
        filters = core.build_filters(params)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

    key = (tuple(sorted(filters.items())), top)
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < CACHE_TTL:
        return jsonify({**hit[1], "cached": True})

    with _lock:  # bir vaqtda faqat bitta Finviz so'rovi
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_TTL:
            return jsonify({**hit[1], "cached": True})
        wait = MIN_GAP - (time.time() - _last_call)
        if wait > 0:
            time.sleep(wait)
        try:
            result = core.screen(params, limit=top)
        except Exception:  # noqa: BLE001 - foydalanuvchiga ichki tafsilot ko'rsatilmaydi
            log.exception("Finviz so'rovi muvaffaqiyatsiz")
            return jsonify(error="Finviz'dan ma'lumot olib bo'lmadi. Birozdan so'ng qayta urinib ko'ring."), 502
        finally:
            _last_call = time.time()

        if len(_cache) >= CACHE_MAX:
            _cache.pop(min(_cache, key=lambda k: _cache[k][0]))
        _cache[key] = (time.time(), result)
    return jsonify({**result, "cached": False})


# --------------------------------------------------------------------------
# Sahifa
# --------------------------------------------------------------------------
PAGE = r"""<!doctype html>
<html lang="uz">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>7 ko'rsatkichli aksiya skrineri</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Onest:wght@400;500;600;700&display=swap" rel="stylesheet">
<style nonce="__NONCE__">
:root{
  color-scheme: light dark;
  --bg:#F2F4F8; --surface:#FFFFFF; --ink:#0F1B33; --muted:#5A6785; --line:#D9DEE8;
  --accent:#1F4FD8; --accent-ink:#FFFFFF; --lo:#E3E8F1; --hi:#1F4FD8;
  --up:#0F7B4B; --down:#B42318; --warn-bg:#FFF4E5; --warn-ink:#8A4B00;
  --font:'Onest',system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;
}
@media (prefers-color-scheme: dark){
  :root{
    --bg:#0E1424; --surface:#151C30; --ink:#E7ECF8; --muted:#93A0BF; --line:#263050;
    --accent:#6C8CFF; --accent-ink:#0E1424; --lo:#222B45; --hi:#6C8CFF;
    --up:#4ADE9A; --down:#FF8A80; --warn-bg:#3A2A10; --warn-ink:#FFC978;
  }
}
*{box-sizing:border-box}
html{scroll-padding-top:1rem}
body{margin:0;background:var(--bg);color:var(--ink);font:400 15px/1.5 var(--font);
  font-variant-numeric:tabular-nums}
a{color:var(--accent)}
.wrap{max-width:1320px;margin:0 auto;padding:28px 20px 56px}
header{margin-bottom:22px;max-width:62ch}
h1{margin:0 0 6px;font-size:clamp(1.6rem,3.2vw,2.2rem);line-height:1.15;font-weight:700;letter-spacing:-.02em}
header p{margin:0;color:var(--muted)}
.layout{display:grid;grid-template-columns:300px minmax(0,1fr);gap:22px;align-items:start}
@media (max-width:900px){.layout{grid-template-columns:1fr}}
form{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:18px;
  position:sticky;top:16px}
@media (max-width:900px){form{position:static}}
.field{margin-bottom:14px}
label{display:block;font-weight:600;font-size:.92rem;margin-bottom:4px}
.hint{display:block;color:var(--muted);font-size:.8rem;margin-top:3px}
select{width:100%;padding:8px 10px;border:1px solid var(--line);border-radius:6px;
  background:var(--bg);color:var(--ink);font:inherit}
select:focus-visible,button:focus-visible,a:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.sep{border:0;border-top:1px solid var(--line);margin:16px 0}
.go{width:100%;padding:11px 14px;border:0;border-radius:6px;background:var(--accent);
  color:var(--accent-ink);font:600 .98rem var(--font);cursor:pointer}
.go[disabled]{opacity:.6;cursor:progress}
.status{min-height:1.4em;margin:10px 0 0;font-size:.85rem;color:var(--muted)}
.status.err{color:var(--down)}
.panel{background:var(--surface);border:1px solid var(--line);border-radius:10px;overflow:hidden}
.summary{display:flex;flex-wrap:wrap;gap:6px 18px;justify-content:space-between;align-items:baseline;
  padding:14px 18px;border-bottom:1px solid var(--line)}
.summary strong{font-size:1.05rem}
.summary span{color:var(--muted);font-size:.85rem}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;min-width:980px}
th,td{padding:10px 12px;text-align:right;white-space:nowrap;border-bottom:1px solid var(--line)}
th:nth-child(-n+2),td:nth-child(-n+2){text-align:left}
tbody tr:last-child td{border-bottom:0}
thead th{font-weight:600;font-size:.82rem;color:var(--muted);background:var(--surface);
  position:sticky;top:0}
th button{all:unset;cursor:pointer;display:inline-flex;gap:4px;align-items:center}
th button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
th[aria-sort="ascending"] button::after{content:"\2191"}
th[aria-sort="descending"] button::after{content:"\2193"}
.tk{font-weight:700;text-decoration:none}
.tk:hover{text-decoration:underline}
.co{display:block;max-width:230px;overflow:hidden;text-overflow:ellipsis}
.sub{display:block;color:var(--muted);font-size:.78rem}
.up{color:var(--up)} .down{color:var(--down)}
.strip{display:inline-flex;gap:2px;vertical-align:middle}
.strip i{display:block;width:12px;height:22px;border-radius:2px;
  background:color-mix(in srgb,var(--hi) calc(var(--v) * 1%),var(--lo))}
.strip i.na{background:transparent;border:1px dashed var(--line)}
.score{font-weight:700;font-size:1.05rem}
.empty{padding:36px 22px;color:var(--muted);max-width:60ch}
.legend{padding:12px 18px;border-top:1px solid var(--line);color:var(--muted);font-size:.8rem}
.note{margin-top:16px;padding:12px 14px;border-radius:8px;background:var(--warn-bg);
  color:var(--warn-ink);font-size:.83rem;max-width:80ch}
@media (prefers-reduced-motion:no-preference){.go{transition:opacity .15s}}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>7 ko'rsatkichli aksiya skrineri</h1>
    <p>Finviz ma'lumotlari asosida. Filtrlarni tanlang. Natijalar sifat balli bo'yicha tartiblanadi.</p>
  </header>

  <div class="layout">
    <form id="f" autocomplete="off">
      <div id="fields"></div>
      <hr class="sep">
      <div class="field"><label for="sector">Sektor</label><select id="sector" name="sector"></select></div>
      <div class="field"><label for="cap">Kompaniya hajmi (market cap)</label><select id="cap" name="cap"></select></div>
      <div class="field"><label for="top">Nechta natija</label><select id="top" name="top"></select></div>
      <button class="go" id="go" type="submit">Skrinerni ishga tushirish</button>
      <p class="status" id="status" role="status" aria-live="polite"></p>
    </form>

    <main>
      <div class="panel" id="panel" hidden>
        <div class="summary"><strong id="count"></strong><span id="asof"></span></div>
        <div class="scroll"><table id="tbl"><thead></thead><tbody></tbody></table></div>
        <div class="empty" id="empty" hidden></div>
        <div class="legend" id="legend"></div>
      </div>
      <p class="note">Bu faqat dastlabki saralash uchun. Ball oddiy formula bo'yicha hisoblanadi va
        investitsiya maslahati emas. Qaror qilishdan oldin har bir kompaniyani alohida o'rganing.</p>
    </main>
  </div>
</div>

<script nonce="__NONCE__">
"use strict";
const $ = (s) => document.querySelector(s);
const TICKER_RE = /^[A-Z0-9.\-]{1,10}$/;
let rows = [], sortKey = "score", sortDir = -1, metrics = [];
const ASC_FIRST = new Set(["ticker","company","pe","de","pfcf"]); // past bo'lgani yaxshi ustunlar avval o'sish tartibida

const COLS = [
  {k:"ticker", t:"Tiker"},
  {k:"company", t:"Kompaniya"},
  {k:"price", t:"Narx", f:(v)=>num(v,2)},
  {k:"change", t:"O'zgarish", f:(v)=>v==null?"\u2013":(v>0?"+":"")+v.toFixed(2)+"%", cls:(v)=>v==null?"":(v>=0?"up":"down")},
  {k:"mcap", t:"Market cap", f:cap},
  {k:"strip", t:"7 ko'rsatkich"},
  {k:"score", t:"Ball", f:(v)=>num(v,1)},
  {k:"pe", t:"P/E", f:(v)=>num(v,1)},
  {k:"eps_g", t:"EPS o'sishi", f:pct},
  {k:"de", t:"Qarz/kap.", f:(v)=>num(v,2)},
  {k:"pfcf", t:"P/FCF", f:(v)=>num(v,1)},
  {k:"roe", t:"ROE", f:pct},
  {k:"margin", t:"Sof marja", f:pct},
  {k:"sales5", t:"Tushum 5y", f:pct},
];

function num(v,d){ return v==null ? "\u2013" : v.toFixed(d); }
function pct(v){ return v==null ? "\u2013" : v.toFixed(1)+"%"; }
function cap(v){
  if (v==null) return "\u2013";
  if (v>=1e12) return (v/1e12).toFixed(2)+"T";
  if (v>=1e9) return (v/1e9).toFixed(1)+"B";
  return (v/1e6).toFixed(0)+"M";
}
function el(tag, props, ...kids){
  const n = document.createElement(tag);
  if (props) for (const [k,v] of Object.entries(props)) {
    if (k === "class") n.className = v; else n.setAttribute(k, v);
  }
  for (const c of kids) n.append(c);
  return n;
}
function option(value, label, selected){
  const o = el("option", {value}, label);
  if (selected) o.selected = true;
  return o;
}

async function init(){
  const res = await fetch("/api/options");
  const o = await res.json();
  metrics = o.metrics;

  const box = $("#fields");
  for (const s of o.specs){
    const sel = el("select", {id:s.id, name:s.id});
    sel.append(option("any", "ixtiyoriy", false));
    for (const v of s.values) sel.append(option(String(v.v), v.label, v.v === s.default));
    box.append(el("div", {class:"field"},
      el("label", {for:s.id}, s.label), sel, el("span", {class:"hint"}, s.hint)));
  }
  $("#sector").append(option("any", "barchasi", true));
  o.sectors.forEach((x)=>$("#sector").append(option(x, x, false)));
  $("#cap").append(option("any", "barchasi", true));
  o.caps.forEach((x)=>$("#cap").append(option(x, x, false)));
  o.top.forEach((x)=>$("#top").append(option(String(x), String(x), x === 20)));

  const legend = $("#legend");
  legend.textContent = "7 ta katak: " + metrics.map((m)=>m.label).join(", ") +
    " (shu tartibda). Katak to'qroq bo'lsa, ko'rsatkich yaxshiroq. Bo'sh katak: ma'lumot yo'q.";

  renderHead();
  $("#f").addEventListener("submit", run);
}

function renderHead(){
  const tr = el("tr");
  for (const c of COLS){
    const th = el("th", {scope:"col"});
    if (c.k === "strip") th.append(c.t);
    else {
      const b = el("button", {type:"button"}, c.t);
      b.addEventListener("click", ()=>{
        if (sortKey === c.k) sortDir = -sortDir;
        else { sortKey = c.k; sortDir = ASC_FIRST.has(c.k) ? 1 : -1; }
        renderBody();
      });
      th.append(b);
    }
    if (sortKey === c.k) th.setAttribute("aria-sort", sortDir>0 ? "ascending" : "descending");
    tr.append(th);
  }
  const head = $("#tbl thead"); head.replaceChildren(tr);
}

function renderBody(){
  renderHead();
  const sorted = rows.slice().sort((a,b)=>{
    const x=a[sortKey], y=b[sortKey];
    if (x==null && y==null) return 0;
    if (x==null) return 1;            // bo'sh qiymatlar doim oxirida
    if (y==null) return -1;
    return (typeof x === "string" ? x.localeCompare(y) : x-y) * sortDir;
  });
  const body = $("#tbl tbody"); body.replaceChildren();
  for (const r of sorted){
    const tr = el("tr");
    for (const c of COLS){
      const td = el("td");
      if (c.k === "ticker"){
        if (TICKER_RE.test(r.ticker)){
          td.append(el("a", {class:"tk", target:"_blank", rel:"noopener noreferrer",
            href:"https://finviz.com/quote.ashx?t="+encodeURIComponent(r.ticker)}, r.ticker));
        } else td.append(r.ticker);
      } else if (c.k === "company"){
        td.append(el("span",{class:"co", title:r.company}, r.company),
                  el("span",{class:"sub"}, r.sector));
      } else if (c.k === "strip"){
        const s = el("span", {class:"strip", role:"img",
          "aria-label": metrics.map((m)=>m.label+": "+(r.parts[m.key]==null?"yo'q":Math.round(r.parts[m.key]))).join(", ")});
        for (const m of metrics){
          const v = r.parts[m.key];
          const cell = el("i", {title: m.label + (v==null ? ": ma'lumot yo'q" : ": "+Math.round(v)+"/100")});
          if (v==null) cell.className = "na"; else cell.style.setProperty("--v", String(Math.round(v)));
          s.append(cell);
        }
        td.append(s);
      } else {
        td.textContent = c.f(r[c.k]);
        if (c.cls) { const k = c.cls(r[c.k]); if (k) td.className = k; }
        if (c.k === "score") td.className = "score";
      }
      tr.append(td);
    }
    body.append(tr);
  }
}

async function run(ev){
  ev.preventDefault();
  const btn = $("#go"), st = $("#status");
  btn.disabled = true; st.className = "status";
  st.textContent = "Finviz'dan ma'lumot olinmoqda. Bu 10-30 soniya olishi mumkin...";
  try {
    const q = new URLSearchParams(new FormData($("#f")));
    const res = await fetch("/api/screen?" + q.toString());
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Xatolik yuz berdi");
    rows = data.rows;
    $("#panel").hidden = false;
    $("#count").textContent = data.count + " ta aksiya topildi";
    $("#asof").textContent = "Yangilangan: " + data.asof + (data.cached ? " (keshdan)" : "");
    const empty = $("#empty");
    if (!rows.length){
      empty.hidden = false;
      empty.textContent = "Hech narsa topilmadi. Filtrlarni yumshating: masalan, P/E ni 40 ga yoki ROE ni 10% ga o'zgartiring.";
    } else empty.hidden = true;
    $("#tbl").hidden = !rows.length;
    sortKey = "score"; sortDir = -1;
    renderBody();
    st.textContent = "";
  } catch (e) {
    st.className = "status err";
    st.textContent = e.message;
  } finally {
    btn.disabled = false;
  }
}

init().catch(()=>{ $("#status").className="status err"; $("#status").textContent="Sahifani yuklab bo'lmadi. Serverni tekshiring."; });
</script>
</body>
</html>
"""

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    host = os.environ.get("HOST", "127.0.0.1")   # internetga ochish uchun HOST=0.0.0.0
    port = int(os.environ.get("PORT", "5000"))
    app.run(host=host, port=port, debug=False)
