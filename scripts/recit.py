"""Récit court et fil du score à partir du déroulé de la feuille de match.

Ton collectif et factuel : aucun nom de joueur, aucune critique.
"""


def _mn(t):
    m = max(1, int(t) + 1)
    return f"{m}<sup>e</sup>" if m != 1 else "1<sup>re</sup>"


def split_halves(timeline, ht_us, ht_them):
    n = (ht_us or 0) + (ht_them or 0)
    return timeline[:n], timeline[n:]


def _runs(goals, base_us, base_them):
    """Plus longue série (même équipe qui marque d'affilée)."""
    best, cur, side, start = None, 0, None, None
    prev = (base_us, base_them)
    for t, u, h in goals:
        s = "us" if u > prev[0] else "them"
        if s == side:
            cur += 1
        else:
            side, cur, start = s, 1, t
        if not best or cur > best[0]:
            best = (cur, side, start, t)
        prev = (u, h)
    return best


def _half(goals, start, opp, label, final=False, result=None, total=None):
    if not goals:
        return []
    su, st = start
    eu, et = goals[-1][1], goals[-1][2]
    lines = []
    # 2. Le temps fort (calculé d'abord pour garder l'ordre chronologique)
    run = _runs(goals, su, st)
    t0 = goals[0][0]
    span = goals[-1][0] - t0 if len(goals) > 1 else 1
    early = [g for g in goals if g[0] <= t0 + span * 0.3] or goals[:1]
    run_first = bool(run and run[0] >= 3 and run[2] <= early[-1][0])
    def run_sentence():
        who = "le SMUC" if run[1] == "us" else opp
        when = (f"à la {_mn(run[2])} minute" if int(run[2]) == int(run[3])
                else f"entre la {_mn(run[2])} et la {_mn(run[3])} minute")
        return f"Temps fort pour {who} avec une série de {run[0]}-0 {when}."

    if run_first:
        lines.append(run_sentence())
        t, u, h = early[-1]
        if u > h:
            lines.append(f"Le SMUC mène {u}-{h} à la {_mn(t)} minute.")
        elif h > u:
            lines.append(f"{opp} mène {u}-{h} à la {_mn(t)} minute.")
        else:
            lines.append(f"Égalité {u}-{h} à la {_mn(t)} minute.")
    # 1. Le départ
    t, u, h = early[-1]
    d = (u - su) - (h - st)
    lead_at_start = su - st
    if run_first:
        pass
    elif not final:
        if d >= 2:
            lines.append(f"Le SMUC démarre fort : {u}-{h} à la {_mn(t)} minute.")
        elif d <= -2:
            lines.append(f"{opp} prend les devants : {u}-{h} à la {_mn(t)} minute.")
        else:
            lines.append(f"Début serré : {u}-{h} à la {_mn(t)} minute.")
    else:
        if d >= 2:
            lines.append(f"Le SMUC {'creuse l\'écart' if lead_at_start > 0 else 'réagit'} à la reprise : {u}-{h} à la {_mn(t)} minute.")
        elif d <= -2:
            lines.append(f"{opp} {'creuse l\'écart' if lead_at_start < 0 else 'réagit'} à la reprise : {u}-{h} à la {_mn(t)} minute.")
        else:
            lines.append(f"Après la pause, les deux équipes se rendent coup pour coup : {u}-{h} à la {_mn(t)} minute.")
    changes, lead = 0, None
    for _, u, h in goals:
        cur = "us" if u > h else "them" if h > u else lead
        if lead and cur != lead:
            changes += 1
        lead = cur
    leads = [u - h for _, u, h in goals]
    if run_first:
        pass
    elif run and run[0] >= 3:
        lines.append(run_sentence())
    elif changes >= 3:
        lines.append(f"Match très accroché, avec {changes} changements d'équipe en tête.")
    elif max(leads) >= 3:
        i = leads.index(max(leads))
        lines.append(f"Le SMUC compte jusqu'à {max(leads)} buts d'avance à la {_mn(goals[i][0])} minute.")
    else:
        lines.append("Les deux équipes restent au contact tout au long de la période.")
    # 3. La fin de période
    pu, pt = eu - su, et - st
    if not final:
        if eu > et:
            lines.append(f"À la pause, le SMUC mène {eu}-{et}.")
        elif eu < et:
            lines.append(f"À la pause, {opp} mène {eu}-{et}.")
        else:
            lines.append(f"Égalité parfaite à la pause, {eu}-{et}.")
    else:
        word = {"V": "Victoire", "D": "Défaite", "N": "Match nul"}[result]
        half = (f", deuxième période remportée {pu}-{pt}" if pu > pt else
                f", deuxième période à égalité {pu}-{pt}" if pu == pt else f", deuxième période {pu}-{pt}")
        lines.append(f"{word} {eu}-{et}{half}.")
    return lines


def _nb(lines):
    import re
    return [re.sub(r"(\d)-(\d)", "\\1\u2011\\2", x) for x in lines]


def story(sheet, m, opp):
    first, second = split_halves(sheet["timeline"], m.get("ht_us"), m.get("ht_them"))
    if m.get("ht_us") is None:
        return {"Le match": _nb(_half(sheet["timeline"], (0, 0), opp, "", final=True, result=m["result"]))}
    out = {"1<sup>re</sup> mi-temps": _nb(_half(first, (0, 0), opp, "1"))}
    out["2<sup>e</sup> mi-temps"] = _nb(_half(second, (m["ht_us"], m["ht_them"]), opp, "2", final=True, result=m["result"]))
    return out


def score_svg(sheet, m, width=600, height=170):
    tl = sheet["timeline"]
    end = max(tl[-1][0], 1)
    diffs = [0] + [u - h for _, u, h in tl]
    times = [0] + [t for t, _, _ in tl] + [end]
    diffs.append(diffs[-1])
    top = max(3, max(abs(x) for x in diffs))
    mid = height / 2
    k = (height / 2 - 14) / top
    X = lambda t: round(t / end * width, 1)
    Y = lambda d: round(mid - d * k, 1)
    pts = []
    for i in range(1, len(times)):
        pts.append(f"{X(times[i])},{Y(diffs[i - 1])}")
        pts.append(f"{X(times[i])},{Y(diffs[i])}")
    line = f"0,{Y(0)} " + " ".join(pts)
    area = f"M0,{mid} L{line.replace(' ', ' L')} L{width},{mid} Z"
    ht = ""
    if m.get("ht_us") is not None:
        n = m["ht_us"] + m["ht_them"]
        if 0 < n < len(tl):
            xt = X((tl[n - 1][0] + tl[n][0]) / 2)
            ht = (f'<line x1="{xt}" y1="6" x2="{xt}" y2="{height - 6}" class="g-ht"/>'
                  f'<text x="{xt + 6}" y="{height - 8}" class="g-lbl">mi-temps</text>')
    return (f'<svg class="graph" viewBox="0 0 {width} {height}" role="img" '
            f'aria-label="Écart au score au fil du match, de 0 à {diffs[-1]:+d}">'
            f'<clipPath id="up"><rect x="0" y="0" width="{width}" height="{mid}"/></clipPath>'
            f'<clipPath id="down"><rect x="0" y="{mid}" width="{width}" height="{mid}"/></clipPath>'
            f'<path d="{area}" class="g-up" clip-path="url(#up)"/><path d="{area}" class="g-down" clip-path="url(#down)"/>'
            f'<line x1="0" y1="{mid}" x2="{width}" y2="{mid}" class="g-zero"/>{ht}'
            f'<polyline points="{line}" class="g-line"/>'
            f'<text x="6" y="16" class="g-lbl">SMUC devant</text>'
            f'<text x="6" y="{height - 8}" class="g-lbl">Adversaire devant</text></svg>')
