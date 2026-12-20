#!/usr/bin/env python3
"""Collecte les données FFHandball des équipes du SMUC.

Frugal : 1 page par catégorie (tous les matchs du club) + 1 page par poule
(classement) + 1 page par nouvelle salle (mise en cache). ~9 requêtes/jour.

Robuste : si une équipe échoue, on garde ses dernières données et on
signale l'erreur (code de sortie 1) sans casser les autres équipes.

Aucune dépendance externe (bibliothèque standard uniquement).
"""
import html
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BASE = "https://www.ffhandball.fr"
UA = "Mozilla/5.0 (compatible; smuc-suivi-matchs/2.0; +https://github.com/smuc-handball/suivi-matchs)"
COMPONENT_RE = re.compile(r"smartfire-component name=['\"]([^'\"]+)['\"] attributes=\"([^\"]*)\"")
LOGO_URL = "https://media-logos-clubs.ffhandball.fr/128/{}.webp"

requests_made = 0


def get_components(path):
    """Télécharge une page FFHandball et renvoie ses composants JSON."""
    global requests_made
    url = BASE + path
    last_err = None
    for attempt in range(3):
        try:
            time.sleep(1.5)  # politesse envers le serveur
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            raw = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
            requests_made += 1
            comps = {}
            for m in COMPONENT_RE.finditer(raw):
                try:
                    comps.setdefault(m.group(1), json.loads(html.unescape(m.group(2))))
                except json.JSONDecodeError:
                    pass
            if "page-404" in comps:
                raise RuntimeError(f"page introuvable : {url}")
            return comps
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"échec après 3 essais : {url} ({last_err})")


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def logo(filename, show="1"):
    if not filename or show != "1":
        return None
    return LOGO_URL.format(filename.rsplit(".", 1)[0])


def to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def fetch_competition(cfg, comp):
    c = get_components(f"{cfg['season_root']}/{comp['type']}/{comp['slug']}/equipe-{comp['any_equipe']}/")
    sel = c["competitions---poule-selector"]
    phases = {p["id"]: p["libelle"] for p in sel["phases"]}
    poules = {p["id"]: {"ext": p["ext_pouleId"], "libelle": p["libelle"], "phase": phases.get(p["phaseId"], "")}
              for p in sel["poules"]}
    return {"rencontres": c["competitions---rencontre-list"]["rencontres"], "poules": poules}


def build_team(cfg, team, comp_data, venues):
    comp = cfg["competitions"][team["competition"]]
    c = get_components(f"{cfg['season_root']}/{comp['type']}/{comp['slug']}/poule-{team['poule']}/")
    options = c["competitions---poule-selector"]["equipe_options"]
    me = next(o for o in options if o["ext_equipeId"] == team["equipe"])
    my_libelle = me["libelle"]

    poules = comp_data["poules"]
    final_poule = next(pid for pid, p in poules.items() if p["ext"] == team["poule"])

    def is_mine(side_id, side_lib, poule_id):
        if side_id == me["id"]:
            return True
        # Phases de brassage/qualif : même nom d'équipe, poule différente
        phase = poules.get(poule_id, {}).get("phase", "").upper()
        return side_lib == my_libelle and poule_id != final_poule and "QUALIF" in phase

    matches = []
    for r in comp_data["rencontres"]:
        pid = r["pouleId"]
        if is_mine(r["equipe1Id"], r["equipe1Libelle"], pid):
            home, us, them = True, "1", "2"
        elif is_mine(r["equipe2Id"], r["equipe2Libelle"], pid):
            home, us, them = False, "2", "1"
        else:
            continue
        s_us, s_them = to_int(r[f"equipe{us}Score"]), to_int(r[f"equipe{them}Score"])
        ht_us, ht_them = to_int(r.get(f"equipe{us}ScoreMT")), to_int(r.get(f"equipe{them}ScoreMT"))
        result = None
        if s_us is not None and s_them is not None:
            result = "V" if s_us > s_them else "D" if s_us < s_them else "N"
        poule = poules.get(pid, {})
        matches.append({
            "id": r["ext_rencontreId"],
            "date": r["date"],
            "journee": to_int(r["journeeNumero"]),
            "phase": poule.get("phase", ""),
            "poule": poule.get("libelle", ""),
            "main": pid == final_poule,
            "home": home,
            "opponent": r[f"equipe{them}Libelle"],
            "opponent_logo": logo(r.get(f"structure{them}Logo"), r.get(f"equipe{them}ShowLogo", "1")),
            "score_us": s_us,
            "score_them": s_them,
            "result": result,
            "ht_us": ht_us,
            "ht_them": ht_them,
            "venue": r.get("equipementId"),
            "fdm": r.get("fdmCode"),
            "url": f"{BASE}{cfg['season_root']}/{comp['type']}/{comp['slug']}/poule-{poule.get('ext')}/rencontre-{r['ext_rencontreId']}/",
            "_poule_ext": poule.get("ext"),
        })
    matches.sort(key=lambda m: m["date"] or "9999")
    if not [m for m in matches if m["main"]]:
        raise RuntimeError(f"aucun match trouvé pour {team['slug']}")

    fetch_venues(cfg, comp, matches, venues)
    for m in matches:
        m.pop("_poule_ext", None)

    def poule_round(rl):
        return [{"journee": to_int(r["journeeNumero"]), "date": r["date"],
                 "home": r["equipe1Libelle"], "away": r["equipe2Libelle"],
                 "home_logo": logo(r.get("structure1Logo"), r.get("equipe1ShowLogo", "1")),
                 "away_logo": logo(r.get("structure2Logo"), r.get("equipe2ShowLogo", "1")),
                 "score_home": to_int(r["equipe1Score"]), "score_away": to_int(r["equipe2Score"])}
                for r in rl.get("rencontres") or []]

    rl = c.get("competitions---rencontre-list") or {}
    rounds = {}
    cur = to_int(rl.get("selected_numero_journee"))
    if cur:
        rounds[cur] = poule_round(rl)
        # Journée précédente : toujours, pour afficher les derniers résultats des équipes voisines
        if cur > 1:
            try:
                pc = get_components(f"{cfg['season_root']}/{comp['type']}/{comp['slug']}/poule-{team['poule']}/journee-{cur - 1}/")
                rounds[cur - 1] = poule_round(pc.get("competitions---rencontre-list") or {})
            except Exception as err:  # noqa: BLE001
                print(f"  journée {cur - 1} non récupérée : {err}", file=sys.stderr)

    standings = []
    for row in c["competitions---mini-classement-or-ads"].get("classements") or []:
        standings.append({
            "rank": to_int(row["place"]), "team": row["equipe_libelle"],
            "logo": logo(row.get("structure_logo"), row.get("equipe_logoActif", "1")),
            "pts": to_int(row["point"]), "played": to_int(row["joue"]),
            "w": to_int(row["gagne"]), "d": to_int(row["nul"]), "l": to_int(row["perdu"]),
            "gf": to_int(row["butPlus"]), "ga": to_int(row["butMoins"]), "diff": to_int(row["diff"]),
            "me": row["equipeId"] == me["id"],
        })
    standings.sort(key=lambda s: (s["rank"] or 99))

    return {
        "slug": team["slug"], "name": team["name"], "short": team["short"],
        "ffhb_name": my_libelle,
        "phase": poules[final_poule]["phase"], "poule": poules[final_poule]["libelle"],
        "poule_url": f"{BASE}{cfg['season_root']}/{comp['type']}/{comp['slug']}/poule-{team['poule']}/",
        "standings": standings,
        "rounds": {str(k): v for k, v in sorted(rounds.items())},
        "matches": matches,
    }


def fetch_venues(cfg, comp, matches, venues, past=False):
    """Salles : une requête par nouvelle salle d'un match à venir, puis cache."""
    now = datetime.now(timezone.utc).isoformat()
    for m in matches:
        vid = m["venue"]
        if vid and vid not in venues and (past or (m["result"] is None and (m["date"] or "") >= now[:10])):
            try:
                rc = get_components(f"{cfg['season_root']}/{comp['type']}/{comp['slug']}/poule-{m['_poule_ext']}/rencontre-{m['id']}/")
                e = rc["competitions---rencontre-salle"]["equipement"]
                venues[vid] = {"name": e["libelle"].strip(), "street": (e.get("rue") or "").strip(" ,"),
                               "zip": e.get("codePostal"), "city": e.get("ville"),
                               "lat": e.get("latitude"), "lng": e.get("longitude")}
            except Exception as err:  # noqa: BLE001 — une salle manquante ne bloque rien
                print(f"  salle {vid} non récupérée : {err}", file=sys.stderr)


def build_plateau(cfg, team, comp_data, venues):
    """Plateaux (U9, U11 non classés) : une poule par plateau, pas de classement."""
    comp = cfg["competitions"][team["competition"]]
    labels = team["libelles"]
    poules = comp_data["poules"]
    matches = []
    for r in comp_data["rencontres"]:
        l1, l2 = r["equipe1Libelle"], r["equipe2Libelle"]
        if l1 in labels:
            home, us, them = True, "1", "2"
        elif l2 in labels:
            home, us, them = False, "2", "1"
        else:
            continue
        s_us, s_them = to_int(r[f"equipe{us}Score"]), to_int(r[f"equipe{them}Score"])
        if not team.get("scores", True):
            s_us = s_them = None
        result = None
        if s_us is not None and s_them is not None:
            result = "V" if s_us > s_them else "D" if s_us < s_them else "N"
        poule = poules.get(r["pouleId"], {})
        matches.append({
            "id": r["ext_rencontreId"], "date": r["date"],
            "plateau": poule.get("phase", ""), "main": True, "home": home,
            "smuc": labels[r[f"equipe{us}Libelle"]],
            "opponent": r[f"equipe{them}Libelle"],
            "opponent_logo": logo(r.get(f"structure{them}Logo"), r.get(f"equipe{them}ShowLogo", "1")),
            "score_us": s_us, "score_them": s_them, "result": result,
            "ht_us": None, "ht_them": None,
            "venue": r.get("equipementId"),
            "url": f"{BASE}{cfg['season_root']}/{comp['type']}/{comp['slug']}/poule-{poule.get('ext')}/rencontre-{r['ext_rencontreId']}/",
            "_poule_ext": poule.get("ext"),
        })
    matches.sort(key=lambda m: (m["date"] or "9999", m["smuc"]))
    if not matches:
        raise RuntimeError(f"aucun plateau trouvé pour {team['slug']}")
    fetch_venues(cfg, comp, matches, venues, past=True)
    for m in matches:
        m.pop("_poule_ext", None)
    return {"slug": team["slug"], "name": team["name"], "short": team["short"], "mode": "plateau",
            "scores": team.get("scores", True),
            "poule_url": f"{BASE}{cfg['season_root']}/{comp['type']}/{comp['slug']}/equipe-{comp['any_equipe']}/",
            "standings": [], "rounds": {}, "matches": matches}


def fetch_match_sheets(data):
    """Feuilles de match : une seule fois par match joué, mises en cache (données d'équipe, sans noms)."""
    try:
        import fdme
    except ImportError:
        print("  pypdf absent : feuilles de match ignorées", file=sys.stderr)
        return
    out = DATA / "matchs"
    out.mkdir(exist_ok=True)
    for m in data["matches"]:
        if not (m["result"] and m["main"] and m.get("fdm")):
            continue
        f = out / f"{m['id']}.json"
        if f.exists():
            continue
        try:
            sheet = fdme.for_team(fdme.parse(fdme.download(m["fdm"])), m["home"])
            if sheet["us"]["goals"] != m["score_us"] or sheet["them"]["goals"] != m["score_them"]:
                raise ValueError("buts de la feuille différents du score officiel")
            write_json(f, sheet)
            print(f"  feuille de match {m['id']} OK")
        except Exception as err:  # noqa: BLE001 — une feuille manquante ne bloque rien
            print(f"  feuille de match {m['id']} non lue : {err}", file=sys.stderr)


def main():
    cfg = json.loads((ROOT / "config" / "teams.json").read_text(encoding="utf-8"))
    DATA.mkdir(exist_ok=True)
    venues = load_json(DATA / "venues.json", {})
    errors = []
    comp_cache = {}
    only = None
    if "--only" in sys.argv:
        only = set(sys.argv[sys.argv.index("--only") + 1].split(","))
    for team in cfg["teams"]:
        if only and team["slug"] not in only:
            continue
        try:
            key = team["competition"]
            if key not in comp_cache:
                comp_cache[key] = fetch_competition(cfg, cfg["competitions"][key])
            if team.get("mode") == "plateau":
                data = build_plateau(cfg, team, comp_cache[key], venues)
            else:
                data = build_team(cfg, team, comp_cache[key], venues)
            write_json(DATA / f"{team['slug']}.json", data)
            if team.get("mode") != "plateau":
                fetch_match_sheets(data)
            print(f"OK  {team['slug']}: {len(data['matches'])} matchs, {len(data['standings'])} équipes au classement")
        except Exception as e:  # noqa: BLE001
            errors.append(f"{team['slug']}: {e}")
            print(f"ERR {team['slug']}: {e} (dernières données conservées)", file=sys.stderr)
    write_json(DATA / "venues.json", dict(sorted(venues.items())))
    meta = load_json(DATA / "meta.json", {})
    meta["last_run"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not errors:
        meta["last_success"] = meta["last_run"]
    meta["errors"] = errors
    meta["requests"] = requests_made
    write_json(DATA / "meta.json", meta)
    print(f"{requests_made} requêtes FFHandball")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
