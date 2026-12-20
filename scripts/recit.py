"""Récit court, titre et fil du score à partir du déroulé de la feuille de match.

Ton collectif et factuel : aucun nom de joueur, aucune critique.
Chaque phrase du récit porte la minute à laquelle elle se rapporte, pour placer
un repère numéroté au même endroit sur le graphique.
"""
import re


def _mn(t):
    m = max(1, int(t) + 1)
    return f"{m}<sup>e</sup>" if m != 1 else "1<sup>re</sup>"


def _nb(text):
    """Scores insécables : « 22‑18 » ne se coupe pas en fin de ligne."""
    return re.sub(r"(\d)-(\d)", "\\1\u2011\\2", text)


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


def _half(goals, start, opp, final=False, result=None):
    """Trois moments : [(texte, minute)]."""
    if not goals:
        return []
    su, st = start
    eu, et = goals[-1][1], goals[-1][2]
    items = []
    run = _runs(goals, su, st)
    t0 = goals[0][0]
    span = goals[-1][0] - t0 if len(goals) > 1 else 1
    early = [g for g in goals if g[0] <= t0 + span * 0.3] or goals[:1]
    run_first = bool(run and run[0] >= 3 and run[2] <= early[-1][0])

    def run_item():
        who = "le SMUC" if run[1] == "us" else opp
        when = (f"autour de la {_mn(run[2])} minute" if int(run[3]) - int(run[2]) <= 1
                else f"entre la {_mn(run[2])} et la {_mn(run[3])} minute")
        return (f"Temps fort : {who} enchaîne {run[0]} buts d'affilée {when}.", run[3])

    t, u, h = early[-1]
    if run_first:
        items.append(run_item())
        if u > h:
            items.append((f"Le SMUC mène {u}-{h} à la {_mn(t)} minute.", t))
        elif h > u:
            items.append((f"{opp} mène {h}-{u} à la {_mn(t)} minute.", t))
        else:
            items.append((f"Égalité {u}-{h} à la {_mn(t)} minute.", t))
    else:
        d = (u - su) - (h - st)
        lead_at_start = su - st
        if not final:
            if d >= 2:
                txt = f"Le SMUC démarre fort : {u}-{h} à la {_mn(t)} minute."
            elif d <= -2:
                txt = f"{opp} prend les devants : {h}-{u} à la {_mn(t)} minute."
            else:
                txt = f"Début serré : {u}-{h} à la {_mn(t)} minute."
        else:
            if d >= 2:
                verb = "creuse l'écart" if lead_at_start > 0 else "réagit"
                txt = f"Le SMUC {verb} à la reprise : {u}-{h} à la {_mn(t)} minute."
            elif d <= -2:
                verb = "creuse l'écart" if lead_at_start < 0 else "réagit"
                txt = f"{opp} {verb} à la reprise : {h}-{u} à la {_mn(t)} minute."
            else:
                txt = f"Après la pause, les deux équipes se rendent coup pour coup : {u}-{h} à la {_mn(t)} minute."
        items.append((txt, t))
        changes, lead = 0, None
        for _, gu, gh in goals:
            cur = "us" if gu > gh else "them" if gh > gu else lead
            if lead and cur != lead:
                changes += 1
            lead = cur
        leads = [gu - gh for _, gu, gh in goals]
        if run and run[0] >= 3:
            items.append(run_item())
        elif changes >= 3:
            items.append((f"Match très accroché, avec {changes} changements d'équipe en tête.", goals[len(goals) // 2][0]))
        elif max(leads) >= 3:
            i = leads.index(max(leads))
            items.append((f"Le SMUC compte jusqu'à {max(leads)} buts d'avance à la {_mn(goals[i][0])} minute.", goals[i][0]))
        else:
            items.append(("Les deux équipes restent au contact tout au long de la période.", goals[len(goals) // 2][0]))
    pu, pt = eu - su, et - st
    tend = goals[-1][0]
    if not final:
        if eu > et:
            items.append((f"À la pause, le SMUC mène {eu}-{et}.", tend))
        elif eu < et:
            items.append((f"À la pause, {opp} mène {et}-{eu}.", tend))
        else:
            items.append((f"Égalité parfaite à la pause, {eu}-{et}.", tend))
    else:
        word = {"V": "Victoire", "D": "Défaite", "N": "Match nul"}[result]
        half = (f", deuxième période remportée {pu}-{pt}" if pu > pt else
                f", deuxième période à égalité {pu}-{pt}" if pu == pt else f", deuxième période {pu}-{pt}")
        items.append((f"{word} {eu}-{et}{half}.", tend))
    return items


def story(sheet, m, opp):
    """{titre de période: [(texte, minute, numéro)]} avec une numérotation continue."""
    first, second = split_halves(sheet["timeline"], m.get("ht_us"), m.get("ht_them"))
    if m.get("ht_us") is None:
        parts = {"Le match": _half(sheet["timeline"], (0, 0), opp, final=True, result=m["result"])}
    else:
        parts = {"1<sup>re</sup> mi-temps": _half(first, (0, 0), opp),
                 "2<sup>e</sup> mi-temps": _half(second, (m["ht_us"], m["ht_them"]), opp, final=True, result=m["result"])}
    n, out = 0, {}
    for k, items in parts.items():
        out[k] = []
        for txt, t in items:
            n += 1
            out[k].append((_nb(txt), t, n))
    return out


def headline(sheet, m, opp):
    """Le titre du match, en une ligne."""
    tl = sheet["timeline"]
    diff = m["score_us"] - m["score_them"]
    n = len(tl)
    settled = tl[max(2, n // 6):]  # on ignore les tout premiers buts
    worst = min((u - h for _, u, h in settled), default=0)
    best = max((u - h for _, u, h in settled), default=0)
    worst_t = next((t for t, u, h in settled if u - h == worst), 0)
    best_t = next((t for t, u, h in settled if u - h == best), 0)
    half = (tl[-1][0] or 1) / 2
    if m["result"] == "V":
        if worst <= -5:
            return f"Remontada du SMUC face à {opp}"
        if worst <= -2:
            when = "en seconde période" if worst_t > half else "après un début difficile"
            return f"Le SMUC renverse la situation face à {opp} {when}"
        if m.get("ht_us") is not None and m["ht_us"] < m["ht_them"]:
            return f"Le SMUC fait la différence en deuxième période face à {opp}"
        if diff >= 10:
            return f"Large victoire du SMUC face à {opp}"
        if worst >= 0 and diff >= 5:
            return f"Victoire maîtrisée de bout en bout face à {opp}"
        if diff <= 3:
            return f"Le SMUC s'impose au bout d'un match serré face à {opp}"
        return f"Le SMUC s'impose face à {opp}"
    if m["result"] == "N":
        return f"Match nul face à {opp} après un duel accroché"
    if best >= 2:
        return f"Le SMUC s'incline face à {opp} après avoir mené"
    if diff >= -3:
        return f"Défaite au bout d'un match serré face à {opp}"
    if diff <= -10:
        return f"{opp} trop fort pour le SMUC"
    return f"Le SMUC s'incline face à {opp}"


def difference(sheet, result):
    """Où le match s'est joué, d'après les chiffres d'équipe."""
    if result == "N":
        return ""
    u, t = sheet["us"], sheet["them"]
    sign = 1 if result == "V" else -1  # on cherche ce qui a profité au vainqueur
    tu, tt = u["goals"] + u["missed"], t["goals"] + t["missed"]
    eu = u["goals"] / tu if tu else 0
    et = t["goals"] / tt if tt else 0
    cands = []
    if tu and tt:
        cands.append(((tu - tt) / max(tu, tt) * sign, f"au volume de tirs ({tu} contre {tt})" if sign > 0
                      else f"au volume de tirs ({tt} contre {tu})"))
        cands.append(((eu - et) * sign, f"à l'efficacité au tir ({round(100 * eu)} % contre {round(100 * et)} %)" if sign > 0
                      else f"à l'efficacité au tir ({round(100 * et)} % contre {round(100 * eu)} %)"))
    su, sh = u["saves"], t["saves"]
    if su + sh:
        cands.append(((su - sh) / max(su, sh) * sign * 0.8, f"dans les buts ({su} arrêts contre {sh})" if sign > 0
                      else f"dans les buts ({sh} arrêts contre {su})"))
    xu, xt = u["two_min"], t["two_min"]
    if abs(xu - xt) >= 2:
        cands.append(((xt - xu) / max(xu, xt, 1) * sign * 0.25, f"sur la discipline ({xu} exclusion{'s' if xu > 1 else ''} contre {xt})" if sign > 0
                      else f"sur la discipline ({xt} exclusion{'s' if xt > 1 else ''} contre {xu})"))
    score, txt = max(cands, default=(0, ""))
    if score <= 0.08:
        return ""
    return _nb(f"La différence s'est faite {txt}.")


def score_svg(sheet, m, opp="Adversaire", marks=(), width=600, height=230):
    """Deux courbes (SMUC / adversaire) et des repères numérotés reliés au récit."""
    tl = sheet["timeline"]
    last = tl[-1][0]
    end = next((d for d in (40, 50, 60) if last <= d + 0.5), round(last))  # durée réglementaire
    top = max(tl[-1][1], tl[-1][2], 1)
    L, R, T, B = 34, 104, 14, 26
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

    def us_at(t):
        v = 0
        for gt, u, _ in tl:
            if gt <= t + 1e-6:
                v = u
        return v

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
              f'<text x="{xh + 6}" y="{T + 12}" class="g-lbl">Mi-temps {(str(m["ht_us"]) + "-" + str(m["ht_them"])) if m["home"] else (str(m["ht_them"]) + "-" + str(m["ht_us"]))}</text>')
    dots = []
    for t, n in marks:
        cx, cy = X(min(t, end)), Y(us_at(t))
        dots.append(f'<g class="g-mark"><circle cx="{cx}" cy="{cy - 14}" r="9"/>'
                    f'<text x="{cx}" y="{cy - 10}" text-anchor="middle">{n}</text></g>')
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
            f'{"".join(dots)}'
            f'<text x="{L + W + 6}" y="{yu + 5}" class="g-end g-end-us">{fu} SMUC</text>'
            f'<text x="{L + W + 6}" y="{yh + 5}" class="g-end">{fh} {opp_short}</text></svg>')
