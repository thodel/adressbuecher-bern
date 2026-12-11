"""92_karte.py — Karte der Einträge nach Strasse (GitHub Pages).

    python scripts/92_karte.py --out web/karte.html

Liest data/csv/04_entries_<Band>.csv, 04_berufe_<Band>.csv (Bandliste aus 00_volumes.csv) und die Punkte aus web/geo/ (scripts/10_geo.py) und schreibt
eine Seite mit Leaflet: Kreise je Strasse, Fläche nach Zahl der Einträge, wählbar
nach Band, Verzeichnis und «nur mit Telefon». Ein Klick führt zu den Einträgen auf der Hauptseite.

Strassenpunkte: Mittelpunkt der Häuser nach «Die Häuser-Nummerirung in Bern» 1882 (verortet in
adressbuecher-bern-frueh), sonst OpenStreetMap (heutige Strassenmitte). Strassen, die es unter
diesem Namen nicht mehr gibt, fehlen auf der Karte und werden gezählt.
"""
from __future__ import annotations

import argparse
import csv
import importlib
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import site_nav  # noqa: E402  gemeinsame Navigation
import site_fonts  # noqa: E402  Schriften lokal (fonts/)
import baende  # noqa: E402  Bände und Dateien je Band
norm_street = importlib.import_module("10_geo").norm_street
import site_haeuser as SH  # noqa: E402  Texte für die Häuser (de/fr/en)

CSV_DIR = Path("data/csv")
GEO = Path("web/geo")
TELEFON = Path("web/telefon.csv")
REPO_URL = "https://github.com/thodel/adressbuecher-bern"


def counts():
    """(Gemeinde) bzw. (Gemeinde, Strasse) → Zähler je «<Band><e|b>[t]» (t = mit Telefon)."""
    muni, street = defaultdict(Counter), defaultdict(Counter)
    variants = defaultdict(Counter)
    linked = set()
    if TELEFON.exists():
        linked = {r["entry_id"] for r in csv.DictReader(TELEFON.open(encoding="utf-8"))}
    for teil, tab in (("einwohner", "e"), ("berufe", "b"), ("haeuser", "h")):
        for r in baende.lies(teil, CSV_DIR):
            if not r["municipality"]:
                continue
            keys = [r["volume"] + tab] + ([r["volume"] + tab + "t"] if r["phone_flag"] == "1" else [])
            for k in keys:
                muni[r["municipality"]][k] += 1
            if r["street_raw"]:
                sk = (r["municipality"], norm_street(r["street_raw"]))
                for k in keys:
                    street[sk][k] += 1
                variants[sk][r["street_raw"]] += 1
    return muni, street, variants, len(linked)


def house_counts() -> list:
    """Häuser 1883–84 und 1900 (web/geo/haeuser.csv, 11_haeuser_geo.py) → [lat, lon, «Strasse Nr.», alte Nr., {Zähler}].
    Nur Treffer auf das Haus (auch ohne Buchstaben), nicht die Strassenmitte."""
    p = GEO / "haeuser.csv"
    if not p.exists():
        return []
    phone = {}
    for teil in ("einwohner", "berufe"):
        for v in ("1883", "1900"):
            f = baende.datei(teil, v, CSV_DIR)
            if f.exists():
                phone.update({r["entry_id"]: r["phone_flag"] == "1" for r in csv.DictReader(f.open(encoding="utf-8"))})
    out: dict[tuple, list] = {}
    for r in csv.DictReader(p.open(encoding="utf-8")):
        if r["match"] not in ("haus", "ohne_buchstabe") or not r["lat"]:
            continue
        addr = f'{r["street_1882"]} {r["no"]}'.strip()
        h = out.setdefault(addr, [round(float(r["lat"]), 6), round(float(r["lon"]), 6), addr, r["old"], Counter()])
        vol, part = r["entry_id"].split("-")[:2]
        k = vol + {"einwohner": "e", "berufe": "b", "haeuser": "h"}[part]
        h[4][k] += 1
        if phone.get(r["entry_id"]):
            h[4][k + "t"] += 1
    return [[*h[:4], dict(h[4])] for h in out.values()]


def load_points(name: str, key) -> dict:
    p = GEO / name
    if not p.exists():
        return {}
    return {key(r): (float(r["lat"]), float(r["lon"])) for r in csv.DictReader(p.open(encoding="utf-8")) if r["lat"]}


TEMPLATE = r"""<!doctype html>
<html lang="de">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Karte Bern __SPAN__</title>
<meta name="description" content="Karte der Einträge der Adressbücher der Stadt Bern __VOLLIST__ nach Strasse.">
<link rel="stylesheet" href="fonts/fonts.css">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">
<style>
/* Layout: Karte füllt den Rest unter einem schmalen Kopf mit Steuerung. */
:root { --bg: #f6f5f1; --paper: #ffffff; --fg: #1d2129; --muted: #5c6370; --line: #d9d7cf; --accent: #7a2e2e;
  --street: #7a2e2e; --muni: #2d5f7a; --font-body: "Source Sans 3", "Segoe UI", system-ui, sans-serif; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --bg: #15171b; --paper: #1d2026; --fg: #e8e6df;
  --muted: #a39f94; --line: #353942; --accent: #d08a84; --street: #e0928b; --muni: #7fb6d6; color-scheme: dark } }
:root[data-theme="dark"] { --bg: #15171b; --paper: #1d2026; --fg: #e8e6df; --muted: #a39f94; --line: #353942;
  --accent: #d08a84; --street: #e0928b; --muni: #7fb6d6; color-scheme: dark }
html, body { height: 100%; }
body { margin: 0; background: var(--bg); color: var(--fg); font-family: var(--font-body); font-size: 15px; line-height: 1.4;
  display: flex; flex-direction: column; box-sizing: border-box;
  padding: 16px max(16px, env(safe-area-inset-right, 0px)) 16px max(16px, env(safe-area-inset-left, 0px)); gap: 10px; }
header { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 20px; }
.nav { font-size: 0.9rem; color: var(--muted); }
.nav a, .sub a, .leaflet-popup-content a { color: var(--accent); }
.nav a { font-weight: 600; text-decoration: none; }
h1 { font-size: 1.3rem; margin: 0; text-wrap: balance; }
.sub { color: var(--muted); font-size: 0.88rem; margin: 0; }
.toolbar { display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: center; font-size: 0.92rem; }
select { font: inherit; padding: 5px 9px; border: 1px solid var(--line); border-radius: 6px; background: var(--paper); color: var(--fg); }
select:focus-visible, input:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.key { display: inline-flex; align-items: center; gap: 5px; color: var(--muted); }
.dot { width: 11px; height: 11px; border-radius: 50%; display: inline-block; opacity: .8; }
#map { flex: 1 1 auto; min-height: 420px; border: 1px solid var(--line); border-radius: 8px; }
.leaflet-container { font-family: var(--font-body); }
.leaflet-popup-content { font-size: 14px; }
.leaflet-popup-content b { font-weight: 700; }
@media (max-width: 600px) { #map { min-height: 65vh; } }
__NAVCSS__
</style>
__CITYBAR__
<header>
  __CITYNAV__
  <h1>Karte: Adressbücher der Stadt Bern __VOLLIST__</h1>
  <p class="sub">Stand __DATE__ · Kreisfläche = Zahl der Einträge je Strasse. Lage: Mittelpunkt der Häuser nach der Hausnummerierung 1882, sonst OpenStreetMap (heutige Strassenmitte). __UNPLACED__</p>
  <p class="sub" id="subh" hidden>__HX_SUB__</p>
</header>
<div class="toolbar">
  <select id="vol" aria-label="Band">__VOLOPTIONS__</select>
  <select id="mode" aria-label="__HX_MODE__"><option value="s">__HX_STREETS__</option><option value="h">__HX_HOUSES__</option></select>
  <select id="tab" aria-label="Verzeichnis"><option value="">Einwohner und Berufsregister</option><option value="e">Einwohner</option><option value="b">Berufsregister</option><option value="h">__HX_TAB_H__</option></select>
  <label><input type="checkbox" id="tel"> nur mit Telefon ☏</label>
  <input type="checkbox" id="showMuni" hidden>
  <input type="checkbox" id="showStreet" checked hidden>
  <span class="sub" id="sum" aria-live="polite"></span>
</div>
<div id="map" role="region" aria-label="Karte"></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>
<script>
const VOLS = __VOLS__;
const MUNI = __MUNI__;      // [Name, lat, lon, {Zähler}]
const STREETS = __STREETS__; // [Gemeinde, Strasse, lat, lon, {Zähler}, [Schreibweisen]]
const HOUSES = __HOUSES__;   // [lat, lon, «Strasse Nr.» 1882, alte Nr., {Zähler}] (nur 1883–84, 1900)
const HX = __HX__;           // scripts/site_haeuser.py
const $ = id => document.getElementById(id);
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
function esc(s) { return String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
const map = L.map('map', { scrollWheelZoom: true }).setView([46.948, 7.445], 14);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' }).addTo(map);
const muniLayer = L.layerGroup().addTo(map), streetLayer = L.layerGroup().addTo(map), houseLayer = L.layerGroup().addTo(map);
function n(c) {
  const vols = $('vol').value ? [$('vol').value] : VOLS, tabs = $('tab').value ? [$('tab').value] : ['e', 'b'], t = $('tel').checked ? 't' : '';
  let s = 0; for (const v of vols) for (const k of tabs) s += c[v + k + t] || 0; return s;
}
function link(params) {
  const p = new URLSearchParams({ tab: { b: 'berufe', h: 'haeuser' }[$('tab').value] || 'einwohner', ...params });
  if ($('vol').value) p.set('vol', $('vol').value);
  if ($('tel').checked) p.set('tel', '1');
  return 'korrektur/?' + p.toString();
}
function draw() {
  muniLayer.clearLayers(); streetLayer.clearLayers();
  const mc = css('--muni'), sc = css('--street');
  let tm = 0, ts = 0;
  const maxM = Math.max(1, ...MUNI.map(m => n(m[3]))), maxS = Math.max(1, ...STREETS.map(x => n(x[4])));  // Fläche relativ zum grössten Kreis
  if ($('showMuni').checked) for (const [name, lat, lon, c] of MUNI) {
    const k = n(c); tm += k; if (!k) continue;
    L.circleMarker([lat, lon], { radius: 4 + 36 * Math.sqrt(k / maxM), color: mc, weight: 1.5, fillColor: mc, fillOpacity: 0.25 })
      .bindPopup(`<b>${esc(name)}</b><br>${k.toLocaleString('de-CH')} Einträge<br><a href="${link({ gem: name })}">Einträge zeigen</a>`)
      .bindTooltip(`${name}: ${k}`).addTo(muniLayer);
  }
  if ($('showStreet').checked) for (const [m, st, lat, lon, c, vars] of STREETS) {
    const k = n(c); ts += k; if (!k) continue;
    L.circleMarker([lat, lon], { radius: 2.5 + 22 * Math.sqrt(k / maxS), color: sc, weight: 1, fillColor: sc, fillOpacity: 0.5 })
      .bindPopup(`<b>${esc(st)}</b><br>${k.toLocaleString('de-CH')} Einträge<br><small>gedruckt: ${vars.map(esc).join(', ')}</small><br><a href="${link({ sk: st })}">Einträge zeigen</a>`)
      .bindTooltip(`${st}: ${k}`).addTo(streetLayer);
  }
  $('sum').textContent = `${ts.toLocaleString('de-CH')} Einträge an verorteten Strassen`;
  houseLayer.clearLayers();
  if ($('mode').value === 'h') {
    streetLayer.clearLayers();
    const maxH = Math.max(1, ...HOUSES.map(x => n(x[4])));
    let th = 0;
    for (const [lat, lon, addr, old, c] of HOUSES) {
      const k = n(c); th += k; if (!k) continue;
      L.circleMarker([lat, lon], { radius: 2 + 10 * Math.sqrt(k / maxH), color: sc, weight: 1, fillColor: sc, fillOpacity: 0.55 })
        .bindPopup(`<b>${esc(addr)}</b>${old ? ` · ${esc(HX.old)} ${esc(old)}` : ''}<br>${k.toLocaleString('de-CH')} ${esc(HX.map_entries)}<br><a href="${link({ f: 'haus_1882~eq~' + addr })}">${esc(HX.map_show)}</a>`)
        .bindTooltip(`${addr}: ${k}`).addTo(houseLayer);
    }
    $('sum').textContent = `${th.toLocaleString('de-CH')} ${HX.map_sum_houses}`;
  }
  $('subh').hidden = $('mode').value !== 'h';
}
for (const id of ['vol', 'tab', 'tel', 'showMuni', 'showStreet', 'mode']) $(id).addEventListener('change', draw);
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', draw);
draw();
</script>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    muni, street, variants, _ = counts()
    mpts = load_points("municipalities.csv", lambda r: r["municipality"])
    spts = load_points("streets.csv", lambda r: (r["municipality"], r["street_norm"]))
    manual = GEO / "streets_manual.csv"
    if manual.exists():
        spts.update({(r["municipality"], r["street_norm"]): (float(r["lat"]), float(r["lon"]))
                     for r in csv.DictReader(manual.open(encoding="utf-8")) if r["lat"]})
    M = []  # eine Gemeinde: keine Gemeindekreise
    S, lost_streets, lost_entries = [], 0, 0
    for (m, st), c in sorted(street.items()):
        if (m, st) in spts:
            S.append([m, st, *spts[(m, st)], dict(c), [v for v, _ in variants[(m, st)].most_common(4)]])
        else:
            lost_streets += 1
            lost_entries += sum(v for k, v in c.items() if not k.endswith("t"))
    total = sum(sum(v for k, v in c.items() if not k.endswith("t")) for c in street.values())
    fmt = lambda x: f"{x:,}".replace(",", "\u202f")
    unplaced = (f"{len(S)} von {len(street)} Strassennamen verortet; {fmt(lost_entries)} von {fmt(total)} Einträgen mit "
                f"Strasse liegen an Strassen ohne Punkt (anderer Name heute, selten gedruckt oder Lesefehler).")
    vols = baende.volumes()
    labels = {v: baende.label(v, r["title"]) for v, r in vols.items()}
    span = f"{min(vols)[:4]}–{max(vols, key=baende.ordnung)[:4]}"
    vollist = " und ".join([", ".join(labels[v] for v in list(vols)[:-1]), labels[list(vols)[-1]]]) if len(vols) > 1 else labels[list(vols)[0]]
    html = (TEMPLATE.replace("__CITYBAR__", site_nav.city_bar('bern', 'de')).replace("__CITYNAV__", site_nav.city_nav(f'Bern {span}', 'https://github.com/thodel/adressbuecher-bern', "map", 'de', extra=[("abdeckung", "abdeckung.html", "Abdeckung")])).replace("__NAVCSS__", site_nav.CSS).replace("__MUNI__", json.dumps(M, ensure_ascii=False, separators=(",", ":")))
            .replace("__VOLS__", json.dumps(list(vols)))
            .replace("__VOLOPTIONS__", baende.menu(vols, max(vols, key=baende.ordnung), labels, "alle Bände"))
            .replace("__SPAN__", span).replace("__VOLLIST__", vollist)
            .replace("__STREETS__", json.dumps(S, ensure_ascii=False, separators=(",", ":")))
            .replace("__HOUSES__", json.dumps(house_counts(), ensure_ascii=False, separators=(",", ":")))
            .replace("__HX__", json.dumps({k: SH.t(k) for k in ("old", "map_entries", "map_show", "map_sum_houses")}, ensure_ascii=False))
            .replace("__HX_MODE__", SH.t("map_mode")).replace("__HX_STREETS__", SH.t("map_streets"))
            .replace("__HX_HOUSES__", SH.t("map_houses")).replace("__HX_TAB_H__", SH.t("map_tab_h"))
            .replace("__HX_SUB__", SH.t("map_sub_houses"))
            .replace("__UNPLACED__", unplaced).replace("__REPO__", REPO_URL)
            .replace("__DATE__", date.today().strftime("%d.%m.%Y")))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    site_fonts.copy(args.out)
    print(f"{unplaced} → {args.out}")


if __name__ == "__main__":
    main()
