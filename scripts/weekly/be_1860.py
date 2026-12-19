"""be_1860.py — Bern 1860 («Hand- und Adressbuch der Bundesstadt Bern», e-rara 1757592, ohne IIIF-Manifest) mit Gemini lesen.

    BE_GEMINI_MODEL=gemini-3.8-flash python3 be_1860.py

Seiten aus dem METS von e-rara 2440092 (1860_ids.txt, Bild-Index = gedruckte Seite): Einwohner S. 99–147,
Gewerbe S. 149–172 (Abschnitte am e-rara-Volltext bestimmt, 18.12.2026). Liest mit be_gemini.read_page wie Strom B
(Prompt, Ablage, Kostenschutz), dann collect.py. Kosten: be_gemini.cost rechnet mit dem Preis von gemini-3.5-flash.
"""
import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import be_gemini as g

ids = Path(g.HERE / "1860_ids.txt").read_text().split()
PAGES = list(range(99, 148)) + list(range(149, 173))
rows = [{"page": p, "iiif_image": f"https://www.e-rara.ch/i3f/v21/{ids[p - 1]}", "width": 1648} for p in PAGES]
vol = "bern1860"
out = g.WORK / "full" / vol / "results"
out.mkdir(parents=True, exist_ok=True)
key = g.load_key()
assert key, "kein GEMINI_API_KEY"
g.log(f"1860: {g.MODEL}, {len(rows)} Seiten")
costs = []
with ThreadPoolExecutor(4) as ex:
    for i in range(0, len(rows), 8):
        costs += [c for c in ex.map(lambda r: g.read_page(r, vol, out, key), rows[i:i + 8]) if c is not None]
        stop = g.guard(costs, probe=8) or (f"über 15 $ ({sum(costs):.2f})" if sum(costs) > 15 else "")
        if stop:
            g.log(f"1860: angehalten: {stop}"); sys.exit(1)
c = g.spent(out)
not_ended = [p for p in PAGES if '"ended": true' not in (out / f"{vol}_p{p:03d}.json").read_text()]
subprocess.run([sys.executable, "collect.py", str(out), "--volume", vol, "--out", str(out.parent / "entries.csv")], cwd=g.WORK)
n = sum(1 for _ in open(out.parent / "entries.csv", encoding="utf-8")) - 1
subprocess.run(["rsync", "-rt", f"{out.parent}/", str(g.SHARE / "full" / vol) + "/"], check=False)
g.log(f"1860: gelesen, {n} Einträge, {len(c)} Seiten, {sum(c):.2f} $ (Preis 3.5-flash), ohne Ende: {not_ended}")
