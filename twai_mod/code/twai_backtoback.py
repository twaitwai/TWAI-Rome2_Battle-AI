"""twai_backtoback.py - FC2 (owner 24.11., game test 20261124_155201 battle 4): a small encircled remnant stands back to back.
Cause: at 17:00 only the pike A1.2 and the hoplite A1.3 were left. PHX1 dropped Claude's hold directive for A1.3 and
kept both in the phalanx block, LH1 kept their line slots, PR1 paired both with enemies on the same front, so both
looked one way while E1.3, E1.4, E1.5 and E1.6 came round them.
Trigger (field battle as FC1, not deploy, not hopeless; phases engage and hold): own alive, not routing foot units (no
riders, no artillery; missile foot only when no other foot is left) number 2 to FC2_MAX_UNITS, all within FC2_CLUSTER_M
of their centre, no other own unit within FC2_ALONE_M of that centre, and his not routing units within FC2_THREAT_M of
the centre stand on two or more sides: the largest angle gap between their bearings is at most 360 - FC2_SPREAD_DEG.
The state holds FC2_HOLD_S after the trigger last held (no flicker); fewer than 2 or more than FC2_MAX_UNITS units end it.
Directions: his units near the centre are clustered by bearing (FC2_SECTOR_DEG), weighted by Tactician.power. A unit in
contact (twai_noretreat.touching) keeps fighting: its direction is the enemy it fights, and it is never moved. Free
units take the remaining strongest directions (2 units: the one most opposite first); without one left, the middle of
the largest open gap (the ring closes). With a unit in contact the ring centre is the point behind it, else the centre
of the remnant at the start. Each free unit gets "FC2 back to back <id>": a move to centre + direction * FC2_GAP_M,
facing outward, run only beyond FC2_RUN_M. Shape free with the spot as its position: a "line" group is pushed back
by the executor's resolve_overlaps when its slot lies near another group's (the second unit of a back to back pair went
65 m behind its mate), a free group never is. Dead bands keep a direction (FC2_DEAD_DEG) and a spot
(FC2_SPOT_M), so the order is not resent every tick. FA1's executor facing (st["fa1_face"]) is dropped for these units.
Owner rule 21.11. (the PHX1 block stays one block, a directive does not split it) is bent in this case only (owner
24.11., Plan_FC.md): FC2 takes a unit from the block, LH1, PR1/CMD6b line groups, Line 2, Reserve, "others" and a
Claude hold directive. Never from exit groups (withdraw, retreat, hopeless), a Claude attack or move directive, a plan
task, an emergency or safety writer (GE1, ESC1, SW1, ...) or BF1. The move goes through twai_arbclaim.take (src FC2,
class emergency, OWNERS row "FC2 "); the claims are released when FC2 ends. The phalanx formation is not toggled.
Logs: "FC2: A1.2 and A1.3 back to back (E1.3 north-east, E1.5 south-west)" on start and change (FC2_LOG_S),
"FC2: A1.2 and A1.3 leave back to back", one "FC2 error" line at most.
Hook: apply(tac, st, groups, foes) in Tactician.step right after ESC1, before ARB0 (last field group writer; CMD6b's
settle after it only moves "Line 1" and "Pair" groups). State tac._fc2. Never raises. No import of twai_tactics.
"""
import itertools
import math
import sys

import twai_frontface as FC

FC2_ON = True             # owner 24.11.: new switches on
FC2_MAX_UNITS = 4         # at most this many own foot units left (brief)
FC2_CLUSTER_M = 80.0      # all of them this close to their centre (brief)
FC2_ALONE_M = 150.0       # no other own unit this close to the centre (brief)
FC2_THREAT_M = 200.0      # his units this close to the centre count (brief)
FC2_SPREAD_DEG = 120.0    # they stand on two or more sides: largest bearing gap at most 360 minus this (brief)
FC2_HOLD_S = 10           # the state holds this long after the trigger last held (brief)
FC2_GAP_M = 12.0          # a unit stands this far from the ring centre: half its depth plus a few metres (guessed)
FC2_RUN_M = 30.0          # it runs to its spot only from this far (brief)
FC2_SECTOR_DEG = 45.0     # his units within this bearing step form one threat direction (guessed)
FC2_DEAD_DEG = 15.0       # a new direction within this of the last one keeps the last one (no resend storm)
FC2_SPOT_M = 5.0          # a new spot within this of the last one keeps the last one
FC2_RESET_M = 40.0        # the stored ring centre follows the remnant once it is this far off
FC2_FACE_M = 300.0        # the face point this far out (survives the 5 m rounding of Tactician.step)
FC2_STICK_M = 10.0        # assignment bonus for a unit that keeps its last direction
FC2_CLAIM_S = 3           # the ARB1 claim of a moved unit lasts this long after the last write
FC2_LOG_S = 10            # at most one log line per key per this many ticks
PHASES = ("engage", "hold")
MISSILE_ROLES = ("missile_inf", "javelin_inf")
NAME = "FC2 back to back %s"
SRC = "FC2"
TAKE_CLASSES = ("role", "shape", "calm", "other")   # writers FC2 may take a unit from (twai_arbiter.owner_of)
NEVER = ("BF1 ",)
COMPASS = ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")


def _mem(tac):
    m = tac.__dict__.get("_fc2")
    if m is None:
        m = tac.__dict__["_fc2"] = {}
    return m


def _err(tac, e):
    m = _mem(tac)
    if m.get("err"):
        return
    m["err"] = True
    try:
        tac.log("FC2 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _unit(v):
    n = math.hypot(v[0], v[1])
    return (v[0] / n, v[1] / n) if n > 1e-9 else None


def _bear(v):
    return math.degrees(math.atan2(v[0], v[1])) % 360.0


def _adiff(a, b):
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def _vec(b):
    r = math.radians(b)
    return (math.sin(r), math.cos(r))


def compass(v):
    return COMPASS[int(round(_bear(v) / 45.0)) % 8]


def _centre(units):
    return (sum(float(u["x"]) for u in units) / len(units), sum(float(u["z"]) for u in units) / len(units))


def _kind(tac, u):
    """"foot", "missile" or None (riders, the general, artillery, ships)."""
    role = FC._role(tac, u)
    if u.get("kind") == "ship" or role == "artillery" or FC._rider(tac, u, role):
        return None
    if role in FC.FOOT_ROLES:
        return "foot"
    if role in MISSILE_ROLES or u.get("kind") == "ranged":
        return "missile"
    return "foot" if u.get("kind") == "inf" else None


def remnant(tac, st):
    """(own units of the remnant, all other own units): the foot, or the missile foot when no other foot is left."""
    own = [u for u in tac.own(st)]
    foot = [u for u in own if _kind(tac, u) == "foot"]
    rem = foot or [u for u in own if _kind(tac, u) == "missile"]
    ids = {u["id"] for u in rem}
    return rem, [u for u in own if u["id"] not in ids]


def max_gap(bearings):
    """Largest angle gap (deg) between the bearings on the circle; 360 for one or none."""
    b = sorted(x % 360.0 for x in bearings)
    if len(b) < 2:
        return 360.0
    gaps = [b[i + 1] - b[i] for i in range(len(b) - 1)] + [b[0] + 360.0 - b[-1]]
    return max(gaps)


def trigger(tac, st, foes):
    """(remnant, centre, threats) when the remnant is encircled now, else None."""
    rem, others = remnant(tac, st)
    if not 2 <= len(rem) <= FC2_MAX_UNITS:
        return None
    c = _centre(rem)
    if any(FC._d(FC._p(u), c) > FC2_CLUSTER_M for u in rem):
        return None
    if any(FC._d(FC._p(u), c) <= FC2_ALONE_M for u in others):
        return None
    near = _threats(foes, c)
    if max_gap([_bear((e["x"] - c[0], e["z"] - c[1])) for e in near]) > 360.0 - FC2_SPREAD_DEG:
        return None
    return rem, c, near


def _threats(foes, c):
    return [e for e in foes or () if e.get("side") == "E" and not e.get("routing") and (e.get("men") or 0) > 0
            and FC._d(FC._p(e), c) <= FC2_THREAT_M]


def sectors(tac, near, c):
    """Threat directions: [(unit vector, weight, [enemy ids, strongest first])], strongest first."""
    items = sorted(((_bear((e["x"] - c[0], e["z"] - c[1])), e) for e in near if FC._d(FC._p(e), c) > 1e-6),
                   key=lambda x: x[0])
    if not items:
        return []
    cut = 0   # start after the largest gap, so a cluster across north is not split
    if len(items) > 1:
        gaps = [(items[(i + 1) % len(items)][0] - items[i][0]) % 360.0 for i in range(len(items))]
        cut = (max(range(len(items)), key=lambda i: gaps[i]) + 1) % len(items)
    items = items[cut:] + items[:cut]
    groups, cur = [], [items[0]]
    for prev, it in zip(items, items[1:]):
        if (it[0] - prev[0]) % 360.0 <= FC2_SECTOR_DEG:
            cur.append(it)
        else:
            groups.append(cur)
            cur = [it]
    groups.append(cur)
    out = []
    for g in groups:
        ws = [(FC._power(tac, e), _vec(b), e) for b, e in g]
        tw = sum(w for w, _, _ in ws)
        v = (sum(max(w, 1e-6) * d[0] for w, d, _ in ws), sum(max(w, 1e-6) * d[1] for w, d, _ in ws))
        d = _unit(v) or ws[0][1]
        ids = [e["id"] for w, _, e in sorted(ws, key=lambda x: -x[0])]
        out.append((d, tw, ids))
    return sorted(out, key=lambda s: -s[1])


def _gof(groups):
    return {uid: g for g in groups for uid in g.get("units") or ()}


def _takeable(tac, g):
    """True when FC2 may take a unit out of group g (None: the unit has no group)."""
    if g is None:
        return True
    name = g.get("name") or ""
    if name.startswith(NAME % "") or g.get("task") == "withdraw":
        return name.startswith(NAME % "")
    if name.startswith(NEVER):
        return False
    try:
        cls = _mod("twai_arbiter").owner_of(name)[1]
    except Exception:  # noqa: BLE001
        cls = "other"
    if cls == "directive":
        return g.get("task") == "halt"
    return cls in TAKE_CLASSES


def _fight(u, g, foes):
    """The enemy u fights (contact), or None."""
    try:
        touch = _mod("twai_noretreat").touching(u, foes)
    except Exception:  # noqa: BLE001
        touch = [e for e in foes if FC._d(FC._p(e), FC._p(u)) <= 25.0]
    if not touch:
        return None
    tgt = (g or {}).get("target") if (g or {}).get("task") == "attack" else None
    return next((e for e in touch if e["id"] == tgt), None) or min(touch, key=lambda e: FC._d(FC._p(e), FC._p(u)))


def _gap_mid(dirs):
    """Middle of the largest open gap between the directions (the opposite of a single one)."""
    if not dirs:
        return (0.0, 1.0)
    b = sorted(_bear(d) for d in dirs)
    gaps = [((b[(i + 1) % len(b)] - b[i]) % 360.0) or 360.0 for i in range(len(b))]
    i = max(range(len(b)), key=lambda k: gaps[k])
    return _vec(b[i] + gaps[i] / 2.0)


def directions(fixed_dirs, secs, n_free, n_all):
    """[(direction, label)] for the free units: the strongest open threat directions (2 units: most opposite first),
    then the middle of the largest open gap."""
    left = [s for s in secs if all(_adiff(_bear(s[0]), _bear(d)) > FC2_SECTOR_DEG for d in fixed_dirs)]
    have = list(fixed_dirs)
    out = []
    while len(out) < n_free:
        if left:
            if n_all == 2 and have:
                s = max(left, key=lambda x: (_adiff(_bear(x[0]), _bear(have[0])), x[1]))
            else:
                s = left[0]
            left.remove(s)
            d, lab = s[0], s[2][0]
        else:
            d, lab = _gap_mid(have), None
        have.append(d)
        out.append((d, lab))
    return out


def _assign(free, dirs, centre, last):
    """{uid: (direction, label)}: the assignment with the shortest walk (a unit keeping its last direction is cheaper)."""
    best, cost = None, None
    for perm in itertools.permutations(range(len(dirs)), len(free)):
        c = 0.0
        for u, k in zip(free, perm):
            d = dirs[k][0]
            spot = (centre[0] + d[0] * FC2_GAP_M, centre[1] + d[1] * FC2_GAP_M)
            c += FC._d(FC._p(u), spot)
            old = last.get(u["id"])
            if old is not None and _adiff(_bear(old), _bear(d)) <= FC2_DEAD_DEG:
                c -= FC2_STICK_M
        if cost is None or c < cost - 1e-9:
            best, cost = perm, c
    return {u["id"]: dirs[k] for u, k in zip(free, best or ())}


def _say(tac, m, key, now, text):
    last = m.setdefault("said", {}).get(key)
    if last is not None and 0 <= now - last < FC2_LOG_S:
        return False
    m["said"][key] = now
    tac.log(text)
    return True


def _names(ids):
    ids = list(ids)
    return ids[0] if len(ids) == 1 else ", ".join(ids[:-1]) + " and " + ids[-1]


def _stop(tac, m, groups, now, why):
    ids = m.get("units") or []
    if ids:
        try:
            AC = _mod("twai_arbclaim")
            for uid in ids:
                if (AC.claim_of(tac, uid) or {}).get("src") == SRC:
                    AC.release(tac, uid)
        except Exception:  # noqa: BLE001
            pass
        tac.log("FC2: %s leave back to back (%s)" % (_names(sorted(ids)), why))
    for k in ("on", "c", "dir", "spot", "lab", "units", "sig"):
        m.pop(k, None)


def apply(tac, st, groups, foes):
    """Hook in Tactician.step right after ESC1, before ARB0 (field). Changes groups in place. Never raises."""
    if not FC2_ON:
        return
    try:
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _apply(tac, st, groups, foes):
    m = tac.__dict__.get("_fc2")
    now = st.get("tick") or 0
    if m is not None and m.get("last") is not None and now < m["last"]:   # a new battle
        _stop(tac, m, groups, now, "new battle")
        m.pop("last", None)
    if not FC._field(tac, st) or getattr(tac, "phase", None) not in PHASES:
        if m is not None and m.get("on"):
            _stop(tac, m, groups, now, "phase %s" % getattr(tac, "phase", None))
        return
    foes = tac.foes(st) if foes is None else foes
    trig = trigger(tac, st, foes)
    if trig is None and (m is None or not m.get("on")):
        return
    m = _mem(tac)
    if trig is not None:
        m["last"] = now
        rem, c0, _near = trig
    else:
        rem, _ = remnant(tac, st)
        if not 2 <= len(rem) <= FC2_MAX_UNITS or now - m.get("last", now) >= FC2_HOLD_S:
            _stop(tac, m, groups, now, "no encirclement for %d s" % FC2_HOLD_S if 2 <= len(rem) <= FC2_MAX_UNITS
                  else "%d units left" % len(rem))
            return
        c0 = _centre(rem)
    if not m.get("on") or m.get("c") is None or FC._d(m["c"], c0) > FC2_RESET_M:
        m["c"] = c0
    m["on"] = True
    _place(tac, st, groups, foes, m, rem, now)


def _place(tac, st, groups, foes, m, rem, now):
    gof = _gof(groups)
    fixed, free = [], []
    for u in sorted(rem, key=lambda x: x["id"]):
        g = gof.get(u["id"])
        e = _fight(u, g, foes)
        if e is not None:
            d = _unit((e["x"] - u["x"], e["z"] - u["z"]))
            if d is not None:
                fixed.append((u, d, e["id"]))
                continue
        if _takeable(tac, g):
            free.append(u)
    if fixed:   # the ring stands behind the units that fight
        centre = (sum(u["x"] - d[0] * FC2_GAP_M for u, d, _ in fixed) / len(fixed),
                  sum(u["z"] - d[1] * FC2_GAP_M for u, d, _ in fixed) / len(fixed))
    else:
        centre = m["c"]
    near = _threats(foes, centre)
    if not near:
        return
    secs = sectors(tac, near, centre)
    for _u, _d, eid in fixed:   # the cluster of a fought enemy is covered
        secs = [s for s in secs if eid not in s[2]]
    dirs = directions([d for _, d, _ in fixed], secs, len(free), len(rem))
    last = m.setdefault("dir", {})
    got = _assign(free, dirs, centre, last)
    spots, labs = m.setdefault("spot", {}), m.setdefault("lab", {})
    AC = _mod("twai_arbclaim")
    fa1 = st.get("fa1_face")
    moved = []
    for u in free:
        uid = u["id"]
        d, lab = got[uid]
        if uid in last and _adiff(_bear(last[uid]), _bear(d)) <= FC2_DEAD_DEG:
            d = last[uid]
        else:
            spots.pop(uid, None)
        last[uid], labs[uid] = d, lab
        spot = (centre[0] + d[0] * FC2_GAP_M, centre[1] + d[1] * FC2_GAP_M)
        if uid in spots and FC._d(spots[uid], spot) <= FC2_SPOT_M:
            spot = spots[uid]
        spots[uid] = spot
        far = FC._d(FC._p(u), spot)
        grp = {"name": NAME % uid, "units": [uid], "task": "move", "to": [spot[0], spot[1]], "shape": "free",
               "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}],
               "face": [spot[0] + d[0] * FC2_FACE_M, spot[1] + d[1] * FC2_FACE_M], "run": far > FC2_RUN_M}
        AC.take(tac, groups, uid, grp, SRC, "back to back, faces %s" % compass(d), now, until=now + FC2_CLAIM_S)
        if isinstance(fa1, dict):
            fa1.pop(uid, None)
        try:
            tac.notes[uid] = "FC2: back to back, faces %s%s" % (compass(d), " (%s)" % lab if lab else "")
        except Exception:  # noqa: BLE001
            pass
        moved.append(uid)
    for uid in list(last):
        if uid not in moved:
            last.pop(uid, None)
            spots.pop(uid, None)
            labs.pop(uid, None)
    m["units"] = moved
    items = {u["id"]: ("%s %s" % (eid, compass(d))) for u, d, eid in fixed}
    for uid in moved:
        items[uid] = "%s %s" % (labs[uid], compass(last[uid])) if labs[uid] else "rear %s" % compass(last[uid])
    ids = sorted(items)
    sig = tuple((k, items[k]) for k in ids)
    if moved and sig != m.get("sig"):
        text = "FC2: %s %s (%s)" % (_names(ids), "back to back" if len(ids) == 2 else "in a ring",
                                     ", ".join(items[k] for k in ids))
        if _say(tac, m, "fc2", now, text):
            m["sig"] = sig
