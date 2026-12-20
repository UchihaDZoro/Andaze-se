"""Render a recipe dict into a clean, printable A4 PDF (HTML -> headless Chrome/Edge).
Using the browser engine gives correct Devanagari shaping with no extra fonts."""
from __future__ import annotations

import base64
import html
import os
import shutil
import subprocess
import tempfile
import time
from datetime import date
from pathlib import Path

import pipeline
from pipeline import fmt

BROWSERS = [
    os.getenv("PDF_BROWSER", ""),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    shutil.which("google-chrome") or "", shutil.which("chromium") or "", shutil.which("chrome") or "",
]

e = html.escape
CONF = {"high": ("#1e8e3e", "Sure"), "medium": ("#e8a200", "Likely"), "low": ("#d13212", "Check")}


def _img(out: Path, t: float | None) -> str:
    if t is None:
        return ""
    f = pipeline.frame_at(out, t)
    if not f:
        return ""
    b64 = base64.b64encode(f.read_bytes()).decode()
    return f'<img src="data:image/jpeg;base64,{b64}">'


def _amount(ing: dict, k: float) -> str:
    if ing.get("qty") and k != 1:
        q, unit = ing["qty"] * k, (ing.get("unit") or "").strip()
        if unit.lower() in ("cup", "cups", "tsp", "tbsp", "katori"):
            whole, frac = int(q), round((q - int(q)) * 4) / 4
            if frac == 1:
                whole, frac = whole + 1, 0
            fr = {0: "", 0.25: "¼", 0.5: "½", 0.75: "¾"}[frac]
            amt = f"{whole if whole else ''}{fr}" or "a pinch of"
        elif unit.lower() in ("g", "ml"):
            amt = f"{round(q / 5) * 5:g}"
        elif unit.lower() in ("pieces", "piece", "pcs", ""):
            amt = f"{max(round(q), 1)}"
        else:
            amt = f"{round(q, 1):g}"
        return f"{amt} {unit}".strip()
    return ing["display"]


CSS = """
@page { size: A4; margin: 14mm 13mm 16mm; }
* { box-sizing: border-box; }
body { font-family: 'Segoe UI', 'Nirmala UI', Arial, sans-serif; color: #16191f; font-size: 10.5pt; margin: 0; }
.hero { background: #232f3e; color: #fff; border-radius: 10px; padding: 18px 22px; border-bottom: 5px solid #ff9900; }
.brand { color: #ff9900; font-weight: 700; letter-spacing: .08em; font-size: 8.5pt; text-transform: uppercase; }
h1 { margin: 4px 0 2px; font-size: 22pt; line-height: 1.15; }
.hi { color: #ffd38a; font-size: 13pt; }
.summary { color: #d5dbdb; margin: 8px 0 12px; font-style: italic; }
.chips span { display: inline-block; background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.25);
  border-radius: 14px; padding: 3px 11px; margin: 0 6px 4px 0; font-size: 9pt; }
h2 { font-size: 13.5pt; margin: 20px 0 8px; padding-bottom: 4px; border-bottom: 2px solid #ff9900; color: #232f3e; }
h2 small { color: #687078; font-weight: 400; font-size: 9pt; margin-left: 6px; }
table { width: 100%; border-collapse: collapse; }
th { text-align: left; font-size: 8.5pt; color: #687078; text-transform: uppercase; letter-spacing: .04em;
  border-bottom: 1px solid #d5dbdb; padding: 5px 6px; }
td { padding: 7px 6px; border-bottom: 1px solid #eaeded; vertical-align: top; }
td.qty { font-weight: 700; white-space: nowrap; width: 24%; }
td.said { color: #8a6d3b; font-style: italic; font-size: 9.5pt; }
.box { display: inline-block; width: 11px; height: 11px; border: 1.5px solid #687078; border-radius: 2px; margin-right: 6px; vertical-align: -1px; }
.conf { display: inline-block; font-size: 8pt; font-weight: 700; padding: 1px 7px; border-radius: 9px; color: #fff; white-space: nowrap; }
.step { display: flex; gap: 12px; padding: 10px 0; border-bottom: 1px solid #eaeded; page-break-inside: avoid; }
.step img { width: 128px; height: 72px; object-fit: cover; border-radius: 6px; flex: none; }
.num { flex: none; width: 26px; height: 26px; border-radius: 50%; background: #ff9900; color: #232f3e; font-weight: 800;
  display: flex; align-items: center; justify-content: center; }
.instr { font-size: 11pt; font-weight: 600; margin-bottom: 4px; }
.meta span { display: inline-block; font-size: 8.5pt; background: #f2f3f3; border-radius: 4px; padding: 2px 7px; margin: 0 5px 3px 0; }
.done { background: #f1faf3; border-left: 3px solid #1e8e3e; padding: 3px 8px; font-size: 9.5pt; margin-top: 4px; }
.quote { color: #8a6d3b; font-style: italic; font-size: 9pt; margin-top: 3px; }
.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.card { border: 1px solid #eaeded; border-left: 4px solid #ff9900; border-radius: 6px; padding: 7px 10px; page-break-inside: avoid; }
.card b { color: #232f3e; }
.card small { color: #687078; display: block; margin-top: 2px; }
.ask { border: 1px dashed #aab7b8; border-radius: 6px; padding: 8px 10px; margin-bottom: 7px; page-break-inside: avoid; }
.line { border-bottom: 1px solid #aab7b8; height: 18px; margin-top: 4px; }
.equip span { display:inline-block; border:1px solid #d5dbdb; border-radius:14px; padding:3px 11px; margin:0 6px 6px 0; font-size:9.5pt; }
.tips { margin: 0; padding-left: 18px; } .tips li { margin: 4px 0; }
.foot { margin-top: 22px; color: #687078; font-size: 8.5pt; text-align: center; border-top: 1px solid #eaeded; padding-top: 8px; }
"""


L_EN = dict(ing='Ingredients', ing_s='tick as you gather · amounts scaled for {n}', amt='Amount', name='Ingredient', said='What the cook said',
            need='You’ll need', method='Method', method_s='photos are from the original video', done='Done when:',
            dec='“Andaaz” decoded', dec_s='every time the cook measured by feel', tips='From the cook’s kitchen', tips_s='tips worth remembering',
            foot='Amounts marked <b>Likely</b>/<b>Check</b> are estimates from the video — taste and adjust.')
L_HI = dict(ing='सामग्री', ing_s='{n} लोगों के लिए मात्रा', amt='मात्रा', name='सामग्री', said='रसोइये ने क्या कहा',
            need='आपको चाहिए', method='विधि', method_s='तस्वीरें असली वीडियो से हैं', done='कब तैयार:',
            dec='“अंदाज़” का मतलब', dec_s='जहाँ भी अंदाज़ से नापा गया', tips='रसोई की सीख', tips_s='याद रखने लायक बातें',
            foot='<b>Likely</b>/<b>Check</b> वाली मात्राएँ वीडियो से अनुमान हैं — चखकर ठीक करें।')


def build_html(out: Path, r: dict, serves: int | None = None) -> str:
    L = L_HI if r.get('lang') == 'hi' else L_EN
    base = max(int(r.get("serves") or 2), 1)
    serves = serves or base
    k = serves / base
    ings, steps = r["ingredients"], r["steps"]
    total = r.get("total_minutes") or sum((s.get("approx_minutes") or 0) for s in steps) or None

    chips = [f"Serves {serves}", f"{len(ings)} ingredients", f"{len(steps)} steps"]
    if total:
        t = int(total)
        chips.insert(1, f"~{t} min" if t < 90 else f"~{round(t / 60)} hrs" if t < 1440 else f"~{round(t / 1440)} days")

    rows = "".join(
        f"<tr><td class='qty'><span class='box'></span>{e(_amount(i, k))}</td>"
        f"<td><b>{e(i['name'])}</b>{' · ' + e(i['name_hi']) if i.get('name_hi') else ''}</td>"
        f"<td class='said'>{'“' + e(i['original_phrase']) + '”' if i.get('original_phrase') else ''}</td>"
        f"<td><span class='conf' style='background:{CONF[i['confidence']][0]}'>{CONF[i['confidence']][1]}</span></td></tr>"
        for i in ings)

    step_html = ""
    for s in steps:
        meta = []
        if s.get("heat"):
            meta.append(f"{e(s['heat'])} flame")
        if s.get("approx_minutes"):
            meta.append(f"~{s['approx_minutes']:g} min")
        meta.append(f"video {fmt(s['t_start'])}")
        step_html += (
            f"<div class='step'><div class='num'>{s['n']}</div>{_img(out, s['t_start'])}<div>"
            f"<div class='instr'>{e(s['instruction'])}</div>"
            f"<div class='meta'>{''.join(f'<span>{m}</span>' for m in meta)}</div>"
            + (f"<div class='done'><b>{L['done']}</b> {e(s['done_when'])}</div>" if s.get("done_when") else "")
            + (f"<div class='quote'>“{e(s['original_quote'])}”</div>" if s.get("original_quote") else "")
            + "</div></div>")

    vague = "".join(
        f"<div class='card'><b>“{e(v['phrase'])}”</b> → {e(v['meaning'])}"
        f"<small>{e(v['evidence'])} · at {fmt(v['t'])}</small></div>" for v in r.get("vague_moments", []))

    for extra in (r.get("difficulty"), r.get("category")):
        if extra:
            chips.append(e(extra))
    equip = "".join(f"<span>{e(x)}</span>" for x in r.get("equipment", []))
    tips = "".join(f"<li>{e(x)}</li>" for x in r.get("tips", []))

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{e(r['title'])} · Andaaz Se recipe card</title><style>{CSS}</style></head><body>
<div class="hero"><div class="brand">Andaaz Se · recipe card</div>
<h1>{e(r['title'])}</h1>{f'<div class="hi">{e(r["title_hi"])}</div>' if r.get('title_hi') else ''}
<div class="summary">{e(r.get('summary', ''))}</div>
<div class="chips">{''.join(f'<span>{c}</span>' for c in chips)}</div></div>

<h2>{L['ing']} <small>{L['ing_s'].format(n=serves)}</small></h2>
<table><tr><th>{L['amt']}</th><th>{L['name']}</th><th>{L['said']}</th><th></th></tr>{rows}</table>
{f'<h2>{L["need"]}</h2><div class="equip">{equip}</div>' if equip else ''}

<h2>{L['method']} <small>{L['method_s']}</small></h2>{step_html}

{f'<h2>{L["dec"]} <small>{L["dec_s"]}</small></h2><div class="grid">{vague}</div>' if vague else ''}
{f'<h2>{L["tips"]} <small>{L["tips_s"]}</small></h2><ul class="tips">{tips}</ul>' if tips else ''}

<div class="foot">Made with Andaaz Se · Amazon Transcribe · Strands Agents · Amazon Translate · {date.today():%d %b %Y}<br>
{L['foot']}</div>
</body></html>"""


def build_pdf(out: Path, recipe: dict, serves: int | None = None) -> Path:
    tag = "_hi" if recipe.get("lang") == "hi" else ""
    html_path = out / f"recipe{tag}.html"
    pdf_path = out / f"recipe{tag}_{serves or recipe.get('serves')}.pdf"
    html_path.write_text(build_html(out, recipe, serves), encoding="utf-8")
    browser = next((b for b in BROWSERS if b and Path(b).exists()), None)
    if not browser:
        raise RuntimeError("PDF needs Chrome or Edge installed (set PDF_BROWSER to its path).")
    pdf_path.unlink(missing_ok=True)
    prof = Path(tempfile.gettempdir()) / "andaaz-se-pdf-profile"
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    "--no-first-run", "--disable-extensions",
                    *(["--no-sandbox", "--disable-dev-shm-usage"] if os.name != "nt" else []),
                    f"--user-data-dir={prof}", f"--print-to-pdf={pdf_path}",
                    html_path.resolve().as_uri()],
                   capture_output=True, timeout=120)
    for _ in range(60):  # the browser may hand off to a child process; wait for the file
        if pdf_path.exists() and pdf_path.stat().st_size > 1000:
            time.sleep(0.5)
            return pdf_path
        time.sleep(0.5)
    raise RuntimeError("PDF was not created by the browser.")

