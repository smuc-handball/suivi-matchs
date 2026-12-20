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


ICONS = {
    "route": '<path d="M12 21s-6-5.4-6-11a6 6 0 1 1 12 0c0 5.6-6 11-6 11z"/><circle cx="12" cy="10" r="2.2"/>',
    "calendar": '<rect x="3.5" y="5" width="17" height="15" rx="2"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
    "share": '<path d="M12 15V3M7.5 7.5 12 3l4.5 4.5"/><path d="M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"/>',
    "read": '<path d="M5 4h10l4 4v12H5z"/><path d="M15 4v4h4M8.5 12h7M8.5 16h7"/>',
    "download": '<path d="M12 3v12M7.5 10.5 12 15l4.5-4.5"/><path d="M4 19h16"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "play": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="m10 9 5 3-5 3z"/>',
}


def ico(name):
    return f'<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">{ICONS[name]}</svg>'


def _asset_version():
    import hashlib
    h = hashlib.sha1()
    for f in ("assets/style.css", "assets/app.js"):
        h.update((ROOT / f).read_bytes())
    return h.hexdigest()[:8]


ASSET_VERSION = _asset_version()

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
            title += f" ({hs(m)})"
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
        actions.append(f'<a class="btn" href="{e(maps_url(v))}" target="_blank" rel="noopener">{ico("route")}Itinéraire</a>')
    actions.append(f'<a class="btn btn-ghost" href="ics/{e(m["id"])}.ics">{ico("calendar")}Agenda</a>')
    actions.append(f'<button class="btn btn-ghost" type="button" data-share="{e(share_text(m, v, team))}">{ico("share")}Partager</button>')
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


def stat_rows(sh, home=True):
    u, t = sh["us"], sh["them"]

    def ratio(a, b):
        return a / b if b else 0
    # (libellé, valeur SMUC, valeur adversaire, valeur comparable SMUC, idem adversaire, plus = mieux ?)
    rows = [
        ("Tirs", u["goals"] + u["missed"], t["goals"] + t["missed"], u["goals"] + u["missed"], t["goals"] + t["missed"], True),
        ("Efficacité au tir", pct(u["goals"], u["goals"] + u["missed"]), pct(t["goals"], t["goals"] + t["missed"]),
         ratio(u["goals"], u["goals"] + u["missed"]), ratio(t["goals"], t["goals"] + t["missed"]), True),
        ("Arrêts du gardien", u["saves"], t["saves"], u["saves"], t["saves"], True),
        ("Jets de 7 m réussis", f'{u["goals_7m"]}/{u["goals_7m"] + u["missed_7m"]}', f'{t["goals_7m"]}/{t["goals_7m"] + t["missed_7m"]}',
         u["goals_7m"], t["goals_7m"], True),
        ("Exclusions 2 min", u["two_min"], t["two_min"], u["two_min"], t["two_min"], False),
        ("Avertissements", u["warnings"], t["warnings"], u["warnings"], t["warnings"], False),
        ("Temps morts", u["timeouts"], t["timeouts"], 0, 0, None),
    ]
    out = []
    for lbl, a, b, ca, cb, more in rows:
        ka = kb = ""
        if more is not None and ca != cb:
            best_us = (ca > cb) if more else (ca < cb)
            ka, kb = ("best", "") if best_us else ("", "best")
        l, r = (f'<td class="n {ka}">{a}</td>', f'<td class="n {kb}">{b}</td>') if home else (f'<td class="n {kb}">{b}</td>', f'<td class="n {ka}">{a}</td>')
        out.append(f'<tr>{l}<th scope="row">{lbl}</th>{r}</tr>')
    return "".join(out)


def match_context(team, m, done_ids):
    """Ce qui entoure le match : série en cours, match aller, classement (dernier match seulement)."""
    main = [x for x in team["matches"] if x["main"] and x["result"]]
    idx = next((i for i, x in enumerate(main) if x["id"] == m["id"]), None)
    bits = []
    if idx is not None:
        if m["result"] == "V":
            k = 0
            for x in reversed(main[:idx + 1]):
                if x["result"] != "V":
                    break
                k += 1
            if k >= 2:
                bits.append(f"{k}<sup>e</sup> victoire d'affilée.")
        elif m["result"] == "N" or m["result"] == "D":
            k = 0
            for x in reversed(main[:idx]):
                if x["result"] == "D":
                    break
                k += 1
            if m["result"] == "D" and k >= 3:
                bits.append(f"Fin d'une série de {k} matchs sans défaite.")
        first = next((x for x in main[:idx] if x["opponent"] == m["opponent"]), None)
        if first:
            a, b = hs(first).split("-")
            if first["result"] == "D" and m["result"] == "V":
                bits.append(f"Revanche du match aller, perdu {a}-{b}.")
            elif first["result"] == "V" and m["result"] == "V":
                bits.append(f"Deuxième victoire de la saison contre cette équipe, après le {a}-{b} de l'aller.")
            else:
                word = {"V": "gagné", "D": "perdu", "N": "nul"}[first["result"]]
                bits.append(f"Au match aller : {word} {a}-{b}." if first["result"] != "N" else f"Au match aller : nul {a}-{b}.")
        me = next((x for x in team["standings"] if x["me"]), None)
        if me and idx == len(main) - 1 and me["rank"] <= 4:  # le rang seulement quand il est flatteur
            bits.append(f"Le SMUC est {ordinal(me['rank'])} du classement avec {me['pts']} points.")
    return " ".join(bits)



def hs(m, a="score_us", b="score_them"):
    """Score dans l'ordre officiel : l'équipe qui reçoit d'abord."""
    x, y = m[a], m[b]
    return f"{x}-{y}" if m["home"] else f"{y}-{x}"


def chip(m, extra=""):
    """Pastille de score, domicile à gauche ; le gagnant en noir (b = SMUC, span = adversaire)."""
    us, th = f'<b>{m["score_us"]}</b>', f'<span>{m["score_them"]}</span>'
    return f'<span class="score score-{m["result"]} {extra}">{us + th if m["home"] else th + us}</span>'


def score_block(m, smuc_crest, opp_name, opp_crest):
    """Bloc de score, domicile à gauche. Le gagnant est souligné."""
    win = {"V": "us", "D": "them"}.get(m["result"])
    sides = [("us", "SMUC", m["score_us"], smuc_crest), ("them", opp_name, m["score_them"], opp_crest)]
    if not m["home"]:
        sides.reverse()
    (k1, n1, s1, c1), (k2, n2, s2, c2) = sides
    w = lambda k: " is-win" if win == k else ""
    return (f'<div class="last-side{w(k1)}">{c1}<span class="last-name">{n1}</span><b>{s1}</b></div>\n'
            f'    <span class="last-sep">–</span>\n'
            f'    <div class="last-side{w(k2)}"><b>{s2}</b><span class="last-name">{n2}</span>{c2}</div>')


def build_match_pages(team, venues, meta, out):
    """Une page par match joué (titre, contexte, fil du score, récit, chiffres) + l'archive."""
    root = out / team["slug"] / "matchs"
    shutil.rmtree(root, ignore_errors=True)
    done = [m for m in team["matches"] if sheet_of(m)]
    if not done:
        return set()
    done_ids = {m["id"] for m in done}
    for i, m in enumerate(done):
        sh = sheet_of(m)
        d = dt(m["date"])
        opp = court(m["opponent"])
        st = recit.story(sh, m, opp)
        marks = [(t, n) for items in st.values() for _, t, n in items]
        story_html = "".join(
            f'<h3>{h}</h3><ol class="story">' + "".join(f'<li><span class="mk">{n}</span>{x}</li>' for x, _, n in items) + "</ol>"
            for h, items in st.items() if items)
        title = recit.headline(sh, m, opp)
        ctx = match_context(team, m, done_ids)
        diff_txt = recit.difference(sh, m["result"], opp)
        replay = ""
        if team.get("twitch") and d:
            until = d + timedelta(days=7)
            if datetime.now(timezone.utc) < until:
                replay = (f'<p class="replay"><a class="btn btn-ghost" href="https://www.twitch.tv/{e(team["twitch"])}/videos" '
                          f'target="_blank" rel="noopener">{ico("play")}Revoir le match sur Twitch</a>'
                          f'<span>Replay disponible jusqu\'au {e(date_longue(until))}, si le match a été diffusé.</span></p>')
        ht = f'<p class="last-meta">Mi-temps {hs(m, "ht_us", "ht_them")}</p>' if m.get("ht_us") is not None else ""
        verdict = {"V": "Victoire", "N": "Match nul", "D": "Défaite"}[m["result"]]
        where = "à domicile" if m["home"] else "à l'extérieur"
        prev_m = done[i - 1] if i > 0 else None
        next_m = done[i + 1] if i + 1 < len(done) else None
        nav = '<nav class="mnav" aria-label="Autres matchs">'
        nav += (f'<a class="mnav-prev" href="../{prev_m["id"]}/"><span>Match précédent</span>{e(court(prev_m["opponent"]))}</a>'
                if prev_m else '<span></span>')
        nav += (f'<a class="mnav-next" href="../{next_m["id"]}/"><span>Match suivant</span>{e(court(next_m["opponent"]))}</a>'
                if next_m else '<span></span>')
        nav += "</nav>"
        share_text = (f"{hs(m)}, SMUC {team['name']} {'contre' if m['home'] else 'chez'} {opp}\n{title}\n"
                      f"{SITE_URL}{team['slug']}/matchs/{m['id']}/")
        body = f"""
<header class="top"><a class="back" href="../../">{e(team['name'])}</a></header>
<main>
  <p class="kicker"><span class="verdict verdict-{m['result']}">{verdict}</span>{e(cap1(date_longue(d)))}, {where}</p>
  <h1 class="m-title">{e(title)}</h1>
  <div class="last-score last-{m['result']} match-score">
    {score_block(m, '<img class="crest crest-md" src="../../../logo.jpg" alt="" width="40" height="40">', e(opp), crest(m['opponent_logo'], m['opponent'], 'crest crest-md'))}
  </div>
  {ht}
  {f'<p class="m-ctx">{ctx}</p>' if ctx else ''}
  <section class="block sec"><h2>Le fil du score</h2>{recit.score_svg(sh, m, opp, marks)}</section>
  <section class="block sec"><h2>Le récit</h2>{story_html}</section>
  <section class="block sec"><h2>Les chiffres</h2>
    {f'<p class="m-diff">{diff_txt}</p>' if diff_txt else ''}
    <table class="table vs"><colgroup><col class="vs-side"><col><col class="vs-side"></colgroup>
    <thead><tr><th scope="col">{"SMUC" if m["home"] else e(opp)}</th><th scope="col"><span class="sr">Statistique</span></th><th scope="col">{e(opp) if m["home"] else "SMUC"}</th></tr></thead><tbody>{stat_rows(sh, m["home"])}</tbody></table>
  </section>
  {replay}
  <button class="btn btn-ghost share-recit" type="button" data-share="{e(share_text)}">{ico("share")}Partager le récit</button>
  {nav}
  <p class="note auto">Généré automatiquement à partir de la feuille de match officielle. <a href="{e(m['url'])}" target="_blank" rel="noopener">Fiche FFHandball</a>.</p>
</main>"""
        pd = root / m["id"]
        pd.mkdir(parents=True, exist_ok=True)
        (pd / "index.html").write_text(page(f"SMUC {team['name']} {'contre' if m['home'] else 'chez'} {opp}, {hs(m)}", body, 3,
                                            f"{title}. Récit du match SMUC {team['name']}."), encoding="utf-8")
    items = "".join(
        f'<li><a href="{m["id"]}/"><span class="m-when">{e(cap1(date_courte(dt(m["date"]))))}</span>'
        f'<span class="arc-opp">{e(recit.headline(sheet_of(m), m, court(m["opponent"])))}</span>'
        f'{chip(m, "score-inline")}</a></li>'
        for m in reversed(done))
    body = f"""
<header class="top"><a class="back" href="../">{e(team['name'])}</a></header>
<main><h1 class="team-title">Tous les récits</h1><ul class="archive">{items}</ul>
<p class="note auto">Généré automatiquement à partir des feuilles de match officielles.</p></main>"""
    (root / "index.html").write_text(page(f"SMUC {team['name']} : tous les récits", body, 2,
                                          f"Récits des matchs SMUC {team['name']}"), encoding="utf-8")
    return done_ids


def fav_button(slug, name):
    return (f'<button class="fav-btn" type="button" data-fav="{slug}" aria-pressed="false" '
            f'aria-label="Mon équipe : {e(name)}" title="Mon équipe">'
            f'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7.5-4.6-9.6-9.3C.9 8.3 3 4.5 6.8 4.5c2.1 0 3.6 1.1 5.2 3 1.6-1.9 3.1-3 5.2-3 3.8 0 5.9 3.8 4.4 7.2C19.5 16.4 12 21 12 21z"/></svg></button>')


def half_time(m):
    if m.get("ht_us") is None or m.get("ht_them") is None:
        return ""
    return f'<span class="ht">mi-temps {hs(m, "ht_us", "ht_them")}</span>'


def last_card(m, team):
    d = dt(m["date"])
    verdict = {"V": "Victoire", "N": "Match nul", "D": "Défaite"}[m["result"]]
    share = {"team": f"SMUC {team['name']}", "us": m["score_us"], "them": m["score_them"],
             "opp": court(m["opponent"]), "home": m["home"], "date": cap1(date_longue(d)),
             "ht": hs(m, "ht_us", "ht_them") if m.get("ht_us") is not None else "",
             "verdict": verdict, "url": f"{SITE_URL}{team['slug']}/"}
    return f"""
<section class="last" hidden data-ts="{ts(m['date'])}" aria-labelledby="last-title">
  <h2 id="last-title" class="last-kicker">Dernier match <span>{e(cap1(date_longue(d)))}</span></h2>
  <div class="last-score last-{m['result']}">
    {score_block(m, "", e(court(m['opponent'])), "")}
  </div>
  <p class="last-meta">{verdict} {'à domicile' if m['home'] else 'à l\'extérieur'}{(', mi-temps ' + hs(m, 'ht_us', 'ht_them')) if m.get('ht_us') is not None else ''}</p>
  {f'<a class="btn btn-ghost" href="matchs/{m["id"]}/">{ico("read")}Lire le récit</a>' if sheet_of(m) else ''}
  <button class="btn" type="button" data-share-score="{e(json.dumps(share, ensure_ascii=False))}">{ico("share")}Partager le score</button>
</section>"""


def neighbours(team):
    """Les 2 équipes juste devant et les 2 juste derrière : dernier résultat, prochain match,
    ce que ça change pour nous, et choc direct éventuel."""
    me = next((x for x in team["standings"] if x["me"]), None)
    rounds = team.get("rounds") or {}
    if not me or not rounds:
        return ""
    games = sorted((g for r in rounds.values() for g in r), key=lambda g: g["date"] or "9999")
    if me["rank"] > 4:
        return poule_results(games)
    near = [x for x in team["standings"] if not x["me"] and abs(x["rank"] - me["rank"]) <= 2]
    if not near:
        return ""
    now_iso = datetime.now(timezone.utc).isoformat()
    my_next = next((m for m in team["matches"] if m["main"] and not m["result"] and m["date"] and m["date"] > now_iso[:16]), None)

    def side(g, name):
        home = g["home"] == name
        return home, (g["away"] if home else g["home"])

    def last_of(name):
        mine = [g for g in games if name in (g["home"], g["away"]) and g["score_home"] is not None]
        if not mine:
            return None, None
        g = mine[-1]
        home, other = side(g, name)
        sn, so = (g["score_home"], g["score_away"]) if home else (g["score_away"], g["score_home"])
        return g, ("V" if sn > so else "D" if sn < so else "N", sn, so, other)

    # Ce que ça change pour nous : l'équipe juste devant et juste derrière
    impact = []
    for n in near:
        if abs(n["rank"] - me["rank"]) != 1:
            continue
        _, res = last_of(n["team"])
        gap = n["pts"] - me["pts"]
        name = e(court(n["team"]))
        verb = {"V": "a gagné", "D": "a perdu", "N": "a fait match nul"}.get(res[0], "") if res else ""
        if n["rank"] < me["rank"]:
            where = (f"il nous devance de {gap} point{'s' if gap > 1 else ''}" if gap > 0
                     else "à égalité de points avec nous")
            impact.append(f"{name} {verb + ', ' if verb else ''}{where}.")
        else:
            where = (f"il est à {-gap} point{'s' if -gap > 1 else ''} derrière nous" if gap < 0
                     else "à égalité de points avec nous")
            impact.append(f"{name} {verb + ', ' if verb else ''}{where}.")

    clash = ""
    if my_next:
        rival = next((n for n in near if n["team"] == my_next["opponent"]), None)
        if rival:
            d = dt(my_next["date"])
            clash = (f'<p class="clash"><b>Choc direct</b> {e(date_courte(d))} {heure(d)} : '
                     f'{"on reçoit" if my_next["home"] else "on va chez"} {e(court(rival["team"]))}, {ordinal(rival["rank"])} au classement.</p>')

    rows = []
    for n in sorted(near + [me], key=lambda x: x["rank"]):
        if n["me"]:
            rows.append(f'<li class="nb-me"><span class="nb-rank">{ordinal(n["rank"])}</span>'
                        f'<span class="nb-txt"><span class="nb-name">SMUC <i>{n["pts"]} pts</i></span></span></li>')
            continue
        bits = []
        g, res = last_of(n["team"])
        if res:
            word = {"V": "a battu", "D": "a perdu contre", "N": "a fait match nul contre"}[res[0]]
            bits.append(f'<span class="nb-info"><b class="nb-k">J{g["journee"]}</b> {word} {e(court(res[3]))}, <b>{res[1]}-{res[2]}</b></span>')
        nxt = next((x for x in games if n["team"] in (x["home"], x["away"]) and x["score_home"] is None), None)
        if nxt:
            home, other = side(nxt, n["team"])
            d = dt(nxt["date"])
            when = f", {e(date_courte(d))} {heure(d)}" if d else ""
            vs_us = " (contre nous)" if "SMUC" in other else ""
            bits.append(f'<span class="nb-info"><b class="nb-k">J{nxt["journee"]}</b> {"reçoit" if home else "va chez"} {e(court(other))}{when}{vs_us}</span>')
        rows.append(f'<li><span class="nb-rank">{ordinal(n["rank"])}</span>'
                    f'<span class="nb-txt"><span class="nb-name">{e(court(n["team"]))} <i>{n["pts"]} pts</i></span>'
                    f'{"".join(bits) or "<span class=nb-info>Pas de match récent</span>"}</span></li>')
    impact_html = f'<p class="impact">{" ".join(impact)}</p>' if impact else ""
    return (f'<section class="block"><h2>La course au classement</h2>{clash}{impact_html}'
            f'<ul class="nb">{"".join(rows)}</ul></section>')


def poule_results(games):
    """Hors top 4 : simplement les résultats des autres matchs de la dernière journée jouée."""
    played = [g for g in games if g["score_home"] is not None and "SMUC" not in g["home"] + g["away"]]
    if not played:
        return ""
    j = played[-1]["journee"]
    last = [g for g in played if g["journee"] == j]
    d = max(dt(g["date"]) for g in last if g["date"])
    recent = d and datetime.now(timezone.utc) - d < timedelta(days=6)
    title = "Ce week-end dans la poule" if recent else "La dernière journée dans la poule"
    li = "".join(
        f'<li><span class="pr-t">{e(court(g["home"]))}</span>'
        f'<b class="pr-s">{g["score_home"]}-{g["score_away"]}</b>'
        f'<span class="pr-t pr-a">{e(court(g["away"]))}</span></li>' for g in last)
    return (f'<section class="block"><h2>{title}</h2>'
            f'<p class="note">Journée {j}, {e(date_courte(d)) if d else ""}</p><ul class="pr">{li}</ul></section>')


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
                 f'aria-label="Score {hs(m).replace("-", " à ")}">'
                 + (f'<b>{m["score_us"]}</b><span>{m["score_them"]}</span>' if m["home"] else f'<span>{m["score_them"]}</span><b>{m["score_us"]}</b>')
                 + f'</a>{half_time(m)}</span>')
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
            .replace("{{TEAM}}", e(team)).replace("{{V}}", ASSET_VERSION))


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
      <a class="btn btn-ghost" href="calendrier.ics">{ico("download")}Télécharger le calendrier</a>
      <button class="btn btn-ghost" type="button" data-copy="{SITE_URL}{team['slug']}/calendrier.ics">{ico("link")}<span>Copier le lien d'abonnement</span></button>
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


# ---------- plateaux (U9, U11 sans classement) ----------
def plateaux_of(team):
    """Regroupe les rencontres par plateau : même jour, même salle."""
    groups = {}
    for m in team["matches"]:
        d = dt(m["date"])
        if not d:
            continue
        key = (d.astimezone(PARIS).date().isoformat(), m["venue"] or "")
        groups.setdefault(key, []).append(m)
    return [groups[k] for k in sorted(groups)]


def plateau_ics(team, groups, venues):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SMUC Handball//suivi-matchs//FR",
             f"X-WR-CALNAME:SMUC {ics_escape(team['name'])}", "X-WR-TIMEZONE:Europe/Paris",
             "REFRESH-INTERVAL;VALUE=DURATION:PT12H"]
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for g in groups:
        start = min(dt(m["date"]) for m in g).astimezone(timezone.utc)
        end = max(dt(m["date"]) for m in g).astimezone(timezone.utc) + timedelta(hours=2)
        v = venues.get(g[0]["venue"] or "")
        loc = f"{v['name']}, {v['street']}, {v['zip']} {v['city']}" if v else ""
        opps = ", ".join(court(m["opponent"]) for m in g)
        lines += ["BEGIN:VEVENT", f"UID:smuc-plateau-{g[0]['id']}@suivi-matchs", f"DTSTAMP:{now}",
                  f"DTSTART:{start:%Y%m%dT%H%M%SZ}", f"DTEND:{end:%Y%m%dT%H%M%SZ}",
                  f"SUMMARY:{ics_escape('SMUC ' + team['short'] + ', plateau')}",
                  f"DESCRIPTION:{ics_escape('Contre ' + opps)}",
                  f"LOCATION:{ics_escape(loc)}", f"URL:{g[0]['url']}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def plateau_lines(g, with_scores):
    def txt(m):  # ordre officiel, comme le score : l'équipe qui reçoit d'abord
        o = e(court(m["opponent"]))
        return f"SMUC – {o}" if m["home"] else f"{o} – SMUC"
    li = []
    for m in g:
        who = f'<span class="pl-team">{e(m["smuc"])}</span>' if m.get("smuc") else ""
        sc = chip(m, "score-inline") if (with_scores and m["result"]) else ""
        li.append(f'<li>{crest(m["opponent_logo"], m["opponent"], "crest crest-sm")}'
                  f'<span class="pl-opp">{who}{txt(m) if sc else "contre " + e(court(m["opponent"]))} <span class="h">{heure(dt(m["date"]))}</span></span>{sc}</li>')
    return f'<ul class="pl-list">{"".join(li)}</ul>'


def build_plateau_team(team, venues, meta, out):
    now = datetime.now(timezone.utc)
    groups = plateaux_of(team)
    upcoming = [g for g in groups if max(dt(m["date"]) for m in g) + timedelta(hours=3) > now]
    past = [g for g in groups if g not in upcoming]
    d = out / team["slug"]
    shutil.rmtree(d / "ics", ignore_errors=True)
    (d / "ics").mkdir(parents=True, exist_ok=True)

    def card(g, relay=False):
        start = min(dt(m["date"]) for m in g)
        v = venues.get(g[0]["venue"] or "")
        venue_html = (f'<p class="venue"><strong>{e(nom(v["name"]))}</strong><br>'
                      f'{e(clean_street(v["street"]))}, {e(v["zip"] or "")} {e(nom(v["city"] or ""))}</p>') if v else ""
        fid = g[0]["id"]
        share = (f"SMUC {team['name']} : plateau {date_longue(start)}, {heure(start)}"
                 + (f", {nom(v['name'])}, {nom(v['city'] or '')}" if v else "")
                 + f"\n{SITE_URL}{team['slug']}/")
        actions = []
        if v:
            actions.append(f'<a class="btn" href="{e(maps_url(v))}" target="_blank" rel="noopener">{ico("route")}Itinéraire</a>')
        actions.append(f'<a class="btn btn-ghost" href="ics/{e(fid)}.ics">{ico("calendar")}Agenda</a>')
        actions.append(f'<button class="btn btn-ghost" type="button" data-share="{e(share)}">{ico("share")}Partager</button>')
        end_ts = ts(max(m["date"] for m in g)) + 3 * 3600
        return f"""
<section class="next" aria-labelledby="next-title" data-ts="{end_ts - 2 * 3600}">
  <h2 id="next-title" class="next-kicker">Prochain plateau <span class="countdown" data-countdown="{ts(min(m['date'] for m in g))}"></span></h2>
  <p class="next-when"><span class="next-day">{e(cap1(date_longue(start)))}</span> <span class="next-hour">{heure(start)}</span></p>
  {venue_html}
  {plateau_lines(g, False)}
  <div class="actions">{''.join(actions)}</div>
</section>"""

    if upcoming:
        hero = card(upcoming[0])
        relay = "".join(f"<template data-next>{card(g)}</template>" for g in upcoming[1:4])
    else:
        hero = ('<section class="next next-empty"><h2 class="next-kicker">Prochain plateau</h2>'
                '<p class="next-when">Pas encore de plateau programmé.</p>'
                '<p class="note">Le comité publie les plateaux au fil de la saison : la date apparaîtra ici dès qu\'elle sera connue.</p></section>')
        relay = ""
    rest = ""
    if upcoming[1:]:
        rest = '<section class="block"><h2>Plateaux suivants</h2>' + "".join(plateau_block(g, venues, False) for g in upcoming[1:]) + "</section>"
    hist = ""
    if past:
        hist = ('<section class="block"><h2>Plateaux passés</h2>'
                + "".join(plateau_block(g, venues, team.get("scores", True)) for g in reversed(past)) + "</section>")
    body = f"""
<header class="top">
  <a class="back" href="../?choisir">Équipes</a>
  {fav_button(team['slug'], team['name'])}
</header>
<main>
  <h1 class="team-title">{e(team['name'])}</h1>
  <p class="pl-intro">Des plateaux pour jouer et progresser : plusieurs matchs courts dans la même journée, sans classement.</p>
  {hero}{relay}
  {rest}
  {hist}
  <section class="block subscribe">
    <h2>Tous les plateaux dans ton agenda</h2>
    <p>Abonne-toi au calendrier : les nouveaux plateaux s'ajoutent tout seuls dès leur publication.</p>
    <div class="sub-actions">
      <a class="btn btn-ghost" href="calendrier.ics">{ico("download")}Télécharger le calendrier</a>
      <button class="btn btn-ghost" type="button" data-copy="{SITE_URL}{team['slug']}/calendrier.ics">{ico("link")}<span>Copier le lien d'abonnement</span></button>
    </div>
  </section>
</main>
<footer class="foot"><p>{updated_line(meta)}. Source : <a href="{e(team['poule_url'])}" target="_blank" rel="noopener">FFHandball</a>.</p></footer>"""
    desc = f"SMUC Handball {team['name']} : dates et lieux des plateaux."
    (d / "index.html").write_text(page(f"SMUC {team['name']}", body, 1, desc, team=team["slug"]), encoding="utf-8")
    (d / "calendrier.ics").write_text(plateau_ics(team, groups, venues), encoding="utf-8")
    for g in upcoming:
        (d / "ics" / f"{g[0]['id']}.ics").write_text(plateau_ics(team, [g], venues), encoding="utf-8")


def plateau_block(g, venues, with_scores):
    start = min(dt(m["date"]) for m in g)
    v = venues.get(g[0]["venue"] or "")
    where = f", {e(nom(v['city'] or ''))}" if v else ""
    return (f'<div class="pl"><p class="pl-when"><b>{e(cap1(date_longue(start)))}</b>{where}</p>'
            f'{plateau_lines(g, with_scores)}</div>')


def build_hub(teams_data, venues, meta, out):
    """Accueil : un en-tête au blason, puis une tuile par équipe, rangées par catégorie."""
    now = datetime.now(timezone.utc)
    groups = {}
    for t in teams_data:
        cat, _, lvl = t["name"].partition(" ")
        groups.setdefault(cat, []).append((t, lvl))
    # prochain rendez-vous du club, toutes équipes confondues
    nexts = sorted((dt(m["date"]) for t in teams_data for m in t["matches"]
                    if m["main"] and not m["result"] and m["date"] and dt(m["date"]) > now))
    rdv = ""
    if nexts:
        day0 = weekend_key(nexts[0])
        same = [x for x in nexts if weekend_key(x) == day0]
        rdv = (f'<p class="hub-rdv"><b>Prochain rendez-vous</b> {e(weekend_label(day0))} : '
               f'{len(same)} match{"s" if len(same) > 1 else ""}</p>')
    tiles = []
    for cat, items in groups.items():
        tiles.append(f'<h2 class="hub-cat">{e(cat)}</h2><ul class="tiles">')
        for t, lvl in items:
            if t.get("mode") == "plateau":
                up = [g for g in plateaux_of(t) if max(dt(m["date"]) for m in g) + timedelta(hours=3) > now]
                if up:
                    g = up[0]; d = min(dt(m["date"]) for m in g); v = venues.get(g[0]["venue"] or "")
                    nx = (f'<span class="t-next"><span class="t-lbl">Prochain plateau</span><b>{e(cap1(date_courte(d)))} {heure(d)}</b>'
                          f'{e(nom(v["city"])) if v and v.get("city") else ""}</span>')
                else:
                    nx = '<span class="t-next"><b>Pas encore de plateau programmé</b></span>'
                tiles.append(f'<li class="tile pick-row"><a class="pick" href="{t["slug"]}/" data-pick="{t["slug"]}">'
                             f'<span class="t-head"><span class="t-lvl">{e(lvl)}</span></span>{nx}</a>'
                             f'{fav_button(t["slug"], t["name"])}</li>')
                continue
            nxt = next((m for m in t["matches"] if m["main"] and not m["result"] and m["date"] and dt(m["date"]) > now), None)
            last = next((m for m in reversed(t["matches"]) if m["main"] and m["result"]), None)
            me = next((x for x in t["standings"] if x["me"]), None)
            pos = [x for x in badges(t) if not x.startswith(("Plus large", )) and "buts marqués" not in x]
            rank = f'<span class="t-badge">{pos[0]}</span>' if pos else ""
            if nxt:
                d = dt(nxt["date"])
                nx = (f'<span class="t-next"><b>{e(cap1(date_courte(d)))} {heure(d)}</b>'
                      f'{"contre" if nxt["home"] else "chez"} {e(court(nxt["opponent"]))}</span>')
            else:
                nx = '<span class="t-next"><b>Pas de match programmé</b></span>'
            ls = ""
            if last:
                ls = f'<span class="t-last"><span>Dernier match, {"à domicile" if last["home"] else "à l\'extérieur"}</span>{chip(last, "score-inline")}</span>'
            tiles.append(f'<li class="tile pick-row"><a class="pick" href="{t["slug"]}/" data-pick="{t["slug"]}">'
                         f'<span class="t-head"><span class="t-lvl">{e(lvl)}</span>{rank}</span>{nx}{ls}</a>'
                         f'{fav_button(t["slug"], t["name"])}</li>')
        tiles.append("</ul>")
    body = f"""
<header class="hub-hero">
  <img src="logo.jpg" alt="SMUC Handball" width="76" height="76">
  <div>
    <h1>Carnet de saison</h1>
    <p>Résultats, classements et récits, tenus par des supporters.</p>
  </div>
</header>
<main>
  <p class="hub-help">Choisis ton équipe. Touche le cœur pour qu'elle s'ouvre directement à chaque visite.</p>
  <div class="picks">{''.join(tiles)}</div>
</main>
<footer class="foot"><p>{updated_line(meta)}. Source : FFHandball.</p></footer>"""
    (out / "index.html").write_text(
        page("SMUC Handball, suivi des matchs", body, 0, "Prochains matchs, résultats, classements et récits des équipes du SMUC Handball."),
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


def weekend_key(d):
    loc = d.astimezone(PARIS)
    sat = loc.date() - timedelta(days=(loc.weekday() - 5) % 7) if loc.weekday() >= 5 else loc.date()
    return sat


def weekend_label(day):
    if day.weekday() == 5:
        sun = day + timedelta(days=1)
        if sun.month == day.month:
            return f"Week-end des {day.day} et {sun.day} {MOIS[day.month - 1]}"
        return f"Week-end du {day.day} {MOIS[day.month - 1]} au {sun.day} {MOIS[sun.month - 1]}"
    return cap1(f"{JOURS_LONG[day.weekday()]} {day.day} {MOIS[day.month - 1]}")


def build_coach(all_data, venues, meta, out):
    now = datetime.now(timezone.utc)
    allm = sorted(((dt(m["date"]), t, m) for t in all_data for m in t["matches"] if m["main"] and m["date"]),
                  key=lambda x: x[0])

    def grouped(items, render):
        html_, cur = [], None
        for d, t, m in items:
            k = weekend_key(d)
            if k != cur:
                if cur is not None:
                    html_.append("</ul>")
                html_.append(f'<h3 class="wk">{e(weekend_label(k))}</h3><ul class="cl">')
                cur = k
            html_.append(render(d, t, m))
        if cur is not None:
            html_.append("</ul>")
        return "".join(html_) or '<p class="note">Aucun match.</p>'

    def up(d, t, m):
        v = venues.get(m["venue"] or "")
        place = "À domicile" if m["home"] else (f"À {nom(v['city'])}" if v else "À l'extérieur")
        return (f'<li><span class="cl-t">{e(t["short"])}</span><span class="cl-m"><b>{"contre" if m["home"] else "chez"} {e(court(m["opponent"]))}</b>'
                f'<span>{e(cap1(date_courte(d)))} {heure(d)}, {e(place)}</span></span></li>')

    def res(d, t, m):
        ht = f'<span>mi-temps {hs(m, "ht_us", "ht_them")}</span>' if m.get("ht_us") is not None else ""
        return (f'<li><span class="cl-t">{e(t["short"])}</span><span class="cl-m"><b>{"contre" if m["home"] else "chez"} {e(court(m["opponent"]))}</b>{ht}</span>'
                f'{chip(m, "score-inline")}</li>')

    upcoming = [x for x in allm if not x[2]["result"] and now - timedelta(hours=2) <= x[0] <= now + timedelta(days=35)]
    results = [x for x in reversed(allm) if x[2]["result"] and now - timedelta(days=21) <= x[0] <= now]

    cards = []
    for t in all_data:
        if t.get("mode") == "plateau":
            continue
        k = team_stats(t)
        me = k["me"]
        if not me:
            continue
        cards.append(f"""<article class="tc">
  <header><h3>{e(t['name'])}</h3><p class="tc-rank"><b>{ordinal(me['rank'])}</b><span>sur {k['n']}</span></p></header>
  <dl>
    <div><dt>Points</dt><dd>{me['pts']}</dd></div><div><dt>V-N-D</dt><dd>{me['w']}-{me['d']}-{me['l']}</dd></div>
    <div><dt>Diff.</dt><dd>{me['diff']:+d}</dd></div><div><dt>Rang attaque</dt><dd>{k['ra'] or '—'}</dd></div>
    <div><dt>Rang défense</dt><dd>{k['rd'] or '—'}</dd></div><div><dt>Domicile</dt><dd>{k['home']}</dd></div>
    <div><dt>Extérieur</dt><dd>{k['away']}</dd></div><div><dt>1re mi-temps</dt><dd>{k['h1']}</dd></div>
    <div><dt>2e mi-temps</dt><dd>{k['h2']}</dd></div><div><dt>Efficacité tir</dt><dd>{k['eff']}</dd></div>
    <div><dt>Arrêts</dt><dd>{k['sav']}</dd></div><div><dt>2 min / match</dt><dd>{k['exc']}</dd></div>
  </dl>
</article>""")
    body = f"""
<header class="hub-head">
  <img src="../logo.jpg" alt="" width="64" height="64">
  <div><h1>Espace coachs</h1><p>Tous les matchs du club. Page non référencée : ne la partage qu'aux coachs.</p></div>
</header>
<main class="coach">
  <div class="cols">
  <section class="block"><h2>À venir</h2>{grouped(upcoming, up)}</section>
  <section class="block"><h2>Derniers résultats</h2>{grouped(results, res)}</section>
  </div>
  <section class="block"><h2>Les équipes</h2><div class="tcs">{''.join(cards)}</div>
    <p class="note">Rang attaque / défense : buts marqués / encaissés par match, classés dans la poule. Mi-temps : buts marqués / encaissés en moyenne par période. Efficacité tir, arrêts et exclusions : feuilles de match officielles.</p>
  </section>
</main>
<footer class="foot"><p>{updated_line(meta)}. Source : FFHandball.</p></footer>"""
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(page("SMUC Handball, espace coachs", body, 1, "Espace coachs SMUC Handball",
                                         extra_head='<meta name="robots" content="noindex, nofollow">'), encoding="utf-8")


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
        if td.get("mode") == "plateau":
            build_plateau_team(td, venues, meta, out)
            continue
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
