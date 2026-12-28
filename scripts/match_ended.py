#!/usr/bin/env python3
"""Dit quelles équipes ont un match qui vient de se terminer sans score connu.

Fenêtre : de 1h15 à 6h après le coup d'envoi (un match se termine 1h à 1h20 après le coup d'envoi selon l'âge). Dès que le score est publié par
la FFHandball, l'équipe sort de la liste : on n'interroge plus pour rien.
Écrit la liste (séparée par des virgules) sur la sortie standard, vide sinon.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
now = datetime.now(timezone.utc)
cfg = json.loads((ROOT / "config" / "teams.json").read_text(encoding="utf-8"))
slugs = []
for t in cfg["teams"]:
    p = ROOT / "data" / f"{t['slug']}.json"
    if not p.exists():
        continue
    d = json.loads(p.read_text(encoding="utf-8"))
    if d.get("scores") is False:  # plateaux U9 : pas de score publié, inutile d'attendre
        continue
    for m in d["matches"]:
        if m["result"] or not m["date"]:
            continue
        start = datetime.fromisoformat(m["date"])
        if start + timedelta(hours=1, minutes=15) <= now <= start + timedelta(hours=6):
            slugs.append(t["slug"])
            break
print(",".join(slugs))
