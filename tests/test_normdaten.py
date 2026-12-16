"""Verknüpfung mit HLS/Wikidata (scripts/82_normdaten.py, 83_geprueft.py) und der geprüfte Bestand."""

import csv
import importlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
nd = importlib.import_module("82_normdaten")
gp = importlib.import_module("83_geprueft")


def read(p):
    return list(csv.DictReader((ROOT / p).open(encoding="utf-8")))


class Contradiction(unittest.TestCase):
    def test_craft_against_field(self):
        self.assertTrue(nd.contradicts("Sattlermeister", "Wissenschaft|Agronom"))
        self.assertTrue(nd.contradicts("Tapezierer", "Bildung und Wissenschaft"))
        self.assertFalse(nd.contradicts("Seminardirektor", "Bildung und Wissenschaft"))
        self.assertFalse(nd.contradicts("Wickler", "Politik"))
        self.assertFalse(nd.contradicts("Schlosser", ""))


class Build(unittest.TestCase):
    E = {"a": {"section": "einwohner", "volume": "1910", "surname": "Brown", "alliance_name": "Nathan", "forename": "C.",
               "occupation_raw": "Ingenieur", "heading": "", "origin_raw": ""}}
    P = {x: {"qid": f"Q{x}", "label": x, "birth": "1863-06-17", "death": "", "gnd": "", "occupations": ""} for x in "12"}

    def check(self, hls, verdict):
        return {"hls_id": hls, "qid": "", "name": hls, "verdict": verdict, "entry_ids": "a", "note": "n"}

    def test_tiers(self):
        rows = gp.build([self.check("1", "bestätigt"), self.check("2", "falsch")], self.E, self.P)
        self.assertEqual([(r["qid"], r["tier"], r["surname"], r["birth"]) for r in rows],
                         [("Q1", "wahrscheinlich", "Brown-Nathan", "1863"), ("Q2", "verworfen", "Brown-Nathan", "1863")])

    def test_person_before_1880(self):
        c = {**self.check("9", "bestätigt"), "name": "Jakob Stämpfli", "birth": "1820", "death": "1879"}
        r = gp.build([c], self.E, self.P)[0]
        self.assertEqual((r["qid"], r["hls_id"], r["label"], r["birth"]), ("", "9", "Jakob Stämpfli", "1820"))

    def test_one_person_per_entry(self):
        with self.assertRaises(SystemExit):
            gp.build([self.check("1", "bestätigt"), self.check("2", "plausibel")], self.E, self.P)


class Published(unittest.TestCase):
    def test_links_follow_the_verdicts(self):
        want = {(e, c["hls_id"] or c["qid"], gp.TIER[c["verdict"]])
                for c in read("data/csv/32_hls_check.csv") for e in c["entry_ids"].split()}
        have = {(r["entry_id"], r["hls_id"] or r["qid"], r["tier"]) for r in read("data/csv/10_authority_links.csv")}
        self.assertEqual(want, have)

    def test_page_shows_no_rejected_person(self):
        shown = {(r["entry_id"], r["hls_id"] or r["qid"]): r["tier"] for r in read("web/normdaten.csv")}
        for r in read("data/csv/10_authority_links.csv"):
            got = shown.get((r["entry_id"], r["hls_id"] or r["qid"]))
            self.assertEqual(got, None if r["tier"] == "verworfen" else "geprüft", r["entry_id"])


if __name__ == "__main__":
    unittest.main()
