"""twai_front2b.py - H2b: the rest of H2 (switch H2B_ON in twai_tactics.py). Runs inside twai_front2.apply, so only with
FRONT2_ON, in the field and in the engage phase. Owner rules 17.11. (docs/Entscheidungen_BlockA.md "H2b"); evidence and
limits in docs/nachtraege/Nachtrag_H2b.md.
1. Stacked unit (line foot whose side of its target is taken by another own unit): it waits only with a job, in this
   order: cover a flank or the rear against enemy foot or cavalry coming round the own fight; cover the general; stand
   ready behind its losing holder as a reliever for H4 (line 2 / reserve only; H4 alone decides and hands over).
   Without a job it joins the line: H2's side walk or other enemy first, else a slot beside the holder (against an enemy
   twice as wide as the holder, or a free neighbour enemy; Claude's units keep their target).
2. Flank fill: an enemy in contact that hits own units only on their flank or rear, with no own unit facing it or
   coming at it, gets the nearest idle line foot.
3. Missile foot (kind "ranged"; PJ1 throwers of kind inf/cav throw, then charge) with ammunition never walks into
   melee: a lone attack gets keep_range_m, a shared attack or an engage radius near enemy melee gives it its own group.
H2's suicide check runs after rules 2 and 3, so it also checks every new H2b attack and Claude's attacks (owner rule).
H1 data (tac.h1 level/score) marks a losing holder and orders the flank fills; None when H1 is off or the unit unseen.
"""
import math
import sys

import twai_encircle as EN   # RL2 (switch EN.RL2_ON): relief for an encircled phalanx, gates for the flank fill
import twai_front2 as F2
import twai_relief2 as R2
import twai_spearsongen as SOG   # SPG1 (switch SOG.SPG1_ON): spears first against riders
import twai_tactics as T

H2B_COVER_M = 100.0      # threat: enemy foot or cavalry within this of an own unit in melee, this far beyond an end
H2B_ROUND_M = 20.0       # of the own line or behind the own fight, and moving or mounted (a standing foot unit beside
#                          the line is H2's unfaced enemy: attacked, not waited for)
H2B_COVER_AT_M = 30.0    # cover point: this far from the own fighting unit towards the threat
H2B_THREAT_S = 3         # a threat counts after this many seconds in a row (no job for a passing unit)
H2B_TAKEN_M = 40.0       # a threat with an own unit (not in melee) this close is covered already
H2B_GEN_NEAR_M = 100.0   # general cover: the stacked unit at most this far from the general ...
H2B_GEN_THREAT_M = 80.0  # ... an enemy (not in contact) this close to the general ...
H2B_GEN_GUARD_M = 30.0   # ... and no other own unit this close to him
H2B_GEN_AT_M = 15.0      # cover point: this far from the general towards the threat
H2B_LOSE_LEVEL = 3       # holder losing: H1 level (worn) at or above this ...
H2B_LOSE_SCORE = 40      # ... or H1 break score at or above this (shaken); without H1: twai_relief2.losing
H2B_STANDBY_M = 35.0     # reserve wait: this far behind the holder (H4 takes no reliever within 35 m of an enemy)
H2B_WIDE = 2.0           # beside the holder on the same enemy: enemy at least this many times as wide as the holder
H2B_GAP_M = 4.0          # slot beside the holder: this much space between the two units
H2B_BESIDE_M = 60.0      # a neighbour enemy at most this far from the slot
H2B_BESIDE_S = 30        # walk to the slot at most this long, then attack
H2B_FLANK_DEG = 60.0     # an own unit faces an enemy within this angle of its bearing
H2B_MISSILE_KEEP_M = 70  # missile foot attacks keep this range (as the tactician's missile groups)
H2B_MISSILE_NEAR_M = 20.0  # engage radius plus this: an enemy melee unit near enough to pull missile foot in
H2B_ENGAGE_M = 30.0      # cover jobs defend their place against enemies this close
H2B_BUSY = True          # fix 19.11. (game test 20261119_113034, A1.4 four jobs in 4 s): H2 and H2b take no job from a
                         # unit another module holds (the foot unit the general rides to, PK1's holders and flankers)
H2B_REAL_HIT = True      # fix 19.11.: a flank fill only for own units in melee (NR1 rule), not for one giving ground
H2B_ARB_ON = True        # ARB1a (Plan_ARB.md): H2b's flank fill and missile takes ask twai_arbclaim, claims written
H2B_PK1_AGE = 10         # PK1's memory counts while its last tick is at most this many ticks old (ticks can jump)
MISSILE_FOOT = ("missile_inf", "javelin_inf")
NO_THREAT = ("missile_inf", "javelin_inf", "artillery", "missile_cav")
GEN_BUSY = ("Guard general",)
NO_TOUCH = ("Flank ", "Last stand", "Withdraw", "Retreat", "Escape", "Relief", "Guard general")


def _mem(tac):
    return tac.__dict__.setdefault("_h2b", {"said": {}, "beside": {}, "claimed": (None, set()), "seen": {}})


def _claimed(c):
    """Threats, generals and holders that already have a stacked unit this tick."""
    mem = _mem(c.tac)
    if mem["claimed"][0] != c.now:
        mem["claimed"] = (c.now, set())
    return mem["claimed"][1]


def _busy(tac, now):
    """Unit ids other modules hold: GE1's shield (twai_genescape.shield) and PK1's holder (A) and recruited flanker (F)
    per pike case. Read only; a missing or changed memory gives an empty part."""
    out = set()
    try:
        out |= set(__import__("twai_genescape").shield(tac, now))
    except Exception:  # noqa
        pass
    try:
        m = tac.__dict__.get("_pk1") or {}
        if getattr(sys.modules.get("twai_pikes"), "PK1_ON", False) and m.get("tick") is not None \
                and 0 <= now - m["tick"] <= H2B_PK1_AGE:
            for s in (m.get("P") or {}).values():
                out |= {s.get("a")} | ({s.get("f")} if s.get("rec") else set())
    except Exception:  # noqa
        pass
    out.discard(None)
    return out


def busy(c, u):
    """Fix 19.11. (H2B_BUSY): True when another module holds u this tick, so u is no H2 candidate (_spread, _fill) and no
    idle unit for H2b's flank fill (cached per tick on the context). line_foot stays as it was (F3 and H2b's line extent
    use it). H2B_ON off: False, so H2 alone works as before."""
    if not (H2B_BUSY and T.H2B_ON):
        return False
    b = c.__dict__.get("busy")
    if b is None:
        b = c.busy = _busy(c.tac, c.now)
    return u["id"] in b


def _broken(tac, e):
    if not tac.__dict__.get("h2b_broken"):
        tac.h2b_broken = True
        tac.log("H2b: error (%s: %s), H2b leaves the groups as they were this tick" % (type(e).__name__, e))


def _dir(a, b):
    return F2._unit((b[0] - a[0], b[1] - a[1])) or (0.0, 1.0)


def _toward(a, b, k):
    v = _dir(a, b)
    return (a[0] + v[0] * k, a[1] + v[1] * k)


def _move(name, uid, p, e, engage=None):
    g = {"name": "H2b %s %s" % (name, uid), "units": [uid], "task": "move", "to": [p[0], p[1]], "shape": "free",
         "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "face": [e["x"], e["z"]], "run": True}
    if engage:
        g["engage_within_m"] = engage
    return g


def _h1(tac, uid):
    h1 = getattr(tac, "h1", None)
    if h1 is None:
        return None, None
    try:
        return h1.level(uid), h1.score(uid)
    except Exception:  # noqa
        return None, None


def _facing(u, e):
    f = T.facing_vec(u.get("bearing"))
    return f is not None and T.angle_between(f, (e["x"] - u["x"], e["z"] - u["z"])) < H2B_FLANK_DEG


# --- rule 1: a stacked unit waits only with a job ---------------------------------------------------------------------
def _threats(c):
    """Enemy foot or cavalry out of contact, near the own fight, beyond its ends or behind its front, not covered."""
    fight = [a for a in c.own if a["id"] in c.melee]
    mem = _mem(c.tac)
    if not fight:
        mem["seen"] = {}
        return []
    if mem.get("t_at") == c.now:
        return mem["t_list"]
    fwd, lat = c.tac.axes()
    a0 = c.tac.anchor or (0.0, 0.0)

    def fl(p):
        return ((p[0] - a0[0]) * fwd[0] + (p[1] - a0[1]) * fwd[1], (p[0] - a0[0]) * lat[0] + (p[1] - a0[1]) * lat[1])
    xs = [fl(F2._p(a)) for a in fight + [a for a in c.own if c.line_foot(a)]]
    lo, hi, back = min(x[1] for x in xs), max(x[1] for x in xs), min(fl(F2._p(a))[0] for a in fight)
    out = []
    for e in c.foes.values():
        if (c.role(e) in NO_THREAT or c.near_own.get(e["id"]) or e["id"] in c.target.values()
                or not (e.get("moving") or T.is_cav(c.role(e)) or c.tac.is_cav_unit(e))):
            continue
        dn = min(F2._d(F2._p(e), F2._p(a)) for a in fight)
        f, s = fl(F2._p(e))
        if dn > H2B_COVER_M or not (s < lo - H2B_ROUND_M or s > hi + H2B_ROUND_M or f < back - H2B_ROUND_M):
            continue
        if any(a["id"] not in c.melee and F2._d(F2._p(a), F2._p(e)) <= H2B_TAKEN_M for a in c.own):
            continue
        out.append((dn, e["id"], e, min(fight, key=lambda a: F2._d(F2._p(a), F2._p(e)))))
    seen = mem["seen"]
    seen.update({k: seen.get(k, c.now) for _d, k, _e, _n in out})
    for k in [k for k in seen if k not in {t[1] for t in out}]:
        seen.pop(k)
    mem["t_at"], mem["t_list"] = c.now, sorted([t for t in out if c.now - seen[t[1]] >= H2B_THREAT_S],
                                               key=lambda t: t[:2])
    return mem["t_list"]


def _cover(c, u):
    taken = _claimed(c)
    for _dn, eid, e, near in _threats(c):
        if eid not in taken and F2._d(F2._p(u), F2._p(e)) <= F2.H2_REACH_M:
            taken.add(eid)
            k = min(H2B_COVER_AT_M, F2._d(F2._p(near), F2._p(e)) / 2.0)
            return (_move("cover", u["id"], _toward(F2._p(near), F2._p(e), k), e, H2B_ENGAGE_M),
                    "covers the %s against %s (coming round %s)" % ("rear" if _behind(c, e, near) else "flank", eid,
                                                                   near["id"]), eid)
    return None


def _behind(c, e, near):
    f = T.facing_vec(near.get("bearing"))
    return f is not None and T.angle_between(f, (e["x"] - near["x"], e["z"] - near["z"])) > 180.0 - F2.H2_FRONT_DEG


def _general(c, u):
    gens = [g for g in c.own if c.tac.is_general(g) and g["id"] != u["id"] and g["id"] not in c.melee]
    if not gens or any(g["name"].startswith(GEN_BUSY) for g in c.groups):
        return None
    gen = min(gens, key=lambda g: F2._d(F2._p(g), F2._p(u)))
    gp, taken = F2._p(gen), _claimed(c)
    if ("gen", gen["id"]) in taken or F2._d(gp, F2._p(u)) > H2B_GEN_NEAR_M:
        return None
    if any(a["id"] not in (u["id"], gen["id"]) and F2._d(F2._p(a), gp) <= H2B_GEN_GUARD_M for a in c.own):
        return None
    th = [e for e in c.foes.values() if c.role(e) not in NO_THREAT and not c.near_own.get(e["id"])
          and F2._d(F2._p(e), gp) <= H2B_GEN_THREAT_M]
    if not th:
        return None
    e = min(th, key=lambda x: (F2._d(F2._p(x), gp), x["id"]))
    taken.add(("gen", gen["id"]))
    return (_move("general", u["id"], _toward(gp, F2._p(e), H2B_GEN_AT_M), e, H2B_ENGAGE_M),
            "covers the general %s against %s" % (gen["id"], e["id"]), e["id"])


def _losing(c, h):
    lev, sc = _h1(c.tac, h["id"])
    if lev is not None or sc is not None:
        return (lev or 0) >= H2B_LOSE_LEVEL or (sc or 0) >= H2B_LOSE_SCORE
    try:
        return bool(R2.losing(c.tac, h, c.touch.get(h["id"]) or [], c.now)[0])
    except Exception:  # noqa
        return False


def _reserve(c, u, e, holder):
    """Ready behind a losing holder; H4 (twai_relief2) picks it as reliever and hands over, nothing else here."""
    h = c.st["by_id"].get(holder) if holder else None
    if h is None or c.tac.roles.get(u["id"]) not in R2.FOOT_FROM or holder not in c.melee:
        return None
    jobs = (getattr(c.tac, "_h4", None) or {}).get("jobs", {})
    if holder in jobs or ("hold", holder) in _claimed(c) or not _losing(c, h):
        return None
    _claimed(c).add(("hold", holder))
    p = _toward(F2._p(h), (2 * h["x"] - e["x"], 2 * h["z"] - e["z"]), H2B_STANDBY_M)
    return (_move("reserve", u["id"], p, e), "waits behind losing %s as reliever for H4" % holder, holder)


def stacked(c, i, u, e, job):
    """Hook in twai_front2._spread: True when a stacked unit (its side of e taken by a unit in melee) or a unit on an H2
    side or other job got an H2b job (its group is replaced)."""
    try:
        occ = c.occ.get(e["id"], {}).get(c.come_side(c.groups[i], u, e)) or []
        holder = occ[0] if occ and occ[0] in c.melee else None
        if holder is None and not job:
            return False
        for how in (lambda: _cover(c, u), lambda: _general(c, u), lambda: _reserve(c, u, e, holder)):
            r = how()
            if r:
                c.groups[i], text, key = r
                c.tac.__dict__.get("_h2", {}).get("job", {}).pop(u["id"], None)    # an H2 side job ends here
                c.tac.notes[u["id"]] = "H2b: " + text
                F2._say(c.tac, _mem(c.tac), ("j", u["id"], c.groups[i]["name"].split()[1], key), c.now,
                        "H2b: %s %s vs %s: %s" % (u["id"], "stacked behind %s" % holder if holder else "on its H2 job",
                                                  e["id"], text))
                return True
        return False
    except Exception as x:  # noqa
        _broken(c.tac, x)
        return False


def beside(c, i, u, e, holder, claude):
    """Hook in twai_front2._spread (no side, no other enemy): a slot beside the holder, then attack. Returns the text."""
    try:
        return _beside(c, i, u, e, holder, claude)
    except Exception as x:  # noqa
        _broken(c.tac, x)
        return None


def _beside(c, i, u, e, holder, claude):
    h = c.st["by_id"].get(holder)
    if h is None:
        return None
    f = c.front(e)
    r, k = (f[1], -f[0]), F2._width(h) / 2.0 + F2._width(u) / 2.0 + H2B_GAP_M
    slots = [(h["x"] + r[0] * k * s, h["z"] + r[1] * k * s) for s in (1, -1)]
    slots = [p for p in slots if not any(a["id"] not in (u["id"], holder) and F2._d(F2._p(a), p) < F2._width(u) / 2.0
                                         for a in c.own)]
    if not slots:
        return None
    t = None
    if F2._width(e) >= H2B_WIDE * F2._width(h):
        t, p = e, min(slots, key=lambda q: F2._d(q, F2._p(e)))
    elif not claude:
        best = [(F2._d(q, F2._p(x)), x["id"], x, q) for q in slots for x in c.foes.values() if x["id"] != e["id"]
                and c.role(x) in F2.FOOT_ROLES and c.free(x["id"], "front") and F2._d(q, F2._p(x)) <= H2B_BESIDE_M
                and not F2._odds(c, u, x)[0]]
        if best:
            _dd, _xid, t, p = min(best, key=lambda b: b[:2])
    if t is None:
        return None
    mem = _mem(c.tac)["beside"]
    job = mem.get(u["id"])
    if not job or job[0] != t["id"] or c.now - job[1] > 2 * H2B_BESIDE_S:
        job = mem[u["id"]] = (t["id"], c.now)
    if F2._d(F2._p(u), p) > F2.H2_REACHED_M and c.now - job[1] < H2B_BESIDE_S:
        c.groups[i] = _move("beside", u["id"], p, t)
    else:
        c.groups[i] = dict(F2._grp(u["id"], t, "attack"), name="H2b beside %s" % u["id"])
    c.add(t["id"], "front", u["id"])
    return "joins the line beside %s against %s%s" % (holder, t["id"], " (twice as wide)" if t is e else "")


# --- rule 2: flank fill -------------------------------------------------------------------------------------------------
def _idle(c):
    tac, out = c.tac, []
    for i, g in enumerate(c.groups):
        if g["name"] in F2.IDLE_GROUPS and g.get("task") in ("move", "halt"):
            out += [(c.st["by_id"][x], i) for x in g["units"] if x in c.st["by_id"]
                    and c.line_foot(c.st["by_id"][x]) and not c.touch.get(x) and not busy(c, c.st["by_id"][x])]
    level = getattr(getattr(tac, "verdict", None), "level", "even")
    keep = 0 if level in F2.RS.ALL_IN_LEVELS else max(0, int((tac.plan or {}).get("min_reserve", 1) or 0))
    return out, keep


def _flankers(c):
    """(order key, enemy, victims): enemies in contact facing no own unit, nobody of ours on the way to them."""
    coming = {g["units"][0]: g.get("target") for g in c.groups if g.get("task") == "attack" and len(g["units"]) == 1}
    out = []
    for eid, vics in c.near_own.items():
        e = c.foes.get(eid)
        if e is None or c.role(e) in ("artillery",) or any(_facing(v, e) for v in vics):
            continue
        if H2B_REAL_HIT:   # fix 19.11.: victims in melee only (11:43:12 A1.3 ran back from the pikes, 0 men lost)
            vics = [v for v in vics if v["id"] in c.melee]
            if not vics:
                continue
        if any(t == eid and uid not in {v["id"] for v in vics} for uid, t in coming.items()):
            continue
        lev = max([_h1(c.tac, v["id"])[0] or 0 for v in vics])
        out.append(((-lev, min(F2._d(F2._p(v), F2._p(e)) for v in vics), eid), e, vics))
    return sorted(out, key=lambda t: t[0])


def _flank_fill(c, mem):
    tac = c.tac
    hits = _flankers(c)
    if not hits:
        return
    idle, keep = _idle(c)
    for _k, e, vics in hits:
        n_res = sum(1 for v, _j in idle if tac.roles.get(v["id"]) == "reserve")
        pool = [(u, i) for u, i in idle if F2._d(F2._p(u), F2._p(e)) <= F2.H2_REACH_M
                and (tac.roles.get(u["id"]) != "reserve" or n_res > keep) and tac.catchable(u, e, c.st)[0]
                and not F2._odds(c, u, e)[0]]
        pool = SOG.prefer(tac, pool, e)   # SPG1: spears first against a rider
        if not pool:
            continue
        u, i = next((r for r in sorted(pool, key=lambda r: (F2._d(F2._p(r[0]), F2._p(e)), r[0]["id"]))
                     if F2.arb_ok(c, r[0]["id"], "H2b", H2B_ARB_ON)   # ARB1a: held units skipped
                     and EN.fill_ok(c, r[0], e)), (None, None))   # RL2: refused or skipped units, the next one
        if u is None:
            continue
        idle.remove((u, i))
        F2._take(c, u, i, dict(F2._grp(u["id"], e, "attack"), name="H2b flank %s" % u["id"]))
        c.add(e["id"], c.side(e, F2._p(u)), u["id"])
        EN.picked(c, u["id"], e["id"])   # RL2: a late pass that undoes the pick skips the unit next tick
        names = ", ".join(sorted(v["id"] for v in vics))
        tac.notes[u["id"]] = "H2b: into %s, which hits %s in the flank" % (e["id"], names)
        F2._say(tac, mem, ("ff", u["id"], e["id"]), c.now,
                "H2b: %s hits %s in the flank, nobody faces it: %s takes it" % (e["id"], names, u["id"]))


# --- rule 3: missile foot never walks into melee ------------------------------------------------------------------------
def _missile(c, mem):
    tac = c.tac
    for i in range(len(c.groups)):
        for uid in list(c.groups[i]["units"]):
            g, u = c.groups[i], c.st["by_id"].get(uid)
            if (u is None or c.role(u) not in MISSILE_FOOT or u.get("kind") != "ranged" or uid in c.melee or uid in c.skip or g.get("melee")
                    or g["name"].startswith(NO_TOUCH) or (u.get("ammo") is not None and u["ammo"] <= 0)):
                continue
            if g.get("task") == "attack":
                e = c.foes.get(g.get("target"))
                if e is None or g.get("keep_range_m") or c.role(e) in NO_THREAT:
                    continue
                if len(g["units"]) == 1:
                    c.groups[i] = dict(g, keep_range_m=H2B_MISSILE_KEEP_M)
                elif not F2.arb_ok(c, uid, "H2b", H2B_ARB_ON):   # ARB1a: a held unit keeps its group
                    continue
                else:
                    F2._take(c, u, i, dict(F2._grp(uid, e, "attack"), name="H2b shoot %s" % uid,
                                           keep_range_m=H2B_MISSILE_KEEP_M))
                text = "shoots %s from %d m" % (e["id"], H2B_MISSILE_KEEP_M)
            elif g.get("engage_within_m") and not g.get("keep_range_m"):
                rad = float(g["engage_within_m"]) + H2B_MISSILE_NEAR_M
                near = [e for e in c.foes.values() if c.role(e) not in NO_THREAT and F2._d(F2._p(u), F2._p(e)) <= rad]
                if not near or not F2.arb_ok(c, uid, "H2b", H2B_ARB_ON):   # ARB1a
                    continue
                e = min(near, key=lambda x: (F2._d(F2._p(u), F2._p(x)), x["id"]))
                F2._take(c, u, i, {"name": "H2b hold %s" % uid, "units": [uid], "task": "halt", "face": [e["x"], e["z"]]})
                text = "holds and shoots, %s is %.0f m away" % (e["id"], F2._d(F2._p(u), F2._p(e)))
            else:
                continue
            tac.notes[uid] = "H2b: " + text
            F2._say(tac, mem, ("m", uid, e["id"]), c.now,
                    "H2b: veto %s walk into melee with %s (missile foot, ammo %s): %s" % (uid, e["id"], u.get("ammo"), text))


def after(c):
    """Hook in twai_front2.apply after _fill, before the suicide check: flank fill, then missile foot."""
    keep = list(c.groups)
    try:
        mem = _mem(c.tac)
        _threats(c)          # every tick, so a threat's first sight stays right
        EN.relieve(c, mem)   # RL2: one reliever per enemy on the flank or rear of a phalanx in melee
        _flank_fill(c, mem)
        _missile(c, mem)
        F2.arb_mark(c, "H2b ", "H2b", H2B_ARB_ON)   # ARB1a: claims of H2b's units (stacked, beside, flank, missile)
    except Exception as x:  # noqa
        _broken(c.tac, x)
        c.groups[:] = keep
