"""90_seite.py — die Einträge als durchsuchbare statische Seite (GitHub Pages).

    python scripts/90_seite.py --out _site

Schreibt `index.html` und je Band `data/<Band>.json` nach --out. Die Seite lädt einen Band erst, wenn er
gebraucht wird (zuerst der neueste), weil alle Bände zusammen zu gross wären.

Quellen: data/csv/00_volumes.csv (Bandliste), 04_entries_<Band>.csv, 04_berufe_<Band>.csv, 03_sections.csv,
data/review/flags.csv (falls vorhanden) und web/erara_pages.csv (Seite → e-rara-Canvas). Bei 1883 und 1900
ist die Seite die PDF-Seite (PDF-Seite k = Canvas k−1, das PDF hat ein Deckblatt), bei den übrigen Bänden die
Bildnummer bei e-rara (Canvas, 1-basiert).
Jede Zeile verlinkt ihre Seite auf e-rara; die Bilder selbst werden nicht eingebettet.

Reiter, Suche, Filter und Flagging je Zeile wie bei Aarau, Basel und Baden: ein Flag wird im Browser
gespeichert und als CSV exportiert; `scripts/91_merge_flags.py` mischt ihn nach data/review/flags.csv.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import importlib
import io
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
norm_street = importlib.import_module("10_geo").norm_street
import site_nav  # noqa: E402  gemeinsame Navigation und Feldsuche aller Adressbuch-Seiten
import site_fonts  # noqa: E402  Schriften lokal (fonts/)
import baende  # noqa: E402  Bände und Dateien je Band
import site_haeuser as SH  # noqa: E402  Texte für Häuser und Haus 1882 (de/fr/en)

CSV_DIR = Path("data/csv")
REVIEW = Path("data/review/flags.csv")
ERARA = Path("web/erara_pages.csv")
TELEFON = Path("web/telefon.csv")  # aus scripts/80_telefon.py
REPO_URL = "https://github.com/thodel/adressbuecher-bern"
VOLUME_ROWS = baende.volumes()  # data/csv/00_volumes.csv, aufsteigend
VOLUMES = {v: r["title"] for v, r in VOLUME_ROWS.items()}
VOL_LABEL = {v: baende.label(v, r["title"]) for v, r in VOLUME_ROWS.items()}
DEFAULT_VOLUME = max(VOLUMES, key=baende.ordnung)  # neuester Band, im Menü vorgewählt
PDF_VOLUMES = {"1883", "1900"}  # Seite = PDF-Seite; sonst Bildnummer bei e-rara
# Zusatz zum Berufsregister je Band (im Abschnitt «Bände»)
BERUFE_ZUSATZ = {"1900": " mit patentierten Berufen, Gasthöfen und Wirtschaften"}
# Stichprobe von Hand (Anteil voll korrekter Einträge); neue Bände aus scripts/weekly/ingested.csv
STICHPROBE = {"1883": 84, "1900": 83}
INGESTED = Path("scripts/weekly/ingested.csv")
# Leser je Band, aus der Spalte parse_method
READERS = {
    "qwen3.8-27b, Bild 2x": ("qwen3.8", "qwen3.8 (Universität Bern) auf den PDFs von e-rara (700–1000 px breit), "
                             "Seitenbild 2× vergrössert"),
    "gemini-3.5-flash (Antwort gemini-3.6-flash), IIIF bis 1600 px":
        ("Gemini", "Gemini 3.5 Flash von Google (die Antwort nennt 3.6 Flash) auf den Seitenbildern von e-rara "
                   "über IIIF, bis 1600 px breit"),
}


def vol_options(volumes, default: str) -> str:
    """Bandmenü der Seite (baende.menu); bis 26.11.2026 von Hand im HTML (1900, 1883–84, beide Bände)."""
    return baende.menu(volumes, default, VOL_LABEL)


def stichprobe() -> dict[str, int]:
    """Band → Prozent voll korrekter Einträge; ingested.csv schreibt «17/20»."""
    out = dict(STICHPROBE)
    if INGESTED.exists():
        for r in csv.DictReader(INGESTED.open(encoding="utf-8")):
            a, _, b = r.get("sample", "").partition("/")
            if a.strip().isdigit() and b.strip().isdigit() and int(b):
                out[r["volume"]] = round(100 * int(a) / int(b))
    return out


def span(vs) -> str:
    vs = sorted(vs, key=baende.ordnung)
    return f"{vs[0][:4]}–{vs[-1][:4]}" if len(vs) > 1 else vs[0][:4]


def liste(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " und " + xs[-1]


def sections() -> dict[str, dict[str, tuple[int, int]]]:
    out: dict[str, dict] = defaultdict(dict)
    with (CSV_DIR / "03_sections.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            out[r["volume"]][r["section"]] = (int(r["page_from"]), int(r["page_to"]))
    return out


def titleinfo() -> dict[str, str]:
    with ERARA.open(encoding="utf-8") as fh:
        return {r["volume"]: r["erara_titleinfo"] for r in csv.DictReader(fh)}


def band_items(n: dict, readers: dict[str, list[str]], probe: dict[str, int]) -> str:
    """Der Abschnitt «Bände»: je Band Umfang, Seiten, Leser und Stichprobe, neuester zuerst."""
    sec, ti, out = sections(), titleinfo(), []
    fmt = lambda x: f"{x:,}".replace(",", " ")
    for v in sorted(VOLUMES, key=baende.ordnung, reverse=True):
        s, pre = sec.get(v, {}), "PDF-S." if v in PDF_VOLUMES else "Bild"
        ew, be = s.get("einwohner"), s.get("berufe")
        text = f'<li><b>{VOL_LABEL[v]}</b> · {fmt(n["einwohner"][v])} Einwohner'
        text += f" ({pre} {ew[0]}–{ew[1]})" if ew else ""
        text += f', {fmt(n["berufe"][v])} Einträge im Berufsregister{BERUFE_ZUSATZ.get(v, "")}'
        text += f" ({'S.' if v in PDF_VOLUMES else pre} {be[0]}–{be[1]})" if be else ""
        if n.get("haeuser", {}).get(v):
            text += f', {fmt(n["haeuser"][v])} {SH.t("band_houses")}'
        rs = [READERS.get(m, (m, m))[0] for m in readers.get(v, [])]
        if rs:
            text += f". Gelesen mit {liste(rs)}"
        if v in probe:
            text += f", Stichprobe {probe[v]}&nbsp;% voll korrekt"
        if v in ti:
            text += f'. <a href="https://www.e-rara.ch/bes_1/periodical/titleinfo/{ti[v]}">e-rara</a>'
        out.append(text + "</li>")
    return "\n          ".join(out)

TABS = [
    ("einwohner", "Einwohner", "04_entries_<Band>.csv",
     ["entry_id", "volume", "page", "surname", "alliance_name", "forename", "title", "civil_status",
      "occupation_raw", "street_raw", "building_no", "phone_flag", "telefon", "other_volume", "authority", "haus", "zeitreise", "entry_type",
      "parse_confidence", "qa_flags", "text", "street_key", "haus_1882"]),
    ("berufe", "Berufsregister", "04_berufe_<Band>.csv",
     ["entry_id", "volume", "page", "heading", "surname", "alliance_name", "forename", "title", "civil_status",
      "occupation_raw", "origin_raw", "street_raw", "building_no", "phone_flag", "telefon", "other_volume", "authority", "haus", "zeitreise", "entry_type",
      "parse_confidence", "qa_flags", "text", "street_key", "haus_1882"]),
    # Häuser- und Eigentümerverzeichnis, nur 1883 und 1900 (scripts/05_haeuser.py); phone_flag nur für die Zählung
    ("haeuser", SH.t("tab"), "05_haeuser_<Band>.csv",
     ["entry_id", "volume", "page", "street_raw", "street_side", "quarter", "building_nos", "house_name", "surname",
      "alliance_name", "forename", "title", "civil_status", "occupation_raw", "haus", "zeitreise", "entry_type",
      "parse_confidence", "qa_flags", "text", "street_key", "haus_1882", "phone_flag"]),
]

LABELS = {"entry_id": "ID", "volume": "Band", "page": "Seite", "surname": "Name", "alliance_name": "Allianz",
          "forename": "Vorname", "title": "Titel", "civil_status": "Stand", "occupation_raw": "Beruf",
          "origin_raw": "Zusatz", "street_raw": "Strasse", "building_no": "Nr.", "phone_flag": "Tel.",
          "entry_type": "Typ", "parse_confidence": "Konfidenz", "qa_flags": "Hinweise", "heading": "Rubrik",
          "text": "Gelesene Zeile", "telefon": "Telefonbuch",
          "other_volume": "Anderer Band", "authority": "Normdaten", "zeitreise": "Karte damals",
          **SH.t("labels")}

QA = {"street_rare": "Strasse nur einmal im Band",
      "dehyphen": "Zeilenend-Trennung zusammengezogen",
      "hyphen": "Trennstrich mitten im Wort",
      "surname_split": "Familienname vom Allianznamen getrennt",
      "triple": "dreifacher Buchstabe gekürzt",
      "alliance_from_forename": "Allianzname stand im Vornamen",
      "alliance_from_text": "Allianzname aus dem Text ergänzt",
      "unreadable": "unleserliche Stelle [?]",
      "fliesstext": "aus einem Absatz geteilt (Fliesstext)",
      "ohne_text": "Modell gab nur die Felder, nicht die Zeile",
      "rubrik_vorseite": "Rubrik von der Vorseite fortgesetzt",
      **SH.t("qa")}

REASONS = ["Lesefehler", "Feld falsch", "Eintrag falsch getrennt", "Rubrik falsch", "Quelle: Druckfehler",
           "Dublette", "Anderes"]


def load_phone() -> dict[str, str]:
    """entry_id → «Stufe|Jahr|Name|Strasse|Nummer|Einheit|Bild» aus web/telefon.csv."""
    if not TELEFON.exists():
        return {}
    with TELEFON.open(encoding="utf-8") as fh:
        return {r["entry_id"]: "|".join(r[k].replace("|", "/") for k in ("how", "ptt_year", "ptt_name", "ptt_street",
                                                                        "ptt_phone", "entity_id", "image"))
                for r in csv.DictReader(fh)}


PHONE = load_phone()


def load_simple(path: str, fields: tuple[str, ...]) -> dict[str, str]:
    p = Path(path)
    if not p.exists():
        return {}
    with p.open(encoding="utf-8") as fh:
        return {r["entry_id"]: "|".join(r[k].replace("|", "/") for k in fields) for r in csv.DictReader(fh)}


BAENDE_CSV, BAENDE_DIR = Path("web/baende.csv"), Path("web/baende")  # aus scripts/81_baende.py
OTHER_FIELDS = ("tier", "other_volume", "other_id", "other_text", "evidence")


def pack_other() -> None:
    """web/baende.csv (nicht im Repo) → web/baende/<Band>.csv.gz, je Band des Eintrags (entry_id beginnt mit dem
    Band, z. B. «1893s-einwohner-…»).

    81_baende.py, das in allen adressbuecher-* gleich ist, schreibt eine einzige .csv; mit 15 Bänden waren es am
    27.11.2026 57 MB, über der Warnschwelle von GitHub (50 MB), und Strom A bringt 23 Bände mehr. Wie in
    adressbuecher-zuerich (f4e6f2e) darum eine Datei je Band. Gepackt wird nur, wenn die .csv neuer ist als alle
    Teile; Teile ohne Zeilen werden gelöscht. mtime=0, damit gleiche Daten gleiche Bytes geben."""
    parts = sorted(BAENDE_DIR.glob("*.csv.gz"))
    if not BAENDE_CSV.exists() or (parts and BAENDE_CSV.stat().st_mtime <= max(q.stat().st_mtime for q in parts)):
        return
    with BAENDE_CSV.open(encoding="utf-8", newline="") as fh:
        rd = csv.reader(fh)
        head = next(rd)
        rows: dict[str, list[list[str]]] = defaultdict(list)
        for r in rd:
            rows[r[0].split("-")[0]].append(r)
    BAENDE_DIR.mkdir(parents=True, exist_ok=True)
    for q in parts:
        if q.name.split(".")[0] not in rows:
            q.unlink()
    for volume, rs in rows.items():
        with gzip.GzipFile(BAENDE_DIR / f"{volume}.csv.gz", "wb", mtime=0) as gz, \
                io.TextIOWrapper(gz, encoding="utf-8", newline="") as dst:
            w = csv.writer(dst)  # \r\n wie DictWriter in 81_baende.py
            w.writerow(head)
            w.writerows(rs)


def load_other() -> dict[str, str]:
    """entry_id → Treffer im anderen Band (wie bisher der letzte Treffer je Eintrag). Im Repo liegt
    web/baende/<Band>.csv.gz (siehe pack_other); alle Zeilen eines Eintrags stehen im Teil seines Bandes."""
    pack_other()
    out: dict[str, str] = {}
    for gz in sorted(BAENDE_DIR.glob("*.csv.gz")):
        with gzip.open(gz, "rt", encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                out[r["entry_id"]] = "|".join(r[k].replace("|", "/") for k in OTHER_FIELDS)
    return out


OTHER = load_other()  # 81_baende.py
AUTH = load_simple("web/normdaten.csv", ("tier", "label", "life", "hls_id", "qid", "gnd", "field", "note"))  # 82_normdaten.py


def load_haus() -> dict[str, list[str]]:
    """entry_id → [«Treffer|Strasse Nr.|alte Nr.|E|N|Lage|frühe Einträge|IDs», «Strasse Nr.»] aus web/geo/haeuser.csv
    (scripts/11_haeuser_geo.py); E/N in LV95 für die Zeitreise."""
    p = Path("web/geo/haeuser.csv")
    if not p.exists():
        return {}
    out = {}
    with p.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            e, n = lv95(float(r["lat"]), float(r["lon"])) if r["lat"] else ("", "")
            addr = f'{r["street_1882"]} {r["no"]}'.strip()
            out[r["entry_id"]] = ["|".join(str(x).replace("|", "/") for x in (r["match"], addr, r["old"], e, n, r["precision"],
                                                                                r["frueh"], r["frueh_ids"])),
                                  addr if r["no"] else ""]
    return out


def lv95(lat: float, lon: float) -> tuple[int, int]:
    """WGS84 → LV95 (Näherung von swisstopo, auf ~1 m genau)."""
    p, l = (lat * 3600 - 169028.66) / 10000, (lon * 3600 - 26782.5) / 10000
    e = 2600072.37 + 211455.93 * l - 10938.51 * l * p - 0.36 * l * p * p - 44.54 * l ** 3
    n = 1200147.07 + 308807.95 * p + 3745.25 * l * l + 76.63 * p * p - 194.56 * l * l * p + 119.79 * p ** 3
    return round(e), round(n)


def load_geo() -> dict[str, list[int]]:
    """«Gemeinde|Strassenschlüssel» bzw. «Gemeinde|» → [E, N] für den Link auf die Zeitreise von swisstopo."""
    out = {}
    out["Bern|"] = list(lv95(46.9480, 7.4474))  # Zytglogge
    for name, key in (("streets.csv", lambda r: r["municipality"] + "|" + r["street_norm"]),
                      ("streets_manual.csv", lambda r: r["municipality"] + "|" + r["street_norm"])):
        p = Path("web/geo") / name
        if p.exists():
            for r in csv.DictReader(p.open(encoding="utf-8")):
                if r["lat"]:
                    out[key(r)] = list(lv95(float(r["lat"]), float(r["lon"])))
    return out


GEO = load_geo()
HAUS = load_haus()  # 11_haeuser_geo.py


def load_rows() -> dict[str, dict[str, list[list[str]]]]:
    """Band → Reiter → Zeilen."""
    out: dict[str, dict[str, list]] = defaultdict(lambda: {k: [] for k, *_ in TABS})
    for key, _label, _fname, cols in TABS:
        csv_rows, fieldnames = [], []
        for p in baende.dateien(key, CSV_DIR):
            with p.open(encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                csv_rows += list(reader)
                fieldnames += [f for f in reader.fieldnames or [] if f not in fieldnames]
        cols += site_nav.extra_columns(csv_rows, fieldnames, cols)  # alle CSV-Angaben durchsuchbar
        for r in csv_rows:
            r["qa_flags"] = " ".join(r.get("qa_flags", "").replace(";", " ").split())
            r["telefon"] = PHONE.get(r["entry_id"], "")
            r["street_key"] = norm_street(r["street_raw"]) if r.get("street_raw") else ""
            r["other_volume"] = OTHER.get(r["entry_id"], "")
            r["authority"] = AUTH.get(r["entry_id"], "")
            r["zeitreise"] = ""  # im Browser aus GEO bzw. haus
            r["haus"], r["haus_1882"] = HAUS.get(r["entry_id"], ["", ""])
            out[r["volume"]][key].append([r.get(c, "") for c in cols])
    return out


def load_pages() -> dict[str, dict[str, list[str]]]:
    """Band → PDF-Seite → [Canvas-ID, gedruckte Seite]."""
    out: dict[str, dict[str, list[str]]] = defaultdict(dict)
    with ERARA.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            out[r["volume"]][r["pdf_page"]] = [r["canvas_id"], r["canvas_label"].strip("[]")]
    return out


def volume_readers() -> dict[str, list[str]]:
    """Band → Leser (parse_method), in der Reihenfolge des ersten Auftretens."""
    out: dict[str, list[str]] = defaultdict(list)
    for key, *_ in TABS:
        for p in baende.dateien(key, CSV_DIR):
            with p.open(encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    if r["parse_method"] and r["parse_method"] not in out[r["volume"]]:
                        out[r["volume"]].append(r["parse_method"])
    return out


def by_reader(readers: dict[str, list[str]]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    for v in sorted(readers, key=baende.ordnung):
        for m in readers[v]:
            out[m].append(v)
    return out


def note_readers(readers: dict[str, list[str]]) -> str:
    groups = by_reader(readers)
    if len(groups) == 1:
        (m,) = groups
        return f"Der Text stammt vom Sprachmodell {READERS.get(m, (m,))[0]} und wurde nicht nachkorrigiert."
    parts = [f"{READERS.get(m, (m,))[0]} ({liste([VOL_LABEL[v] for v in vs])})" for m, vs in groups.items()]
    return f"Der Text stammt von Sprachmodellen, {liste(parts)}, und wurde nicht nachkorrigiert."


def page_ids() -> str:
    pdf = sorted(PDF_VOLUMES & set(VOLUMES), key=baende.ordnung)
    rest = [v for v in VOLUMES if v not in PDF_VOLUMES]
    t = "«Seite» nennt die gedruckte Seitenzahl, die ID "
    if not rest:
        return t + "die Seite im PDF."
    if not pdf:
        return t + "die Bildnummer bei e-rara."
    return t + f"die Seite im PDF ({liste([VOL_LABEL[v] for v in pdf])}) bzw. die Bildnummer bei e-rara (übrige Bände)."


def haus_stat(rows) -> str:
    """Wie viele Einträge 1883–84 und 1900 auf ein Haus verortet sind (Satz für «Über die Daten»)."""
    if not HAUS:
        return ""
    parts = []
    for v in sorted(PDF_VOLUMES & set(VOLUMES), key=baende.ordnung):
        idx = {k: cols.index("haus") for k, _l, _f, cols in TABS}
        n = sum(len(rows[v][k]) for k in ("einwohner", "berufe"))
        h = sum(1 for k in ("einwohner", "berufe") for r in rows[v][k] if r[idx[k]].split("|")[0] in ("haus", "ohne_buchstabe"))
        fmt = lambda x: f"{x:,}".replace(",", "\u202f")
        parts.append(SH.t("stat_item").format(vol=VOL_LABEL[v], h=fmt(h), n=fmt(n), p=round(100 * h / n) if n else 0))
    return SH.t("stat").format(f" {SH.t('and')} ".join(parts))


def load_flags() -> list[dict]:
    if not REVIEW.exists():
        return []
    with REVIEW.open(encoding="utf-8") as fh:
        return [{"table": r["table"], "id": r["id"], "reason": r["reason"], "note": r["note"]}
                for r in csv.DictReader(fh) if r.get("status", "open") != "fixed"]


TEMPLATE = r"""<!doctype html>
<html lang="de">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Adressbücher Bern __SPAN__</title>
<meta name="description" content="Einträge der Adressbücher der Stadt Bern __VOLLIST__, maschinell gelesen mit __READERS__, durchsuchbar nach Name, Beruf und Strasse, mit Link auf die Seite bei e-rara.">
<link rel="stylesheet" href="fonts/fonts.css">
<style>
/* Layout: Werkzeug wie Aarau/Basel/Baden — Kopf mit Hinweis und Filtern, darunter eine Tabelle, die den Rest füllt. */
:root {
  --bg: #f6f5f1; --paper: #ffffff; --fg: #1d2129; --muted: #5c6370; --line: #d9d7cf;
  --accent: #7a2e2e; --accent-soft: #f1e3e1; --ok: #2f6f4e; --warn: #9a6b11; --bad: #a33a2a; --flag: #fff3c4;
  --note-bg: #fbf4e2; --note-line: #e2cf9c;
  --font-body: "Source Sans 3", "Segoe UI", system-ui, sans-serif;
  --font-data: "Source Code Pro", ui-monospace, Menlo, monospace;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg: #15171b; --paper: #1d2026; --fg: #e8e6df; --muted: #a39f94; --line: #353942;
  --accent: #d08a84; --accent-soft: #3a2626; --ok: #7fc39d; --warn: #d9b35a; --bad: #e08a79; --flag: #3b3418;
  --note-bg: #2a2619; --note-line: #5a4d2a; color-scheme: dark } }
:root[data-theme="dark"] {
  --bg: #15171b; --paper: #1d2026; --fg: #e8e6df; --muted: #a39f94; --line: #353942;
  --accent: #d08a84; --accent-soft: #3a2626; --ok: #7fc39d; --warn: #d9b35a; --bad: #e08a79; --flag: #3b3418;
  --note-bg: #2a2619; --note-line: #5a4d2a; color-scheme: dark }
[hidden] { display: none !important; }
html, body { height: 100%; }
body { background: var(--bg); color: var(--fg); font-family: var(--font-body); font-size: 15px; line-height: 1.4;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px));
  padding-block: 16px; display: flex; flex-direction: column; gap: 10px; box-sizing: border-box; margin: 0; }
header { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 20px; }
.nav { font-size: 0.9rem; color: var(--muted); }
.nav a, td a, .note a, .sub a, footer a { color: var(--accent); }
.nav a { font-weight: 600; text-decoration: none; }
.nav a:hover, .nav a:focus-visible { text-decoration: underline; }
h1 { font-size: 1.3rem; margin: 0; font-weight: 700; letter-spacing: -0.01em; text-wrap: balance; }
.sub { color: var(--muted); font-size: 0.88rem; margin: 0; }
.note { background: var(--note-bg); border: 1px solid var(--note-line); border-radius: 8px; padding: 8px 12px; font-size: 0.9rem; }
.note p { margin: 0; }
.note details { margin-top: 4px; }
.note summary { cursor: pointer; color: var(--accent); font-weight: 600; }
.note .cols { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 4px 24px; margin-top: 6px; }
.note h2 { font-size: 0.95rem; margin: 6px 0 2px; }
.note ul { margin: 0; padding-left: 1.2em; }
.note li { margin: 2px 0; }
.toolbar { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; }
.tabs { display: flex; gap: 4px; flex-wrap: wrap; }
button { font: inherit; cursor: pointer; }
.tabs button { font-weight: 600; background: transparent; color: var(--muted); border: 1px solid var(--line); border-radius: 999px; padding: 4px 12px; }
.tabs button[aria-selected="true"] { background: var(--accent); border-color: var(--accent); color: #fff; }
button:focus-visible, input:focus-visible, select:focus-visible, summary:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
input[type="search"], select, input[type="text"] { font: inherit; padding: 5px 9px; border: 1px solid var(--line); border-radius: 6px; background: var(--paper); color: var(--fg); min-width: 0; max-width: 100%; }
input#q { flex: 1 1 220px; }
input#street { flex: 0 1 180px; }
.chip { display: inline-flex; gap: 6px; align-items: center; background: var(--accent-soft); border: 1px solid var(--accent); border-radius: 999px; padding: 2px 4px 2px 10px; font-size: 0.88rem; }
.chip button { border: 0; background: transparent; color: var(--accent); font-weight: 700; padding: 0 6px; }
.count { color: var(--muted); font-variant-numeric: tabular-nums; font-size: 0.9rem; }
.flagbar { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; padding: 8px 12px; border: 1px solid var(--line); border-radius: 8px; background: var(--paper); font-size: 0.9rem; }
.flagbar .n { font-weight: 700; color: var(--accent); font-variant-numeric: tabular-nums; }
.btn { border: 1px solid var(--line); background: var(--paper); color: var(--fg); border-radius: 6px; padding: 4px 10px; }
.btn.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
.wrap { flex: 1 1 auto; min-height: 320px; overflow: auto; border: 1px solid var(--line); border-radius: 8px; background: var(--paper); }
table { border-collapse: collapse; width: max-content; min-width: 100%; font-size: 13.5px; }
th, td { text-align: left; padding: 4px 8px; border-bottom: 1px solid var(--line); vertical-align: top; white-space: nowrap; max-width: 32ch; overflow: hidden; text-overflow: ellipsis; }
td.wide { white-space: normal; max-width: 48ch; }
th { position: sticky; top: 0; background: var(--paper); font-size: 0.76rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); z-index: 1; }
td.num, td.id { font-family: var(--font-data); font-variant-numeric: tabular-nums; font-size: 12.5px; }
td button.st { border: 0; background: none; padding: 0; color: var(--fg); text-decoration: underline dotted; text-underline-offset: 2px; text-decoration-color: var(--muted); }
tr.flagged td { background: var(--flag); }
tr.reported td:first-child::before { content: "✓ "; color: var(--ok); font-weight: 700; }
.pill { display: inline-block; border-radius: 999px; padding: 0 8px; font-size: 0.74rem; font-weight: 600; line-height: 1.5; }
.pill.high { background: color-mix(in srgb, var(--ok) 18%, transparent); color: var(--ok); }
.pill.medium { background: color-mix(in srgb, var(--warn) 18%, transparent); color: var(--warn); }
.qa { display: inline-block; border: 1px solid var(--line); border-radius: 4px; padding: 0 5px; margin-right: 3px; font-size: 0.74rem; color: var(--muted); }
.star { color: var(--accent); font-weight: 700; }
td.act { white-space: nowrap; }
td.act select, td.act input { font-size: 12.5px; padding: 2px 5px; }
td.act input[type="text"] { width: 14ch; }
td.act a { color: var(--muted); font-size: 12px; margin-left: 6px; }
.more { display: block; width: 100%; padding: 8px; background: var(--accent-soft); color: var(--fg); border: 0; }
.legend { color: var(--muted); font-size: 0.84rem; margin: 0; }
.legend b { color: var(--fg); }
.loading { padding: 16px; color: var(--muted); }
footer { color: var(--muted); font-size: 0.8rem; }
#toast { position: fixed; bottom: calc(12px + env(safe-area-inset-bottom, 0px)); right: calc(12px + env(safe-area-inset-right, 0px)); background: var(--fg); color: var(--bg); padding: 8px 14px; border-radius: 8px; font-size: 0.9rem; }
@media (max-width: 600px) { body { font-size: 14px; } th, td { max-width: 22ch; } td.act input[type="text"] { width: 9ch; } .flagbar .sub { display: none; } .wrap { min-height: 70vh; } input#street { flex: 1 1 140px; } }
__NAVCSS__
@media (prefers-reduced-motion: reduce) { * { transition: none !important; } }
</style>
__CITYBAR__
<header>
  __CITYNAV__
  <h1>Adressbücher der Stadt Bern __VOLLIST__</h1>
  <p class="sub">Stand __DATE__ · __SUBPARTS__ Die früheren Bände 1795–1848 stehen auf einer <a href="https://thodel.github.io/adressbuecher-bern-frueh/">eigenen Seite</a>.</p>
</header>
<section class="note" aria-label="Hinweis zu den Daten">
  <p><b>Maschinell gelesen, nicht von Hand korrigiert.</b> __NOTE_READERS__ In einer Stichprobe waren __NOTE_SAMPLE__ der Einträge zeichengenau und richtig in Felder getrennt; die Fehler sind meist einzelne Buchstaben in Namen und Strassen. <b>Im Zweifel die Seite auf e-rara ansehen</b> (Link in der Spalte «Seite»).</p>
  <details id="about">
    <summary>Über die Daten: Umfang, Lücken, Lizenz</summary>
    <div class="cols">
      <div>
        <h2>Bände</h2>
        <ul>
          __BANDS__
        </ul>
        <h2>Wie gelesen</h2>
        <ul>
          __HOW__
          <li>«Hinweise» sind automatische Markierungen, keine Korrekturen; Konfidenz «medium» heisst, ein Hinweis spricht für Prüfung.</li>
          <li>Strassennamen stehen wie gedruckt, oft abgekürzt («Neueng.», «Kramg.»).</li>
        </ul>
      </div>
      <div>
        <h2>Nicht enthalten</h2>
        <ul>
          <li>__NOTINCL__</li>
          <li>Der Band 1860 (Fraktur): in der Probe waren nur 40–60&nbsp;% der Einträge korrekt.</li>
        </ul>
        <h2>Telefonbuch</h2>
        <ul><li>Einträge mit Telefon sind, wo möglich, mit dem PTT-Telefonbuch verbunden: zuerst über die gedruckte Nummer und den Familiennamen (höchstens 5 Jahre Abstand), sonst über die Verknüpfung von <a href="https://thodel.github.io/vernetzte-schweiz/">Vernetzte Schweiz</a>, sonst wenn im Telefonbuch der Gemeinde genau eine Person mit diesem Namen und Vornamen steht. __TELSTAT__</li></ul>
        <h2>Verknüpfungen</h2>
        <ul>
          <li><b>Anderer Band:</b> __NOTHER__ Einträge sind automatisch mit derselben Person im anderen Band verbunden (gleicher Familienname, passender Vorname, dazu Beruf, Strasse, Allianzname); mehrdeutige Fälle bleiben offen.</li>
          <li><b>Normdaten:</b> __NAUTHOK__ Einträge sind mit einer Person des HLS verknüpft und am Artikel <b>geprüft</b> (Ehefrau, Beruf, Ort, Jahre); __NAUTH__ weitere haben einen <b>ungeprüften</b> Kandidaten aus dem HLS bzw. Wikidata (Person mit Bezug zur Gemeinde, lebte im Jahr des Bandes, Name und Vorname passen, Beruf passt zum Feld oder der Name ist selten).</li>
          <li>__ABOUTHOUSES__</li>
          <li>__ABOUTHAUS1882__</li>
          <li><b>Karte damals:</b> Link auf die Siegfriedkarte des Jahres (swisstopo Zeitreise) an der Strasse (Lage nach der Hausnummerierung 1882 bzw. OpenStreetMap), sonst an der Stadtmitte. Dazu die <a href="karte.html">Karte</a> aller Einträge.</li>
        </ul>
        <h2>Seitenbilder</h2>
        <ul><li>Die Scans liegen öffentlich auf <a href="https://www.e-rara.ch/">e-rara</a> und werden nur verlinkt. __PAGEIDS__</li></ul>
        <h2>Lizenz</h2>
        <ul><li>Die Bücher erschienen vor 1914, ihr Inhalt ist gemeinfrei. Daten <a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0 1.0</a> (gelesen mit __READERS__, Leser je Band unter «Bände»), Code <a href="__REPO__/blob/main/LICENSE">MIT</a>. CSV im <a href="__REPO__/tree/main/data/csv">Repo</a>.</li></ul>
      </div>
    </div>
  </details>
</section>
<div class="toolbar">
  <div class="tabs" role="tablist" id="tabs"></div>
  <select id="vol" aria-label="Band">__VOLOPTIONS__</select>
  <select id="conf" aria-label="Konfidenz"><option value="">alle Konfidenzen</option><option value="high">high</option><option value="medium">medium</option></select>
  <select id="qa" aria-label="Hinweis"><option value="">alle Hinweise</option><option value="-">ohne Hinweis</option></select>
  <input id="street" type="search" list="streets" placeholder="Strasse …" aria-label="Strasse (Anfang)">
  <datalist id="streets"></datalist>
  <select id="tel" aria-label="Telefon"><option value="">Telefon: alle</option><option value="1">mit ☏</option><option value="link">mit Telefonbuch-Eintrag</option><option value="none">☏, kein Eintrag gefunden</option></select>
  <span class="chip" id="skchip" hidden>Strasse (Karte) = <b id="sklabel"></b><button type="button" id="skclear" aria-label="Strassenfilter entfernen">✕</button></span>
  <label><input type="checkbox" id="onlyflag"> nur markierte</label>
  <input id="q" type="search" placeholder="Suchen: Name, Beruf, Strasse, Rubrik, ID …" aria-label="Suchen">
  <span class="count" id="count" aria-live="polite"></span>
</div>
__FSPANEL__
<div class="flagbar">
  <span><span class="n" id="nflags">0</span> Flags in diesem Browser · <span id="nreported">0</span> bereits im Repo gemeldet</span>
  <button class="btn primary" id="dl">Flags als CSV herunterladen</button>
  <button class="btn" id="copy">CSV in die Zwischenablage</button>
  <button class="btn" id="clear">Flags löschen</button>
  <span class="sub">Danach: <code>python scripts/91_merge_flags.py &lt;datei.csv&gt;</code> und committen.</span>
</div>
<p class="legend"><b>Seite</b> = gedruckte Seitenzahl, Link öffnet die Seite auf e-rara · <b>Strasse</b> anklicken filtert · <b>Konfidenz</b>: high = keine Auffälligkeit, medium = ein Hinweis spricht für Prüfung · <b>Hinweise</b>: Maus darüber für Erklärung · <b>☏</b> = Telefon genannt · <b>Telefonbuch</b>: passender Eintrag im PTT-Telefonbuch, Link auf die Person bei Vernetzte Schweiz und aufs Seitenbild; «nummer» = gleiche Nummer und Name, «name» = einzige Person mit Name und Vorname, sonst die Stufe der Verknüpfung von Vernetzte Schweiz · <b>Anderer Band</b>: dieselbe Person im anderen Band (automatisch, Stufe) · <b>Normdaten</b>: ungeprüfte Kandidaten aus HLS und Wikidata · __LEGENDHAUS__ · <b>Karte damals</b>: Siegfriedkarte des Jahres bei swisstopo · <b>✓</b> = Flag schon im Repo</p>
<div class="wrap"><table id="t"><thead></thead><tbody></tbody></table><div class="loading" id="loading" hidden>Band wird geladen …</div><button class="more" id="more" hidden>weitere Zeilen zeigen</button></div>
<footer>Daten CC0 1.0 · Code MIT · Seitenbilder: e-rara · Quelle für <a href="https://thodel.github.io/vernetzte-schweiz/">Vernetzte Schweiz 1860–1914</a></footer>
<div id="toast" hidden></div>
<script>
__FSJS__
const FSTX = __FSTX__;
const META = __META__;
const LABELS = __LABELS__;
const QA = __QA__;
const GEO = __GEO__;
const HX = __HX__;  // scripts/site_haeuser.py
const HOW = {nummer: 'gleiche Telefonnummer und Familienname', sicher: 'Vernetzte Schweiz: sicher', wahrscheinlich: 'Vernetzte Schweiz: wahrscheinlich', möglich: 'Vernetzte Schweiz: möglich (nur Name)', name: 'einzige Person dieses Namens und Vornamens im Telefonbuch der Gemeinde'};
const REASONS = __REASONS__;
const REPORTED = __REPORTED__;
const REPO = "__REPO__";
const PAGE = 300;
const KEY = 'bern.flags.v1';
const VOLS = {};   // Band → {einwohner: [...], berufe: [...], pages: {...}}
const P = new URLSearchParams(location.search);
let tab = P.get('tab') && META.tabs[P.get('tab')] ? P.get('tab') : 'einwohner';
let shown = PAGE;
let skF = P.get('sk') || '';
let flags = {};
try { flags = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { flags = {}; }
const reported = {}; for (const f of REPORTED) reported[f.table + '|' + f.id] = f;
const $ = id => document.getElementById(id);
const tabsEl = $('tabs'), q = $('q'), vol = $('vol'), conf = $('conf'), qa = $('qa'), street = $('street'), tel = $('tel'), onlyflag = $('onlyflag');
const thead = document.querySelector('#t thead'), tbody = document.querySelector('#t tbody'), more = $('more'), count = $('count');
for (const k in QA) { const o = document.createElement('option'); o.value = k; o.textContent = QA[k]; qa.appendChild(o); }
for (const k in META.tabs) { const b = document.createElement('button'); b.setAttribute('role', 'tab'); b.textContent = `${META.tabs[k].label} (${META.tabs[k].n.toLocaleString('de-CH')})`; b.dataset.k = k; b.onclick = () => { tab = k; shown = PAGE; render(); }; tabsEl.appendChild(b); }
function esc(s) { return String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
function save() { try { localStorage.setItem(KEY, JSON.stringify(flags)); } catch (e) {} }
function toast(msg) { const t = $('toast'); t.textContent = msg; t.hidden = false; setTimeout(() => { t.hidden = true; }, 2500); }
function loadVol(v) {
  if (VOLS[v]) return Promise.resolve(VOLS[v]);
  return fetch(`data/${v}.json`).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(d => (VOLS[v] = d));
}
function wanted() { return vol.value ? [vol.value] : Object.keys(META.volumes); }
function scan(v, page) {
  const p = VOLS[v] && VOLS[v].pages[page];
  if (!p) return esc(page);
  return `<a href="https://www.e-rara.ch/bes_1/periodical/pageview/${esc(p[0])}" target="_blank" rel="noopener" title="${esc(META.pdf.includes(v) ? 'PDF-S.' : 'Bild')} ${esc(page)} auf e-rara">S. ${esc(p[1])} ↗</a>`;
}
function issueUrl(r) {
  const cols = META.tabs[tab].cols, id = r[0];
  const p = VOLS[r[1]] && VOLS[r[1]].pages[r[2]];
  const body = `Tabelle: ${META.tabs[tab].label}\nID: ${id}\nBand ${r[1]}, ${META.pdf.includes(r[1]) ? 'PDF-Seite' : 'Bild'} ${r[2]}${p ? ', e-rara https://www.e-rara.ch/bes_1/periodical/pageview/' + p[0] : ''}\n\nGelesene Zeile:\n${r[cols.indexOf('text')] ?? ''}\n\nProblem:\n`;
  return `${REPO}/issues/new?title=${encodeURIComponent('Flag ' + id)}&labels=${encodeURIComponent('review')}&body=${encodeURIComponent(body)}`;
}
function cell(col, v, r) {
  if (col === 'other_volume') {
    if (!v) return '<td></td>';
    const [tier, ov, oid, otext, ev] = v.split('|');
    return `<td><a href="?tab=einwohner&vol=${esc(ov)}&q=${encodeURIComponent(oid)}" title="${esc(otext + ' · ' + ev)}">${esc(ov)} ↗</a> <span class="pill ${tier === 'sicher' ? 'high' : 'medium'}">${esc(tier)}</span></td>`;
  }
  if (col === 'authority') {
    if (!v) return '<td></td>';
    const [tier, label, life, hls, qid, gnd, field, note] = v.split('|');
    const links = [hls ? `<a href="https://hls-dhs-dss.ch/de/articles/${esc(hls)}/" target="_blank" rel="noopener">HLS</a>` : '',
      qid ? `<a href="https://www.wikidata.org/wiki/${esc(qid)}" target="_blank" rel="noopener">Wikidata</a>` : '',
      gnd ? `<a href="https://d-nb.info/gnd/${esc(gnd)}" target="_blank" rel="noopener">GND</a>` : ''].filter(Boolean).join(' · ');
    return `<td class="wide" title="${esc([field, note].filter(Boolean).join(' · '))}">${esc(label)} <small>${esc(life)}</small> · ${links} <span class="pill ${tier === 'geprüft' ? 'high' : 'medium'}" title="${tier === 'geprüft' ? 'am HLS-Artikel geprüft' : 'ungeprüfter Kandidat'}">${tier === 'geprüft' ? (note.startsWith('plausibel') ? 'geprüft: plausibel' : 'geprüft') : esc(tier) + ', ungeprüft'}</span></td>`;
  }
  if (col === 'haus') {
    if (!v) return '<td></td>';
    const [m, addr, old, , , prec, nf, ids] = v.split('|');
    const byYear = {}; for (const id of (ids ? ids.split(';') : [])) byYear[id.slice(0, 4)] = byYear[id.slice(0, 4)] || id;  // je Band der erste Eintrag
    const early = ids ? Object.entries(byYear).map(([y, id]) => `<a href="${HX.frueh}#v=search&f=${encodeURIComponent('entry_id~eq~' + id)}" target="_blank" rel="noopener" title="${esc(HX.early_tip)}">${esc(y)} ↗</a>`).join(' ') + (+nf > 1 ? ` (${+nf})` : '') : '';
    return `<td class="wide"><span title="${esc(HX.house_tip + ': ' + (HX.match[m] || m) + (prec ? ' · ' + prec : ''))}">${esc(addr)}</span>${m !== 'haus' ? ` <span class="pill medium">${esc(HX.match[m] || m)}</span>` : ''}${old ? ` · ${esc(HX.old)} ${esc(old)}` : ''}${early ? ` · ${esc(HX.early)}: ${early}` : ''}</td>`;
  }
  if (col === 'zeitreise') {
    const hv = (r[META.tabs[tab].cols.indexOf('haus')] || '').split('|');
    if (hv[3] && ['haus', 'ohne_buchstabe'].includes(hv[0])) return `<td><a href="https://map.geo.admin.ch/#/map?lang=de&center=${hv[3]},${hv[4]}&z=12&crosshair=marker&bgLayer=void&layers=ch.swisstopo.zeitreihen@year=${esc(r[1])}" target="_blank" rel="noopener" title="${esc(HX.house_tip)} (${esc(hv[5])}), Siegfriedkarte ${esc(r[1])} (swisstopo Zeitreise)">${esc(HX.zeit_house)} ${esc(r[1])} ↗</a></td>`;
    const g = GEO['Bern' + '|' + r[META.tabs[tab].cols.indexOf('street_key')]] || GEO['Bern' + '|'];
    if (!g) return '<td></td>';
    const exact = !!r[META.tabs[tab].cols.indexOf('street_key')] && !!GEO['Bern' + '|' + r[META.tabs[tab].cols.indexOf('street_key')]];
    return `<td><a href="https://map.geo.admin.ch/#/map?lang=de&center=${g[0]},${g[1]}&z=${exact ? 11 : 9}&crosshair=marker&bgLayer=void&layers=ch.swisstopo.zeitreihen@year=${esc(r[1])}" target="_blank" rel="noopener" title="${exact ? 'Strasse' : 'Gemeinde'} auf der Siegfriedkarte ${esc(r[1])} (swisstopo Zeitreise)">${exact ? 'Strasse' : 'Ort'} ${esc(r[1])} ↗</a></td>`;
  }

  if (col === 'page') return `<td class="num">${scan(r[1], v)}</td>`;
  if (col === 'parse_confidence') return `<td><span class="pill ${esc(v)}">${esc(v)}</span></td>`;
  if (col === 'phone_flag') return `<td class="num">${v === '1' ? '<span class="star" title="Telefon">☏</span>' : ''}</td>`;
  if (col === 'street_raw') return `<td>${v ? `<button type="button" class="st" data-s="${esc(v)}" title="nach ${esc(v)} filtern">${esc(v)}</button>` : ''}</td>`;
  if (col === 'telefon') {
    if (!v) return r[META.tabs[tab].cols.indexOf('phone_flag')] === '1' ? '<td class="sub">nicht gefunden</td>' : '<td></td>';
    const [how, year, name, st, phone, eid, img] = v.split('|');
    const tip = `Telefonbuch ${year}: ${name}${st ? ', ' + st : ''}${phone ? ', Nr. ' + phone : ''} · Zuordnung: ${HOW[how] || how}`;
    const main = eid ? `<a href="https://thodel.github.io/vernetzte-schweiz/#/e/${esc(eid)}" target="_blank" rel="noopener" title="${esc(tip)}">${esc(year)}${phone ? ' · Nr. ' + esc(phone) : ''}</a>` : `<span title="${esc(tip)}">${esc(year)}</span>`;
    return `<td>${main}${img ? ` · <a href="${esc(img)}" target="_blank" rel="noopener" title="Seite im Telefonbuch (PTT-Archiv)">Bild</a>` : ''} <span class="pill ${how === 'nummer' || how === 'sicher' ? 'high' : 'medium'}" title="${esc(HOW[how] || how)}">${esc(how)}</span></td>`;
  }
  if (col === 'qa_flags') return `<td>${v ? v.split(' ').map(x => `<span class="qa" title="${esc(QA[x] || x)}">${esc(x)}</span>`).join('') : ''}</td>`;
  if (col === 'entry_id') return `<td class="id">${esc(v)}</td>`;
  if (['building_no','volume'].includes(col)) return `<td class="num">${esc(v)}</td>`;
  if (['occupation_raw','text'].includes(col)) return `<td class="wide">${esc(v)}</td>`;
  return `<td>${esc(v)}</td>`;
}
function actCell(r) {
  const key = tab + '|' + r[0], f = flags[key] || {};
  const opts = ['<option value="">— Flag —</option>'].concat(REASONS.map(x => `<option value="${esc(x)}" ${f.reason === x ? 'selected' : ''}>${esc(x)}</option>`)).join('');
  return `<td class="act"><select data-key="${esc(key)}" data-f="reason" aria-label="Grund">${opts}</select> <input type="text" data-key="${esc(key)}" data-f="note" placeholder="Notiz" value="${esc(f.note || '')}" aria-label="Notiz"><a href="${issueUrl(r)}" target="_blank" rel="noopener">Issue</a></td>`;
}
let streetKey = '';
function streetList(rows, si) {
  const key = tab + '|' + vol.value; if (key === streetKey) return; streetKey = key;
  const n = {}; for (const r of rows) if (r[si]) n[r[si]] = (n[r[si]] || 0) + 1;
  $('streets').innerHTML = Object.entries(n).sort((a, b) => b[1] - a[1]).slice(0, 500).map(([s, c]) => `<option value="${esc(s)}">${c}</option>`).join('');
}
function syncUrl() {
  const p = new URLSearchParams();
  p.set('tab', tab); p.set('vol', vol.value || 'alle');
  if (conf.value) p.set('conf', conf.value); if (qa.value) p.set('qa', qa.value); if (tel.value) p.set('tel', tel.value); if (skF) p.set('sk', skF);
  if (street.value.trim()) p.set('str', street.value.trim());
  if (q.value.trim()) p.set('q', q.value.trim());
  FS.toParams(p);
  history.replaceState(null, '', location.pathname + '?' + p.toString() + (location.hash === '#suche' ? '#suche' : ''));
}
let seq = 0, fsTab = '';
function render() {
  for (const b of tabsEl.children) b.setAttribute('aria-selected', b.dataset.k === tab);
  const vs = wanted(), my = ++seq;
  if (vs.some(v => !VOLS[v])) {
    $('loading').hidden = false; $('loading').textContent = 'Band wird geladen …';
    Promise.all(vs.map(loadVol)).then(() => { if (my === seq) render(); }, e => { $('loading').textContent = 'Band konnte nicht geladen werden (' + e.message + ').'; });
    return;
  }
  $('loading').hidden = true;
  if (tab !== fsTab) { fsTab = tab; FS.refresh(); }
  const hide = META.tabs[tab].hide;
  const cols = META.tabs[tab].cols, oi = META.tabs[tab].cols.indexOf('other_volume'), all = vs.flatMap(v => VOLS[v][tab]);
  const needle = q.value.trim().toLowerCase(), c = conf.value, h = qa.value, s = street.value.trim().toLowerCase();
  const ci = cols.indexOf('parse_confidence'), hi = cols.indexOf('qa_flags'), si = cols.indexOf('street_raw');
  const pi = cols.indexOf('phone_flag'), ti = cols.indexOf('telefon'), t = tel.value, ki = cols.indexOf('street_key');
  $('skchip').hidden = !skF; if (skF) $('sklabel').textContent = skF;
  streetList(all, si);
  const rows = all.filter(r => (!c || r[ci] === c)
    && (!h || (h === '-' ? !r[hi] : (' ' + r[hi] + ' ').includes(' ' + h + ' ')))
    && (!s || r[si].toLowerCase().startsWith(s))
    && (!skF || r[ki] === skF)
    && (!t || (t === '1' ? r[pi] === '1' : t === 'link' ? !!r[ti] : r[pi] === '1' && !r[ti]))
    && (!onlyflag.checked || flags[tab + '|' + r[0]] || reported[tab + '|' + r[0]])
    && (!needle || r.filter((_, i) => i !== oi).join(' ').toLowerCase().includes(needle))
    && FS.test(r, cols));
  thead.innerHTML = '<tr><th>Flag</th>' + cols.filter(cc => !hide.includes(cc)).map(cc => `<th>${esc(LABELS[cc] || cc)}</th>`).join('') + '</tr>';
  tbody.innerHTML = rows.slice(0, shown).map(r => {
    const key = tab + '|' + r[0];
    const cls = (flags[key] && flags[key].reason ? 'flagged ' : '') + (reported[key] ? 'reported' : '');
    return `<tr class="${cls}" title="${reported[key] ? esc('gemeldet: ' + reported[key].reason + ' ' + reported[key].note) : ''}">${actCell(r)}${r.map((vv, i) => hide.includes(cols[i]) ? '' : cell(cols[i], vv, r)).join('')}</tr>`;
  }).join('');
  more.hidden = rows.length <= shown;
  count.textContent = `${Math.min(shown, rows.length).toLocaleString('de-CH')} von ${rows.length.toLocaleString('de-CH')} Zeilen`;
  $('nflags').textContent = Object.values(flags).filter(f => f.reason).length;
  $('nreported').textContent = REPORTED.length;
  syncUrl();
}
tbody.addEventListener('change', e => {
  const el = e.target, key = el.dataset.key; if (!key) return;
  flags[key] = flags[key] || {}; flags[key][el.dataset.f] = el.value;
  if (!flags[key].reason && !flags[key].note) delete flags[key];
  save(); const tr = el.closest('tr'); tr.classList.toggle('flagged', !!(flags[key] && flags[key].reason)); $('nflags').textContent = Object.values(flags).filter(f => f.reason).length;
});
tbody.addEventListener('click', e => {
  const b = e.target.closest('button.st'); if (!b) return;
  street.value = b.dataset.s; shown = PAGE; render();
});
function flagsCsv() {
  const q2 = s => '"' + String(s ?? '').replace(/"/g, '""') + '"';
  const lines = ['table,id,reason,note,by,date'];
  const today = new Date().toISOString().slice(0, 10);
  for (const key in flags) { const f = flags[key]; if (!f.reason) continue; const [t, id] = key.split('|'); lines.push([t, id, f.reason, f.note || '', '', today].map(q2).join(',')); }
  return lines.join('\n') + '\n';
}
$('dl').onclick = () => {
  const blob = new Blob(['﻿' + flagsCsv()], { type: 'text/csv;charset=utf-8' });
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `flags_bern_${new Date().toISOString().slice(0, 10)}.csv`; document.body.appendChild(a); a.click(); a.remove();
  toast('CSV wird heruntergeladen (falls gesperrt: Zwischenablage nutzen)');
};
$('copy').onclick = () => {
  const text = flagsCsv();
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(() => toast('CSV kopiert'), () => fallbackCopy(text)); else fallbackCopy(text);
};
function fallbackCopy(text) { const ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select(); try { document.execCommand('copy'); toast('CSV kopiert'); } catch (e) { toast('Kopieren nicht möglich: Text ist markiert'); } ta.remove(); }
$('clear').onclick = () => { if (!Object.keys(flags).length) return; flags = {}; save(); render(); toast('Flags gelöscht'); };
more.onclick = () => { shown += PAGE; render(); };
for (const el of [q, street]) el.addEventListener('input', () => { shown = PAGE; render(); });
for (const el of [vol, conf, qa, tel, onlyflag]) el.addEventListener('change', () => { shown = PAGE; render(); });
if (P.get('vol')) vol.value = P.get('vol') === 'alle' ? '' : P.get('vol');
if (P.get('conf')) conf.value = P.get('conf');
if (P.get('qa')) qa.value = P.get('qa');
if (P.get('tel')) tel.value = P.get('tel');
$('skclear').onclick = () => { skF = ''; shown = PAGE; render(); };
if (P.get('str')) street.value = P.get('str');
if (P.get('q')) q.value = P.get('q');
FS.init({ cols: () => META.tabs[tab].cols, skip: ['street_key', 'zeitreise', 'telefon', 'other_volume', 'authority'], labels: LABELS, tx: FSTX, first: 'surname', onChange: () => { shown = PAGE; render(); } });
render();
</script>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True, help="Zielordner")
    args = ap.parse_args()
    rows, pages = load_rows(), load_pages()
    (args.out / "data").mkdir(parents=True, exist_ok=True)
    for v in VOLUMES:
        payload = {**rows[v], "pages": pages[v]}
        p = args.out / "data" / f"{v}.json"
        p.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        missing = {r[2] for k in rows[v] for r in rows[v][k]} - set(pages[v])
        print(f"{v}: " + ", ".join(f"{k} {len(rows[v][k])}" for k in rows[v]) +
              f" → {p} ({p.stat().st_size / 1e6:.1f} MB); Seiten ohne e-rara-Link: {len(missing)}")
    n = {k: Counter() for k, *_ in TABS}
    for v in rows:
        for k in rows[v]:
            n[k][v] = len(rows[v][k])
    meta = {"volumes": VOLUMES, "pdf": sorted(PDF_VOLUMES & set(VOLUMES)),
            "tabs": {k: {"label": label, "cols": cols, "n": sum(n[k].values()), "hide": cols[cols.index("street_key"):]} for k, label, _f, cols in TABS}}
    ti = {k: cols.index("phone_flag") for k, _l, _f, cols in TABS}
    n_tel = sum(1 for v in rows for k in rows[v] for r in rows[v][k] if r[ti[k]] == "1")
    fmt = lambda x: f"{x:,}".replace(",", " ")
    reported = load_flags()
    readers = volume_readers()
    probe = stichprobe()
    html = (TEMPLATE.replace("__CITYBAR__", site_nav.city_bar('bern', 'de')).replace("__CITYNAV__", site_nav.city_nav(f'Bern {span(VOLUMES)}', REPO_URL, "entries", 'de', extra=[("abdeckung", "abdeckung.html", "Abdeckung")])).replace("__NAVCSS__", site_nav.CSS).replace("__FSPANEL__", site_nav.search_panel('de')).replace("__FSJS__", site_nav.FIELD_SEARCH_JS).replace("__FSTX__", json.dumps(site_nav.fs_texts('de'), ensure_ascii=False)).replace("__META__", json.dumps(meta, ensure_ascii=False))
            .replace("__LABELS__", json.dumps(LABELS, ensure_ascii=False))
            .replace("__QA__", json.dumps(QA, ensure_ascii=False))
            .replace("__GEO__", json.dumps(GEO, ensure_ascii=False, separators=(",", ":")))
            .replace("__HX__", json.dumps({k: SH.t(k) for k in ("match", "old", "early", "early_tip", "house_tip", "zeit_house")}
                                          | {"frueh": SH.FRUEH_URL}, ensure_ascii=False))
            .replace("__NOTHER__", f"{len(OTHER):,}".replace(",", "\u202f"))
            .replace("__NAUTHOK__", f"{(n_ok := sum(v.startswith('geprüft|') for v in AUTH.values())):,}".replace(",", "\u202f"))
            .replace("__NAUTH__", f"{len(AUTH) - n_ok:,}".replace(",", "\u202f"))
            .replace("__REASONS__", json.dumps(REASONS, ensure_ascii=False))
            .replace("__REPORTED__", json.dumps(reported, ensure_ascii=False))
            .replace("__BANDS__", band_items(n, readers, probe))
            .replace("__VOLOPTIONS__", vol_options(VOLUMES, DEFAULT_VOLUME))
            .replace("__SPAN__", span(VOLUMES))
            .replace("__VOLLIST__", liste([VOL_LABEL[v] for v in sorted(VOLUMES, key=baende.ordnung)])
                      if len(VOLUMES) <= 4 else span(VOLUMES))
            .replace("__READERS__", liste(sorted({READERS.get(m, (m,))[0] for ms in readers.values() for m in ms})))
            .replace("__NOTE_READERS__", note_readers(readers))
            .replace("__NOTE_SAMPLE__", liste([f"{probe[v]}&nbsp;% ({VOL_LABEL[v]})"
                                               for v in sorted(VOLUMES, key=baende.ordnung) if v in probe]))
            .replace("__HOW__", "\n          ".join(f"<li>{READERS.get(m, (m, m))[1]}: {liste([VOL_LABEL[v] for v in vs])}.</li>"
                                                     for m, vs in by_reader(readers).items()))
            .replace("__PAGEIDS__", page_ids())
            .replace("__TELSTAT__", f"{len(PHONE):,} von {n_tel:,} Einträgen mit Telefon haben einen Treffer.".replace(",", "\u202f"))
            .replace("__NOTINCL__", SH.t("not_included"))
            .replace("__SUBPARTS__", SH.t("sub"))
            .replace("__ABOUTHOUSES__", SH.t("about_houses"))
            .replace("__ABOUTHAUS1882__", SH.t("about_haus1882").replace("__HAUSSTAT__", haus_stat(rows)))
            .replace("__LEGENDHAUS__", SH.t("legend"))
            .replace("__REPO__", REPO_URL)
            .replace("__DATE__", date.today().strftime("%d.%m.%Y")))
    (args.out / "index.html").write_text(html, encoding="utf-8")
    site_fonts.copy(args.out)
    print(f"{len(reported)} gemeldete Flags → {args.out / 'index.html'}")


if __name__ == "__main__":
    main()
