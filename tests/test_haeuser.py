"""Häuserverzeichnisse (scripts/05_haeuser.py, Issue #3) und Verortung über die Tabelle 1882 (scripts/11_haeuser_geo.py, #2).

Die Fälle stammen aus den am Bild geprüften Seiten 1883 S. 249–272 und 1900 S. 534/538.
"""

import importlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
h = importlib.import_module("05_haeuser")
g = importlib.import_module("11_haeuser_geo")


class Nummern(unittest.TestCase):
    def test_reihen_und_buchstaben(self):
        self.assertEqual(h.expand_nos("25, 25 a u. 25 b"), (["25", "25a", "25b"], []))
        self.assertEqual(h.expand_nos("22 u. 22 a—d"), (["22", "22a", "22b", "22c", "22d"], []))

    def test_klammer_ist_zweite_strasse(self):
        self.assertEqual(h.expand_nos("2 (19)"), (["2"], ["19"]))

    def test_hausname(self):
        self.assertEqual(h.house_name("(Favorite) Französ. Republik"), ("Favorite", "Französ. Republik"))


class Titel(unittest.TestCase):
    def test_strassenseite(self):
        self.assertEqual(h.parse_heading("Nägeligasse (Schattseite)."),
                         {"street": "Nägeligasse", "side": "Schattseite", "second": ""})

    def test_lagebeschreibung_zwei_quartiere(self):
        self.assertTrue(h.DESC.match("G H Flur. Verbindet unterhalb Könizstrasse 24 die Sulgeneckstrasse"))
        self.assertTrue(h.DESC.match("G. Flur. Verbindet"))


class Strassen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = g.Table()

    def test_abkuerzungen(self):
        for raw, want in [("Neueng.", "neuengasse"), ("Grchtg", "gerechtigkeitsgasse"), ("Inn. Bollw", "inneres bollwerk"),
                          ("Metzgg", "metzgergasse"), ("Münz-graben", "münzgraben")]:
            self.assertEqual(self.t.street(raw)[0], want, raw)

    def test_quartier_ist_keine_strasse(self):
        for raw in ("Weissenbühl", "Ostermundigen", "Sand-rain", "Mattenh"):
            self.assertEqual(self.t.street(raw)[0], "", raw)

    def test_nummer_ohne_leerzeichen(self):
        self.assertEqual(g.key_no("38 a"), "38a")


if __name__ == "__main__":
    unittest.main()
