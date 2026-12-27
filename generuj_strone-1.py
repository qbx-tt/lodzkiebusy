#!/usr/bin/env python3
"""Etap 2: renderuje strony HTML (start, zespoły przystanków, tabliczki, linie, FAQ, 404, sitemap)
na podstawie katalogu <wyjscie>/dane utworzonego przez generuj_dane.py.
Użycie: python generuj_strone.py wyjscie [--url https://uzytkownik.github.io/repo] [--faq faq.md]
Podgląd: cd wyjscie && python -m http.server 8000  ->  http://localhost:8000"""
import argparse, html, json, os, re, shutil
from urllib.parse import urlparse, quote

ap = argparse.ArgumentParser()
ap.add_argument("out"); ap.add_argument("--url", default=""); ap.add_argument("--faq", default="faq.md")
A = ap.parse_args()
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = A.out
e = html.escape
D = lambda p: json.load(open(os.path.join(OUT, "dane", p), encoding="utf-8"))
meta, search, lines_idx = D("meta.json"), D("przystanki.json"), D("linie.json")
BASE = urlparse(A.url).path.rstrip("/") + "/" if A.url else "/"
SITE = A.url.rstrip("/")
DAYN = {"RB": "Dzień roboczy", "SB": "Sobota", "ND": "Niedziela i święta"}
NAV = [("start", "Start", "⌂", "index.html"), ("rozklady", "Rozkłady", "≡", "rozklady/"), ("mapa", "Mapa", "◉", None),
       ("komunikaty", "Komunikaty", "!", None), ("wiecej", "Więcej", "⋯", "faq/")]
NAME = "QBX Timetables"
LSLUG = {l["route"]: l["slug"] for l in lines_idx}

for p in ("przystanek", "zasoby", "faq", "linia", "rozklady"):
    shutil.rmtree(os.path.join(OUT, p), ignore_errors=True)
for p in ("index.html", "404.html", "sitemap.xml", "robots.txt"):
    if os.path.exists(os.path.join(OUT, p)): os.remove(os.path.join(OUT, p))
shutil.copytree(os.path.join(HERE, "zasoby"), os.path.join(OUT, "zasoby"))
urls = []
def write(rel, content):
    path = os.path.join(OUT, rel); os.makedirs(os.path.dirname(path) or OUT, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f: f.write(content)

def page(title, desc, body, root, active="", noindex=False):
    nav = "".join((f'<a href="{root}{h}" class="{"on" if k == active else ""}"><b>{ic}</b>{t}</a>' if h else f'<span class="off" title="wkrótce"><b>{ic}</b>{t}</span>') for k, t, ic, h in NAV)
    robots = '<meta name="robots" content="noindex">' if noindex else ""
    return f'''<!DOCTYPE html>
<html lang="pl" data-root="{root}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
{robots}
<link rel="stylesheet" href="{root}zasoby/style.css">
<script defer src="{root}zasoby/app.js"></script>
</head>
<body>
<header class="top"><a href="{root}index.html">{NAME}</a></header>
<main>
{body}
</main>
<nav class="bottom" aria-label="Główne">{nav}</nav>
</body>
</html>
'''

def source_html(b):
    s, url = b["source"].strip(), b["agencyUrl"]
    if not s: return ""
    label = "profil na Facebooku" if "facebook.com" in url else re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
    link = f'<a href="{e(url)}" rel="noopener" target="_blank">{e(label)}</a>'
    return "Źródło danych: " + e(s).replace("LINK: {agency_url}", link).replace("{agency_url}", link)

def minutes(deps, hmin, hmax):
    by = {}
    for t, tids, mk, svs, hi in deps: by.setdefault(int(t[:2]), []).append((t, mk, svs))
    rows = ""
    for h in range(hmin, hmax + 1):
        cells = "".join(f'<span class="m" data-t="{t}" data-s="{e(" ".join(sv))}" data-mk="{e(mk)}">{t[3:]}{f"<sup>{e(mk)}</sup>" if mk else ""}</span>' for t, mk, sv in by.get(h, []))
        dash = f'<span class="pusto"{" hidden" if cells else ""} aria-label="brak kursów">–</span>'
        rows += f'<div class="row"><span class="h">{h:02d}</span><span class="mm">{cells}{dash}</span></div>'
    return rows

def legend_html(items): return "".join(f'<div data-sym="{e(c)}"><b>{e(c)}</b> – {e(t) if str(t).strip() else "(brak opisu w legendzie)"}</div>' for c, t in sorted(items.items()))

def line_label(b, small=True):
    return f'<span class="pill">{e(b["routeName"])}</span>' + (f'<span class="przew">{e(b["agency"])}</span>' if b.get("agency") else "")

FEST = "W święta, dni wolne od pracy oraz w okresie świąteczno-noworocznym pojazdy mogą kursować według specjalnego rozkładu jazdy. Wiążące są komunikaty przewoźnika."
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
        blocks += (f'<details data-k="{k}" data-dates="{" ".join(s_["dates"])}" open><summary>{e(s_["title"])}<span class="dzis" hidden></span></summary><div class="bd">'
                   f'<div class="rows">{minutes(s_["deps"], hmin, hmax)}</div><p class="nie" hidden>Nie kursuje</p><div class="leg sek"><div class="nota">Obowiązuje w dniach: {", ".join(fmt_d(d) for d in s_["dates"])}.</div><div data-dyn></div>{legend_html(s_["legend"])}</div></div></details>')
        spec_notes += f'<div class="nota">W dniach: {", ".join(fmt_d(d) for d in s_["dates"])} obowiązuje rozkład specjalny („{e(s_["title"])}”).</div>'
    shared = ("".join(f'<div class="nota">{e(n)}</div>' for n in sh_notes) + (f'<div class="nota" data-auto>{e(sh_auto)}</div>' if sh_auto else "") + spec_notes + legend_html(sh_leg))
    ver = f' Wersja rozkładu: {e(meta["wersja"])}.' if meta.get("wersja") else ""
    body = f'''<p class="crumb"><a href="../">← {e(g["display"])}</a></p>
<h1>{e(g["display"])}</h1>
<p class="sub">{line_label(b)}<span class="kier-l">kierunek: <b>{e(b["headsign"])}</b></span></p>
<p class="small"><a href="{'../' * 3}linia/{LSLUG[b["route"]]}/#d={b["dir"]}&amp;h={quote(b["headsign"])}&amp;p={g["slug"]}">Przebieg linii i mapa trasy</a></p>
<div class="komunikat" id="o-swieta" hidden><span>{FEST}</span> <button type="button" class="btn" id="o-swieta-ok">OK</button></div>
<div class="okres" data-okres hidden>
  <div class="okres-nav"><button type="button" class="btn" id="o-prev" aria-label="Poprzedni tydzień">‹</button><strong id="o-label">Rozkład na najbliższy tydzień</strong><button type="button" class="btn" id="o-next" aria-label="Następny tydzień">›</button></div>
  <div class="okres-ster"><label>Od dnia <input type="date" id="o-data"></label><button type="button" class="btn" id="o-dzis">Dziś</button><label class="chk"><input type="checkbox" id="o-wszystkie"> Pokaż wszystkie kursy</label></div>
  <p class="small" id="o-info"></p>
</div>
<p id="o-brak" class="small" hidden></p>
<div class="days{" cztery" if sps else ""}" data-board data-spec="{" ".join(sorted(set(spec_dates)))}">{blocks}</div>
<div class="leg wspolna">{shared}</div>
<p class="zrodlo">{source_html(b)}<br>Opracowanie własne; dane mają charakter informacyjny, wiążący jest rozkład przewoźnika ({e(b["agency"])}).{ver}<br>{FEST}</p>
<p class="small">Wyróżnienie najbliższego kursu jest wyliczane z rozkładu jazdy, a nie z pozycji pojazdu.</p>'''
    rel = f'przystanek/{g["slug"]}/{b["slug"]}/index.html'
    write(rel, page(f'{g["display"]} – {b["routeName"]} → {b["headsign"]} – rozkład jazdy',
                    f'Rozkład jazdy na przystanku {g["display"]}: {b["routeName"]} ({b["agency"]}), kierunek {b["headsign"]}. Dni robocze, soboty, niedziele i święta.', body, "../../../"))
    urls.append(rel[:-10])

def group_page(g):
    bys = {b["slug"]: b for b in g["boards"]}
    tiles = ""
    for ti, t in enumerate(g["tiles"]):
        lis = "".join(f'<li data-ag="{e(bys[bs]["agency"])}"><a class="lin" href="{bs}/">{line_label(bys[bs])}<span class="kier">→ {e(bys[bs]["headsign"])}</span></a></li>' for _, _, bs in t["lines"])
        if lis: tiles += f'<div class="kafel" data-tile="{ti}"><h3>{e(t["label"])}</h3><ul>{lis}</ul></div>'
    near = "".join(f'<li><a href="../{sl}/">{e(dn)}</a> <span class="small">{m} m</span></li>' for sl, dn, m in g.get("near", []))
    body = f'''<p class="crumb"><a id="wstecz" href="../../index.html">← Strona główna</a></p>
<h1>{e(g["display"])}</h1>
<div id="filtry" class="filtry" hidden></div>
<div class="tabs" role="tablist"><button id="tab-odj" class="on" type="button">Odjazdy</button><button id="tab-lin" type="button">Linie</button></div>
<section id="p-odj" data-grupa="{g["slug"]}">
<div class="komunikat" id="swieta" hidden><span>{FEST}</span> <button type="button" class="btn" id="swieta-ok">OK</button></div>
<h2 id="odj-tyt" class="tyt"></h2>
<div id="lista"><noscript><p class="small">Najbliższe odjazdy wymagają włączonego JavaScriptu. Zobacz zakładkę „Linie”.</p></noscript></div>
<div class="ster"><button id="wczesniej" class="btn" type="button" hidden>Wcześniejsze</button><button id="pozniej" class="btn" type="button">Późniejsze</button><button id="caly" class="btn" type="button">Cały dzień</button><button id="inny" class="btn" type="button">Wybierz inny dzień</button><button id="powrot" class="btn" type="button" hidden>Najbliższe odjazdy</button></div>
<div class="ster" id="dzien-box" hidden><label>Dzień <input type="date" id="dzien"></label></div>
<p class="small">Czasy są liczone z rozkładu jazdy, a nie z pozycji pojazdów (to nie jest śledzenie na żywo). Rzeczywisty odjazd może się różnić.</p>
</section>
<section id="p-lin"><h2>Linie i kierunki</h2>{tiles or '<p>Z tego przystanku nie odjeżdżają kursy.</p>'}</section>
{f'<section><h2>Pobliskie przystanki</h2><ul class="blisko">{near}</ul></section>' if near else ""}'''
    rel = f'przystanek/{g["slug"]}/index.html'
    lines = ", ".join(sorted({b["routeName"] for b in g["boards"]}))
    write(rel, page(f'{g["display"]} – odjazdy i rozkład jazdy', f'Najbliższe odjazdy i rozkład jazdy z przystanku {g["display"]}. Linie: {lines}.', body, "../../", noindex=not g["boards"]))
    if g["boards"]: urls.append(rel[:-10])
    for b in g["boards"]: board_page(g, b)

def stop_li(nm, sl, off, first, nr):
    name = f'<a href="../../przystanek/{sl}/">{e(nm)}</a>' if sl else e(nm)
    return f'<li data-sl="{sl}"><span class="nr">{nr}</span><span class="kor" aria-hidden="true"></span><span class="nm">{name}</span><span class="off-t">{"" if first else "+%d min" % off}</span></li>'

def line_page(ln):
    vs = ln["variants"]; cnt = {}
    for v in vs: cnt[v["headsign"]] = cnt.get(v["headsign"], 0) + 1
    def lbl(v): return "→ " + v["headsign"] + (f" (kierunek {v['dir']})" if cnt[v["headsign"]] > 1 else "")
    btns = "".join(f'<button type="button" class="btn dir{" on" if i == 0 else ""}" data-v="{e(v["key"])}" data-d="{v["dir"]}" data-h="{e(v["headsign"])}">{e(lbl(v))}</button>' for i, v in enumerate(vs))
    lists = "".join(f'<ol class="trasa" data-v="{e(v["key"])}"{"" if i == 0 else " hidden"}>' + "".join(stop_li(nm, sl, off, i_ == 0, i_ + 1) for i_, (sid, nm, sl, off, la, lo) in enumerate(v["stops"])) + "</ol>" for i, v in enumerate(vs))
    b = {"source": ln["source"], "agencyUrl": ln["agencyUrl"]}
    body = f'''<p class="crumb"><a href="../../rozklady/">← Wszystkie linie</a></p>
<h1>{e(ln["name"])}</h1>
<p class="sub">{line_label({"routeName": ln["name"], "agency": ln["agency"]})}</p>
<div class="filtry"><div class="grp">{btns}</div></div>
<div id="mapa" class="mapa" data-linia="{e(ln["route"])}"><p class="small">Mapa trasy wymaga JavaScriptu i połączenia z internetem.</p></div>
<h2>Przystanki i czasy przejazdu</h2>
{lists}
<p class="small">Czasy przejazdu liczone od pierwszego przystanku na podstawie najczęstszego kursu w danym wariancie. Szczegóły i godziny: wybierz przystanek.</p>
<p class="zrodlo">{source_html(b)}</p>'''
    rel = f'linia/{ln["slug"]}/index.html'
    write(rel, page(f'{ln["name"]} ({ln["agency"]}) – przebieg linii i mapa', f'Przebieg linii {ln["name"]} ({ln["agency"]}): przystanki, czasy przejazdu i mapa trasy.', body, "../../", "rozklady"))
    urls.append(rel[:-10])

for s in search:
    group_page(json.load(open(os.path.join(OUT, "dane", "grupy", s[0] + ".json"), encoding="utf-8")))
for li in lines_idx:
    line_page(json.load(open(os.path.join(OUT, "dane", "linie", li["route"] + ".json"), encoding="utf-8")))

# ---------- rozkłady (lista linii), start, FAQ, 404 ----------
by_ag = {}
for li in lines_idx: by_ag.setdefault(li["agency"], []).append(li)
sec = "".join(f'<h2>{e(ag)}</h2><ul class="lista-linii">' + "".join(
    f'<li><a class="lin" href="../linia/{e(l["slug"])}/"><span class="pill">{e(l["name"])}</span><span class="kier">{" · ".join("→ " + e(h) for h in l["heads"])}</span></a></li>' for l in ls) + "</ul>" for ag, ls in sorted(by_ag.items()))
write("rozklady/index.html", page(f"Linie i rozkłady jazdy – {NAME}", "Wykaz linii autobusowych podmiejskich wokół Łodzi według przewoźników.", f"<h1>Linie i rozkłady jazdy</h1><p class=\"sub\">Wybierz linię, aby zobaczyć jej przebieg i mapę. Rozkład na przystanku znajdziesz przez wyszukiwarkę na stronie głównej.</p>{sec}", "../", "rozklady"))
urls.append("rozklady/")

write("index.html", page(f"{NAME} – rozkłady jazdy autobusów podmiejskich wokół Łodzi", "Nieoficjalne rozkłady jazdy i najbliższe odjazdy autobusów podmiejskich wokół Łodzi.", '''<div id="zegar" class="zegar" aria-live="off">--:--</div>
<p id="data" class="data"></p>
<label class="etykieta" for="szukaj">Wyszukaj przystanek</label>
<input id="szukaj" class="szukaj" type="search" autocomplete="off" placeholder="np. Tuszyn Chmielna" aria-controls="wyniki">
<ul id="wyniki" class="wyniki"></ul>
<p class="centr"><button id="blisko" class="btn" type="button">Przystanki w pobliżu</button></p>
<p class="small centr">Nieoficjalny projekt. Dane mają charakter informacyjny, wiążący jest rozkład przewoźnika.</p>''', "", "start"))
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
    write("faq/index.html", page(f"{ft} – {NAME}", "Nieoficjalne rozkłady jazdy autobusów podmiejskich. Skąd pochodzą dane i jak zgłaszać błędy.", f'<div class="tekst">{fb}</div>', "../", "wiecej"))
    urls.append("faq/")
write("404.html", page("Nie znaleziono strony", "Taka strona nie istnieje.", f'''<h1>Nie znaleziono strony</h1>
<p>Ten przystanek lub linia mogły zostać zmienione albo nie są już obsługiwane. Znajdź przystanek w wyszukiwarce na stronie głównej.</p>
<p><a class="btn" href="{BASE}index.html">Wróć na stronę główną</a></p>''', BASE, noindex=True))

if SITE:
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(f"<url><loc>{SITE}/{e(u)}</loc></url>\n" for u in urls) + "</urlset>\n")
    write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
else: print("Uwaga: bez --url nie powstanie sitemap.xml ani robots.txt.")
print(f"Strony: {len(urls)} adresów w sitemap, zespołów {len(search)}, linii {len(lines_idx)} -> {OUT}/")
