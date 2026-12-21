"""twai_throat.py - THR1 (player report, Attila siege): the riders ride through the spears that hold a gate and end up
inside the settlement (one on the wall archers, one idle on the capture point). Extends the existing spear rule
(twai_streets.Spread._cav_step: streets with enemy spears are closed for riders) and the SCV1 rider rules, no parallel system.
1. The gate throat (outside point, gate, first inner point) counts as closed for riders while an enemy spear unit stands
   within THR1_M of it, also under the SCV1 rider-army bypass (is_open and Spread._cav_step: the rider waits at its spot).
2. A kept rider that came from outside and is pulled away from spears (twai_scvspear.melee_out) is aimed back out through
   its entry when the away point lies inside, unless a refused spear stands on the way back (then the old point stays).
3. A rider in melee contact gets no street net move whose path comes closer to an enemy than it is now, or passes another
   enemy within THR1_NEAR_M (it keeps its melee). The melee_out and general pull-outs are safety orders: not touched.
4. A rider that halts inside for THR1_IDLE_S takes the nearest soft ground target (never an elevated or wall unit, never
   across spears), else rides back to the inner side of its gate.
Hooks: twai_siegecav.is_open, _ready, wait; twai_streets.Spread._cav_step. Switch THR1_ON, log prefix "THR1:", state
SiegeAttack._thr1. Every function never raises: an error gives the old behaviour."""
from twai_unitq import dist_pt as _d
from twai_unitq import mod_get as _mod
from twai_unitq import seg_dist as _seg
from twai_unitq import xz_pos as _p

THR1_ON = True        # switch (default on)
THR1_M = 15.0         # guessed: an enemy spear unit this near to the gate throat closes it for riders
THR1_NEAR_M = 10.0    # a rider in melee takes no move that passes this near to an enemy (it keeps its melee)
THR1_IDLE_S = 15      # guessed: a rider that halts inside this long gets a job (soft target or back to its gate)
THR1_STILL_M = 4.0    # ... it counts as idle while it stays within this of where it began to halt
THR1_AT_M = 25.0      # ... and it is "at its gate" within this of the gate's inner side
LBL = "THR1: "
SAY_S = 20            # a repeated line per key at most this often
SOFT = ("missile_inf", "javelin_inf", "missile_cav", "artillery")


def _mem(sa):
    m = getattr(sa, "_thr1", None)
    if not isinstance(m, dict):
        m = sa._thr1 = {"tick": {}, "closed": {}, "why": {}, "came": {}, "idle": {}, "said": {}, "n": {}}
    return m


def _say(sa, key, now, text):
    m = _mem(sa)
    last = m["said"].get(key)
    if last is None or now < last or now - last >= SAY_S:
        m["said"][key] = now
        sa.tac.log(LBL + text)


def _count(sa, key):
    n = _mem(sa)["n"]
    n[key] = n.get(key, 0) + 1


def _ground(tac, e):
    """A visible enemy on the ground that fights (no routing, no ship). The wall is judged by the caller."""
    return not e.get("routing") and e.get("visible") is not False and e.get("kind") != "ship"


def _is_spear(tac, e):
    return bool(_mod("twai_cavapproach").is_spear(tac, e))


def _on_wall(tac, e):
    """A wall unit for the targets: elevated, or (no height known) in the wall line distance rule. Never a target."""
    h = tac.elevated(e)
    return h is True or (h is None and bool(tac.foe_on_wall(e)))


def throat(sa, entry):
    """The gate throat as a point list: the outside point, the gate, the first inner point. [] when unknown."""
    pts = []
    if entry.get("outside"):
        pts.append(tuple(entry["outside"][:2]))
    pts.append(tuple(entry["pos"][:2]))
    pts.append(tuple(sa.inner_target(entry)[:2]))
    return [q for i, q in enumerate(pts) if i == 0 or _d(q, pts[i - 1]) > 0.5]


def _near_throat(pts, q):
    if len(pts) == 1:
        return _d(q, pts[0])
    return min(_seg(q, a, b) for a, b in zip(pts, pts[1:]))


def spears(sa, st, foes, entry):
    """The enemy spear units within THR1_M of the throat of entry. NOT through Spread.live: a unit that stands in the
    gate opening is often neither inside nor elevated. Only a wall unit (elevated) is left out."""
    tac = sa.tac
    pts = throat(sa, entry)
    out = []
    for e in foes:
        if not _ground(tac, e) or tac.elevated(e) is True or not _is_spear(tac, e):
            continue
        d = _near_throat(pts, _p(e))
        if d <= THR1_M:
            out.append((d, e))
    return [e for _d_, e in sorted(out, key=lambda t: (t[0], t[1]["id"]))]


def closed(sa, st, foes, entry):
    """True while the throat of entry is closed for riders (an enemy spear unit within THR1_M). Once per tick and gate."""
    if not THR1_ON or entry is None:
        return False
    try:
        m, now, name = _mem(sa), st["tick"], entry["name"]
        if m["tick"].get(name) == now:
            return m["closed"].get(name, False)
        sp = spears(sa, st, foes, entry)
        ok = bool(sp)
        why = "%s stands %.0f m from the throat" % (sp[0]["id"], _near_throat(throat(sa, entry), _p(sp[0]))) if sp else ""
        if m["closed"].get(name, False) != ok:
            sa.tac.log(LBL + ("%s is closed for the riders: spears %s within %.0f m of its throat" % (
                name, ", ".join(e["id"] for e in sp), THR1_M) if ok else "%s: no spears in the throat, open for the riders again" % name))
            _count(sa, "closed" if ok else "reopened")
        m["closed"][name], m["tick"][name], m["why"][name] = ok, now, why
        return ok
    except Exception:  # noqa
        return False


def reason(sa, entry):
    return _mem(sa)["why"].get(entry["name"], "")


def block(sa, st, u, foes, entry, add):
    """Spread._cav_step, a rider outside (it rides through the throat): True when the throat is closed and the rider got
    its wait order (spot outside, the gate given back). Never raises."""
    if not THR1_ON or entry is None:
        return False
    try:
        if not closed(sa, st, foes, entry):
            return False
        _mod("twai_siegecav").wait(sa, st, u, entry, add, "THR1: " + reason(sa, entry), foes)
        _count(sa, "block")
        return True
    except Exception:  # noqa
        return False


def note(sa, st, riders, entry):
    """SiegeAttack riders (siegecav._ready, every tick): a rider seen outside the walls came from outside."""
    if not THR1_ON or entry is None:
        return
    try:
        c = sa.tac.city
        for u in riders:
            if c.is_inside(u["x"], u["z"]) is not True:
                _mem(sa)["came"][u["id"]] = entry["name"]
    except Exception:  # noqa
        pass


def fix_out(sa, st, u, mo, entry):
    """siegecav._ready: mo = (away point, spear ids) of twai_scvspear.melee_out. A rider that came from outside (or stands
    outside) whose away point lies inside is aimed out through its entry to its spot instead, unless a refused spear stands
    between it and that way out (it would ride back through the same spears: the old point stays). Returns mo."""
    if not THR1_ON or mo is None or entry is None:
        return mo
    try:
        tac, c, uid, now = sa.tac, sa.tac.city, u["id"], st["tick"]
        outside = c.is_inside(u["x"], u["z"]) is not True
        if not (outside or uid in _mem(sa)["came"]) or c.is_inside(mo[0][0], mo[0][1]) is not True:
            return mo
        goal = _mod("twai_siegecav").spot(sa, entry, uid, u)
        way = [_p(u), tuple(sa.inner_target(entry)[:2]), tuple(entry["pos"][:2]), tuple(goal)]
        by = st.get("by_id") or {}
        sp = [by[i] for i in mo[1] if i in by]
        d0 = _d(_p(u), goal)
        hit = [e for e in sp if _d(_p(e), goal) < d0 and min(_seg(_p(e), a, b) for a, b in zip(way, way[1:])) <= THR1_NEAR_M]
        if hit:
            _say(sa, ("fixblock", uid), now, "%s came from outside, but %s stands on the way back out through %s: the old "
                  "away point stays" % (uid, hit[0]["id"], entry["name"]))
            return mo
        _count(sa, "out")
        _say(sa, ("fixout", uid), now, "%s came from outside: out through %s to (%.0f, %.0f), not into the settlement" % (
            uid, entry["name"], goal[0], goal[1]))
        return (tuple(goal), mo[1])
    except Exception:  # noqa
        return mo


def guard_add(sa, st, foes, add):
    """Spread._cav_step: add wrapped. A single rider's street net move in melee contact (an enemy within
    twai_siegecav.SCV1_MELEE_M) is replaced by the melee keep when its path comes closer to an enemy than the rider is now
    or passes another enemy within THR1_NEAR_M. Orders of other writers (melee_out, general pull-outs) are not wrapped."""
    if not THR1_ON:
        return add
    tac, by = sa.tac, st.get("by_id") or {}
    SC = _mod("twai_siegecav")

    def add2(g, why):
        try:
            u = by.get(g["units"][0]) if g.get("task") == "move" and len(g.get("units") or ()) == 1 else None
            if u is not None and u.get("kind") == "cav":
                en = [e for e in foes if _ground(tac, e) and tac.elevated(e) is not True]
                touch = {e["id"] for e in en if _d(_p(u), _p(e)) <= SC.SCV1_MELEE_M}
                if touch:
                    way = [_p(u)] + [tuple(q) for q in (g.get("waypoints") or [])] + [tuple(g["to"])]
                    for e in en:
                        dm = min(_seg(_p(e), a, b) for a, b in zip(way, way[1:])) if len(way) > 1 else 99.0
                        if dm <= THR1_NEAR_M and (e["id"] not in touch or dm < _d(_p(u), _p(e)) - 1.0):
                            _say(sa, ("keep", u["id"]), st["tick"], "%s is in melee with %s: no move past %s (%.0f m), it "
                                 "keeps its melee" % (u["id"], ", ".join(sorted(touch)), e["id"], dm))
                            _count(sa, "keep")
                            return add({"name": g.get("name") or "Cavalry %s" % u["id"], "units": [u["id"]], "task": "keep"},
                                       "THR1: keeps its melee, no way through the enemy")
        except Exception:  # noqa
            pass
        return add(g, why)
    return add2


def idle(sa, st, u, entry, add, foes, why=""):
    """siegecav.wait, a rider halts inside: after THR1_IDLE_S at one place (no enemy in melee range) it attacks the
    nearest soft ground target (missiles, javelins, artillery, the general; never a wall unit, never across a spear), else
    it rides back to the inner side of its gate. True when it got an order. Never raises."""
    if not THR1_ON or entry is None:
        return False
    try:
        tac, c, now, uid = sa.tac, sa.tac.city, st["tick"], u["id"]
        m, here = _mem(sa), _p(u)
        en = [e for e in foes if _ground(tac, e) and tac.elevated(e) is not True]
        rec = m["idle"].get(uid)
        busy = any(_d(here, _p(e)) <= _mod("twai_siegecav").SCV1_MELEE_M for e in en)
        if rec is None or now < rec[1] or now - rec[1] > _mod("twai_gamespeed").window(tac, 5, now) \
                or _d(here, rec[2]) > THR1_STILL_M or busy:
            m["idle"][uid] = (now, now, here)
            return False
        m["idle"][uid] = (rec[0], now, rec[2])
        if now - rec[0] < THR1_IDLE_S:
            return False
        sp = [e for e in en if _is_spear(tac, e)]
        soft = [e for e in en if not _on_wall(tac, e) and not _is_spear(tac, e) and (e.get("general") or tac.foe_role(e) in SOFT)
                and all(_seg(_p(s), here, _p(e)) > THR1_NEAR_M for s in sp)]
        name = "Cavalry %s" % uid
        if soft:
            e = min(soft, key=lambda t: (_d(here, _p(t)), t["id"]))
            add({"name": name, "units": [uid], "task": "attack", "target": e["id"], "run": True, "on_target_lost": "halt"},
                "THR1: idle inside, attacks the soft target %s" % e["id"])
            _say(sa, ("idle", uid), now, "%s was idle %d s inside (%s): attacks %s" % (uid, now - rec[0], why, e["id"]))
            _count(sa, "soft")
        else:
            to = tuple(sa.inner_target(entry)[:2])
            if _d(here, to) <= THR1_AT_M:
                return False
            add(_mod("twai_cavapproach")._move(name, uid, to), "THR1: idle inside, no soft target: back to its gate")
            _say(sa, ("idle", uid), now, "%s was idle %d s inside (%s), no soft target: back to %s" % (
                uid, now - rec[0], why, entry["name"]))
            _count(sa, "gate")
        m["idle"].pop(uid, None)
        return True
    except Exception:  # noqa
        return False
