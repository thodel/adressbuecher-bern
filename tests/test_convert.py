"""Strasse, Hausnummer und Familienname (scripts/convert.py)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import convert  # noqa: E402
from convert import SAME, carry_heading, clean_street, fix_at_image, fix_firm_tail, fix_institutions, fix_long_s, fix_misplaced, fix_parent_headings, fix_office_groups, fix_words, fix_rubrics, fix_tz, own_surname, section_of, split_run_in  # noqa: E402


class Street(unittest.TestCase):
    def test_number_moves_to_its_field(self):
        self.assertEqual(clean_street("Bärenplatz 29", ""), ("Bärenplatz", "29"))
        self.assertEqual(clean_street("r. Neuve, 5", ""), ("r. Neuve", "5"))
        self.assertEqual(clean_street("Kramgasse 62", "62"), ("Kramgasse", "62"))

    def test_phone_marks_are_dropped(self):
        self.assertEqual(clean_street("pl. de la Gare. R T 180", ""), ("pl. de la Gare", ""))


class SameAddress(unittest.TestCase):
    def test_marks(self):
        for s in ("m. a", "m. a.", "m.a.", "dito"):
            self.assertTrue(SAME.match(s), s)
        self.assertFalse(SAME.match("Maupas"))


class Surname(unittest.TestCase):
    def test_wrong_inheritance_is_replaced(self):
        self.assertEqual(own_surname({"surname": "Hegner", "dash_prefix": "1", "text": "Grüter, Alfred."}), "Grüter")
        self.assertEqual(own_surname({"surname": "Roth", "dash_prefix": "1", "text": "— Rud., Sohn"}), "Roth")
        self.assertEqual(own_surname({"surname": "☎ Adler", "dash_prefix": "0", "text": "☎ Adler, Gasthaus"}), "Adler")


class FrakturBaende(unittest.TestCase):
    """Strom B (Gemini, 1861–1879): Fliesstext, fortgesetzte Rubrik, Zeile ohne Text."""

    def row(self, **kw):
        base = {"page": "184", "seq": "2", "heading": "Zimmermeister.", "text": "", "dash_prefix": "0",
                "surname": "", "alliance_name": "", "forename": "", "title": "", "civil_status": "",
                "occupation": "", "origin": "", "street": "", "building_no": "", "phone": "", "qa_flags": ""}
        return {**base, **kw}

    def test_fliesstext_wird_geteilt(self):
        r = self.row(text="Berger, L., Längg. 194. Blösch, A., zw. den Th. 184. Merz, J., Kramg. 202. "
                          "Weber, Marktg. 83. Zahnd, bei der Daube.")
        out = split_run_in(r)
        self.assertEqual([x["surname"] for x in out], ["Berger", "Blösch", "Merz", "Weber", "Zahnd"])
        self.assertEqual((out[2]["forename"], out[2]["street"], out[2]["building_no"]), ("J.", "Kramg", "202"))
        self.assertEqual(out[2]["seq"], "2.3")
        self.assertTrue(all("fliesstext" in x["qa_flags"] for x in out))

    def test_kurze_zeile_bleibt(self):
        r = self.row(text="Merz, J., Kramg. 202.")
        self.assertEqual(split_run_in(r), [r])

    def test_rubrik_am_seitenanfang_fortgesetzt(self):
        rows = [self.row(page="1", heading="Schneider.", surname="Moser"), self.row(page="2", heading="", surname="Zaugg"),
                self.row(page="2", heading="Seiler.", surname="Aebi"), self.row(page="2", heading="", surname="Ammann")]
        out = carry_heading(rows)
        self.assertEqual([r["heading"] for r in out], ["Schneider.", "Schneider.", "Seiler.", "Seiler."])
        self.assertIn("rubrik_vorseite", out[1]["qa_flags"])
        self.assertIn("rubrik_spalte", out[3]["qa_flags"])

    def test_rubrik_ueber_den_spaltenwechsel(self):
        # 1867 S. 215: «Milch- u. Butterhändler.» links bis Habegger, rechts weiter ab Hadorn, ohne Rubrik
        rows = [self.row(page="227", heading="Milch- u. Butterhändler.", surname="Habegger"),
                self.row(page="227", heading="", surname="Hadorn"), self.row(page="227", heading="", surname="Jaggi"),
                self.row(page="227", heading="", surname="Jost"), self.row(page="227", heading="", surname="Zürcher")]
        self.assertEqual({r["heading"] for r in carry_heading(rows)}, {"Milch- u. Butterhändler."})

    def test_neues_alphabet_ohne_rubrik_bleibt_leer(self):
        rows = [self.row(page="2", heading="Seiler.", surname="Wyss"), self.row(page="2", heading="", surname="Aebi")]
        self.assertEqual(carry_heading(rows)[1]["heading"], "")

    def test_leere_zeile_behaelt_geerbten_namen(self):
        self.assertEqual(own_surname({"surname": "Jäggi", "dash_prefix": "1", "text": ""}), "Jäggi")

    def test_gleichheitszeichen_ist_allianz(self):
        self.assertEqual(own_surname({"surname": "Wattenwyl", "dash_prefix": "1", "text": "= v. Frisching F. C. F."}),
                         "Wattenwyl")


class Sections(unittest.TestCase):
    def test_outside(self):
        self.assertEqual(section_of(next(iter(__import__("convert").SECTIONS)), 1), "")


if __name__ == "__main__":
    unittest.main()


def _r(text="", occupation="", street="", heading="", surname="", qa_flags="", civil_status=""):
    return {"text": text, "occupation": occupation, "street": street, "heading": heading, "surname": surname,
            "qa_flags": qa_flags, "civil_status": civil_status}


class TzLigatur(unittest.TestCase):
    """27.11.2026: 18 von 18 Stichproben «Mez…»/«Mzg» haben im Druck die tz-Ligatur."""

    def test_metzg_formen(self):
        for got, want in (("Mezg.", "Metzg."), ("Mezgerg.", "Metzgerg."), ("Mezgergasse", "Metzgergasse"),
                          ("Mezgg.", "Metzgg."), ("Mzg.", "Mtzg."), ("Mezggergasse", "Metzggergasse")):
            r = fix_tz(_r(text=f"Bütikofer Marg., {got} 76", street=got))
            self.assertEqual((r["street"], r["text"]), (want, f"Bütikofer Marg., {want} 76"), got)
            self.assertIn("korr_tz", r["qa_flags"])

    def test_beruf_und_rubrik(self):
        r = fix_tz(_r(occupation="Mezger u. Schweinmezg.", heading="Mezger.", text="— Albr., Mezger u. Schweinmezg."))
        self.assertEqual((r["occupation"], r["heading"]), ("Metzger u. Schweinmetzg.", "Metzger."))
        self.assertEqual(fix_tz(_r(occupation="Schriftſezer"))["occupation"], "Schriftſetzer")
        self.assertEqual(fix_tz(_r(civil_status="Wwe. des Mezgers"))["civil_status"], "Wwe. des Metzgers")

    def test_familienname_und_andere_woerter_bleiben(self):
        r = fix_tz(_r(text="Mezener J., Matte 4", surname="Mezener", street="Matte"))
        self.assertEqual((r["text"], r["surname"], r["qa_flags"]), ("Mezener J., Matte 4", "Mezener", ""))
        self.assertEqual(fix_tz(_r(surname="Mezger"))["surname"], "Mezger")
        self.assertEqual(fix_tz(_r(occupation="Metzger", street="Metzg."))["qa_flags"], "")


class RubrikZ(unittest.TestCase):
    """Fraktur-Z am Rubrikanfang als B gelesen (1863–1879), 1879 «Ziegler.» für «Zügler.»."""

    def heads(self, hs):
        return [r["heading"] for r in fix_rubrics([_r(heading=h) for h in hs])]

    def test_ende_des_registers(self):
        self.assertEqual(self.heads(["Zinngießer.", "Becker- u. Pastetenbäcker.", "Bügler.", "", "Burichter."]),
                         ["Zinngießer.", "Zucker- u. Pastetenbäcker.", "Zügler.", "", "Zurichter."])
        self.assertEqual(self.heads(["Zucker- und Pastetenbäcker.", "Ziegler.", "Zurichter."]),
                         ["Zucker- und Pastetenbäcker.", "Zügler.", "Zurichter."])
        self.assertEqual(self.heads(["Zimmermeister.", "Bürstler."]), ["Zimmermeister.", "Zürstler."])

    def test_echte_b_rubriken_bleiben(self):
        self.assertEqual(self.heads(["Bäcker.", "Bonneterie.", "Buchbinder.", "Ziegler.", "Zimmermeister."]),
                         ["Bäcker.", "Bonneterie.", "Buchbinder.", "Ziegler.", "Zimmermeister."])
        # eine korrigierte Rubrik öffnet den Z-Bereich nicht
        self.assertEqual(self.heads(["Bügler.", "Buchbinder."]), ["Zügler.", "Buchbinder."])
        r = fix_rubrics([_r(heading="Bahnärzte.")])[0]
        self.assertEqual((r["heading"], r["qa_flags"]), ("Zahnärzte.", "korr_rubrik"))


class AtImage(unittest.TestCase):
    """Am Bild geprüfte Verlesungen (convert.fix_at_image)."""

    def row(self, **kw):
        return {"entry_id": "x", "street_raw": "", "forename": "", "building_no": "", "text": "", "qa_flags": "", **kw}

    def test_street_of_the_volume(self):
        r = fix_at_image("1860", [self.row(street_raw="Gerbergrahen", text="Stübner, Gerbergrahen 139.")])[0]
        self.assertEqual((r["street_raw"], r["text"], r["qa_flags"]), ("Gerberngraben", "Stübner, Gerberngraben 139.", "korr_bild"))

    def test_other_volume_untouched(self):
        r = self.row(street_raw="Junkergasse", text="X, Junkergasse 1.")
        self.assertEqual(fix_at_image("1861", [r]), [r])

    def test_single_entry(self):
        r = fix_at_image("1861", [self.row(entry_id="1861-einwohner-135-056", forename="E", text="Sulger E., Buchbind.")])[0]
        self.assertEqual((r["forename"], r["text"]), ("C", "Sulger C., Buchbind."))

    def test_changed_reading_is_an_error(self):  # neue Lesung: die Korrektur passt nicht mehr und muss neu geprüft werden
        with self.assertRaises(ValueError):
            fix_at_image("1861", [self.row(entry_id="1861-einwohner-135-056", forename="F")])


class FeuerwehrGruppe(unittest.TestCase):
    """Feuerwehr unter einem Kopf: Name aus dem Text, Rang in den Beruf (convert.fix_office_groups)."""

    def row(self, text, forename="", surname="Feuerwehr-Kommandant Ernst Kuenzi", occ=""):
        return {"surname": surname, "forename": forename, "occupation_raw": occ, "text": text,
                "surname_inherited": "1", "qa_flags": "", "entry_type": "person"}

    def test_1899(self):
        rows = fix_office_groups([self.row("Feuerwehr-Kommandant Ernst Kuenzi, Matte, Gerbergasse 3"),
                                  self.row("— -Adjutant K. Mischler, Stadtbachstrasse 8", "K. Mischler", occ="Adjutant"),
                                  self.row("— -Hauptmann, Rud. v. Tavel, Schosshaldenstrasse 22", "Rud. v. Tavel"),
                                  self.row("— -Arzt Dr. H. Seiler, Marktg. 10")])
        self.assertEqual([(r["surname"], r["forename"], r["occupation_raw"]) for r in rows],
                         [("Kuenzi", "Ernst", "Feuerwehr-Kommandant"), ("Mischler", "K.", "Feuerwehr-Adjutant"),
                          ("v. Tavel", "Rud.", "Feuerwehr-Hauptmann"), ("Seiler", "H.", "Feuerwehr-Arzt")])

    def test_kopf_ohne_namen_und_rang_ohne_strich(self):  # 1891 «Feuerwehr-Commandant A. Thormann»; 1896s «— Major …»
        rows = fix_office_groups([self.row("Feuerwehr-Commandant A. Thormann, Muristrasse 28", surname="Feuerwehr-Commandant"),
                                  self.row("— Major H. Scheuchzer, Zeughg. 20", surname="Feuerwehr-Commandant")])
        self.assertEqual([(r["surname"], r["forename"]) for r in rows], [("Thormann", "A."), ("Scheuchzer", "H.")])

    def test_ohne_gruppe_bleibt(self):  # Kopf ohne Mitglieder (1912) und andere Doppelwörter
        for r in (self.row("Feuerwehr-Wachtmeister Chr. Blaser, Ryffligässchen 16", surname="Feuerwehr-Wachtmeister"),
                  self.row("Telegraphen-Werkstätte v. G. Hasler, Mattenhof", surname="Telegraphen-Werkstätte"),
                  self.row("— -Moser, Anna, Privatière", surname="Lüthi-Meier")):
            self.assertEqual(fix_office_groups([r]), [r])


class FirmaFortsetzung(unittest.TestCase):
    """«Aebi» … «— & Hänni, Advokaturbureau»: die Firma heisst «Aebi & Hänni» (convert.fix_firm_tail)."""

    def row(self, surname, forename, text):
        return {"surname": surname, "forename": forename, "text": text, "entry_type": "person", "qa_flags": ""}

    def test_firma(self):
        r = fix_firm_tail([self.row("Aebi", "& Hänni", "— & Hänni, Advokaturbureau, Bärenplatz 21")])[0]
        self.assertEqual((r["surname"], r["forename"], r["entry_type"]), ("Aebi & Hänni", "", "firma"))

    def test_nur_strich_im_vornamen(self):  # qwen gab nur «&»; der Rest steht im Text
        r = fix_firm_tail([self.row("Böhme", "&", "— & Schindler, Bauglaserei, Aarbergerg. 61")])[0]
        self.assertEqual(r["surname"], "Böhme & Schindler")

    def test_schon_im_namen(self):
        r = fix_firm_tail([self.row("Tobler & Cie.", "& Cie.", "— & Cie. (A.-G.), Chocoladefabrik")])[0]
        self.assertEqual((r["surname"], r["forename"]), ("Tobler & Cie.", ""))

    def test_verlesener_name_bleibt(self):
        r = self.row("{— ", "& Cie", "{— & Cie, Bankgeschäft")
        self.assertEqual(fix_firm_tail([r]), [r])


class WortAmBild(unittest.TestCase):
    """In allen Bänden gleich verlesene Wörter (convert.fix_words, am Bild geprüft)."""

    def row(self, **kw):
        r = {"text": "", "surname": "", "alliance_name": "", "maiden_name": "", "occupation_raw": "", "street_raw": "",
             "qa_flags": ""}
        return {**r, **kw}

    def test_kammmacher(self):
        # 1866 S. 191 und alle Bände bis 1895: «Kammmacher.» mit drei m, als Rubrik und als Beruf
        r = fix_words([self.row(text="Anderfuhren, Kammacher, Matte 115", occupation_raw="Kammacher", heading="Kammacher.")])[0]
        self.assertEqual((r["occupation_raw"], r["text"], r["heading"]),
                         ("Kammmacher", "Anderfuhren, Kammmacher, Matte 115", "Kammmacher."))
        self.assertIn("korr_rubrik", r["qa_flags"])
        # 1897 S. 239: «Emma, Witwe des Kammmachers»
        self.assertEqual(fix_words([self.row(civil_status="Witwe des Kammachers")])[0]["civil_status"],
                         "Witwe des Kammmachers")

    def test_strasse_und_name(self):
        r = fix_words([self.row(text="Müller, J. J., Mattenhof, Schwarzhornstrasse 96", surname="Müller",
                                street_raw="Schwarzhornstrasse")])[0]
        self.assertEqual((r["street_raw"], r["text"][-21:], r["qa_flags"]),
                         ("Schwarzthorstrasse", "Schwarzthorstrasse 96", "korr_wort_bild"))
        r = fix_words([self.row(text="Pfästerer, G., Sattler", surname="Pfästerer")])[0]
        self.assertEqual(r["surname"], "Pflästerer")

    def test_schritt_2(self):  # docs/korrekturplan.md: am Bild geprüfte Formen, auch gebeugt
        r = fix_words([self.row(text="Oppiger, Fr., Wasserwerksgasse 31, Haushaltsbüchern", surname="Oppiger",
                                street_raw="Wasserwerksgasse")])[0]
        self.assertEqual((r["surname"], r["street_raw"], r["text"]),
                         ("Oppliger", "Wasserwerkgasse", "Oppliger, Fr., Wasserwerkgasse 31, Haushaltungsbüchern"))

    def test_nur_ganze_woerter(self):  # «Krang.» in «Ankrang.» oder ohne Punkt bleibt
        r = self.row(text="Ankrang. 3, Krangasse")
        self.assertEqual(fix_words([r]), [r])


class Institution(unittest.TestCase):
    """«Rebold-Galerie» ist kein Rebold mit Allianznamen Galerie (convert.fix_institutions)."""

    def row(self, surname, alliance, text, forename=""):
        return {"surname": surname, "alliance_name": alliance, "forename": forename, "text": text,
                "entry_type": "person", "qa_flags": ""}

    def test_institution(self):
        r = fix_institutions([self.row("Rebold", "Galerie", "Rebold-Galerie, Kramgasse 10")])[0]
        self.assertEqual((r["surname"], r["alliance_name"], r["entry_type"]), ("Rebold-Galerie", "", "firma"))

    def test_namen_bleiben(self):
        for r in (self.row("Hemmerling", "Heim", "Hemmerling-Heim u. Comp., Marktg. 57"),
                  self.row("Imhof", "Althaus", "— -Althaus, Wwe."),
                  self.row("Jufer", "Postbureau", "— Postbureau, Bümpliz"),        # Fortsetzung, nicht verbunden gedruckt
                  self.row("Müller", "Schule", "Müller-Schule, Anna, Lehrerin", "Anna")):
            self.assertEqual(fix_institutions([r]), [r])


class Oberrubrik(unittest.TestCase):
    """«a) Holz u. Wedelen.» steht unter «Brennmaterialien.», die Oberrubrik fehlt in der Lesung (adressbuecher-bern#4)."""

    PARENTS = {"1899-berufe-369-006": ("Brennmaterialien.", "a) Holz u. Wedelen.", "a) Holz u. Wedelen."),
               "1888-berufe-266-043": ("Confection.", "a) Von Modekleidern und Noweautés für Damen.",
                                       "a) Von Modekleidern und Nouveautés für Damen.")}

    def row(self, eid, heading):
        return {"entry_id": eid, "section": "berufe", "heading": heading, "qa_flags": ""}

    def heads(self, rows):
        return [r["heading"] for r in fix_parent_headings(rows, self.PARENTS)]

    def test_lauf_bis_zur_naechsten_rubrik(self):
        rows = [self.row("1899-berufe-369-005", "Brenner."), self.row("1899-berufe-369-006", "a) Holz u. Wedelen."),
                self.row("1899-berufe-369-007", "a) Holz u. Wedelen."), self.row("1899-berufe-369-020", "c) Torf."),
                self.row("1899-berufe-369-021", "Briefmarkenhandlungen."), self.row("1899-berufe-369-022", "a) Fabrikation.")]
        self.assertEqual(self.heads(rows), ["Brenner.", "Brennmaterialien. a) Holz u. Wedelen.",
                                            "Brennmaterialien. a) Holz u. Wedelen.", "Brennmaterialien. c) Torf.",
                                            "Briefmarkenhandlungen.", "a) Fabrikation."])

    def test_unterrubrik_nach_druck(self):
        rows = [self.row("1888-berufe-266-043", "a) Von Modekleidern und Noweautés für Damen."),
                self.row("1888-berufe-266-044", "a) Von Modekleidern und Noweautés für Damen.")]
        self.assertEqual(self.heads(rows), ["Confection. a) Von Modekleidern und Nouveautés für Damen."] * 2)

    def test_kolumnentitel_unterbricht_nicht(self):
        rows = [self.row("1888-berufe-266-043", "a) Von Modekleidern und Noweautés für Damen."),
                self.row("1888-berufe-267-001", "Confection."), self.row("1888-berufe-267-002", "b) Von Männer-Garderobe.")]
        self.assertEqual(self.heads(rows)[1:], ["Confection.", "Confection. b) Von Männer-Garderobe."])


class LangesS(unittest.TestCase):
    """Fraktur: «Probſt» ist «Probst»; ß bleibt (docs/korrekturplan.md)."""

    def test_angleichen(self):
        r = fix_long_s([{"surname": "Probſt", "forename": "Joſ.", "text": "Probſt, Joſ., Keßlerg. 282.", "qa_flags": ""}])[0]
        self.assertEqual((r["surname"], r["forename"], r["text"], r["qa_flags"]),
                         ("Probst", "Jos.", "Probst, Jos., Keßlerg. 282.", "langes_s"))

    def test_ohne_langes_s_unveraendert(self):
        r = {"surname": "Keßler", "text": "Keßler, Joh.", "qa_flags": ""}
        self.assertEqual(fix_long_s([r]), [r])


class FalschesFeld(unittest.TestCase):
    """Angaben im falschen Feld (convert.fix_misplaced, docs/korrekturplan.md Schritt 1)."""

    def row(self, **kw):
        r = {"surname": "", "forename": "", "title": "", "civil_status": "", "occupation_raw": "", "entry_type": "person",
             "qa_flags": ""}
        return {**r, **kw}

    def test_zusatz_gehoert_zum_namen(self):
        self.assertEqual(fix_misplaced([self.row(surname="Landeshydrographie", occupation_raw="schweizerische")])[0]["surname"],
                         "Landeshydrographie, schweizerische")
        r = fix_misplaced([self.row(surname="Alkoholverwaltung", occupation_raw="eidg.")])[0]
        self.assertEqual((r["surname"], r["occupation_raw"], r["entry_type"], r["qa_flags"]),
                         ("Alkoholverwaltung, eidg.", "", "institution", "feld"))

    def test_person_mit_vorname_bleibt(self):
        r = self.row(surname="Müller", forename="Hans", occupation_raw="eidg.")
        self.assertEqual(fix_misplaced([r]), [r])

    def test_titel_nur_einmal(self):
        r = fix_misplaced([self.row(title="Dr., Prof.", occupation_raw="Prof. d. Chemie")])[0]
        self.assertEqual((r["title"], r["occupation_raw"]), ("Dr.", "Prof. d. Chemie"))

    def test_titel_ohne_doppel_bleibt(self):
        r = self.row(title="Dr. med.", occupation_raw="Arzt")
        self.assertEqual(fix_misplaced([r]), [r])

    def test_firma_im_zivilstand(self):
        r = fix_misplaced([self.row(civil_status="i. F. Röthlisberger & Comp.")])[0]
        self.assertEqual((r["civil_status"], r["occupation_raw"]), ("", "i. F. Röthlisberger & Comp."))
        r = fix_misplaced([self.row(surname="Barrot", civil_status="Witwe & Sohn", entry_type="firma")])[0]
        self.assertEqual((r["civil_status"], r["forename"]), ("", "Witwe & Sohn"))

    def test_witwe_bleibt(self):
        r = self.row(civil_status="Wwe.")
        self.assertEqual(fix_misplaced([r]), [r])


class SelteneFormen(unittest.TestCase):
    """Seltene Formen, am Bild geprüft (convert.rare_forms, data/review/seltene_formen.csv): nur verlesene, je Eintrag."""

    def test_eintrag_berichtigt(self):
        r = {"entry_id": "1909-einwohner-157-008", "surname": "Aebg", "street_raw": "", "qa_flags": "",
             "text": "Aebg, Anna, Frl., Lehrerin"}
        r = fix_at_image("1909", [r])[0]
        self.assertEqual((r["surname"], r["text"][:5], r["qa_flags"]), ("Abegg", "Abegg", "korr_bild"))

    def test_echte_seltene_namen_bleiben(self):  # am Bild als gedruckt bestätigt, z. B. «Jentzer» neben «Jenzer»
        gelesen = {v[0] for e in convert.RARE.values() for v in e.values()}
        self.assertFalse({"Jentzer", "Morat", "Moses", "Baum"} & gelesen)


class RubrikAmBild(unittest.TestCase):
    """Korrekturplan Schritt 5: Rubriken über einem Teil der vorigen Rubrik, am Bild berichtigt (ENTRY_AT_IMAGE)."""

    def test_buchhandlungen_1906(self):
        r = {"entry_id": "1906-berufe-446-028", "heading": "Büchsenmacher.", "street_raw": "", "qa_flags": "",
             "text": "* Kaiser & Co., Schulbuch- und Kunsthandlung"}
        self.assertEqual(fix_at_image("1906", [r])[0]["heading"], "Buch-, Verlags- u. Kunsthandlungen.")

    def test_echte_buechsenmacher_bleiben(self):  # «Büchsenmacher.» steht im Druck vor Schwarz, Hans
        r = {"entry_id": "1906-berufe-446-049", "heading": "Büchsenmacher.", "street_raw": "", "qa_flags": "",
             "text": "* Schwarz, Hans, Waghausg. 5 1655"}
        self.assertEqual(fix_at_image("1906", [r]), [r])
