"""twai_front2.py - H2: one unit per enemy side, unfaced enemies and gaps, suicide check (switch FRONT2_ON in
twai_tactics.py, field only). Evidence in docs/nachtraege/Nachtrag_H2.md, H2b in twai_front2b.py. One call per tick:
1. Sides: every enemy has four sides (front = towards the own unit fighting it, else its bearing), at most H2_PER_SIDE
   own units each. Line foot out of melee whose side is taken takes an unfaced enemy or a free side of another enemy
   within H2_REACH_M; with H2_SIDE_WALK a walk round to a free side of the same enemy; else it keeps its order.
2. Unfaced enemies and gaps: enemy melee foot within H2_NEAR_FIGHT_M of the own fight that no own unit touches or
   attacks gets the nearest idle line foot (reserve above min_reserve); never a unit in melee, a reliever or one with a job.
3. Suicide check out of melee: cavalry never charges braced spears or pikes frontally (it rides to a side point first);
   foot does not attack a free enemy group with H2_SUICIDE_RATIO times its power (tac.power, own helpers count): holds.
"""
import math
import sys

import twai_flankrule as FL   # FL1b (switch FL.FL1B_ON): side walks only round a bound enemy, never for a phalanx
import twai_front2b as F2B   # H2b (switch T.H2B_ON): stacked unit jobs, beside, flank fill, missile foot
import twai_blocktarget as BT   # BA2 (switch BT.BA2_ON): a block member keeps its slot target, H2 never queues it
import twai_linekeep as LK   # LC3 (switch LK.LC3_ON): H2 takes a line 1 unit only where LC1 lets it
import twai_spearsongen as SOG   # SPG1 (switch SOG.SPG1_ON): a helper on a rider fight is never redirected
import twai_noretreat as NR
import twai_reserve as RS
import twai_tactics as T

H2_PER_SIDE = 1           # own units per enemy side (front, left, right, rear)
H2_SIDE_WALK = True       # walk round to a free side point, then attack (owner 17.11.: on; see Nachtrag_H2b)
H2_FRONT_DEG = 60.0       # within this angle of the enemy's front direction = front side, beyond 180 - this = rear
H2_SIDE_M = 20.0          # side point: this far beyond the enemy's half width (flank) or 15 m depth (rear)
H2_WIDTH_M = 30.0         # width of a unit when the state has none
H2_REACHED_M = 15.0       # side point reached: attack from there
H2_CLEAR_M = 30.0         # a side is open when no other enemy stands this close to its side point
H2_GO_S = 40              # attack after this long on the way to the side point at the latest
H2_JOB_S = 60             # a side or fill job is decided anew after this long
H2_REACH_M = 150.0        # an extra or idle unit takes another enemy at most this far away
H2_NEAR_FIGHT_M = 70.0    # unfaced enemy: within this of an own unit in melee
H2_GAP_M = 30.0           # an edge gap this wide between two fighting own units is named a gap in the log
H2_FREE_BONUS = 40.0      # other target: an unfaced enemy counts this many metres nearer than a free side
H2_SUPPORT_M = 50.0       # suicide check: free enemies (and own helpers) this close to the target count
H2_SUICIDE_RATIO = 3.0    # enemy group power this many times the own: clearly bad
H2_BRACE_DEG = 70.0       # cavalry this close to a braced spear's front = frontal (as twai_exec PATH_SPEAR_FRONT_DEG)
H2_HOLD_ENGAGE_M = 30.0   # a vetoed unit holds and defends its place against enemies this close
H2_SAY_S = 60             # the same log line again after this long at the earliest
H2_ARB_ON = True          # ARB1a (Plan_ARB.md): H2 asks twai_arbclaim.may_take before it takes a unit, writes the claim
H2_FAMILY = ("H2", "H2b")   # ARB1a: H2 and H2b share one apply per tick, so one owner for each other
LINE_ROLES = ("line1", "line2", "reserve")
FOOT_ROLES = ("melee_inf", "spear_inf", "pike_inf")
CHARGE_ROLES = ("shock_cav", "melee_cav", "chariot")
NO_HELP = ("missile_inf", "javelin_inf", "artillery", "missile_cav")
IDLE_GROUPS = ("Line 1", "Line 2", "Reserve", "others")
CLAUDE = ("Claude:", "Plan:")   # PT1: plan task groups keep their target like Claude's
KEEP_PREFIX = ("Relief", "Last stand", "Withdraw", "Retreat", "Escape", "Spear", "Guard general", "General",
               "Rearguard", "Fall back", "Pursuit", "Hunt", "H2 ",
               "Elephant EL2", "EL2 help",   # EL2: elephant shock groups and their helpers keep their angle
               "DD1 ",   # DD1: delay unit and holding line against the far enemy group
               "DW1 ",   # DW1: the faster army keeps away from the enemy
               "SW1 ",   # SW1: plain spears take the charge standing and strike back
               "CH1 ",   # CH1: riders wait behind own spears while outnumbered
               "CS1 ",   # CS1: riders sweep for enemy riders on clear superiority
               "Cav group ",   # CMD4: the cavalry group (twai_cmdcav)
               "EL3 backup")   # EL3: the backup attacks with its elephant
NO_CHECK = ("Last stand", "Withdraw", "Retreat", "Escape", "Relief", "Guard general")


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _unit(v):
    n = math.hypot(v[0], v[1])
    return (v[0] / n, v[1] / n) if n > 1e-6 else None


def _width(u):
    return float(u.get("width") or H2_WIDTH_M)


def _power(tac, u):
    try:
        return float(tac.power(u))
    except Exception:  # noqa
        return float(u.get("men") or 0)


def _acl():
    return sys.modules.get("twai_arbclaim") or __import__("twai_arbclaim")


def arb_ok(c, uid, src="H2", on=None):
    """ARB1a: True when H2 (or H2b with src "H2b") may take uid now: its claim is free, run out, held by H2 or H2b, or
    twai_arbclaim.may_take says yes (a refusal is logged). Switch off (on, default H2_ARB_ON) or an error: True."""
    try:
        if __import__("twai_cmdroute").yields(c.tac, uid, src, c.now):   # CMD8a: a unit its leader holds is no take
            return False
        if not (H2_ARB_ON if on is None else on):
            return True
        cl = _acl().claim_of(c.tac, uid, c.now)
        return (cl or {}).get("src") in H2_FAMILY or bool(_acl().may_take(c.tac, uid, src, c.now, log=True))
    except Exception:  # noqa
        return True


def arb_mark(c, prefix, src, on):
    """ARB1a: writes the claim of every unit in a group whose name starts with prefix (taken or kept this tick, so a
    kept unit's claim stays fresh). A unit another module may still hold is left out. Never raises."""
    try:
        if not on:
            return
        A = _acl()
        for g in c.groups:
            for uid in (g.get("units") or []) if str(g.get("name") or "").startswith(prefix) else ():
                if ((A.claim_of(c.tac, uid, c.now) or {}).get("src") in H2_FAMILY
                        or A.may_take(c.tac, uid, src, c.now)):
                    A.write(c.tac, uid, src, g["name"], c.now)
    except Exception:  # noqa
        pass


def _say(tac, mem, key, now, text):
    if mem["said"].get(key) is None or now - mem["said"][key] >= H2_SAY_S:
        mem["said"][key] = now
        tac.log(text)


def _word(tac, e, role):
    """HOP1 (twai_pikes.HOP1_ON): "pikes", "hoplites" or "spears" for the veto log (old wording on an error)."""
    try:
        return __import__("twai_pikes").word(tac.db, e.get("type"), role)
    except Exception:  # noqa
        return "pikes" if role == "pike_inf" else "spears"


def _grp(uid, e, task, p=None):
    """H2 group of one unit: attack e, move to point p facing e, or halt facing e (defends its place)."""
    g = {"name": "H2 %s" % uid, "units": [uid], "task": task}
    if task == "attack":
        g.update(target=e["id"], run=True, on_target_lost="nearest")
    elif task == "move":
        g.update(to=[p[0], p[1]], shape="free", positions=[{"unit": uid, "x": p[0], "z": p[1]}],
                 face=[e["x"], e["z"]], run=True)
    else:
        g.update(face=[e["x"], e["z"]], engage_within_m=H2_HOLD_ENGAGE_M)
    return g


class _Ctx(object):
    """What one tick knows: own units, contacts, melee (NR1 rule), the enemies' fronts and side occupancy."""

    def __init__(self, tac, st, groups, foes):
        self.tac, self.st, self.groups, self.now = tac, st, groups, st["tick"]
        self.foes = {e["id"]: e for e in foes}
        self.own = tac.own(st)
        self.touch = {u["id"]: NR.touching(u, foes) for u in self.own}
        self.melee = {u["id"] for u in self.own
                      if self.touch[u["id"]] and NR.fighting(tac, u, self.now, self.touch[u["id"]])}
        self.near_own = {}            # enemy id -> own units within contact
        for u in self.own:
            for e in self.touch[u["id"]]:
                self.near_own.setdefault(e["id"], []).append(u)
        self.target = {g["units"][0]: g.get("target") for g in groups
                       if g.get("task") == "attack" and len(g["units"]) == 1}
        self.occ, self.fronts = {}, {}
        skip = set(getattr(tac, "withdrawn", ()) or ()) | set(getattr(tac, "hands_off", ()) or ())
        self.skip = skip | set(getattr(tac, "retreating", {}) or {}) | set((getattr(tac, "relief", {}) or {}).values())
        _vil = sys.modules.get("twai_village")   # VIL4f (own switch): no veto or side job on village / fort plan units
        self.skip |= {x for g in groups if _vil and _vil.plan_owned(g) for x in g.get("units") or ()}

    def role(self, u):
        try:
            return self.tac.eff_role(u)
        except Exception:  # noqa
            return None

    def line_foot(self, u):
        return (u["id"] not in self.skip and self.tac.roles.get(u["id"]) in LINE_ROLES
                and self.role(u) in FOOT_ROLES and not self.tac.is_general(u))

    def front(self, e):
        """Direction the enemy faces: towards the own unit fighting it, else its bearing, else the nearest own unit."""
        f = self.fronts.get(e["id"])
        if f is None:
            hold = [u for u in self.near_own.get(e["id"], []) if u["id"] in self.melee] or (
                [] if e.get("bearing") is not None else self.own)
            if hold:
                ref = min(hold, key=lambda u: _d(_p(u), _p(e)))
                f = _unit((ref["x"] - e["x"], ref["z"] - e["z"]))
            if f is None and e.get("bearing") is not None:
                f = T.facing_vec(e["bearing"])
            self.fronts[e["id"]] = f = f or (0.0, -1.0)
        return f

    def side(self, e, p):
        a = T.angle_between(self.front(e), (p[0] - e["x"], p[1] - e["z"]))
        return "front" if a < H2_FRONT_DEG else "rear" if a > 180.0 - H2_FRONT_DEG else self.lateral(e, p)

    def lateral(self, e, p):
        """The enemy's flank on the side of point p (right = right of the enemy looking along its front)."""
        f = self.front(e)
        return "right" if (p[0] - e["x"]) * f[1] - (p[1] - e["z"]) * f[0] >= 0 else "left"

    def point(self, e, side, p=None):
        """Side point of the enemy; for the rear while p is still before its centre: its near flank first."""
        f = self.front(e)
        if side == "rear" and p is not None and (p[0] - e["x"]) * f[0] + (p[1] - e["z"]) * f[1] > 0:
            side = self.lateral(e, p)
        r = (f[1], -f[0])
        v = {"front": f, "rear": (-f[0], -f[1]), "right": r, "left": (-r[0], -r[1])}[side]
        k = (_width(e) / 2.0 if side in ("left", "right") else 15.0) + H2_SIDE_M
        return (e["x"] + v[0] * k, e["z"] + v[1] * k)

    def add(self, eid, side, uid):
        self.occ.setdefault(eid, {}).setdefault(side, []).append(uid)

    def free(self, eid, side):
        return len(self.occ.get(eid, {}).get(side, [])) < H2_PER_SIDE

    def can(self, e, side):
        """Side free of own units and open: no other enemy (its line neighbour) within H2_CLEAR_M of the side point."""
        p = self.point(e, side)
        return self.free(e["id"], side) and not any(f["id"] != e["id"] and _d(_p(f), p) < H2_CLEAR_M
                                                    for f in self.foes.values())

    def faced(self, eid):
        return bool(self.occ.get(eid)) or bool(self.near_own.get(eid))

    def come_side(self, g, u, e):
        """The side an attack group comes from: rear / its flank by attack_from, else where the unit stands."""
        how = g.get("attack_from")
        return "rear" if how == "rear" else self.lateral(e, _p(u)) if how == "flank" else self.side(e, _p(u))


def _side_group(c, u, e, job):
    """Walk to the side point until reached (or H2_GO_S), then attack from there; the front side attacks at once."""
    if job.get("side") not in (None, "front") and job.get("hit") is None:
        if _d(_p(u), c.point(e, job["side"])) > H2_REACHED_M and c.now - job["t0"] < H2_GO_S:
            return _grp(u["id"], e, "move", c.point(e, job["side"], _p(u)))
        job["hit"] = c.now
    return _grp(u["id"], e, "attack")


def _job_ok(c, uid, job, src):
    return job["t"] in c.foes and uid not in c.melee and c.now - job["t0"] < H2_JOB_S and job["src"] == src


def _odds(c, u, e):
    """(clearly bad, own power, enemy power, supporter ids) when u attacks e: free enemies within H2_SUPPORT_M of e back
    it; own units (not missiles) near them or attacking one of them help."""
    grp = [f for f in c.foes.values() if f["id"] != e["id"] and _d(_p(f), _p(e)) <= H2_SUPPORT_M
           and not c.near_own.get(f["id"])] + [e]
    ids = {f["id"] for f in grp}
    blk = FL.block(c.tac, c.st) if u["id"] in FL.block(c.tac, c.st) else ()   # FL1b: PHX1 block members help each other
    mates = [a for a in c.own if a["id"] != u["id"] and c.role(a) not in NO_HELP
             and (c.target.get(a["id"]) in ids or a["id"] in blk or any(_d(_p(a), _p(f)) <= H2_SUPPORT_M for f in grp))]
    mine = _power(c.tac, u) + sum(_power(c.tac, a) for a in mates)
    theirs = sum(_power(c.tac, f) for f in grp)
    return theirs >= H2_SUICIDE_RATIO * max(mine, 1.0), mine, theirs, sorted(ids - {e["id"]})


def _other(c, u, e_from):
    """(enemy, side) for a unit whose side is taken: an unfaced enemy within H2_REACH_M of it and H2_NEAR_FIGHT_M of the
    own fight (H2_FREE_BONUS), with H2_SIDE_WALK also a free side of another enemy; the cheapest, never a clearly bad
    fight. (Simulator, 20 seeds: any unfaced enemy or other enemies' sides cost 2.5 units a battle, this one none.)"""
    best, fight = None, [a for a in c.own if a["id"] in c.melee]
    for e in c.foes.values():
        dd = _d(_p(u), _p(e))
        if e["id"] == e_from["id"] or c.role(e) not in FOOT_ROLES or dd > H2_REACH_M:
            continue
        if not c.faced(e["id"]):
            if min([_d(_p(e), _p(a)) for a in fight] or [1e9]) > H2_NEAR_FIGHT_M or _odds(c, u, e)[0]:
                continue
            cost, side = dd - H2_FREE_BONUS, "front"
        else:
            nat = c.side(e, _p(u))
            side = None if not H2_SIDE_WALK else nat if c.free(e["id"], nat) else next(
                (s for s in (c.lateral(e, _p(u)), "rear") if c.can(e, s)), None)
            if side not in (None, "front") and not FL.may_round(c.tac, c.st, e, u):
                side = None   # FL1b: a free enemy (or a phalanx mover): its front only, no side walk
            if side is None:
                continue
            cost = dd
        if LK.LC3_ON and not LK.h2_ok(c, u, e, side): continue   # LC3: only an enemy LC1 lets this unit take
        if best is None or cost < best[0]:
            best = (cost, e, side)
    return (best[1], best[2]) if best else None


def _spread(c, mem):
    """Rule 1: one own unit per enemy side; extra line foot takes another enemy (or with H2_SIDE_WALK a free side)."""
    tac, cands = c.tac, []
    for u in c.own:                                   # units in melee hold the side they fight on
        if u["id"] in c.melee:
            mem["job"].pop(u["id"], None)
            for e in c.touch[u["id"]]:
                if e["id"] in c.foes:
                    c.add(e["id"], c.side(e, _p(u)), u["id"])
    for i, g in enumerate(c.groups):
        if g.get("task") != "attack" or len(g["units"]) != 1 or g.get("target") not in c.foes:
            continue
        u, e = c.st["by_id"].get(g["units"][0]), c.foes[g["target"]]
        if u is None or u["id"] in c.melee:
            continue
        if c.line_foot(u) and (g["name"].startswith(CLAUDE) or not g["name"].startswith(KEEP_PREFIX)) \
                and not F2B.busy(c, u) and arb_ok(c, u["id"]) \
                and not BT.held(tac, u["id"], c.now) \
                and not SOG.keeps(tac, c.st, g):   # fix 19.11.: GE1's shield, PK1's units; ARB1a claims; BA2; SPG1
            job = mem["job"].get(u["id"])
            ok = job is not None and job["kind"] != "fill" and _job_ok(c, u["id"], job, e["id"])
            if job is not None and not ok:
                mem["job"].pop(u["id"], None)
            cands.append((0 if ok else 1, _d(_p(u), _p(e)), u["id"], u, i, e, job if ok else None))
        elif not g.get("keep_range_m") and c.role(u) not in NO_HELP:
            c.add(e["id"], c.come_side(g, u, e), u["id"])   # other attackers keep the side they come from
    for _k, _dd, uid, u, i, e, job in sorted(cands, key=lambda r: r[:3]):
        if job and LK.LC3_ON and not LK.h2_ok(c, u, c.foes[job["t"]], job["side"], job): job = None   # LC3: LC1 rule
        if T.H2B_ON and F2B.stacked(c, i, u, e, job):     # H2b: a stacked unit (or H2 walker) waits only with a job
            continue
        if job and job["side"] not in (None, "front") and not FL.may_round(tac, c.st, c.foes[job["t"]], u):
            job = None   # FL1b: the enemy is free again (or u is a phalanx): no side walk
        if job and c.free(job["t"], job["side"]):     # a job holds while its side stays free of others
            c.add(job["t"], job["side"], uid)
            c.groups[i] = _side_group(c, u, c.foes[job["t"]], job)
            continue
        mem["job"].pop(uid, None)
        g = c.groups[i]
        nat = c.come_side(g, u, e)
        if c.free(e["id"], nat):
            c.add(e["id"], nat, uid)
            continue
        holder, claude = c.occ[e["id"]][nat][0], g["name"].startswith(CLAUDE) or __import__("twai_plantask").keeps_target(tac, uid, e["id"])
        near = c.lateral(e, _p(u))
        far = "left" if near == "right" else "right"
        opts = ({"front": (near, "rear"), "rear": (near, far), "left": ("rear", "front"),
                 "right": ("rear", "front")}[nat] if H2_SIDE_WALK else ())
        opts = opts if FL.may_round(tac, c.st, e, u) else tuple(s for s in opts if s == "front")   # FL1b: free enemy
        side = opts[0] if opts and c.can(e, opts[0]) else None    # (side walk) the near open side first,
        if side and LK.LC3_ON and not LK.h2_ok(c, u, e, side): side = None   # LC3: only where LC1 lets it
        alt = None if side or claude else _other(c, u, e)         # then another enemy along the front,
        side = side or (None if alt else next((s for s in opts[1:] if c.can(e, s)
                                               and (not LK.LC3_ON or LK.h2_ok(c, u, e, s))), None))   # the long way
        job, text = None, "stays, no free enemy or side near"
        if side:
            job = {"kind": "side", "t": e["id"], "side": side, "src": e["id"], "t0": c.now}
            text = "takes %s %s side" % (e["id"], side)
        elif alt:
            job = {"kind": "other", "t": alt[0]["id"], "side": alt[1], "src": e["id"], "t0": c.now}
            text = "takes %s %s" % (alt[0]["id"], "(unfaced)" if not c.faced(alt[0]["id"]) else alt[1] + " side")
        elif T.H2B_ON:                                            # H2b: else it joins the line beside the holder
            text = F2B.beside(c, i, u, e, holder, claude) or text
            if LK.LC3_ON and LK.h2_undo(c, i, u, g):   # LC3: no far slot beside the holder for line 1
                text = "stays, LC3: the slot beside %s is too far for line 1" % holder
        if job:
            mem["job"][uid] = job
            c.add(job["t"], job["side"], uid)
            c.groups[i] = _side_group(c, u, c.foes[job["t"]], job)
        tac.notes[uid] = "H2: " + text
        _say(tac, mem, ("q", uid, e["id"], text), c.now,
             "H2: %s queued behind %s vs %s: %s %s" % (uid, holder, e["id"], uid, text))


def _gap(c, e, fight):
    """(left unit, right unit, edge gap m) when e stands between two fighting own units at least H2_GAP_M apart."""
    lat, a0 = c.tac.axes()[1], c.tac.anchor or (0.0, 0.0)
    row = sorted([((u["x"] - a0[0]) * lat[0] + (u["z"] - a0[1]) * lat[1], u) for u in fight + [e]], key=lambda r: r[0])
    k = [i for i, (_l, u) in enumerate(row) if u is e][0]
    if 0 < k < len(row) - 1:
        (la, a), (lb, b) = row[k - 1], row[k + 1]
        gap = lb - la - (_width(a) + _width(b)) / 2.0
        return (a["id"], b["id"], gap) if gap >= H2_GAP_M else None
    return None


def _take(c, u, i, g):
    """Takes unit u out of group i (empty groups are dropped at the end) and adds its new group g."""
    old = c.groups[i]
    c.groups[i] = dict(old, units=[x for x in old["units"] if x != u["id"]])
    if old.get("positions"):
        c.groups[i]["positions"] = [p for p in old["positions"] if p.get("unit") != u["id"]]
    c.groups.append(g)


def _fill(c, mem):
    """Rule 2: unfaced enemy foot near the own fight (in a gap of the line or beside it) gets the nearest idle foot."""
    tac, now = c.tac, c.now
    fight = [u for u in c.own if u["id"] in c.melee]
    if not fight:
        return
    idle = []
    for i, g in enumerate(c.groups):
        if g["name"] in IDLE_GROUPS and g.get("task") in ("move", "halt"):
            idle += [(c.st["by_id"][x], i) for x in g["units"] if x in c.st["by_id"]
                     and c.line_foot(c.st["by_id"][x]) and not c.touch.get(x) and not F2B.busy(c, c.st["by_id"][x])]
    level = getattr(getattr(tac, "verdict", None), "level", "even")
    keep = 0 if level in RS.ALL_IN_LEVELS else max(0, int((tac.plan or {}).get("min_reserve", 1) or 0))
    for u, i in list(idle):                           # fill jobs that still hold
        job = mem["job"].get(u["id"]) or {}
        if job.get("kind") == "fill" and _job_ok(c, u["id"], job, "idle") and arb_ok(c, u["id"]):   # ARB1a
            _take(c, u, i, _grp(u["id"], c.foes[job["t"]], "attack"))
            c.add(job["t"], c.side(c.foes[job["t"]], _p(u)), u["id"])
            idle.remove((u, i))
        elif job.get("kind") == "fill":
            mem["job"].pop(u["id"], None)
    todo = [(min(_d(_p(e), _p(a)) for a in fight), e["id"], e) for e in c.foes.values()
            if c.role(e) in FOOT_ROLES and not c.faced(e["id"])]
    for dn, eid, e in sorted([t for t in todo if t[0] <= H2_NEAR_FIGHT_M], key=lambda t: t[:2]):
        n_res = sum(1 for v, _j in idle if tac.roles.get(v["id"]) == "reserve")   # the reserve keeps min_reserve
        pool = [(u, i) for u, i in idle if _d(_p(u), _p(e)) <= H2_REACH_M and (tac.roles.get(u["id"]) != "reserve"
                or n_res > keep) and tac.catchable(u, e, c.st)[0] and not _odds(c, u, e)[0]]
        pool = [r for r in pool if LK.h2_ok(c, r[0], e)] if LK.LC3_ON else pool   # LC3: line 1 only where LC1 lets it
        pool = [r for r in pool if not __import__("twai_grpcheck").leaves(tac, c.st, r[0], now)]   # GRP1: what it leaves
        if not pool:
            continue
        u, i = next((r for r in sorted(pool, key=lambda r: (_d(_p(r[0]), _p(e)), r[0]["id"]))
                     if arb_ok(c, r[0]["id"])), (None, None))   # ARB1a: a held unit is skipped, the next one goes
        if u is None:
            continue
        idle.remove((u, i))
        mem["job"][u["id"]] = {"kind": "fill", "t": eid, "side": None, "src": "idle", "t0": now}
        _take(c, u, i, _grp(u["id"], e, "attack"))
        c.add(eid, c.side(e, _p(u)), u["id"])
        gap = _gap(c, e, fight)
        if gap:
            text = "H2: gap %.0f m between %s and %s: %s fills (%s)" % (gap[2], gap[0], gap[1], u["id"], eid)
        else:
            text = "H2: %s unfaced %.0f m from the fight: %s takes it" % (eid, dn, u["id"])
        tac.notes[u["id"]] = "H2: takes unfaced %s" % eid
        _say(tac, mem, ("f", u["id"], eid), now, text)


def _check(c, mem):
    """Rule 3: veto clearly bad attacks of units out of melee on enemies nobody of ours touches."""
    tac = c.tac
    for i, g in enumerate(c.groups):
        if g.get("task") != "attack" or len(g["units"]) != 1 or g.get("target") not in c.foes:
            continue
        u, e = c.st["by_id"].get(g["units"][0]), c.foes[g["target"]]
        if (u is None or g["name"].startswith(NO_CHECK) or u["id"] in c.melee or u["id"] in c.skip
                or c.near_own.get(e["id"])):
            continue
        r, re_ = c.role(u), c.role(e)
        if r in CHARGE_ROLES or (r == "general" and u.get("kind") == "cav"):
            if g.get("attack_from") or g.get("keep_range_m") or not T.is_spear(tac.db.get(e["type"]) or {}, re_):
                continue
            rel, f = (u["x"] - e["x"], u["z"] - e["z"]), T.facing_vec(e.get("bearing")) or c.front(e)
            if math.hypot(rel[0], rel[1]) > T.CONTACT and T.angle_between(f, rel) < H2_BRACE_DEG                     and FL.FL1B_ON and not FL.bound(c.st, e, u):   # FL1b: free braced spears: wait facing them
                c.groups[i] = _grp(u["id"], e, "halt")
                tac.notes[u["id"]] = "H2: waits facing %s (free braced spears, FL1)" % e["id"]
                _say(tac, mem, ("vw", u["id"], e["id"]), c.now, "H2: veto %s charge into %s (free braced spears): "
                     "waits facing them (FL1)" % (u["id"], e["id"]))
            elif math.hypot(rel[0], rel[1]) > T.CONTACT and T.angle_between(f, rel) < H2_BRACE_DEG:
                side = c.lateral(e, _p(u))
                c.groups[i] = _grp(u["id"], e, "move", c.point(e, side))
                tac.notes[u["id"]] = "H2: round %s's %s side, never frontally into its spears" % (e["id"], side)
                _say(tac, mem, ("vc", u["id"], e["id"]), c.now, "H2: veto %s charge into %s (braced %s, frontal): "
                     "rides to its %s side first" % (u["id"], e["id"], _word(tac, e, re_), side))
        elif r in FOOT_ROLES and not tac.is_general(u):
            bad, mine, theirs, sup = _odds(c, u, e)
            if bad:
                c.groups[i] = _grp(u["id"], e, "halt")
                tac.notes[u["id"]] = "H2: holds, %s is too strong alone" % e["id"]
                _say(tac, mem, ("vf", u["id"], e["id"]), c.now, "H2: veto %s attack on %s (alone against %s: power "
                     "%.0f vs %.0f): holds" % (u["id"], e["id"], ", ".join([e["id"]] + sup), mine, theirs))


def apply(tac, st, groups, foes):
    """Changes the field groups in place (module text). Never raises: on an error the groups stay as they were."""
    keep = list(groups)
    FL.publish(tac, st)   # FL1: own pike and hoplite ids for the executor gate, FL1 log lines (never raises)
    try:
        if tac.phase != "engage" or not foes or getattr(tac, "hopeless", False):
            return
        mem = tac.__dict__.setdefault("_h2", {"job": {}, "said": {}})
        c = _Ctx(tac, st, groups, foes)
        _spread(c, mem)
        _fill(c, mem)
        if T.H2B_ON:
            F2B.after(c)   # H2b: flank fill, missile foot out of melee (the suicide check below covers them)
        arb_mark(c, "H2 ", "H2", H2_ARB_ON)   # ARB1a: claims of H2's units (the vetoes below are no take)
        _check(c, mem)
        groups[:] = [g for g in groups if g["units"]]
    except Exception as e:      # a running battle must not stop because of one rule
        if not tac.__dict__.get("h2_broken"):
            tac.h2_broken = True
            tac.log("H2: error (%s: %s), the groups stay as they were this tick" % (type(e).__name__, e))
        groups[:] = keep
