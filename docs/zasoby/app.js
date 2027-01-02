(function () {
  const root = document.documentElement.dataset.root || "";
  const $ = (s, e = document) => e.querySelector(s), $$ = (s, e = document) => [...e.querySelectorAll(s)];
  const TZ = "Europe/Warsaw";
  const fmt = new Intl.DateTimeFormat("sv-SE", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  function now() {
    const o = {}; fmt.formatToParts(new Date()).forEach(p => o[p.type] = p.value);
    return { ymd: o.year + o.month + o.day, min: (+o.hour % 24) * 60 + +o.minute, hh: String(+o.hour % 24).padStart(2, "0"), mm: o.minute };
  }
  const utc = ymd => Date.UTC(+ymd.slice(0, 4), +ymd.slice(4, 6) - 1, +ymd.slice(6, 8));
  const ymdOf = ms => { const d = new Date(ms); return "" + d.getUTCFullYear() + String(d.getUTCMonth() + 1).padStart(2, "0") + String(d.getUTCDate()).padStart(2, "0"); };
  const addDays = (ymd, n) => ymdOf(utc(ymd) + n * 864e5);
  const dow = ymd => new Date(utc(ymd)).getUTCDay();                       // 0 = niedziela
  const short = ymd => +ymd.slice(6, 8) + "." + +ymd.slice(4, 6);
  const shortZ = ymd => ymd.slice(6, 8) + "." + ymd.slice(4, 6);
  const iso = ymd => ymd.slice(0, 4) + "-" + ymd.slice(4, 6) + "-" + ymd.slice(6, 8);
  const WD = ["niedz.", "pon.", "wt.", "śr.", "czw.", "pt.", "sob."];
  const WDL = ["niedziela", "poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota"];
  const MON = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września", "października", "listopada", "grudnia"];
  // dni ustawowo wolne od pracy (razem z Wigilią) -> traktowane jak niedziela
  function easter(y) {
    const a = y % 19, b = Math.floor(y / 100), c = y % 100, d = Math.floor(b / 4), e = b % 4, f = Math.floor((b + 8) / 25), g = Math.floor((b - f + 1) / 3),
      h = (19 * a + b - d - g + 15) % 30, i = Math.floor(c / 4), k = c % 4, l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451), n = h + l - 7 * m + 114;
    return Date.UTC(y, Math.floor(n / 31) - 1, n % 31 + 1);
  }
  const holC = {};
  function isHoliday(ymd) {
    const y = +ymd.slice(0, 4);
    if (!holC[y]) { const s = new Set(); [[1, 1], [1, 6], [5, 1], [5, 3], [8, 15], [11, 1], [11, 11], [12, 24], [12, 25], [12, 26]].forEach(([m, d]) => s.add(ymdOf(Date.UTC(y, m - 1, d)))); const e0 = easter(y); [0, 1, 49, 60].forEach(k => s.add(ymdOf(e0 + k * 864e5))); holC[y] = s; }
    return holC[y].has(ymd);
  }
  const dayType = ymd => isHoliday(ymd) || dow(ymd) === 0 ? "ND" : dow(ymd) === 6 ? "SB" : "RB";
  function active(sv, ymd, cal) {
    const c = cal[sv]; if (!c) return false;
    if (c.a.includes(ymd)) return true;
    if (c.r.includes(ymd) || ymd < c.od || ymd > c.do) return false;
    return c.d[(dow(ymd) + 6) % 7] === "1";
  }
  const addMonth = ymd => { let y = +ymd.slice(0, 4), m = +ymd.slice(4, 6) + 1, d = +ymd.slice(6, 8); if (m > 12) { m = 1; y++; } d = Math.min(d, new Date(Date.UTC(y, m, 0)).getUTCDate()); return "" + y + String(m).padStart(2, "0") + String(d).padStart(2, "0"); };
  const activeAny = (svs, ymd, cal) => svs.some(s => active(s, ymd, cal));
  const getJSON = u => fetch(root + u).then(r => { if (!r.ok) throw new Error(u); return r.json(); });
  const mins = t => +t.slice(0, 2) * 60 + +t.slice(3, 5);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const norm = s => s.toLowerCase().replace(/ł/g, "l").normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  const serverMsg = el => { el.innerHTML = '<p class="small">Nie udało się wczytać danych. Otwórz stronę przez serwer (np. python -m http.server), a nie jako plik.</p>'; };

  // ---------- komunikat o świętach: słownik okresów (dane/swieta.json), pojawia się przy każdej zmianie dnia lub linii ----------
  function festBanner(el, okBtn, withTab) {
    let dismissed = "";
    okBtn.onclick = () => { dismissed = el.dataset.key || ""; el.hidden = true; };
    return (days, sw) => {
      const ts = [...new Set(sw.filter(x => days.some(d => d >= x.od && d <= x.do)).flatMap(x => [x.tekst, withTab ? x.tab : ""]).filter(Boolean))], key = days.join(",") + "|" + ts.join("|");
      el.dataset.key = key; $(".txt", el).innerHTML = ts.map(esc).join("<br>"); el.hidden = !ts.length || key === dismissed;
    };
  }

  // ---------- panel szczegółów kursu (godziny na kolejnych przystankach) ----------
  const dlg = $("#kurs");
  if (dlg) { $("#kurs-x").onclick = () => dlg.close(); dlg.addEventListener("click", e => { if (e.target === dlg) dlg.close(); }); }
  async function openTrip(route, tidsStr, o) {
    if (!dlg) return;
    let cal, d; try { [cal, d] = await Promise.all([getJSON("dane/kalendarz.json"), getJSON("dane/kursy/" + route + ".json")]); } catch (e) { return; }
    const tids = tidsStr.split(" "), ymd = o.ymd || now().ymd, n = now();
    const tid = tids.find(t => d.trips[t] && active(d.trips[t].sv, ymd, cal)) || tids[0], t = d.trips[tid]; if (!t) return;
    const run = active(t.sv, ymd, cal), isToday = ymd === n.ymd, first = mins(t.s[0][2]), last = mins(t.s[t.s.length - 1][2]);
    let st = "";
    if (!run) st = "Ten kurs nie odbywa się w dniu " + WD[dow(ymd)] + " " + shortZ(ymd) + "." + ymd.slice(0, 4) + ".";
    else if (isToday) {
      if (n.min < first) st = "Jeszcze nie odjechał (odjazd o " + t.s[0][2] + ")";
      else if (n.min > last) st = "Kurs zakończony";
      else { let i = 0; t.s.forEach((s, k) => { if (mins(s[2]) <= n.min) i = k; }); st = i + 1 < t.s.length ? "W trakcie: między „" + t.s[i][0] + "” a „" + t.s[i + 1][0] + "” (pozycja szacowana według rozkładu)" : "Kurs dojeżdża do końca trasy"; }
    } else st = "Kurs w dniu " + WD[dow(ymd)] + " " + shortZ(ymd) + "." + ymd.slice(0, 4);
    $("#kurs-tyt").textContent = d.name + " → " + t.h;
    const rows = t.s.map(([name, slug, time, fl]) => `<li class="${run && isToday && mins(time) < n.min ? "past " : ""}${slug && slug === o.here ? "here" : ""}"><time>${time}</time><span class="kor" aria-hidden="true"></span><span class="nm">${esc(name)}${fl === "w" ? " <em>(tylko wysiadanie)</em>" : fl === "z" ? " <em>(tylko wsiadanie)</em>" : ""}</span></li>`).join("");
    const link = `${root}linia/${d.slug}/#` + (t.v ? `v=${encodeURIComponent(t.v)}&` : "") + `d=${t.d}&h=${encodeURIComponent(t.h)}&p=${o.here || ""}`;
    $("#kurs-przew").textContent = t.ag || d.agency || ""; const stEl = $("#kurs-st"); stEl.textContent = st; stEl.className = !run ? "nie" : (isToday && n.min >= first && n.min <= last) ? "jedzie" : "";
    $("#kurs-body").innerHTML = `<ol class="przebieg">${rows}</ol>`; $("#kurs-body").scrollTop = 0;
    $("#kurs-linki").innerHTML = `<a href="${link}">Przebieg linii i mapa trasy</a>${o.bslug ? ` · <a href="${root}przystanek/${o.group}/${o.bslug}/">Pełny rozkład na tym przystanku</a>` : ""}`;
    if (!dlg.open) dlg.showModal(); const h = $(".przebieg .here", dlg); if (h) h.scrollIntoView({ block: "center" });
  }

  // ---------- wspólne: odjazdy zespołu przystanków (strona przystanku i ulubione) ----------
  // dla danego dnia bierzemy tylko bloki właściwego typu (oraz tabelę specjalną, jeśli dzień jest z jej listy), a kursy o tej samej godzinie i kierunku liczymy raz
  const secsFor = (b, ymd) => {
    const out = []; Object.entries(b.sections).forEach(([k, s]) => { if (k.startsWith("SP")) { if ((s.dates || []).includes(ymd)) out.push(s); } else if (k === dayType(ymd)) out.push(s); });
    return out.length ? out : Object.entries(b.sections).filter(([k]) => !k.startsWith("SP")).map(x => x[1]);
  };
  const itemsOn = (g, ymd, cal, ok) => {
    const seen = new Set(), items = [];
    g.boards.forEach(b => {
      if (!ok(b)) return;
      secsFor(b, ymd).forEach(s => s.deps.forEach(d => {
        if (!activeAny(d[3], ymd, cal)) return; const key = b.slug + "|" + d[0] + "|" + d[4]; if (seen.has(key)) return; seen.add(key);
        items.push({ t: mins(d[0]), time: d[0], b, tids: d[1].join(" "), head: b.heads[d[4]], day: ymd });
      }));
    });
    return items.sort((a, b) => a.t - b.t);
  };
  const upcoming = (g, cal, n, ok, need) => {
    let items = []; const days = [];
    for (let k = 0; k <= 14; k++) {
      const ymd = addDays(n.ymd, k); days.push(ymd); const lbl = k === 0 ? null : k === 1 ? "jutro" : WD[dow(ymd)] + " " + shortZ(ymd);
      items = items.concat(itemsOn(g, ymd, cal, ok).map(i => ({ ...i, off: k * 1440, lbl })));
      if (k >= 1 && items.filter(i => i.t + i.off >= n.min).length >= need) break;
    }
    return { items, days, first: items.findIndex(i => i.t + i.off >= n.min) };
  };
  // przewoźnik obowiązujący w danym dniu (linia może zmienić przewoźnika: b.agencies = okresy od daty "od")
  const agAt = (b, ymd) => { const ps = b.agencies; if (!ps || ps.length < 2) return b.agency; let c = ps[0]; ps.forEach(p => { if (!p.od || p.od <= ymd) c = p; }); return c.n; };
  const agNow = b => agAt(b, now().ymd);
  // skrócona nazwa linii (słownik skrótów z generatora) tylko gdy pełna jest dłuższa niż mieści etykieta przy tej szerokości ekranu
  const pillMax = () => Math.floor((Math.min(window.innerWidth, 720) - 150) / 9);
  const pillName = b => b.rnS && b.routeName.length > pillMax() ? b.rnS : b.routeName;
  const rowHtml = (i, n, off, dayLbl) => {
    const t = i.t + off, diff = t - n.min;
    const big = off === 0 && dayLbl === null ? (diff < 0 ? i.time : diff === 0 ? "teraz" : diff < 60 ? "za " + diff + " min" : i.time) : i.time;
    const small = (off === 0 && dayLbl === null && diff > 0 && diff < 60 ? i.time : "") + (off > 0 ? " " + (dayLbl || "jutro") : "");
    const past = dayLbl === null && off === 0 && diff < 0, soon = dayLbl === null && off === 0 && diff >= 0 && diff <= 15;
    return `<button type="button" class="odj ${past ? "past" : ""}${soon ? "soon" : ""}" data-route="${esc(i.b.route)}" data-tr="${esc(i.tids)}" data-day="${i.day}" data-b="${esc(i.b.slug)}"><span><span class="pill">${esc(pillName(i.b))}</span>${agAt(i.b, i.day) ? '<span class="przew">' + esc(agAt(i.b, i.day)) + "</span>" : ""}</span><span class="cz"><b>${big}</b><i>${small}</i></span><span class="kier">→ ${esc(i.head)}</span></button>`;
  };

  // ---------- ulubione (zapisywane tylko w tej przeglądarce) i udostępnianie ----------
  const geoMsg = err => !err || err.code === 1 ? "Brak zgody na lokalizację. W Chrome dotknij ikony obok adresu strony (lub ⋮ → Informacje → Ustawienia witryny) → Lokalizacja → Zezwalaj, a potem odśwież stronę."
    : err.code === 2 ? "Telefon nie może ustalić pozycji. Włącz lokalizację (GPS) w szybkich ustawieniach Androida i spróbuj ponownie."
    : "Ustalenie pozycji trwa zbyt długo. Wyjdź na otwartą przestrzeń i spróbuj jeszcze raz.";
  const FAV = "qbx-ulubione";
  const favGet = () => { try { const f = JSON.parse(localStorage.getItem(FAV) || "null") || {}; return { s: f.s || [], t: f.t || [], l: f.l || [] }; } catch (e) { return { s: [], t: [], l: [] }; } };
  const favSave = f => { try { localStorage.setItem(FAV, JSON.stringify(f)); } catch (e) {} };
  const favHas = (f, el) => { const k = el.dataset.fav; return k === "s" ? f.s.includes(el.dataset.g) : k === "t" ? f.t.some(x => x[0] === el.dataset.g && x[1] === el.dataset.b) : f.l.includes(el.dataset.l); };
  $$("[data-fav]").forEach(el => {
    const draw = () => { const on = favHas(favGet(), el); el.setAttribute("aria-pressed", String(on)); el.textContent = on ? "★ W ulubionych" : "☆ Dodaj do ulubionych"; }; draw();
    el.addEventListener("click", () => {
      const f = favGet(), k = el.dataset.fav, has = favHas(f, el);
      if (k === "s") f.s = has ? f.s.filter(x => x !== el.dataset.g) : f.s.concat(el.dataset.g);
      else if (k === "t") f.t = has ? f.t.filter(x => !(x[0] === el.dataset.g && x[1] === el.dataset.b)) : f.t.concat([[el.dataset.g, el.dataset.b]]);
      else f.l = has ? f.l.filter(x => x !== el.dataset.l) : f.l.concat(el.dataset.l);
      favSave(f); draw();
    });
  });
  $$(".udo").forEach(b => b.addEventListener("click", async () => {
    const info = $(".udo-info"); if (navigator.share) { try { await navigator.share({ title: document.title, url: location.href }); return; } catch (e) { if (e && e.name === "AbortError") return; } }
    let ok = false;
    try { if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(location.href); ok = true; } } catch (e) {}
    if (!ok) { try { const ta = document.createElement("textarea"); ta.value = location.href; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0"; document.body.appendChild(ta); ta.select(); ok = document.execCommand("copy"); ta.remove(); } catch (e) {} }
    info.textContent = ok ? "Skopiowano link do schowka." : "Skopiuj adres z paska przeglądarki.";
    setTimeout(() => { info.textContent = ""; }, 4000);
  }));
  const ulub = $("#ulub");
  if (ulub) {
    Promise.all([getJSON("dane/kalendarz.json"), getJSON("dane/linie.json").catch(() => [])]).then(([cal, lines]) => {
      const cache = {}, grp = slug => cache[slug] || (cache[slug] = getJSON("dane/grupy/" + slug + ".json").catch(() => null));
      const draw = async () => {
        const f = favGet(), n = now(); let html = "", htmlL = "";
        const nextHtml = (g, ok) => { const u = upcoming(g, cal, n, ok, 3); return u.first < 0 ? '<p class="small">Brak kolejnych odjazdów w najbliższym czasie.</p>' : u.items.slice(u.first, u.first + 3).map(i => rowHtml(i, n, i.off, i.lbl)).join(""); };
        for (const slug of f.s) { const g = await grp(slug); if (g) html += `<section class="ul-karta" data-g="${esc(slug)}"><h3><a href="${root}przystanek/${slug}/">${esc(g.display)}</a></h3>${nextHtml(g, () => true)}<button type="button" class="btn ul-usun" data-t="s" data-g="${esc(slug)}">Usuń z ulubionych</button></section>`; }
        for (const [gs, bs] of f.t) { const g = await grp(gs); const b = g && g.boards.find(x => x.slug === bs); if (b) html += `<section class="ul-karta" data-g="${esc(gs)}"><h3><a href="${root}przystanek/${gs}/${bs}/">${esc(g.display)}</a></h3><p class="small">${esc(b.routeName)}${b.agency ? " · " + esc(b.agency) : ""} → ${esc(b.headsign)}</p>${nextHtml(g, x => x.slug === bs)}<button type="button" class="btn ul-usun" data-t="t" data-g="${esc(gs)}" data-b="${esc(bs)}">Usuń z ulubionych</button></section>`; }
        for (const ls of f.l) { const l = lines.find(x => x.slug === ls); if (l) htmlL += `<section class="ul-karta"><h3><a href="${root}linia/${ls}/">${esc(l.name)}</a></h3><p class="small">Linia · ${esc((l.ags && l.ags.length > 1) ? l.ags.join(" / ") : l.agency)}</p><button type="button" class="btn ul-usun" data-t="l" data-l="${esc(ls)}">Usuń z ulubionych</button></section>`; }
        ulub.innerHTML = (html ? '<h2 class="sekcja">Ulubione przystanki</h2>' + html : "") + (htmlL ? '<h2 class="sekcja">Ulubione linie</h2>' + htmlL : "") || '<p>Nie masz jeszcze ulubionych. Otwórz przystanek, tabliczkę lub linię i kliknij „☆ Dodaj do ulubionych”.</p>';
      };
      ulub.addEventListener("click", e => {
        const r = e.target.closest("[data-tr]"); if (r) { const sec = r.closest("[data-g]"); openTrip(r.dataset.route, r.dataset.tr, { ymd: r.dataset.day, here: sec ? sec.dataset.g : "", group: sec ? sec.dataset.g : "", bslug: r.dataset.b }); return; }
        const u = e.target.closest(".ul-usun"); if (!u) return; const f = favGet(), k = u.dataset.t;
        if (k === "s") f.s = f.s.filter(x => x !== u.dataset.g); else if (k === "t") f.t = f.t.filter(x => !(x[0] === u.dataset.g && x[1] === u.dataset.b)); else f.l = f.l.filter(x => x !== u.dataset.l);
        favSave(f); draw();
      });
      draw(); setInterval(draw, 60000);
    }).catch(e => { console.error(e); serverMsg(ulub); });
  }

  // ---------- komunikaty (arkusz Komunikaty): strona główna, strona komunikatów, linia, przystanek, tabliczka ----------
  const KS = "qbx-kom-widziane";
  const seenGet = () => { try { return JSON.parse(localStorage.getItem(KS) || "[]"); } catch (e) { return []; } };
  const seenSet = ids => { try { localStorage.setItem(KS, JSON.stringify(ids)); } catch (e) { /* ignoruj */ } };
  let seenNow = seenGet(); let komList = null; const komLoad = () => komList || (komList = getJSON("dane/komunikaty.json"));
  const komHtml = k => {
    const f = d => d ? shortZ(d) + "." + d.slice(0, 4) : "";
    const per = k.od || k.do ? `<span class="small">${k.od ? "od " + f(k.od) : ""}${k.do ? " do " + f(k.do) : ""}</span>` : "";
    return `<article class="kom-karta typ-${esc(k.typ)}" id="k-${esc(k.id)}"><h3 class="kom-tyt">${seenNow.includes(k.id) ? "" : '<span class="kom-nowe">NOWE</span>'}${k.kat ? `<span class="kom-kat">${esc(k.kat)}</span>` : ""}${esc(k.tytul)}</h3><div class="kom-tresc">${k.tresc ? esc(k.tresc).replace(/\n/g, "<br>") : ""}${k.link ? ` <a href="${esc(k.link)}" rel="noopener" target="_blank">Źródło</a>` : ""}${per ? "<br>" + per : ""}</div></article>`;
  };
  const komCtx = $("#kom"), komStart = $("#kom-start"), komPage = $("#kom-lista");
  const dotUpdate = (list, today) => {
    const n = list.filter(k => (!k.od || k.od <= today) && (!k.do || k.do >= today) && !seenGet().includes(k.id)).length;
    $$('nav.bottom a[href$="komunikaty/"], .hd-nav a[href$="komunikaty/"]').forEach(a => { const o = a.querySelector(".kdot"); if (o) o.remove(); if (n) { const i = document.createElement("i"); i.className = "kdot"; i.textContent = n; i.setAttribute("aria-label", n + " nowych komunikatów"); a.appendChild(i); } });
  };
  komLoad().then(list => dotUpdate(list, now().ymd)).catch(() => {});
  if (komCtx || komStart || komPage) {
    komLoad().then(list => {
      const today = now().ymd, act = k => (!k.od || k.od <= today) && (!k.do || k.do >= today);
      if (komCtx) {
        const lines = (komCtx.dataset.lines || "").split(" ").filter(Boolean), g = komCtx.dataset.grupa || "";
        const rel = list.filter(k => act(k) && (k.linie.some(l => lines.includes(l)) || (g && k.przystanki.includes(g))));
        komCtx.innerHTML = rel.map(komHtml).join("") + (rel.length ? '<p class="small"><a href="' + root + 'komunikaty/">Wszystkie komunikaty</a></p>' : "");
      }
      if (komStart) { const st = list.filter(k => act(k) && k.start).slice(0, 2); if (st.length) { komStart.innerHTML = st.map(komHtml).join("") + '<p class="small centr"><a href="' + root + 'komunikaty/">Wszystkie komunikaty</a></p>'; $("#kom-start-blok").hidden = false; } }
      if (komPage) {
        const akt = list.filter(act), nad = list.filter(k => k.od && k.od > today).sort((x, y) => x.od < y.od ? -1 : 1),
              arch = list.filter(k => k.do && k.do < today).sort((x, y) => x.do < y.do ? 1 : -1);
        let v = "akt";
        $("#kom-n-akt").textContent = "(" + akt.length + ")"; $("#kom-n-nad").textContent = "(" + nad.length + ")";
        const draw = () => {
          const src = v === "akt" ? akt : v === "nad" ? nad : arch, tyt = v === "akt" ? "Aktualne" : v === "nad" ? "Nadchodzące" : "Archiwalne",
                brak = v === "akt" ? "Brak aktualnych komunikatów." : v === "nad" ? "Brak zapowiedzianych komunikatów." : "Brak komunikatów archiwalnych.";
          komPage.innerHTML = "<h2>" + tyt + "</h2>" + (src.length ? src.map(komHtml).join("") : "<p>" + brak + "</p>");
          $$(".kom-kafel").forEach(b => b.classList.toggle("on", b.dataset.v === v));
          $("#kom-arch").textContent = v === "arch" ? "Wróć do aktualnych komunikatów" : "Archiwum komunikatów";
        };
        $$(".kom-kafel").forEach(b => b.addEventListener("click", () => { v = b.dataset.v; draw(); }));
        $("#kom-arch").addEventListener("click", () => { v = v === "arch" ? "akt" : "arch"; draw(); window.scrollTo({ top: 0 }); });
        draw();
        seenSet([...new Set([...seenGet(), ...list.map(k => k.id)])]); dotUpdate(list, today);
      }
    }).catch(e => { console.error(e); });
  }

  // ---------- start: zegar, wyszukiwarka, najbliższe przystanki ----------
  const zegar = $("#zegar");
  if (zegar) {
    // zegar w stylu tablicy dworcowej (Flip Clock)
    zegar.textContent = "";
    const mk = () => { const d = document.createElement("span"); d.className = "fd"; d.innerHTML = "<span class='u'><i>0</i></span><span class='l'><i>0</i></span><span class='fu'><i>0</i></span><span class='fl'><i>0</i></span>"; return d; };
    const digs = [mk(), mk(), mk(), mk()], colon = document.createElement("span"); colon.className = "dw"; colon.textContent = ":"; colon.setAttribute("aria-hidden", "true");
    [digs[0], digs[1], colon, digs[2], digs[3]].forEach(x => zegar.appendChild(x)); let last = "";
    const setD = (d, v, anim) => {
      const cur = d.dataset.v; if (cur === v) return; d.dataset.v = v; const q = c => $("." + c + " i", d);
      if (cur === undefined || !anim) { ["u", "l", "fu", "fl"].forEach(c => { q(c).textContent = v; }); return; }
      q("u").textContent = v; q("fu").textContent = cur; q("fl").textContent = v; q("l").textContent = cur;
      d.classList.remove("go"); void d.offsetWidth; d.classList.add("go");
      setTimeout(() => { q("l").textContent = v; q("fu").textContent = v; d.classList.remove("go"); }, 650);
    };
    const tick = () => { const n = now(), t = n.hh + n.mm; if (t === last) return; zegar.setAttribute("role", "img"); zegar.setAttribute("aria-label", "Godzina " + n.hh + ":" + n.mm); t.split("").forEach((ch, i) => setD(digs[i], ch, last !== "")); last = t; };
    const dt = $("#data"), setDate = () => { if (dt) dt.textContent = new Intl.DateTimeFormat("pl-PL", { timeZone: TZ, weekday: "long", day: "numeric", month: "long" }).format(new Date()); };
    tick(); setDate(); setInterval(() => { tick(); setDate(); }, 5000);
  }
  if ($("#szukaj")) {
    const inp = $("#szukaj"), out = $("#wyniki"); let list = null;
    const load = () => list ? Promise.resolve(list) : getJSON("dane/przystanki.json").then(l => (list = l));
    const show = items => { out.innerHTML = items.map(s => `<li><a href="${root}przystanek/${s[0]}/">${esc(s[1])}</a></li>`).join(""); };
    out.addEventListener("click", () => { try { sessionStorage.setItem("wstecz", JSON.stringify({ u: "index.html", t: "Strona główna" })); } catch (e) {} });
    inp.addEventListener("input", () => {
      const q = norm(inp.value.trim()).split(/\s+/).filter(Boolean);
      if (!q.length) { out.innerHTML = ""; return; }
      load().then(l => show(l.filter(s => s[4] && q.every(w => norm(s[1]).includes(w))).slice(0, 12))).catch(() => serverMsg(out));
    });
    // ----- widżety: ulubione i najbliższy przystanek -----
    const wU = $("#w-ulub"), wB = $("#w-blisko"), calP = getJSON("dane/kalendarz.json"), gc = {};
    const grp = slug => gc[slug] || (gc[slug] = getJSON("dane/grupy/" + slug + ".json").catch(() => null));
    const nextHtml = (g, cal, ok, k) => { const n = now(), u = upcoming(g, cal, n, ok, k); return u.first < 0 ? '<p class="small">Brak kolejnych odjazdów w najbliższym czasie.</p>' : u.items.slice(u.first, u.first + k).map(i => rowHtml(i, n, i.off, i.lbl)).join(""); };
    const tripClick = e => { const r = e.target.closest("[data-tr]"); if (!r) return; const sec = r.closest("[data-g]"); openTrip(r.dataset.route, r.dataset.tr, { ymd: r.dataset.day, here: sec ? sec.dataset.g : "", group: sec ? sec.dataset.g : "", bslug: r.dataset.b }); };
    [wU, wB].forEach(w => w.addEventListener("click", tripClick));
    const drawUlub = async () => {
      const f = favGet(); if (!f.s.length && !f.t.length) { wU.hidden = true; return; }
      const cal = await calP; let html = ""; let c = 0;
      for (const slug of f.s) { if (c >= 3) break; const g = await grp(slug); if (g) { c++; html += `<section class="ul-karta" data-g="${esc(slug)}"><h3><a href="${root}przystanek/${slug}/">${esc(g.display)}</a></h3>${nextHtml(g, cal, () => true, 2)}</section>`; } }
      for (const [gs, bs] of f.t) { if (c >= 3) break; const g = await grp(gs); const b = g && g.boards.find(x => x.slug === bs); if (b) { c++; html += `<section class="ul-karta" data-g="${esc(gs)}"><h3><a href="${root}przystanek/${gs}/${bs}/">${esc(g.display)}</a></h3><p class="small">${esc(b.routeName)} → ${esc(b.headsign)}</p>${nextHtml(g, cal, x => x.slug === bs, 2)}</section>`; } }
      if (!html) { wU.hidden = true; return; }
      wU.innerHTML = '<h2>Ulubione – najbliższe odjazdy</h2>' + html + '<p class="small centr"><a href="' + root + 'ulubione/">Wszystkie ulubione</a></p>'; wU.hidden = false;
    };
    drawUlub().catch(() => {}); setInterval(() => drawUlub().catch(() => {}), 60000);
    let pos = null;
    const dist = (a, b) => { const R = 6371000, r = Math.PI / 180, dl = (b.lon - a.lon) * r, x = dl * Math.cos((a.lat + b.lat) / 2 * r), y = (b.lat - a.lat) * r; return R * Math.hypot(x, y); };
    const drawBlisko = async () => {
      if (!pos) return;
      const l = await load(), cal = await calP;
      const near = l.filter(s => s[4]).map(s => [s, dist(pos, { lat: s[2], lon: s[3] })]).sort((a, b) => a[1] - b[1]);
      if (!near.length) return;
      const g = await grp(near[0][0][0]); if (!g) return;
      const m = x => Math.round(x[1]) + " m";
      wB.innerHTML = `<h2>Najbliższy przystanek</h2><section class="ul-karta" data-g="${esc(near[0][0][0])}"><h3><a href="${root}przystanek/${near[0][0][0]}/">${esc(near[0][0][1])}</a> <span class="small">${m(near[0])}</span></h3>${nextHtml(g, cal, () => true, 3)}</section><p class="small">Inne w pobliżu: ${near.slice(1, 5).map(x => `<a href="${root}przystanek/${x[0][0]}/">${esc(x[0][1])}</a> (${m(x)})`).join(", ")}</p>`;
      wB.hidden = false;
    };
    const askPos = () => {
      if (!navigator.geolocation) { out.innerHTML = '<li class="small">Ta przeglądarka nie obsługuje lokalizacji.</li>'; return; }
      navigator.geolocation.getCurrentPosition(p => { pos = { lat: p.coords.latitude, lon: p.coords.longitude }; try { localStorage.setItem("qbx-lok", "1"); } catch (e) {} drawBlisko().catch(() => serverMsg(out)); },
        err => { out.innerHTML = '<li class="small">' + esc(geoMsg(err)) + ' Możesz też wyszukać przystanek po nazwie.</li>'; }, { maximumAge: 10000, timeout: 15000 });
    };
    $("#blisko").addEventListener("click", askPos);
    document.addEventListener("visibilitychange", () => { if (!document.hidden && pos) askPos(); });
    $("#blisko").textContent = "Najbliższy przystanek";
    // jeśli zgoda na lokalizację była już udzielona – pokaż widżet od razu
    try { if (navigator.permissions) navigator.permissions.query({ name: "geolocation" }).then(r => { if (r.state === "granted") askPos(); }).catch(() => {}); } catch (e) {}
    setInterval(() => { if (pos) drawBlisko().catch(() => {}); }, 60000);
  }

  // ---------- lista linii: wyszukiwarka (nazwa linii, kierunek, przewoźnik) ----------
  const sl = $("#szukaj-linii");
  if (sl) {
    const items = $$("#linie li"); let obszar = ""; const uf = $("#ulub-linie");
    const drawFav = () => { const fl = favGet().l.map(x => items.find(li => li.dataset.s === x)).filter(Boolean);
      if (!uf) return; if (!fl.length || sl.value.trim() || obszar) { uf.hidden = true; return; }
      uf.innerHTML = '<h2 class="sekcja">★ Ulubione linie</h2><ul class="lista-linii">' + fl.map(li => li.outerHTML.replace(/ hidden(="")?/, "")).join("") + "</ul>"; uf.hidden = false; };
    const apply = () => {
      const q = norm(sl.value.trim()).split(/\s+/).filter(Boolean);
      items.forEach(li => { li.hidden = !(q.every(w => norm(li.textContent + " " + li.dataset.ag).includes(w)) && (!obszar || li.dataset.p.split("|").includes(obszar))); });
      $("#brak-linii").hidden = items.some(li => !li.hidden); drawFav();
    };
    drawFav();
    sl.addEventListener("input", apply);
    const ob = $("#obszary"); if (ob) ob.addEventListener("click", e => { const b = e.target.closest(".chip"); if (!b) return; obszar = b.dataset.v; $$(".chip", ob).forEach(c => c.classList.toggle("on", c === b)); apply(); });
  }

  // ---------- zespół przystanków: filtry i odjazdy ----------
  const lista = $("#lista"), back = $("#wstecz");
  if (back) { try { const w = JSON.parse(sessionStorage.getItem("wstecz") || "null"); if (w) { back.href = root + w.u; back.textContent = "← " + w.t; } } catch (e) {} }
  if (lista) {
    const tabs = $$(".tabs button"), pOdj = $("#p-odj"), pLin = $("#p-lin"), tyt = $("#odj-tyt");
    pOdj.hidden = false; pLin.hidden = true;
    tabs.forEach(b => b.addEventListener("click", () => { tabs.forEach(x => x.classList.toggle("on", x === b)); const odj = b.id === "tab-odj"; pOdj.hidden = !odj; pLin.hidden = odj; }));
    Promise.all([getJSON("dane/grupy/" + pOdj.dataset.grupa + ".json"), getJSON("dane/kalendarz.json"), getJSON("dane/swieta.json").catch(() => [])]).then(([g, cal, sw]) => {
      let mode = "next", start = null, count = 6, day = null, fTile = null, fAg = null, fLine = null, fDir = null;
      // filtr „Linia”: linie o tej samej nazwie (np. konkurujący przewoźnicy) to jedna opcja; przewoźników wybiera się osobnym filtrem
      const lineKey = b => { const n = (b.routeName || b.route).replace(/\s*\(\s*[^)]{1,6}\)\s*$/, ""); return b.short && !n.includes(b.short) ? b.short + " · " + n : n; };
      const routeKey = {}; g.boards.forEach(b => { routeKey[b.route] = lineKey(b); });
      { const hp = new URLSearchParams(location.hash.slice(1)), l = hp.get("l"), d = hp.get("d");   // wejście z widoku linii: #l=<linia>&d=<kierunek>
        const bs0 = g.boards.filter(b => b.route === l && (!d || String(b.dir) === d));
        if (l && bs0.length) { fLine = lineKey(bs0[0]); fDir = d || null; if (bs0.every(b => b.tileIdx === bs0[0].tileIdx)) fTile = String(bs0[0].tileIdx); } }
      const fest = festBanner($("#swieta"), $("#swieta-ok"), false);
      const ags = [...new Set(g.boards.map(agNow).filter(Boolean))].sort();
      const lineIds = [...new Set(g.boards.map(lineKey))];
      const tileLbl = l => l.replace(/^kier\.\s*/, "→ ");
      const fb = $("#filtry"), fbtn = $("#filtr-btn"), fclear = () => { try { history.replaceState(null, "", location.pathname + location.search); } catch (er) {} };
      const paintTiles = () => {
        $$(".kafel").forEach(k => k.hidden = fTile !== null && k.dataset.tile !== fTile);
        $$(".kafel li").forEach(li => li.hidden = (fAg !== null && !li.dataset.ag.split("|").includes(fAg)) || (fLine !== null && routeKey[li.dataset.r] !== fLine) || (fDir !== null && li.dataset.d !== fDir));
        $$(".kafel").forEach(k => { if (!k.hidden) k.hidden = $$("li:not([hidden])", k).length === 0; });
      };
      // odjazdy dostępne przy bieżących filtrach, z pominięciem jednego z nich (żeby przyciski pokazywały tylko sensowne opcje)
      const pool = skip => g.boards.filter(b => (skip === "tile" || fTile === null || String(b.tileIdx) === fTile) && (skip === "ln" || fLine === null || lineKey(b) === fLine) && (skip === "ag" || fAg === null || agNow(b) === fAg));
      const opts = { tile: () => [...new Set(pool("tile").map(b => String(b.tileIdx)))].sort((x, y) => x - y), ln: () => [...new Set(pool("ln").map(lineKey))], ag: () => [...new Set(pool("ag").map(agNow).filter(Boolean))].sort() };
      const fix = () => { for (let k = 0; k < 2; k++) { if (fTile !== null && !opts.tile().includes(fTile)) fTile = null; if (fLine !== null && !opts.ln().includes(fLine)) fLine = null; if (fAg !== null && !opts.ag().includes(fAg)) fAg = null; } };
      const grpOn = { tile: g.tiles.length > 1, ln: lineIds.length > 1, ag: ags.length > 1 };
      let sheetOpen = false;
      const draw = () => {
        const chip = (key, v, t, cur) => `<button type="button" class="chip${v === cur ? " on" : ""}${key === "tile" ? " dl" : ""}" data-f="${key}" data-v="${v === null ? "" : esc(v)}" title="${esc(t)}">${esc(t)}</button>`;
        const grp = (key, all, items, cur) => `<span class="grp">${chip(key, null, all, null === cur ? null : undefined)}${items.map(([v, t]) => chip(key, v, t, cur)).join("")}</span>`;
        const tl = opts.tile(), ll = opts.ln(), al = opts.ag();
        const parts = [];
        if (grpOn.tile) parts.push(grp("tile", "Wszystkie kierunki", tl.map(i => [i, tileLbl(g.tiles[Number(i)].label)]), fTile));
        if (grpOn.ln) parts.push(grp("ln", "Wszystkie linie", ll.map(k => [k, k]), fLine));
        if (grpOn.ag) parts.push(grp("ag", "Wszyscy przewoźnicy", al.map(x => [x, x]), fAg));
        const total = (grpOn.tile ? tl.length : 0) + (grpOn.ln ? ll.length : 0) + (grpOn.ag ? al.length : 0);
        const sheet = matchMedia("(max-width:599px)").matches && total > 4;
        fb.classList.toggle("fs", sheet); fb.classList.toggle("fs-open", sheet && sheetOpen);
        const tlo = $("#filtr-tlo"); if (tlo) tlo.hidden = !(sheet && sheetOpen);
        fb.innerHTML = parts.join("") + (sheet ? '<button type="button" class="btn fs-ok" data-ok="1">OK</button>' : "");
        const act = [fTile !== null ? tileLbl(g.tiles[Number(fTile)].label) : "", fLine !== null ? fLine : "", fAg !== null ? fAg : ""].filter(Boolean);
        fbtn.hidden = !sheet; fbtn.innerHTML = "⚙ Filtry: <b>" + esc(act.length ? act.join(" · ") : "wszystkie") + "</b>";
        paintTiles();
      };
      if (grpOn.tile || grpOn.ln || grpOn.ag) {
        fb.hidden = false; fix(); draw();
        fb.addEventListener("click", e => {
          if (e.target.closest("[data-ok]")) { sheetOpen = false; draw(); return; }
          const b = e.target.closest(".chip"); if (!b) return; const v = b.dataset.v === "" ? null : b.dataset.v;
          if (b.dataset.f === "tile") fTile = v; else if (b.dataset.f === "ln") fLine = v; else fAg = v;
          fDir = null; fclear(); fix(); start = null; draw(); render();
        });
        fbtn.addEventListener("click", () => { sheetOpen = true; draw(); });
        const tlo = $("#filtr-tlo"); if (tlo) tlo.addEventListener("click", () => { sheetOpen = false; draw(); });
        matchMedia("(max-width:599px)").addEventListener("change", () => { sheetOpen = false; draw(); });
      } else paintTiles();
      const okB = b => (fTile === null || String(b.tileIdx) === fTile) && (fAg === null || agNow(b) === fAg) && (fLine === null || lineKey(b) === fLine) && (fDir === null || String(b.dir) === fDir);
      const itemsFor = ymd => itemsOn(g, ymd, cal, okB), row = rowHtml;
      lista.addEventListener("click", e => { const r = e.target.closest("[data-tr]"); if (r) openTrip(r.dataset.route, r.dataset.tr, { ymd: r.dataset.day, here: g.slug, group: g.slug, bslug: r.dataset.b }); });
      let render = () => {
        const n = now(); let html = "", empty = false, title = "", days;
        if (mode === "day") {
          const items = itemsFor(day), isToday = day === n.ymd; days = [day];
          html = items.map(i => { const past = isToday && i.t < n.min; return row(i, n, 0, day).replace('class="odj ', 'class="odj ' + (past ? "past " : "")); }).join(""); empty = !items.length;
          title = empty ? "Brak odjazdów w wybranym dniu." : "Lista odjazdów dla wskazanego dnia (" + WD[dow(day)] + " " + shortZ(day) + "." + day.slice(0, 4) + ")";
        } else if (mode === "all") {
          days = [n.ymd]; const items = itemsFor(n.ymd); html = items.map(i => row(i, n, 0, null)).join(""); empty = !items.length;
          title = empty ? "Dziś brak odjazdów." : "Lista odjazdów na dziś";
        } else {      // najbliższe odjazdy: dziś, a gdy ich brak (np. po ostatnim kursie lub w dni bez kursów), kolejne dni (do 14 dni w przód)
          const u = upcoming(g, cal, n, okB, count + 5); days = u.days;
          if (u.first < 0) { empty = true; title = "Brak kolejnych odjazdów w najbliższym czasie."; }
          else { if (start === null || start > u.first) start = u.first; html = u.items.slice(start, u.first + count).map(i => row(i, n, i.off, i.lbl)).join(""); empty = false; title = "Lista najbliższych odjazdów"; }
        }
        lista.innerHTML = empty ? "" : html; tyt.textContent = title; fest(days, sw);
        const nxt = mode === "next";
        $("#wczesniej").hidden = !nxt || empty || start === 0; $("#pozniej").hidden = !nxt || empty; $("#caly").hidden = mode === "day"; $("#inny").hidden = mode === "day"; $("#powrot").hidden = mode === "next";
        $("#caly").textContent = mode === "all" ? "Tylko najbliższe" : "Cały dzień";
        $("#dzien-box").hidden = mode !== "day" && $("#dzien-box").dataset.open !== "1";
        { const [lo, hi] = lim(), cur = day || lo; $("#d-prev").disabled = cur <= lo; $("#d-next").disabled = cur >= hi; }
      };
      $("#wczesniej").onclick = () => { start = Math.max(0, start - 5); render(); };
      $("#pozniej").onclick = () => { count += 5; render(); };
      $("#caly").onclick = () => { mode = mode === "all" ? "next" : "all"; start = null; count = 6; render(); };
      const lim = () => { const n0 = now().ymd, mx = addMonth(n0); return [n0, mx]; };
      $("#inny").onclick = () => { const [lo, hi] = lim(), i = $("#dzien"); $("#dzien-box").dataset.open = "1"; $("#dzien-box").hidden = false; i.min = iso(lo); i.max = iso(hi); $("#dzien-info").textContent = "Dostępne dni: " + shortZ(lo) + "–" + shortZ(hi) + "." + hi.slice(0, 4); if (!i.value) i.value = iso(lo); i.focus(); };
      const goDay = d => { const [lo, hi] = lim(); if (d < lo) d = lo; if (d > hi) d = hi; $("#dzien").value = iso(d); day = d; mode = "day"; $("#dzien-box").dataset.open = "1"; render(); };
      $("#d-prev").onclick = () => goDay(addDays(day || lim()[0], -1));
      $("#d-next").onclick = () => goDay(addDays(day || lim()[0], 1));
      $("#dzien").onchange = e => { if (e.target.value) { const [lo, hi] = lim(); let d = e.target.value.replace(/-/g, ""); if (d < lo) d = lo; if (d > hi) d = hi; e.target.value = iso(d); day = d; mode = "day"; $("#dzien-box").dataset.open = "1"; render(); } };
      $("#powrot").onclick = () => { mode = "next"; day = null; start = null; count = 6; $("#dzien-box").dataset.open = "0"; render(); };
      render(); setInterval(() => { if (mode === "next") render(); }, 30000);
    }).catch(e => { console.error(e); serverMsg(lista); });
  }

  // ---------- tabliczka: okres 7 dni (komputer) lub wybrany dzień (telefon), bloki typów dni ----------
  const board = $("[data-board]");
  if (board) {
    const label = (a, b) => {
      const da = +a.slice(6, 8), db = +b.slice(6, 8), ma = +a.slice(4, 6), mb = +b.slice(4, 6);
      if (a.slice(0, 6) === b.slice(0, 6)) return da + "–" + db + " " + MON[ma - 1] + " " + a.slice(0, 4);
      return da + " " + MON[ma - 1] + (a.slice(0, 4) !== b.slice(0, 4) ? " " + a.slice(0, 4) : "") + " – " + db + " " + MON[mb - 1] + " " + b.slice(0, 4);
    };
    const bar = $("[data-okres]"), secs = $$("details[data-k]", board), wide = matchMedia("(min-width:760px)"), spec = (board.dataset.spec || "").split(" ").filter(Boolean);
    const sdates = sec => (sec.dataset.dates || "").split(" ").filter(Boolean), isSPs = sec => sec.dataset.k.startsWith("SP");
    const dataInp = $("#o-data"), allChk = $("#o-wszystkie"), info = $("#o-info"), brak = $("#o-brak"), lab = $("#o-label"), dni = $("#o-dni"), typy = $("#o-typy");
    Promise.all([getJSON("dane/kalendarz.json"), getJSON("dane/meta.json").catch(() => ({})), getJSON("dane/swieta.json").catch(() => [])]).then(([cal, meta, sw]) => {
      const today = now().ymd; let start = today, all = false, focus = null, ptab = null, refDay = today;
      const fest = festBanner($("#o-swieta"), $("#o-swieta-ok"), true);
      (location.hash || "").replace("#", "").split("&").forEach(x => { if (x.startsWith("od=")) start = x.slice(3).replace(/-/g, ""); if (x === "wszystkie") all = true; });
      if (!/^\d{8}$/.test(start)) start = today;
      bar.hidden = false; allChk.checked = all;
      const feedEnd = meta.do || "99999999", minS = today, maxS = [addMonth(today), feedEnd].sort()[0], clampD = d => d < minS ? minS : d > maxS ? maxS : d;
      dataInp.min = iso(minS); dataInp.max = iso(maxS); start = clampD(start);
      const spFor = d => secs.find(s => isSPs(s) && sdates(s).includes(d));
      const typeBlock = d => (spec.includes(d) && spFor(d)) || secs.find(s => s.dataset.k === dayType(d)) || secs[0];
      function drawPhone(n, phone, runs) {
        dni.hidden = !phone; typy.hidden = !(phone && all);
        if (!phone) return;
        const lbls = ["Dzisiaj", "Jutro", "Pojutrze"], chips = Array.from({ length: 7 }, (_, i) => { const d = addDays(today, i); return [d, i < 3 ? lbls[i] : WDL[dow(d)][0].toUpperCase() + WDL[dow(d)].slice(1), short(d)]; });
        if (!chips.some(c => c[0] === start) && !all) chips.push([start, WD[dow(start)], short(start) + "." + start.slice(2, 4)]);
        dni.innerHTML = chips.map(([d, t, s]) => `<button type="button" class="chip${!all && d === start ? " on" : ""}" data-d="${d}"><b>${esc(t)}</b><i>${esc(s)}</i>${runs(d) ? "" : "<u>nie kursuje</u>"}</button>`).join("") +
          `<button type="button" class="chip" id="p-inna">Inna data</button><button type="button" class="chip${all ? " on" : ""}" id="p-pelny">Pełny rozkład</button>`;
        if (all) { const vs = secs.filter(s => !s.hidden); typy.innerHTML = vs.map(s => `<button type="button" class="chip${s === (ptab && vs.includes(ptab) ? ptab : typeBlock(today)) ? " on" : ""}" data-k="${s.dataset.k}">${esc($("summary", s).childNodes[0].textContent)}</button>`).join(""); }
      }
      function render() {
        const n = now(), phone = !wide.matches, len = phone && !all ? 1 : 7, days = Array.from({ length: len }, (_, i) => addDays(start, i)), end = days[len - 1];
        refDay = all ? n.ymd : start;
        dataInp.value = iso(start); lab.textContent = all ? "Wszystkie kursy (cały rozkład)" : "Rozkład na " + label(start, end);
        $("#o-prev").disabled = start <= minS; $("#o-next").disabled = start >= maxS;
        info.textContent = all ? "" : end > feedEnd ? "Brak danych po " + shortZ(feedEnd) + "." + feedEnd.slice(0, 4) + ", rozkład może ulec zmianie." : "Można wybrać dzień do " + shortZ(maxS) + "." + maxS.slice(0, 4) + " (rozkład na 7 dni od wybranego dnia).";
        const visibleSyms = new Set();
        secs.forEach(sec => {
          const k = sec.dataset.k, ms = $$(".m", sec), dyn = $("[data-dyn]", sec), rows = $(".rows", sec), nie = $(".nie", sec), isSP = isSPs(sec);
          if (isSP) sec.hidden = all || !days.some(d => sdates(sec).includes(d));          // tabela specjalna tylko, gdy okres obejmuje te dni
          $(".dzis", sec).hidden = true; sec.classList.remove("dzis-blok"); sec._ms = ms;
          if (!ms.length) return;                                       // blok bez kursów: stały komunikat „Nie kursuje”
          ms.forEach(m => { m.hidden = false; m.classList.remove("past", "next"); $$("sup.dyn", m).forEach(x => x.remove()); }); dyn.innerHTML = "";
          $$("[data-auto]", sec).forEach(x => x.hidden = !all);
          if (!all) {
            const secDays = isSP ? days.filter(d => sdates(sec).includes(d)) : days.filter(d => dayType(d) === k && !spec.includes(d)), svs = new Map(), actDays = new Set();
            ms.forEach(m => svs.set(m, m.dataset.s.split(" ")));
            const per = new Map(); ms.forEach(m => { const a = secDays.filter(d => activeAny(svs.get(m), d, cal)); per.set(m, a); a.forEach(d => actDays.add(d)); });
            const marks = ["*", "†", "‡", "§"], sig = new Map();
            ms.forEach(m => {
              const a = per.get(m); if (!a.length) { m.hidden = true; return; }
              const miss = [...actDays].filter(d => !a.includes(d)).sort();
              if (miss.length) { const key = miss.join(","); if (!sig.has(key)) sig.set(key, marks[sig.size % marks.length]); m.insertAdjacentHTML("beforeend", `<sup class="dyn">${sig.get(key)}</sup>`); }
            });
            const no = secDays.filter(d => !actDays.has(d)); let t = "";
            if (actDays.size && no.length) t += `<div class="nota">Nie kursuje: ${no.map(shortZ).join(", ")}</div>`;
            sig.forEach((sym, key) => { t += `<div><b>${sym}</b> – nie kursuje: ${key.split(",").map(shortZ).join(", ")}</div>`; });
            dyn.innerHTML = t;
            const sp = $("[data-spdates]", sec); if (sp) sp.textContent = "Obowiązuje w wybranym okresie w dniach: " + secDays.map(shortZ).join(", ") + ".";
          }
          $$(".row", sec).forEach(r => { $(".pusto", r).hidden = $$(".m:not([hidden])", r).length > 0; });
          const any = ms.some(m => !m.hidden); rows.hidden = !any; nie.hidden = any;
          ms.filter(m => !m.hidden).forEach(m => (m.dataset.mk || "").split("").forEach(c => visibleSyms.add(c)));
        });
        $$("[data-sym]", board.parentNode).forEach(x => { x.hidden = !x.dataset.sym.split("").every(c => visibleSyms.has(c)); });
        // etykieta „dzisiaj” / wybrana data przy bloku odpowiadającym typowi dnia (święto = niedziele i święta)
        focus = typeBlock(refDay);
        const runs = d => secs.some(s => !s.hidden && s._ms.some(m => activeAny(m.dataset.s.split(" "), d, cal)));
        focus.classList.add("dzis-blok"); const lb = $(".dzis", focus); lb.hidden = false; lb.textContent = (refDay === today ? "dzisiaj" : WD[dow(refDay)] + " " + shortZ(refDay) + "." + refDay.slice(0, 4)) + (runs(refDay) ? "" : " – NIE KURSUJE"); lb.classList.toggle("nk", !runs(refDay));
        // wyróżnienie najbliższego kursu: tylko w widoku od dziś; w pełnym rozkładzie bez wyróżnień
        const inWin = !all && start === n.ymd, tsec = typeBlock(n.ymd);
        if (inWin && tsec && tsec._ms.length) {
          let marked = false;
          tsec._ms.filter(m => !m.hidden && activeAny(m.dataset.s.split(" "), n.ymd, cal)).forEach(m => { if (mins(m.dataset.t) < n.min) m.classList.add("past"); else if (!marked) { m.classList.add("next"); marked = true; } });
        }
        const todayIn = !all && days.includes(n.ymd), anyT = todayIn && secs.some(s => s._ms.some(m => !m.hidden && activeAny(m.dataset.s.split(" "), n.ymd, cal)));
        const pi = $("#o-pelny-info"); if (pi) pi.hidden = !(all && spec.length);
        brak.hidden = !(todayIn && !anyT); brak.textContent = "Dziś ta linia nie kursuje.";
        fest(all ? [n.ymd] : days, sw);
        // widok telefonu: jeden blok naraz (wg wybranego dnia lub zakładki), bez zwijania; komputer: wszystkie bloki obok siebie
        drawPhone(n, phone, runs);
        const vs = secs.filter(s => !s.hidden), shown = phone ? (all ? (ptab && vs.includes(ptab) ? ptab : typeBlock(n.ymd)) : focus) : null;
        secs.forEach(s => { s.open = true; s.classList.toggle("ukryty-tel", phone && s !== shown); });
        board.classList.toggle("cztery", !phone && secs.some(s => isSPs(s) && !s.hidden));
        history.replaceState(null, "", location.pathname + (all ? "#wszystkie" : start === today ? "" : "#od=" + iso(start)));
      }
      const go = d => { start = clampD(d); all = false; allChk.checked = false; render(); };
      $("#o-prev").onclick = () => go(addDays(start, -7)); $("#o-next").onclick = () => go(addDays(start, 7));
      $("#o-dzis").onclick = () => go(now().ymd);
      dataInp.onchange = () => { if (dataInp.value) go(dataInp.value.replace(/-/g, "")); };
      allChk.onchange = () => { all = allChk.checked; render(); };
      dni.addEventListener("click", e => {
        const b = e.target.closest("button"); if (!b) return;
        if (b.dataset.d) go(b.dataset.d); else if (b.id === "p-pelny") { all = !all; allChk.checked = all; render(); } else if (b.id === "p-inna") { try { dataInp.showPicker(); } catch (x) { dataInp.focus(); } }
      });
      typy.addEventListener("click", e => { const b = e.target.closest("button[data-k]"); if (!b) return; ptab = secs.find(s => s.dataset.k === b.dataset.k); render(); });
      wide.addEventListener("change", render);
      window.addEventListener("beforeprint", () => secs.forEach(s => s.classList.remove("ukryty-tel"))); window.addEventListener("afterprint", render);
      const act = m => { if (!m.hidden) openTrip(board.dataset.route, m.dataset.tr, { ymd: refDay, here: board.dataset.grupa, group: board.dataset.grupa, bslug: board.dataset.bslug }); };
      board.addEventListener("click", e => { const m = e.target.closest(".m"); if (m) act(m); });
      board.addEventListener("keydown", e => { const m = e.target.closest(".m"); if (m && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); act(m); } });
      render();
    }).catch(e => { console.error(e); $$("details", board).forEach(d => d.open = true); });
  }

  // ---------- mapa wszystkich przystanków: wyszukiwarka, lokalizacja, odnośnik z przystanku (#p=slug) ----------
  const mw = $("#mapa-wsz");
  if (mw) {
    getJSON("dane/przystanki.json").then(list => {
      const stops = list.filter(s => s[4]), cs = getComputedStyle(document.documentElement).getPropertyValue("--map").trim() || "#034F9B", mk = {};
      let mapRef = null;
      const fit = () => { const top = mw.getBoundingClientRect().top + window.scrollY, nav = $("nav.bottom"), nh = nav && getComputedStyle(nav).display !== "none" ? nav.offsetHeight : 0;
        mw.style.height = Math.max(280, window.innerHeight - (top - window.scrollY) - nh - 12) + "px"; if (mapRef) mapRef.invalidateSize(); };
      window.addEventListener("resize", fit); window.addEventListener("orientationchange", () => setTimeout(fit, 300)); fit();
      const init = () => {
        mw.innerHTML = ""; const map = mapRef = L.map(mw).setView([51.76, 19.46], 10);
        L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 18, attribution: "© współtwórcy <a href='https://www.openstreetmap.org/copyright'>OpenStreetMap</a>" }).addTo(map);
        const cl = L.markerClusterGroup ? L.markerClusterGroup({ maxClusterRadius: 45, disableClusteringAtZoom: 15, showCoverageOnHover: false, spiderfyOnMaxZoom: false }).addTo(map) : map;
        stops.forEach(s => { const m = L.circleMarker([s[2], s[3]], { radius: 5, weight: 3, color: cs, fillColor: "#fff", fillOpacity: 1 }).addTo(cl); m.bindPopup(`<b>${esc(s[1])}</b><br><a href="${root}przystanek/${s[0]}/" data-s="${s[0]}">Odjazdy i rozkład</a>`); mk[s[0]] = m; });
        // po mocnym przybliżeniu zespół rozpada się na osobne słupki (po jednym na kierunek)
        const slGroups = stops.filter(s => s[5] && s[5].length > 1), slLayer = L.layerGroup(); let slOn = false, favOnly = false, favSet = new Set();
        const vis = s => !favOnly || favSet.has(s[0]);
        const slFill = () => { slLayer.clearLayers(); const bb = map.getBounds().pad(0.3);
          slGroups.forEach(s => { if (!vis(s) || !bb.contains([s[2], s[3]])) return; s[5].forEach(p => L.circleMarker([p[0], p[1]], { radius: 6, weight: 3, color: cs, fillColor: "#EEBB35", fillOpacity: 1 }).addTo(slLayer)
            .bindPopup(`<b>${esc(s[1])}</b><br><span class="small">${p[2].split(" | ").map(t => esc(t.replace(/^kier\.\s*/, "→ "))).join("<br>")}</span><br><a href="${root}przystanek/${s[0]}/" data-s="${s[0]}">Odjazdy i rozkład</a>`)); }); };
        const refresh = () => { cl.clearLayers(); stops.forEach(s => { if (vis(s) && !(slOn && s[5] && s[5].length > 1)) cl.addLayer(mk[s[0]]); }); if (slOn) slFill(); };
        const slSync = () => { const on = map.getZoom() >= 17; if (on === slOn) { if (on) slFill(); return; } slOn = on; refresh(); if (on) slLayer.addTo(map); else { slLayer.clearLayers(); map.removeLayer(slLayer); } };
        const bu = $("#m-ulub");
        const setFav = on => { favOnly = on; bu.setAttribute("aria-pressed", String(on)); bu.classList.toggle("on", on); bu.textContent = on ? "★ Tylko ulubione" : "☆ Tylko ulubione"; refresh(); };
        bu.addEventListener("click", () => {
          if (favOnly) { setFav(false); return; }
          const f = favGet(); favSet = new Set(f.s.concat(f.t.map(x => x[0])));
          if (!favSet.size) { $("#m-blisko").innerHTML = '<li class="small">Nie masz jeszcze ulubionych przystanków. Dodaj je przyciskiem „☆ Dodaj do ulubionych” na stronie przystanku.</li>'; return; }
          setFav(true); const pts = stops.filter(vis).map(s => [s[2], s[3]]); if (pts.length) map.fitBounds(L.latLngBounds(pts), { padding: [30, 30], maxZoom: 15 });
        });
        map.on("zoomend moveend", slSync);
        map.on("popupopen", e => { const a = e.popup.getElement() && e.popup.getElement().querySelector("a[data-s]"); if (a) a.addEventListener("click", () => { try { sessionStorage.setItem("wstecz", JSON.stringify({ u: "mapa/#p=" + a.dataset.s, t: "Mapa" })); } catch (x) {} }); });
        const focusStop = slug => { const s = stops.find(x => x[0] === slug); if (!s) return; if (favOnly && !favSet.has(slug)) setFav(false); map.setView([s[2], s[3]], s[5] && s[5].length > 1 ? 16 : 17); setTimeout(() => mk[slug].openPopup(), 350); history.replaceState(null, "", location.pathname + "#p=" + slug); };
        const p = new URLSearchParams((location.hash || "").replace("#", "")).get("p");
        if (p && mk[p]) focusStop(p); else map.fitBounds(L.latLngBounds(stops.map(s => [s[2], s[3]])), { padding: [20, 20] });
        const inp = $("#m-szukaj"), out = $("#m-wyniki");
        inp.addEventListener("input", () => {
          const q = norm(inp.value.trim()).split(/\s+/).filter(Boolean); if (!q.length) { out.innerHTML = ""; return; }
          out.innerHTML = stops.filter(s => q.every(w => norm(s[1]).includes(w))).slice(0, 8).map(s => `<li><a href="#p=${s[0]}" data-s="${s[0]}">${esc(s[1])}</a></li>`).join("");
        });
        out.addEventListener("click", e => { const a = e.target.closest("a[data-s]"); if (a) { e.preventDefault(); focusStop(a.dataset.s); out.innerHTML = ""; } });
        let me = null, watchId = null, last = null, follow = false; map.on("dragstart", () => { follow = false; $("#m-gdzie").classList.remove("on"); });
        const dist = (a, b) => { const R = 6371000, r = Math.PI / 180, dl = (b[1] - a[1]) * r, x = dl * Math.cos((a[0] + b[0]) / 2 * r), y = (b[0] - a[0]) * r; return R * Math.hypot(x, y); };
        const showMe = (ll, fit) => {
          last = ll;
          if (me) me.setLatLng(ll); else me = L.circleMarker(ll, { radius: 8, weight: 3, color: "#1b5fb0", fillColor: "#1b5fb0", fillOpacity: .8 }).addTo(map);
          const near = stops.map(s => [s, dist(ll, [s[2], s[3]])]).sort((x, y) => x[1] - y[1]);
          $("#m-blisko").innerHTML = near.slice(0, 8).map(x => `<li><a href="${root}przystanek/${x[0][0]}/">${esc(x[0][1])}</a> <span class="small">${Math.round(x[1])} m</span></li>`).join("");
          if (follow && !fit) map.panTo(ll, { animate: true });
          if (fit) { const pts = [ll].concat(near.slice(0, 4).map(x => [x[0][2], x[0][3]])); map.fitBounds(L.latLngBounds(pts), { padding: [30, 30], maxZoom: 16 }); }
        };
        $("#m-gdzie").addEventListener("click", () => {
          if (!navigator.geolocation) return;
          follow = true; $("#m-gdzie").classList.add("on");
          if (last && watchId !== null) { showMe(last, true); return; }
          navigator.geolocation.getCurrentPosition(pos => {
            showMe([pos.coords.latitude, pos.coords.longitude], true);
            if (watchId === null) watchId = navigator.geolocation.watchPosition(p => showMe([p.coords.latitude, p.coords.longitude], false), () => {}, { maximumAge: 5000, timeout: 30000 });
          }, err => { follow = false; $("#m-gdzie").classList.remove("on"); $("#m-blisko").innerHTML = '<li class="small">' + esc(geoMsg(err)) + "</li>"; }, { maximumAge: 0, timeout: 20000, enableHighAccuracy: true });
        });
      };
      const css = document.createElement("link"); css.rel = "stylesheet"; css.href = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.css"; document.head.appendChild(css);
      const CDN = "https://cdnjs.cloudflare.com/ajax/libs/leaflet.markercluster/1.5.3/";
      ["MarkerCluster.css", "MarkerCluster.Default.css"].forEach(f => { const l = document.createElement("link"); l.rel = "stylesheet"; l.href = CDN + f; document.head.appendChild(l); });
      const sc = document.createElement("script"); sc.src = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.js";
      sc.onload = () => { const mc = document.createElement("script"); mc.src = CDN + "leaflet.markercluster.js"; mc.onload = init; mc.onerror = init; document.head.appendChild(mc); }; sc.onerror = () => { mw.innerHTML = '<p class="small">Nie udało się wczytać mapy.</p>'; };
      document.head.appendChild(sc);
    }).catch(e => { console.error(e); mw.innerHTML = '<p class="small">Nie udało się wczytać danych przystanków.</p>'; });
  }

  // ---------- linia: warianty (kierunek + nagłówek kursu), mapa trasy (Leaflet, OpenStreetMap) ----------
  const mapa = $("#mapa");
  if (mapa) {
    getJSON("dane/linie/" + mapa.dataset.linia + ".json").then(ln => {
      const btns = $$("button.dir"), lists = $$("ol.trasa"), V = Object.fromEntries(ln.variants.map(v => [v.key, v])); let map = null, layer = null, cur = null;
      const hp = new URLSearchParams((location.hash || "").replace("#", "")), here = hp.get("p");
      const pick = () => {
        const v = hp.get("v"); if (v && V[v]) return v;                       // dokładny wariant (z panelu szczegółów kursu)
        const d = hp.get("d"), h = hp.get("h"), m = btns.filter(b => b.dataset.d === d && b.dataset.h === h), any = btns.filter(b => b.dataset.d === d);
        const pool = m.length ? m : any.length ? any : btns;
        return (pool.find(b => here && V[b.dataset.v].stops.some(s => s[2] === here)) || pool[0]).dataset.v;   // wariant zawierający przystanek, z którego przyszedł użytkownik
      };
      let stopLayer = null, curV = null, curCs = "#0b6b78", numShown = null;
      const NUM_ZOOM = 13;   // od tego przybliżenia przystanki mają numery porządkowe, wcześniej zwykłe kółka
      const drawStops = () => {
        if (!stopLayer || !curV) return; const num = map.getZoom() >= NUM_ZOOM; stopLayer.clearLayers(); numShown = num;
        curV.stops.forEach((s, i) => {
          const ll = [s[4], s[5]], on = s[2] === here;
          const m = num ? L.marker(ll, { zIndexOffset: on ? 2000 : 0, icon: L.divIcon({ className: "", html: `<span class="nr-m${on ? " here" : ""}">${i + 1}</span>`, iconSize: [24, 24], iconAnchor: [12, 12], popupAnchor: [0, -12] }) })
                        : L.circleMarker(ll, { radius: on ? 7 : 5, weight: 3, color: curCs, fillColor: on ? "#EC2A32" : "#fff", fillOpacity: 1 });
          m.addTo(stopLayer); if (on && m.bringToFront) m.bringToFront(); m.bindPopup((i + 1) + ". " + (s[2] ? `<a href="${root}przystanek/${s[2]}/">${esc(s[1])}</a>` : esc(s[1])));
        });
      };
      const draw = k => {
        const v = V[k]; if (!window.L || !v) return;
        if (!map) { map = L.map(mapa); L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 18, attribution: "© współtwórcy <a href='https://www.openstreetmap.org/copyright'>OpenStreetMap</a>" }).addTo(map); map.on("zoomend", () => { if (map.getZoom() >= NUM_ZOOM !== numShown) drawStops(); }); }
        if (layer) layer.remove(); layer = L.layerGroup().addTo(map);
        const pts = v.shape.length ? v.shape : v.stops.map(s => [s[4], s[5]]), cs = getComputedStyle(document.documentElement).getPropertyValue("--map").trim() || "#034F9B";
        L.polyline(pts, { weight: 5, color: cs }).addTo(layer);
        stopLayer = L.layerGroup().addTo(layer); curV = v; curCs = cs; drawStops();
        map.fitBounds(L.polyline(pts).getBounds(), { padding: [20, 20] });
      };
      const sel = k => {
        cur = k; btns.forEach(b => b.classList.toggle("on", b.dataset.v === k)); lists.forEach(l => l.hidden = l.dataset.v !== k);
        $$("li", $("ol.trasa:not([hidden])")).forEach(li => li.classList.toggle("here", !!here && li.dataset.sl === here)); draw(k);
      };
      btns.forEach(b => b.addEventListener("click", () => sel(b.dataset.v)));
      const first = pick(); sel(first); const h0 = $("li.here", $("ol.trasa:not([hidden])")); if (h0) h0.scrollIntoView({ block: "center" });
      const css = document.createElement("link"); css.rel = "stylesheet"; css.href = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.css"; document.head.appendChild(css);
      const sc = document.createElement("script"); sc.src = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.js";
      sc.onload = () => { mapa.innerHTML = ""; draw(cur); }; sc.onerror = () => { mapa.innerHTML = '<p class="small">Nie udało się wczytać mapy.</p>'; };
      document.head.appendChild(sc);
    }).catch(() => { mapa.innerHTML = '<p class="small">Nie udało się wczytać danych trasy.</p>'; });
  }
  // ---------- PWA: service worker, przycisk instalacji, komunikat o braku sieci ----------
  if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register(root + "sw.js").catch(() => {});
  let instPrompt = null; const pwa = $("#pwa"), standalone = matchMedia("(display-mode: standalone)").matches || navigator.standalone;
  window.addEventListener("beforeinstallprompt", e => { e.preventDefault(); instPrompt = e; setPwaOpis(); });
  window.addEventListener("appinstalled", () => { instPrompt = null; if (pwa) pwa.hidden = true; });
  const ua = navigator.userAgent, ios = /iphone|ipad|ipod/i.test(ua) || (/macintosh/i.test(ua) && navigator.maxTouchPoints > 1), android = /android/i.test(ua), ff = /firefox|fxios/i.test(ua);
  const opisPwa = () => instPrompt ? "Kliknij, aby dodać stronę do ekranu głównego – działa jak aplikacja."
    : ios ? "W Safari: przycisk „Udostępnij”, potem „Do ekranu początkowego”."
    : ff && android ? "W menu przeglądarki (⋮) wybierz „Zainstaluj” lub „Dodaj do ekranu głównego” (zależnie od wersji Firefoksa)."
    : ff ? "Firefox na komputerze nie obsługuje instalacji aplikacji. Użyj Chrome lub Edge, albo dodaj zakładkę."
    : "W menu przeglądarki wybierz „Zainstaluj aplikację” lub „Dodaj do ekranu głównego”.";
  function setPwaOpis() { const o = $("#pwa-opis"); if (o) o.textContent = opisPwa(); }
  if (pwa) { if (standalone) pwa.hidden = true; else { setPwaOpis(); $("#pwa-btn").addEventListener("click", () => { if (instPrompt) { instPrompt.prompt(); instPrompt = null; setPwaOpis(); } else { const o = $("#pwa-opis"); o.style.fontWeight = "700"; setTimeout(() => { o.style.fontWeight = ""; }, 1500); } }); } }
  let instOff = false; try { instOff = Date.now() < Number(localStorage.getItem("qbx-inst-nie") || 0); } catch (er) {}
  const showInstBar = () => {
    if (!instPrompt || instOff || standalone || $(".inst-bar")) return;
    const bar = document.createElement("div"); bar.className = "inst-bar"; bar.setAttribute("role", "region"); bar.setAttribute("aria-label", "Instalacja aplikacji");
    bar.innerHTML = '<span>Zainstaluj <b>Łódzkie Busy</b> na ekranie głównym – szybszy dostęp i praca offline.</span><button type="button" class="btn" data-i="t">Zainstaluj</button><button type="button" class="btn" data-i="n">Nie teraz</button>';
    bar.addEventListener("click", e => { const b = e.target.closest("[data-i]"); if (!b) return;
      if (b.dataset.i === "t" && instPrompt) { instPrompt.prompt(); instPrompt = null; if (pwa) pwa.hidden = true; }
      else { try { localStorage.setItem("qbx-inst-nie", String(Date.now() + 30 * 864e5)); } catch (er) {} }
      bar.remove(); });
    const h = $("header.top"); h.parentNode.insertBefore(bar, h.nextSibling);
  };
  window.addEventListener("beforeinstallprompt", () => setTimeout(showInstBar, 3000));
  const offBar = document.createElement("div"); offBar.className = "offline-bar"; offBar.setAttribute("role", "status"); offBar.hidden = true; offBar.textContent = "Brak połączenia z internetem – wyświetlane są zapisane dane; mapa i aktualizacje mogą być niedostępne.";
  document.body.prepend(offBar); const sync = () => { offBar.hidden = navigator.onLine !== false; }; window.addEventListener("online", sync); window.addEventListener("offline", () => { offBar.hidden = false; }); sync();
})();

// ---------- powitanie: nowym użytkownikom rozwinięte, potem zwinięte (można zmienić kliknięciem) ----------
(() => {
  const w = document.getElementById("wit"); if (!w) return;
  let st = null; try { st = localStorage.getItem("qbx-wit"); } catch (e) { /* ignoruj */ }
  if (st === "z") w.open = false;
  else if (st === null) { try { localStorage.setItem("qbx-wit", "z"); } catch (e) { /* ignoruj */ } }
  w.addEventListener("toggle", () => { try { localStorage.setItem("qbx-wit", w.open ? "o" : "z"); } catch (e) { /* ignoruj */ } });
  if (st === "o") w.open = true;
})();

// ---------- Więcej → Ustawienia: zgoda na lokalizację ----------
(() => {
  const b = document.getElementById("geo-btn"); if (!b) return; const o = document.getElementById("geo-opis");
  const set = st => { o.textContent = st === "granted" ? "Zgoda udzielona. Lokalizacja służy tylko do pokazania najbliższych przystanków i zostaje w Twojej przeglądarce. Kliknij, aby sprawdzić, czy działa."
    : st === "denied" ? geoMsg({ code: 1 }) : "Kliknij, aby zezwolić na ustalanie lokalizacji (do pokazania najbliższych przystanków)."; };
  if (navigator.permissions && navigator.permissions.query) navigator.permissions.query({ name: "geolocation" }).then(p => { set(p.state); p.onchange = () => set(p.state); }).catch(() => set("prompt")); else set("prompt");
  b.addEventListener("click", () => {
    if (!navigator.geolocation) { o.textContent = "Ta przeglądarka nie obsługuje lokalizacji."; return; }
    o.textContent = "Sprawdzam…";
    navigator.geolocation.getCurrentPosition(() => { o.textContent = "Działa – pozycja została ustalona."; try { localStorage.setItem("qbx-lok", "1"); } catch (e) { /* ignoruj */ } }, err => { o.textContent = geoMsg(err); }, { timeout: 20000, maximumAge: 0 });
  });
})();
