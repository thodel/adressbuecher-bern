"""Regeln für die Antiqua-Bände (qwen3.8): was sie berichtigen und was sie stehen lassen müssen."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import antiqua  # noqa: E402


def row(text, volume="bern1897", **kw):
    return {"volume": volume, "text": text, "surname": "", "alliance_name": "", "forename": "", "occupation": "", "civil_status": "",
            "street": "", "building_no": "", "heading": "", "page": "1", "phone": "", "qa_flags": "", "dash_prefix": "", **kw}


VOC = antiqua.Vocabulary([
    [row("Müller, Joh., Schneider, Aarbergergasse 3", surname="Müller", forename="Joh.", occupation="Schneider",
         street="Aarbergergasse")] * 400
    + [row("— Karl, Schreiber, Wyler, Kammerschreiber 1", surname="Meier", forename="Karl", street="Wyler")] * 400
    + [row("Wyder, A., Kramgasse 1", surname="Wyder", street="Wyder")] * 3])


class Grenzen(unittest.TestCase):
    def test_selten_waechst_mit_den_baenden(self):
        """Eine Verlesung in jedem zweiten Band bleibt selten, auch wenn Bände dazukommen («Bepstr.» mit 1899)."""
        self.assertEqual([antiqua.scaled(5, n) for n in (1, 12, 13, 24)], [5, 5, 6, 10])
        band = [row("Meier, A., Belpstrasse 1", street="Belpstrasse")] * 60
        fehler = [row("Meier, B., Bepstrasse 2", street="Bepstrasse")]
        voc = antiqua.Vocabulary([band + fehler if i < 6 else band for i in range(13)])
        self.assertEqual(voc.street.get("Bepstrasse"), "Belpstrasse")

    def test_wortschatz_kehrt_die_feste_liste_nicht_um(self):
        """Roh steht «Schreinerstr.» oft; mit 1902 wurde daraus «Schreinermstr.» → «Schreinerstr.» in allen Bänden."""
        band = [row("Meier, A., Schreinerstr.", occupation="Schreinerstr.")] * 60
        voc = antiqua.Vocabulary([band + [row("Meier, B., Schreinermstr.", occupation="Schreinermstr.")]]
                                 + [[row("Meier, C., Handlung", occupation="Handlung")] * 60
                                    + [row("Meier, D., Handlang.", occupation="Handlang.")]])
        for job, want in (("Schreinerstr.", "Schreinermstr."), ("Schreinermstr.", "Schreinermstr."), ("Handlang.", "Handlang.")):
            self.assertEqual(antiqua.fix(row(f"Meier, A., {job}", occupation=job), voc)["occupation"], want)

    def test_gedruckte_formen_bleiben(self):
        """Am Bild geprüft (16.12.2026): mit 1904 und 1905 wurde daraus «Kolonialwaren» und «Aarbgg»."""
        voc = antiqua.Vocabulary([[row("Meier, A., Kolonialwaren", occupation="Kolonialwaren")] * 200
                                  + [row("Meier, B., Kolonialwaaren", occupation="Kolonialwaaren")]
                                  + [row("Meier, C., Aarbgg. 4", street="Aarbgg.")] * 200 + [row("Meier, D., Aaregg", street="Aaregg")]])
        self.assertEqual(antiqua.fix(row("Meier, B., Kolonialwaaren", occupation="Kolonialwaaren"), voc)["occupation"], "Kolonialwaaren")
        self.assertIn("Aaregg", antiqua.fix(row("Moser, Christ., Schärlochweg 7 (Aaregg, Enge)", street="Schärlochweg"), voc)["text"])

    def test_verlesene_berufe_ab_1904(self):
        for got, want in (("Privatierre", "Privatiere"), ("Quincailerie", "Quincaillerie"), ("Stickerien", "Stickereien"),
                          ("Tierarzneyschule", "Tierarzneischule"), ("Privatier e", "Privatiere"), ("Schreiner m.", "Schreinerm.")):
            self.assertEqual(antiqua.fix(row(f"X, {got}", occupation=got), VOC)["occupation"], want)

    def test_initiale_ist_kein_allianzname(self):
        r = antiqua.fix(row("- E., Frau, Glätterin", surname="Wiesmann", alliance_name="E.", forename="E.", dash_prefix="1"), VOC)
        self.assertEqual((r["alliance_name"], r["forename"]), ("", "E."))

    def test_geerbter_genitiv(self):
        for dash, want in (("1", "Stämpfli"), ("0", "Stämpfli's")):
            self.assertEqual(antiqua.fix(row("- N., Lieferant", surname="Stämpfli's", dash_prefix=dash), VOC)["surname"], want)

    def test_inserat_ist_keine_rubrik(self):
        for h in ("☎ Gutsmolkerei Hafwyl", "EMIL BRAND, Notar", "§ praktiziert nicht.", "Otto Blunier"):
            self.assertFalse(antiqua.is_rubric(h), h)
        self.assertTrue(antiqua.is_rubric("Molkereien."))

    def test_fussnote_praktiziert_nicht(self):
        for before, want in (("Notare.", "Notare."), ("Förster u. Forsttaxatoren.", "Fürsprecher.")):
            rows = antiqua.rubrics([row("A, B.", heading=before), row("C, D.", heading="§ praktiziert nicht."),
                                    row("E, F.", heading="(siehe Seite 49).")])
            self.assertEqual([r["heading"] for r in rows], [before, want, want])

    def test_abgetrennter_buchstabe_verschiebt_den_text_nicht(self):
        r = antiqua.fix(row("X, A., Schreiner m., Sarglager u. Möbelhdl.", occupation="Schreiner m., Sarglager u. Möbelhdl."), VOC)
        self.assertEqual(r["text"], "X, A., Schreinerm., Sarglager u. Möbelhdl.")

    def test_feste_liste_statt_haeufigkeit(self):
        """Verlesungen, die mit 1902 und 1903 über die Grenze für «selten» kamen."""
        for got, want in (("Erachstr.", "Erlachstr."), ("Felsenastrasse", "Felsenaustrasse"), ("Alpenackstr.", "Alpeneckstr."),
                          ("Grezerzweg", "Greyerzweg"), ("Aargauerstalten", "Aargauerstalden"), ("Wagnhausgasse", "Waghausgasse"),
                          ("Rabentalstrasse", "Rabbentalstrasse"), ("Aussenholligen", "Ausserholligen"), ("Wyderrein", "Wyderrain"),
                          ("Schöneeggweg", "Schöneggweg"), ("Greverzweg", "Greyerzweg"), ("Bubenberglpl.", "Bubenbergpl.")):
            self.assertEqual(antiqua.fix(row(f"X, {got} 4", street=got), VOC)["street"], want)


class Fix(unittest.TestCase):
    def fix(self, text, **kw):
        return antiqua.fix(row(text, **kw), VOC)

    def test_angaben_im_richtigen_feld(self):
        for job, civil, want in (("Sohn, Buchbinder", "", ("Buchbinder", "Sohn")), ("Amtsnotar, Sohn", "", ("Amtsnotar", "Sohn")),
                                 ("", "Privatière", ("Privatière", "")), ("", "Witwe, Privatière", ("Privatière", "Witwe")),
                                 ("Seifenfabrikant", "gew.", ("gew. Seifenfabrikant", "")), ("Schreiner, Wyler", "", ("Schreiner", "")),
                                 ("Schneider", "Frau", ("Schneider", "Frau")), ("Lehrer in Wyler bei Bern", "Wwe.", ("Lehrer in Wyler bei Bern", "Wwe."))):
            r = self.fix("Koch, Karl, Kramgasse 1", occupation=job, civil_status=civil)
            self.assertEqual((r["occupation"], r["civil_status"]), want)

    def test_zwei_adressen(self):
        for text, street, no, want in (
                ("Hitz, E., Kramgasse 58 u. Metzgergasse 53", "Kramgasse 58 u. Metzgergasse", "53", ("Kramgasse", "58")),
                ("Frey, A., Laden, Bubenbergplatz Nr. 10; Atelier Holligenstr. 21", "Bubenbergplatz Nr. 10; Atelier Holligenstr", "10",
                 ("Bubenbergplatz", "10")),
                ("Rupf, H., Posamentier (Theaterplatz 2), Waisenhauspl. 21", "Theaterplatz 2, Waisenhauspl", "21",
                 ("Theaterplatz 2, Waisenhauspl", "21")),
                ("Koch, A., Kramgasse 5", "Kramgasse", "5", ("Kramgasse", "5"))):
            r = self.fix(text, street=street, building_no=no)
            self.assertEqual((r["street"], r["building_no"]), want)

    def test_aarbergergasse(self):
        """Die Lesung liess in «Aarbergergasse» oft das «er» aus; der Ort Aarberg bleibt."""
        for text, want in (("Koch, Aarberggasse 43", "Koch, Aarbergergasse 43"), ("Koch, Aarbergg. 42", "Koch, Aarbergerg. 42"),
                           ("Koch, Aarbergergasse 1", "Koch, Aarbergergasse 1"), ("Koch, in Aarberg", "Koch, in Aarberg")):
            r = self.fix(text, street=text.split(", ")[1])
            self.assertEqual((r["text"], r["street"]), (want, want.split(", ")[1]))

    def test_leerzeichen(self):
        r = self.fix("— Joh., Schneider, Aarberg ergasse 3", street="Aarberg ergasse")
        self.assertEqual(r["street"], "Aarbergergasse")
        self.assertIn("korr_leerzeichen", r["qa_flags"])

    def test_trennstrich(self):
        self.assertEqual(self.fix("X, Lorraine-strasse 4", street="Lorraine-strasse")["street"], "Lorrainestrasse")
        # echte Bindestriche: Doppelnamen und Wendungen
        self.assertEqual(self.fix("Müller-Meier, Vice-präsident")["text"], "Müller-Meier, Vice-präsident")

    def test_feste_liste(self):
        for got, want in (("Neuangasse", "Neuengasse"), ("Neung.", "Neueng."), ("Neugasse", "Neuengasse"), ("Brungg.", "Brunng."),
                          ("Brunnengasse", "Brunngasse"), ("Brunggasshalde", "Brunngasshalde"), ("Junkereng.", "Junkerng."),
                          ("Marzillistrasse", "Marzilistrasse"), ("Waghäusgasse", "Waghausgasse"), ("Wyderain", "Wyderrain")):
            with self.subTest(got):
                r = self.fix(f"X, Joh., {got} 4", street=got)
                self.assertEqual(r["street"], want)
                self.assertEqual(r["text"], f"X, Joh., {want} 4")

    def test_gedruckte_formen_bleiben(self):
        for s in ("Neuengasse", "Neueng.", "Brunngasse", "Brunnmattstrasse", "Brunnhofweg", "Marzilistr.", "Waghausg.", "Waaghausgasse",
                  "Gerechtigg.", "Hotelgasse", "Bubenbergrain", "Junkerngasse", "Wylerstrasse", "Neufeldstrasse"):
            with self.subTest(s):
                r = self.fix(f"X, Joh., {s} 4", street=s)
                self.assertEqual((r["street"], r["qa_flags"]), (s, ""))

    def test_schreibweise_je_jahr(self):
        self.assertEqual(self.fix("X, Käfiggässchen 4", volume="bern1891", street="Käfiggässchen")["street"], "Käfichgässchen")
        self.assertEqual(self.fix("X, Käfigg. 4", volume="bern1881", street="Käfigg.")["street"], "Käfichg.")
        self.assertEqual(self.fix("X, Käfiggässchen 4", volume="bern1893", street="Käfiggässchen")["street"], "Käfiggässchen")
        self.assertEqual(self.fix("X, Gehilfe", volume="bern1901", occupation="Gehilfe")["occupation"], "Gehülfe")
        self.assertEqual(self.fix("X, Gehilfe", volume="bern1912", occupation="Gehilfe")["occupation"], "Gehilfe")

    def test_familienname_ist_keine_strasse(self):
        self.assertEqual(self.fix("Wyder, A., Schneider", surname="Wyder")["text"], "Wyder, A., Schneider")

    def test_beruf(self):
        r = self.fix("— Chr., Schreinerstr., Postgasse 6", occupation="Schreinerstr.", street="Postgasse")
        self.assertEqual((r["occupation"], r["text"]), ("Schreinermstr.", "— Chr., Schreinermstr., Postgasse 6"))

    def test_allianz(self):
        r = self.fix("— Gust., Schlosser", dash_prefix="1", alliance_name="Küpfer")      # vom vorigen Eintrag
        self.assertEqual(r["alliance_name"], "")
        r = self.fix("— Steiner, E., Schlosser", dash_prefix="1", alliance_name="Küpfer")  # Bindestrich nicht gelesen
        self.assertEqual(r["alliance_name"], "Steiner")
        r = self.fix("— -Wyss, E.", dash_prefix="1", alliance_name="Wyss")
        self.assertEqual((r["alliance_name"], r["qa_flags"]), ("Wyss", ""))

    def test_zivilstand(self):
        r = self.fix("— Frau, Färberin", forename="Frau")
        self.assertEqual((r["forename"], r["civil_status"]), ("", "Frau"))
        r = self.fix("— Frau Louise, Schneiderin", forename="Frau Louise")
        self.assertEqual((r["forename"], r["civil_status"]), ("Louise", "Frau"))
        self.assertEqual(self.fix("X, Wwe., Marie", forename="Marie", civil_status="Wwe.")["forename"], "Marie")

    def test_telefonzeichen(self):
        self.assertEqual(self.fix("† Meyer, Th., Marktg. 34")["phone"], "1")
        self.assertEqual(self.fix("Meyer, Prok. d. † Kantonalbank")["phone"], "")   # Anschluss der Bank, nicht der Person
        self.assertEqual(self.fix("† Meyer, Th., Marktg. 34", phone="77")["phone"], "77")


class Rubriken(unittest.TestCase):
    def test_inserat_und_verweis(self):
        rows = [row("A", heading="Schneider."), row("B", heading="(siehe Inseratenteil, pag. 3)"),
                row("C", heading="Gebr. Gysi 6 Theaterplatz — Telephon 3261"), row("D", heading="7. Lebensversicherung.")]
        self.assertEqual([r["heading"] for r in antiqua.rubrics(rows)], ["Schneider.", "Schneider.", "Schneider.", "7. Lebensversicherung."])

    def test_inserate_ohne_adresse(self):
        for h in ("BAUGESELLSCHAFT HOLLIGEN A.-G.", "Generaldepot", "Frau L. Hostettler", "Bern", "* Fr. Probst"):
            self.assertFalse(antiqua.is_rubric(h), h)
        for h in ("Buchbindereien.", "Baugesellschaften.", "Buchdruckereien.", "Velohandlungen.", "Möbelschreinereien."):
            self.assertTrue(antiqua.is_rubric(h), h)

    def test_schreibweise_der_rubrik(self):
        h = lambda v, x: antiqua.rubrics([row("Aebi", volume=v, heading=x)])[0]["heading"]
        self.assertEqual(h("bern1912", "Wirthschaften u. Café-Restaurants."), "Wirtschaften u. Café-Restaurants.")
        self.assertEqual(h("bern1886", "Wirthschaften."), "Wirthschaften.")         # damals so gedruckt
        self.assertEqual(h("bern1910", "Kolonial- und Spezerewarenhandlungen."), "Kolonial- und Spezereiwarenhandlungen.")

    def test_siehe_auch_bleibt(self):
        self.assertTrue(antiqua.is_rubric("Möbelhandlungen. (Siehe auch Trödler.)"))

    @staticmethod
    def seite(*folge):
        """(Rubrik, «Name Name …») auf einer Seite; liefert die berichtigten Rubriken je Name."""
        rows = [row(n, surname=n, heading=h) for h, namen in folge for n in namen.split()]
        return [(r["surname"], r["heading"]) for r in antiqua.rubrics(rows)]

    def test_kolumnentitel_vor_der_rubrik(self):
        # 1903 Bild 509: der Kolumnentitel steht schon über den letzten Spenglern
        got = dict(self.seite(("Spengler.", "Arn Bader"), ("Spiegel.", "Beck Zoss"), ("Spinner.", "Moser"), ("Spiegel.", "Aebi Barfuss")))
        self.assertEqual((got["Beck"], got["Zoss"], got["Moser"], got["Aebi"]), ("Spengler.", "Spengler.", "Spinner.", "Spiegel."))

    def test_kolumnentitel_ohne_neue_ueberschrift(self):
        got = dict(self.seite(("Schuhhandlungen.", "Bischoff Bolliger"), ("Schuhmacher.", "Büchler Zwahlen Aegerter Aichberger")))
        self.assertEqual((got["Büchler"], got["Zwahlen"], got["Aegerter"]), ("Schuhhandlungen.", "Schuhhandlungen.", "Schuhmacher."))

    def test_verweis_gehoert_zum_titel(self):
        rows = [row("Moser, A.", surname="Moser", heading="Schröpfer."), row("(Siehe auch Trödler.)", heading="Schuhhandlungen."),
                row("Aebi, B.", surname="Aebi", heading="Schuhhandlungen.")]
        self.assertEqual([r["heading"] for r in antiqua.rubrics(rows)], ["Schröpfer.", "Schuhhandlungen.", "Schuhhandlungen."])

    def test_inserat_zwischen_gleichen_rubriken(self):
        got = dict(self.seite(("Schreiner.", "Aebi"), ("BAUGESELLSCHAFT X A.-G.", "Danz Frey"), ("Schreiner.", "Gerber")))
        self.assertEqual(set(got.values()), {"Schreiner."})

    def test_echte_rubriken_bleiben(self):
        folge = (("Glaser.", "Aebi Moser"), ("Goldschmiede.", "Nägeli Zoss"), ("Graveure.", "Aebi Homberg"))
        self.assertEqual(self.seite(*folge), [(n, h) for h, namen in folge for n in namen.split()])

    def test_querverweis(self):
        self.assertTrue(antiqua.reference(row("Reinle, s. auch Reindli")))
        self.assertFalse(antiqua.reference(row("Kuhn, Joh., s. auch Inserat, Kramg. 4", building_no="4")))


if __name__ == "__main__":
    unittest.main()


class KolumnentitelImLauf(unittest.TestCase):
    """1899 S. 395: «Korkzapfen.» über Grand Bazar … Züllig (noch Korbwaren) und Strahm (gedruckt unter Korkzapfen)."""

    def row(self, page, heading, surname):
        return {"page": page, "heading": heading, "surname": surname, "text": f"{surname}, X., Gasse 1",
                "qa_flags": "", "occupation": ""}

    def test_bis_zum_rueckfall_vorige_rubrik(self):
        rows = [self.row("394", "Korbwarenhandlungen.", n) for n in ("Baumann", "Gräber")] + \
               [self.row("395", "Korkzapfen.", n) for n in ("Hummel", "Marbach", "Züllig", "Strahm")] + \
               [self.row("395", "Kostpferdehalter.", n) for n in ("Balz", "Merstetter")]
        out = antiqua.running_heads(rows)
        self.assertEqual([r["heading"] for r in out[2:6]], ["Korbwarenhandlungen."] * 3 + ["Korkzapfen."])

    def test_zwei_rueckfaelle_bleiben(self):  # ungeordnet gelesen: nicht sicher, nichts ändern
        rows = [self.row("394", "Korbwarenhandlungen.", "Gräber")] + \
               [self.row("395", "Korkzapfen.", n) for n in ("Hummel", "Züllig", "Marbach", "Zbinden", "Strahm")] + \
               [self.row("395", "Kostpferdehalter.", "Balz")]
        self.assertEqual({r["heading"] for r in antiqua.running_heads(rows)[1:6]}, {"Korkzapfen."})
