#!/usr/bin/env python3
"""Etap 1 generatora strony: zespoły przystanków (stop-groups.json), rejestr adresów, raport kontrolny.
Użycie: python generuj_dane.py gtfs.zip GTFS_Builder_Template.xlsx docs [--rejestr slugi.json] [--raporty raporty] [--prog 150]
Wymaga: Python 3 + openpyxl (pip install openpyxl)."""
import argparse, csv, datetime as dt, difflib, io, itertools, json, math, os, re, zipfile
from collections import Counter, defaultdict
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

ap = argparse.ArgumentParser()
ap.add_argument("zip"); ap.add_argument("xlsx"); ap.add_argument("out")
ap.add_argument("--rejestr", default="slugi.json"); ap.add_argument("--raporty", default="raporty", help="katalog raportu kontrolnego (poza publikowaną stroną)"); ap.add_argument("--prog", type=float, default=150)
ap.add_argument("--prog-przeciwny", type=float, default=400, help="próg dla słupków o rozłącznych kierunkach (przeciwne strony drogi)")
A = ap.parse_args()
TODAY = dt.date.today().isoformat()
today = dt.date.today(); horizon = today + dt.timedelta(365)
LO, HI = today.strftime("%Y%m%d"), horizon.strftime("%Y%m%d")
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

# ---------- wczytanie danych ----------
z = zipfile.ZipFile(A.zip)
def gt(n):
    with z.open(n) as f:
        return list(csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")))
stops = {r["stop_id"]: r for r in gt("stops.txt")}
trips = {r["trip_id"]: r for r in gt("trips.txt")}
cal = {r["service_id"]: r for r in gt("calendar.txt")}
exc = defaultdict(lambda: {"1": set(), "2": set()})
for r in gt("calendar_dates.txt"):
    exc[r["service_id"]][r["exception_type"]].add(r["date"])
st = defaultdict(list)
for r in gt("stop_times.txt"):
    st[r["trip_id"]].append(r)
for v in st.values():
    v.sort(key=lambda r: int(r["stop_sequence"]))

wb = openpyxl.load_workbook(A.xlsx, data_only=True)
def sh(n):
    if n not in wb.sheetnames: return []
    rows = list(wb[n].iter_rows(values_only=True))
    h = [str(c).strip() if c is not None else None for c in rows[0]]
    return [dict(zip(h, r)) for r in rows[1:] if any(c is not None for c in r)]
legends = {}
for r in sh("Legends"): legends.setdefault(r["symbol_id"], r["description"])
pats = {r["pattern_id"]: r for r in sh("Patterns")}
xtrips = {r["trip_id"]: r for r in sh("Trips")}
xcal = {r["service_id"]: r for r in sh("Calendar")}
route_notes = sh("RouteNotes")
routes_x = {r["route_id"]: r for r in sh("Routes") if r.get("route_id")}

# ---------- kalendarz: typ dnia i wyjątki ----------
def wd(d): return dt.datetime.strptime(d, "%Y%m%d").weekday()
def on_days(sid): return {i for i, d in enumerate(DAYS) if cal[sid][d] == "1"}
def easter(y):
    a_, b_, c_ = y % 19, y // 100, y % 100; d_, e_ = b_ // 4, b_ % 4; f_ = (b_ + 8) // 25; g_ = (b_ - f_ + 1) // 3
    h_ = (19 * a_ + b_ - d_ - g_ + 15) % 30; i_, k_ = c_ // 4, c_ % 4; l_ = (32 + 2 * e_ + 2 * i_ - h_ - k_) % 7; m_ = (a_ + 11 * h_ + 22 * l_) // 451
    n_ = h_ + l_ - 7 * m_ + 114
    return dt.date(y, n_ // 31, n_ % 31 + 1)
_hol = {}
def is_holiday(d):          # dni ustawowo wolne od pracy w Polsce (w tym Wigilia od 2025)
    if d.year not in _hol:
        e0 = easter(d.year)
        _hol[d.year] = {dt.date(d.year, m, dd) for m, dd in ((1, 1), (1, 6), (5, 1), (5, 3), (8, 15), (11, 1), (11, 11), (12, 24), (12, 25), (12, 26))} | {e0, e0 + dt.timedelta(1), e0 + dt.timedelta(49), e0 + dt.timedelta(60)}
    return d in _hol[d.year]
def date_type(d):           # RB / SB / ND (niedziele i święta)
    if isinstance(d, str): d = dt.datetime.strptime(d, "%Y%m%d").date()
    return "ND" if is_holiday(d) or d.weekday() == 6 else "SB" if d.weekday() == 5 else "RB"
def stypes(sid):            # w których blokach tabliczki pokazać usługę: dni z calendar.txt + typy dat dodanych w calendar_dates
    c, t = cal[sid], set()
    if any(c[x] == "1" for x in DAYS[:5]): t.add("RB")
    if c["saturday"] == "1": t.add("SB")
    if c["sunday"] == "1": t.add("ND")
    t |= {date_type(d) for d in exc[sid]["1"]}
    return t or {"RB"}
def daytype(sid):           # typ główny usługi (do raportu i wariantów kalendarza)
    c = cal[sid]
    if any(c[x] == "1" for x in DAYS[:5]): return "RB"
    if c["saturday"] == "1": return "SB"
    if c["sunday"] == "1": return "ND"
    cnt = Counter(date_type(d) for d in exc[sid]["1"])
    return cnt.most_common(1)[0][0] if cnt else "RB"
PATTERN_DAYS = {"RB": {0, 1, 2, 3, 4}, "SB": {5}, "ND": {6}}
def inwin(dates): return [d for d in dates if LO <= d <= HI]

def signature(sid):
    on = on_days(sid)
    return (tuple(sorted(d for d in exc[sid]["2"] if wd(d) in on)),
            tuple(sorted(d for d in exc[sid]["1"] if wd(d) not in on)))
def nextday(d, on):
    d += dt.timedelta(1)
    while d.weekday() not in on: d += dt.timedelta(1)
    return d
def ranges(dates, on):
    ds = sorted(dt.datetime.strptime(x, "%Y%m%d").date() for x in dates); out = []; i = 0
    f = lambda d: d.strftime("%d.%m.%Y")
    while i < len(ds):
        j = i
        while j + 1 < len(ds) and nextday(ds[j], on) == ds[j + 1]: j += 1
        out.append(f(ds[i]) if i == j else f(ds[i]) + "–" + f(ds[j])); i = j + 1
    return out
def diff_text(sig, main, sid=None):
    if sid and not on_days(sid):      # usługa zdefiniowana wyłącznie datami: nie "także", tylko "tylko w dniach"
        d = inwin(sig[1]); return ("kursuje tylko: " + ", ".join(ranges(d, PATTERN_DAYS[daytype(sid)]))) if d else ""
    rem, add, mrem, madd = set(sig[0]), set(sig[1]), set(main[0]), set(main[1])
    no, yes, t = inwin((rem - mrem) | (madd - add)), inwin((mrem - rem) | (add - madd)), []
    if no: t.append("nie kursuje: " + ", ".join(ranges(no, set(range(7)))))
    if yes: t.append("kursuje także: " + ", ".join(ranges(yes, set(range(7)))))
    return "; ".join(t)

# ---------- warianty kursów ----------
cnt = defaultdict(Counter)
for t in trips.values(): cnt[(t["route_id"], t["direction_id"])][t["trip_headsign"]] += 1
main_hs = {k: max(v, key=lambda h: (v[h], -len(h))) for k, v in cnt.items()}
tinfo, sigcnt = {}, defaultdict(Counter)
for tid, t in trips.items():
    dtp, sg = daytype(t["service_id"]), signature(t["service_id"])
    tinfo[tid] = (t["route_id"], t["direction_id"], dtp, sg)
    sigcnt[(t["route_id"], dtp)][sg] += 1
main_sig = {k: v.most_common(1)[0][0] for k, v in sigcnt.items()}

# ---------- zespoły przystanków (ta sama nazwa i odległość <= próg) + ręczne wyjątki z arkusza StopGroups ----------
def hav(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0]); dl = math.radians(b[1] - a[1])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))
pos = {i: (float(s["stop_lat"]), float(s["stop_lon"])) for i, s in stops.items()}
used = {r["stop_id"] for rows in st.values() for r in rows}
byname = defaultdict(list)
for i in sorted(used): byname[stops[i]["stop_name"]].append(i)
dep = defaultdict(set)      # stop_id -> {(route, dir)}
for tid, rows in st.items():
    for r in rows:
        if r["pickup_type"] != "1": dep[r["stop_id"]].add((trips[tid]["route_id"], trips[tid]["direction_id"]))
def dests(sid): return {main_hs[k] for k in dep[sid]}
manual, mname = defaultdict(list), {}
for r in sh("StopGroups"):
    sid_, gid_ = str(r.get("stop_id") or "").strip(), str(r.get("group_id") or "").strip()
    if sid_ and gid_:
        manual[gid_].append(sid_)
        if r.get("group_name"): mname[gid_] = str(r["group_name"]).strip()
manual_ids = {i for v in manual.values() for i in v if i in used}
raw = []
for name, ids in byname.items():
    ids = [i for i in ids if i not in manual_ids]
    if not ids: continue
    par = {i: i for i in ids}
    def f(x):
        while par[x] != x: par[x] = par[par[x]]; x = par[x]
        return x
    for p, q in itertools.combinations(ids, 2):
        d = hav(pos[p], pos[q])
        opposite = dests(p) and dests(q) and dests(p) != dests(q)      # różne zestawy kierunków = przeciwne strony drogi
        if d <= A.prog or (opposite and d <= A.prog_przeciwny): par[f(p)] = f(q)
    g = defaultdict(list)
    for i in ids: g[f(i)].append(i)
    parts = sorted(g.values(), key=lambda x: x[0])
    for k, m in enumerate(parts): raw.append({"name": name, "stop_ids": m, "part": k, "of": len(parts)})

for gid_, ids_ in sorted(manual.items()):
    ids_ = sorted(i for i in ids_ if i in used)
    if ids_: raw.append({"name": mname.get(gid_, stops[ids_[0]]["stop_name"]), "stop_ids": ids_, "part": 0, "of": 1, "manual": True})
def slugify(s):
    s = s.lower().translate(str.maketrans("ąćęłńóśźż", "acelnoszz"))
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "przystanek"
reg = json.load(open(A.rejestr, encoding="utf-8")) if os.path.exists(A.rejestr) else {}
def centroid(ids): return (sum(pos[i][0] for i in ids) / len(ids), sum(pos[i][1] for i in ids) / len(ids))
cl = sorted(raw, key=lambda c: c["stop_ids"][0])
for c in cl: c["_cen"] = centroid(c["stop_ids"])
assign, taken = {}, set()
cand = sorted(((len(set(v["stop_ids"]) & set(c["stop_ids"])), ci, sl) for ci, c in enumerate(cl) for sl, v in reg.items() if set(v["stop_ids"]) & set(c["stop_ids"])), key=lambda x: (-x[0], x[1], x[2]))
for ov, ci, sl in cand:                               # 1) zgodność identyfikatorów stop_id
    if ci not in assign and sl not in taken: assign[ci] = sl; taken.add(sl)
for ci, c in enumerate(cl):                           # 2) zmieniły się stop_id: ta sama nazwa i położenie (do 500 m)
    if ci in assign: continue
    opts = [(hav(c["_cen"], (reg[sl]["lat"], reg[sl]["lon"])) if "lat" in reg[sl] else 0, sl) for sl in reg if sl not in taken and reg[sl]["name"] == c["name"]]
    opts = [o for o in opts if o[0] <= 500]
    if opts: sl = min(opts)[1]; assign[ci] = sl; taken.add(sl)
groups_ = []
for ci, c in enumerate(cl):                           # 3) nowy adres
    if ci in assign: slug = assign[ci]
    else:
        base, n = slugify(c["name"]), 1; slug = base
        while slug in reg or slug in taken: n += 1; slug = f"{base}-{n}"
        taken.add(slug)
    c["slug"] = slug; groups_.append(c)

def label_of(sid):
    dest = sorted({main_hs[k] for k in dep[sid]})
    return "kier. " + ", ".join(dest) if dest else "tylko wysiadanie / koniec kursów"
for c in groups_:
    tiles = defaultdict(lambda: {"stop_ids": [], "lines": set()})
    for sid in c["stop_ids"]:
        t = tiles[label_of(sid)]; t["stop_ids"].append(sid); t["lines"] |= {(r, d, main_hs[(r, d)]) for r, d in dep[sid]}
    c["tiles"] = [{"label": k, "stop_ids": v["stop_ids"], "lines": [list(x) for x in sorted(v["lines"])]} for k, v in sorted(tiles.items())]
    c["lat"] = round(sum(pos[i][0] for i in c["stop_ids"]) / len(c["stop_ids"]), 6)
    c["lon"] = round(sum(pos[i][1] for i in c["stop_ids"]) / len(c["stop_ids"]), 6)
    dest = []
    for t in c["tiles"]:
        for x in t["label"][6:].split(", "):
            if x not in dest: dest.append(x)
    c["display"] = c["name"] if c["of"] == 1 else f'{c["name"]} (kier. {", ".join(dest[:2])})'

# gdy nazwa rozdzielona na kilka zespołów ma identyczny opis kierunków, dopisz najbliższy inny przystanek (a w ostateczności numer)
allpts = [(i, pos[i], stops[i]["stop_name"]) for i in used]
dup = Counter(c["display"] for c in groups_)
for c in groups_:
    if dup[c["display"]] > 1:
        near = min((hav(pos[c["stop_ids"][0]], p), n) for i, p, n in allpts if n != c["name"])
        c["display"] += f" – obok: {near[1]}"
dup = Counter(c["display"] for c in groups_)
seen = Counter()
for c in groups_:
    if dup[c["display"]] > 1: seen[c["display"]] += 1; c["display"] += f" ({seen[c['display']]})"

# rejestr adresów: zachowanie slugów i śledzenie zniknięć
current = {c["slug"] for c in groups_}
newreg = {}
for c in groups_: newreg[c["slug"]] = {"name": c["name"], "stop_ids": c["stop_ids"], "lat": round(c["_cen"][0], 6), "lon": round(c["_cen"][1], 6)}
gone = []
for s, v in reg.items():
    if s in current: continue
    since = v.get("zniknal", TODAY)
    if (dt.date.fromisoformat(TODAY) - dt.date.fromisoformat(since)).days <= 365:   # 12 miesięcy strony zastępczej
        newreg[s] = {**v, "zniknal": since}; gone.append((s, v["name"], since))
json.dump(newreg, open(A.rejestr, "w", encoding="utf-8"), ensure_ascii=False, indent=1, sort_keys=True)
os.makedirs(A.out, exist_ok=True)


# ---------- raport 1: legendy ----------
R1 = []
def pat_of(tid): return pats.get(xtrips.get(tid, {}).get("pattern_id"), {})
codes = defaultdict(lambda: defaultdict(set))   # (route,dir,dtp) -> code -> {znaczenia}
route_codes = defaultdict(set)
auto_hs, nolegend = defaultdict(list), set()
for tid, (r, d, dtp, sg) in tinfo.items():
    p, c = pat_of(tid), xcal.get(trips[tid]["service_id"], {})
    if p.get("symbol_code"): codes[(r, d, dtp)][p["symbol_code"]].add(p["symbol_id"]); route_codes[r].add(p["symbol_code"])
    if c.get("symbol_code"): codes[(r, d, dtp)][c["symbol_code"]].add(c["symbol_id"]); route_codes[r].add(c["symbol_code"])
    hs = trips[tid]["trip_headsign"]
    if hs != main_hs[(r, d)] and not p.get("symbol_code"): auto_hs[(r, d, dtp, hs)].append(tid)
    for obj, kind in ((p, "wzorzec (Patterns)"), (c, "kalendarz (Calendar)")):
        if obj.get("symbol_code") and not str(legends.get(obj.get("symbol_id")) or "").strip():
            nolegend.add((r, kind, str(obj.get("pattern_id") or obj.get("service_id")), obj["symbol_code"], str(obj.get("symbol_id"))))
proposed = {}
def pick(route, text):   # ten sam wariant w obrębie linii dostaje zawsze ten sam symbol
    if (route, text) in proposed: return proposed[(route, text)]
    ch = _pick(route, text); proposed[(route, text)] = ch; return ch
def _pick(route, text):
    words = [w[0].lower() for w in re.findall(r"[^\W\d_]+", text) if w.lower() not in ("kurs", "przez", "nie", "kursuje", "także")]
    for ch in words + list("abcdefghijklmnopqrstuvwxyz"):
        if ch.isalpha() and ch not in route_codes[route]: route_codes[route].add(ch); return ch
for (r, d, dtp, hs), tl in sorted(auto_hs.items()):
    m = main_hs[(r, d)]; txt = "kurs " + hs[len(m):].strip() if hs.startswith(m) else "kurs: " + hs
    R1.append(["LEGENDA AUTOMATYCZNA (wariant trasy)", r, d, dtp, hs, len(tl), tl[0], pick(r, txt), txt])
for r_, kind_, id_, code_, sym_ in sorted(nolegend):
    R1.append(["SYMBOL BEZ OPISU W LEGENDS", r_, "", "", f"{kind_}: {id_}", "", "", code_, f"symbol_id: {sym_ if sym_ != 'None' else '(brak)'}: brak opisu w arkuszu Legends"])
for n_ in route_notes:
    if not str(legends.get(n_["symbol_id"]) or "").strip(): R1.append(["SYMBOL BEZ OPISU W LEGENDS", n_["route_id"], "", "", "uwaga linii (RouteNotes)", "", "", "", f"symbol_id: {n_['symbol_id']}"])
for (r, d, dtp), cs in sorted(codes.items()):
    for code, mean in cs.items():
        if len(mean) > 1: R1.append(["KOLIZJA SYMBOLU", r, d, dtp, ", ".join(sorted(mean)), "", "", code, "ten sam symbol na jednej tabliczce"])
used_sym = {p.get("symbol_id") for p in pats.values()} | {c.get("symbol_id") for c in xcal.values()} | {n["symbol_id"] for n in route_notes}
for s, dsc in legends.items():
    if s not in used_sym: R1.append(["LEGENDA NIEUŻYWANA", "", "", "", s, "", "", "", dsc])
for r in sorted({t["route_id"] for t in trips.values()}):
    ts = (routes_x.get(r, {}).get("timetable_source") or "").strip()
    if not ts or "…" in ts: R1.append(["BRAK ŹRÓDŁA ROZKŁADU", r, "", "", "timetable_source", "", "", "", ts or "(puste)"])
miss = [t for t in trips if t not in xtrips]
if miss: R1.append(["KURSY BEZ WPISU W ARKUSZU Trips", "", "", "", f"{len(miss)} kursów", len(miss), miss[0], "", ""])

# ---------- raport 2: przystanki ----------
R2 = []
for name, ids in sorted(byname.items()):
    cs = [c for c in groups_ if c["name"] == name]
    if len(cs) > 1:
        dmin = min(hav(pos[p], pos[q]) for a, b in itertools.combinations(cs, 2) for p in a["stop_ids"] for q in b["stop_ids"])
        R2.append(["ROZDZIELONE NA ZESPOŁY" + (" (graniczny ≤400 m)" if dmin <= 400 else ""), name, ", ".join(c["slug"] for c in cs), round(dmin), ", ".join(ids)])
for gid_, ids_ in sorted(manual.items()):
    ok = [i for i in ids_ if i in used]
    dmax = round(max((hav(pos[a], pos[b]) for a, b in itertools.combinations(ok, 2)), default=0))
    gname = mname.get(gid_) or (stops[ok[0]]["stop_name"] if ok else gid_)
    R2.append(["WYJĄTEK RĘCZNY (arkusz StopGroups)", gname, gid_, dmax, ", ".join(ok)])
    for i in ids_:
        if i not in used: R2.append(["BŁĄD: stop_id z StopGroups nie ma w feedzie", mname.get(gid_, gid_), gid_, "", i])
for sid_ in sorted(dep):
    br = defaultdict(set)
    for r_, d_ in dep[sid_]: br[r_].add(d_)
    both = sorted(r_ for r_, ds_ in br.items() if len(ds_) > 1)
    if both: R2.append(["SŁUPEK OBSŁUGUJE OBA KIERUNKI LINII (pętla, zawracanie, kieszeń?)", stops[sid_]["stop_name"], sid_, "", "linie: " + ", ".join(both)])
twice = defaultdict(list)
for tid, rows in st.items():
    seen = defaultdict(set)
    for r in rows: seen[stops[r["stop_id"]]["stop_name"]].add(r["stop_id"])
    for n, s in seen.items():
        if len(s) > 1: twice[n].append(tid)
for n, tl in sorted(twice.items()): R2.append(["TA SAMA NAZWA 2× W KURSIE", n, f"{len(tl)} kursów", "", tl[0]])
for s, n, since in gone: R2.append(["ZNIKNĄŁ Z FEEDU (strona zastępcza)", n, s, "", f"od {since}"])

# ---------- raport 3: podobne nazwy ----------
def norm(n):
    n = n.lower()
    for a, b in ((r"\bpl\.\s*", "plac "), (r"\bul\.\s*", ""), (r"\bal\.\s*", "aleja "), (r"\bos\.\s*", "osiedle "), (r"\bks\.\s*", "ksiedza "), (r"\bgen\.\s*", "generala ")):
        n = re.sub(a, b, n)
    return re.sub(r"[^\w]+", "", n)
def nonum(n): return norm(re.sub(r"\b(\d+[a-ząćęłńóśźż]?|[ivx]+)\b", "", n.lower()))   # różnica tylko w numerze/liczbie rzymskiej = inny przystanek
R3, groups = [], defaultdict(list)
for n in byname: groups[norm(n)].append(n)
def mind(n1, n2): return round(min(hav(pos[p], pos[q]) for p in byname[n1] for q in byname[n2]))
for k, v in groups.items():
    for n1, n2 in itertools.combinations(v, 2):
        d = mind(n1, n2); R3.append([n1, n2, ", ".join(byname[n1]), ", ".join(byname[n2]), "inny zapis (wielkość liter, skróty)", d, "scal (blisko)" if d <= A.prog else "sprawdź (daleko)"])
keys = list(groups)
for k1, k2 in itertools.combinations(keys, 2):
    n1, n2 = groups[k1][0], groups[k2][0]
    if abs(len(k1) - len(k2)) > 3 or nonum(n1) == nonum(n2): continue
    sm = difflib.SequenceMatcher(None, k1, k2)
    if sm.real_quick_ratio() < .88 or sm.quick_ratio() < .88 or sm.ratio() < .88: continue
    d = mind(n1, n2)
    if d <= 1000: R3.append([n1, n2, ", ".join(byname[n1]), ", ".join(byname[n2]), f"podobne brzmienie ({sm.ratio():.2f})", d, "sprawdź"])

# ---------- zapis raportu ----------
rep = openpyxl.Workbook(); rep.remove(rep.active)
def sheet(title, head, rows):
    ws = rep.create_sheet(title); ws.append(head)
    for r in rows: ws.append(r)
    for c in ws[1]: c.font = Font(name="Arial", bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="0B6B78")
    for col in ws.columns:
        w = max((len(str(c.value)) for c in col if c.value is not None), default=8)
        ws.column_dimensions[col[0].column_letter].width = min(max(w + 2, 10), 70)
    ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
sheet("1 Legendy", ["Typ", "Linia", "Kierunek", "Typ dnia", "Obiekt", "Liczba kursów", "Przykładowy trip_id", "Proponowany symbol", "Tekst / opis"], R1)
sheet("2 Przystanki", ["Typ", "Nazwa", "Adresy / liczba", "Odległość min. [m]", "Szczegóły (stop_id)"], R2)
sheet("3 Podobne nazwy", ["Nazwa A", "Nazwa B", "stop_id A", "stop_id B", "Powód", "Odległość min. [m]", "Podpowiedź"], R3)
os.makedirs(A.raporty, exist_ok=True); rep.save(os.path.join(A.raporty, "raport.xlsx"))
print(f"Zespoły przystanków: {len(groups_)} (z {len(byname)} nazw) | rejestr: {A.rejestr}")
print(f"Raport: legendy {len(R1)} | przystanki {len(R2)} | podobne nazwy {len(R3)} -> {A.raporty}/raport.xlsx")
print("Legendy wg typu:", dict(Counter(r[0] for r in R1)))
print("Przystanki wg typu:", dict(Counter(r[0] for r in R2)))

# =====================================================================
# ---------- model dla strony: zespoły, tabliczki, linie, kalendarz (katalog dane/) ----------
import shutil
DANE = os.path.join(A.out, "dane")
if os.path.isdir(DANE): shutil.rmtree(DANE)
os.makedirs(DANE + "/grupy"); os.makedirs(DANE + "/linie")
def save(path, obj):
    with open(path, "w", encoding="utf-8") as f: json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
agencies = {r["agency_id"]: r for r in gt("agency.txt")}
try: finfo = gt("feed_info.txt")[0]
except KeyError: finfo = {}
try: shape_rows = gt("shapes.txt")
except KeyError: shape_rows = []
shapes = defaultdict(list)
for r in shape_rows:
    if r.get("shape_id"): shapes[r["shape_id"]].append((int(r["shape_pt_sequence"]), float(r["shape_pt_lat"]), float(r["shape_pt_lon"])))
rnotes = defaultdict(list)
for n in route_notes: rnotes[n["route_id"]].append(legends.get(n["symbol_id"], ""))

spec_cfg = defaultdict(list)           # route_id -> [(tytuł, zbiór service_id)]
for r_ in sh("SpecialTables"):
    rid_, ttl_ = str(r_.get("route_id") or "").strip(), str(r_.get("title") or "").strip()
    svc_ = {x.strip() for x in str(r_.get("service_id") or "").replace(";", ",").split(",") if x.strip()}
    if rid_ and svc_: spec_cfg[rid_].append((ttl_ or "Rozkład specjalny", svc_))

def active_py(sid, ymd):
    c = cal.get(sid)
    if not c: return False
    if ymd in exc[sid]["1"]: return True
    if ymd in exc[sid]["2"] or ymd < c["start_date"] or ymd > c["end_date"]: return False
    return c[DAYS[dt.datetime.strptime(ymd, "%Y%m%d").weekday()]] == "1"
feed_end = finfo.get("feed_end_date") or max(c["end_date"] for c in cal.values())
WINDOW = [d for d in ((today + dt.timedelta(i)).strftime("%Y%m%d") for i in range(366)) if d <= feed_end]

def trip_marks(tid, eff, main_eff):   # (symbole wariantu trasy, ręczne symbole kalendarza z XLSX)
    r, d, dtp, sg = tinfo[tid]; t = trips[tid]; p = pat_of(tid); c = xcal.get(t["service_id"], {}); pm, cm = [], []
    if p.get("symbol_code"): pm.append((p["symbol_code"], legends.get(p["symbol_id"], "")))
    elif eff != main_eff:
        txt = "kurs " + eff[len(main_eff):].strip() if eff.startswith(main_eff) else "kurs: " + eff
        pm.append((pick(r, txt), txt))
    if c.get("symbol_code"): cm.append((c["symbol_code"], legends.get(c["symbol_id"], "")))
    return pm, cm

ACT = {}
def act_set(sv):
    if sv not in ACT: ACT[sv] = {d for d in WINDOW if active_py(sv, d)}
    return ACT[sv]
EXP = {T_: {d for d in WINDOW if date_type(d) == T_} for T_ in ("RB", "SB", "ND")}
WSET = set(WINDOW)
AUTO_CAL = {}

DUPV = {}
def merge_cells(sec, main_eff, heads, ctx, exp=None):
    """Kursy o tej samej godzinie, kierunku i symbolach trasy łączymy w jedną komórkę (suma usług).
    Symbol kalendarza: ręczny z XLSX, a gdy go brak, automatyczny „nie kursuje: …” (albo „kursuje tylko: …”, gdy dat jest mniej)."""
    r, d, T, disp = ctx
    groups = {}
    for tm, tid, sv, eff in sorted(sec):
        pm, cm = trip_marks(tid, eff, main_eff)
        groups.setdefault((tm, eff, tuple(k for k, _ in pm)), []).append((tid, sv, pm, cm))
    bt = defaultdict(list)
    for (tm, eff, pk), lst in groups.items(): bt[(tm, eff)].append((pk, lst))
    for (tm, eff), v in bt.items():          # ta sama godzina i kierunek, a różne symbole trasy: możliwy błąd w legendach XLSX
        if len(v) > 1:
            tids = tuple(sorted(x[0] for _, lst in v for x in lst)); DUPV.setdefault((r, d, T, tids), (disp, tm, [("".join(pk) or "(brak)") for pk, _ in v]))
    exp = EXP[T] if exp is None else exp; cell_act = {}; pdays = PATTERN_DAYS.get(T, set(range(7)))
    for key, lst in groups.items():
        cell_act[key] = set().union(*[act_set(x[1]) for x in lst]) & exp
    secact = set().union(*cell_act.values()) if cell_act else set()
    out, leg = [], {}
    for key, lst in groups.items():
        tm, eff, _ = key
        cms = [dict(x[3]) for x in lst]
        common = {k: t for k, t in cms[0].items() if all(k in c_ for c_ in cms)} if len(lst) > 1 else cms[0]
        if T.startswith("SP"): common = {}                  # tytuł tabeli specjalnej wyjaśnia daty: bez symboli kalendarza
        marks = lst[0][2] + list(common.items())
        A = cell_act[key]; missing = secact - A
        if not common and missing and not T.startswith("SP"):
            if len(A) < len(missing): txt = "kursuje tylko: " + ", ".join(ranges(sorted(A), pdays))
            else: txt = "nie kursuje: " + ", ".join(ranges(sorted(missing), pdays))
            sym = pick(r, txt); marks = marks + [(sym, txt)]
            AUTO_CAL.setdefault((r, d, T, txt), [sym, set(), lst[0][0]])[1].update(x[1] for x in lst)
        out.append([tm, [x[0] for x in lst], "".join(k for k, _ in marks), sorted({x[1] for x in lst}), heads.index(eff)])
        for k, txt in marks: leg.setdefault(k, txt)
    return out, leg

def auto_note(T, cells, excl=frozenset()):
    svs = {sv for c_ in cells for sv in c_[3]}
    exp = [d for d in WINDOW if date_type(d) == T and d not in excl]
    no = [d for d in exp if not any(active_py(sv, d) for sv in svs)]
    return ("Nie kursuje: " + ", ".join(ranges(no, set(range(7))))) if no and len(no) < len(exp) else ""

sidx = {sid: gi for gi, c in enumerate(groups_) for sid in c["stop_ids"]}
gp = defaultdict(lambda: defaultdict(list))   # zespół -> słupek -> odjazdy
for tid, rows in st.items():
    r, d, dtp, sg = tinfo[tid]; sv = trips[tid]["service_id"]
    for row in rows:
        gi = sidx.get(row["stop_id"])
        if gi is not None and row["pickup_type"] != "1":
            eff = (row.get("stop_headsign") or "").strip() or trips[tid]["trip_headsign"]   # stop_headsign ma pierwszeństwo
            gp[gi][row["stop_id"]].append((r, d, row["departure_time"][:5], tid, sv, eff))
def top(counter): return max(counter, key=lambda h: (counter[h], -len(h)))

near = {}
for gi, c in enumerate(groups_):
    ds = sorted((round(hav(c["_cen"], o["_cen"])), o["slug"], o["display"]) for oj, o in enumerate(groups_) if oj != gi and gp[oj])
    near[gi] = [[sl, dn, m] for m, sl, dn in ds[:5] if m <= 800]

search = []
for gi, c in enumerate(groups_):
    tiles_by_label = {}
    for sid, items in sorted(gp[gi].items()):
        mains = {}
        for (r, d), its in itertools.groupby(sorted(items, key=lambda x: (x[0], x[1])), key=lambda x: (x[0], x[1])):
            mains[(r, d)] = top(Counter(x[5] for x in its))
        tiles_by_label.setdefault("kier. " + ", ".join(sorted(set(mains.values()))), []).append(sid)
    boards, tiles, used_b = [], [], set()
    for ti, (label, sids) in enumerate(sorted(tiles_by_label.items())):
        items = [x for sid in sids for x in gp[gi][sid]]; lines = []
        for (r, d), its in itertools.groupby(sorted(items, key=lambda x: (x[0], x[1])), key=lambda x: (x[0], x[1])):
            its = list(its); ec = Counter(x[5] for x in its); main_eff = top(ec)
            heads = sorted(ec, key=lambda h: (h != main_eff, h))
            bslug = slugify(f"{r}-{main_eff}")
            if bslug in used_b: bslug += "-" + slugify(sids[0])      # ta sama linia i kierunek na drugim słupku zespołu
            used_b.add(bslug); lines.append([r, d, bslug])
            rx = routes_x.get(r, {}); ag = agencies.get(rx.get("agency_id"), {}); secs = {}
            specs = []                                           # dodatkowe tabele (arkusz SpecialTables)
            norm = its
            for si, (ttl, S) in enumerate(spec_cfg.get(r, [])):
                D = sorted(set().union(*[exc[x]["1"] for x in S if x in cal]))
                Dw = [d for d in D if d in WSET] or D
                sp_items = [x for x in its if D and all(active_py(x[4], d_) for d_ in D)]
                if not sp_items: continue
                specs.append((f"SP{si + 1}", ttl, S, D, Dw, sp_items))
                norm = [x for x in norm if x[4] not in S]       # kursy tylko na dni specjalne znikają ze zwykłych tabel
            excl = {d for sp in specs for d in sp[4]}
            by_t = {"RB": [], "SB": [], "ND": []}
            for _, _, tm, tid, sv, eff in norm:
                for T in stypes(sv): by_t[T].append((tm, tid, sv, eff))
            for T, sec in by_t.items():
                if not sec: continue
                cells, leg = merge_cells(sec, main_eff, heads, (r, d, T, c["display"]), exp=EXP[T] - excl)
                notes = list(rnotes.get(r, []))
                secs[T] = {"deps": cells, "notes": notes, "auto": "" if notes else auto_note(T, cells, excl), "legend": leg}
            for key, ttl, S, D, Dw, sp_items in specs:
                cells, leg = merge_cells([(x[2], x[3], x[4], x[5]) for x in sp_items], main_eff, heads, (r, d, key, c["display"]), exp=set(Dw))
                secs[key] = {"deps": cells, "notes": [], "auto": "", "legend": leg, "title": ttl, "dates": Dw}
            boards.append({"slug": bslug, "route": r, "routeName": rx.get("route_long_name") or r, "short": rx.get("route_short_name") or "",
                           "dir": d, "headsign": main_eff, "heads": heads, "tile": label, "tileIdx": ti, "stop_ids": sids,
                           "agency": ag.get("agency_name", ""), "agencyUrl": ag.get("agency_url", ""),
                           "source": (rx.get("timetable_source") or "").replace("{agency_name}", ag.get("agency_name", "")), "sections": secs})
        tiles.append({"label": label, "stop_ids": sids, "lines": lines})
    save(f"{DANE}/grupy/{c['slug']}.json", {"slug": c["slug"], "name": c["name"], "display": c["display"], "lat": c["lat"], "lon": c["lon"],
                                           "tiles": tiles, "boards": boards, "near": near[gi]})
    search.append([c["slug"], c["display"], c["lat"], c["lon"], bool(boards)])

# ---------- strony linii: przebieg z czasami przejazdu i kształt trasy ----------
def thin(pts, step=30):
    out = [pts[0]]
    for q in pts[1:-1]:
        if hav(out[-1], q) >= step: out.append(q)
    return [[round(a_, 5), round(b_, 5)] for a_, b_ in out + [pts[-1]]] if len(pts) > 1 else []
def secs_of(t): h_, m_, s_ = (int(x) for x in t.split(":")); return h_ * 3600 + m_ * 60 + s_
slug_of_stop = {sid: groups_[gi]["slug"] for sid, gi in sidx.items()}
lines_idx = []
lreg_path = os.path.splitext(A.rejestr)[0] + "-linie.json"
lreg = json.load(open(lreg_path, encoding="utf-8")) if os.path.exists(lreg_path) else {}
used_ls = set()
for r_id in sorted({t["route_id"] for t in trips.values()}):
    rx = routes_x.get(r_id, {}); ag = agencies.get(rx.get("agency_id"), {}); name = rx.get("route_long_name") or r_id
    lslug = lreg.get(r_id)
    if not lslug or lslug in used_ls:                      # adres z nazwy relacji; przy powtórzeniu dopisujemy przewoźnika, potem id linii
        lslug = slugify(name)
        if lslug in used_ls or lslug in lreg.values(): lslug = slugify(name + " " + ag.get("agency_name", ""))
        if lslug in used_ls or lslug in lreg.values(): lslug = slugify(name + " " + r_id)
    used_ls.add(lslug); lreg[r_id] = lslug
    grp = defaultdict(list)
    for tid, t in trips.items():
        if t["route_id"] == r_id: grp[(t["direction_id"], t["trip_headsign"])].append(tid)
    variants = []
    for (d, hs), tids in sorted(grp.items(), key=lambda kv: (kv[0][0], -len(kv[1]), kv[0][1])):
        seqs = Counter(tuple(x["stop_id"] for x in st[tid]) for tid in tids)
        seq = max(sorted(seqs), key=lambda q: (seqs[q], len(q)))                      # najczęstszy ciąg przystanków w tym wariancie
        best = next(tid for tid in sorted(tids) if tuple(x["stop_id"] for x in st[tid]) == seq)
        rows = st[best]; t0 = secs_of(rows[0]["departure_time"])
        stl = [[x["stop_id"], stops[x["stop_id"]]["stop_name"], slug_of_stop.get(x["stop_id"], ""), round((secs_of(x["arrival_time"]) - t0) / 60),
                round(pos[x["stop_id"]][0], 5), round(pos[x["stop_id"]][1], 5)] for x in rows]
        shp = sorted(shapes.get(trips[best].get("shape_id", ""), []))
        variants.append({"key": f"{d}|{hs}", "dir": d, "headsign": hs, "n": len(tids), "stops": stl, "shape": thin([(a_, b_) for _, a_, b_ in shp]) if shp else []})
    save(f"{DANE}/linie/{r_id}.json", {"route": r_id, "slug": lslug, "name": name, "short": rx.get("route_short_name") or "", "agency": ag.get("agency_name", ""),
                                       "agencyUrl": ag.get("agency_url", ""), "source": (rx.get("timetable_source") or "").replace("{agency_name}", ag.get("agency_name", "")), "variants": variants})
    lines_idx.append({"route": r_id, "slug": lslug, "name": name, "agency": ag.get("agency_name", ""), "heads": list(dict.fromkeys(v["headsign"] for v in variants))})
json.dump(lreg, open(lreg_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1, sort_keys=True)
save(DANE + "/linie.json", sorted(lines_idx, key=lambda x: (x["agency"].lower(), x["name"].lower())))

wbr = openpyxl.load_workbook(os.path.join(A.raporty, "raport.xlsx")); wsr = wbr["1 Legendy"]
for (r_, d_, T_, txt_), (sym_, svs_, tid_) in sorted(AUTO_CAL.items()):
    wsr.append(["LEGENDA AUTOMATYCZNA (kalendarz)", r_, d_, T_, ", ".join(sorted(svs_)), len(svs_), tid_, sym_, txt_])
for (r_, d_, T_, tids_), (disp_, tm_, sy_) in sorted(DUPV.items()):
    wsr.append(["TA SAMA GODZINA, RÓŻNE SYMBOLE TRASY", r_, d_, T_, f"{tm_} ({disp_})", len(tids_), tids_[0], "", "symbole: " + " / ".join(sy_)])
wsr.auto_filter.ref = wsr.dimensions; wbr.save(os.path.join(A.raporty, "raport.xlsx"))
save(DANE + "/stop-groups.json", [{k: v for k, v in c.items() if k != "_cen"} for c in groups_])
save(DANE + "/przystanki.json", sorted(search, key=lambda x: x[1].lower()))
save(DANE + "/kalendarz.json", {s_: {"d": "".join(cal[s_][x] for x in DAYS), "od": cal[s_]["start_date"], "do": cal[s_]["end_date"],
                                     "a": sorted(exc[s_]["1"]), "r": sorted(exc[s_]["2"])} for s_ in cal})
save(DANE + "/meta.json", {"wersja": finfo.get("feed_version", ""), "od": finfo.get("feed_start_date", ""), "do": finfo.get("feed_end_date", ""),
                           "kontakt": finfo.get("feed_contact_email", ""), "zbudowano": today.isoformat()})
print(f"Model strony: {len(groups_)} zespołów, {len(lines_idx)} linii -> {DANE}/")
