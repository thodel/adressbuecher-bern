"""05_haeuser.py — Häuser- und Eigentümerverzeichnisse (1883–84 S. 247–277, 1900 S. 492–544) → CSV.

    python scripts/05_haeuser.py

Liest die Lesung von qwen3.8 (data/qwen/<Band>/entries.csv, ganze Bände gelesen) und schreibt je Band
data/csv/05_haeuser_<Band>.csv: ein Haus (oder eine Gruppe von Nummern mit demselben Eigentümer) je Zeile, mit
Strasse, Seite, Quartier (1900), Nummern, Hausname und Eigentümer. Die Lesung bleibt unverändert; Vorbild ist
05_buildings.py in adressbuecher-aarau (dort mit Bewohnern, hier stehen nur Eigentümer im Buch).

Aufbau der Verzeichnisse:

    Christoffelgasse (westliche Seite).        ← Strassentitel, Seite in Klammern (1883)
    3 Eidgenössische Bank.                     ← Nummer(n) Eigentümer
    11, 11 a u. b, Hauser, Karl u. Theodor     ← mehrere Nummern
    51 u. 51 a (Pilgerruh) Häberli, …          ← Hausname in Klammern nach der Nummer
    58 (11) Picard, Leopold, …                 ← Nummer in Klammern: an der zweiten Strasse
                                                 («Die eingeklammerten Nummern sind an der Grabenpromenade»)
    3 " (Primarschulhaus)                      ← " = derselbe Eigentümer wie oben

    Aarbergergasse.                            ← 1900: Strassentitel, darunter Quartier und Lage
    E Quart. Verbindet Waisenhausplatz 24 …    ← Quartier (Buchstaben der «Vormerkung», S. 492)
    a) Schattseite.                            ← Seite als eigener Titel

Das Modell hat Strasse, Nummer und Namen schon in Felder gelegt. Übernommen werden die Namensfelder; die Strasse
kommt aus dem Titel (das Feld `street` des Modells nur, wo der Titel bloss die Seite nennt), oben auf einer Seite
ohne Titel gilt die Strasse der Vorseite (`qa_flags` «strasse_vorseite»).
"""
from __future__ import annotations

import csv
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import convert  # noqa: E402  FIRM, WIDOW, METHOD wie bei den Einwohnern

ROOT = Path(__file__).resolve().parents[1]
QWEN = ROOT / "data" / "qwen"
CSV_DIR = ROOT / "data" / "csv"
PAGES = {"1883": (247, 277), "1900": (492, 544)}  # PDF-Seiten, am Bild geprüft (davor Wirtschaften, danach Kirchgemeinden bzw. Museen)

FIELDS = ["entry_id", "volume", "page", "section", "line_from", "line_to", "street_raw", "street_side", "quarter",
          "building_nos", "building_no", "nos", "nos_paren", "paren_street", "house_name", "owner_text",
          "owner_same_as_prev", "entry_type", "surname", "alliance_name", "forename", "title", "civil_status",
          "occupation_raw", "phone_flag", "heading", "parse_method", "parse_confidence", "text", "municipality",
          "qa_flags"]

# Quartiere und Fluren 1900 (Vormerkung S. 492)
QUARTERS_1900 = {
    "AB": "Schwarzes und Weisses Quartier", "C": "Grünes Quartier", "D": "Gelbes Quartier", "E": "Rotes Quartier",
    "F": "Inneres Länggass-Quartier", "G": "Mattenhof-Quartier", "H": "Marzili-Quartier", "J": "Sandrain-Flur",
    "K": "Weissenstein-Flur", "L": "Holligen-Flur", "M": "Aeusseres Länggass-Quartier", "N": "Enge-Flur",
    "O": "Felsenau-Flur", "P": "Bremgarten-Flur", "Q": "Könizberg-Flur", "R": "Kirchenfeld-Quartier",
    "S": "Brunnadern-Flur", "T": "Wittigkofen-Flur", "U": "Schosshalden-Flur", "V": "Baumgarten-Flur",
    "W": "Waldau-Flur", "X": "Altenberg-Quartier", "Y": "Lorraine-Quartier", "Z": "Wyler-Flur", "ZZ": "Wankdorf-Flur",
}

IGNORE_HEADING = re.compile(r"^(Haus-?\s?Nr\.?|Hauseigentümer\.?|Vormerkung\.?|Burgergemeinde|Einwohnergemeinde)$", re.I)
SIDE = re.compile(r"^(?:[ab]\)\s*)?(?P<side>(?:Sonn|Schatt)seite|(?:Oe|Ö|O)st(?:liche)?\s*Seite|Ostseite|Westseite|"
                  r"West(?:liche)?\s*Seite|östl\.\s*Seite|westl\.\s*Seite|Nordseite|Südseite)"
                  r"(?:\s+(?:und|u\.)\s+(?P<second>[\wÄÖÜäöü. -]+?))?\.?$", re.I)
DESC = re.compile(r"^(?P<q>(?:[A-Z]{1,2}\.?\s+){0,2}[A-Z]{1,2})\.?\s+(?:Quart(?:ier)?|Flur)\b\.?")
DISTRICT = re.compile(r"(Drittel|Quartier)$", re.I)
PAREN_NOTE = re.compile(r"eingeklammerten Nummern sind (?:an|auf|in) (?:der|dem|den)\s+(?P<st>[\wÄÖÜäöü-]+)", re.I)
DITTO = re.compile(r'^(?:["„“”]|Ders(?:elbe)?\.?|Dies(?:elbe|elben)?\.?|Id(?:em)?\.|dito|ditto)(?=\s|$|,)', re.I)
# Nur eine Gebäudeart, kein Eigentümer: das Modell liess «„ „» weg («15 „ „ Säge», 1883 S. 249, am Bild geprüft)
TYPE_ONLY = re.compile(r"^(Säge|Gyps?f?abrik|Magazin|Scheune|Remise|Stall|Schopf|Holzschopf|Waschhaus|Holzhaus|Werkstätte|"
                       r"Schulhaus|Turnhalle|Kohlenschopf|Schleife)\.?$")


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


SPLIT_WORD = re.compile(r"(?<=[a-zäöü])\s+(?=(?:gasse|strasse|rasse|weg|platz|promenade|halde|graben|rain)\b)")


def join_split(s: str) -> str:
    """«Worbst rasse», «Graben promenade» → ein Wort (Trennung am Zeilenende)."""
    return SPLIT_WORD.sub("", s)


def parse_heading(h: str) -> dict | None:
    """Strassentitel → {street, side, second}; None, wenn der Titel keine Strasse nennt."""
    h = clean(h).rstrip(".").strip()
    if not h or IGNORE_HEADING.match(h) or re.search(r"\d", h) or "," in h.split("(")[0] and len(h) > 60:
        return None
    if SIDE.match(h) or DESC.match(h):
        return None
    h = re.sub(r"\.\s+(?:Die eingeklammerten|(?:[A-Z]{1,2}\.?\s+){1,3}(?:Quart|Flur)).*$", "", h)
    second = ""
    m = re.search(r"\s*\((?:u\.|und)\s+(?P<s>[^)]+?)\.?\)", h)
    if m:
        second, h = m.group("s"), (h[:m.start()] + h[m.end():]).strip()
    side = ""
    m = re.search(r"\s*\((?P<s>[^)]*Seite|Sonnseite|Schattseite)\)", h, re.I)
    if m:
        side, h = m.group("s"), (h[:m.start()] + h[m.end():]).strip()
    m = re.search(r"\s+(?:und|u\.)\s+(?P<s>[\wÄÖÜäöü -]+)$", h)
    if m:
        second, h = m.group("s"), h[:m.start()].strip()
    h = h.strip(" .")
    if not h or DISTRICT.search(h) or not h[0].isupper():
        return None
    return {"street": join_split(h), "side": side, "second": join_split(second)}


NUM_TOKEN = re.compile(r"(?P<n>\d+)?\s?(?P<a>[a-z])?(?:\s*[—–-]\s*(?P<b>[a-z]))?")


def _expand(s: str) -> list[str]:
    out, base = [], ""
    for part in re.split(r"\s*(?:,|\bu\.|\bund\b)\s*", s or ""):
        m = NUM_TOKEN.fullmatch(part.strip(" ."))
        if not m or not (m.group("n") or m.group("a")):
            continue
        if m.group("n"):
            base = m.group("n")
        if not base:
            continue
        a, b = m.group("a"), m.group("b")
        if a and b and ord(b) >= ord(a):
            out += [f"{base}{chr(c)}" for c in range(ord(a), ord(b) + 1)]
        else:
            out.append(f"{base}{a or ''}")
    return out


def expand_nos(s: str) -> tuple[list[str], list[str]]:
    """«11, 11 a u. b» → [11, 11a, 11b]; «4 a—d» → [4a, 4b, 4c, 4d]; «58 (11)» → ([58], [11])."""
    paren = [g for g in re.findall(r"\(([^)]*)\)", s or "") if re.fullmatch(r"[\d\s,a-z.—–-]+|[\d\s,a-z.—–-]*u\.[\d\s,a-z.—–-]*", g)]
    main = re.sub(r"\([^)]*\)", " ", s or "")
    return _expand(main), [n for g in paren for n in _expand(g)]


def split_number(text: str, building_no: str) -> tuple[str, str]:
    """Die Nummern vorne im Text abtrennen → (Nummern wie gedruckt, Rest). Folgt building_no des Modells Zeichen
    für Zeichen (Leerzeichen, Kommas und Punkte im Text werden übersprungen); ohne building_no per Muster."""
    t = clean(text)
    want = re.sub(r"\s+", "", building_no or "")
    if want and t[:1] in "0123456789(":
        i = j = 0
        while i < len(t) and j < len(want):
            if t[i] == want[j]:
                i, j = i + 1, j + 1
            elif t[i] in " ,.":
                i += 1
            else:
                break
        if j == len(want):
            return t[:i].strip(" ,"), t[i:].lstrip(" ,.").strip()
    m = re.match(r"^((?:\(?\d+\s?[a-z]?\)?)(?:\s*(?:,|u\.|und|[—–-])\s*(?:\(?\d+\s?[a-z]?\)?|[a-z](?![\w.])))*)[\s,.]*", t)
    if m:
        return m.group(1).strip(" ,"), t[m.end():].strip()
    return "", t


def house_name(rest: str) -> tuple[str, str]:
    """«(Pilgerruh) Häberli, …» → («Pilgerruh», «Häberli, …»)."""
    m = re.match(r"^\(([^)]{2,60})\)\s*,?\s*", rest)
    if m and not re.fullmatch(r"\d+\s?[a-z]?", m.group(1)):
        return m.group(1).strip(), rest[m.end():].strip()
    return "", rest


def convert_volume(volume: str) -> tuple[list[dict], Counter]:
    a, b = PAGES[volume]
    rows = [r for r in csv.DictReader((QWEN / volume / "entries.csv").open(encoding="utf-8"))
            if a <= int(r["page"]) <= b]
    rows.sort(key=lambda r: (int(r["page"]), float(r["seq"])))
    out, stats = [], Counter()
    street = side = second = quarter = ""
    prev: dict | None = None
    page_seen = None
    for r in rows:
        page, seq = int(r["page"]), int(float(r["seq"]))
        text, heading = clean(r["text"]), clean(r["heading"])
        if heading.startswith("Vormerkung"):  # 1900 S. 492: Liste der Quartiere und Fluren
            stats["Vorbemerkung oder Verweis"] += 1
            continue
        flags = []
        new_page = page != page_seen
        page_seen = page
        h = parse_heading(heading)
        side_m = SIDE.match(heading.rstrip("."))
        model_st = parse_heading(r["street"]) if r["street"] and clean(r["street"]) != heading.rstrip(".") else None
        if h:
            cand = h
        elif side_m and model_st:
            cand = {**model_st, "side": side_m.group("side"), "second": side_m.group("second") or model_st["second"]}
        elif DESC.match(heading) and model_st:
            # 1900: das Modell setzte die Lagebeschreibung («G H Flur. Verbindet …») als Titel, die Strasse steht nur
            # im Feld street (S. 534 Schwarzthorstrasse, am Bild geprüft)
            cand = model_st
        elif not street and model_st:
            cand = model_st
        else:
            cand = None
            if new_page and street:
                flags.append("strasse_vorseite")
        if cand and cand["street"] != street:
            street, side, second, quarter = cand["street"], cand["side"], cand["second"], ""
        elif cand:
            side, second = cand["side"] or side, cand["second"] or second
        if side_m:
            side = side_m.group("side")
            second = join_split(clean(side_m.group("second") or second).rstrip("."))
        if (pm := PAREN_NOTE.search(text)) or (pm := PAREN_NOTE.search(heading)):
            second = pm.group("st")
        if volume == "1900" and (d := DESC.match(heading)) and not quarter:
            qs = [x.strip(".") for x in d.group("q").split()]
            quarter = " ".join(qs) if all(x in QUARTERS_1900 for x in qs) else quarter
        if volume == "1900" and (d := DESC.match(text)):
            qs = [x.strip(".") for x in d.group("q").split()]  # «F M Flur»: Strasse in zwei Quartieren
            qs = [qs[0] + qs[1]] if len(qs) == 2 and qs[0] + qs[1] in QUARTERS_1900 and qs[0] not in QUARTERS_1900 else qs
            quarter = " ".join(qs) if all(x in QUARTERS_1900 for x in qs) else quarter
            stats["Lagebeschreibung"] += 1
            continue
        nos_raw, rest = split_number(text, r["building_no"])
        if (hm := re.search(r"\s*\((?=[^)]*[A-ZÄÖÜa-zäöü]{2})[^)]*\)\s*$", nos_raw)):  # «27 (Rosengarten)»: Hausname
            rest, nos_raw = nos_raw[hm.start():].strip() + " " + rest, nos_raw[:hm.start()].strip(" ,")
        if not nos_raw and (not r["surname"] or re.search(r"eingeklammerten|^\(?Siehe|^Siehe|^Die |verbindet", text, re.I)):
            stats["Vorbemerkung oder Verweis"] += 1
            continue
        if not nos_raw:
            flags.append("ohne_nummer")
        hname, owner = house_name(rest)
        main, paren = expand_nos(nos_raw)
        same = bool(DITTO.match(owner))
        fields = {k: clean(r[k]) for k in ("surname", "alliance_name", "forename", "title", "civil_status", "occupation")}
        if not same and TYPE_ONLY.match(owner) and prev and prev["street_raw"] == street:
            same = True
            flags.append("wie_oben_ergaenzt")
            fields["occupation"] = owner
        if same and prev:
            for k in ("surname", "alliance_name", "forename", "title", "civil_status"):
                fields[k] = prev[k]
            flags.append("eigentuemer_wie_oben")
        if not owner:
            flags.append("ohne_eigentuemer")
            fields = {k: "" for k in fields}
        if paren and not second:
            flags.append("klammer_ohne_strasse")
        flags += [f for f in r["qa_flags"].replace(";", " ").split() if f in ("hyphen", "dehyphen", "surname_split", "triple", "unreadable")]
        firm = bool(convert.FIRM.search(f"{fields['surname']} {owner[:60]}")) and not convert.WIDOW.search(owner)
        public = re.match(r"^(Staat|Stadt Bern|Einw(?:ohner)?\.?\s?-?\s?[Gg]emeinde|Burger-?\s?gemeinde|Eidgenossenschaft|Schweiz\. Eidgenossenschaft)\b",
                          fields["surname"] if same else owner)
        row = {
            "entry_id": f"{volume}-haeuser-{page:03d}-{seq:03d}", "volume": volume, "page": page, "section": "haeuser",
            "line_from": seq, "line_to": seq, "street_raw": street, "street_side": side,
            "quarter": " / ".join(f"{q} {QUARTERS_1900[q]}" for q in quarter.split()) if quarter else "",
            "building_nos": nos_raw, "building_no": main[0] if main else (paren[0] if paren else ""),
            "nos": ";".join(main), "nos_paren": ";".join(paren), "paren_street": second if paren else "",
            "house_name": hname, "owner_text": owner, "owner_same_as_prev": "1" if same else "",
            "entry_type": "behoerde" if public else ("firma" if firm else ("person" if owner else "")),
            "surname": fields["surname"], "alliance_name": fields["alliance_name"], "forename": fields["forename"].strip(" .,"),
            "title": fields["title"], "civil_status": fields["civil_status"], "occupation_raw": fields["occupation"],
            "phone_flag": "", "heading": heading, "parse_method": convert.METHOD["qwen"],
            "parse_confidence": "medium" if set(flags) - {"eigentuemer_wie_oben"} else "high",
            "text": text, "municipality": "Bern", "qa_flags": ";".join(dict.fromkeys(flags)),
        }
        if not paren or main:
            pass
        else:  # nur eine Nummer in Klammern: das Haus steht an der zweiten Strasse
            row["street_raw"] = second or street
            row["nos"], row["nos_paren"], row["paren_street"] = row["nos_paren"], "", ""
        out.append(row)
        if owner:
            prev = row
        stats["Häuser"] += 1
    return out, stats


def write(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    for volume in PAGES:
        rows, stats = convert_volume(volume)
        write(CSV_DIR / f"05_haeuser_{volume}.csv", rows)
        flags = Counter(f for r in rows for f in r["qa_flags"].split(";") if f)
        print(volume, dict(stats), "Hinweise:", dict(flags.most_common()))


if __name__ == "__main__":
    main()
