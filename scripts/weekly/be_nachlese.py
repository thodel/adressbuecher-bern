"""be_nachlese.py — Strom A nachlesen: Seiten, die be_weekly.py ausgelassen hat oder die ohne Schlusszeile blieben.

    python3 be_nachlese.py --plan            # nur zählen
    python3 be_nachlese.py [--only 1902]     # lesen, sammeln, Stand nachführen

Anlass: bis 15.12.2026 nahm be_weekly.py je Teil nur den längsten Block; ab 1902 zerlegen Inseratenblöcke die
Register, und bis zu drei Viertel fehlten. Hier gelten die neuen Bereiche (be_weekly.sections, .skipped). Gelesen
wird, was darin noch fehlt; vorhandene Lesungen bleiben.

Seiten ohne Schlusszeile {"type":"end"} verwirft collect.py. Sie werden in anderer Bildbreite (WIDTHS) wiederholt; mit
demselben Bild und Temperatur 0 endet der Versuch gleich. Bleibt die Schlusszeile wieder aus, gilt die vollständigste
Lesung mit dem Vermerk «no_end» in qa_flags (nach adressbuecher-basel, bs_nachlese.py).

Fortsetzbar: ein zweiter Aufruf liest nur, was noch fehlt. Wartet nicht auf andere Läufe (das tut nach_zh.sh).
"""
from __future__ import annotations

import csv
import datetime as dt
import fcntl
import json
import shutil
import subprocess
import sys
from pathlib import Path

import be_weekly as bw

WIDTHS = (1300, 1400)
FULL = bw.WORK / "full"


def ended(f: Path) -> bool:
    return f.exists() and bool(json.loads(f.read_text(encoding="utf-8")).get("ended"))


def entries(f: Path) -> list[str]:
    """Verschiedene Einträge einer Lesung (Wiederholungen aus einer Schleife zählen nicht)."""
    if not f.exists():
        return []
    return list(dict.fromkeys(x for x in f.read_text(encoding="utf-8").splitlines()
                              if x.strip() and json.loads(x).get("type") in ("entry", "row")))


def wanted(parts: list[dict], res: Path, vol: str) -> tuple[dict, list[int]]:
    """Neue Bereiche und die Bilder darin ohne beendete Lesung."""
    secs = bw.sections(parts)
    skip = bw.skipped(parts, secs)
    pages = [p for lo, hi in secs.values() for p in range(lo, hi + 1) if p not in skip]
    return secs, [p for p in pages if not ended(res / f"{vol}_p{p:03d}_x2.json")]


def choose(cand: list[Path]) -> tuple[Path | None, bool]:
    """Beste Lesung und ob sie beendet ist. Eine beendete zählt nur, wenn sie höchstens ein Zehntel kürzer ist
    als die längste vorhandene."""
    n = {f: len(entries(f.with_suffix(".jsonl"))) for f in cand if f.exists()}
    n = {f: k for f, k in n.items() if k}
    if not n:
        return None, False
    top = max(n.values())
    fin = [f for f in n if ended(f) and n[f] >= 0.9 * top]
    return (max(fin, key=n.get), True) if fin else (max(n, key=n.get), False)


def accept(f: Path, dst: Path, fin: bool) -> None:
    """Die gewählte Lesung an die Stelle der Seite setzen; ohne Schlusszeile mit Vermerk und ohne Wiederholungen."""
    meta = json.loads(f.read_text(encoding="utf-8"))
    body = f.with_suffix(".jsonl").read_text(encoding="utf-8")
    if not fin:
        body = "".join(x + "\n" for x in dict.fromkeys(y for y in body.splitlines() if y.strip()))
        meta.update(page_flag="no_end", ended=True)
    dst.with_suffix(".jsonl").write_text(body, encoding="utf-8")
    dst.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


def read(pages: list[int], rows: list[dict], width: int, vol: str, d: Path, res: Path) -> None:
    bw.fetch(rows, [[p, p] for p in pages], width, vol, d)
    imgs = [str(d / f"{vol}_p{p:03d}.jpeg") for p in pages]
    bw.run([sys.executable, "run_qwen.py", "--workers", "4", "--upscale", "2", "--out", str(res), *imgs],
           d.parent / "run.log")
    shutil.rmtree(d, ignore_errors=True)


def volume(v: str, st: dict) -> None:
    vol, d = f"bern{v}", bw.HERE / v
    out = FULL / vol
    res = out / "results"
    rows = list(csv.DictReader(open(d / "iiif_pages.csv", encoding="utf-8")))
    parts = list(csv.DictReader(open(d / "classify.csv", encoding="utf-8")))
    secs, todo = wanted(parts, res, vol)
    if not todo and secs == st[v].get("sections") and st[v].get("nachlese"):
        return
    new = [p for p in todo if not (res / f"{vol}_p{p:03d}_x2.json").exists()]
    bw.log(f"{v}: Nachlese, {len(todo)} Bilder ({len(new)} neu), Teile {secs}")
    if new:
        read(new, rows, bw.read_width(rows), vol, out / "pages", res)
    opened = wanted(parts, res, vol)[1]
    for w in WIDTHS:
        retry = [p for p in opened if not ended(out / "nachlese" / f"w{w}" / f"{vol}_p{p:03d}_x2.json")
                 and not any(ended(out / "nachlese" / f"w{x}" / f"{vol}_p{p:03d}_x2.json") for x in WIDTHS)]
        if retry:
            (out / "nachlese" / f"w{w}").mkdir(parents=True, exist_ok=True)
            read(retry, rows, w, vol, out / "nachlese" / "pages", out / "nachlese" / f"w{w}")
    stat = {"gelesen": len(new), "wiederholt": len(opened), "no_end": [], "offen": []}
    for p in opened:
        name = f"{vol}_p{p:03d}_x2.json"
        f, fin = choose([res / name, *(out / "nachlese" / f"w{w}" / name for w in WIDTHS)])
        if f is None:
            stat["offen"].append(p)
            continue
        accept(f, res / name, fin)
        if not fin:
            stat["no_end"].append(p)
    cmd = [sys.executable, "collect.py", str(res), "--volume", vol, "--out", str(out / "entries.csv"),
           "--keep-sss"]
    if "berufe" in secs:
        cmd += ["--carry-heading", "{}-{}".format(*secs["berufe"])]
    if bw.run(cmd, d / "run.log"):
        raise RuntimeError("collect.py")
    subprocess.run(["rsync", "-rt", "--exclude", "pages/", f"{out}/", str(bw.SHARE / "full" / vol) + "/"], check=False)
    with open(out / "entries.csv", encoding="utf-8") as fh:
        n = sum(1 for _ in csv.DictReader(fh))
    old = st[v].get("entries")
    st[v].update(sections=secs, entries=n, nachlese=stat, finished=f"{dt.datetime.now(bw.TZ):%Y-%m-%d %H:%M}")
    bw.save_state(st)
    bw.log(f"{v}: Nachlese fertig {stat}, Einträge {old} -> {n}")


def main() -> None:
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    st = bw.load_state()
    vols = [v for v, s in st.items() if s.get("stream") == bw.STREAM and s.get("status") == "gelesen" and only in (None, v)]
    if "--plan" in sys.argv:
        for v in vols:
            parts = list(csv.DictReader(open(bw.HERE / v / "classify.csv", encoding="utf-8")))
            secs, todo = wanted(parts, FULL / f"bern{v}" / "results", f"bern{v}")
            print(v, secs, len(todo))
        return
    lock = open(bw.HERE / ".lock", "w")          # dieselbe Sperre wie be_weekly.py
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("be_weekly.py läuft")
        return
    bw.load_env()
    for v in vols:
        try:
            volume(v, st)
        except Exception as e:                    # ein Band darf die übrigen nicht aufhalten
            bw.log(f"{v}: Nachlese {e!r}")
    bw.log("Nachlese: alle Bände durch")


if __name__ == "__main__":
    main()
