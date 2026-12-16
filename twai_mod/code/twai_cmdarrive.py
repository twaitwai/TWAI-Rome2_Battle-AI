"""twai_cmdarrive.py - an "arrival" enemy group on the board (the CMD1 fix of 15.12., no own ID; game test 20261215_083702, village battle).

Why: the player's relief army (E1.21 to E1.40, ahead of 20 units) showed up at about (-950, -400) between 08:41:02 and
08:41:47, 600 m from the enemy units already there. The first CMD line that named any of them came at 08:43:09 (a VIS1
line), LF2 said "no flank or rear threat taken" five times, and CMD1 only knew left, centre and right: the newcomers were
nothing but a few more enemy units in a lateral band, their power added to a sector sum, no word that a second army was
coming, how strong it was or who could meet it. A1.8 was hit by E1.32 and E1.39, E1.40 of that group and routed.

What (switch CMD1A_ON, one call in twai_command.build, field battles with CMD1): from the known enemy view (twai_enemyview:
visible units, hidden shooters, ghosts at the last seen spot) the living enemy units are grouped (single link,
ARRIVE_LINK_M = CMD3_COVER_M, 150 m, the width of a unit gap CMD3 already treats as "close"). A group of at least
ARRIVE_MIN (3, "several units") that is not the enemy army is an ARRIVAL when
  apart:   its nearest unit is at least ARRIVE_APART_M (250 m = LF2_NEAR_M, the reach of a line 1 reaction) from every
           unit of the army, or
  behind / beside: its centre is behind the own line 1 front or beyond its ends (LF2_BEHIND_M 10 m, LF2_SIDE_M 20 m, the
           LF2 flank and rear rule) and at most ARRIVE_NEAR_M (400 m) from an own unit.
The army is the group that holds the army of the tick before (most shared units), the first time the group nearest to an
own unit. A labelled arrival keeps its units (and its id "arr1") for ARRIVE_KEEP_S (60 s) after it stops being apart: when
it merges into the army it does not vanish in one tick (the groups were 120 m apart 220 s later).
board["arrival"] = [{id, units, pos [x, z], dist (m to the nearest own unit), sector (of that own unit), power (tac.power
sum), reach_power (own units that can come: weight 1 up to 30 s ride time, 0 from 120 s, twai_cmdreach.weight, generals
and routing units out), ratio (reach_power / power), cls, why, age}], also tac._cmd1a. Once a unit of it is in contact
with an own unit the group ends ("engaged": its units are the fight of the CMD3 requests then, they never form an
arrival again). The log line
the line "arrival arr1 5 units at (-929, -388), 640 m from own left, power 800 vs own reach 3000 (strong)" is written when
it appears, when its class changes, every CMD1_LOG_S seconds, and "arrival arr1 merged or gone" when it ends.
Reaction (no new rule): the arrival's units count in the sector of the nearest own unit (not in the lateral band of their
position), so that sector's enemy power, ratio, class and so the CMD2 goal, the reserve commit and the CMD5c big help read
them as they read any enemy. CMD2 acts on contact: a goal that reads board["arrival"] before contact, and an LF2 threat
input for a far group, are the next step (twai_cmdgoal / twai_onefront, not changed here).
Switch off: board["arrival"] = [] and no sector change. Never raises (the empty list on an error). No import of
twai_tactics, twai_command (the class function comes as a parameter).
"""
import twai_cmdboard as CB
import twai_cmdreach as RC
from twai_unitq import dist_pt as _d
from twai_unitq import xz_float as _p

CMD1A_ON = True
ARRIVE_MIN = 3             # "several units"
ARRIVE_LINK_M = CB.CMD3_COVER_M   # 150: units this close form one group
ARRIVE_APART_M = 250.0     # LF2_NEAR_M: this far from every army unit is "away from the army"
ARRIVE_NEAR_M = 400.0      # behind / beside counts only this close to an own unit (guessed: 120 s ride of foot at 3.3 m/s)
ARRIVE_BEHIND_M = 10.0     # LF2_BEHIND_M
ARRIVE_BESIDE_M = 20.0     # LF2_SIDE_M
ARRIVE_KEEP_S = 60         # a labelled arrival is kept this long after it stopped being apart
ARRIVE_LOG_S = 30          # CMD1_LOG_S


def _mem(tac, now):
    m = tac.__dict__.get("_cmd1a")
    if not isinstance(m, dict) or (m.get("t") is not None and now < m["t"]):   # a new battle
        m = tac.__dict__["_cmd1a"] = {"t": None, "army": set(), "engaged": set(), "groups": {}, "n": 0, "err": False, "list": [], "lines": []}
    m["t"] = now
    return m


def _say(m, text):
    m["lines"].append(text)


def take_lines(tac):
    """The log lines of this tick (without the prefix); twai_command._log writes them with its own prefix."""
    m = tac.__dict__.get("_cmd1a")
    out, m_lines = [], (m or {}).get("lines")
    if m_lines:
        out, m["lines"] = list(m_lines), []
    return out


def groups_of(units, link=ARRIVE_LINK_M):
    """Single link groups of unit dicts (sorted by id inside, largest first)."""
    us = sorted(units, key=lambda u: u["id"])
    seen, out = set(), []
    for u in us:
        if u["id"] in seen:
            continue
        comp, todo = [], [u]
        seen.add(u["id"])
        while todo:
            a = todo.pop()
            comp.append(a)
            for b in us:
                if b["id"] not in seen and _d(_p(a), _p(b)) <= link:
                    seen.add(b["id"])
                    todo.append(b)
        out.append(sorted(comp, key=lambda x: x["id"]))
    return sorted(out, key=lambda g: (-len(g), g[0]["id"]))


def _gap(a, b):
    return min(_d(_p(x), _p(y)) for x in a for y in b)


def _behind_beside(tac, grp, line1, own):
    """'behind' / 'beside' when the centre of grp is behind the line 1 front or beyond its ends and near an own unit."""
    if not line1:
        return None
    fwd, lat = tac.axes()
    anc = tuple(tac.anchor)

    def fl(p):
        return (p[0] - anc[0]) * fwd[0] + (p[1] - anc[1]) * fwd[1], (p[0] - anc[0]) * lat[0] + (p[1] - anc[1]) * lat[1]
    cx = sum(_p(u)[0] for u in grp) / float(len(grp))
    cz = sum(_p(u)[1] for u in grp) / float(len(grp))
    f, s = fl((cx, cz))
    if min(_d((cx, cz), _p(o)) for o in own) > ARRIVE_NEAR_M:
        return None
    fs = [fl(_p(u)) for u in line1]
    if f < sum(a for a, _ in fs) / len(fs) - ARRIVE_BEHIND_M:
        return "behind"
    if s < min(b for _, b in fs) - ARRIVE_BESIDE_M or s > max(b for _, b in fs) + ARRIVE_BESIDE_M:
        return "beside"
    return None


def update(tac, own, his, sec, now, cls_fn, contact=25.0):
    """The arrival list of this tick; re-homes the arrival units in `sec` to the sector of the nearest own unit."""
    if not CMD1A_ON:
        return []
    m = None
    try:
        m = _mem(tac, now)
        by = {e["id"]: e for e in his}
        grs = [g for g in groups_of([e for e in his if e["id"] not in m["engaged"]]) if len(g) >= ARRIVE_MIN]
        if not own or not grs:
            m["groups"] = {k: v for k, v in m["groups"].items() if now - v["last"] <= ARRIVE_KEEP_S}
            return _emit(tac, m, by, own, sec, now, cls_fn, {})
        # the army: the group that holds most of last tick's army, the first time the group nearest to an own unit
        ov = [(len({u["id"] for u in g} & m["army"]), g) for g in grs]
        best = max(ov, key=lambda x: (x[0], len(x[1])))
        army = best[1] if best[0] > 0 else min(
            grs, key=lambda g: (min(_d(_p(u), _p(o)) for u in g for o in own), g[0]["id"]))
        m["army"] = {u["id"] for u in army}
        line1 = [u for u in own if (getattr(tac, "roles", None) or {}).get(u["id"]) == "line1"]
        seen = {}
        for g in grs:
            if g is army:
                continue
            ids = {u["id"] for u in g}
            why = "apart" if _gap(g, army) >= ARRIVE_APART_M else _behind_beside(tac, g, line1, own)
            gid = next((k for k, v in sorted(m["groups"].items()) if ids & v["units"]), None)
            if why is None and gid is None:
                continue
            if gid is None:
                m["n"] += 1
                gid = "arr%d" % m["n"]
                m["groups"][gid] = {"units": set(), "first": now, "last": now, "why": why, "cls": None, "said": None}
            G = m["groups"][gid]
            G["units"] = (G["units"] & set(by)) | ids
            if why is not None:
                G["last"], G["why"] = now, why
            seen[gid] = True
        for k in [k for k, v in m["groups"].items() if k not in seen and now - v["last"] > ARRIVE_KEEP_S]:
            m["groups"].pop(k)
            _say(m, "arrival %s merged or gone" % k)
        for k, v in list(m["groups"].items()):
            v["units"] &= set(by)
            hit = [i for i in sorted(v["units"]) if any(_d(_p(by[i]), _p(o)) < contact for o in own)]
            if hit:   # the first of them reached our line: the fight is the CMD3 request's, no longer an arrival
                m["engaged"] |= v["units"]
                m["groups"].pop(k)
                _say(m, "arrival %s engaged (%s in contact), no longer an arrival" % (k, hit[0]))
        return _emit(tac, m, by, own, sec, now, cls_fn, seen)
    except Exception as e:  # noqa: BLE001
        try:
            if m is not None and not m["err"]:
                m["err"] = True
                _say(m, "error in arrival: %s" % e)
        except Exception:  # noqa: BLE001
            pass
        return []


def _emit(tac, m, by, own, sec, now, cls_fn, seen):
    out = []
    can = [o for o in own if not o.get("general") and not tac.is_general(o) and not o.get("routing")]
    for gid in sorted(m["groups"]):
        G = m["groups"][gid]
        us = [by[i] for i in sorted(G["units"]) if i in by]
        if len(us) < ARRIVE_MIN or not own:
            continue
        pts = [_p(u) for u in us]
        near = min(own, key=lambda o: (min(_d(_p(o), q) for q in pts), o["id"]))
        dist = min(_d(_p(near), q) for q in pts)
        power = sum(tac.power(u) for u in us)
        reach = 0.0
        for o in can:
            w = RC.weight(RC.ride_s(tac, o, pts))
            reach += w * tac.power(o)
        cls = cls_fn(reach, power)
        sector = sec.get(near["id"])
        for u in us:
            if sector is not None:
                sec[u["id"]] = sector   # the sector of the nearest own unit reads them as its enemy
        cx, cz = sum(q[0] for q in pts) / len(pts), sum(q[1] for q in pts) / len(pts)
        a = {"id": gid, "units": [u["id"] for u in us], "pos": [round(cx), round(cz)], "dist": round(dist),
             "sector": sector, "power": round(power), "reach_power": round(reach),
             "ratio": round(reach / power, 2) if power > 0 else None, "cls": cls, "why": G["why"],
             "age": now - G["first"]}
        out.append(a)
        if G["said"] is None or G["cls"] != cls or now - G["said"] >= ARRIVE_LOG_S:
            G["said"], G["cls"] = now, cls
            _say(m, "arrival %s %d units at (%d, %d), %d m from own %s (%s), power %d vs own reach %d (%s)" % (
                gid, len(us), cx, cz, dist, sector or "-", G["why"], round(power), round(reach), cls))
    m["list"] = out
    return out
