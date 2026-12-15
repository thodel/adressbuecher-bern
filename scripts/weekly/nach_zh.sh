#!/bin/bash
# Startet die Berner Nachlese, sobald kein anderer Lesedurchgang mehr läuft (einmalig, von Hand: nohup bash nach_zh.sh &).
# Der Zürcher Lauf prüft vor jedem Band auf run_qwen.py und wartet dann seinerseits.
cd "$(dirname "$0")" || exit 1
while pgrep -f "run_qwen.py|zh_weekly.py" >/dev/null; do sleep 60; done
exec python3 be_nachlese.py >> nachlese.log 2>&1
