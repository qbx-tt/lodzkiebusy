#!/usr/bin/env python3
"""Etap 1 generatora strony: zespoły przystanków (stop-groups.json), rejestr adresów, raport kontrolny.
Użycie: python generuj_dane.py gtfs.zip GTFS_Builder_Template.xlsx docs [--rejestr slugi.json] [--raporty raporty] [--prog 150]
Wymaga: Python 3 + openpyxl (pip install openpyxl)."""
import sys
if sys.version_info < (3, 8): sys.exit("Wymagany Python 3.8 lub nowszy.")
import unicodedata, argparse, csv, datetime as dt, difflib, io, itertools, json, math, os, re, zipfile
from collections import Counter, defaultdict
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

ap = argparse.ArgumentParser()
ap.add_argument("zip"); ap.add_argument("xlsx"); ap.add_argument("out")
ap.add_argument("--rejestr", default="slugi.json"); ap.add_argument("--raporty", default="raporty", help="katalog raportu kontrolnego (poza publikowaną stroną)"); ap.add_argument("--prog", type=float, default=150)
ap.add_argument("--skroty", default="skroty.txt", help="słownik skrótów nazw miejscowości w etykietach linii (Pełna nazwa = Skrót)")
ap.add_argument("--prog-przeciwny", type=float, default=400, help="próg dla słupków o rozłącznych kierunkach (przeciwne strony drogi)")
A = ap.parse_args()
# słownik skrótów: linie "Pełna nazwa = Skrót", # to komentarz; dłuższe nazwy mają pierwszeństwo
SKROTY = []
_sk = A.skroty if os.path.exists(A.skroty) else os.path.join(os.path.dirname(os.path.abspath(__file__)), os.path.basename(A.skroty))
if os.path.exists(_sk):
    for _ln in open(_sk, encoding="utf-8-sig"):
        _ln = _ln.split("#", 1)[0].strip()
        if "=" in _ln:
            _a, _b = [x.strip() for x in _ln.split("=", 1)]
            if _a and _b and _a != _b: SKROTY.append((_a, _b))
    SKROTY.sort(key=lambda x: -len(x[0]))
    print("Słownik skrótów: %d pozycji (%s)" % (len(SKROTY), _sk))
def skrot(n):
    for _a, _b in SKROTY:
        n = re.sub(r"(?<!\w)" + re.escape(_a) + r"(?!\w)", _b, n)
    return n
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
# ---------- kontynuacja linii (np. zmiana przewoźnika): kolumna "kontynuacja_z" w arkuszu Routes ----------
# nowa trasa (np. PDD1B) wpisuje w tej kolumnie id trasy poprzedniej (PDD1) – obie są wtedy JEDNĄ linią na stronie (adres i ulubione zostają),
# a przewoźnik zależy od dnia. Trasy o tej samej nazwie BEZ tej kolumny pozostają osobnymi liniami (konkurencja).
BASE, CHAIN_WARN = {}, []
for _rid, _r in routes_x.items():
    _p = str(_r.get("kontynuacja_z") or "").strip()
    if not _p: continue
    if _p not in routes_x: CHAIN_WARN.append(f"{_rid}: kontynuacja_z wskazuje nieistniejącą trasę „{_p}” (zignorowano)"); continue
    if _p == _rid: CHAIN_WARN.append(f"{_rid}: kontynuacja_z wskazuje samą siebie (zignorowano)"); continue
    BASE[_rid] = _p
def _base(r_):
    seen_ = set()
    while r_ in BASE and r_ not in seen_: seen_.add(r_); r_ = BASE[r_]
    return r_
for _t in trips.values():
    _t["route_orig"] = _t["route_id"]; _t["route_id"] = _base(_t["route_id"])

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
    for r in rows[:-1]:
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
os.makedirs(DANE + "/grupy"); os.makedirs(DANE + "/linie"); os.makedirs(DANE + "/kursy")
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
for n in route_notes: rnotes[_base(n["route_id"])].append(legends.get(n["symbol_id"], ""))

def pdate(v):
    if v in (None, ""): return None
    if isinstance(v, (dt.datetime, dt.date)): return v.strftime("%Y%m%d")
    t_ = str(v).strip()[:10]
    for f_ in ("%Y-%m-%d", "%Y%m%d", "%d.%m.%Y", "%d-%m-%Y", "%Y.%m.%d", "%d/%m/%Y"):
        try: return dt.datetime.strptime(t_, f_).strftime("%Y%m%d")
        except ValueError: pass
    return None

spec_cfg = defaultdict(list)           # route_id -> [(tytuł, zbiór service_id, zbiór trip_id)]
SPEC_ERR = []
_cal_ci = {k.lower(): k for k in cal}
for r_ in sh("SpecialTables"):
    rid_, ttl_ = _base(str(r_.get("route_id") or "").strip()), str(r_.get("title") or "").strip()
    raw_ = [x.strip() for x in str(r_.get("service_id") or "").replace(";", ",").split(",") if x.strip()]
    svc_ = set()
    for x in raw_:
        if x in cal: svc_.add(x)
        elif x.lower() in _cal_ci: svc_.add(_cal_ci[x.lower()]); SPEC_ERR.append((rid_, ttl_, x, "zapisano innymi literami, użyto: " + _cal_ci[x.lower()]))
        else: SPEC_ERR.append((rid_, ttl_, x, "brak takiego service_id w feedzie"))
    tids_ = {x.strip() for x in str(r_.get("trip_id") or "").replace(";", ",").split(",") if x.strip()}
    if rid_ and (svc_ or tids_): spec_cfg[rid_].append((ttl_ or "Rozkład specjalny", svc_, tids_, pdate(r_.get("od")), pdate(r_.get("do"))))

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
TODAY_S = today.strftime("%Y%m%d")
_mem_sv = defaultdict(set)
for _t in trips.values(): _mem_sv[_t["route_orig"]].add(_t["service_id"])
def _first_date(rid):
    ds = []
    for sv in _mem_sv.get(rid, ()):
        a = act_set(sv); ds.append(min(a) if a else (cal.get(sv, {}).get("start_date") or "99999999"))
    return min(ds) if ds else None
CHAINS = {}                                     # id linii (trasa bazowa) -> okresy przewoźników [{n,url,phone,email,src,raw,od,route}]
_members = defaultdict(list)
for _rid in routes_x: _members[_base(_rid)].append(_rid)
for _b, _ms in _members.items():
    _ms = [m for m in _ms if m in _mem_sv]
    if len(_ms) < 2 and not (len(_ms) == 1 and _ms[0] != _b): continue      # zostaje tylko następca: linia nadal pod adresem poprzedniczki, z jego przewoźnikiem
    _ms.sort(key=lambda m: (_first_date(m), m)); per_ = []
    for i_, m_ in enumerate(_ms):
        rx_ = routes_x[m_]; ag_ = agencies.get(rx_.get("agency_id"), {}); raw_ = rx_.get("timetable_source") or ""
        per_.append({"n": ag_.get("agency_name", ""), "url": ag_.get("agency_url", ""), "phone": ag_.get("agency_phone", ""), "email": ag_.get("agency_email", ""),
                     "raw": raw_, "src": raw_.replace("{agency_name}", ag_.get("agency_name", "")), "od": "" if i_ == 0 else _first_date(m_), "route": m_})
    CHAINS[_b] = per_
def cur_per(b_):
    per_ = CHAINS.get(b_)
    if not per_: return None
    c_ = per_[0]
    for p_ in per_:
        if not p_["od"] or p_["od"] <= TODAY_S: c_ = p_
    return c_
def pub_per(b_): return [{k: p_[k] for k in ("n", "url", "phone", "email", "src", "od")} for p_ in CHAINS.get(b_, [])]
def ag_name_of(rid): return agencies.get(routes_x.get(rid, {}).get("agency_id"), {}).get("agency_name", "")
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
        if not common and missing:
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
    for row in rows[:-1]:                                  # z ostatniego przystanku kursu nie ma odjazdu
        gi = sidx.get(row["stop_id"])
        if gi is not None and row["pickup_type"] != "1":
            eff = (row.get("stop_headsign") or "").strip() or trips[tid]["trip_headsign"]   # stop_headsign ma pierwszeństwo
            gp[gi][row["stop_id"]].append((r, d, row["departure_time"][:5], tid, sv, eff))
def top(counter): return max(counter, key=lambda h: (counter[h], -len(h)))
def azim(a, b):
    p1, p2, dl = math.radians(a[0]), math.radians(b[0]), math.radians(b[1] - a[1])
    return (math.degrees(math.atan2(math.sin(dl) * math.cos(p2), math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl))) + 360) % 360
def angdiff(a, b): return abs((a - b + 180) % 360 - 180)
def dir_bearing(sid, its):
    """Kierunek jazdy na przystanku: azymut do przystanku końcowego kursu (dzięki temu działa też na pętlach, gdzie oba kierunki
    mijają przystanek w tę samą stronę); przy bardzo bliskim końcu – do następnego (innego) przystanku."""
    sin_s = cos_s = 0.0; n_ = 0
    for x in its[:6]:
        rows_ = st[x[3]]; ix = next((i for i, rw in enumerate(rows_) if rw["stop_id"] == sid), None)
        if ix is None: continue
        end = pos[rows_[-1]["stop_id"]]; ref = azim(pos[sid], end) if hav(pos[sid], end) > 300 else None
        if ref is None:
            for j in range(ix + 1, len(rows_)):
                if hav(pos[sid], pos[rows_[j]["stop_id"]]) > 15: ref = azim(pos[sid], pos[rows_[j]["stop_id"]]); break
        if ref is None: continue
        sin_s += math.sin(math.radians(ref)); cos_s += math.cos(math.radians(ref)); n_ += 1
    return (math.degrees(math.atan2(sin_s, cos_s)) + 360) % 360 if n_ else None

near = {}
for gi, c in enumerate(groups_):
    ds = sorted((round(hav(c["_cen"], o["_cen"])), o["slug"], o["display"]) for oj, o in enumerate(groups_) if oj != gi and gp[oj])
    near[gi] = [[sl, dn, m] for m, sl, dn in ds[:5] if m <= 800]

search = []
SLUPEK_SCAL_M = 12   # [m] słupki bliżej siebie są na mapie pokazywane jako jedna kropka
for gi, c in enumerate(groups_):
    tiles_by_label = {}
    for sid, items in sorted(gp[gi].items()):
        mains, bear_ = {}, {}
        for (r, d), its in itertools.groupby(sorted(items, key=lambda x: (x[0], x[1])), key=lambda x: (x[0], x[1])):
            its = list(its); mains[(r, d)] = top(Counter(x[5] for x in its)); bear_[(r, d)] = dir_bearing(sid, its)
        # jeden słupek może obsługiwać oba kierunki jazdy (tak bywa w danych) – wtedy dzielimy go na kierunki wg azymutu do następnego przystanku
        two_way = any((r, "0") in mains and (r, "1") in mains for r, _ in mains)
        clusters = []                                              # [azymut wzorcowy, [klucze (linia, kierunek)]]
        for k in sorted(mains, key=lambda k_: (bear_[k_] is None, bear_[k_] or 0)):
            if not two_way or bear_[k] is None:
                cl0 = next((cl for cl in clusters if not any(kk[0] == k[0] for kk in cl[1])), None)
                if cl0 is None: cl0 = [bear_[k], []]; clusters.append(cl0)
                cl0[1].append(k); continue
            for cl in clusters:
                if any(kk[0] == k[0] for kk in cl[1]): continue   # dwa kierunki tej samej linii nigdy nie trafiają do jednego kafla
                if cl[0] is not None and angdiff(cl[0], bear_[k]) <= 120: cl[1].append(k); break
            else: clusters.append([bear_[k], [k]])
        for _, ks in clusters:
            tiles_by_label.setdefault("kier. " + ", ".join(sorted({mains[k] for k in ks})), []).append((sid, frozenset(ks)))
    boards, tiles, used_b = [], [], set()
    for ti, (label, ents) in enumerate(sorted(tiles_by_label.items())):
        sids = list(dict.fromkeys(sid for sid, _ in ents))
        items = [x for sid, ks in ents for x in gp[gi][sid] if (x[0], x[1]) in ks]; lines = []
        for (r, d), its in itertools.groupby(sorted(items, key=lambda x: (x[0], x[1])), key=lambda x: (x[0], x[1])):
            its = list(its); ec = Counter(x[5] for x in its); main_eff = top(ec)
            heads = sorted(ec, key=lambda h: (h != main_eff, h))
            bslug = slugify(f"{r}-{main_eff}")
            if bslug in used_b: bslug += "-" + slugify(sids[0])      # ta sama linia i kierunek na drugim słupku zespołu
            used_b.add(bslug); lines.append([r, d, bslug])
            rx = routes_x.get(r, {}); ag = agencies.get(rx.get("agency_id"), {}); secs = {}
            _cp = cur_per(r)
            if _cp: ag = {"agency_name": _cp["n"], "agency_url": _cp["url"], "agency_phone": _cp["phone"], "agency_email": _cp["email"]}; rx = dict(rx, timetable_source=_cp["raw"])
            specs = []                                           # dodatkowe tabele (arkusz SpecialTables)
            norm = its
            for si, (ttl, S, TI, od_, do_) in enumerate(spec_cfg.get(r, [])):
                rng = {d for d in WINDOW if (od_ is None or d >= od_) and (do_ is None or d <= do_)}
                cand = [x for x in its if x[4] in S or x[3] in TI]
                sp_items = [x for x in cand if act_set(x[4]) & rng] if (od_ or do_) else cand
                if not sp_items: continue
                dset = set().union(*[act_set(x[4]) for x in sp_items])
                if od_ or do_: dset &= rng
                D = sorted(set().union(*[exc[x[4]]["1"] for x in sp_items if x[4] in cal])); Dw = sorted(dset) or [d for d in D if d in WSET] or D
                specs.append((f"SP{si + 1}", ttl, S, D, Dw, sp_items))
                used_ = {id(x) for x in sp_items}
                norm = [x for x in norm if id(x) not in used_]               # kursy tylko na dni specjalne znikają ze zwykłych tabel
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
            boards.append({"slug": bslug, "route": r, "routeName": rx.get("route_long_name") or r, "rnS": (skrot(rx.get("route_long_name") or r) if skrot(rx.get("route_long_name") or r) != (rx.get("route_long_name") or r) else ""), "short": rx.get("route_short_name") or "",
                           "dir": d, "headsign": main_eff, "heads": heads, "tile": label, "tileIdx": ti, "stop_ids": sids,
                           "agency": ag.get("agency_name", ""), "agencyUrl": ag.get("agency_url", ""), "agencyPhone": ag.get("agency_phone", ""), "agencyEmail": ag.get("agency_email", ""),
                           "source": (rx.get("timetable_source") or "").replace("{agency_name}", ag.get("agency_name", "")), "agencies": pub_per(r), "sections": secs})
        tiles.append({"label": label, "stop_ids": sids, "lines": lines})
    save(f"{DANE}/grupy/{c['slug']}.json", {"slug": c["slug"], "name": c["name"], "display": c["display"], "lat": c["lat"], "lon": c["lon"],
                                           "tiles": tiles, "boards": boards, "near": near[gi]})
    _sl = []   # słupki (po jednym na kierunek), pokazywane na mapie dopiero po mocnym przybliżeniu
    for t_ in c.get("tiles", []):
        _pt = [pos[s_] for s_ in t_["stop_ids"] if s_ in pos]
        if _pt: _sl.append([round(sum(p_[0] for p_ in _pt) / len(_pt), 6), round(sum(p_[1] for p_ in _pt) / len(_pt), 6), t_["label"]])
    _m = []                                   # słupki bliższe niż SLUPEK_SCAL_M tworzą jedną kropkę (np. dwa słupki obok siebie po tej samej stronie drogi)
    for x_ in _sl:
        for y_ in _m:
            if hav((x_[0], x_[1]), (y_[0], y_[1])) < SLUPEK_SCAL_M: y_[2] += " | " + x_[2]; break
        else: _m.append(list(x_))
    _sl = _m
    if len(_sl) < 2 or max(hav((c["lat"], c["lon"]), (x_[0], x_[1])) for x_ in _sl) < 6: _sl = []
    search.append([c["slug"], c["display"], c["lat"], c["lon"], bool(boards), _sl])

# ---------- strony linii: przebieg z czasami przejazdu i kształt trasy ----------
def thin(pts, tol=3.0):
    """Upraszczanie kształtu algorytmem Douglasa–Peuckera: maks. odchylenie od oryginału ok. 3 m (zakręty zostają)."""
    if len(pts) < 3: return [[round(a_, 5), round(b_, 5)] for a_, b_ in pts]
    k_ = math.cos(math.radians(pts[0][0])); xy = [(b_ * k_ * 111320, a_ * 111320) for a_, b_ in pts]
    keep = [False] * len(pts); keep[0] = keep[-1] = True; stack = [(0, len(pts) - 1)]
    while stack:
        i_, j_ = stack.pop(); ax, ay = xy[i_]; bx, by = xy[j_]; dx, dy = bx - ax, by - ay; L_ = dx * dx + dy * dy; md, mi = -1, -1
        for m_ in range(i_ + 1, j_):
            px, py = xy[m_]; u = 0 if L_ == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L_)); d_ = math.hypot(px - ax - u * dx, py - ay - u * dy)
            if d_ > md: md, mi = d_, m_
        if md > tol: keep[mi] = True; stack += [(i_, mi), (mi, j_)]
    return [[round(pts[m_][0], 5), round(pts[m_][1], 5)] for m_ in range(len(pts)) if keep[m_]]
def secs_of(t): h_, m_, s_ = (int(x) for x in t.split(":")); return h_ * 3600 + m_ * 60 + s_
slug_of_stop = {sid: groups_[gi]["slug"] for sid, gi in sidx.items()}
trip_vkey = {}
lines_idx = []
lreg_path = os.path.splitext(A.rejestr)[0] + "-linie.json"
lreg = json.load(open(lreg_path, encoding="utf-8")) if os.path.exists(lreg_path) else {}
used_ls = set()
for r_id in sorted({t["route_id"] for t in trips.values()}):
    rx = routes_x.get(r_id, {}); ag = agencies.get(rx.get("agency_id"), {}); name = rx.get("route_long_name") or r_id
    _cp = cur_per(r_id)
    if _cp: ag = {"agency_name": _cp["n"], "agency_url": _cp["url"], "agency_phone": _cp["phone"], "agency_email": _cp["email"]}; rx = dict(rx, timetable_source=_cp["raw"])
    lslug = lreg.get(r_id)
    if not lslug or lslug in used_ls:                      # adres z nazwy relacji; przy powtórzeniu dopisujemy przewoźnika, potem id linii
        lslug = slugify(name)
        if lslug in used_ls or lslug in lreg.values(): lslug = slugify(name + " " + ag.get("agency_name", ""))
        if lslug in used_ls or lslug in lreg.values(): lslug = slugify(name + " " + r_id)
    used_ls.add(lslug); lreg[r_id] = lslug
    def clus(ids_, thr=400):            # słupki bliżej niż 400 m uznajemy za to samo miejsce (np. dwa słupki w Łodzi na początku kursu)
        ids_ = sorted(set(ids_)); par_ = {i: i for i in ids_}
        def f_(x):
            while par_[x] != x: par_[x] = par_[par_[x]]; x = par_[x]
            return x
        for a_, b_ in itertools.combinations(ids_, 2):
            if hav(pos[a_], pos[b_]) <= thr: par_[f_(b_)] = f_(a_)
        return {i: f_(i) for i in ids_}
    rt_ = [tid for tid, t in trips.items() if t["route_id"] == r_id]
    cm_ = clus([st[tid][0]["stop_id"] for tid in rt_] + [st[tid][-1]["stop_id"] for tid in rt_])
    grp = defaultdict(list)
    for tid in rt_:
        t = trips[tid]; grp[(t["direction_id"], t["trip_headsign"], cm_[st[tid][0]["stop_id"]], cm_[st[tid][-1]["stop_id"]])].append(tid)
    variants = []
    for (d, hs, o_, e_), tids in sorted(grp.items(), key=lambda kv: (kv[0][0], -len(kv[1]), kv[0][1], kv[0][2])):
        seqs = Counter(tuple(x["stop_id"] for x in st[tid]) for tid in tids)
        seq = max(sorted(seqs), key=lambda q: (seqs[q], len(q)))                      # najczęstszy ciąg przystanków w tym wariancie
        best = next(tid for tid in sorted(tids) if tuple(x["stop_id"] for x in st[tid]) == seq)
        vkey = f"{d}|{hs}|{o_}|{e_}"
        for tid in tids: trip_vkey[tid] = vkey
        rows = st[best]; t0 = secs_of(rows[0]["departure_time"])
        stl = [[x["stop_id"], stops[x["stop_id"]]["stop_name"], slug_of_stop.get(x["stop_id"], ""), round((secs_of(x["arrival_time"]) - t0) / 60),
                round(pos[x["stop_id"]][0], 5), round(pos[x["stop_id"]][1], 5)] for x in rows]
        same = [tid for tid in tids if tuple(x["stop_id"] for x in st[tid]) == seq and trips[tid].get("shape_id") in shapes]
        pool = Counter(trips[tid]["shape_id"] for tid in (same or [tid for tid in tids if trips[tid].get("shape_id") in shapes]))
        shp = sorted(shapes[max(sorted(pool), key=lambda k_: pool[k_])]) if pool else []
        _og = Counter(str(pats.get(xtrips.get(tid, {}).get("pattern_id"), {}).get("short_pattern_origin") or "").strip() for tid in tids); _og.pop("", None)   # opis początku skróconej relacji (kolumna short_pattern_origin w Patterns)
        variants.append({"key": vkey, "dir": d, "headsign": hs, "n": len(tids), "origin": (_og.most_common(1)[0][0] if _og else ""), "from": stops[seq[0]]["stop_name"], "to": stops[seq[-1]]["stop_name"], "stops": stl, "shape": thin([(a_, b_) for _, a_, b_ in shp]) if shp else []})
    save(f"{DANE}/linie/{r_id}.json", {"route": r_id, "slug": lslug, "name": name, "short": rx.get("route_short_name") or "", "agency": ag.get("agency_name", ""),
                                       "agencyUrl": ag.get("agency_url", ""), "agencyPhone": ag.get("agency_phone", ""), "agencyEmail": ag.get("agency_email", ""), "source": (rx.get("timetable_source") or "").replace("{agency_name}", ag.get("agency_name", "")), "agencies": pub_per(r_id), "variants": variants})
    lines_idx.append({"route": r_id, "slug": lslug, "name": name, "agency": ag.get("agency_name", ""), "ags": [p_["n"] for p_ in CHAINS.get(r_id, [])], "heads": list(dict.fromkeys(v["headsign"] for v in variants))})
json.dump(lreg, open(lreg_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1, sort_keys=True)
by_route = defaultdict(dict)
for tid, rows in st.items():
    t = trips[tid]; out = []
    for i, x in enumerate(rows):
        mid = 0 < i < len(rows) - 1
        fl = "w" if mid and x["pickup_type"] == "1" else "z" if mid and x["drop_off_type"] == "1" else ""
        out.append([stops[x["stop_id"]]["stop_name"], slug_of_stop.get(x["stop_id"], ""), x["departure_time"][:5], fl])
    by_route[t["route_id"]][tid] = {"h": t["trip_headsign"], "d": t["direction_id"], "sv": t["service_id"], "v": trip_vkey.get(tid, ""), "s": out, **({"ag": ag_name_of(t["route_orig"])} if t["route_id"] in CHAINS else {})}
for li_ in lines_idx:
    save(f"{DANE}/kursy/{li_['route']}.json", {"slug": li_["slug"], "name": li_["name"], "agency": li_["agency"], "trips": by_route[li_["route"]]})
save(DANE + "/linie.json", sorted(lines_idx, key=lambda x: (x["agency"].lower(), x["name"].lower())))

wbr = openpyxl.load_workbook(os.path.join(A.raporty, "raport.xlsx")); wsr = wbr["1 Legendy"]
KOM_ERR, kom = [], []

# ---------- kategorie komunikatów: kategoria (z Excela) -> kolor karty + etykieta ----------
# kolory: utrudnienie = czerwony, zmiana = żółty, pozytywny = zielony, informacja = niebieski
_KATEG = {
    "remont": ("utrudnienie", "Remont i objazd"), "objazd": ("utrudnienie", "Remont i objazd"), "utrudnienie": ("utrudnienie", "Utrudnienia"),
    "zawieszenie": ("utrudnienie", "Linia nie kursuje"), "zawieszona": ("utrudnienie", "Linia nie kursuje"),
    "likwidacja": ("utrudnienie", "Likwidacja linii"),
    "zmiana_rozkladu": ("zmiana", "Zmiana rozkładu"), "zmiana": ("zmiana", "Zmiana rozkładu"), "rozklad": ("zmiana", "Zmiana rozkładu"),
    "powrot": ("pozytywny", "Powrót po remoncie"), "po_remoncie": ("pozytywny", "Powrót po remoncie"),
    "nowa_linia": ("pozytywny", "Nowa linia"), "nowa": ("pozytywny", "Nowa linia"),
    "wiecej_kursow": ("pozytywny", "Dodatkowe kursy"), "dodatkowe_kursy": ("pozytywny", "Dodatkowe kursy"), "pozytywny": ("pozytywny", "Dobra wiadomość"),
    "okresowy": ("informacja", "Rozkład okresowy"), "rozklad_okresowy": ("informacja", "Rozkład okresowy"), "swieta": ("informacja", "Rozkład okresowy"), "wakacje": ("informacja", "Rozkład okresowy"),
    "informacja": ("informacja", ""),
}
def _knorm(v):
    k = unicodedata.normalize("NFKD", str(v or "informacja").strip().lower().replace("ł", "l")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", k).strip("_") or "informacja"
for _v in list(_KATEG.values()):                    # pełne etykiety (np. „Powrót po remoncie”) też są rozpoznawane
    if _v[1]: _KATEG.setdefault(_knorm(_v[1]), _v)
def _kat(v, kid):
    k = _knorm(v)
    if k in _KATEG: return _KATEG[k]
    KOM_ERR.append((kid, "nieznana kategoria „" + str(v) + "” (użyto: informacja); dozwolone: " + ", ".join(sorted(_KATEG)), "")); return _KATEG["informacja"]

route_ci = {r_.lower(): r_ for r_ in {t_["route_id"] for t_ in trips.values()}}
for _r in BASE: route_ci.setdefault(_r.lower(), _base(_r))        # komunikat może wskazywać także trasę-kontynuację
gname_ci = {c_["name"].lower(): c_["slug"] for c_ in groups_}; gslugs = {c_["slug"] for c_ in groups_}
for r_ in sh("Komunikaty"):
    ttl_, body_ = str(r_.get("tytul") or "").strip(), str(r_.get("tresc") or "").strip()
    if not ttl_ and not body_: continue
    kid_ = str(r_.get("id") or "").strip() or slugify(ttl_)
    lines_, stops_ = [], []
    for x_ in re.split(r"[;,]", str(r_.get("linie") or "")):
        x_ = x_.strip()
        if not x_: continue
        if x_.lower() in route_ci: lines_.append(route_ci[x_.lower()])
        else: KOM_ERR.append((kid_, "linia", x_))
    for x_ in str(r_.get("przystanki") or "").split(";"):             # nazwy przystanków (lub adresy stron) oddzielone średnikiem
        x_ = x_.strip()
        if not x_: continue
        sl_ = gname_ci.get(x_.lower()) or (x_ if x_ in gslugs else None)
        if sl_: stops_.append(sl_)
        else: KOM_ERR.append((kid_, "przystanek", x_))
    if (str(r_.get("linie") or "").strip() or str(r_.get("przystanki") or "").strip()) and not (lines_ or stops_):
        KOM_ERR.append((kid_, "wiersz pominięty: żadna linia ani przystanek nie została rozpoznana", "")); continue
    kom.append({"id": kid_, "tytul": ttl_, "tresc": body_, "od": pdate(r_.get("od")) or "", "do": pdate(r_.get("do")) or "", "linie": lines_, "przystanki": stops_,
                "typ": _kat(r_.get("typ"), kid_)[0], "kat": _kat(r_.get("typ"), kid_)[1], "start": str(r_.get("na_start") or "").strip().lower() in ("tak", "t", "1", "true", "yes"), "link": str(r_.get("link") or "").strip()})
save(DANE + "/komunikaty.json", sorted(kom, key=lambda k_: (k_["od"] or "0", k_["id"]), reverse=True))
for kid_, kind_, x_ in KOM_ERR: wsr.append(["BŁĄD W ARKUSZU Komunikaty", "", "", "", x_, "", "", "", f"komunikat „{kid_}”: {('nie znaleziono (' + kind_ + ')') if x_ else kind_}"])
ovl_ = defaultdict(list)
for tid_, rows_ in st.items():
    t_ = trips[tid_]; ovl_[(t_["route_id"], t_["direction_id"], t_["trip_headsign"], rows_[0]["stop_id"], rows_[0]["departure_time"][:5])].append(tid_)
for (r_, d_, h_, s0_, tm_), ids_ in sorted(ovl_.items()):
    if len(ids_) < 2: continue
    cnt_ = Counter(dd_ for x_ in ids_ for dd_ in act_set(trips[x_]["service_id"])); days_ = sorted(dd_ for dd_, c_ in cnt_.items() if c_ > 1)
    if days_: wsr.append(["KURSY NAKŁADAJĄ SIĘ W TYM SAMYM DNIU (duplikat w feedzie)", r_, d_, "", f"{tm_} → {h_}", len(ids_), ids_[0], "", "usługi: " + ", ".join(sorted({trips[x_]["service_id"] for x_ in ids_})) + " | dni: " + ", ".join(ranges(days_, set(range(7))))])
cover_ = defaultdict(set); cfg_has_range = set()
for rid_, lst_ in spec_cfg.items():
    for ttl_, S_, TI_, od_, do_ in lst_:
        rng_ = {d for d in WINDOW if (od_ is None or d >= od_) and (do_ is None or d <= do_)}
        for sv_ in S_:
            cover_[sv_] |= rng_
            if od_ or do_: cfg_has_range.add(sv_)
for sv_ in sorted(cfg_has_range):
    unc_ = sorted(act_set(sv_) - cover_[sv_])
    if unc_: wsr.append(["DNI USŁUGI SPECJALNEJ POZA ZAKRESAMI TABEL (SpecialTables)", "", "", "", sv_, len(unc_), "", "", "dni bez tabeli: " + ", ".join(ranges(unc_, set(range(7))))])
zip_routes_ = {t_["route_id"] for t_ in trips.values()}
for tid_, t_ in sorted(trips.items()):
    xr_ = xtrips.get(tid_)
    if not xr_: wsr.append(["NIEZGODNOŚĆ XLSX ↔ ZIP", t_["route_id"], t_["direction_id"], "", tid_, "", tid_, "", "kurs jest w ZIP, brak w arkuszu Trips"]); continue
    if str(xr_.get("service_id")) != t_["service_id"]: wsr.append(["NIEZGODNOŚĆ XLSX ↔ ZIP", t_["route_id"], t_["direction_id"], "", tid_, "", tid_, "", f"service_id: XLSX={xr_.get('service_id')} / ZIP={t_['service_id']}"])
    px_ = pats.get(xr_.get("pattern_id"))
    if not px_: wsr.append(["NIEZGODNOŚĆ XLSX ↔ ZIP", t_["route_id"], t_["direction_id"], "", tid_, "", tid_, "", f"pattern_id z arkusza Trips ({xr_.get('pattern_id')}) nie istnieje w Patterns"])
    else:
        if _base(str(px_.get("route_id"))) != t_["route_id"] or str(px_.get("direction_id")) != t_["direction_id"] or str(px_.get("trip_headsign")) != t_["trip_headsign"]:
            wsr.append(["NIEZGODNOŚĆ XLSX ↔ ZIP", t_["route_id"], t_["direction_id"], "", tid_, "", tid_, "", f"wzorzec {xr_.get('pattern_id')} (XLSX: {px_.get('route_id')} / {px_.get('direction_id')} / {px_.get('trip_headsign')}) ≠ kurs w ZIP ({t_['route_id']} / {t_['direction_id']} / {t_['trip_headsign']})"])
for tid_, x_ in sorted(xtrips.items()):
    px_ = pats.get(x_.get("pattern_id"))
    if tid_ not in trips and px_ and _base(str(px_.get("route_id"))) in zip_routes_: wsr.append(["NIEZGODNOŚĆ XLSX ↔ ZIP", px_.get("route_id"), px_.get("direction_id"), "", tid_, "", tid_, "", "kurs jest w arkuszu Trips, brak w ZIP"])
last_bad, first_bad = defaultdict(list), defaultdict(list)
for tid_, rows_ in st.items():
    if rows_[-1]["pickup_type"] != "1": last_bad[trips[tid_]["route_id"]].append((tid_, stops[rows_[-1]["stop_id"]]["stop_name"]))
    if rows_[0]["drop_off_type"] != "1": first_bad[trips[tid_]["route_id"]].append((tid_, stops[rows_[0]["stop_id"]]["stop_name"]))
for r_, lst_ in sorted(last_bad.items()): wsr.append(["OSTATNI PRZYSTANEK Z ODJAZDEM (pickup_type ≠ 1)", r_, "", "", lst_[0][1], len(lst_), lst_[0][0], "", "ustaw pickup_type=1 na ostatnim przystanku (strona i tak pomija odjazdy z ostatniego przystanku kursu)"])
for r_, lst_ in sorted(first_bad.items()): wsr.append(["PIERWSZY PRZYSTANEK Z WYSIADANIEM (drop_off_type ≠ 1)", r_, "", "", lst_[0][1], len(lst_), lst_[0][0], "", "ustaw drop_off_type=1 na pierwszym przystanku kursu"])
for rid_, ttl_, x_, msg_ in SPEC_ERR:
    wsr.append(["BŁĄD W ARKUSZU SpecialTables", rid_, "", "", x_, "", "", "", f"„{ttl_}”: {msg_}"])
for (r_, d_, T_, txt_), (sym_, svs_, tid_) in sorted(AUTO_CAL.items()):
    wsr.append(["LEGENDA AUTOMATYCZNA (kalendarz)", r_, d_, T_, ", ".join(sorted(svs_)), len(svs_), tid_, sym_, txt_])
for (r_, d_, T_, tids_), (disp_, tm_, sy_) in sorted(DUPV.items()):
    wsr.append(["TA SAMA GODZINA, RÓŻNE SYMBOLE TRASY", r_, d_, T_, f"{tm_} ({disp_})", len(tids_), tids_[0], "", "symbole: " + " / ".join(sy_)])
wsr.auto_filter.ref = wsr.dimensions
def seg_d(p, a, b):
    k_ = math.cos(math.radians(p[0])); ax, ay, bx, by, px, py = a[1] * k_, a[0], b[1] * k_, b[0], p[1] * k_, p[0]
    dx, dy = bx - ax, by - ay; L_ = dx * dx + dy * dy; u = 0 if L_ == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L_))
    return math.hypot(px - ax - u * dx, py - ay - u * dy) * 111320
shape_trip = {}
for tid_, t_ in trips.items():
    if t_.get("shape_id") and t_["shape_id"] not in shape_trip: shape_trip[t_["shape_id"]] = tid_
n_by_shape = Counter(t_.get("shape_id") for t_ in trips.values())
osm = lambda p_: f"https://www.openstreetmap.org/?mlat={p_[0]:.5f}&mlon={p_[1]:.5f}#map=17/{p_[0]:.5f}/{p_[1]:.5f}"
ws4 = wbr.create_sheet("4 Trasy (shapes)")
ws4.append(["Typ", "Linia", "shape_id / wariant", "Kursów", "Punktów", "Długość [km]", "Mediana odcinka [m]", "Najdłuższy odcinek [m]", "Odcinków >300 m", "Najdłuższy odcinek na mapie", "Przystanki >50 m od trasy", "Zawrócenia (>150°)", "Pierwsze zawrócenie na mapie"])
for sid_, pts_ in sorted(shapes.items()):
    ll_ = [(a_, b_) for _, a_, b_ in sorted(pts_)]
    if len(ll_) < 2: continue
    segs_ = [(hav(a_, b_), a_, b_) for a_, b_ in zip(ll_, ll_[1:])]; lens_ = sorted(x[0] for x in segs_); mx_ = max(segs_, key=lambda x: x[0])
    tid_ = shape_trip.get(sid_); far_ = ""
    if tid_: far_ = sum(1 for x_ in st[tid_] if min(seg_d(pos[x_["stop_id"]], a_, b_) for a_, b_ in zip(ll_, ll_[1:])) > 50)
    def brg(a_, b_): return math.degrees(math.atan2((b_[1] - a_[1]) * math.cos(math.radians(a_[0])), b_[0] - a_[0])) % 360
    spikes_ = [b_ for a_, b_, c_ in zip(ll_, ll_[1:], ll_[2:]) if min(hav(a_, b_), hav(b_, c_)) < 80 and hav(a_, b_) > 1 and hav(b_, c_) > 1 and abs((brg(a_, b_) - brg(b_, c_) + 180) % 360 - 180) > 150]
    ws4.append(["KSZTAŁT", trips[tid_]["route_id"] if tid_ else "", sid_, n_by_shape.get(sid_, 0), len(ll_), round(sum(lens_) / 1000, 1), round(lens_[len(lens_) // 2]),
                round(mx_[0]), sum(1 for x in lens_ if x > 300), osm(((mx_[1][0] + mx_[2][0]) / 2, (mx_[1][1] + mx_[2][1]) / 2)), far_, len(spikes_), osm(spikes_[0]) if spikes_ else ""])
grp_ = defaultdict(list)
for tid_, t_ in trips.items(): grp_[(t_["route_id"], t_["direction_id"], t_["trip_headsign"])].append(t_)
for (r_, d_, h_), ts_ in sorted(grp_.items()):
    if not any(t_.get("shape_id") in shapes for t_ in ts_): ws4.append(["BRAK KSZTAŁTU (na mapie łamana między przystankami)", r_, f"{d_}|{h_}", len(ts_), "", "", "", "", "", "", "", "", ""])
for c_ in ws4[1]: c_.font = Font(name="Arial", bold=True, color="FFFFFF"); c_.fill = PatternFill("solid", fgColor="0B6B78")
for col_ in ws4.columns: ws4.column_dimensions[col_[0].column_letter].width = min(max(max((len(str(c.value)) for c in col_ if c.value is not None), default=8) + 2, 10), 60)
ws4.freeze_panes = "A2"; ws4.auto_filter.ref = ws4.dimensions
# ---------- arkusz 5: zespoły złożone z jednego słupka (nie udało się z niczym powiązać) ----------
ws5 = wbr.create_sheet("5 Zespoły 1-słupkowe")
ws5.append(["Typ", "Przystanek", "adres (slug)", "stop_id", "Linie i kierunki", "Inne słupki tej nazwy", "Najbliższy słupek tej nazwy [m]", "Najbliższy słupek INNEJ nazwy", "Mapa (OSM)", "Podpowiedź"])
_pr = {"KANDYDAT DO PARY (ta sama nazwa, tylko dalej niż próg)": 0, "MOŻLIWA PARA POD INNĄ NAZWĄ (blisko)": 1, "INNY SŁUPEK TEJ NAZWY JEST DALEKO": 2, "BLISKO, RÓŻNY NUMER ADRESOWY (zapewne celowo osobne)": 3, "JEDYNY SŁUPEK O TEJ NAZWIE (pętla, jeden kierunek?)": 4}
_rows5 = []
for c_ in groups_:
    if len(c_["stop_ids"]) != 1 or c_.get("manual"): continue
    s_ = c_["stop_ids"][0]; p_ = pos[s_]
    same = sorted((hav(p_, pos[o_]), o_) for o_ in byname[c_["name"]] if o_ != s_)
    _base = lambda n_: re.sub(r"\s+", " ", re.sub(r"\d+\w*", "", n_)).strip(" ,-").lower()
    other = min(((hav(p_, pos[o_]), o_) for o_ in used if stops[o_]["stop_name"] != c_["name"] and hav(p_, pos[o_]) <= 80), default=None)
    _num = bool(other) and _base(stops[other[1]]["stop_name"]) == _base(c_["name"])
    if other and not _num and difflib.SequenceMatcher(None, _base(stops[other[1]]["stop_name"]), _base(c_["name"])).ratio() < .7: other = None
    if same and same[0][0] <= 600: typ_, hint_ = "KANDYDAT DO PARY (ta sama nazwa, tylko dalej niż próg)", "jeśli to dwie strony tej samej drogi: dodaj oba stop_id do arkusza StopGroups"
    elif _num: typ_, hint_ = "BLISKO, RÓŻNY NUMER ADRESOWY (zapewne celowo osobne)", "przystanki nazwane numerem domu – bez działania, chyba że to ten sam słupek"
    elif other and not same: typ_, hint_ = "MOŻLIWA PARA POD INNĄ NAZWĄ (blisko)", "sprawdź, czy to ten sam przystanek zapisany inaczej (poprawić nazwę w stops.txt lub StopGroups)"
    elif same: typ_, hint_ = "INNY SŁUPEK TEJ NAZWY JEST DALEKO", "zwykle dwie różne miejscowości o tej samej nazwie – bez działania"
    else: typ_, hint_ = "JEDYNY SŁUPEK O TEJ NAZWIE (pętla, jeden kierunek?)", "zwykle pętla lub przystanek jednokierunkowy – bez działania, chyba że brakuje drugiego słupka"
    lin_ = "; ".join(sorted({f"{(routes.get(r_, {}).get('route_short_name') or r_) if 'routes' in globals() else r_} → {h_}" for t_ in c_["tiles"] for r_, d_, h_ in t_["lines"]})) or "tylko wysiadanie / koniec kursów"
    _rows5.append([typ_, c_["name"], c_["slug"], s_, lin_, len(same), f"{same[0][0]:.0f} ({same[0][1]})" if same else "", f"{other[0]:.0f} m: {stops[other[1]]['stop_name']}" if other else "", osm(p_), hint_])
for r_ in sorted(_rows5, key=lambda r: (_pr[r[0]], r[1])): ws5.append(r_)
for c_ in ws5[1]: c_.font = Font(name="Arial", bold=True, color="FFFFFF"); c_.fill = PatternFill("solid", fgColor="0B6B78")
for col_ in ws5.columns: ws5.column_dimensions[col_[0].column_letter].width = min(max(max((len(str(c.value)) for c in col_ if c.value is not None), default=8) + 2, 10), 60)
ws5.freeze_panes = "A2"; ws5.auto_filter.ref = ws5.dimensions
_c5 = Counter(r[0] for r in _rows5)
for _b, _per in CHAINS.items():
    print(f"Linia ciągła {_b}: " + " → ".join(f"{p_['n']} ({p_['route']}{', od ' + p_['od'] if p_['od'] else ''})" for p_ in _per))
for _w in CHAIN_WARN: print("UWAGA kontynuacja_z:", _w)
print(f"Zespoły 1-słupkowe: {len(_rows5)} z {len(groups_)} (arkusz '5 Zespoły 1-słupkowe' w raporcie):", dict(_c5))
wbr.save(os.path.join(A.raporty, "raport.xlsx"))
save(DANE + "/stop-groups.json", [{k: v for k, v in c.items() if k != "_cen"} for c in groups_])
save(DANE + "/przystanki.json", sorted(search, key=lambda x: x[1].lower()))
save(DANE + "/kalendarz.json", {s_: {"d": "".join(cal[s_][x] for x in DAYS), "od": cal[s_]["start_date"], "do": cal[s_]["end_date"],
                                     "a": sorted(exc[s_]["1"]), "r": sorted(exc[s_]["2"])} for s_ in cal})
save(DANE + "/meta.json", {"wersja": finfo.get("feed_version", ""), "od": finfo.get("feed_start_date", ""), "do": finfo.get("feed_end_date", ""),
                           "kontakt": finfo.get("feed_contact_email", ""), "zbudowano": today.isoformat(),
                           "linii": len(lines_idx), "przewoznikow": len({a_ for l_ in lines_idx for a_ in ([l_["agency"]] + l_.get("ags", []))} - {""}), "zespolow": len(groups_), "slupkow": len(used), "kursow": len(trips)})
NOTICE = "pojazdy mogą kursować według specjalnego rozkładu jazdy. Wiążące są komunikaty przewoźnika."
y_lo = min(today.year, int((finfo.get("feed_start_date") or str(today.year))[:4])); y_hi = int(feed_end[:4]) + 1
notices, covered = {}, set()
def add_notice(od, do, ctx):
    notices[(od.strftime("%Y%m%d"), do.strftime("%Y%m%d"))] = {"tekst": f"{ctx} {NOTICE}", "tab": ""}
    d_ = od
    while d_ <= do: covered.add(d_); d_ += dt.timedelta(1)
for y_ in range(y_lo - 1, y_hi + 1):
    e0 = easter(y_)
    add_notice(dt.date(y_, 12, 23), dt.date(y_ + 1, 1, 2), "W okresie świąteczno-noworocznym")
    add_notice(e0 - dt.timedelta(2), e0 + dt.timedelta(1), "W okresie Świąt Wielkanocnych")
    add_notice(dt.date(y_, 5, 1), dt.date(y_, 5, 3), "W długi majowy weekend (1–3 maja)")
    add_notice(e0 + dt.timedelta(60), e0 + dt.timedelta(63), "W długi weekend Bożego Ciała")
for y_ in range(y_lo - 1, y_hi + 1):
    d_ = dt.date(y_, 1, 1)
    while d_.year == y_:
        if is_holiday(d_) and d_ not in covered: add_notice(d_, d_, "W święta i dni wolne od pracy")
        d_ += dt.timedelta(1)
custom_ = set()
for r_ in sh("HolidayNotices"):                      # własne treści: od | do | tekst | tabliczka
    od_, do_ = pdate(r_.get("od")), pdate(r_.get("do") or r_.get("od"))
    if not od_ or not do_: continue
    txt_, tab_ = str(r_.get("tekst") or "").strip(), str(r_.get("tabliczka") or "").strip()
    over_ = [k_ for k_ in notices if k_ not in custom_ and k_[0] <= do_ and k_[1] >= od_]          # domyślne okresy nachodzące na ten zakres
    if txt_:                                         # własny tekst zastępuje domyślne okresy, na które nachodzi
        for k_ in over_: del notices[k_]
        notices[(od_, do_)] = {"tekst": txt_, "tab": tab_}; custom_.add((od_, do_))
    elif tab_:                                       # sam tekst „tabliczka”: osobny wpis na ten zakres (zwykłe komunikaty okresów zostają)
        notices.setdefault((od_, do_), {"tekst": "", "tab": ""})["tab"] = tab_; custom_.add((od_, do_))
save(DANE + "/swieta.json", [{"od": k[0], "do": k[1], "tekst": v["tekst"], "tab": v["tab"]} for k, v in sorted(notices.items())])
print(f"Model strony: {len(groups_)} zespołów, {len(lines_idx)} linii -> {DANE}/")
