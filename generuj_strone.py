#!/usr/bin/env python3
"""Etap 2: renderuje strony HTML (start, zespoły przystanków, tabliczki, linie, FAQ, 404, sitemap)
na podstawie katalogu <wyjscie>/dane utworzonego przez generuj_dane.py.
Użycie: python generuj_strone.py wyjscie [--url https://uzytkownik.github.io/repo] [--faq faq.md]
Podgląd: cd wyjscie && python -m http.server 8000  ->  http://localhost:8000"""
import sys
if sys.version_info < (3, 8): sys.exit("Wymagany Python 3.8 lub nowszy.")
import argparse, hashlib, html, json, os, re, shutil
from urllib.parse import urlparse, quote

ap = argparse.ArgumentParser()
ap.add_argument("out"); ap.add_argument("--url", default=""); ap.add_argument("--faq", default="faq.md"); ap.add_argument("--noindex", action="store_true")
A = ap.parse_args()
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = A.out
e = html.escape
D = lambda p: json.load(open(os.path.join(OUT, "dane", p), encoding="utf-8"))
meta, search, lines_idx = D("meta.json"), D("przystanki.json"), D("linie.json")
BASE = urlparse(A.url).path.rstrip("/") + "/" if A.url else "/"
SITE = A.url.rstrip("/")
DAYN = {"RB": "Dzień roboczy", "SB": "Sobota", "ND": "Niedziela i święta"}
NAV = [("start", "Start", "⌂", "index.html"), ("rozklady", "Rozkłady", "≡", "rozklady/"), ("mapa", "Mapa", "◉", "mapa/"),
       ("komunikaty", "Komunikaty", "!", "komunikaty/"), ("wiecej", "Więcej", "⋯", "wiecej/")]
NAME = "Łódzkie Busy"
# numer wersji plików CSS/JS w adresie (?v=...) – przeglądarki nie używają starej kopii po aktualizacji strony
ASSET_V = hashlib.md5(b"".join(open(os.path.join(HERE, "zasoby", f), "rb").read() for f in ("style.css", "app.js"))).hexdigest()[:8]
LSLUG = {l["route"]: l["slug"] for l in lines_idx}

for p in ("przystanek", "zasoby", "faq", "o-stronie", "linia", "rozklady"):
    shutil.rmtree(os.path.join(OUT, p), ignore_errors=True)
for p in ("index.html", "404.html", "sitemap.xml", "robots.txt", "sw.js", "manifest.webmanifest"):
    if os.path.exists(os.path.join(OUT, p)): os.remove(os.path.join(OUT, p))
shutil.copytree(os.path.join(HERE, "zasoby"), os.path.join(OUT, "zasoby"))
open(os.path.join(OUT, ".nojekyll"), "w").close()   # GitHub Pages: wyłącza przetwarzanie Jekyll (strona jest gotowym HTML)
urls = []
def write(rel, content):
    path = os.path.join(OUT, rel); os.makedirs(os.path.dirname(path) or OUT, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f: f.write(content)

DIALOG = '''<dialog id="kurs" class="kurs" aria-labelledby="kurs-tyt"><div class="dh"><div class="dh1"><strong id="kurs-tyt"></strong><button type="button" class="btn" id="kurs-x">Zamknij</button></div><p class="small" id="kurs-przew"></p><p id="kurs-st"></p></div><div id="kurs-body"></div><div class="kurs-stopka"><p class="small">Czasy według rozkładu jazdy, a nie z pozycji pojazdu.</p><p class="kurs-linki" id="kurs-linki"></p></div></dialog>'''

def page(title, desc, body, root, active="", noindex=False):
    has_dialog = ("data-board" in body) or ('id="lista"' in body) or ('id="ulub"' in body) or ('id="w-ulub"' in body)
    nav = "".join((f'<a href="{root}{h}" class="{"on" if k == active else ""}"><b>{ic}</b>{t}</a>' if h else f'<span class="off" title="wkrótce"><b>{ic}</b>{t}</span>') for k, t, ic, h in NAV)
    hnav = "".join(f'<a href="{root}{h}" class="{"on" if k == active else ""}">{t}</a>' for k, t, ic, h in NAV if h)
    robots = '<meta name="robots" content="noindex, nofollow">' if (noindex or A.noindex) else ""
    return f'''<!DOCTYPE html>
<html lang="pl" data-root="{root}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
{robots}
<link rel="icon" type="image/png" sizes="32x32" href="{root}zasoby/favicon-32.png">
<link rel="apple-touch-icon" href="{root}zasoby/apple-touch-icon.png">
<meta name="theme-color" content="#034F9B">
<link rel="manifest" href="{root}manifest.webmanifest">
<link rel="preload" href="{root}zasoby/fonts/roboto-400.woff2" as="font" type="font/woff2" crossorigin><link rel="preload" href="{root}zasoby/fonts/roboto-700.woff2" as="font" type="font/woff2" crossorigin><link rel="preload" href="{root}zasoby/fonts/roboto-condensed-700.woff2" as="font" type="font/woff2" crossorigin><link rel="preload" href="{root}zasoby/fonts/poppins-700.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="{root}zasoby/style.css?v={ASSET_V}">
<script defer src="{root}zasoby/app.js?v={ASSET_V}"></script>
</head>
<body>
<header class="top"><div class="hd-in"><a class="brand" href="{root}index.html"><img class="lg" src="{root}zasoby/logo-znak.png" alt="" width="72" height="72"><span class="bn"><b class="bn1">{NAME}</b><small class="bn2">rozkłady jazdy · komunikacja podmiejska i regionalna</small></span></a>
<nav class="hd-nav" aria-label="Menu główne">{hnav}</nav>
<div class="hd-czas"><div id="zegar" class="zegar" aria-live="off">--:--</div><div id="data" class="data"></div></div></div></header>
<main>
{body}
{DIALOG if has_dialog else ""}
</main>
<nav class="bottom" aria-label="Główne">{nav}</nav>
</body>
</html>
'''

def _lbl(url):
    return "profil na Facebooku" if "facebook.com" in url else re.sub(r"^https?://(www\.)?", "", url).rstrip("/")

def source_html(b):
    """Źródło danych pod rozkładem. W kolumnie timetable_source można użyć:
       - "tekst – LINK: {https://adres}"  -> sam "tekst" staje się linkiem do wskazanego adresu,
       - "[tekst](https://adres)"          -> link w środku zdania,
       - "{agency_name}", "LINK: {agency_url}", "{agency_url}" -> dane przewoźnika z agency.txt."""
    s, url = b["source"].strip(), b["agencyUrl"]
    if not s: return ""
    m = re.match(r"^(.*?)\s*[–—-]\s*LINK:\s*\{(https?://[^}\s]+)\}\s*$", s)
    if m and m.group(1):
        return f'Źródło danych: <a href="{e(m.group(2))}" rel="noopener" target="_blank">{e(m.group(1))}</a>'
    link = f'<a href="{e(url)}" rel="noopener" target="_blank">{e(_lbl(url))}</a>' if url else ""
    out = e(s)
    out = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", lambda x: f'<a href="{x.group(2)}" rel="noopener" target="_blank">{x.group(1)}</a>', out)
    out = re.sub(r"LINK:\s*\{(https?://[^}\s]+)\}", lambda x: f'<a href="{x.group(1)}" rel="noopener" target="_blank">{e(_lbl(html.unescape(x.group(1))))}</a>', out)
    return "Źródło danych: " + out.replace("LINK: {agency_url}", link).replace("{agency_url}", link)

def contact_html(b):
    """Kontakt do przewoźnika (z agency.txt: agency_phone, agency_email, agency_url) – pokazywany tylko, gdy są dane."""
    ph, em, url = (b.get("agencyPhone") or "").strip(), (b.get("agencyEmail") or "").strip(), (b.get("agencyUrl") or "").strip()
    parts = []
    if ph: parts.append(f'☎ <a href="tel:{e(re.sub(r"[^0-9+]", "", ph))}">{e(ph)}</a>')
    if em: parts.append(f'<a href="mailto:{e(em)}">{e(em)}</a>')
    if url: parts.append(f'<a href="{e(url)}" rel="noopener" target="_blank">{e(_lbl(url))}</a>')
    return ('<p class="small kontakt">Kontakt do przewoźnika: ' + " · ".join(parts) + "</p>") if parts else ""

def _od_pl(od): return f"{int(od[6:8])}.{od[4:6]}.{od[:4]}"
def _day_before(od):
    import datetime as _dt
    return (_dt.date(int(od[:4]), int(od[4:6]), int(od[6:8])) - _dt.timedelta(1)).strftime("%Y%m%d")

def ag_names(b):
    """Nazwy przewoźników (jedna lub kilka, gdy linia zmienia przewoźnika w czasie)."""
    per = b.get("agencies") or []
    return " / ".join(dict.fromkeys(p["n"] for p in per if p["n"])) if len(per) > 1 else b.get("agency", "")

def agencies_html(b):
    """Informacja o zmianie przewoźnika na linii (kolumna kontynuacja_z w arkuszu Routes)."""
    per = b.get("agencies") or []
    if len(per) < 2: return ""
    parts = []
    for i, p in enumerate(per):
        nxt = per[i + 1]["od"] if i + 1 < len(per) else ""
        when = (("od " + _od_pl(p["od"])) if p["od"] else "") + ((" " if p["od"] else "") + "do " + _od_pl(_day_before(nxt)) if nxt else "")
        parts.append(f'<b>{e(p["n"])}</b>' + (f' ({when})' if when else ""))
    return '<p class="small przew-zm">Przewoźnik na tej linii: ' + " → ".join(parts) + ".</p>"

def source_all(b):
    per = b.get("agencies") or []
    if len(per) < 2: return source_html(b)
    seen, out = set(), []
    for p in per:
        if p["src"] in seen: continue
        seen.add(p["src"]); out.append(source_html({"source": p["src"], "agencyUrl": p["url"]}))
    return "<br>".join(x for x in out if x)

def contact_all(b):
    per = b.get("agencies") or []
    if len(per) < 2: return contact_html(b)
    return "".join(contact_html({"agencyPhone": p["phone"], "agencyEmail": p["email"], "agencyUrl": p["url"]}).replace("Kontakt do przewoźnika:", "Kontakt do przewoźnika " + e(p["n"]) + ":") for p in per)

def minutes(deps, hmin, hmax):
    by = {}
    for t, tids, mk, svs, hi in deps: by.setdefault(int(t[:2]), []).append((t, mk, svs, tids))
    rows = ""
    for h in range(hmin, hmax + 1):
        cells = "".join(f'<span class="m" role="button" tabindex="0" data-t="{t}" data-tr="{e(" ".join(tr))}" data-s="{e(" ".join(sv))}" data-mk="{e(mk)}">{t[3:]}{f"<sup>{e(mk)}</sup>" if mk else ""}</span>' for t, mk, sv, tr in by.get(h, []))
        dash = f'<span class="pusto"{" hidden" if cells else ""} aria-label="brak kursów">–</span>'
        rows += f'<div class="row"><span class="h">{h:02d}</span><span class="mm">{cells}{dash}</span></div>'
    return rows

def legend_html(items): return "".join(f'<div data-sym="{e(c)}"><b>{e(c)}</b> – {e(t) if str(t).strip() else "(brak opisu w legendzie)"}</div>' for c, t in sorted(items.items()))

def line_label(b, small=True):
    return f'<span class="pill">{e(b["routeName"])}</span>' + (f'<span class="przew">{e(ag_names(b))}</span>' if b.get("agency") else "")

FEST = "W okresie świąt, dni wolnych od zajęć szkolnych oraz podczas długich weekendów pojazdy mogą kursować według specjalnego rozkładu jazdy. Wiążące są komunikaty przewoźnika."
_MG = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września", "października", "listopada", "grudnia"]
def fmt_pl(iso): return f"{int(iso[8:10])} {_MG[int(iso[5:7]) - 1]} {iso[:4]}" if iso else ""
def fmt_d(d): return f"{d[6:]}.{d[4:6]}.{d[:4]}"

def board_page(g, b):
    S = b["sections"]; norm = [k for k in ("RB", "SB", "ND") if k in S]; sps = sorted(k for k in S if k.startswith("SP"))
    hrs = [int(d[0][:2]) for k in norm + sps for d in S[k]["deps"]]
    hmin, hmax = min(hrs), max(hrs)
    first = S[norm[0]] if norm else {"notes": [], "legend": {}}
    sh_notes = [n for n in first["notes"] if all(n in S[k]["notes"] for k in norm)]            # uwagi identyczne we wszystkich blokach: raz, pod całą tablicą
    sh_leg = {c: t for c, t in first["legend"].items() if all(S[k]["legend"].get(c) == t for k in norm)}
    autos = {S[k]["auto"] for k in norm}; sh_auto = autos.pop() if len(autos) == 1 and len(norm) > 1 else ""
    blocks = ""
    for k in ("RB", "SB", "ND"):
        if k not in S:
            blocks += f'<details data-k="{k}" open><summary>{DAYN[k]}<span class="dzis" hidden></span></summary><div class="bd"><p class="nie">Nie kursuje</p></div></details>'; continue
        s_ = S[k]
        notes = "".join(f'<div class="nota">{e(n)}</div>' for n in s_["notes"] if n not in sh_notes)
        auto = f'<div class="nota" data-auto>{e(s_["auto"])}</div>' if s_["auto"] and not sh_auto else ""
        leg = legend_html({c: t for c, t in s_["legend"].items() if c not in sh_leg})
        blocks += (f'<details data-k="{k}" open><summary>{DAYN[k]}<span class="dzis" hidden></span></summary><div class="bd">'
                   f'<div class="rows">{minutes(s_["deps"], hmin, hmax)}</div><p class="nie" hidden>Nie kursuje</p><div class="leg sek">{notes}{auto}<div data-dyn></div>{leg}</div></div></details>')
    spec_dates, spec_notes = [], ""
    for k in sps:
        s_ = S[k]; spec_dates += s_["dates"]
        blocks += (f'<details data-k="{k}" data-dates="{" ".join(s_["dates"])}" open hidden><summary>{e(s_["title"])}<span class="dzis" hidden></span></summary><div class="bd">'
                   f'<div class="rows">{minutes(s_["deps"], hmin, hmax)}</div><p class="nie" hidden>Nie kursuje</p><div class="leg sek"><div class="nota" data-spdates>Obowiązuje w dniach: {", ".join(fmt_d(d) for d in s_["dates"])}.</div><div data-dyn></div>{legend_html(s_["legend"])}</div></div></details>')
        spec_notes += f'<div class="nota">W dniach: {", ".join(fmt_d(d) for d in s_["dates"])} obowiązuje rozkład specjalny („{e(s_["title"])}”).</div>'
    shared = ("".join(f'<div class="nota">{e(n)}</div>' for n in sh_notes) + (f'<div class="nota" data-auto>{e(sh_auto)}</div>' if sh_auto else "") + spec_notes + legend_html(sh_leg))
    body = f'''<p class="crumb"><a href="../">← {e(g["display"])}</a></p>
<h1>{e(g["display"])}</h1>
<p class="sub">{line_label(b)}<span class="kier-l">kierunek: <b>{e(b["headsign"])}</b></span></p>
<div class="akcje"><button type="button" class="btn gw" data-fav="t" data-g="{g["slug"]}" data-b="{b["slug"]}">☆ Dodaj do ulubionych</button><button type="button" class="btn udo">Udostępnij</button><span class="small udo-info" role="status"></span></div>
<p class="small"><a href="{'../' * 3}linia/{LSLUG[b["route"]]}/#d={b["dir"]}&amp;h={quote(b["headsign"])}&amp;p={g["slug"]}">Przebieg linii i mapa trasy</a></p>
<div id="kom" data-grupa="{g["slug"]}" data-lines="{e(b["route"])}"></div>
<div class="komunikat" id="o-swieta" hidden><span class="txt"></span> <button type="button" class="btn" id="o-swieta-ok">OK</button></div>
<div class="okres" data-okres hidden>
  <div class="okres-nav"><button type="button" class="btn" id="o-prev" aria-label="Poprzedni tydzień">‹</button><strong id="o-label">Rozkład na najbliższy tydzień</strong><button type="button" class="btn" id="o-next" aria-label="Następny tydzień">›</button></div>
  <div class="okres-ster"><label>Od dnia <input type="date" id="o-data"></label><button type="button" class="btn" id="o-dzis">Dziś</button><label class="chk"><input type="checkbox" id="o-wszystkie"> Pokaż wszystkie kursy</label></div>
  <p class="small" id="o-info"></p>
</div>
<p id="o-brak" class="small" hidden></p>
<div id="o-dni" class="dni" hidden></div><div id="o-typy" class="dni" hidden></div>
<div class="days{" cztery" if sps else ""}" data-board data-route="{e(b["route"])}" data-grupa="{g["slug"]}" data-bslug="{b["slug"]}" data-spec="{" ".join(sorted(set(spec_dates)))}">{blocks}</div>
<div class="nota" id="o-pelny-info" hidden>Pełny rozkład nie uwzględnia okresów specjalnych (święta, dni wolne od zajęć szkolnych, długie weekendy). W takich okresach wybierz konkretny tydzień powyżej i zapoznaj się z bieżącymi komunikatami przewoźnika.</div>
<div class="leg wspolna">{shared}</div>
{agencies_html(b)}
<p class="zrodlo">{source_all(b)}<br>Opracowanie własne; dane mają charakter informacyjny, wiążący jest rozkład przewoźnika ({e(ag_names(b))}).<br>{FEST}</p>
{contact_all(b)}
<p class="small">Wyróżnienie najbliższego kursu jest wyliczane z rozkładu jazdy, a nie z pozycji pojazdu.</p>'''
    rel = f'przystanek/{g["slug"]}/{b["slug"]}/index.html'
    write(rel, page(f'{g["display"]} – {b["routeName"]} → {b["headsign"]} – rozkład jazdy',
                    f'Rozkład jazdy na przystanku {g["display"]}: {b["routeName"]} ({b["agency"]}), kierunek {b["headsign"]}. Dni robocze, soboty, niedziele i święta.', body, "../../../"))
    urls.append(rel[:-10])

def group_page(g):
    bys = {b["slug"]: b for b in g["boards"]}
    tiles = ""
    for ti, t in enumerate(g["tiles"]):
        lis = "".join(f'<li data-ag="{e("|".join(dict.fromkeys([bys[bs]["agency"]] + [p["n"] for p in bys[bs].get("agencies", [])])))}" data-r="{e(bys[bs]["route"])}" data-d="{e(str(bys[bs]["dir"]))}"><a class="lin" href="{bs}/">{line_label(bys[bs])}<span class="kier">→ {e(bys[bs]["headsign"])}</span></a></li>' for _, _, bs in t["lines"])
        if lis: tiles += f'<div class="kafel" data-tile="{ti}"><h3>{e(t["label"])}</h3><ul>{lis}</ul></div>'
    near = "".join(f'<li><a href="../{sl}/">{e(dn)}</a> <span class="small">{m} m</span></li>' for sl, dn, m in g.get("near", []))
    body = f'''<p class="crumb"><a id="wstecz" href="../../index.html">← Strona główna</a></p>
<h1>{e(g["display"])}</h1>
<div class="akcje"><button type="button" class="btn gw" data-fav="s" data-g="{g["slug"]}">☆ Dodaj do ulubionych</button><button type="button" class="btn udo">Udostępnij</button><a class="btn" href="../../mapa/#p={g["slug"]}">Pokaż na mapie</a><a class="btn" href="https://www.google.com/maps/dir/?api=1&amp;travelmode=walking&amp;destination={g["lat"]}%2C{g["lon"]}" target="_blank" rel="noopener">Jak dotrzeć?</a><span class="small udo-info" role="status"></span></div>
<div id="kom" data-grupa="{g["slug"]}" data-lines="{" ".join(sorted({b["route"] for b in g["boards"]}))}"></div>
<div class="komunikat" id="swieta" hidden><span class="txt"></span> <button type="button" class="btn" id="swieta-ok">OK</button></div>
<button type="button" id="filtr-btn" class="btn fbtn" hidden></button>
<div id="filtr-tlo" hidden></div>
<div id="filtry" class="filtry" hidden></div>
<div class="tabs" role="tablist"><button id="tab-odj" class="on" type="button">Odjazdy</button><button id="tab-lin" type="button">Linie</button></div>
<section id="p-odj" data-grupa="{g["slug"]}">
<h2 id="odj-tyt" class="tyt"></h2>
<p class="small podp">Kliknij w godzinę odjazdu, aby zobaczyć szczegóły kursu.</p>
<div class="ster"><button id="caly" class="btn" type="button">Cały dzień</button><button id="inny" class="btn" type="button">Wybierz inny dzień</button><button id="powrot" class="btn" type="button" hidden>Najbliższe odjazdy</button></div>
<div class="dzien-ster" id="dzien-box" hidden><div class="dzien-rzad"><button type="button" class="btn" id="d-prev" aria-label="Poprzedni dzień">‹<span class="dtx"> Poprzedni</span></button><input type="date" id="dzien" aria-label="Dzień"><button type="button" class="btn" id="d-next" aria-label="Następny dzień"><span class="dtx">Następny </span>›</button></div><p class="small" id="dzien-info"></p></div>
<div class="ster"><button id="wczesniej" class="btn" type="button" hidden>Wcześniejsze</button></div>
<div id="lista"><noscript><p class="small">Najbliższe odjazdy wymagają włączonego JavaScriptu. Zobacz zakładkę „Linie”.</p></noscript></div>
<div class="ster"><button id="pozniej" class="btn" type="button">Późniejsze</button></div>
<p class="small">Czasy są liczone z rozkładu jazdy, a nie z pozycji pojazdów (to nie jest śledzenie na żywo). Rzeczywisty odjazd może się różnić.</p>
</section>
<section id="p-lin"><h2>Linie i kierunki</h2><p class="small">Wybierz linię, aby zobaczyć pełny rozkład jazdy dla danego kierunku.</p>{tiles or '<p>Z tego przystanku nie odjeżdżają kursy.</p>'}</section>
{f'<section><h2>Pobliskie przystanki</h2><ul class="blisko">{near}</ul></section>' if near else ""}'''
    rel = f'przystanek/{g["slug"]}/index.html'
    lines = ", ".join(sorted({b["routeName"] for b in g["boards"]}))
    write(rel, page(f'{g["display"]} – odjazdy i rozkład jazdy', f'Najbliższe odjazdy i rozkład jazdy z przystanku {g["display"]}. Linie: {lines}.', body, "../../", noindex=not g["boards"]))
    if g["boards"]: urls.append(rel[:-10])
    for b in g["boards"]: board_page(g, b)

def stop_li(nm, sl, off, first, nr, route="", dr=""):
    name = f'<a href="../../przystanek/{sl}/#l={quote(str(route))}&amp;d={quote(str(dr))}">{e(nm)}</a>' if sl else e(nm)
    return f'<li data-sl="{sl}"><span class="nr">{nr}</span><span class="kor" aria-hidden="true"></span><span class="nm">{name}</span><span class="off-t">{"" if first else "+%d min" % off}</span></li>'

def line_page(ln):
    vs = ln["variants"]; by_h = {}
    for v in vs: by_h.setdefault((v["dir"], v["headsign"]), []).append(v)
    labels = {}
    for same in by_h.values():
        full = max(same, key=lambda x: len(x["stops"]))
        fk = full["key"].split("|")
        for v in same:
            if v is full or len(same) == 1:
                labels[v["key"]] = "→ " + v["headsign"]; continue
            k = v["key"].split("|")
            labels[v["key"]] = "→ " + v["headsign"] + ((" (" + (v.get("origin") or "z: " + v["from"]) + ")") if k[2] != fk[2] else "")
    seen = {}
    for v in vs:
        t = labels[v["key"]]
        if t in seen:
            labels[v["key"]] = t + " (" + v["from"] + " – " + v["to"] + ")"
            if labels[seen[t]] == t: labels[seen[t]] = t + " (" + [x for x in vs if x["key"] == seen[t]][0]["from"] + " – " + [x for x in vs if x["key"] == seen[t]][0]["to"] + ")"
        else: seen[t] = v["key"]
    def lbl(v): return labels[v["key"]]
    btns = "".join(f'<button type="button" class="btn dir{" on" if i == 0 else ""}" data-v="{e(v["key"])}" data-d="{v["dir"]}" data-h="{e(v["headsign"])}">{e(lbl(v))}</button>' for i, v in enumerate(vs))
    lists = "".join(f'<ol class="trasa" data-v="{e(v["key"])}"{"" if i == 0 else " hidden"}>' + "".join(stop_li(nm, sl, off, i_ == 0, i_ + 1, ln["route"], v["dir"]) for i_, (sid, nm, sl, off, la, lo) in enumerate(v["stops"])) + "</ol>" for i, v in enumerate(vs))
    b = {"source": ln["source"], "agencyUrl": ln["agencyUrl"], "agencyPhone": ln.get("agencyPhone", ""), "agencyEmail": ln.get("agencyEmail", ""), "agencies": ln.get("agencies", [])}
    body = f'''<p class="crumb"><a href="../../rozklady/">← Wszystkie linie</a></p>
<h1>{e(ln["name"])}</h1>
<p class="sub sub-l">{'<span class="przew">' + e(ag_names({"agency": ln["agency"], "agencies": ln.get("agencies", [])})) + '</span>' if ln.get("agency") else ""}</p>
{agencies_html(ln)}
<div class="akcje"><button type="button" class="btn gw" data-fav="l" data-l="{e(ln["slug"])}">☆ Dodaj do ulubionych</button><button type="button" class="btn udo">Udostępnij</button><span class="small udo-info" role="status"></span></div>
<div id="kom" data-lines="{e(ln["route"])}"></div>
<div class="filtry"><div class="grp">{btns}</div></div>
<div id="mapa" class="mapa" data-linia="{e(ln["route"])}"><p class="small">Mapa trasy wymaga JavaScriptu i połączenia z internetem.</p></div>
<h2>Przystanki i czasy przejazdu</h2>
{lists}
<p class="small">Czasy przejazdu liczone od pierwszego przystanku na podstawie najczęstszego kursu w danym wariancie. Szczegóły i godziny: wybierz przystanek.</p>
<p class="zrodlo">{source_all(b)}</p>
{contact_all(ln)}'''
    rel = f'linia/{ln["slug"]}/index.html'
    write(rel, page(f'{ln["name"]} ({ln["agency"]}) – przebieg linii i mapa', f'Przebieg linii {ln["name"]} ({ln["agency"]}): przystanki, czasy przejazdu i mapa trasy.', body, "../../", "rozklady"))
    urls.append(rel[:-10])

for s in search:
    group_page(json.load(open(os.path.join(OUT, "dane", "grupy", s[0] + ".json"), encoding="utf-8")))
for li in lines_idx:
    line_page(json.load(open(os.path.join(OUT, "dane", "linie", li["route"] + ".json"), encoding="utf-8")))

# ---------- rozkłady (lista linii), start, FAQ, 404 ----------
_ABC = "aąbcćdeęfghijklłmnńoóprqsśtuvwxyzźż"
def _sortkey(n): return [(_ABC.index(c) if c in _ABC else -1, c) for c in n.casefold()]
OBSZAR_ETYKIETY = {"Łódź": "do Łodzi"}     # własne nazwy filtrów obszarów (domyślnie nazwa miejscowości)
def _places(name):
    n = re.sub(r"\([^)]*\)", "", name)
    out = []
    for part in re.split(r"\s+[-–]\s+|\s+przez\s+|,\s*", n):
        p = part.strip()
        if p and p not in out: out.append(p)
    return out
_cnt = {}
for l in lines_idx:
    l["_p"] = _places(l["name"])
    for p in l["_p"]: _cnt[p] = _cnt.get(p, 0) + 1
_chips = sorted([p for p, c in _cnt.items() if c >= 2], key=lambda p: (p != "Łódź", -_cnt[p], _sortkey(p)))
chips_html = ('<div id="obszary" class="filtry"><span class="grp"><button type="button" class="chip on" data-v="">Wszystkie</button>' +
              "".join(f'<button type="button" class="chip" data-v="{e(p)}">{e(OBSZAR_ETYKIETY.get(p, p))}</button>' for p in _chips) + "</span></div>")
sec = '<ul class="lista-linii" id="linie">' + "".join(
    f'<li data-s="{e(l["slug"])}" data-ag="{e(" ".join(dict.fromkeys([l["agency"]] + l.get("ags", []))))}" data-p="{e("|".join(l["_p"]))}"><a class="lin" href="../linia/{e(l["slug"])}/"><span class="pill">{e(l["name"])}</span>' + (f'<span class="przew">{e(" / ".join(l["ags"]) if len(l.get("ags", [])) > 1 else l["agency"])}</span>' if l["agency"] else "") +
    f'<span class="kier">{" · ".join("→ " + e(h) for h in l["heads"])}</span></a></li>' for l in sorted(lines_idx, key=lambda x: (_sortkey(x["name"]), x["agency"]))) + "</ul>"
write("rozklady/index.html", page(f"Linie i rozkłady jazdy – {NAME}", "Wykaz linii autobusowych podmiejskich wokół Łodzi, posortowany alfabetycznie.",
  "<h1>Linie i rozkłady jazdy</h1><p class=\"sub\">Linie posortowane alfabetycznie według nazwy. Wybierz linię, aby zobaczyć jej przebieg i mapę. Rozkład na przystanku znajdziesz przez wyszukiwarkę na stronie głównej.</p>"
  "<p class=\"sub\">Skorzystaj z wyszukiwarki. Wpisując nazwę linii, kierunku lub przewoźnika zawęzisz listę. Możesz też skorzystać z domyślnych filtrów.</p>"
  "<div id=\"ulub-linie\" hidden></div><input id=\"szukaj-linii\" class=\"szukaj\" type=\"search\" autocomplete=\"off\" placeholder=\"Szukaj linii, kierunku lub przewoźnika, np. Łęczyca\">" + chips_html +
  f"<p id=\"brak-linii\" class=\"small\" hidden>Brak linii pasujących do wyszukiwania.</p>{sec}", "../", "rozklady"))
urls.append("rozklady/")

write("komunikaty/index.html", page(f"Komunikaty o zmianach rozkładów – {NAME}", "Komunikaty o zmianach w rozkładach, objazdach i utrudnieniach.", '''<h1>Komunikaty o zmianach rozkładów</h1>
<p class="small">Komunikaty mają charakter informacyjny. Wiążące są komunikaty przewoźników i organizatorów przewozów.</p>
<div class="kom-kafle" role="group" aria-label="Rodzaj komunikatów"><button type="button" class="kom-kafel on" data-v="akt">Aktualne <b id="kom-n-akt"></b></button><button type="button" class="kom-kafel" data-v="nad">Nadchodzące <b id="kom-n-nad"></b></button></div>
<div id="kom-lista"><noscript><p class="small">Komunikaty wymagają włączonego JavaScriptu.</p></noscript></div>
<p class="centr"><button type="button" class="btn" id="kom-arch">Archiwum komunikatów</button></p>''', "../", "komunikaty"))
urls.append("komunikaty/")
write("ulubione/index.html", page(f"Ulubione – {NAME}", "Ulubione przystanki, tabliczki i linie zapisane w Twojej przeglądarce.", '''<h1>Ulubione</h1>
<p class="small">Ulubione są zapisane tylko w tej przeglądarce (nie wymagają konta) i pokazują najbliższe odjazdy.</p>
<div id="ulub"><noscript><p class="small">Ulubione wymagają włączonego JavaScriptu.</p></noscript></div>''', "../", "wiecej"))
urls.append("ulubione/")
def _st(k, v): return f'<div><dt>{k}</dt><dd>{e(str(v))}</dd></div>' if v not in ("", None) else ""
STAT_HTML = ('<h2 class="sekcja">Dane w liczbach</h2><dl class="stat">' + _st("Dane zaktualizowano", fmt_pl(meta.get("zbudowano", ""))) +
    _st("Wersja danych", meta.get("wersja", "")) +
    _st("Dane rozkładowe ważne od", (fmt_d(meta["od"]) if meta.get("od") else "")) +
    _st("Linie", meta.get("linii", "")) + _st("Przewoźnicy", meta.get("przewoznikow", "")) + _st("Przystanki (zespoły)", meta.get("zespolow", "")) +
    _st("Słupki przystankowe", meta.get("slupkow", "")) + _st("Kursy w danych", meta.get("kursow", "")) + '</dl>')
write("wiecej/index.html", page(f"Więcej – {NAME}", "Ulubione, informacje o stronie i pomoc.", '''<h1>Więcej</h1>
<ul class="lista-linii"><li><a class="lin" href="../o-stronie/"><span class="pill">O stronie i FAQ</span><span class="kier">Informacje na temat strony, charakteru projektu, skąd pochodzą dane i jak je odczytywać oraz kontakt.</span></a></li></ul>
<h2 class="sekcja">Ustawienia</h2>
<ul class="lista-linii"><li><a class="lin" href="../ulubione/"><span class="pill">★ Ulubione</span><span class="kier">Zapisane przystanki, tabliczki i linie z najbliższymi odjazdami</span></a></li>
<li id="pwa"><button type="button" class="lin" id="pwa-btn" style="width:100%;text-align:left;font:inherit;cursor:pointer;background:none;border:0;padding:.55rem 0"><span class="pill">⬇ Zainstaluj aplikację</span><span class="kier" id="pwa-opis">Dodaj stronę do ekranu głównego – działa jak aplikacja.</span></button></li>
<li id="geo"><button type="button" class="lin" id="geo-btn" style="width:100%;text-align:left;font:inherit;cursor:pointer;background:none;border:0;padding:.55rem 0"><span class="pill">📍 Zgoda na lokalizację</span><span class="kier" id="geo-opis">Sprawdzam stan zgody…</span></button></li></ul>''' + STAT_HTML, "../", "wiecej"))
urls.append("wiecej/")
# ---------- PWA: manifest i service worker ----------
write("manifest.webmanifest", json.dumps({
    "id": "./", "name": NAME + " – rozkłady jazdy", "short_name": NAME, "description": "Nieoficjalne rozkłady jazdy autobusów podmiejskich wokół Łodzi.",
    "lang": "pl", "start_url": "./", "scope": "./", "display": "standalone", "orientation": "any", "categories": ["travel", "transportation"],
    "theme_color": "#034F9B", "background_color": "#E2ECFA",
    "icons": [{"src": "zasoby/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
              {"src": "zasoby/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
              {"src": "zasoby/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
    "shortcuts": [{"name": "Mapa", "url": "mapa/"}, {"name": "Komunikaty", "url": "komunikaty/"}, {"name": "Ulubione", "url": "ulubione/"}]}, ensure_ascii=False, indent=1))
_dv = hashlib.md5(b"".join(open(os.path.join(OUT, "dane", f), "rb").read() for f in ("meta.json", "przystanki.json", "kalendarz.json", "komunikaty.json", "swieta.json") if os.path.exists(os.path.join(OUT, "dane", f)))).hexdigest()[:8]
_pre = ["./", "mapa/", "rozklady/", "komunikaty/", "ulubione/", "wiecej/", "o-stronie/", "zasoby/style.css?v=" + ASSET_V, "zasoby/app.js?v=" + ASSET_V,
        "zasoby/logo-znak.png", "zasoby/icon-192.png", "zasoby/fonts/roboto-400.woff2", "zasoby/fonts/roboto-500.woff2", "zasoby/fonts/roboto-700.woff2", "zasoby/fonts/roboto-condensed-700.woff2", "zasoby/fonts/poppins-700.woff2", "dane/meta.json", "dane/przystanki.json", "dane/kalendarz.json", "dane/komunikaty.json", "dane/swieta.json"]
write("sw.js", open(os.path.join(HERE, "zasoby", "sw-szablon.js"), encoding="utf-8").read().replace("__V__", ASSET_V + "-" + _dv).replace("__PRE__", json.dumps(_pre)))
write("mapa/index.html", page(f"Mapa przystanków – {NAME}", "Mapa przystanków autobusowych podmiejskich wokół Łodzi z wyszukiwarką i lokalizacją.", '''<h1>Mapa przystanków</h1>
<input id="m-szukaj" class="szukaj" type="search" autocomplete="off" placeholder="Szukaj przystanku na mapie" aria-controls="m-wyniki">
<ul id="m-wyniki" class="wyniki"></ul>
<div class="ster"><button id="m-gdzie" class="btn" type="button">Moja lokalizacja</button> <button id="m-ulub" class="btn" type="button" aria-pressed="false">☆ Tylko ulubione</button></div>
<div id="mapa-wsz" class="mapa mapa-duza"><p class="small">Mapa wymaga JavaScriptu i połączenia z internetem.</p></div>
<ul id="m-blisko" class="blisko"></ul>''', "../", "mapa"))
urls.append("mapa/")
AKT_TXT = (" Dane zaktualizowano: " + fmt_pl(meta["zbudowano"]) + ".") if meta.get("zbudowano") else ""
WITAMY_OPIS = ("Strona prezentuje informacje o odjazdach komunikacji podmiejskiej i wybranych połączeniach autobusowych w regionie łódzkim, "
               "na podstawie publicznie dostępnych rozkładów jazdy. Naszym celem jest zebranie danych z różnych źródeł i udostępnianie ich wspólnie, w jednym miejscu.")  # <- tu zmieniasz tekst powitalny (dozwolone <b>, <a>)
write("index.html", page(f"{NAME} – rozkłady jazdy autobusów podmiejskich wokół Łodzi", "Nieoficjalne rozkłady jazdy i najbliższe odjazdy autobusów podmiejskich wokół Łodzi.", f'''<section class="hero"><details id="wit" open><summary><h1>Witamy!</h1></summary><p>{WITAMY_OPIS}</p></details></section>
<section class="szuk-blok"><label class="szuk-tyt" for="szukaj">Sprawdź odjazdy – wybierz przystanek:</label>
<input id="szukaj" class="szukaj" type="search" autocomplete="off" placeholder="np. Tuszyn Chmielna" aria-controls="wyniki">
<ul id="wyniki" class="wyniki"></ul>
<p class="centr"><button id="blisko" class="btn" type="button">Przystanki w pobliżu</button> <a class="btn" href="ulubione/">★ Ulubione</a></p></section>
<div class="widgety"><div id="w-ulub" hidden></div>
<div id="w-blisko" hidden></div></div>
<section id="kom-start-blok" hidden><h2 class="sekcja">Komunikaty</h2><div id="kom-start"></div></section>
<p class="small centr">Nieoficjalny projekt. Dane mają charakter informacyjny, wiążący jest rozkład przewoźnika.{AKT_TXT}</p>''', "", "start"))
urls.insert(0, "")

def md(text):
    title = (re.search(r"^title:\s*(.+)$", text, re.M) or [0, "O stronie"])[1]
    text = re.sub(r"\A---.*?---\s*", "", text, flags=re.S)
    def inline(s):
        s = e(s, quote=False)
        s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
        return re.sub(r"`(.+?)`", r"<code>\1</code>", re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s))
    out, para = [], []
    def flush():
        if para: out.append("<p>" + inline(" ".join(para)) + "</p>"); para.clear()
    for ln in text.splitlines():
        if not ln.strip(): flush()
        elif ln.startswith("# "): flush(); out.append(f"<h1>{inline(ln[2:])}</h1>")
        elif ln.startswith("## "): flush(); out.append(f"<h2>{inline(ln[3:])}</h2>")
        elif ln.startswith("> "): flush(); out.append(f"<blockquote><p>{inline(ln[2:])}</p></blockquote>")
        else: para.append(ln.strip())
    flush(); return title, "\n".join(out)
fq = A.faq if os.path.exists(A.faq) else os.path.join(HERE, A.faq)
if os.path.exists(fq):
    ft, fb = md(open(fq, encoding="utf-8").read())
    write("o-stronie/index.html", page(f"{ft} – {NAME}", "Nieoficjalne rozkłady jazdy autobusów podmiejskich. Skąd pochodzą dane i jak zgłaszać błędy.", f'<div class="tekst">{fb}</div>', "../", "wiecej"))
    urls.append("o-stronie/")
    write("faq/index.html", '<!doctype html><html lang="pl"><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=../o-stronie/"><meta name="robots" content="noindex"><title>Przeniesiono</title><p><a href="../o-stronie/">Ta strona została przeniesiona – przejdź do „O stronie”.</a></p></html>')
write("404.html", page("Nie znaleziono strony", "Taka strona nie istnieje.", f'''<h1>Nie znaleziono strony</h1>
<p>Ten przystanek lub linia mogły zostać zmienione albo nie są już obsługiwane. Znajdź przystanek w wyszukiwarce na stronie głównej.</p>
<p><a class="btn" href="{BASE}index.html">Wróć na stronę główną</a></p>''', BASE, noindex=True))

if SITE:
    if A.noindex:
        write("robots.txt", "User-agent: *\nDisallow: /\n")
    else:
      write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(f"<url><loc>{SITE}/{e(u)}</loc></url>\n" for u in urls) + "</urlset>\n")
      write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
else: print("Uwaga: bez --url nie powstanie sitemap.xml ani robots.txt.")
print(f"Strony: {len(urls)} adresów w sitemap, zespołów {len(search)}, linii {len(lines_idx)} -> {OUT}/")
