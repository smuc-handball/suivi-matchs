#!/usr/bin/env python3
"""Lit la feuille de match officielle (FDME, PDF FFHandball) et en tire des
données d'ÉQUIPE uniquement : déroulé du score, tirs, arrêts, 7 m, 2 minutes,
avertissements, temps morts.

Les noms des joueurs servent seulement, en mémoire, à savoir quelle équipe a
fait l'action. Aucun nom n'est enregistré.
"""
import io
import re
import time
import urllib.request

import pypdf

UA = "Mozilla/5.0 (compatible; smuc-suivi-matchs/2.0; +https://github.com/smuc-handball/suivi-matchs)"
LICENCE = re.compile(r"\b\d{13}\b")
CLOCK = re.compile(r"^(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\s+(\d+)\s*-\s*(\d+)\s*$")  # mm:ss ou hh:mm:ss (60e minute pile)


def fdm_url(code):
    return f"https://fdm.fdme.ffhandball.fr/{'/'.join(code[:4])}/{code}.pdf"


def download(code):
    time.sleep(1)
    req = urllib.request.Request(fdm_url(code), headers={"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=30).read()


def _roster(lines):
    """{nom complet: 'REC' | 'VIS'} à partir de la page 1."""
    side, players = None, {}
    for ln in lines:
        if ln.startswith("Club recevant"):
            side = "REC"
            continue
        if ln.startswith("Club visiteur"):
            side = "VIS"
            continue
        if ln.startswith("Détail score"):
            break
        if not side or ln.startswith("Officiel"):
            continue
        m = LICENCE.search(ln)
        if not m:
            continue
        head = ln[:m.start()].split()
        if head and head[0] == "X":  # capitaine
            head = head[1:]
        if head and head[0].isdigit():
            head = head[1:]
        if head:
            players[" ".join(head)] = side
    return players


def parse(pdf_bytes):
    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    pages = [p.extract_text() or "" for p in reader.pages]
    lines = [ln.strip() for ln in "\n".join(pages).splitlines()]
    players = _roster([ln.strip() for ln in pages[0].splitlines()])

    stats = {s: {"goals": 0, "missed": 0, "saves": 0, "goals_7m": 0, "missed_7m": 0,
                 "two_min": 0, "warnings": 0, "red": 0, "timeouts": 0} for s in ("REC", "VIS")}
    timeline = []  # [minute décimale, score_rec, score_vis] à chaque but
    period_starts = []
    clock = None
    in_flow = False
    for i, ln in enumerate(lines):
        if ln.startswith("Déroulé du match"):
            in_flow = True
            continue
        if not in_flow:
            continue
        if ln.startswith("PERIODE"):
            period_starts.append(len(timeline))
            continue
        cm = CLOCK.match(ln)
        if cm:
            clock = (int(cm.group(1) or 0) * 60 + int(cm.group(2)) + int(cm.group(3)) / 60, int(cm.group(4)), int(cm.group(5)))
            continue
        if clock is None or not ln:
            continue
        action = ln
        side = None
        if action.startswith("Temps mort"):
            side = "REC" if "Recevant" in action else "VIS" if "Visiteur" in action else None
            if side:
                stats[side]["timeouts"] += 1
            continue
        # l'action est suivie du nom du joueur : on retrouve son équipe
        for name, s in players.items():
            if action.endswith(name):
                side = s
                action = action[: -len(name)].strip()
                break
        if side is None:
            continue
        st = stats[side]
        if action == "But":
            st["goals"] += 1
            timeline.append([round(clock[0], 2), clock[1], clock[2]])
        elif action == "But 7m":
            st["goals"] += 1
            st["goals_7m"] += 1
            timeline.append([round(clock[0], 2), clock[1], clock[2]])
        elif action == "Tir":
            st["missed"] += 1
        elif action == "Tir 7m":
            st["missed"] += 1
            st["missed_7m"] += 1
        elif action == "Arrêt":
            st["saves"] += 1
        elif action == "2MN":
            st["two_min"] += 1
        elif action == "Avertissement":
            st["warnings"] += 1
        elif action.startswith("Disqualification") or action == "Carton rouge":
            st["red"] += 1
    if not timeline:
        raise ValueError("déroulé du match introuvable dans la feuille")
    return {"stats": stats, "timeline": timeline}


def for_team(parsed, smuc_home):
    """Remet les données du point de vue du SMUC (us / them)."""
    us, them = ("REC", "VIS") if smuc_home else ("VIS", "REC")
    tl = [[t, (a if smuc_home else b), (b if smuc_home else a)] for t, a, b in parsed["timeline"]]
    return {"us": parsed["stats"][us], "them": parsed["stats"][them], "timeline": tl}


if __name__ == "__main__":
    import json
    import sys
    data = parse(download(sys.argv[1]))
    print(json.dumps(data, ensure_ascii=False)[:1500])
