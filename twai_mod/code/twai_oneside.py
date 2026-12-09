"""twai_oneside.py - OS1 (owner rule, game test 20261130_000308): never attack an enemy from the side where an own unit
already fights it, unless that own unit is losing.

Why: battle 1, E1.7 at (-29, 49) held by A1.3 from the east. PR1, BA2, Free flank, H2b and LH1 in turn sent A1.6 at
E1.7 about 20 degrees from A1.3's side (rule: at least 60). Battle 2: A1.3 walked onto A1.2 that already held E1.4.
The side rule lived only in F3's spread (twai_gangup), which skips line foot; the other writers had no side check.

Rule (`apply`, hook in Tactician.step right after FC2, on the final field groups; Claude's directives too, owner:
"never"): for every attack (not pursuit, not keep_range) on an enemy e that another own unit h touches (within
T.CONTACT, twai_noretreat.touching), the attacker u not itself in contact: when u's approach (twai_gangup._dir: where
it stands, or its attack_from side) lies within OS1_MIN_DEG of the direction from e to h and on the same side of e
(twai_front2 side model: front, left, right, rear), and h is not losing
(twai_relief2.losing, the H4 test), the attack changes:
- a phalanx block member (twai_pikewall.block_ids) or an LH1 line member (st["lh1_line"]) holds its line slot
  ("Line 1 OS1 <uid>": its PR1 place lateral at the median depth of the other members, as LH1's slot);
- any other unit gets attack_from on a free side (flank, rear or the far flank, F3's order; F3's cavalry rule: no rider
  into a spear or pike front); the far flank is attack_from "flank" and the executor's flank_point takes the side free
  of own units and open (`flank_side`, hook in twai_exec.Executor.flank_point);
- no free side: it holds facing e ("OS1 holds <uid>", no engage reflex).
A losing holder lets the attack through (owner exception). Exit, emergency, safety and cycle groups (twai_arbiter
classes), relief (H4, RL2), pursuit and the battle kind doctrine tasks (VIL1, FORT1, RIV1, AM1, SG1, SEEK1, VIS1*, DD1, DW1) are
never touched. A unit of a group of several is split into a group of its own.
Free flank (`flank_pool`, hook in Tactician.free_flank_groups): an enemy without a free side for the flanker is no
flank target. Log "OS1: <unit> on <enemy>: <what changed> (holder <id> from <deg> deg, losing no)", at most once per
OS1_SAY_S for the same text. State tac._os1. Never raises. Switch OS1_ON. No import of twai_tactics at load time.
"""
import math
import sys

OS1_ON = True             # owner 30.11.: never from the side an own unit already fights from (unless it is losing)
OS1_MIN_DEG = 60.0        # owner rule (as F3_MIN_DEG): two attackers of one enemy come from directions this far apart
OS1_SAY_S = 30            # the same log line again after this long at the earliest
SKIP_CLS = ("exit", "emergency", "safety", "cycle")   # twai_arbiter classes OS1 never touches
SKIP_PREFIX = ("Relief", "H2b relieve", "Pursuit", "Line 1 OS1", "OS1 ",   # H4 and RL2 relief jobs
               "VIL1 ", "FORT1 ", "RIV1 ", "AM1 ", "SG1 ", "SEEK1 ", "VIS1", "DD1 ", "DW1 ")   # own doctrine tasks
OS1_PROBE_M = 50.0        # the approach side is read at this point on the approach direction (H2 side model)
OS1_CLEAR_M = 30.0        # executor: the far flank point is open when no other enemy stands this close (H2_CLEAR_M)
SLOT = "Line 1 OS1 %s"
HOLD = "OS1 holds %s"


def _m(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _unit(v):
    n = math.hypot(v[0], v[1])
    return (v[0] / n, v[1] / n) if n > 1e-6 else None


def _ang(a, b):
    return _m("twai_tactics").angle_between(a, b)


def _median(v):
    v = sorted(v)
    n = len(v)
    return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])


def _mem(tac, now):
    m = tac.__dict__.get("_os1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_os1"] = {"said": {}, "tick": None}
    m["tick"] = now
    return m


def _say(tac, m, key, now, text):
    if m["said"].get(key) is None or now - m["said"][key] >= OS1_SAY_S:
        m["said"][key] = now
        tac.log(text)


def holder_losing(tac, h, foes, now):
    """True when own unit h is clearly losing its melee now (twai_relief2.losing on the enemies it touches)."""
    try:
        near = _m("twai_noretreat").touching(h, foes)
        return bool(near) and bool(_m("twai_relief2").losing(tac, h, near, now)[0])
    except Exception:  # noqa
        return False


def _skip(g):
    if g.get("task") != "attack" or not g.get("target") or g.get("pursue") or g.get("keep_range_m"):
        return True
    name = str(g.get("name") or "")
    if name.startswith(SKIP_PREFIX) and not _m("twai_vil5").os1_takes(g):   # VIL5: VIL1 reserve/rider attacks pass
        return True
    return _m("twai_arbiter").owner_of(name)[1] in SKIP_CLS


def _ok(c, e, u, d, taken):
    """d is free (OS1_MIN_DEG from every taken direction) and no rider into a spear or pike front (F3's rule)."""
    if any(_ang(d, t) < OS1_MIN_DEG for t in taken):
        return False
    return _m("twai_gangup")._ok(c, e, u, d, [])


def _pick(c, e, u, first, taken):
    """F3's order: near flank, rear, far flank (the first named side first). (how, direction) or None."""
    G = _m("twai_gangup")
    for how in ([first] if first else []) + ["flank", "rear", "far"]:
        d = G._dir(c, e, u, how)
        if d and _ok(c, e, u, d, taken):
            return how, d
    return None


def _block(tac, st):
    out = set(st.get("lh1_line") or ())
    try:
        out |= set(_m("twai_pikewall").block_ids(tac, st))
    except Exception:  # noqa
        pass
    return out


def _slot_group(tac, st, u, members):
    """LH1's slot: the PR1 place lateral (else where it stands) at the median depth of the other members."""
    LK = _m("twai_linekeep")
    fwd, lat = LK.axes(tac)
    a = tuple(getattr(tac, "anchor", None) or (0.0, 0.0))
    by = st.get("by_id") or {}
    place = ((tac.__dict__.get("_pr1") or {}).get("place") or {}).get(u["id"])
    lo = LK.dot(((place or _p(u))[0] - a[0], (place or _p(u))[1] - a[1]), lat)
    a0 = LK.dot(a, fwd)
    others = [LK.dot(_p(by[x]), fwd) for x in members if x != u["id"] and x in by]
    depth = max(a0, _median(others)) if others else LK.dot(_p(u), fwd)
    x, z = a[0] + lat[0] * lo + fwd[0] * (depth - a0), a[1] + lat[1] * lo + fwd[1] * (depth - a0)
    return {"name": SLOT % u["id"], "units": [u["id"]], "task": "move", "shape": "free", "to": [x, z],
            "positions": [{"unit": u["id"], "x": x, "z": z}], "face": [x + fwd[0] * 300.0, z + fwd[1] * 300.0],
            "run": False}


def _hold_group(u, e):
    return {"name": HOLD % u["id"], "units": [u["id"]], "task": "halt", "face": [float(e["x"]), float(e["z"])]}


class _Run(object):
    """One tick: the H2 context (contacts, fronts), the losing cache, the directions used per enemy."""

    def __init__(self, tac, st, groups, foes):
        self.tac, self.st, self.now = tac, st, st.get("tick") or 0
        self.c = _m("twai_front2")._Ctx(tac, st, groups, foes)
        self.foes = list(foes)
        self.lose = {}
        self.used = {}

    def losing(self, h):
        if h["id"] not in self.lose:
            self.lose[h["id"]] = holder_losing(self.tac, h, self.foes, self.now)
        return self.lose[h["id"]]

    def holders(self, u, e):
        return [h for h in self.c.near_own.get(e["id"], []) if h["id"] != u["id"] and not h.get("routing")
                and (h.get("men") or 0) > 0]

    def check(self, u, e, how):
        """(approach, conflicting holders not losing [(h, deg)], conflicting holders losing, free directions taken)
        or None when u is in contact or e has no holder."""
        if self.c.touch.get(u["id"]):
            return None
        hs = self.holders(u, e)
        if not hs:
            return None
        d = _m("twai_gangup")._dir(self.c, e, u, how)
        hd = [(h, _unit((h["x"] - e["x"], h["z"] - e["z"]))) for h in hs]
        side = self.c.side(e, (e["x"] + d[0] * OS1_PROBE_M, e["z"] + d[1] * OS1_PROBE_M))
        hit = [(h, _ang(d, v)) for h, v in hd if v and _ang(d, v) < OS1_MIN_DEG
               and self.c.side(e, _p(h)) == side]   # same H2 side too: a holder at his corner fights his front
        bad = [(h, a) for h, a in hit if not self.losing(h)]
        ok = [(h, a) for h, a in hit if self.losing(h)]
        taken = [v for h, v in hd if v and not self.losing(h)] + self.used.get(e["id"], [])
        return d, sorted(bad, key=lambda r: r[1]), ok, taken


def _decide(r, m, g, u, e, block):
    """New group for u, or None (the attack stays)."""
    tac = r.tac
    how = g.get("attack_from")
    ck = r.check(u, e, how)
    if ck is None:
        return None
    d, bad, ok, taken = ck
    if not bad:
        if ok:
            h, a = ok[0]
            _say(tac, m, (u["id"], e["id"], "lose"), r.now, "OS1: %s on %s: allowed, the holder is losing (holder %s "
                 "from %d deg, losing yes)" % (u["id"], e["id"], h["id"], round(a)))
        r.used.setdefault(e["id"], []).append(d)
        return None
    h, a = bad[0]
    if u["id"] in block and not _m("twai_vil5").os1_takes(g):   # VIL5: a VIL1 attack never gets a field line slot
        ng, text = _slot_group(tac, r.st, u, block), "holds its line slot"
    else:
        pk = _pick(r.c, e, u, None, taken)
        if pk:
            side = "rear" if pk[0] == "rear" else "flank"
            ng = dict(g, units=[u["id"]], attack_from=side)
            ng.pop("positions", None)
            text = "attacks from the %s" % ("far flank" if pk[0] == "far" else side)
            r.used.setdefault(e["id"], []).append(pk[1])
        else:
            ng, text = _hold_group(u, e), "holds (no free side)"
    tac.notes[u["id"]] = "OS1: %s on %s %s" % (u["id"], e["id"], text)
    _say(tac, m, (u["id"], e["id"], text), r.now, "OS1: %s on %s: %s (holder %s from %d deg, losing no)"
         % (u["id"], e["id"], text, h["id"], round(a)))
    return ng


def apply(tac, st, groups, foes):
    """Tactician.step hook after FC2: re-aims attacks onto a side an own unit already fights from. In place."""
    if not OS1_ON or not foes or st.get("phase") == "deploy" or getattr(tac, "hopeless", False):
        return
    keep = list(groups)
    try:
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        groups[:] = keep
        if not tac.__dict__.get("os1_broken"):
            tac.os1_broken = True
            tac.log("OS1: error (%s: %s), the groups stay as they were this tick" % (type(e).__name__, e))


def _apply(tac, st, groups, foes):
    m = _mem(tac, st.get("tick") or 0)
    r = _Run(tac, st, groups, foes)
    q = m.get("q")
    if q and q[0] == r.now:   # VIL5 fix 08.12.: the sides VIL1's reserves took this tick (side_for, note) count too
        r.used = {k: list(v) for k, v in q[1].used.items()}
    by = st.get("by_id") or {}
    block = _block(tac, st)
    out = []
    for g in groups:
        e = None if _skip(g) else r.c.foes.get(g.get("target"))
        if e is None or e.get("routing"):
            out.append(g)
            continue
        stay, extra = [], []
        for uid in g.get("units") or []:
            u = by.get(uid)
            ng = _decide(r, m, g, u, e, block) if u is not None and u.get("side") == "A" else None
            if ng is None:
                stay.append(uid)
            else:
                extra.append(ng)
        if len(stay) == len(g.get("units") or []):
            out.append(g)
            continue
        if stay:
            ng = dict(g, units=stay)
            if g.get("positions"):
                ng["positions"] = [q for q in g["positions"] if q.get("unit") in stay]
            out.append(ng)
        out.extend(extra)
    groups[:] = out


def _query(tac, st, foes):
    """One _Run per tick for the VIL1 target pick (side_for, note); apply starts from its taken directions."""
    now = st.get("tick") or 0
    m = _mem(tac, now)
    q = m.get("q")
    if q is None or q[0] != now:
        q = m["q"] = (now, _Run(tac, st, [], foes))
    return q[1]


def side_for(tac, st, u, e, how, foes):
    """VIL5 fix 08.12. (twai_vil5.reserve_pick): OS1's verdict where VIL1 picks a reserve or rider target, once.
    (True, attack_from) when u may attack e (no holder on its side, the holder losing, or a free flank or rear),
    (False, None) when no side is free. The side taken counts for the next unit this tick. Off or an error: (True, how)."""
    if not OS1_ON:
        return True, how
    try:
        r = _query(tac, st, foes)
        ck = r.check(u, e, how)
        if ck is None:
            return True, how
        d, bad, ok, taken = ck
        if not bad:
            r.used.setdefault(e["id"], []).append(d)
            return True, how
        pk = _pick(r.c, e, u, None, taken)
        if pk is None:
            return False, None
        r.used.setdefault(e["id"], []).append(pk[1])
        return True, "rear" if pk[0] == "rear" else "flank"
    except Exception:  # noqa: BLE001
        return True, how


def note(tac, st, u, e, how, foes):
    """VIL5 fix 08.12.: a kept VIL1 attack still takes its side this tick (no second unit sent onto it)."""
    if not OS1_ON:
        return
    try:
        r = _query(tac, st, foes)
        if not r.c.touch.get(u["id"]):
            d = _m("twai_gangup")._dir(r.c, e, u, how)
            if d:
                r.used.setdefault(e["id"], []).append(d)
    except Exception:  # noqa: BLE001
        pass


def flank_pool(tac, st, u, pool, foes, how="flank"):
    """Tactician.free_flank_groups hook: the enemies of pool u can flank from a side no own unit (not losing) fights
    from. Switch off or an error: pool."""
    if not OS1_ON or not pool:
        return pool
    try:
        r = _Run(tac, st, [], foes)
        m = _mem(tac, r.now)
        out = []
        for e in pool:
            ck = r.check(u, e, how)
            if ck is None or not ck[1] or _pick(r.c, e, u, how, ck[3]):
                out.append(e)
                continue
            h, a = ck[1][0]
            _say(tac, m, (u["id"], e["id"], "ff"), r.now, "OS1: %s on %s: no Free flank job, no free side (holder %s "
                 "from %d deg, losing no)" % (u["id"], e["id"], h["id"], round(a)))
        return out
    except Exception:  # noqa: BLE001
        return pool


def flank_side(st, t, u, exclude, lat, side):
    """twai_exec.Executor.flank_point hook: the flank side (1 or -1 along lat) for u's run-up beside target t. The near
    side stays unless an own unit (not of u's group) touching t stands within OS1_MIN_DEG of it and the other side is
    free. Field battles only (st["pa1_field"]); switch off or an error: side."""
    if not OS1_ON or not st.get("pa1_field") or u.get("general"):   # the general keeps the near side (no run past
        return side                                                    # his units round the far flank)
    try:
        c = _m("twai_tactics").CONTACT
        own = [x for x in st.get("units") or [] if x.get("side") == "A" and x.get("men", 0) > 0
               and not x.get("routing") and x.get("kind") != "ship" and x["id"] not in exclude and x["id"] != u["id"]
               and math.hypot(x["x"] - t["x"], x["z"] - t["z"]) <= c]
        dirs = [v for v in (_unit((x["x"] - t["x"], x["z"] - t["z"])) for x in own) if v]

        def busy(s):
            return any(_ang((lat[0] * s, lat[1] * s), v) < OS1_MIN_DEG for v in dirs)

        far = (t["x"] - lat[0] * side * 45.0, t["z"] - lat[1] * side * 45.0)   # twai_exec FLANK_OFFSET
        shut = any(x.get("side") != "A" and x["id"] != t["id"] and x.get("men", 0) > 0 and not x.get("routing")
                   and math.hypot(x["x"] - far[0], x["z"] - far[1]) < OS1_CLEAR_M for x in st.get("units") or [])
        return -side if busy(side) and not busy(-side) and not shut else side
    except Exception:  # noqa: BLE001
        return side
