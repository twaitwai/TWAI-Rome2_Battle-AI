"""twai_vilmove.py - VIL2f: village map proof by movement. Once units move they follow the streets (owner 06.12.): a
map on which units clearly walk through houses is the wrong map. Last step of the map proof chain (owner 06.12.):
1. VIL2e main building culture, 2. VIL1/VIL2 deployment fit and defender block, 3. VIL2g live heights (twai_vilheight),
4. VIL2f movement through houses. It never overturns a sure earlier step and never takes a layout VIL2e excluded.

info(models, defenders, attackers, fam, region, mem)   twai_village.choose hook: the candidate layouts of the pick
    (family rows of VIL2e, within VIL1B_SURE_MARGIN of the best, passing the pick rules), region and memory file.
step(tac, st, s)   twai_village.groups hook (each tick after the deployment): counts clear house walks.
    Undecided tie: a layout with a clear walk drops out; when exactly one layout of at least two is left it is taken
    (sure "movement", remembered for the region as VIL1b does) and the village groups start with it, unless a unit
    is already in contact (then only logged and remembered for the next battle in the region).
    A chosen map (sure, region recall or an unsure pick such as VIL2e's): never switched mid-battle; a clear walk is
    logged once and the region memory of that map dropped, so the next battle picks again.
A clear walk: a unit (either side, alive, not routing, no ship) that moved VIL2F_MOVED_M from where it was first
seen stands at least VIL2F_DEEP_M inside a house block for VIL2F_TICKS ticks in a row. A layout is wrong after
VIL2F_UNITS different units with a clear walk or one unit VIL2F_SOLO_TICKS ticks in a row. Checks stop once decided
or VIL2F_MAX_S after the first tick. State: tac._vil2f. Log prefix "VIL2f:"."""
import json
import os
import sys

VIL2F_ON = True
VIL2F_DEEP_M = 8.0        # guessed: house outlines and unit positions are not exact; 8 m inside is no edge graze
VIL2F_TICKS = 3           # guessed: 3 ticks (about 3 s) in a row; one tick can be a path finding corner cut
VIL2F_UNITS = 2           # guessed: two different units with a clear walk make a layout wrong (one can be a glitch)
VIL2F_SOLO_TICKS = 6      # guessed: one unit deep in a house this many ticks in a row is enough on its own
VIL2F_MAX_S = 120.0       # guessed: the first two minutes of movement decide; later the battle is in the streets
VIL2F_MOVED_M = 10.0      # guessed: a unit counts only after it moved this far (its deployment spot was judged by the pick)
VIL2F_LATE_M = 50.0       # guessed: the village groups start late only while no own unit has a foe this close (contact)
VIL2F_SKIP_KINDS = ("ship",)   # units that do not walk the streets


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def _st(tac):
    g = tac.__dict__.get("_vil2f")
    if g is None:
        g = tac.__dict__["_vil2f"] = {"t0": None, "tick": None, "done": False, "first": {}, "last": {},
                                      "streak": {}, "walkers": {}, "solo": {}, "dropped": {}}
    return g


def info(models, defenders, attackers, fam=None, region=None, mem=None):
    """choose hook: {"cands": [{"model", "lay", "points"}], "region", "mem"} or None (switch off, error). One model
    per layout (the best of its copies); only layouts that pass the pick rules within VIL1B_SURE_MARGIN of the best."""
    if not VIL2F_ON or not models:
        return None
    try:
        V = _V()
        rows = sorted(((V.fit(m, defenders, attackers), m) for m in models), key=lambda r: -r[0][0])
        if fam:
            rows = V.family_rows(rows, fam)[0]     # VIL2e: a layout it excluded is never a candidate
        best = rows[0][0][0]
        cands, seen = [], set()
        for f, m in rows:
            lay = V.layout(m)
            if lay in seen or best - f[0] >= V.VIL1B_SURE_MARGIN:
                continue
            seen.add(lay)
            if V.rules_ok(f):
                cands.append({"model": m, "lay": lay, "points": f[0]})
        return {"cands": cands, "region": region, "mem": mem}
    except Exception:  # noqa
        return None


def depth(m, p):
    """Metres p lies inside a house block of m (the deepest), 0.0 outside every house. Only blocks whose box shrunk
    by VIL2F_DEEP_M holds p are tested (point in polygon, then distance to the outline)."""
    V = _V()
    x, z = p
    k = VIL2F_DEEP_M
    best = 0.0
    for x0, x1, z0, z1, poly in m.houses:
        if not (x0 + k <= x <= x1 - k and z0 + k <= z <= z1 - k) or not V._pip(x, z, poly):
            continue
        d = min(V._segd(p, poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly)))
        best = max(best, d)
    return best


def forget(path, region, m):
    """Drop the region memory of map m (only when it names m; written atomically). True when dropped."""
    if not path or not region or m is None:
        return False
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return False
    old = d.get(region) if isinstance(d, dict) else None
    if not isinstance(old, dict) or (old.get("tile"), old.get("size")) != (m.tile, m.size):
        return False
    del d[region]
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def _wrong(g, lay):
    return len(g["walkers"].get(lay, ())) >= VIL2F_UNITS or g["solo"].get(lay, 0) >= VIL2F_SOLO_TICKS


def _why(g, lay):
    w = sorted(g["walkers"].get(lay, ()))
    return "%d unit%s deep in its houses (%s), longest %d ticks" % (
        len(w), "" if len(w) == 1 else "s", ", ".join(w) or "-", g["solo"].get(lay, 0))


def _count(tac, st, g, watch):
    """One tick: streaks of every moved unit in the houses of the watched (layout, model) pairs."""
    V = _V()
    seen = set()
    for u in st.get("units") or []:
        uid = u.get("id")
        if not uid or not V._alive(u) or u.get("kind") in VIL2F_SKIP_KINDS:
            continue
        p = V._pos(u)
        first = g["first"].setdefault(uid, p)
        if V._d(p, first) < VIL2F_MOVED_M:
            continue
        seen.add(uid)
        last = g["last"].get(uid)
        if last is None or V._d(last[0], p) > 1.0:       # only units that moved since the last tick are tested again
            last = g["last"][uid] = (p, {lay: depth(m, p) >= VIL2F_DEEP_M for lay, m in watch})
        for lay, m in watch:
            if lay not in last[1]:
                last[1][lay] = depth(m, p) >= VIL2F_DEEP_M
            k = (lay, uid)
            g["streak"][k] = g["streak"].get(k, 0) + 1 if last[1][lay] else 0
            n = g["streak"][k]
            if n >= VIL2F_TICKS:
                g["walkers"].setdefault(lay, set()).add(uid)
            g["solo"][lay] = max(g["solo"].get(lay, 0), n)
    for k in list(g["streak"]):
        if k[1] not in seen:
            g["streak"][k] = 0                            # routing, dead or back at its start: the row breaks


def _contact(tac, st):
    V = _V()
    try:
        own, foes = tac.own(st), tac.foes(st)
    except Exception:  # noqa
        return False
    return any(V._d(V._pos(u), V._pos(e)) <= VIL2F_LATE_M for u in own for e in foes)


def step(tac, st, s):
    """twai_village.groups hook, once per tick after the deployment. Never raises."""
    if not VIL2F_ON:
        return
    try:
        _step(tac, st, s)
    except Exception as ex:  # noqa
        _st(tac)["done"] = True
        tac.log("VIL2f error: %s: %s (the movement check stops)" % (type(ex).__name__, ex))


def _step(tac, st, s):
    ld = s.get("load")
    vf = ld.get("vil2f") if isinstance(ld, dict) else None
    g = _st(tac)
    if not vf or g["done"]:
        return
    now = st.get("tick") or 0
    if g["tick"] == now:
        return
    g["tick"] = now
    g["t0"] = now if g["t0"] is None else g["t0"]
    V = _V()
    chosen = ld.get("model")
    if chosen is not None:
        watch = [(V.layout(chosen), chosen)]
    else:
        if len(vf["cands"]) < 2:
            g["done"] = True                              # no tie among maps that pass the rules: nothing to resolve
            return
        watch = [(c["lay"], c["model"]) for c in vf["cands"] if c["lay"] not in g["dropped"]]
    if now - g["t0"] > VIL2F_MAX_S:
        g["done"] = True
        if chosen is None:
            tac.log("VIL2f: %d layouts still tied after %.0f s of movement (%s), no village map" % (
                len(watch), VIL2F_MAX_S, ", ".join(V._short(m) for _l, m in watch)))
        return
    _count(tac, st, g, watch)
    if chosen is not None:
        lay = watch[0][0]
        if _wrong(g, lay):
            g["done"] = True
            gone = forget(vf.get("mem"), vf.get("region"), chosen)
            tac.log("VIL2f: map %s looks wrong (%s), kept for this battle%s" % (
                V._short(chosen), _why(g, lay),
                ", the region memory of %s dropped" % vf.get("region") if gone else ""))
        return
    for lay, m in watch:
        if _wrong(g, lay):
            g["dropped"][lay] = _why(g, lay)
            tac.log("VIL2f: layout of %s dropped, %s" % (V._short(m), g["dropped"][lay]))
    left = [c for c in vf["cands"] if c["lay"] not in g["dropped"]]
    if not left:
        g["done"] = True
        tac.log("VIL2f: every tied layout had a clear house walk, no village map")
    elif len(left) == 1:
        g["done"] = True
        m = left[0]["model"]
        txt = "VIL2f: village map %s from the movement (%d other layout%s with a clear house walk)" % (
            V._short(m), len(g["dropped"]), "" if len(g["dropped"]) == 1 else "s")
        if V.VIL1B_ON and vf.get("region") and V.remember(vf.get("mem"), vf.get("region"), m):
            txt += ", remembered for the region %s" % vf.get("region")
        if _contact(tac, st):
            tac.log(txt + "; units already in contact: the village groups do not start late")
            return
        ld["model"], ld["sure"], ld["lead"] = m, "movement", None
        ld["text"] = "%s, VIL2f: %s" % (ld.get("text", ""), V._short(m))
        tac.log(txt + "; the village groups start now")
