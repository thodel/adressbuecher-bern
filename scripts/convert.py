"""Lesungen (data/qwen/<Band>/entries.csv, data/gemini/<Band>/entries.csv) → Eintragsdateien im Schema von
adressbuecher-aarau. Der Leser steht je Band in parse_method (READER).

    python scripts/convert.py

Schreibt je Band data/csv/04_entries_<Band>.csv (Einwohner) und 04_berufe_<Band>.csv (Berufsregister),
dazu 03_sections.csv (welche Seiten in welchen Teil gehen). 10_authority_links.csv kommt aus scripts/83_geprueft.py.

Übernommen werden nur das Einwohnerverzeichnis und das Berufsregister der Stadt; Inserate (Seiten mit
weniger als zehn Einträgen), Vorspann, Behörden, Häuserverzeichnisse und Querverweise nicht.
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

import antiqua
import baende

ROOT = Path(__file__).resolve().parents[1]
QWEN = ROOT / "data" / "qwen"
GEMINI = ROOT / "data" / "gemini"
CSV = ROOT / "data" / "csv"

FIELDS = [
    "entry_id", "volume", "page", "section", "line_from", "line_to", "entry_type", "citizen_flag",
    "dash_prefix", "surname", "surname_inherited", "alliance_name", "maiden_name", "forename", "title",
    "civil_status", "relation", "occupation_raw", "origin_raw", "origin_canton", "address_seq",
    "address_role", "street_raw", "building_no", "phone_flag", "heading", "parse_method",
    "parse_confidence", "residual", "text", "municipality", "qa_flags",
]
METHOD = {  # Leser → parse_method
    "qwen": "qwen3.8-27b, Bild 2x",  # Strom A und 1883, 1900 (PDF)
    "gemini": "gemini-3.5-flash (Antwort gemini-3.6-flash), IIIF bis 1600 px",  # Strom B, Fraktur 1861–1879
}


# Bände, die ein anderes Modell gelesen hat als ihr Strom
METHOD_VOLUME = {"1860": "gemini-3.8-flash, IIIF bis 1600 px (Bilder aus dem METS, ohne Manifest)"}


def reader(volume: str) -> str:
    """«gemini» oder «qwen»: wo die Lesung des Bands liegt (Strom B unter data/gemini/)."""
    return "gemini" if (GEMINI / volume / "entries.csv").exists() else "qwen"

# ── Aufbau der Bände ─────────────────────────────────────────────────────
# Seite = Seite im PDF (1883, 1900) bzw. Bildnummer bei e-rara (Canvas, 1-basiert; alle übrigen Bände).
# Geprüft an den ersten und letzten Einträgen und an den Seitenbildern davor und danach.
MUNICIPALITY = "Bern"
SECTIONS = {
    # 1860 «Hand- und Adressbuch der Bundesstadt Bern» (e-rara 1757592, 1859 gedruckt): Bild = Druckseite. Davor
    # Hauseigentümer (81–97) und eine Tafel (98), Bild 148 Tafel, danach Rechtsferien und Münztabellen (173–).
    "1860": [("einwohner", 99, 147), ("berufe", 149, 172)],
    "1861": [("einwohner", 79, 145), ("berufe", 146, 184)],  # davor Versicherungsagenten, danach Wirthschaften
    "1862": [("einwohner", 87, 157), ("berufe", 158, 200)],  # davor Versicherungsagenten; Bild 201–202 Wirthschaften
                                                              # (bis 26.11.2026 mitgezählt, 68 Einträge)
    "1863": [("einwohner", 85, 156), ("berufe", 157, 200)],  # davor Versicherungsagenten, danach Wirthschaften
    # 1865: be_gemini --status nannte Einwohner 94–173, Berufe 174–220; das Berufsregister beginnt aber auf
    # Bild 170 (Druckseite 160) und endet auf 218, Bild 219–220 sind Wirthschaften.
    "1865": [("einwohner", 94, 169), ("berufe", 170, 218)],  # davor Versicherungsagenten
    # 1864–1879: am Bild geprüft (Titel «VIII. Alphabetisches Verzeichniß der ständigen Einwohner» und «IX. Verzeichniß
    # der Künstler, Handels- und Gewerbsleute», davor Versicherungsagenten, danach «X. Wirthschaften»). Abweichend von
    # be_gemini --status: 1866 und 1868 enden die Berufe vor den Wirthschaften (Bild 238, 274), 1875 und 1879 beginnen
    # sie früher (Bild 279, 278). Ab 1873 beginnen die Wirthschaften auf derselben Seite (cut_wirthschaften).
    # 1864: das Berufsregister geht auf Bild 213 weiter (Zügler, Zurichter); am 27.11.2026 nachgelesen (0,012 $).
    "1864": [("einwohner", 91, 165), ("berufe", 166, 213)],  # übernommen 27.11.2026 (67/80 nach der tz-Korrektur, vorher 63/80)
    "1866": [("einwohner", 101, 186), ("berufe", 187, 238)],
    "1867": [("einwohner", 106, 200), ("berufe", 201, 255)],  # nach grösserer Stichprobe übernommen (66/80, 26.11.2026)
    "1868": [("einwohner", 113, 214), ("berufe", 215, 274)],
    "1870": [("einwohner", 117, 236), ("berufe", 237, 296)],
    "1871": [("einwohner", 123, 242), ("berufe", 243, 301)],
    "1873": [("einwohner", 131, 249), ("berufe", 250, 308)],
    "1875": [("einwohner", 145, 278), ("berufe", 279, 342)],
    "1877": [("einwohner", 138, 283), ("berufe", 284, 354)],
    "1879": [("einwohner", 138, 277), ("berufe", 278, 355)],
    # Strom A (qwen3.8, Bildnummern): Bereiche aus be_weekly.sections, an den Rändern am Bild geprüft (15.12.2026).
    "1881": [("einwohner", 80, 193), ("berufe", 194, 249)],
    "1886": [("einwohner", 87, 202), ("berufe", 203, 261)],
    "1888": [("einwohner", 104, 254), ("berufe", 255, 324)],
    "1891": [("einwohner", 121, 294), ("berufe", 295, 371)],
    "1893": [("einwohner", 125, 303), ("berufe", 304, 380)],  # 381–384 auswärtige Geschäftsfirmen
    "1893s": [("einwohner", 11, 196)],  # Supplement ohne Berufsregister; 197–202 Inserate und Inserentenverzeichnis
    "1895": [("einwohner", 134, 317), ("berufe", 318, 390)],  # 391–392 auswärtige Geschäftsfirmen
    "1896s": [("einwohner", 11, 209)],  # Supplement
    "1897": [("einwohner", 133, 352), ("berufe", 353, 434)],
    "1899": [("einwohner", 146, 359), ("berufe", 360, 446)],  # 62 von 80 (77 %), unter der Schwelle; übernommen auf Entscheid von Tobias (16.12.2026)
    "1901": [("einwohner", 155, 409), ("berufe", 413, 523)],
    "1902": [("einwohner", 151, 427), ("berufe", 431, 542)],  # am 16.12.2026 nachgelesen; Inseratenblätter 221–236, 349–364
    "1903": [("einwohner", 145, 417), ("berufe", 421, 532)],  # am 16.12.2026 nachgelesen; Inseratenblätter 223–238, 351–366
    "1904": [("einwohner", 145, 423), ("berufe", 427, 540)],  # am 16.12.2026 nachgelesen; Inseratenblätter 209–216, 281–288, 353–360
    "1905": [("einwohner", 149, 425), ("berufe", 429, 551)],  # am 16.12.2026 nachgelesen; Inseratenblätter 225–232, 297–304, 369–376, 491–498
    "1906": [("einwohner", 151, 417), ("berufe", 421, 548)],  # am 16.12.2026 nachgelesen; Inseratenblätter 209–216, 281–288, 353–360, 475–482
    "1907": [("einwohner", 157, 417), ("berufe", 421, 549)],  # am 16.12.2026 nachgelesen; Inseratenblätter 209–216, 281–288, 353–360, 459–466, 515–518
    "1908": [("einwohner", 165, 402), ("berufe", 407, 536)],  # am 16.12.2026 nachgelesen
    "1909": [("einwohner", 157, 436), ("berufe", 441, 582)],  # am 16.12.2026 nachgelesen
    "1910": [("einwohner", 163, 433), ("berufe", 437, 580)],  # am 16.12.2026 nachgelesen
    "1911": [("einwohner", 179, 478), ("berufe", 487, 637)],  # am 16.12.2026 nachgelesen
    "1912": [("einwohner", 177, 491), ("berufe", 505, 648)],  # am 16.12.2026 nachgelesen
    "1914": [("einwohner", 173, 511), ("berufe", 525, 672)],  # am 16.12.2026 nachgelesen
    "1883": [("einwohner", 83, 192), ("berufe", 193, 246)],
    "1900": [("einwohner", 142, 385), ("berufe", 386, 491)],
}

# Beilagen mit eigener Seitenzählung mitten im Verzeichnis, die mehr als MIN_ENTRIES Zeilen haben («Gesellschaft für
# Arbeitersäle & Kaffeehallen»); am Bild geprüft
SKIP_PAGES = {"1902": {229}, "1903": {231}, "1904": {214, 216}, "1905": {230}, "1906": {212},
              "1908": {495, 497}, "1911": {309}, "1912": {603, 606}, "1914": {329, 629}}

MIN_ENTRIES = 10  # weniger Einträge auf einer Seite: Inserat oder Zwischenseite
MIN_ENTRIES_GEMINI = 3
NOT_ENTRY = re.compile(r"siehe auch|voir aussi|^\(?(?:Siehe|Voir)\b|Abkürzungen|Abréviations|"
                       r"alphabetischen Reihenfolge|Telephonzeichen|La lettre R\.", re.I)
FIRM = re.compile(r"&|\bCie\b|\bC°|\bGebr(?:\.|üder)|\bfrères\b|A\.-?G\.|\bAG\b|S\. ?A\.|Aktiengesellschaft|"
                  r"Société|Genossenschaft|Verein\b|Gesellschaft|Fabri(?:k|que)\b|Kasse\b|Caisse\b|Banque\b|"
                  r"Bank\b|Werke?\b|Erben\b|hoirie\b", re.I)
WIDOW = re.compile(r"\bWwe\.?|\bWitwe\b|\bWittwe\b|\bveuve\b", re.I)
DASH = re.compile(r"^\s*[—–=-]")  # «=» in den Fraktur-Bänden: Allianzname zum vorigen Familiennamen
LEAD = re.compile(r"^[\s*†§☎„\"'«»(]+")
SAME = re.compile(r"^(?:m\. ?a\.?|même adresse|dito|ditto|do\.?|id\.?|ebenda|ebd\.?)$", re.I)


# Fliesstext im Berufsregister (1861, S. 166–184): das Modell gab einen Absatz mit vielen Personen als einen
# Eintrag. Geteilt wird nach «<Nummer>. <Name>,»; jedes Stück wird zu einem Eintrag (qa_flags «fliesstext»).
RUN_IN = re.compile(r"(?<=\d\.)\s+(?=(?:v\. |de )?[A-ZÄÖÜ][\wäöüßéè'\-]+,)|"
                    r"(?<=\d [a-z]\.)\s+(?=(?:v\. |de )?[A-ZÄÖÜ][\wäöüßéè'\-]+,)")
STAND = re.compile(r"^(?:geb\.|Wwe\.?|Wittwe|Witwe|Frau|Jgfr\.?|Fräul\.?|Schwest\.?|Gebr\.?)", re.I)


def split_run_in(r: dict) -> list[dict]:
    """Einen Fliesstext-Absatz in Einträge teilen; Stücke ohne Komma (Rest der Vorseite) fallen weg."""
    parts = RUN_IN.split(r["text"])
    if len(parts) < 2 or len(r["text"]) <= 80:
        return [r]
    out = []
    for i, part in enumerate(parts):
        bits = [b.strip() for b in part.strip().rstrip(".").split(",")]
        if len(bits) < 2 or not bits[0]:
            continue
        m = re.match(r"^(.*?)[\s.]*(\d+\s?[a-z]?(?:/\d+)?)?$", bits[-1])
        street, number = (m.group(1).strip(" ."), m.group(2) or "") if m else (bits[-1], "")
        mid = bits[1:-1]
        stand = [b for b in mid if STAND.match(b)]
        rest = [b for b in mid if b not in stand]
        out.append({**r, "seq": f"{r['seq']}.{i + 1}", "text": part.strip(), "dash_prefix": "0",
                    "surname": bits[0], "alliance_name": "", "forename": rest[0] if rest else "",
                    "title": "", "civil_status": ", ".join(stand), "occupation": ", ".join(rest[1:]),
                    "street": street, "building_no": number.replace(" ", ""), "phone": "",
                    "qa_flags": ";".join(f for f in (r["qa_flags"], "fliesstext") if f)})
    return out or [r]


# Abschnitt «X. Wirthschaften» (a. Gasthäuser, b. Cafés, c. Speisewirthschaften, d. Badwirthschaften) beginnt ab
# 1873 auf der letzten Seite des Berufsregisters (1873 Bild 308, 1875 342, 1877 354, 1879 355).
WIRTHSCHAFTEN = re.compile(r"^[a-e]\.\s*(Gasth|Caf|Speise|Bad)")


def cut_wirthschaften(rows: list[dict]) -> list[dict]:
    """Berufsregister bis zur ersten Rubrik des Abschnitts Wirthschaften; was danach kommt, gehört nicht dazu."""
    for i, r in enumerate(rows):
        if WIRTHSCHAFTEN.match(r["heading"].strip()):
            return rows[:i]
    return rows


# Fraktur, von Gemini verlesen (27.11.2026 am Bild geprüft):
# - das Z am Anfang einer Rubrik als B: «Bügler.» (Zügler), «Burichter.» (Zurichter), «Becker- u. Pastetenbäcker.»
#   (Zucker-), «Beitungshalterfabrikant» (Zeitungs-), «Bahnärzte.» (Zahnärzte); 1879 «Ziegler.» für «Zügler.»;
# - die tz-Ligatur als z: «Mezg.», «Mezgerg.», «Mezgergasse», «Mezger», «Schriftſezer» für «Metzg.» usw.; «Mzg.» für
#   «Mtzg.» (18 von 18 Stichproben im Druck mit tz).
RUBRIK_Z = {"Bügler.": "Zügler.", "Burichter.": "Zurichter.", "Becker- u. Pastetenbäcker.": "Zucker- u. Pastetenbäcker.",
            "Beitungshalterfabrikant": "Zeitungshalterfabrikant", "Bahnärzte.": "Zahnärzte."}
TZ = [(re.compile(r"\b([Mm])ez(?=g)"), r"\1etz"), (re.compile(r"\b([Mm])zg"), r"\1tzg"),
      (re.compile(r"(?<=\w)mez(?=g)"), "metz"), (re.compile(r"(?<=\w)([sſ])ez(?=er)"), r"\1etz")]
TZ_FIELDS = ("text", "occupation", "civil_status", "street", "heading")


def fix_tz(r: dict) -> dict:
    """tz-Ligatur: fehlendes t einsetzen (nicht im Familiennamen: «Mezener» ist ein Berner Name)."""
    new = dict(r)
    for k in TZ_FIELDS:
        for pat, rep_ in TZ:
            new[k] = pat.sub(rep_, new[k])
    if any(new[k] != r[k] for k in TZ_FIELDS):
        new["qa_flags"] = ";".join(f for f in (r["qa_flags"], "korr_tz") if f)
    return new


# Am Bild geprüfte Verlesungen (20.12.2026; Stichprobe 1860 und Durchsicht der Strassen, die in keinem anderen
# Band vorkommen). STREET_AT_IMAGE: ganzer Strassenwert eines Bandes → gedruckte Form; ENTRY_AT_IMAGE: einzelne Felder.
# Fraktur: ſ als f («Schofsh.»), h als b («Arzb.», «Schossbalde»), V als B («Bilette»), f für ſt/g («Junkernfrasse»).
# Gedruckt wie gelesen und darum nicht hier: «Wenkdorf» (1860 S. 133).
STREET_AT_IMAGE = {
    "1860": {"Gerbergrahen": "Gerberngraben", "Gerbergaben": "Gerberngraben", "Metzergasse": "Metzgergasse",
             "Axz": "Arz", "Arzb": "Arz", "Aarvgg": "Aarbgg", "Junkernfrasse": "Junkerngasse", "Junkergasse": "Junkerngasse",
             "Schossbalde": "Schoßhalde", "Schofsh": "Schoßh", "Käsichgäßli": "Käfichgäßli",
             "unteres Käschgäßlein": "unteres Käfichgäßlein", "Bilette": "Vilette", "Salzmazingasse": "Salzmagazingasse"},
}
ENTRY_AT_IMAGE = {
    "1865-berufe-172-040": {"heading": ("(Siehe auch Optiker, S. 186)", "Barometerfabrikant.")},  # Verweis unter der Rubrik
    "1860-einwohner-103-039": {"building_no": ("224C", "224c")},
    "1860-einwohner-134-007": {"forename": ("E. J", "C. J")},     # Rohr, Med. Dr. (Fraktur C/E)
    "1861-einwohner-135-056": {"forename": ("E", "C")},           # Sulger, Buchbinder, Schauplatzgasse 229
    # 1899 (#4): gedruckt «Schneiter» (Bild 310 mit drei Fortsetzungen, Bild 377 Drogueriewaren)
    **{f"1899-einwohner-310-{n:03d}": {"surname": ("Schniter", "Schneiter")} for n in range(33, 37)},
    "1899-berufe-377-038": {"surname": ("Schneider", "Schneiter")},
    # Rubriken am Bild (Korrekturplan Schritt 5, 21.12.2026): die Überschrift der nächsten Rubrik oder ein Kolumnentitel
    # stand über einem Teil der vorigen Rubrik.
    **{f"1893-berufe-316-{n:03d}": {"heading": ("Comestibleshandlungen.", "Colonialwarenhandlungen.")} for n in range(46, 77)},
    **{f"1901-berufe-435-{n:03d}": {"heading": ("Buchdruckerei-Utensilien.", "Buchdruckereien.")} for n in range(45, 73)},
    **{f"1906-berufe-446-{n:03d}": {"heading": ("Büchsenmacher.", "Buch-, Verlags- u. Kunsthandlungen.")} for n in range(23, 49)
       if n != 44},
    **{f"1910-berufe-494-{n:03d}": {"heading": ("Kaffee-Extrakt-Fabrik.", "Inkassobureaus.")} for n in (42, 43)},
    **{f"1910-berufe-495-{n:03d}": {"heading": ("Kaffee-Extrakt-Fabrik.", "Kaffee- und Küchliwirtschaften.")}
       for n in range(1, 39) if n != 7},
    **{f"1910-berufe-525-{n:03d}": {"heading": ("Mineralwasserhandlungen.", "Mineralwasserfabrikanten.")} for n in range(1, 10)},
}


# Gruppen unter einem Amt (Feuerwehr 1893–1914): «Feuerwehr-Kommandant Ernst Kuenzi, …», darunter
# «— -Adjutant K. Mischler, …». qwen erbt den ganzen Kopf als Familiennamen. Eine Gruppe ist es nur, wenn mindestens
# ein Eintrag mit «— -<Rang>» darunter steht. Nur die Feuerwehr: eine allgemeine Regel träfe Doppelnamen («Lüthi-Meier»
# mit «— -Moser, Anna») und Firmen («Telegraphen-Werkstätte v. G. Hasler»). Der Kopf heisst auch nur
# «Feuerwehr-Commandant» (1891 ff.); der Name steht dann im Text.
OFFICE_HEAD = re.compile(r"^(Feuerwehr)-([A-ZÄÖÜ][a-zäöü]+\.?)(?: (.+))?$")
OFFICE_MEMBER = re.compile(r"^[^\w—]*— ?-?([A-ZÄÖÜ][\w.-]+?(?: - [A-ZÄÖÜ][\w.]+)?),? +(?:Dr\. +)?([^,]+)")  # «— -Hauptmann, Rud. v. Tavel, …», 1896s ohne «-»
NAME_TAIL = re.compile(r"^(?:(.*?)\s+)?((?:v\.|von|de) )?([A-ZÄÖÜ][\w-]+)$")


def split_name(name: str) -> tuple[str, str]:
    """«K. Mischler» → («Mischler», «K.»); «C. v. Steiger» → («v. Steiger», «C.»); «Egger» → («Egger», «»)."""
    m = NAME_TAIL.match(name.strip(" ,"))
    if not m:
        return name.strip(" ,"), ""
    return (m.group(2) or "") + m.group(3), (m.group(1) or "").strip(" ,")


def fix_office_groups(rows: list[dict]) -> list[dict]:
    """Amtsgruppe: Name aus dem Text, Amt in den Beruf («Feuerwehr-Hauptmann»; qa_flags «amtsgruppe»)."""
    heads = {r["surname"] for r in rows if OFFICE_HEAD.match(r["surname"]) and OFFICE_MEMBER.match(r["text"])}
    out = []
    for r in rows:
        if r["surname"] in heads:
            org, office, head = OFFICE_HEAD.match(r["surname"]).groups()
            m = OFFICE_MEMBER.match(r["text"])
            if m:
                office, name = m.groups()
            elif r["text"].lstrip("☎*| ").startswith(r["surname"]):
                name = head or r["text"].lstrip("☎*| ")[len(r["surname"]):].split(",")[0]
            else:  # «— Derselbe, Zimmer Nr. 113», «— Furier A. König-Simmen»: nicht sicher, wie gelesen
                out.append(r)
                continue
            surname, forename = split_name(name)
            r = {**r, "surname": surname, "forename": forename, "surname_inherited": "",
                 "occupation_raw": f"{org}-{office}", "qa_flags": ";".join(f for f in (r["qa_flags"], "amtsgruppe") if f)}
        out.append(r)
    return out


# Firmen als Fortsetzung eines Namens: «Aebi» … «— & Hänni, Advokaturbureau»; qwen setzt «& Hänni» in den Vornamen
# (1899: 88 Einträge). Im Druck heisst die Firma «Aebi & Hänni», wie in den anderen Bänden im Familiennamen.
FIRM_TAIL = re.compile(r"^[\s☎—–-]*(&[^,]*)")


def fix_firm_tail(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        if r["forename"].startswith("&") and r["surname"][:1].isalpha():  # «{— & Cie»: Name verlesen, bleibt
            m = FIRM_TAIL.match(r["text"])
            tail = (m.group(1) if m else r["forename"]).strip(" .,")
            name = r["surname"] if tail.split(" (")[0] in r["surname"] else f"{r['surname']} {tail}"
            r = {**r, "surname": name, "forename": "", "entry_type": "firma",
                 "qa_flags": ";".join(f for f in (r["qa_flags"], "firma_fortsetzung") if f)}
        out.append(r)
    return out


# Wörter, die qwen in allen Bänden gleich verliest; am Bild geprüft (#4, 20.12.2026: je 1–5 Stellen in 1881–1912,
# alle verlesen). Nur ganze Wörter; «Küpper» und «Gehrige» kommen im Druck nicht vor, nur «Küpfer» und «Gehrig».
WORD_AT_IMAGE = {
    "Schwarzhorn": "Schwarzthor",  # 1886, 1899 (4 von 4); auch in «Schwarzhornstrasse»
    "Pfästerer": "Pflästerer",  # Beruf und Familienname (Speichergasse 13)
    "Küpper": "Küpfer",  # 1881, 1899, 1906, 1912
    "Gehrige": "Gehrig",  # 1888, 1899
    "Krang.": "Kramg.",
    "Käferei": "Küferei",
    "Korbacher": "Korbmacher",
    "Ryffigssch.": "Ryffligssch.",
    "Kammacher": "Kammmacher",  # 25.12.2026: Rubrik in allen 22 Bänden 1860–1895 und Beruf (3 von 3) gedruckt mit drei m
    # Korrekturplan Schritt 2 (21.12.2026): je Form bis 10 Stellen in allen Bänden am Bild geprüft, 316 von 318 wie
    # rechts gedruckt, 2 nahe daran («Bubenbergplatz», «Walthardt»); oft über eine Trennung hinweg verlesen.
    "Aberhalden": "Abderhalden",
    "Auskunfttei": "Auskunftei",
    "Bubenbergl.": "Bubenbergpl.",
    "Burgerhospital": "Burgerspital",
    "Bühlststrasse": "Bühlstrasse",
    "Coiffeurgesoh.": "Coiffeurgesch.",
    "Dorngr.": "Dorng.",
    "Drechsleri": "Drechslerei",
    "Druckereiangeest.": "Druckereiangest.",
    "Déneréaz": "Dénéréaz",
    "Eggalden": "Egghalden",
    "Falkenhönew.": "Falkenhöhew.",
    "Grümig": "Grünig",
    "Haushaltsbücher": "Haushaltungsbücher",
    "Horoszewski": "Horoszowski",
    "Industriepartement": "Industriedepartement",
    "Klärtschi": "Kläntschi",
    "Knabenschne.": "Knabenschn.",
    "Kontrolführer": "Kontrollführer",
    "Kretzcmeyer": "Kretczmeyer",
    "Kriegsmaterialverwgt.": "Kriegsmaterialverwtg.",
    "Küling": "Külling",
    "Leichenbiterin": "Leichenbitterin",
    "Länggasschule": "Länggassschule",
    "Möbelsalle": "Möbelhalle",
    "Neuenchwander": "Neuenschwander",
    "Oppiger": "Oppliger",
    "Opplicher": "Oppliger",
    "Opplinger": "Oppliger",
    "Schiffslabe": "Schifflaube",
    "Schädter": "Schäfter",
    "Schönaauweg": "Schönauweg",
    "Stammier": "Stammler",
    "Stammlinger": "Stamminger",
    "Steinhauerstr.": "Steinhauermstr.",
    "Tavelsw.": "Tavelw.",
    "Waghaußg.": "Waghausg.",
    "Walhard": "Walthard",
    "Wasserwerksgasse": "Wasserwerkgasse",
    "Wytenbachstrasse": "Wyttenbachstrasse",
    "Zuschnidekurse": "Zuschneidekurse",
}
WORD_RE = re.compile(r"(?<!\w)(" + "|".join(re.escape(w) for w in WORD_AT_IMAGE) + r")")
WORD_FIELDS = ("text", "surname", "alliance_name", "maiden_name", "civil_status", "occupation_raw", "street_raw")
HEADING_AT_IMAGE = {"Kammacher.": "Kammmacher."}  # ganze Rubrik, am Bild in allen Bänden mit der Rubrik geprüft


def fix_words(rows: list[dict]) -> list[dict]:
    """WORD_AT_IMAGE in Text und Feldern ersetzen (qa_flags «korr_wort_bild»; «korr_wort» setzt antiqua.py)."""
    out = []
    for r in rows:
        if r.get("heading") in HEADING_AT_IMAGE:
            r = {**r, "heading": HEADING_AT_IMAGE[r["heading"]],
                 "qa_flags": ";".join(f for f in (r["qa_flags"], "korr_rubrik") if f)}
        if any(WORD_RE.search(r.get(k) or "") for k in WORD_FIELDS):
            r = dict(r)
            for k in WORD_FIELDS:
                if r.get(k):
                    r[k] = WORD_RE.sub(lambda m: WORD_AT_IMAGE[m.group(1)], r[k])
            r["qa_flags"] = ";".join(f for f in (r["qa_flags"], "korr_wort_bild") if f)
        out.append(r)
    return out


# Häuser und Institutionen, die qwen als Person mit Allianznamen liest: «Rebold-Galerie», «Jenner-Spital»,
# «Bernische Maschinen-Strickschule» (#4). Der zweite Teil ist ein Gattungswort, ein Vorname fehlt.
# Nicht «-heim», «-hof», «-haus» (Guggenheim, Hemmerling-Heim, Imhof, Althaus sind Namen). Der verbundene Name muss so
# im Text stehen («— Postbureau, Bümpliz» unter Jufer ist eine Fortsetzung, keine Institution «Jufer-Postbureau»).
INSTITUTION_TAIL = re.compile(
    r"(?:galerie|schule|spital|friedhof|anstalt|gesellschaft|verein|fabrik|bureau|magazin|handlung|geschäft|werkstätte|"
    r"druckerei|brauerei|kasse|bank|institut|museum|kirche|kapelle|asyl|stift|stiftung|kaserne|apotheke|bahn)$", re.I)


def fix_institutions(rows: list[dict]) -> list[dict]:
    """Institution statt Person mit Allianznamen: ganzer Name im Familiennamen, Typ «firma» (qa_flags «institution»)."""
    out = []
    for r in rows:
        a = r["alliance_name"]
        sn = r["surname"].rstrip(" -")
        if a[:1].isupper() and r["entry_type"] == "person" and not r["forename"].strip() and INSTITUTION_TAIL.search(a) \
                and re.search(re.escape(sn) + r"\s*[-=]+\s*" + re.escape(a), r["text"]):
            r = {**r, "surname": f"{sn}-{a}", "alliance_name": "", "entry_type": "firma",
                 "qa_flags": ";".join(f for f in (r["qa_flags"], "institution") if f)}
        out.append(r)
    return out


SUBHEADING = re.compile(r"^\s*(?:[a-z]|[IVX]+|\d+)[).]\s+")
PAREN = re.compile(r"\s*\(.*$")


def parent_headings(path: Path = ROOT / "data" / "review" / "oberrubriken.csv") -> dict[str, tuple[str, str, str]]:
    """Am Bild gelesene Oberrubriken (adressbuecher-bern#4): je erster Zeile eines Laufs von Unterrubriken die gedruckte
    Oberrubrik, die Unterrubrik der Daten und die gedruckte. Ein Abschnittstitel («XI. Gasthöfe und Wirtschaften.»)
    gilt ohne seine Nummer."""
    if not path.exists():
        return {}
    return {r["entry_id"]: (re.sub(r"^[IVX]+\.\s+", "", r["parent"]), r["subheading"], r["printed_subheading"])
            for r in csv.DictReader(path.open(encoding="utf-8"))}


def same_heading(a: str, b: str) -> bool:
    """«Privatelehrer u. -Lehrerinnen.» ist «Privatlehrer und -Lehrerinnen.» (Verlesung, «u.» für «und»)."""
    norm = lambda s: re.sub(r"\W", "", re.sub(r"\bu\.", "und", re.sub(r"^[IVX]+\.\s+", "", s))).lower()
    return SequenceMatcher(None, norm(a), norm(b)).ratio() >= 0.9


def fix_parent_headings(rows: list[dict], parents: dict[str, tuple[str, str, str]] | None = None) -> list[dict]:
    """Berufsregister: die Lesung kennt bei «a) Holz u. Wedelen.» nur die Unterrubrik, die Oberrubrik («Brennmaterialien.»)
    hat keine eigenen Einträge und fehlt. Ab der ersten Zeile eines Laufs (Tabelle `parent_headings`) erhalten alle Zeilen
    mit Unterrubrik die Oberrubrik vorangestellt, bis eine Rubrik ohne Buchstaben kommt; die Unterrubrik des Laufbeginns
    wird dabei nach dem Druck berichtigt («Noweautés» → «Nouveautés»). qa_flags «oberrubrik»."""
    parents = parent_headings() if parents is None else parents
    out, cur = [], None
    for r in rows:
        h = r["heading"]
        if r["entry_id"] in parents:
            cur = parents[r["entry_id"]]
        if r["section"] == "berufe" and cur and SUBHEADING.match(h):
            parent, data_sub, printed = cur
            sub = h
            if h == data_sub and PAREN.sub("", h) != printed:     # Verlesung der Unterrubrik, Zusatz «(Siehe …)» bleibt
                sub = printed + (PAREN.search(h).group(0) if PAREN.search(h) and "(" not in printed else "")
            r = {**r, "heading": f"{parent} {sub}", "qa_flags": ";".join(f for f in (r["qa_flags"], "oberrubrik") if f)}
        elif r["section"] == "berufe" and h.strip() and not (cur and same_heading(h, cur[0])):
            cur = None        # Rubrik ohne Buchstaben beendet den Lauf, ausser es ist die Oberrubrik selbst (Kolumnentitel)
        out.append(r)
    return out


QUALIFIER = re.compile(r"(?i)(eidgen|eidg|kant|städt|schweiz|bern)\.?|eidgenöss(?:\.|ische)|schweizerische|städtische|kantonale|bernische")
FIRM_IN_CIVIL = re.compile(r"^(?:Negt\.,? )?(?:i\. ?Fa?\.|in Fa\.|Nachf\.)")
WIDOW_FIRM = re.compile(r"^(?:Wi?tt?we|Wwe)\.? & ")


def fix_misplaced(rows: list[dict]) -> list[dict]:
    """Angaben im falschen Feld (Stichproben, docs/korrekturplan.md Schritt 1), qa_flags «feld»:
    - «Alkoholverwaltung, eidg.»: «eidg.» ist Teil des Namens, kein Beruf; der Eintrag ist eine Institution;
    - «Dr., Prof. d. Chemie»: «Prof.» steht nur einmal gedruckt, im Beruf, nicht auch im Titel;
    - «i. F. Röthlisberger & Comp.» ist die Firma, bei der jemand arbeitet: Beruf, nicht Zivilstand;
      «Barrot, Witwe & Sohn» ist Teil des Firmennamens: Vorname wie «& Söhne» bei anderen Firmen."""
    out = []
    for r in rows:
        new = {}
        occ, cs = r["occupation_raw"].strip(), r["civil_status"].strip()
        if QUALIFIER.fullmatch(occ) and not r["forename"].strip() and r["surname"].strip():
            new = {"surname": f"{r['surname'].strip()}, {occ}", "occupation_raw": "", "entry_type": "institution"}
        if r["title"] and occ:
            parts = [p.strip() for p in r["title"].split(",")]
            keep = [p for p in parts if not (p and occ.startswith(p.rstrip(".")))]
            if keep and len(keep) < len(parts):
                new["title"] = ", ".join(keep)
        if FIRM_IN_CIVIL.match(cs):
            new.update(civil_status="", occupation_raw=f"{occ}, {cs}" if occ else cs)
        elif WIDOW_FIRM.match(cs):
            fn = r["forename"].strip()
            new.update(civil_status="", forename=f"{fn}, {cs}" if fn else cs)
        if new:
            r = {**r, **new, "qa_flags": ";".join(f for f in (r["qa_flags"], "feld") if f)}
        out.append(r)
    return out


def fix_long_s(rows: list[dict]) -> list[dict]:
    """Fraktur: das lange s als «s» («Probſt», «Joſ.»). Die Lesungen haben es in 2 % der Zeilen behalten, sonst steht «s»;
    angeglichen auf Entscheid von Tobias vom 21.12.2026 (docs/korrekturplan.md). ß bleibt, es ist gedruckt. qa_flags «langes_s»."""
    out = []
    for r in rows:
        if any("ſ" in v for v in r.values() if isinstance(v, str)):
            r = {k: v.replace("ſ", "s") if isinstance(v, str) else v for k, v in r.items()}
            r["qa_flags"] = ";".join(f for f in (r["qa_flags"], "langes_s") if f)
        out.append(r)
    return out


def rare_forms(path: Path = ROOT / "data" / "review" / "seltene_formen.csv") -> dict[str, dict[str, tuple[str, str]]]:
    """Seltene Namen- und Strassenformen, am Bild geprüft (docs/korrekturplan.md Schritt 3): nur die verlesenen, je Eintrag.
    Die meisten seltenen Namen sind richtig gelesen; eine Wortliste würde echte Namen («Jentzer») verderben."""
    out: dict[str, dict[str, tuple[str, str]]] = {}
    for r in csv.DictReader(path.open(encoding="utf-8")):
        out.setdefault(r["entry_id"], {})[r["feld"]] = (r["gelesen"], r["druck"])
    return out


RARE = rare_forms()


def fix_at_image(volume: str, rows: list[dict]) -> list[dict]:
    """Verlesungen nach STREET_AT_IMAGE und ENTRY_AT_IMAGE berichtigen, im Feld und im Text (qa_flags «korr_bild»)."""
    streets, out = STREET_AT_IMAGE.get(volume, {}), []
    for r in rows:
        fix = {"street_raw": (r["street_raw"], streets[r["street_raw"]])} if r["street_raw"] in streets else {}
        fix.update(RARE.get(r["entry_id"], {}))
        fix.update(ENTRY_AT_IMAGE.get(r["entry_id"], {}))
        if fix:
            r = dict(r)
            for k, (old, new) in fix.items():
                if r[k] != old:
                    raise ValueError(f"{r['entry_id']}: {k} ist {r[k]!r}, erwartet {old!r}")
                r[k], r["text"] = new, r["text"].replace(old, new, 1)
            r["qa_flags"] = ";".join(f for f in (r["qa_flags"], "korr_bild") if f)
        out.append(r)
    return out


def fix_rubrics(rows: list[dict]) -> list[dict]:
    """Rubriken mit verlesenem Z: Tabelle RUBRIK_Z; sonst eine B-Rubrik nach einer Z-Rubrik als Z, und «Ziegler.» nach
    «Zucker…» als «Zügler.» (die Rubriken stehen alphabetisch)."""
    out, seen_z = [], ""
    for r in rows:
        h = r["heading"].strip()
        new = RUBRIK_Z.get(h)
        if not new and seen_z and h[:1] == "B":
            new = "Z" + h[1:]
        if not new and h == "Ziegler." and seen_z.startswith("Zucker"):
            new = "Zügler."
        if h[:1] == "Z" and not new:   # nur eine gelesene Z-Rubrik öffnet den Z-Bereich, keine korrigierte
            seen_z = h
        if new:
            r = {**r, "heading": new, "qa_flags": ";".join(f for f in (r["qa_flags"], "korr_rubrik") if f)}
        out.append(r)
    return out


def initial(name: str) -> str:
    """Erster Buchstabe für die alphabetische Folge, ohne «v.» und Umlaut («Öhler» → «o»)."""
    name = re.sub(r"^(?:v\.|von|de)\s+", "", name.strip(), flags=re.I)
    return name[:1].lower().translate(str.maketrans("äöü", "aou"))


def carry_heading(rows: list[dict]) -> list[dict]:
    """Berufsregister von Strom B: Das Modell nennt die Rubrik nur, wo sie gedruckt steht. Einträge oben auf einer
    Seite ohne Rubrik setzen die letzte Rubrik der Vorseite fort (qa_flags «rubrik_vorseite»), eine Lücke mitten auf
    der Seite steht oben in der rechten Spalte und setzt die Rubrik der linken fort («rubrik_spalte»; alle 60 Lücken
    1862–1879 am Bild geprüft, 22.12.2026). Fängt die Lücke das Alphabet neu an, fehlt eine Überschrift: sie bleibt leer."""
    out, last, page, top, prev = [], "", None, True, ""
    for r in rows:
        if r["page"] != page:
            page, top = r["page"], True
        if r["heading"].strip():
            top, last = False, r["heading"]
        elif top and last:
            r = {**r, "heading": last, "qa_flags": ";".join(f for f in (r["qa_flags"], "rubrik_vorseite") if f)}
        elif last and (out and out[-1]["heading"] == last and "rubrik_spalte" in out[-1]["qa_flags"]
                       or initial(r["surname"]) >= initial(prev)):
            r = {**r, "heading": last, "qa_flags": ";".join(f for f in (r["qa_flags"], "rubrik_spalte") if f)}
        prev = r["surname"] or prev
        out.append(r)
    return out


def section_of(volume: str, page: int) -> str:
    for name, a, b in SECTIONS[volume]:
        if a <= page <= b:
            return name
    return ""


def own_surname(r: dict) -> str:
    """Familienname; ein vom Vorgänger geerbter Name, der zum Text nicht passt, wird ersetzt."""
    sn = LEAD.sub("", r["surname"]).strip()
    text = LEAD.sub("", r["text"])
    if r["dash_prefix"] == "1" and text and not DASH.match(text) and sn and sn not in text:
        return re.split(r"[,(]", text)[0].strip(" .")
    return sn


def clean_street(street: str, number: str) -> tuple[str, str]:
    """Strasse ohne Telefonzeichen und ohne doppelte Hausnummer; «Bärenplatz 29» → («Bärenplatz», «29»)."""
    for _ in range(2):  # «… R T 180»: erst die Telefonnummer, dann das R.
        street = re.sub(r"\s*(?:\bH\.|☎.*|\bT\s?\d+.*|\bR\.?\s*$|\bR?\s?T\.?\s*$)", "", street).strip(" ,.")
    number = number.strip(" ,.")
    if number:
        street = re.sub(rf"[\s,]+{re.escape(number)}\s*$", "", street)
    else:
        m = re.match(r"^(.*\D)[\s,]+(\d+\s?[a-z]?)$", street)
        if m:
            street, number = m.group(1).strip(" ,"), m.group(2).replace(" ", "")
    return street, number


def read_rows(volume: str) -> list[dict]:
    src = GEMINI if reader(volume) == "gemini" else QWEN
    with open(src / volume / "entries.csv", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def convert(volume: str, voc: antiqua.Vocabulary | None = None) -> tuple[list[dict], Counter]:
    """`voc`: Wortschatz aller Antiqua-Bände; ohne ihn bleiben deren Lesungen unberichtigt."""
    rows = read_rows(volume)
    if reader(volume) == "gemini":
        rows = [fix_tz(r) for r in rows]
        rows = [x for r in rows for x in (split_run_in(r) if section_of(volume, int(r["page"])) == "berufe" else [r])]
        berufe = carry_heading(fix_rubrics(cut_wirthschaften([r for r in rows if section_of(volume, int(r["page"])) == "berufe"])))
        rows = [r for r in rows if section_of(volume, int(r["page"])) != "berufe"] + berufe
    elif voc:
        rows = [antiqua.fix(r, voc) for r in rows]
        berufe = antiqua.rubrics([r for r in rows if section_of(volume, int(r["page"])) == "berufe"])
        rows = [r for r in rows if section_of(volume, int(r["page"])) != "berufe"] + berufe
    pages = Counter(int(r["page"]) for r in rows)
    # Strom B liest nur die Seiten der Verzeichnisse (be_gemini.py klassiert vorher); die letzte Seite eines
    # Teils hat oft weniger als zehn Einträge (1861 S. 145: neun).
    min_entries = MIN_ENTRIES if reader(volume) == "qwen" else MIN_ENTRIES_GEMINI
    out, stats = [], Counter()
    last = ("", "")  # Adresse des vorigen Eintrags, für «m. a.» (même adresse)
    for r in rows:
        page = int(r["page"])
        seq, _, sub = r["seq"].partition(".")  # «5.3»: drittes Stück des Fliesstexts in Zeile 5
        seq = int(seq)
        sec = section_of(volume, page)
        if not sec:
            stats["ausserhalb der Verzeichnisse"] += 1
            continue
        if pages[page] < min_entries or page in SKIP_PAGES.get(volume, ()):
            stats["Inserat- oder Zwischenseite"] += 1
            continue
        if NOT_ENTRY.search(r["text"]) or (reader(volume) == "qwen" and antiqua.reference(r)):
            stats["Querverweis oder Vorbemerkung"] += 1
            continue
        surname, alliance = own_surname(r), r["alliance_name"]
        if " = " in surname:  # «v. Bonstetten = de Bigneule»: Familienname = Allianzname
            surname, _, rest = surname.partition(" = ")
            alliance = alliance or rest.strip()
        if not surname or len(surname.split()) > 4:
            stats["ohne Familienname"] += 1
            continue
        street, number = clean_street(r["street"], r["building_no"])
        if SAME.match(street):
            street, number = last
            stats["Adresse vom vorigen Eintrag"] += 1
        last = (street, number)
        flags = [f for f in r["qa_flags"].split(";") if f]
        if not r["text"].strip():
            flags.append("ohne_text")  # das Modell gab nur die Felder, nicht die Zeile
        firm = bool(FIRM.search(f"{surname} {r['forename']} {r['text'][:60]}")) and not WIDOW.search(r["text"])
        out.append({
            "entry_id": f"{volume}-{sec}-{page:03d}-{seq:03d}" + (f"-{int(sub):02d}" if sub else ""),
            "volume": volume, "page": page,
            "section": sec, "line_from": seq, "line_to": seq,
            "entry_type": "firma" if firm else "person", "citizen_flag": "",
            "dash_prefix": r["dash_prefix"], "surname": surname,
            "surname_inherited": "1" if r["dash_prefix"] == "1" and DASH.match(r["text"]) else "",
            "alliance_name": alliance, "maiden_name": "", "forename": r["forename"].strip(" .,"),
            "title": r["title"], "civil_status": r["civil_status"], "relation": "",
            "occupation_raw": r["occupation"], "origin_raw": r["origin"], "origin_canton": "",
            "address_seq": "1", "address_role": "", "street_raw": street, "building_no": number,
            "phone_flag": "1" if r["phone"].strip() or "☎" in r["text"] and reader(volume) == "gemini" else "", "heading": r["heading"],
            "parse_method": METHOD_VOLUME.get(volume) or METHOD[reader(volume)],
            "parse_confidence": "medium" if {"street_rare", "hyphen", "unreadable", "surname_split", "fliesstext",
                                              "ohne_text"} & set(flags)
            else "high",
            "residual": "", "text": r["text"], "municipality": MUNICIPALITY, "qa_flags": ";".join(flags),
        })
        stats[sec] += 1
    return fix_at_image(volume, fix_long_s(fix_parent_headings(fix_misplaced(fix_institutions(fix_words(fix_firm_tail(fix_office_groups(out)))))))), stats


def write(path: Path, rows: list[dict], fields: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    sections = []
    CSV.mkdir(parents=True, exist_ok=True)
    for old in ("04_entries.csv", "04_berufe.csv"):  # bis 26.11.2026 alle Bände in einer Datei
        (CSV / old).unlink(missing_ok=True)
    voc = antiqua.Vocabulary([read_rows(v) for v in SECTIONS if reader(v) == "qwen"])
    for volume in SECTIONS:
        rows, stats = convert(volume, voc)
        for teil in ("einwohner", "berufe"):
            write(baende.datei(teil, volume, CSV), [r for r in rows if r["section"] == teil], FIELDS)
        sections += [{"volume": volume, "section": n, "page_from": a, "page_to": b} for n, a, b in SECTIONS[volume]]
        print(volume, dict(sorted(stats.items())))
    write(CSV / "03_sections.csv", sections, ["volume", "section", "page_from", "page_to"])

if __name__ == "__main__":
    main()
