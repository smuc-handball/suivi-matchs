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
        when = (f"autour de la {_mn(run[2])} minute" if int(run[3]) - int(run[2]) <= 1
                else f"entre la {_mn(run[2])} et la {_mn(run[3])} minute")
        return f"Temps fort : {who} enchaîne {run[0]} buts d'affilée {when}."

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


def score_svg(sheet, m, opp="Adversaire", width=600, height=230):
    """Deux courbes : le score du SMUC et celui de l'adversaire, minute par minute."""
    tl = sheet["timeline"]
    last = tl[-1][0]
    end = next((d for d in (40, 50, 60) if last <= d + 0.5), round(last))  # durée réglementaire : 2×20, 2×25 ou 2×30
    top = max(tl[-1][1], tl[-1][2], 1)
    L, R, T, B = 34, 104, 12, 26
    W, H = width - L - R, height - T - B
    X = lambda t: round(L + t / end * W, 1)
    Y = lambda v: round(T + H - v / top * H, 1)

    def steps(idx):
        pts, prev = [f"{X(0)},{Y(0)}"], 0
        for t, u, h in tl:
            v = u if idx == 1 else h
            if v != prev:
                pts += [f"{X(t)},{Y(prev)}", f"{X(t)},{Y(v)}"]
                prev = v
        pts.append(f"{X(end)},{Y(prev)}")
        return " ".join(pts)

    grid = []
    step = 10 if top > 25 else 5
    for v in range(0, top + 1, step):
        grid.append(f'<line x1="{L}" y1="{Y(v)}" x2="{L + W}" y2="{Y(v)}" class="g-grid"/>'
                    f'<text x="{L - 6}" y="{Y(v) + 4}" class="g-lbl" text-anchor="end">{v}</text>')
    half = end / 2
    for t in (0, half, end):
        grid.append(f'<text x="{X(t)}" y="{height - 6}" class="g-lbl" text-anchor="middle">{int(t)} min</text>')
    ht = ""
    if m.get("ht_us") is not None:
        xh = X(half)
        ht = (f'<line x1="{xh}" y1="{T}" x2="{xh}" y2="{T + H}" class="g-ht"/>'
              f'<text x="{xh + 6}" y="{T + 12}" class="g-lbl">Mi-temps {m["ht_us"]}-{m["ht_them"]}</text>')
    fu, fh = tl[-1][1], tl[-1][2]
    yu, yh = Y(fu), Y(fh)
    if abs(yu - yh) < 18:
        mid = (yu + yh) / 2
        yu, yh = (mid - 9, mid + 9) if fu >= fh else (mid + 9, mid - 9)
    opp_short = opp if len(opp) <= 13 else opp[:12] + "…"
    return (f'<svg class="graph" viewBox="0 0 {width} {height}" role="img" '
            f'aria-label="Évolution du score : SMUC {fu}, {opp} {fh}">'
            f'{"".join(grid)}{ht}'
            f'<polyline points="{steps(2)}" class="g-them"/><polyline points="{steps(1)}" class="g-us"/>'
            f'<text x="{L + W + 6}" y="{yu + 5}" class="g-end g-end-us">{fu} SMUC</text>'
            f'<text x="{L + W + 6}" y="{yh + 5}" class="g-end">{fh} {opp_short}</text></svg>')
