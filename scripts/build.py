#!/usr/bin/env python3
"""Génère le site statique à partir de data/*.json.

Une page par équipe (même modèle pour toutes), une page d'accueil
« Ce week-end » qui regroupe le club, et un calendrier .ics par équipe
auquel on peut s'abonner (Google Agenda le relit tout seul).
"""
import html
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import recit  # noqa: E402

PARIS = ZoneInfo("Europe/Paris")

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TPL = ROOT / "templates"
SITE_URL = "https://smuc-handball.github.io/suivi-matchs/"

JOURS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]
JOURS_LONG = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]

e = html.escape


# ---------- formatage ----------
def dt(iso):
    return datetime.fromisoformat(iso) if iso else None


def heure(d):
    return f"{d.hour}h{d.minute:02d}" if d.minute else f"{d.hour}h"


def date_courte(d):
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"


def date_longue(d):
    return f"{JOURS_LONG[d.weekday()]} {d.day} {MOIS[d.month - 1]}"


SMALL = {"de", "du", "des", "et", "en"}
UPPER = {"smuc", "asptt", "aphb", "bvhc", "ccs", "hb", "hbc", "hc", "us", "as", "cs", "ac", "pauc"}
ACCENTS = {"universite": "université", "eyguieres": "eyguières", "chateauneuf": "châteauneuf",
           "cote": "côte", "fosseen": "fosséen", "senassais": "sénassais", "pre": "pré",
           "agglomeration": "agglomération", "departemental": "départemental",
           "infirmeries": "infirmeries", "selestat": "sélestat", "tretsois": "tretsois",
           "vedene": "vedène", "orgonnais": "orgonnais", "peyrollais": "peyrollais", "fare": "fare"}


def _cap(w):
    if "'" in w:  # l'arc -> L'Arc
        a, b = w.split("'", 1)
        return a[:1].upper() + a[1:] + "'" + _cap(b)
    return "-".join(p[:1].upper() + p[1:] for p in w.split("-"))


def nom(s):
    """FFHB écrit tout en majuscules sans accents : on remet une casse lisible."""
    words = []
    for i, w in enumerate((s or "").lower().split()):
        w = ACCENTS.get(w, w)
        if w in UPPER:
            words.append(w.upper())
        elif i and w in SMALL:
            words.append(w)
        else:
            words.append(_cap(w))
    return " ".join(words)


def cap1(s):
    return s[:1].upper() + s[1:]


def court(s):
    """Nom d'adversaire raccourci pour les listes."""
    n = nom(s)
    for cut in [" Handball Club", " Handball Agglomération", " Handball", " Club"]:
        n = n.replace(cut, "")
    for lead in ["Handball Club ", "Handball "]:
        if n.startswith(lead) and len(n) > len(lead) + 2:
            n = n[len(lead):]
    return n.strip() or nom(s)


def clean_street(st):
    import re
    return re.sub(r"\s+,", ",", nom(st)).strip(" ,")


def ts(iso):
    return int(dt(iso).timestamp()) if iso else None


def maps_url(v):
    if not v:
        return None
    q = f"{v['lat']},{v['lng']}" if v.get("lat") else f"{v['name']} {v['street']} {v['zip']} {v['city']}"
    return "https://www.google.com/maps/search/?api=1&query=" + q.replace(" ", "+")


# ---------- calendrier .ics ----------
def ics_escape(s):
    return s.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")


def ics(team, matches, venues):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SMUC Handball//suivi-matchs//FR",
             f"X-WR-CALNAME:SMUC {ics_escape(team['name'])}", "X-WR-TIMEZONE:Europe/Paris",
             "REFRESH-INTERVAL;VALUE=DURATION:PT12H"]
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for m in matches:
        d = dt(m["date"])
        if not d:
            continue
        start = d.astimezone(timezone.utc)
        end = start + timedelta(hours=1, minutes=30)
        v = venues.get(m["venue"] or "")
        loc = f"{v['name']}, {v['street']}, {v['zip']} {v['city']}" if v else ""
        title = f"SMUC {team['short']} {'vs' if m['home'] else '@'} {court(m['opponent'])}"
        if m["result"]:
            title += f" ({m['score_us']}-{m['score_them']})"
        lines += ["BEGIN:VEVENT", f"UID:smuc-{m['id']}@suivi-matchs", f"DTSTAMP:{now}",
                  f"DTSTART:{start:%Y%m%dT%H%M%SZ}", f"DTEND:{end:%Y%m%dT%H%M%SZ}",
                  f"SUMMARY:{ics_escape(title)}", f"LOCATION:{ics_escape(loc)}",
                  f"URL:{m['url']}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


# ---------- composants HTML ----------
def crest(url, alt, cls="crest"):
    if url:
        return f'<img class="{cls}" src="{e(url)}" alt="" loading="lazy" width="40" height="40">'
    initials = "".join(w[0] for w in court(alt).split()[:2]).upper()
    return f'<span class="{cls} crest-fallback" aria-hidden="true">{e(initials)}</span>'


def form_dots(matches):
    played = [m for m in matches if m["result"] and m["main"]][-5:]
    if not played:
        return ""
    labels = {"V": "victoire", "N": "nul", "D": "défaite"}
    dots = "".join(f'<i class="dot dot-{m["result"]}" title="{labels[m["result"]]} contre {e(court(m["opponent"]))}"></i>'
                   for m in played)
    return f'<span class="form" aria-label="5 derniers matchs">{dots}</span>'


def next_card(m, venues, team):
    d = dt(m["date"])
    v = venues.get(m["venue"] or "")
    where = "Domicile" if m["home"] else "Extérieur"
    venue_html = ""
    if v:
        venue_html = (f'<p class="venue"><strong>{e(nom(v["name"]))}</strong><br>'
                      f'{e(clean_street(v["street"]))}, {e(v["zip"] or "")} {e(nom(v["city"] or ""))}</p>')
    actions = []
    if v:
        actions.append(f'<a class="btn" href="{e(maps_url(v))}" target="_blank" rel="noopener">Itinéraire</a>')
    actions.append(f'<a class="btn btn-ghost" href="ics/{e(m["id"])}.ics">Agenda</a>')
    actions.append(f'<button class="btn btn-ghost" type="button" data-share="{e(share_text(m, v, team))}">Partager</button>')
    return f"""
<section class="next" aria-labelledby="next-title" data-ts="{ts(m['date'])}">
  <h2 id="next-title" class="next-kicker">Prochain match <span class="countdown" data-countdown="{ts(m['date'])}"></span></h2>
  <p class="next-when"><span class="next-day">{e(cap1(date_longue(d)))}</span> <span class="next-hour">{heure(d)}</span></p>
  <div class="next-teams">
    <div class="side"><img class="crest" src="../logo.jpg" alt="" width="56" height="56"><span>SMUC</span></div>
    <span class="vs">{'reçoit' if m['home'] else 'chez'}</span>
    <div class="side">{crest(m['opponent_logo'], m['opponent'])}<span>{e(court(m['opponent']))}</span></div>
  </div>
  <p class="where where-{'home' if m['home'] else 'away'}">{where}</p>
  {venue_html}
  <div class="actions">{''.join(actions)}</div>
</section>"""


def share_text(m, v, team):
    d = dt(m["date"])
    lines = [f"🤾 SMUC {team['name']}",
             f"{cap1(date_longue(d))} {heure(d)}, {'contre' if m['home'] else 'chez'} {court(m['opponent'])}"]
    if v:
        lines.append(f"📍 {nom(v['name'])}, {clean_street(v['street'])}, {v['zip'] or ''} {nom(v['city'] or '')}".strip())
    lines.append(f"{SITE_URL}{team['slug']}/")
    return "\n".join(lines)


def sheet_of(m):
    f = DATA / "matchs" / f"{m['id']}.json"
    if m.get("result") and f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return None


def pct(a, b):
    return f"{round(100 * a / b)} %" if b else "—"


def stat_rows(sh):
    u, t = sh["us"], sh["them"]
    rows = [
        ("Tirs", u["goals"] + u["missed"], t["goals"] + t["missed"]),
        ("Efficacité au tir", pct(u["goals"], u["goals"] + u["missed"]), pct(t["goals"], t["goals"] + t["missed"])),
        ("Arrêts du gardien", u["saves"], t["saves"]),
        ("Jets de 7 m réussis", f'{u["goals_7m"]}/{u["goals_7m"] + u["missed_7m"]}', f'{t["goals_7m"]}/{t["goals_7m"] + t["missed_7m"]}'),
        ("Exclusions 2 min", u["two_min"], t["two_min"]),
        ("Avertissements", u["warnings"], t["warnings"]),
        ("Temps morts", u["timeouts"], t["timeouts"]),
    ]
    return "".join(f'<tr><td class="n">{a}</td><th scope="row">{lbl}</th><td class="n">{b}</td></tr>' for lbl, a, b in rows)


def build_match_pages(team, venues, meta, out):
    """Une page par match joué (récit, fil du score, stats d'équipe) + l'archive."""
    root = out / team["slug"] / "matchs"
    shutil.rmtree(root, ignore_errors=True)
    done = []
    for m in team["matches"]:
        sh = sheet_of(m)
        if not sh:
            continue
        d = dt(m["date"])
        opp = court(m["opponent"])
        st = recit.story(sh, m, opp)
        story_html = "".join(f'<h3>{h}</h3><ul class="story">' + "".join(f"<li>{x}</li>" for x in lines) + "</ul>"
                             for h, lines in st.items() if lines)
        replay = ""
        if team.get("twitch") and d:
            until = d + timedelta(days=7)
            if datetime.now(timezone.utc) < until:
                replay = (f'<p class="replay"><a class="btn btn-ghost" href="https://www.twitch.tv/{e(team["twitch"])}/videos" '
                          f'target="_blank" rel="noopener">Revoir le match sur Twitch</a>'
                          f'<span>Replay disponible jusqu\'au {e(date_longue(until))}, si le match a été diffusé.</span></p>')
        ht = f'<p class="last-meta">Mi-temps {m["ht_us"]}-{m["ht_them"]}</p>' if m.get("ht_us") is not None else ""
        body = f"""
<header class="top"><a class="back" href="../../">{e(team['name'])}</a></header>
<main>
  <p class="kicker">{e(cap1(date_longue(d)))}, {'à domicile' if m['home'] else 'à l\'extérieur'}</p>
  <div class="last-score last-{m['result']} match-score">
    <div class="last-side"><span class="last-name">SMUC</span><b>{m['score_us']}</b></div>
    <span class="last-sep">–</span>
    <div class="last-side"><b>{m['score_them']}</b><span class="last-name">{e(opp)}</span></div>
  </div>
  {ht}
  <section class="block"><h2>Le fil du score</h2>{recit.score_svg(sh, m)}</section>
  <section class="block"><h2>Le récit</h2>{story_html}</section>
  <section class="block"><h2>Les chiffres</h2>
    <table class="table vs"><thead><tr><th class="n">SMUC</th><th></th><th class="n">{e(opp)}</th></tr></thead><tbody>{stat_rows(sh)}</tbody></table>
  </section>
  {replay}
  <p class="note auto">Récit et chiffres générés automatiquement à partir de la feuille de match officielle. <a href="{e(m['url'])}" target="_blank" rel="noopener">Fiche FFHandball</a>.</p>
</main>"""
        pd = root / m["id"]
        pd.mkdir(parents=True, exist_ok=True)
        (pd / "index.html").write_text(page(f"SMUC {team['name']} {m['score_us']}-{m['score_them']} {opp}", body, 3,
                                            f"Récit du match SMUC {team['name']} contre {opp}"), encoding="utf-8")
        done.append(m)
    if not done:
        return set()
    items = "".join(
        f'<li><a href="{m["id"]}/"><span class="m-when">{e(cap1(date_courte(dt(m["date"]))))}</span>'
        f'<span class="arc-opp">{"contre" if m["home"] else "chez"} {e(court(m["opponent"]))}</span>'
        f'<span class="score score-{m["result"]} score-inline"><b>{m["score_us"]}</b><span>{m["score_them"]}</span></span></a></li>'
        for m in reversed(done))
    body = f"""
<header class="top"><a class="back" href="../">{e(team['name'])}</a></header>
<main><h1 class="team-title">Tous les récits</h1><ul class="archive">{items}</ul>
<p class="note auto">Récits générés automatiquement à partir des feuilles de match officielles.</p></main>"""
    (root / "index.html").write_text(page(f"SMUC {team['name']} : tous les récits", body, 2,
                                          f"Récits des matchs SMUC {team['name']}"), encoding="utf-8")
    return {m["id"] for m in done}


def fav_button(slug, name):
    return (f'<button class="fav-btn" type="button" data-fav="{slug}" aria-pressed="false" '
            f'aria-label="Mon équipe : {e(name)}" title="Mon équipe">'
            f'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7.5-4.6-9.6-9.3C.9 8.3 3 4.5 6.8 4.5c2.1 0 3.6 1.1 5.2 3 1.6-1.9 3.1-3 5.2-3 3.8 0 5.9 3.8 4.4 7.2C19.5 16.4 12 21 12 21z"/></svg></button>')


def half_time(m):
    if m.get("ht_us") is None or m.get("ht_them") is None:
        return ""
    return f'<span class="ht">mi-temps {m["ht_us"]}-{m["ht_them"]}</span>'


def last_card(m, team):
    d = dt(m["date"])
    verdict = {"V": "Victoire", "N": "Match nul", "D": "Défaite"}[m["result"]]
    share = {"team": f"SMUC {team['name']}", "us": m["score_us"], "them": m["score_them"],
             "opp": court(m["opponent"]), "home": m["home"], "date": cap1(date_longue(d)),
             "ht": f"{m['ht_us']}-{m['ht_them']}" if m.get("ht_us") is not None else "",
             "verdict": verdict, "url": f"{SITE_URL}{team['slug']}/"}
    return f"""
<section class="last" hidden data-ts="{ts(m['date'])}" aria-labelledby="last-title">
  <h2 id="last-title" class="last-kicker">Dernier match <span>{e(cap1(date_longue(d)))}</span></h2>
  <div class="last-score last-{m['result']}">
    <div class="last-side"><span class="last-name">SMUC</span><b>{m['score_us']}</b></div>
    <span class="last-sep">–</span>
    <div class="last-side"><b>{m['score_them']}</b><span class="last-name">{e(court(m['opponent']))}</span></div>
  </div>
  <p class="last-meta">{verdict} {'à domicile' if m['home'] else 'à l\'extérieur'}{(', mi-temps ' + str(m['ht_us']) + '-' + str(m['ht_them'])) if m.get('ht_us') is not None else ''}</p>
  {f'<a class="btn btn-ghost" href="matchs/{m["id"]}/">Lire le récit</a>' if sheet_of(m) else ''}
  <button class="btn" type="button" data-share-score="{e(json.dumps(share, ensure_ascii=False))}">Partager le score</button>
</section>"""


def neighbours(team):
    me = next((x for x in team["standings"] if x["me"]), None)
    rounds = team.get("rounds") or {}
    if not me or not rounds:
        return ""
    near = [x for x in team["standings"] if x["rank"] in (me["rank"] - 1, me["rank"] + 1)]
    if not near:
        return ""
    now = datetime.now(timezone.utc)

    def dist(item):
        ds = [abs((dt(r["date"]) - now).total_seconds()) for r in item[1] if r["date"]]
        return min(ds) if ds else 1e12
    num, games = min(rounds.items(), key=dist)
    rows = []
    for n in sorted(near, key=lambda x: x["rank"]):
        g = next((r for r in games if n["team"] in (r["home"], r["away"])), None)
        label = "Juste devant" if n["rank"] < me["rank"] else "Juste derrière"
        if not g:
            info = "Exempt cette journée"
        else:
            other = g["away"] if g["home"] == n["team"] else g["home"]
            if g["score_home"] is not None:
                sn, so = (g["score_home"], g["score_away"]) if g["home"] == n["team"] else (g["score_away"], g["score_home"])
                res = "V" if sn > so else "D" if sn < so else "N"
                word = {"V": "a battu", "D": "a perdu contre", "N": "a fait match nul contre"}[res]
                info = f"{word} {e(court(other))}, <b>{sn}-{so}</b>"
            else:
                d = dt(g["date"])
                info = f"{'reçoit' if g['home'] == n['team'] else 'va chez'} {e(court(other))}"
                if d:
                    info += f", {e(date_courte(d))} {heure(d)}"
        rows.append(f'<li><span class="nb-rank">{ordinal(n["rank"])}</span>'
                    f'<span class="nb-txt"><span class="nb-name">{e(court(n["team"]))} <i>{label}</i></span>'
                    f'<span class="nb-info">{info}</span></span></li>')
    return (f'<section class="block"><h2>La course au classement</h2>'
            f'<p class="note nb-note">Les équipes juste devant et juste derrière, journée {num}</p><ul class="nb">{"".join(rows)}</ul></section>')


def ordinal(n):
    return f"{n}<sup>{'er' if n == 1 else 'e'}</sup>"


def badges(team):
    """Toujours quelque chose de positif à dire sur l'équipe (3 max)."""
    main = [m for m in team["matches"] if m["main"] and m["result"]]
    st = [s for s in team["standings"] if s["played"]]
    me = next((s for s in st if s["me"]), None)
    out = []
    # série de victoires en cours
    streak = 0
    for m in reversed(main):
        if m["result"] != "V":
            break
        streak += 1
    if streak >= 2:
        out.append(f"{streak} victoires d'affilée")
    unbeaten = 0
    for m in reversed(main):
        if m["result"] == "D":
            break
        unbeaten += 1
    if unbeaten >= 3 and unbeaten > streak:
        out.append(f"Invaincus depuis {unbeaten} matchs")
    for home, label in ((True, "à domicile"), (False, "à l'extérieur")):
        ms = [m for m in main if m["home"] is home]
        if len(ms) >= 2 and all(m["result"] != "D" for m in ms):
            out.append(f"Invaincus {label}")
    if me and len(st) >= 4:
        att = sorted(st, key=lambda s: -(s["gf"] / s["played"]))
        dfn = sorted(st, key=lambda s: s["ga"] / s["played"])
        ra, rd = att.index(me) + 1, dfn.index(me) + 1
        if ra == 1:
            out.append("Meilleure attaque de la poule")
        elif ra <= 3:
            out.append(f"{ra}<sup>e</sup> attaque de la poule")
        if rd == 1:
            out.append("Meilleure défense de la poule")
        elif rd <= 3:
            out.append(f"{rd}<sup>e</sup> défense de la poule")
        if me["rank"] == 1:
            out.insert(0, "Leader de la poule")
        elif me["rank"] in (2, 3):
            out.append("Sur le podium")
    wins = [m for m in main if m["result"] == "V"]
    if wins:
        big = max(wins, key=lambda m: m["score_us"] - m["score_them"])
        out.append(f"Plus large victoire : +{big['score_us'] - big['score_them']} contre {e(court(big['opponent']))}")
    if not out and main:
        goals = sum(m["score_us"] for m in main)
        out.append(f"{goals} buts marqués cette saison")
    return out[:3]


def opp_rank(team, opponent):
    for s in team["standings"]:
        if s["team"] == opponent:
            return s
    return None


def match_row(m, venues, team=None):
    d = dt(m["date"])
    when = f"{date_courte(d)} <span class='h'>{heure(d)}</span>" if d else "Date à fixer"
    side = "Domicile" if m["home"] else "Extérieur"
    extra = ""
    if team and not m["result"]:
        o, me = opp_rank(team, m["opponent"]), next((x for x in team["standings"] if x["me"]), None)
        if o and o["rank"]:
            extra = f", {ordinal(o['rank'])} au classement"
            if me and me["rank"] and abs(o["rank"] - me["rank"]) == 1:
                extra += ' <b class="key">match clé</b>'
    if m["result"]:
        score = (f'<span class="score-wrap"><a class="score score-{m["result"]}" href="{e(m["url"])}" target="_blank" rel="noopener" '
                 f'aria-label="Score {m["score_us"]} à {m["score_them"]}">'
                 f'<b>{m["score_us"]}</b><span>{m["score_them"]}</span></a>{half_time(m)}</span>')
    else:
        score = '<span class="score-tbd"></span>'
    if team and m.get("result") and (DATA / "matchs" / f"{m['id']}.json").exists():
        extra += f', <a class="recit" href="matchs/{m["id"]}/">le récit</a>'
    return (f'<li class="match" data-ts="{ts(m["date"]) or ""}">'
            f'<span class="m-when">{when}</span>'
            f'<span class="m-opp">{crest(m["opponent_logo"], m["opponent"], "crest crest-sm")}'
            f'<span class="m-txt"><span class="m-name">{e(court(m["opponent"]))}</span><span class="m-side">{side}{extra}</span></span></span>'
            f'{score}</li>')


def standings_table(team):
    rows = []
    for s in team["standings"]:
        rows.append(f'<tr class="{"me" if s["me"] else ""}"><td class="r">{s["rank"]}</td>'
                    f'<td class="t">{crest(s["logo"], s["team"], "crest crest-xs")}{e(court(s["team"]))}</td>'
                    f'<td class="n pts">{s["pts"]}</td><td class="n">{s["played"]}</td>'
                    f'<td class="n hide-xs">{s["w"]}-{s["d"]}-{s["l"]}</td>'
                    f'<td class="n">{s["diff"]:+d}</td></tr>')
    return ('<table class="table"><thead><tr><th class="r" scope="col"><span class="sr">Rang</span></th>'
            '<th scope="col">Équipe</th><th class="n" scope="col">Pts</th><th class="n" scope="col">J</th>'
            '<th class="n hide-xs" scope="col">V-N-D</th><th class="n" scope="col">Diff</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def page(title, body, depth, desc, extra_head="", team=""):
    pre = "../" * depth
    tpl = (TPL / "base.html").read_text(encoding="utf-8")
    return (tpl.replace("{{TITLE}}", e(title)).replace("{{DESC}}", e(desc))
            .replace("{{PRE}}", pre).replace("{{HEAD}}", extra_head).replace("{{BODY}}", body)
            .replace("{{TEAM}}", e(team)))


def updated_line(meta):
    iso = meta.get("last_success") or meta.get("last_run")
    if not iso:
        return ""
    d = dt(iso).astimezone(PARIS)
    return f"Mis à jour le {d.day} {MOIS[d.month - 1]} à {heure(d)}"


# ---------- pages ----------
def build_team(team, teams, venues, meta, out):
    now_iso = datetime.now(timezone.utc).isoformat()
    main = [m for m in team["matches"] if m["main"]]
    qualifs = [m for m in team["matches"] if not m["main"]]
    upcoming = [m for m in main if not m["result"] and m["date"] and m["date"] > now_iso[:16]]
    unscheduled = [m for m in main if not m["date"]]
    played = [m for m in main if m["result"]]
    me = next((s for s in team["standings"] if s["me"]), None)

    hero = next_card(upcoming[0], venues, team) if upcoming else (
        '<section class="next next-empty"><h2 class="next-kicker">Prochain match</h2>'
        '<p class="next-when">Pas de match programmé pour l\'instant.</p></section>')
    # Les matchs suivants servent de relais si le prochain est passé entre deux mises à jour
    relay = "".join(f"<template data-next>{next_card(m, venues, team)}</template>" for m in upcoming[1:4])

    last_html = last_card(played[-1], team) if played else ""
    summary = ""
    if me:
        summary = f"""
<section class="summary" aria-label="Bilan">
  <p class="rank"><b>{me['rank']}<sup>{'er' if me['rank'] == 1 else 'e'}</sup></b><span>sur {len(team['standings'])}</span></p>
  <dl class="stats">
    <div><dt>Points</dt><dd>{me['pts']}</dd></div>
    <div><dt>V-N-D</dt><dd>{me['w']}-{me['d']}-{me['l']}</dd></div>
    <div><dt>Diff.</dt><dd>{me['diff']:+d}</dd></div>
  </dl>
  {('<p class="badges">' + ''.join(f'<span class="badge"><span>{b}</span></span>' for b in badges(team)) + '</p>') if badges(team) else ''}
</section>"""

    def block(title, items, open_=True, cls=""):
        if not items:
            return ""
        li = "".join(match_row(m, venues, team) for m in items)
        return (f'<section class="block {cls}"><h2>{title}</h2><ol class="matches">{li}</ol></section>')

    qual_html = ""
    if qualifs:
        li = "".join(match_row(m, venues) for m in qualifs)
        qual_html = (f'<details class="block quals"><summary>Brassage '
                     f'<span>{len(qualifs)} matchs de début de saison</span></summary><ol class="matches">{li}</ol></details>')

    live = ""
    if team.get("twitch"):
        windows = [[ts(m["date"]) - 1800, ts(m["date"]) + 3 * 3600] for m in main if m["date"]]
        live = (f'<a class="live" hidden href="https://www.twitch.tv/{e(team["twitch"])}" target="_blank" rel="noopener" '
                f'data-twitch="{e(team["twitch"])}" data-windows="{e(json.dumps(windows))}">'
                f'<span class="live-dot" aria-hidden="true"></span>Match en direct sur Twitch</a>')

    body = f"""
{live}
<header class="top">
  <a class="back" href="../?choisir">Équipes</a>
  {fav_button(team['slug'], team['name'])}
</header>
<main>
  <h1 class="team-title">{e(team['name'])}</h1>
  {last_html}
  {hero}{relay}
  {summary}
  {neighbours(team)}
  {block('À venir', upcoming[1:] + unscheduled)}
  {block('Résultats', list(reversed(played)))}
  {'<p class="arc-link"><a href="matchs/">Tous les récits de la saison</a></p>' if any(sheet_of(m) for m in played) else ''}
  <section class="block"><h2>Classement</h2>{standings_table(team)}
    <p class="note">{e(nom(team['phase']))}, {e(nom(team['poule']).lower())}</p></section>
  {qual_html}
  <section class="block subscribe">
    <h2>Tous les matchs dans ton agenda</h2>
    <p>Abonne-toi au calendrier de l'équipe : les horaires se mettent à jour tout seuls.</p>
    <div class="sub-actions">
      <a class="btn btn-ghost" href="calendrier.ics">Télécharger le calendrier</a>
      <button class="btn btn-ghost" type="button" data-copy="{SITE_URL}{team['slug']}/calendrier.ics">Copier le lien d'abonnement</button>
    </div>
  </section>
</main>
<footer class="foot"><p>{updated_line(meta)}. Source : <a href="{e(team['poule_url'])}" target="_blank" rel="noopener">FFHandball</a>.</p></footer>"""
    d = out / team["slug"]
    (d / "ics").mkdir(parents=True, exist_ok=True)
    nxt = upcoming[0] if upcoming else None
    desc = f"SMUC Handball {team['name']} : calendrier, résultats et classement."
    if nxt:
        desc = f"Prochain match : {date_longue(dt(nxt['date']))} {heure(dt(nxt['date']))} contre {court(nxt['opponent'])}. " + desc
    (d / "index.html").write_text(page(f"SMUC {team['name']}", body, 1, desc, team=team["slug"]), encoding="utf-8")
    (d / "calendrier.ics").write_text(ics(team, team["matches"], venues), encoding="utf-8")
    for m in team["matches"]:
        if m["date"] and not m["result"]:
            (d / "ics" / f"{m['id']}.ics").write_text(ics(team, [m], venues), encoding="utf-8")


def build_hub(teams_data, venues, meta, out):
    now = datetime.now(timezone.utc)
    cards = []
    for t in teams_data:
        nxt = next((m for m in t["matches"] if m["main"] and not m["result"] and m["date"]
                    and dt(m["date"]) > now), None)
        line = ""
        if nxt:
            d = dt(nxt["date"])
            line = (f'<span class="pick-next">Prochain match : {e(date_courte(d))} {heure(d)}, '
                    f'{"contre" if nxt["home"] else "chez"} {e(court(nxt["opponent"]))}</span>')
        cards.append(f'<li class="pick-row"><a class="pick" href="{t["slug"]}/" data-pick="{t["slug"]}">'
                     f'<span class="pick-name">{e(t["name"])}</span>{line}</a>{fav_button(t["slug"], t["name"])}</li>')
    body = f"""
<header class="hub-head">
  <img src="logo.jpg" alt="" width="88" height="88">
  <div><h1>SMUC Handball</h1><p>Choisis ton équipe. Touche le cœur pour qu'elle s'ouvre directement à chaque visite.</p></div>
</header>
<main>
  <ul class="picks">{''.join(cards)}</ul>
</main>
<footer class="foot"><p>{updated_line(meta)}. Source : FFHandball.</p></footer>"""
    (out / "index.html").write_text(
        page("SMUC Handball, équipes jeunes", body, 0, "Prochains matchs, résultats et classements des équipes jeunes du SMUC Handball."),
        encoding="utf-8")


def team_stats(t):
    main = [m for m in t["matches"] if m["main"] and m["result"]]
    me = next((x for x in t["standings"] if x["me"]), None)
    st = [x for x in t["standings"] if x["played"]]

    def rec(ms):
        return f'{sum(m["result"] == "V" for m in ms)}-{sum(m["result"] == "N" for m in ms)}-{sum(m["result"] == "D" for m in ms)}'
    ra = rd = None
    if me and me["played"]:
        ra = sorted(st, key=lambda x: -(x["gf"] / x["played"])).index(me) + 1
        rd = sorted(st, key=lambda x: x["ga"] / x["played"]).index(me) + 1
    halves = [m for m in main if m.get("ht_us") is not None]
    h1 = h2 = "—"
    if halves:
        n = len(halves)
        f1 = sum(m["ht_us"] for m in halves) / n
        a1 = sum(m["ht_them"] for m in halves) / n
        f2 = sum(m["score_us"] - m["ht_us"] for m in halves) / n
        a2 = sum(m["score_them"] - m["ht_them"] for m in halves) / n
        h1, h2 = f"{f1:.1f} / {a1:.1f}", f"{f2:.1f} / {a2:.1f}"
    sheets = [x for x in (sheet_of(m) for m in main) if x]
    eff = sav = exc = "—"
    if sheets:
        g = sum(x["us"]["goals"] for x in sheets); tr = g + sum(x["us"]["missed"] for x in sheets)
        sv = sum(x["us"]["saves"] for x in sheets); ga = sum(x["them"]["goals"] for x in sheets)
        eff, sav = pct(g, tr), pct(sv, sv + ga)
        exc = f'{sum(x["us"]["two_min"] for x in sheets) / len(sheets):.1f}'
    return {"me": me, "n": len(st), "ra": ra, "rd": rd, "eff": eff, "sav": sav, "exc": exc,
            "home": rec([m for m in main if m["home"]]), "away": rec([m for m in main if not m["home"]]),
            "h1": h1, "h2": h2}


def build_coach(all_data, venues, meta, out):
    now = datetime.now(timezone.utc)
    rows_up, rows_res = [], []
    allm = []
    for t in all_data:
        for m in t["matches"]:
            if m["main"] and m["date"]:
                allm.append((dt(m["date"]), t, m))
    allm.sort(key=lambda x: x[0])
    for d, t, m in allm:
        v = venues.get(m["venue"] or "")
        place = "Domicile" if m["home"] else ("Ext., " + nom(v["city"]) if v else "Extérieur")
        if not m["result"] and now - timedelta(hours=2) <= d <= now + timedelta(days=35):
            rows_up.append(f'<tr><td class="c-d">{e(cap1(date_courte(d)))}<b>{heure(d)}</b></td>'
                           f'<td><span class="c-t">{e(t["short"])}</span> {"contre" if m["home"] else "chez"} {e(court(m["opponent"]))}'
                           f'<span class="c-p">{e(place)}</span></td></tr>')
        if m["result"] and now - timedelta(days=21) <= d <= now:
            ht = f'<span class="c-p">mi-temps {m["ht_us"]}-{m["ht_them"]}</span>' if m.get("ht_us") is not None else ""
            rows_res.insert(0, f'<tr><td class="c-d">{e(cap1(date_courte(d)))}</td>'
                               f'<td><span class="c-t">{e(t["short"])}</span> {"contre" if m["home"] else "chez"} {e(court(m["opponent"]))}</td>'
                               f'<td class="c-s"><span class="score score-{m["result"]} score-inline"><b>{m["score_us"]}</b><span>{m["score_them"]}</span></span>{ht}</td></tr>')
    dash = []
    for t in all_data:
        k = team_stats(t)
        me = k["me"]
        if not me:
            continue
        dash.append(f'<tr><td class="c-t">{e(t["short"])}</td><td class="n">{me["rank"]}/{k["n"]}</td><td class="n">{me["pts"]}</td>'
                    f'<td class="n">{me["w"]}-{me["d"]}-{me["l"]}</td><td class="n">{me["diff"]:+d}</td>'
                    f'<td class="n">{k["ra"] or "—"}</td><td class="n">{k["rd"] or "—"}</td>'
                    f'<td class="n">{k["home"]}</td><td class="n">{k["away"]}</td>'
                    f'<td class="n">{k["h1"]}</td><td class="n">{k["h2"]}</td>'
                    f'<td class="n">{k["eff"]}</td><td class="n">{k["sav"]}</td><td class="n">{k["exc"]}</td></tr>')
    empty = '<tr><td colspan="3" class="c-p">Aucun match</td></tr>'
    body = f"""
<header class="hub-head">
  <img src="../logo.jpg" alt="" width="64" height="64">
  <div><h1>Espace coachs</h1><p>Tous les matchs du club, jeunes et seniors. Page non référencée : ne la partage qu'aux coachs.</p></div>
</header>
<main class="coach">
  <section class="block"><h2>À venir (5 semaines)</h2>
    <div class="scroll"><table class="table ctable"><tbody>{''.join(rows_up) or empty}</tbody></table></div></section>
  <section class="block"><h2>Résultats (3 dernières semaines)</h2>
    <div class="scroll"><table class="table ctable"><tbody>{''.join(rows_res) or empty}</tbody></table></div></section>
  <section class="block"><h2>Tableau de bord</h2>
    <div class="scroll"><table class="table dash">
      <thead><tr><th>Équipe</th><th class="n">Rang</th><th class="n">Pts</th><th class="n">V-N-D</th><th class="n">Diff</th>
      <th class="n">Rang att.</th><th class="n">Rang déf.</th><th class="n">Dom.</th><th class="n">Ext.</th>
      <th class="n">1re mi-t.</th><th class="n">2e mi-t.</th>
      <th class="n">Eff. tir</th><th class="n">Arrêts</th><th class="n">2 min/m.</th></tr></thead>
      <tbody>{''.join(dash)}</tbody></table></div>
    <p class="note">Rang att. / déf. : buts marqués / encaissés par match, classés dans la poule. Mi-temps : buts marqués / encaissés en moyenne par période. Eff. tir : buts / tirs. Arrêts : part des tirs cadrés adverses arrêtés. 2 min/m. : exclusions par match. Source des trois dernières colonnes : feuilles de match officielles.</p>
  </section>
</main>
<footer class="foot"><p>{updated_line(meta)}. Source : FFHandball.</p></footer>"""
    out.mkdir(parents=True, exist_ok=True)
    html_page = page("SMUC Handball, espace coachs", body, 1, "Espace coachs SMUC Handball",
                     extra_head='<meta name="robots" content="noindex, nofollow">')
    (out / "index.html").write_text(html_page, encoding="utf-8")


def main():
    cfg = json.loads((ROOT / "config" / "teams.json").read_text(encoding="utf-8"))
    venues = json.loads((DATA / "venues.json").read_text(encoding="utf-8"))
    meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
    all_teams = cfg["teams"]
    teams = [t for t in all_teams if not t.get("coach_only")]
    all_data = []
    for t in all_teams:
        p = DATA / f"{t['slug']}.json"
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            d["coach_only"] = bool(t.get("coach_only"))
            all_data.append(d)
    teams_data = []
    for t in teams:
        p = DATA / f"{t['slug']}.json"
        if p.exists():
            teams_data.append(json.loads(p.read_text(encoding="utf-8")))
    out = ROOT
    cfg_by_slug = {t["slug"]: t for t in teams}
    for td in teams_data:
        td["twitch"] = cfg_by_slug.get(td["slug"], {}).get("twitch")
        shutil.rmtree(out / td["slug"] / "ics", ignore_errors=True)
        build_match_pages(td, venues, meta, out)
        build_team(td, teams, venues, meta, out)
    build_hub(teams_data, venues, meta, out)
    if cfg.get("coach_page"):
        build_coach(all_data, venues, meta, out / cfg["coach_page"])
    # Les équipes réservées aux coachs n'ont pas de page publique
    for t in all_teams:
        if t.get("coach_only"):
            shutil.rmtree(out / t["slug"], ignore_errors=True)
    print(f"Site généré : {len(teams_data)} équipes publiques, {len(all_data)} équipes sur la page coachs")


if __name__ == "__main__":
    main()
