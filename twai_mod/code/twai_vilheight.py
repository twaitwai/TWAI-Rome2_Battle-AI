"""twai_vilheight.py - VIL2g: village map tie-break by live heights. Step 3 of the map proof chain (owner 06.12.):
1. VIL2e main building culture, 2. VIL1/VIL2 deployment fit and defender block, 3. VIL2g live heights,
4. VIL2f movement through houses. A step only decides among the layouts the earlier steps left; it never overturns
a sure pick and never an unsure pick that is already set (it only logs whether the heights agree).

Research (Consentia, session 20261206_185149): the campaign ground under a village is flat, and the live unit height
minus the campaign ground equals the map's building height h (m.city.buildings[*]["h"]) almost exactly (slope 0.98,
offset -0.1 m). Predictor: median h of the buildings within VIL2G_R_M of a unit. The true layout (roman_minor_city_a =
greek_minor_city_c) fits with corr 0.97, slope 0.94, rmsFit 0.67 m at deployment; persian_a = egyptian_c has a
negative corr, the flat barbarian_c an offset 8 m off. Field battles never reached corr 0.35 on a relief map.

refine(r, models, live, setup, game_dir, fam, defenders, attackers, region, mem)   twai_village._loader hook, in the
    loader thread right after choose(): r is the loader result. Only when r has no map and no sure pick: the layouts
    still in play (VIL2e family rows, within VIL1B_SURE_MARGIN of the best, passing the pick rules, as VIL2f's
    candidates) are scored on the units' live heights. When exactly one layout is left it is taken: r["model"] set,
    sure "heights" only when VIL2e agrees (a main building family that holds the map), r["vil2f"]["cands"] pruned
    to it. With an unsure pick already set only a note is logged. r["vil2g"] holds the log line (twai_village.model
    logs it). Silent (no change, no line) on missing heights, a missing save frame, a flat or too small relief.
decide(cands, pts)   the pure rule: cands [{"model", "lay", "points"}], pts [(x, z, live minus campaign ground)].
ground(game_dir, setup, xs, zs)   campaign ground heights at the save's share (twai_battlemap LF), None on a miss.
Log prefix "VIL2g:". No tactician state (the loader result dict only)."""
import sys

VIL2G_ON = True
VIL2G_R_M = 20.0          # guessed (research): buildings within 20 m of a unit stand where the unit stands
VIL2G_HOUSES = 3          # guessed (research script): a unit counts as near the buildings with at least 3 of them in range
VIL2G_UNITS = 6           # guessed: at least 6 units near a layout's buildings at deployment (Consentia: 8 of 21)
VIL2G_RELIEF_M = 2.0      # guessed: the predicted h over those units spans at least 2 m (a flat map proves nothing)
VIL2G_CORR = 0.9          # guessed: match needs corr >= 0.9 (Consentia true map 0.97, field battles < 0.35)
VIL2G_SLOPE = (0.8, 1.2)  # guessed: match slope of live minus ground over predicted h (Consentia 0.94 to 0.98)
VIL2G_RMS_M = 1.0         # guessed: match rms after the offset at most 1 m (Consentia 0.67 at deployment)
VIL2G_OFFSET_M = 3.0      # guessed: a rival whose offset differs more than 3 m from the match is thrown out
VIL2G_BAD_CORR = 0.5      # guessed: a rival with relief and corr below 0.5 fails clearly (persian_a -0.6)


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def candidates(models, defenders, attackers, fam=None):
    """The layouts still in play after VIL2e and the deployment: one model per layout (the best of its copies), within
    VIL1B_SURE_MARGIN of the best row, passing the pick rules (the same rule as twai_vilmove.info, switch free)."""
    V = _V()
    rows = sorted(((V.fit(m, defenders, attackers), m) for m in models), key=lambda r: -r[0][0])
    if fam:
        rows = V.family_rows(rows, fam)[0]
    if not rows:
        return []
    best, out, seen = rows[0][0][0], [], set()
    for f, m in rows:
        lay = V.layout(m)
        if lay in seen or best - f[0] >= V.VIL1B_SURE_MARGIN:
            continue
        seen.add(lay)
        if V.rules_ok(f):
            out.append({"model": m, "lay": lay, "points": f[0]})
    return out


def _houses(m):
    """(n, 3) array of game x, z and h of the model's buildings with a height (cached on the model)."""
    import numpy as np
    g = m.__dict__.get("_vil2g_b")
    if g is None:
        S = sys.modules.get("twai_stadt") or __import__("twai_stadt")
        bs = [b for b in (getattr(getattr(m, "city", None), "buildings", None) or ()) if b.get("h") is not None]
        g = np.array([S.to_game(b["x"], b["y"]) + (float(b["h"]),) for b in bs]) if bs else np.zeros((0, 3))
        m.__dict__["_vil2g_b"] = g
    return g


def score(m, pts):
    """{"n", "spread", "off", "rms", "corr", "slope"} of one layout over the units near its buildings (n only when
    fewer than 2)."""
    import numpy as np
    g = _houses(m)
    p, y = [], []
    for x, z, r in pts:
        if len(g):
            s = np.hypot(g[:, 0] - x, g[:, 1] - z) <= VIL2G_R_M
            if s.sum() >= VIL2G_HOUSES:
                p.append(float(np.median(g[s, 2])))
                y.append(r)
    out = {"n": len(p)}
    if len(p) < 2:
        return out
    p, y = np.array(p), np.array(y)
    e = y - p
    off = float(np.median(e))
    flat = p.std() < 1e-6
    out.update(spread=float(p.max() - p.min()), off=off, rms=float(np.sqrt(np.mean((e - off) ** 2))),
               corr=None if flat or y.std() < 1e-6 else float(np.corrcoef(p, y)[0, 1]),
               slope=None if flat else float(np.polyfit(p, y, 1)[0]))
    return out


def _counts(sc):
    return sc["n"] >= VIL2G_UNITS and sc.get("spread", 0.0) >= VIL2G_RELIEF_M


def _match(sc):
    return (_counts(sc) and sc["corr"] is not None and sc["corr"] >= VIL2G_CORR and sc["slope"] is not None
            and VIL2G_SLOPE[0] <= sc["slope"] <= VIL2G_SLOPE[1] and sc["rms"] <= VIL2G_RMS_M)


def _out(c, mt):
    """Why rival c is thrown out against the matching layout mt, or None (it stays in play). A rival with fewer than
    VIL2G_UNITS units near its buildings cannot be scored and stays."""
    sc = c["sc"]
    if sc["n"] < VIL2G_UNITS:
        return None
    if abs(sc["off"] - mt["sc"]["off"]) > VIL2G_OFFSET_M:
        return "offset %.1f m" % sc["off"]
    if sc.get("spread", 0.0) >= VIL2G_RELIEF_M and sc["corr"] is not None and sc["corr"] < VIL2G_BAD_CORR:
        return "corr %.2f" % sc["corr"]
    return None


def _txt(sc):
    if sc["n"] < 2:
        return "%d units near" % sc["n"]
    return "%d units, relief %.1f m, corr %s, slope %s, offset %.1f m, rms %.2f m" % (
        sc["n"], sc["spread"], "-" if sc["corr"] is None else "%.2f" % sc["corr"],
        "-" if sc["slope"] is None else "%.2f" % sc["slope"], sc["off"], sc["rms"])


def decide(cands, pts):
    """(kept candidate, text) when the heights leave exactly one layout of at least two, else (None, why). Heights
    never confirm a flat map: the kept layout must match with relief."""
    if len(cands) < 2:
        return None, "fewer than two layouts in play"
    for c in cands:
        c["sc"] = score(c["model"], pts)
    ms = sorted((c for c in cands if _match(c["sc"])), key=lambda c: c["sc"]["rms"])
    if not ms:
        return None, "no layout matches the heights with relief"
    mt = ms[0]
    gone = [(c, _out(c, mt)) for c in cands if c is not mt]
    if any(w is None for _c, w in gone):
        return None, "more than one layout left"
    V = _V()
    return mt, "%s (%s); out: %s" % (V._short(mt["model"]), _txt(mt["sc"]), "; ".join(
        "%s (%s)" % (V._short(c["model"]), w) for c, w in gone))


def ground(game_dir, setup, xs, zs):
    """Campaign ground (m) at battle points from the battle map LF at the save's share (never the defender rule),
    None without a share, folder or height map."""
    if not game_dir or not isinstance(setup, dict) or not setup.get("share") or not setup.get("folder"):
        return None
    BM = sys.modules.get("twai_battlemap") or __import__("twai_battlemap")
    c = BM.centre_px(setup)
    if not c or c[2] != "file":
        return None
    w, _why = BM.read_window(game_dir, setup["folder"], c[0], c[1])
    if not w:
        return None
    return [float(v) for v in BM.heights(w[0], c[0], c[1], xs, zs, w[1], w[2])]


def refine(r, models, live, setup, game_dir, fam=None, defenders=(), attackers=(), region=None, mem=None):
    """twai_village._loader hook (see the module text). Never raises; changes r only when one layout is left."""
    if not VIL2G_ON or not isinstance(r, dict) or not models or not live or r.get("sure"):
        return
    try:
        V = _V()
        cands = candidates(models, defenders, attackers, fam)
        if len(cands) < 2:
            return
        gr = ground(game_dir, setup, [p[0] for p in live], [p[1] for p in live])
        if gr is None:
            return
        pts = [(x, z, a - g) for (x, z, a), g in zip(live, gr)]
        mt, txt = decide(cands, pts)
        if mt is None:
            return
        m, cur = mt["model"], r.get("model")
        if cur is not None:     # an unsure pick is never overturned: only a note
            r["vil2g"] = "VIL2g: the heights %s the pick %s: %s" % (
                "agree with" if V.layout(cur) == mt["lay"] else "disagree with", V._short(cur), txt)
            return
        sure = "heights" if fam and V.fam_in(V.family(m), fam) else None   # heights alone are never sure
        line = "VIL2g: village map %s from the heights, %s" % (txt, "sure (VIL2e agrees)" if sure else "not sure")
        if sure and V.VIL1B_ON and region and V.remember(mem, region, m):
            line += ", remembered for the region %s" % region
        vf = r.get("vil2f")
        if isinstance(vf, dict) and vf.get("cands"):
            vf["cands"] = [c for c in vf["cands"] if c.get("lay") == mt["lay"]]
        r["vil2g"] = line
        r["text"] = "%s, VIL2g: %s" % (r.get("text", ""), V._short(m))
        r["model"], r["sure"] = m, sure
    except Exception as ex:  # noqa
        r["vil2g"] = "VIL2g error: %s: %s (pick unchanged)" % (type(ex).__name__, ex)
