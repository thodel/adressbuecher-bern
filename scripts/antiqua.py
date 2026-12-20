"""Berichtigung der Antiqua-Bände (Strom A, 1881–1914, dazu 1883 und 1900), gelesen mit qwen3.8.

Das Modell liest die Antiqua sicher, macht aber immer wieder dieselben Fehler (Stichproben 27.11.–5.12.2026, je 20
Einträge aus zehn Bänden). Behoben wird nur, was sich ohne Bild entscheiden lässt; jede Änderung steht in qa_flags:

  korr_leerzeichen   «Brunn g.», «Aarberg ergasse», «Kammer schreiber»: Leerzeichen im Wort
  korr_trennstrich   «Lorraine-strasse», «Untersuchungs-richter»: Trennstrich des Zeilenendes
  korr_strasse       «Neuangasse», «Brung.», «Marzistr.»: verlesene Strasse (feste Liste, sonst seltene Form neben
                     einer sehr häufigen mit einem Buchstaben Unterschied)
  korr_wort          «Milchkändler»: dasselbe bei Berufen
  korr_allianz       Allianzname des vorigen Eintrags, der in der eigenen Zeile nicht steht
  korr_zivilstand    «Frau», «Wittwe» als Vorname gelesen
  korr_rubrik        Inserat oder Verweis («(siehe Inseratenteil, pag. 3)») als Rubrik: es gilt die vorige Rubrik
  telefonzeichen     das Hörerzeichen als †, ‡, § gelesen. Die Bände erklären nur zwei Zeichen: den Hörer («Bezeichnung
                     für Telephon-Abonnenten», 1886) und * («im Handelsregister eingetragen», 1910).

Der Wortschatz (Vocabulary) kommt aus allen Antiqua-Bänden zusammen: ein Wort, das zusammengeschrieben oft vorkommt,
ist auch dort eines, wo ein Leerzeichen darin steht.
"""
from __future__ import annotations

import re
from itertools import groupby
from collections import Counter, defaultdict

FIELDS = ("text", "surname", "alliance_name", "forename", "occupation", "civil_status", "street", "heading")
W = "A-Za-zÄÖÜäöüéèàâêôûç"
L = "a-zäöüéèàâêôûç"
WORD = re.compile(rf"[{W}]+")
PHONE = re.compile(r"[†‡§⁑☎½]\s*(?=[—–A-ZÄÖÜ„«\"'-]|v\.|von |de |d')")
LEAD_PHONE = re.compile(r"^\W*[†‡§⁑☎½](?!\d)|\([†‡§⁑☎]")   # vor dem Namen oder vor einer zweiten Adresse in Klammern
OWN_ALLIANCE = re.compile(rf"^\W*[—–-]\s*(-?)\s*([A-ZÄÖÜ][{L}]{{2,}}),")
STREET_END = r"(?:g|gasse|gässchen|gässli|str|strasse|weg|platz|pl|halde|hof|rain|graben|laube|quai|gassh|gasshalde)"
SPACE_STREET = re.compile(rf"\b([A-ZÄÖÜ][{L}]{{2,}}) ({STREET_END})(?![{L}])")
SPACE = re.compile(rf"(?<![{W}])([A-ZÄÖÜ]?[{L}]{{1,}}) ([{L}]{{2,}})(?![{W}])")
HYPHEN = re.compile(rf"(?<![{W}-])([{W}]*[{L}])-([{L}]+)(?![{W}-])")
# zweites Wort, das nach einem ganzen Wort stehen kann
FREE = set("in en an am im ab zu zum zur von vom vor der die das des dem den ein eine und oder ob bei beim mit für auf aus "
           "als bis et de du des la le les en au aux sur chez par pour sen jun gew geb alt kt kl gr st sel dep "
           "mstr gest geselle".split())
# Trennstrich gehört dazu
KEEP_FIRST = {"alt", "ex", "sage", "sous", "vice", "porte", "peut", "garde", "chef", "après", "arc", "mi", "non", "contre", "auteurs", "römisch"}
KEEP_SECOND = {"u", "v", "und", "von", "de", "du", "des", "et", "oder", "en", "la", "le"}
# Feste Liste. Am Bild geprüft am 15.12.2026, je Muster 6–12 Stellen quer durch die Bände 1881–1901: so steht es nie im
# Druck. Wirklich gedruckt sind dagegen «Gerechtigg.», «Waghausg.», «Hotelg.», «Bubenbergrain», «Privatiere»,
# «Wäscherin»/«Wascherin», «Gypser»/«Gipser» – diese Formen bleiben.
STREETS = [(re.compile(p), good) for p, good in (
    (r"\bNeu(?:ang|ong|ing|ng|eug)(?=\.|asse|$|\s)|\bNeeng(?=\.|asse|\s)", "Neueng"),
    (r"\bNeu(?:g|eg|eneg|enng|eneng)asse", "Neuengasse"),
    (r"\bBru(?:ng|ngg|nneg|nneng|nnig)(?=\.|ass|$|\s)", "Brunng"),
    (r"\bJunk(?:erg|ereng|rng)(?=\.|asse|$|\s)", "Junkerng"),
    (r"\bMarz(?:i|li|oli|illi|iliu|ilii|ilie)str(?=\.|asse)", "Marzilistr"),
    (r"\bWylering(?=str)", "Wylerring"), (r"\bGerechtigkeitgasse", "Gerechtigkeitsgasse"),
    (r"\bAarberg(?:g|q|sg|egerg)(?=\.|asse|$|\s)", "Aarbergerg"),  # am Bild 4 von 4: gedruckt ist immer «Aarbergerg.»
    (r"\bCäcilen(?=str)", "Cäcilien"), (r"\bNeubrükstr", "Neubrückstr"), (r"\bBuhlstr", "Bühlstr"), (r"\bFalkenhö(?:hen|ne)weg", "Falkenhöheweg"),
    (r"\bHöhenweg", "Höheweg"), (r"\bFinkenhübelweg", "Finkenhubelweg"), (r"\bWyderain", "Wyderrain"),
    (r"\bWag(?:häus|hhaus|hans|hause|hauseg|hau)(?=g\.|gasse)", "Waghaus"),
    (r"\bAmtshausg", "Amthausg"), (r"\bAmtbg\.", "Amthg."), (r"\bLänggasstr", "Länggassstr"),  # collect.py kürzte sss
    (r"\bSchönau(?:a|al|g|b|l)weg", "Schönauweg"), (r"\bSchanzlistr", "Schänzlistr"), (r"\bRabbenhal", "Rabbenthal"),
    (r"\bLäu(?:fner|per|ffer)pl", "Läuferpl"), (r"\b(Alpen|Schanzen)neck", r"\1eck"),
    (r"\bLängmauerweg", "Langmauerweg"), (r"\bMatt(?:henh|eh)of", "Mattenhof"), (r"\bMatthenh\.", "Mattenh."),
    # bis 15.12.2026 über die Häufigkeit berichtigt; mit 1899 kommen zwei häufige Formen in Frage (Weissenbühlw./-weg)
    (r"\bWeissenbühllw", "Weissenbühlw"), (r"\bSchönaweg", "Schönauweg"), (r"\bFalkenhöherw", "Falkenhöhew"),
    (r"\bInseispital", "Inselspital"), (r"\bPostgashalde", "Postgasshalde"), (r"\bAmtsausg", "Amthausg"),
    # ebenso mit 1902 und 1903 (zu oft oder zu nah an der Grenze für die Häufigkeit)
    (r"\bErachstr", "Erlachstr"), (r"\bFelsenastr", "Felsenaustr"), (r"\bAlpenackstr", "Alpeneckstr"),
    (r"\bGrezerzweg", "Greyerzweg"), (r"\bAargauerstalten", "Aargauerstalden"), (r"\bWagnhaus(?=g\.|gasse)", "Waghaus"),
    # ebenso mit 1904 und 1905, am Bild geprüft
    (r"\bRabentalstr", "Rabbentalstr"), (r"\bAussenholligen", "Ausserholligen"), (r"\bWyderrein", "Wyderrain"),
    (r"\bSchöneegg", "Schönegg"), (r"\bGreverzweg", "Greyerzweg"), (r"\bBubenberg[lg]pl", "Bubenbergpl"),
    # ebenso mit 1906 und 1907 (28 Stellen «Zenghausgasse», neben 8 665 richtigen; 7 «Gümmligen» neben 167)
    (r"\bZenghaus", "Zeughaus"), (r"\bGümmligen", "Gümligen"))]
JOBS = [(re.compile(p), good) for p, good in (
    (r"\bPferdehy(?=[aäd])", "Pferdeh"), (r"\bPferdedwärter", "Pferdewärter"), (r"\bMilch[wk]ändler", "Milchhändler"),
    (r"\bMehländler", "Mehlhändler"), (r"\bDroschenhalter", "Droschkenhalter"), (r"\bPrivat(?:ère|iére)\b", "Privatière"),
    (r"\bRentiére", "Rentière"), (r"\bDepescenträger", "Depeschenträger"), (r"\bBah(?:an|n|nanan)gest", "Bahnangest"),
    (r"\bDiensmann", "Dienstmann"), (r"\bOberichter", "Oberrichter"), (r"\bGyser\b", "Gypser"),
    (r"\bBureauist", "Bureaulist"), (r"dienner\b", "diener"), (r"\bMilcht?räger", "Milchträger"),
    (r"\bSchumacher(?=$|[ ,.])", "Schuhmacher"), (r"\bSpezerieih", "Spezereih"), (r"\bSpezerie(?=[a-zäöü])", "Spezerei"),
    (r"\b(Schreiner|Bäcker|Schuhmacher|Schlosser|Schneider|Wagner|Spengler|Metzger|Schmied|Hafner|Sattler|Zimmer|"
     r"Dachdecker|Gypser|Gipser|Kaminfeger|Buchbinder|Küfer|Gärtner)str\.", r"\1mstr."),
    (r"\bZimmermrstr", "Zimmermstr"), (r"\bWasherin", "Wascherin"), (r"\bWirtshaft", "Wirtschaft"),
    (r"\bBandirektion", "Baudirektion"), (r"\bVorstehrer", "Vorsteher"), (r"\bArmeindirektion", "Armendirektion"),
    (r"\bParkerterie", "Parketterie"), (r"\bNegoziant", "Negotiant"), (r"\bLadentöchter", "Ladentochter"),
    (r"\bPrivat(?:ierre|eiere)", "Privatiere"), (r"\bQuincailer", "Quincailler"), (r"\bStickerien", "Stickereien"),
    (r"\bTierarzney(?=schul)", "Tierarznei"), (r"\bInelspital", "Inselspital"), (r"\bBrunschwycler", "Brunschwyler"))]
# Schreibweise der Zeit, vom Modell modernisiert: bis zu diesem Jahr steht im Druck immer die Form rechts
UNTIL = [(1891, re.compile(r"\bKäfig(?=g)"), "Käfich"), (1901, re.compile(r"(?i)(geh)ilf(?=e|in)"), r"\1ülf")]


# Seltene, aber gedruckte Form neben einem häufigen Wort: nicht berichtigen («Handlang.» = Handlanger, nicht Handlung;
# «Schoss halde» = Schosshalde, nicht Schloss; «Kolonialwaaren» 1881–1886; «Aaregg» = Ort in der Enge, nicht Aarbgg.)
PRINTED = {"Handlang", "Schoss", "Kolonialwaaren", "Korbwaarenhandlung", "Aaregg", "Hogantweg"}


def keeps_list(table: dict[str, str], rules: list) -> dict[str, str]:
    """Ohne Paare, die eine Berichtigung der festen Liste umkehren: «Schreinerstr.» → «Schreinermstr.» steht in JOBS; roh
    ist «Schreinerstr» häufig, und der Wortschatz machte daraus wieder «Schreinerstr.» (ab 1902 in allen Bänden)."""
    def listed(w: str) -> str:
        for pat, good in rules:
            w = pat.sub(good, w)
        return w
    return {w: good for w, good in table.items() if w not in PRINTED and listed(good + ".") != w + "."}


class Vocabulary:
    """Häufigkeiten der Wörter über alle Bände: im Text, in Strassen, in Berufen."""

    def __init__(self, volumes: list[list[dict]]):
        self.few = scaled(3, len(volumes))       # so selten als Vorname: nach «— -» ein Allianzname (Platel-Rosat)
        self.text, street, job, self.forename, names = Counter(), Counter(), Counter(), Counter(), Counter()
        for rows in volumes:
            for r in rows:
                self.forename.update(WORD.findall(r["forename"])[:1])
                names.update(WORD.findall(r["surname"] + " " + r["alliance_name"]))
                self.text.update(WORD.findall(r["text"]))
        for rows in volumes:
            for r in rows:
                street.update(WORD.findall(self.join(r["street"])))
                job.update(WORD.findall(self.join(r["occupation"])))
        # «Selten» ist an 12 Bänden bestimmt (5 bzw. 3 Stellen) und wächst mit: sonst fällt eine Verlesung, die in jedem
        # zweiten Band vorkommt («Bepstr.»), mit jedem neuen Band eher aus der Berichtigung, auch in den alten Bänden
        self.street = keeps_list(rare_to_common(street, rare=scaled(5, len(volumes)), common=50, ratio=50, length=5), STREETS)
        # im ganzen Text (zweite Adresse) nur, was kein Familienname ist: Wyder/Wyler, Gruner/Grüner
        self.street_text = {w: good for w, good in self.street.items() if names[w] < 2}
        self.job = keeps_list(rare_to_common(job, rare=scaled(3, len(volumes)), common=40, ratio=40, length=8), JOBS)

    def join(self, s: str) -> str:
        """Leerzeichen und Trennstriche im Wort entfernen."""
        return self.join_hyphen(self.join_space(s))

    def join_space(self, s: str) -> str:
        s = SPACE_STREET.sub(r"\1\2", s)
        s = re.sub(r"\b(Zeughaus|Telegraphen) verwaltung", r"\1verwaltung", s).replace("Agent schaften", "Agentschaften")
        # ein einzelner abgetrennter Buchstabe; hier und nicht in JOBS, weil fix() dort Wort für Wort vergleicht
        s = re.sub(r"\bPrivatier e\b", "Privatiere", s)
        s = re.sub(r"\b(Schreiner|Schuhmacher|Bäcker|Schneider|Spengler) m\.", r"\1m.", s)

        def one(m: re.Match) -> str:
            a, b = m.groups()
            whole = self.text[a + b]
            if b in FREE or a in FREE or whole < 10:
                return m.group()
            # «Spengler gasse»: beide Teile sind Wörter, das Ganze auch; «Wirt z. …» bleibt durch FREE und {2,}
            return a + b if whole >= 10 and (self.text[a] < 20 * whole or self.text[b] < whole) else m.group()
        for _ in range(2):                       # «Zeug haus gasse»
            s = SPACE.sub(one, s)
        return s

    def join_hyphen(self, s: str) -> str:
        def one(m: re.Match) -> str:
            a, b = m.groups()
            return m.group() if a.lower() in KEEP_FIRST or b in KEEP_SECOND else a + b
        for _ in range(2):
            s = HYPHEN.sub(one, s)
        return s


def near(a: str, b: str) -> bool:
    """Genau ein Buchstabe anders, zu viel oder zu wenig."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    if len(a) == len(b):
        return a[i + 1:] == b[i + 1:]
    return a[i + 1:] == b[i:] if len(a) > len(b) else a[i:] == b[i + 1:]


SPELLING = str.maketrans("ckzäéèê", "cccaeee")   # Secretär/Sekretär, Specialarzt/Spezialarzt: Schreibweise, keine Verlesung

UMLAUT = str.maketrans("äöü", "aou")


def scaled(rare: int, volumes: int) -> int:
    """Grenze für «selten», bei mehr als 12 Bänden im gleichen Verhältnis grösser (aufgerundet)."""
    return max(rare, -(-rare * volumes // 12))


def rare_to_common(n: Counter, rare: int, common: int, ratio: int, length: int) -> dict[str, str]:
    """Seltene Form → häufige mit einem Buchstaben Unterschied. Nicht am Wortanfang (Thun-/Brunn-) und nicht an den
    letzten zwei Buchstaben (Beugung); nur wenn genau eine häufige Form in Frage kommt."""
    buckets = defaultdict(list)
    for w, k in n.items():
        if k >= common and len(w) >= length:
            buckets[w[:2]].append(w)
            buckets[w[:1]].append(w)
    out = {}
    for w, k in n.items():
        if len(w) < length:
            continue
        if k > rare:                             # fehlender Umlaut wiederholt sich: «Buhlstrasse» neben «Bühlstrasse»
            full = [c for c in buckets[w[:1]] if c != w and n[c] >= 30 * k and c.translate(UMLAUT) == w]
            if len(full) == 1:
                out[w] = full[0]
            continue
        hit = [c for c in buckets[w[:2]] if near(w, c) and w[-2:] == c[-2:] and n[c] >= ratio * k
               and w.lower().translate(SPELLING) != c.lower().translate(SPELLING)]
        if len(hit) == 1:
            out[w] = hit[0]
    return out


TITLE = re.compile(r"^(Frau|Frl\.?|Fräulein|Jgfr\.?|Jungfer|Wwe\.?|Ww\.?|Witt?we)(?=$|[ ,.])[ ,.]*")


# Angaben im falschen Feld (Stichproben vom 15.12.2026): «Sohn»/«Vater» ist Namenszusatz, nicht Beruf; «Privatier» und
# «gew.» gehören zum Beruf, nicht zum Zivilstand; das Quartier steht im Text, nicht im Beruf
KIN = re.compile(r"^(Sohn|Vater)(?:$|,\s*)|,\s*(Sohn|Vater)$")
CIVIL_JOB = re.compile(r"(?:^|,\s*)(Priv\.|Privat\.|Privatiers?|Privatières?|Rentière|Rentier|Negt\.|Dienstm\.|Wirtin|gew\.)$")
QUARTER = re.compile(r"(?:^|,\s*)(?:Wyler|Lorr\.|Lorraine|Matte|Mattenhof|Breitenrain|Länggasse|Sandrain|Kirchenf(?:\.|eld))$")


# «Kramgasse 58 u. Metzgergasse» | 53: die erste Adresse gehört in die Felder, die zweite steht im Text
TWO_STREETS = re.compile(r"^([^()]*?[a-zäöü.]) (?:Nr\. ?)?(\d+(?: ?[a-z])?)(?: ?[,;]| u\.| und) .*[A-ZÄÖÜ]")


def first_address(r: dict) -> None:
    """Zwei Adressen im Strassenfeld: die erste behalten. Steht sie im Druck in Klammern (Geschäft), bleibt der Eintrag."""
    m = TWO_STREETS.match(r["street"])
    if m and f"({m.group(1)}" not in r["text"]:
        r["street"], r["building_no"] = m.group(1), m.group(2)
        flag(r, "korr_zwei_adressen")


def right_fields(r: dict) -> None:
    job, civil = r["occupation"].strip(), r["civil_status"].strip()
    job = QUARTER.sub("", job)
    m = KIN.search(job)
    if m and not civil:
        job, civil = KIN.sub("", job, count=1).strip(" ,"), m.group(1) or m.group(2)
    m = CIVIL_JOB.search(civil)
    if m and (not job or m.group(1) == "gew."):
        job, civil = f"{m.group(1)} {job}".strip(), civil[:m.start()].strip(" ,")
    if (job, civil) != (r["occupation"].strip(), r["civil_status"].strip()):
        r["occupation"], r["civil_status"] = job, civil
        flag(r, "korr_feld")


def flag(r: dict, name: str) -> None:
    flags = [f for f in re.split(r"[; ]+", r["qa_flags"]) if f]
    if name not in flags:
        r["qa_flags"] = ";".join([*flags, name])


def year(r: dict) -> int:
    return int(re.search(r"\d{4}", r["volume"]).group())


def words(s: str, table: dict[str, str]) -> str:
    return WORD.sub(lambda m: table.get(m.group(), m.group()), s)


def fix(r: dict, voc: Vocabulary) -> dict:
    r = dict(r)
    r["qa_flags"] = ";".join(f for f in re.split(r"[; ]+", r["qa_flags"]) if f)
    for name, func in (("korr_leerzeichen", voc.join_space), ("korr_trennstrich", voc.join_hyphen)):
        new = {k: func(r[k]) for k in FIELDS}
        if new["text"] != r["text"] or new["street"] != r["street"]:
            flag(r, name)
        r.update(new)
    street, text = r["street"], r["text"]
    for pat, good in [*STREETS, *((p, g) for until, p, g in UNTIL if year(r) <= until)]:
        street, text = pat.sub(good, street), pat.sub(good, text)
    new, text = words(street, voc.street), words(text, voc.street_text)
    head, comma, rest = text.partition(",")
    for old, good in zip(WORD.findall(street), WORD.findall(new)):
        if old != good:
            rest = re.sub(rf"\b{re.escape(old)}\b", good, rest)
    street, text = new, head + comma + rest
    if street != r["street"] or text != r["text"]:   # im Text auch die zweite Adresse
        r["street"], r["text"] = street, text
        flag(r, "korr_strasse")
    job = r["occupation"]
    for pat, good in [*JOBS, *((p, g) for until, p, g in UNTIL if year(r) <= until)]:
        job = pat.sub(good, job)
    job = words(job, voc.job)
    if job != r["occupation"]:
        for old, good in zip(WORD.findall(r["occupation"]), WORD.findall(job)):
            if old != good:
                r["text"] = re.sub(rf"\b{re.escape(old)}\b(?!gasse)", good, r["text"])
        r["occupation"] = job
        flag(r, "korr_wort")
    if LEAD_PHONE.match(r["text"]) and not r["phone"].strip():
        r["phone"] = "1"
        flag(r, "telefonzeichen")
    for k in FIELDS:
        r[k] = PHONE.sub("☎ ", r[k])
    m = TITLE.match(r["forename"])               # «Frau» ist Zivilstand, nicht Vorname
    if m:
        r["forename"] = r["forename"][m.end():]
        r["civil_status"] = r["civil_status"] or m.group(1)
        flag(r, "korr_zivilstand")
    right_fields(r)
    first_address(r)
    for k in ("surname", "alliance_name", "text"):  # die Berner Familie heisst im Druck immer «v. Wurstemberger»
        r[k] = r[k].replace("Wurstenberger", "Wurstemberger")
    if r["dash_prefix"] == "1" and re.search(r"[a-zäöü]['’]s$", r["surname"]):  # nach «Stämpfli's E. W. Witwe»: geerbt ist Stämpfli
        r["surname"] = r["surname"][:-2]
        flag(r, "korr_name")
    al = r["alliance_name"]
    if al and r["dash_prefix"] == "1" and r["text"].strip() and re.split(r"[-\s]+", al.strip())[-1] not in r["text"]:
        m = OWN_ALLIANCE.match(r["text"])        # «— Mathys, Karl»: Bindestrich vor dem Allianznamen nicht gelesen
        r["alliance_name"] = m.group(2) if m and (m.group(1) or voc.forename[m.group(2)] < voc.few) else ""
        flag(r, "korr_allianz")
    if re.fullmatch(r"[A-ZÄÖÜ]\.?", r["alliance_name"].strip()) and r["forename"].startswith(r["alliance_name"].strip(" .")):
        r["alliance_name"] = ""                  # «- E., Frau»: die Initiale des Vornamens, kein Allianzname
        flag(r, "korr_allianz")
    return r


# Anzeigen zwischen den Einträgen und Verweise stehen in der Lesung als Zwischentitel
NO_RUBRIC = re.compile(r"^\(.*\)\W*$|Tele(?:ph|f)on |Teleph\.|empfiehlt|BERN\b| — |\bFr\. \d|::|\b\d+\s*$|"
                       r"(?:gasse|strasse|platz|str\.|g\.)\s+\d|\b\d+[a-z]? [A-ZÄÖÜ]\w+(?:gasse|strasse|platz)", re.S)


# Inserate und Fussnoten ohne Adresse, 1904–1914 als Rubrik gelesen
AD_RUBRIC = re.compile(
    r"Gutsmolkerei H[oa]fwyl|^Buchdruckerei Fritz Käser|^Haller'sche Buchdruckerei|^Otto Blunier|^EMIL BRAND|praktiziert nicht|^Installations-Geschäft$|^Architektur- und Baubureau$|"
    r"^\*? ?(?:Fr\. Probst|H\. Bodmer-Bühl|A\. Willimann|Baugesellschaft Holli|Bern$|Blumengeschäft A|Buchbinderei E|Buchdruckerei H|"
    r"C\. Siegerist|Centralbadanstalt Bains|Charles Muheim|Chemisches Laboratorium Dr|E\. (?:Körner|Girard)-|Etude de Ma|Felix Schenk|"
    r"Frau L\. Host|G\. Münch, N|G\. Spring-|Gediegenste|Generaldepot|Gerold Seiler|Gipser- und Malergenossen|H\. & M\. Leuen|"
    r"Hoteliers, Wirte|Importation de|Inseraten-Agentur .Lux|J\. Döbeli|Jb\. Stettler|Kaiser & Co|Kaspar Märki|Märki Söhne|"
    r"Kleiderfärberei u\. Chem.* Häberli|Krügers Kurbad|L\. A\. Berthoud|Leçons de|Maurer, Emil|Mech\. Schreinerei und Fensterfabrik Fritz|"
    r"Motordroschken Häf|Möbelschreinerei Gebr|Möbelwerkstätten$|Rud\. Riesen|Rupf & Schn|Sanitätsgeschäft Gebr|Schweiz\. Reinigungs|"
    r"Siegenthaler & Hug|Spezialfabrik für|Spezialgeschäft |Spezialwerkst|Velo(?:fabrik|handlung) .Cosmos|Von Werdt-P|Walther Eichenb|"
    r"Gesellschaft zur Herstellung alkoholfr|Drogerie z\. Ryff)", re.I)
# Inserat an den Titel angehängt (1910 Bild 512)
AD_TAIL = re.compile(r"^(Mechaniker u\. mech\. Konstruktionswerkstätte) Gebr\. Bisch.*", re.S)


def is_rubric(h: str) -> bool:
    return bool(h.strip()) and not NO_RUBRIC.search(h) and not AD_RUBRIC.search(h)


def rubrics(rows: list[dict]) -> list[dict]:
    """Berufsregister: Inserate und Verweise als Rubrik durch die vorige Rubrik ersetzen. Hat das Modell den Beruf aus
    der Rubrik genommen (steht nicht in der Zeile) und ist die Rubrik berichtigt, gilt auch dort die richtige."""
    out, last = [], ""
    for r in rows:
        r = dict(r)
        h = AD_TAIL.sub(r"\1n.", r["heading"]).replace("Spezerewaren", "Spezereiwaren")
        if year(r) >= 1908:                                      # 1912 und 1914 gedruckt «Wirtschaften» (am Bild geprüft)
            h = h.replace("irthschaft", "irtschaft")
        if h != r["heading"]:
            if r["occupation"] and r["occupation"] not in r["text"]:
                r["occupation"] = r["occupation"].replace("Spezerewaren", "Spezereiwaren").replace("irthschaft", "irtschaft") \
                    if year(r) >= 1908 else r["occupation"]
            r["heading"] = h
            flag(r, "korr_rubrik")
        carried = "heading_carried" in r["qa_flags"]
        if "praktiziert nicht" in h and "otare" not in last:
            # die Fussnote steht nur bei Notaren und Fürsprechern (1900 und 1901 ist deren Titel nicht gelesen)
            last = r["heading"] = "Fürsprecher."
            flag(r, "korr_rubrik")
            carried = True
        elif is_rubric(h):
            last = h
        elif last:
            r["heading"] = last
            flag(r, "korr_rubrik")
            carried = True
        if carried:
            job_from_heading(r)
        out.append(r)
    return running_heads(out)


def job_from_heading(r: dict) -> None:
    job = r["occupation"].strip(" .")
    if job and job not in r["text"]:
        r["occupation"] = re.sub(r"\s*\(.*", "", r["heading"]).strip(" .")


ABC = str.maketrans("ÄÖÜÉÈÆŒ", "AOUEEAO")


def abc(r: dict) -> str:
    """Schlüssel für die Alphabetfolge: die ersten vier Buchstaben des Familiennamens, ohne «v.»."""
    name = re.sub(r"^\W+|^(?:v|von|de)\.? ", "", r["surname"] or r["text"]).upper().translate(ABC)
    return re.sub(r"[^A-Z]", "", name)[:4]


def running_heads(rows: list[dict]) -> list[dict]:
    """Der Kolumnentitel nennt die letzte Rubrik der Seite. Das Modell hat ihn oft schon am Anfang einer Spalte als
    Rubrik gesetzt, wo noch die vorige weiterläuft («Spenglermeister.» Arn, Bader | «Spiegelhandlungen.» Beck … Zoss |
    «Spiegelhandlungen.» Barfuss). Erkannt wird das an der Alphabetfolge:
    - die Zeilen schliessen an die vorige Rubrik an, und die letzte Rubrik der Seite beginnt danach neu bei A;
    - eine Überschrift zwischen zwei gleichen Rubriken bei durchlaufendem Alphabet ist ein Inserat.
    Solche Zeilen erhalten die vorige Rubrik (qa_flags «korr_rubrik»)."""
    same = lambda a, b: re.sub(r"\W", "", a).lower() == re.sub(r"\W", "", b).lower()
    runs = [(p, h, list(g)) for (p, h), g in groupby(rows, key=lambda r: (r["page"], r["heading"]))]
    last_of = {p: i for i, (p, _, _) in enumerate(runs)}
    for i in range(1, len(runs)):
        page, head, g = runs[i]
        before = runs[i - 1][2]
        ks, prev = [abc(r) for r in g], before[-1]["heading"]    # die schon berichtigte Rubrik
        if not ks[0] or not abc(before[-1]) or ks[0] < abc(before[-1]) or same(prev, head) or not prev.strip() \
                or "heading_carried" in g[0]["qa_flags"] or g[0]["text"].lstrip().startswith("("):   # «(Siehe auch …)» gehört zum Titel
            continue
        n, end = 0, runs[last_of[page]]
        if i < last_of[page] and same(end[1], head) and abc(end[2][0]) < ks[-1]:
            n = len(g)                                           # der Titel steht weiter unten nochmals
        elif i == last_of[page]:                                 # der Titel folgt ohne neue Überschrift
            drops = [j for j in range(1, len(ks)) if ks[j - 1][:1] >= "M" and "A" <= ks[j][:1] <= "D"]
            n = drops[0] if len(drops) == 1 and drops[0] > 1 and len(ks) - drops[0] > 1 else 0
        if not n and i < last_of[page] and same(runs[i + 1][1], prev) and ks[-1] <= abc(runs[i + 1][2][0]):
            n = len(g)                                           # Inserat mitten in der Rubrik
        if not n and i < last_of[page]:                         # Titel und gedruckte Überschrift in einem Lauf:
            drops = [j for j in range(1, len(ks)) if ks[j] < ks[j - 1]]   # «Korkzapfen.» Grand Bazar … Züllig | Strahm
            n = drops[0] if len(drops) == 1 and drops[0] > 1 else 0      # (1899 S. 395, adressbuecher-bern#4)
        for r in g[:n]:
            r["heading"] = prev
            flag(r, "korr_rubrik")
            job_from_heading(r)
    return rows


def reference(r: dict) -> bool:
    """Querverweis «Reinle, s. auch Reindli» (keine Adresse)."""
    return not r["building_no"].strip() and bool(re.search(r"\bs\. ?(?:auch|a\.|d\.)\s+\W*[A-ZÄÖÜv]", r["text"])) \
        and len(r["text"]) < 90
