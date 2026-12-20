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


def next_card(m, venues):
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
    actions.append(f'<a class="btn btn-ghost" href="ics/{e(m["id"])}.ics">Ajouter à l\'agenda</a>')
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


def match_row(m, venues):
    d = dt(m["date"])
    when = f"{date_courte(d)} <span class='h'>{heure(d)}</span>" if d else "Date à fixer"
    side = "Domicile" if m["home"] else "Extérieur"
    if m["result"]:
        score = (f'<a class="score score-{m["result"]}" href="{e(m["url"])}" target="_blank" rel="noopener" '
                 f'aria-label="Score {m["score_us"]} à {m["score_them"]}">'
                 f'<b>{m["score_us"]}</b><span>{m["score_them"]}</span></a>')
    else:
        score = '<span class="score-tbd"></span>'
    return (f'<li class="match" data-ts="{ts(m["date"]) or ""}">'
            f'<span class="m-when">{when}</span>'
            f'<span class="m-opp">{crest(m["opponent_logo"], m["opponent"], "crest crest-sm")}'
            f'<span class="m-txt"><span class="m-name">{e(court(m["opponent"]))}</span><span class="m-side">{side}</span></span></span>'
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


def team_nav(teams, current):
    items = []
    for t in teams:
        cur = ' aria-current="page"' if t["slug"] == current else ""
        items.append(f'<a href="../{t["slug"]}/"{cur} data-slug="{t["slug"]}">{e(t["short"])}</a>')
    return '<nav class="tabs" aria-label="Équipes">' + "".join(items) + "</nav>"


def page(title, body, depth, desc, extra_head=""):
    pre = "../" * depth
    tpl = (TPL / "base.html").read_text(encoding="utf-8")
    return (tpl.replace("{{TITLE}}", e(title)).replace("{{DESC}}", e(desc))
            .replace("{{PRE}}", pre).replace("{{HEAD}}", extra_head).replace("{{BODY}}", body))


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

    hero = next_card(upcoming[0], venues) if upcoming else (
        '<section class="next next-empty"><h2 class="next-kicker">Prochain match</h2>'
        '<p class="next-when">Pas de match programmé pour l\'instant.</p></section>')
    # Les matchs suivants servent de relais si le prochain est passé entre deux mises à jour
    relay = "".join(f"<template data-next>{next_card(m, venues)}</template>" for m in upcoming[1:4])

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
  {form_dots(team['matches'])}
</section>"""

    def block(title, items, open_=True, cls=""):
        if not items:
            return ""
        li = "".join(match_row(m, venues) for m in items)
        return (f'<section class="block {cls}"><h2>{title}</h2><ol class="matches">{li}</ol></section>')

    qual_html = ""
    if qualifs:
        li = "".join(match_row(m, venues) for m in qualifs)
        qual_html = (f'<details class="block quals"><summary>Brassage '
                     f'<span>{len(qualifs)} matchs de début de saison</span></summary><ol class="matches">{li}</ol></details>')

    body = f"""
<header class="top">
  <a class="brand" href="../"><img src="../logo.jpg" alt="SMUC Handball" width="44" height="44"><span>Tous les matchs</span></a>
  <button class="fav" type="button" data-fav="{team['slug']}" aria-pressed="false">Mon équipe</button>
</header>
{team_nav(teams, team['slug'])}
<main>
  <h1 class="team-title">{e(team['name'])}</h1>
  {hero}{relay}
  {summary}
  {block('À venir', upcoming[1:] + unscheduled)}
  {block('Résultats', list(reversed(played)))}
  <section class="block"><h2>Classement</h2>{standings_table(team)}
    <p class="note">{e(nom(team['phase']))}, {e(nom(team['poule']).lower())}</p></section>
  {qual_html}
  <section class="block subscribe">
    <h2>Tous les matchs dans ton agenda</h2>
    <p>Abonne-toi au calendrier de l'équipe : les horaires se mettent à jour tout seuls.</p>
    <a class="btn btn-ghost" href="calendrier.ics">Télécharger le calendrier</a>
    <button class="btn btn-ghost" type="button" data-copy="{SITE_URL}{team['slug']}/calendrier.ics">Copier le lien d'abonnement</button>
  </section>
</main>
<footer class="foot"><p>{updated_line(meta)}. Source : <a href="{e(team['poule_url'])}" target="_blank" rel="noopener">FFHandball</a>.</p></footer>"""
    d = out / team["slug"]
    (d / "ics").mkdir(parents=True, exist_ok=True)
    nxt = upcoming[0] if upcoming else None
    desc = f"SMUC Handball {team['name']} : calendrier, résultats et classement."
    if nxt:
        desc = f"Prochain match : {date_longue(dt(nxt['date']))} {heure(dt(nxt['date']))} contre {court(nxt['opponent'])}. " + desc
    (d / "index.html").write_text(page(f"SMUC {team['name']}", body, 1, desc), encoding="utf-8")
    (d / "calendrier.ics").write_text(ics(team, team["matches"], venues), encoding="utf-8")
    for m in team["matches"]:
        if m["date"] and not m["result"]:
            (d / "ics" / f"{m['id']}.ics").write_text(ics(team, [m], venues), encoding="utf-8")


def build_hub(teams_data, venues, meta, out):
    now = datetime.now(timezone.utc)
    rows = []
    for t in teams_data:
        nxt = next((m for m in t["matches"] if m["main"] and not m["result"] and m["date"]
                    and dt(m["date"]) > now), None)
        last = next((m for m in reversed(t["matches"]) if m["main"] and m["result"]), None)
        rows.append((t, nxt, last))
    rows.sort(key=lambda r: r[1]["date"] if r[1] else "9999")

    cards = []
    for t, nxt, last in rows:
        me = next((s for s in t["standings"] if s["me"]), None)
        rank = f'<span class="h-rank">{me["rank"]}<sup>{"er" if me["rank"] == 1 else "e"}</sup>/{len(t["standings"])}</span>' if me else ""
        if nxt:
            d = dt(nxt["date"])
            v = venues.get(nxt["venue"] or "")
            place = f"<span class='h-place'>{'à ' + e(nom(v['city'])) if v and not nxt['home'] else 'à domicile' if nxt['home'] else ''}</span>"
            nx = (f'<p class="h-next" data-ts="{ts(nxt["date"])}"><span class="h-date">{e(cap1(date_courte(d)))} <b>{heure(d)}</b></span>'
                  f'<span class="h-opp">{"contre" if nxt["home"] else "chez"} {e(court(nxt["opponent"]))}</span>{place}</p>')
        else:
            nx = '<p class="h-next"><span class="h-date">Pas de match programmé</span></p>'
        ls = ""
        if last:
            ls = (f'<p class="h-last">Dernier : <span class="score score-{last["result"]} score-inline">'
                  f'<b>{last["score_us"]}</b><span>{last["score_them"]}</span></span> '
                  f'{"contre" if last["home"] else "chez"} {e(court(last["opponent"]))}</p>')
        cards.append(f'<li class="h-card" data-slug="{t["slug"]}"><a href="{t["slug"]}/">'
                     f'<span class="h-head"><span class="h-team">{e(t["name"])}</span>{rank}</span>{nx}{ls}</a></li>')

    body = f"""
<header class="hub-head">
  <img src="logo.jpg" alt="" width="88" height="88">
  <div><h1>SMUC Handball</h1><p>Les matchs des équipes jeunes, du prochain au plus lointain.</p></div>
</header>
<main>
  <ol class="hub">{''.join(cards)}</ol>
</main>
<footer class="foot"><p>{updated_line(meta)}. Source : FFHandball.</p></footer>"""
    (out / "index.html").write_text(
        page("SMUC Handball, équipes jeunes", body, 0, "Prochains matchs, résultats et classements des équipes jeunes du SMUC Handball."),
        encoding="utf-8")


def main():
    cfg = json.loads((ROOT / "config" / "teams.json").read_text(encoding="utf-8"))
    venues = json.loads((DATA / "venues.json").read_text(encoding="utf-8"))
    meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
    teams = cfg["teams"]
    teams_data = []
    for t in teams:
        p = DATA / f"{t['slug']}.json"
        if p.exists():
            teams_data.append(json.loads(p.read_text(encoding="utf-8")))
    out = ROOT
    for td in teams_data:
        shutil.rmtree(out / td["slug"] / "ics", ignore_errors=True)
        build_team(td, teams, venues, meta, out)
    build_hub(teams_data, venues, meta, out)
    print(f"Site généré : {len(teams_data)} équipes")


if __name__ == "__main__":
    main()
