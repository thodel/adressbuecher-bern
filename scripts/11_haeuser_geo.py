"""11_haeuser_geo.py — Einträge 1883–84 und 1900 über die Hausnummern-Tabelle 1882 auf das Haus verorten.

    python scripts/11_haeuser_geo.py                                  # mit den Kopien in web/geo/
    python scripts/11_haeuser_geo.py --frueh ~/Repos/adressbuecher-bern-frueh --commit <sha>   # Kopien erneuern

Die Bände 1883–84 und 1900 haben schon die neuen Hausnummern von 1882. «Die Häuser-Nummerirung in Bern» (1882) ist in
adressbuecher-bern-frueh gelesen und verortet (data/csv/07_hausnummern_1882.csv: Strasse, neue Nummer, alte
Quartiernummer, Koordinaten). Dazu kommt data/csv/08_entry_houses.csv von dort: welche Einträge der frühen Bände
(1795–1848) über ihre alte Quartiernummer an welchem Haus von 1882 stehen. Beide liegen als Kopie in web/geo/
(Herkunfts-Commit in web/geo/hausnummern_1882_source.txt), damit der Bau ohne bern-frueh läuft.

Für jeden Eintrag mit Strasse und Nummer (Einwohner, Berufsregister, Häuserverzeichnis):

1. Strasse auflösen: Abkürzung ausschreiben (`10_geo.norm_street`: «Neueng.» → Neuengasse), Schreibweisen aus
   web/geo/streets_alias.csv, 1900 umgestellte Namen («Bollwerk (Aeusseres)» → Aeusseres Bollwerk), sonst eine
   Abkürzung, die genau eine Strasse der Tabelle beginnt («Metzg.» → Metzgergasse), sonst ein sehr ähnlicher Name
   (difflib ≥ 0,9; «aehnlich»).
2. Nummer suchen: zuerst genau («5 a»), sonst ohne Buchstaben («5»).

Ergebnis web/geo/haeuser.csv, eine Zeile je Eintrag mit Strasse:
    entry_id, street_1882, no, match (haus | ohne_buchstabe | strasse), how (wie die Strasse gefunden wurde),
    lat, lon, precision (Lage des Hauses nach bern-frueh: genau, zwischen Nachbarnummern …), old (alte Nummer 1882,
    «grün 2»), frueh (Anzahl Einträge der frühen Bände am selben Haus), frueh_ids (bis zu 5, älteste zuerst).
«strasse» heisst: Strasse gefunden, Nummer nicht (Lage = Mittelpunkt der Häuser der Strasse 1882).
"""
from __future__ import annotations

import argparse
import csv
import difflib
import importlib
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import baende  # noqa: E402

geo = importlib.import_module("10_geo")
norm_street = geo.norm_street

ROOT = Path(__file__).resolve().parents[1]
CSV_DIR = ROOT / "data" / "csv"
GEO = ROOT / "web" / "geo"
HN = GEO / "hausnummern_1882.csv"
FRUEH = GEO / "frueh_haeuser.csv"
SOURCE = GEO / "hausnummern_1882_source.txt"
OUT = GEO / "haeuser.csv"
VOLUMES = ("1883", "1900")
HN_FIELDS = ["street", "new", "old", "quarter", "lat", "lon", "geo_precision", "second_street", "second_new"]
FRUEH_FIELDS = ["entry_id", "volume", "quarter", "old_no", "new_1882"]
OUT_FIELDS = ["entry_id", "street_1882", "no", "match", "how", "lat", "lon", "precision", "old", "frueh", "frueh_ids"]


def copy_sources(frueh: Path, commit: str) -> None:
    """Die beiden Tabellen aus bern-frueh (Spalten, die hier gebraucht werden) nach web/geo/ kopieren."""
    for src, dst, fields in ((frueh / "data/csv/07_hausnummern_1882.csv", HN, HN_FIELDS),
                             (frueh / "data/csv/08_entry_houses.csv", FRUEH, FRUEH_FIELDS)):
        with src.open(encoding="utf-8") as fh, dst.open("w", newline="", encoding="utf-8") as out:
            w = csv.DictWriter(out, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(r for r in csv.DictReader(fh) if r.get("new_1882", "x") or r.get("street"))
    SOURCE.write_text(f"thodel/adressbuecher-bern-frueh {commit}\n"
                      "data/csv/07_hausnummern_1882.csv → web/geo/hausnummern_1882.csv\n"
                      "data/csv/08_entry_houses.csv → web/geo/frueh_haeuser.csv\n", encoding="utf-8")


def key_no(no: str) -> str:
    return re.sub(r"[\s.]", "", no or "").lower()


def first_no(s: str) -> str:
    """«24/26» → 24, «20 u. 22» → 20, «5 a» → 5a, «19 a—c» → 19a."""
    m = re.match(r"\s*\(?(\d+)\s?([a-z])?(?![a-z])", s or "")
    return (m.group(1) + (m.group(2) or "")) if m else ""


class Table:
    """Häuser 1882: (Strasse klein, Nummer) → Zeile; Strassen und ihre Mittelpunkte."""

    def __init__(self) -> None:
        self.house: dict[tuple[str, str], dict] = {}
        self.names: dict[str, str] = {}
        pts: dict[str, list] = defaultdict(list)
        for r in csv.DictReader(HN.open(encoding="utf-8")):
            for st, no in ((r["street"], r["new"]), (r["second_street"], r["second_new"])):
                if st and no:
                    low = st.lower().replace("ß", "ss")
                    self.names.setdefault(low, st)
                    self.house.setdefault((low, key_no(no)), r)
                    if r["lat"]:
                        pts[low].append((float(r["lat"]), float(r["lon"])))
        self.centre = {k: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v)) for k, v in pts.items()}
        self.alias = {k.lower(): v.lower() for k, v in geo.ALIAS.items()}

    def street(self, raw: str) -> tuple[str, str]:
        """Gedruckte Strasse → (Strasse der Tabelle klein, wie gefunden) oder («», «»)."""
        raw = re.sub(r"\s+", " ", raw or "").strip(" .,")
        if not raw:
            return "", ""
        m = re.match(r"^(.+?) \((Aeusseres|Inneres|Alter|Oberer|Unterer|Kleiner|Neue|Ob\.|Unt\.)\)$", raw)
        if m:  # 1900: «Bollwerk (Aeusseres)»
            raw = f"{m.group(2)} {m.group(1)}"
        raw = re.sub(r"\s*\((?:[^)]*Seite|Sonnseite|Schattseite)\)", "", raw)
        n = norm_street(raw)
        for cand, how in ((n, "genau"), (self.alias.get(n.lower(), ""), "alias"),
                          (n + "asse" if n.endswith("g") else "", "genau")):
            c = cand.lower().replace("ß", "ss")
            if c and c in self.names:
                return c, how
            if c and self.alias.get(c, "") in self.names:
                return self.alias[c], "alias"
        low = n.lower().replace("ß", "ss")
        # Abkürzung, die genau eine Strasse beginnt: «Metzgergasse» aus «Metzg.» (norm_street macht daraus «Metzgasse»)
        m = re.match(r"^(.*?)(gasse|strasse|platz|weg)$", low)
        if m and len(m.group(1)) >= 4:
            hits = [s for s in self.names if s.startswith(m.group(1)) and s.endswith(m.group(2))]
            if len(hits) == 1:
                return hits[0], "abkuerzung"
        hit = self.skeleton(re.sub(r"(?<=[a-zäöü])[- ](?=[a-zäöü])", "", raw))  # «Münz-graben», «Läuf erplatz»
        if hit:
            return hit, "abkuerzung"
        hits = difflib.get_close_matches(low, list(self.names), n=2, cutoff=0.9)
        if len(hits) == 1 or (len(hits) == 2 and difflib.SequenceMatcher(None, low, hits[0]).ratio()
                              > difflib.SequenceMatcher(None, low, hits[1]).ratio()):
            return hits[0], "aehnlich"
        return "", ""

    SUFFIX = (("str", "strasse"), ("gr", "graben"), ("pl", "platz"), ("gg", "gasse"), ("g", "gasse"), ("w", "weg"))

    def skeleton(self, raw: str) -> str:
        """Gekürzt ohne Vokale: «Grchtg» → gerechtigkeitsgasse, «Aarbgg» → aarbergergasse, «Inn. Bollw» → inneres
        bollwerk, «Längg., Vereinsw» → vereinsweg. Die Buchstaben müssen der Reihe nach im Namen stehen, die ersten
        erste am Anfang, die Endung passen; nur ein eindeutiger Treffer zählt."""
        a = raw.rsplit(",", 1)[-1].strip(" .").lower().replace("ß", "ss")
        if len(a) < 4:
            return ""
        tries = [(a, "")]
        for short, full in self.SUFFIX:
            if a.endswith(short) and not a.endswith(full):
                tries.insert(0, (a[: -len(short)], full))
                break

        def sub(name: str, letters: list[str]) -> bool:
            it = iter(name)
            return all(c in it for c in letters)
        for stem, want in tries:
            letters = [c for c in stem if c.isalnum()]
            hits = [n for n in self.names if n[0] == stem[0] and sub(n, letters)
                    and (not want or want in n or (want == "gasse" and "gäss" in n))]
            if len(hits) == 1:
                # ohne Endung ist ein ganzes Wort meist das Quartier, nicht die Strasse («Weissenbühl», «Ostermundigen»,
                # «Sandrain», «Mattenh.» ≠ Weissenbühlweg, Ostermundigenstrasse, Sandrainstrasse, Mattenhofstrasse)
                stem_hit = re.sub(r"(strasse|weg|gasse|platz)$", "", hits[0])
                if not want and stem_hit != hits[0] and sub(stem_hit, letters):  # auch «Mattenh.» = Mattenhof
                    return ""
                return hits[0]
        return ""

    def find(self, raw_street: str, raw_no: str) -> dict | None:
        st, how = self.street(raw_street)
        if not st:
            return None
        no = first_no(raw_no)
        r, match = self.house.get((st, key_no(no))) if no else None, "haus"
        if not r and no and not no.isdigit():
            r, match = self.house.get((st, key_no(re.sub(r"[a-z]$", "", no)))), "ohne_buchstabe"
        if r and r["lat"]:
            lat, lon, prec = r["lat"], r["lon"], r["geo_precision"]
        elif st in self.centre:  # Nummer nicht in der Tabelle oder Haus dort ohne Punkt
            lat, lon, prec = f"{self.centre[st][0]:.6f}", f"{self.centre[st][1]:.6f}", "Mittelpunkt der Strasse"
            match = "haus_ohne_punkt" if r else "strasse"
        else:
            return None
        return {"street_1882": self.names[st], "no": no if r else "", "match": match, "how": how,
                "lat": lat, "lon": lon, "precision": prec,
                "old": f"{r['quarter']} {r['old']}".strip() if r else "", "_key": (st, key_no(no)) if r else None}


def frueh_index() -> dict[tuple[str, str], list[tuple[str, str]]]:
    """(Strasse klein, Nummer) → [(Band, entry_id)] der frühen Bände, aus new_1882 («Brunngasse 4; Brunngasshalde 21»)."""
    out: dict[tuple[str, str], list] = defaultdict(list)
    if not FRUEH.exists():
        return out
    for r in csv.DictReader(FRUEH.open(encoding="utf-8")):
        for addr in (r["new_1882"] or "").split(";"):
            m = re.match(r"^\s*(.+?)\s+(\d+\s?[a-z]?)\s*$", addr)
            if m:
                out[(m.group(1).lower().replace("ß", "ss"), key_no(m.group(2)))].append((r["volume"], r["entry_id"]))
    return out


def rows_to_place() -> list[tuple[str, str, str]]:
    """(entry_id, Strasse, Nummer) aller Einträge 1883–84 und 1900 mit Strasse."""
    out = []
    for teil in ("einwohner", "berufe"):
        for v in VOLUMES:
            p = baende.datei(teil, v, CSV_DIR)
            if p.exists():
                out += [(r["entry_id"], r["street_raw"], r["building_no"])
                        for r in csv.DictReader(p.open(encoding="utf-8")) if r["street_raw"]]
    for v in VOLUMES:
        p = CSV_DIR / f"05_haeuser_{v}.csv"
        if p.exists():
            for r in csv.DictReader(p.open(encoding="utf-8")):
                if r["street_raw"]:
                    out.append((r["entry_id"], r["street_raw"], r["nos"].split(";")[0] if r["nos"] else r["building_no"]))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--frueh", type=Path, help="Checkout von adressbuecher-bern-frueh (Kopien erneuern)")
    ap.add_argument("--commit", help="Commit von bern-frueh, aus dem die Kopien stammen (sonst HEAD des Checkouts)")
    args = ap.parse_args()
    if args.frueh:
        commit = args.commit or subprocess.run(["git", "-C", str(args.frueh), "rev-parse", "HEAD"], capture_output=True,
                                               text=True, check=True).stdout.strip()
        copy_sources(args.frueh, commit)
    t, fr = Table(), frueh_index()
    out, stats, missing = [], Counter(), Counter()
    for eid, st, no in rows_to_place():
        part = eid.split("-")[1]
        hit = t.find(st, no)
        if not hit:
            stats[(part, "keine")] += 1
            missing[norm_street(st)] += 1
            continue
        stats[(part, hit["match"])] += 1
        early = sorted(fr.get(hit.pop("_key"), [])) if hit["match"] != "strasse" else []
        hit.pop("_key", None)
        out.append({"entry_id": eid, **hit, "frueh": len(early) or "", "frueh_ids": ";".join(i for _v, i in early[:5])})
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=OUT_FIELDS)
        w.writeheader()
        w.writerows(out)
    total = Counter()
    for (part, m), n in stats.items():
        total[part] += n
    for part in sorted(total):
        print(part, total[part], {m: n for (p, m), n in sorted(stats.items()) if p == part})
    print("mit frühen Einträgen:", sum(1 for r in out if r["frueh"]))
    print("häufigste Strassen ohne Treffer:", missing.most_common(25))
    print(f"{len(out)} Zeilen → {OUT}")


if __name__ == "__main__":
    main()
