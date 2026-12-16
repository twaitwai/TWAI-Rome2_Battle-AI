"""twai_gangup.py - F3: several own units on one enemy (switch F3_ON in twai_tactics.py, field only). Owner rules 17.11.
(twai_dev/docs/Entscheidungen_BlockA.md "F3"), evidence in docs/nachtraege/Nachtrag_F3.md. One call per tick on the
final field groups (apply, before F5 and H2), plus a filter in Tactician.routing_prey (free_prey).
1. One pursuer per routing enemy. Old code: routing_prey gave every hammer and the general the nearest router, so two
   hammers and the general could chase the same one. Now a router pursued by one own unit is no prey for the others
   (claims, sticky across ticks). Same tick collisions: the old pursuer keeps it, else a rider before the general, else
   the nearest; the others take another free router (routing_prey, its safety filter) or the hammer arc (flank_order).
2. Two angles: own attackers on one enemy come from directions at least F3_MIN_DEG apart (the enemy front as H2 sees
   it). A stacked attacker takes its near flank, the rear or a walk to the far flank (H2 side point), the first one
   free; cavalry never the front of spears or pikes. Line foot stays with H2; melee, relief, general and Claude's
   targets are not moved (Claude's attack only gets attack_from). No free angle: a hammer drops that target for
   F3_BLOCK_S (the tactician's pair block) and takes its next one, others hold facing the enemy.
3. Gang up: free shock or melee cavalry on one flank (same side of the army axis) gangs up, 2 to F3_GANG_MAX riders,
   on the enemy general when target_safe says his own troops do not cover him, or on an enemy away from the main fight
   (F3_AWAY_M from every melee) that one rider alone would not beat (combat stats, twai_gangpower). Riders are
   added nearest first until they have F3_GANG_RATIO times the enemy strength (free helpers within H2_SUPPORT_M count);
   short with F3_GANG_MAX: no gang. No gang with a chaser near the target (F5 chaser rule) or on a target at break 90+
   (B2b). A gang holds F3_GANG_S at most and ends when the target routs, dies, leaves sight or gets cover.
   ARB1d (F3_ARB_ON): a rider another module holds (twai_arbclaim.may_take as F3, class shape) is no gang rider and
   leaves a kept gang; every gang rider gets claim src F3 each tick, released when the gang ends or lets it go.
   Pursuit and the angle rule take no unit and ask nothing.
   ARB2 (F3_ARB2_ON): an extra pursuer and an angle candidate another module holds (the same ask) keep their job; a held
   angle candidate still counts as a used direction. Both write no claim.
State in tac._f3. Never raises.
"""
import math
import sys

import twai_cavcycle as CC
import twai_cavspear as CSP   # SP2 fix 15.12.: the one spear gate
import twai_flankrule as FL   # FL1b (switch FL.FL1B_ON): no angle, side walk or attack_from on a free enemy
import twai_front2 as F2
import twai_gangpower as GP
import twai_noretreat as NR
import twai_wingpic as WPC   # REPLY1 fix 15.12.: no gang on a free rider or general of a cover side
import twai_spearguard as SPG   # D1 19.11.: pike blocks only from more than SPG.PIKE_MIN_DEG (read only)
import twai_tactics as T

F3_MIN_DEG = 60.0         # owner: two attackers of one enemy come from directions at least this far apart
F3_BLOCK_S = 20           # a hammer without a free angle drops that target this long (tactician pair block)
F3_PREY_M = 250.0         # an extra pursuer looks for another router this close (as hammer_groups)
F3_GANG_MAX = 3           # owner: 2 to 3 riders gang up
F3_GANG_RATIO = 1.5       # the gang needs this many times the enemy power (outnumbering)
KU_F3_ON = True            # KU1 fix 15.12.: the gang's power over the enemy power is judged by twai_judge (goal, kind) instead of F3_GANG_RATIO; False = F3_GANG_RATIO
F3_ALONE_RATIO = 1.2      # one rider with this many times the enemy power wins alone: no gang
F3_GANG_M = 250.0         # riders this close to the target can join
F3_AWAY_M = 100.0         # "away from the main fight": no own or enemy unit in melee this close to the target
F3_BUSY_M = 60.0          # a rider this close to its own attack target is busy (about to hit)
F3_BREAK_SKIP = 90        # no gang on a target at this break score (B2b: about to rout)
F3_GANG_S = 60            # a gang holds at most this long
F3_SAY_S = 60             # the same log line again after this long at the earliest
GANG_ROLES = ("shock_cav", "melee_cav")
FREE_GROUPS = ("Hammer ", "Flank ", "others", "F3 gang")
F3_ARB_ON = True          # ARB1d (Plan_ARB.md): a gang asks twai_arbclaim.may_take before it takes or keeps a rider
                          # and writes its claim (src F3, class shape 50); False = as before
F3_ARB2_ON = True         # ARB2 (Plan_ARB.md): pursuit and the angle rule leave a unit another module holds alone
                          # (asks as F3, needs F3_ARB_ON); False = as before


from twai_unitq import xz_float as _p
from twai_unitq import mod_get as _mod   # ARB5 fix 15.12.: the rider offer


from twai_unitq import unit_vec as _unit
from twai_unitq import say_every as _say_every   # P2b B say


def _mem(tac, now):
    m = tac.__dict__.get("_f3")
    if m is None or (m["tick"] is not None and now < m["tick"]):     # a new battle
        m = tac._f3 = {"claim": {}, "gang": {}, "walk": {}, "said": {}, "tick": None}
    m["tick"] = now
    return m


def _say(tac, mem, key, now, text):
    _say_every(tac, mem, key, now, text, F3_SAY_S)


from twai_unitq import h1_score as _h1   # P2b T17 M8


def _power(c, u, e):
    return GP.strength(c.tac, u, e, c.f3_help)


def _single(c, uid, new):
    gof = CC._group_of(c.groups)
    CC._put(c.groups, gof, uid, new)


def _acl():
    return sys.modules.get("twai_arbclaim") or __import__("twai_arbclaim")


def _arb_ok(c, uid, log=False):
    """ARB1d: True when a gang may take or keep uid now: no claim, run out, F3's own, or a lower class
    (twai_arbclaim.may_take; equal shape claims of H2, H2b, PK1, PR2 wait). Switch off or an error: True."""
    if not F3_ARB_ON:
        return True
    try:
        return bool(_acl().may_take(c.tac, uid, "F3", c.now, log=log))
    except Exception:  # noqa
        return True


def _arb_mark(c, uid, eid):
    """ARB1d: the F3 claim of a gang rider, rewritten every tick the gang keeps it. Never raises."""
    if F3_ARB_ON:
        try:
            _acl().write(c.tac, uid, "F3", "F3 gang %s" % eid, c.now)
        except Exception:  # noqa
            pass


def _arb_free(c, uids):
    """ARB1d: drops F3's own claims of uids (the gang ended or let them go); other claims stay. Never raises."""
    if F3_ARB_ON:
        try:
            A = _acl()
            for uid in uids:
                if (A.claim_of(c.tac, uid) or {}).get("src") == "F3":
                    A.release(c.tac, uid)
        except Exception:  # noqa
            pass


def free_prey(tac, u, prey):
    """Hook in Tactician.routing_prey: a router another own unit pursues (claim of the last tick) is no prey for u."""
    claim = (tac.__dict__.get("_f3") or {}).get("claim") or {}
    # Fix 24.11. (LV1 iv3 I6): a router another rider rides down under PU2 is no prey either
    pu2 = ((tac.__dict__.get("_pu2") or {}).get("job") or {})
    taken = set(eid for uid, eid in pu2.items() if uid != u["id"])
    return [e for e in prey if claim.get(e["id"]) in (None, u["id"]) and e["id"] not in taken]


# --- 1. one pursuer per routing enemy ---------------------------------------------------------------------------------
def _pursuit(c, mem):
    tac, st, by = c.tac, c.st, c.st["by_id"]
    chase = {}
    for g in list(c.groups):
        t = by.get(g.get("target") or "")
        if g.get("task") == "attack" and g.get("pursue") and t is not None and t.get("routing") and t["men"] > 0:
            for uid in g["units"]:
                if uid in by:
                    chase.setdefault(t["id"], []).append(uid)
    old, claim, extra = mem["claim"], {}, []
    for eid, uids in chase.items():
        e = by[eid]
        keep = min(uids, key=lambda x: (old.get(eid) != x, tac.is_general(by[x]), T.dist(_p(by[x]), _p(e))))
        claim[eid] = keep
        extra += [(x, eid, keep) for x in uids if x != keep]
    mem["claim"] = claim
    fwd, lat = tac.axes()
    for uid, eid, keep in extra:
        if F3_ARB2_ON and not _arb_ok(c, uid, True):   # ARB2: held by another module, keeps its job
            continue
        u = by[uid]
        p = tac.routing_prey(st, u, c.foes_list, F3_PREY_M)        # free_prey drops the claimed routers
        if p is not None:
            claim[p["id"]] = uid
            g = {"name": "Pursuit %s" % uid, "units": [uid], "task": "attack", "target": p["id"], "run": True,
                 "pursue": True, "on_target_lost": "halt"}
            text = "takes %s instead" % p["id"]
        elif tac.roles.get(uid) in ("hammer_left", "hammer_right") and c.foes_list:
            s = 1 if tac.lat_of(u, tac.anchor, lat) >= 0 else -1
            g = tac.flank_order(st, u, c.foes_list, s, fwd, lat)
            text = "back to the hammer arc"
        else:
            g = {"name": "F3 holds %s" % uid, "units": [uid], "task": "halt", "engage_within_m": 40}
            text = "holds"
        _single(c, uid, g)
        tac.notes[uid] = "F3: %s pursues %s, %s" % (keep, eid, text)
        _say(tac, mem, ("p", uid, eid), c.now, "F3: %s leaves the pursuit of %s to %s (one pursuer per router): %s"
             % (uid, eid, keep, text))


# --- 2. two angles ----------------------------------------------------------------------------------------------------
def _dir(c, e, u, how):
    """Direction (from the enemy) an attacker comes from: natural (where it stands), near flank, rear, far flank or a
    named side ("left", "right": a walk job)."""
    if how == "rear":
        f = c.front(e)
        return (-f[0], -f[1])
    if how in ("flank", "far", "left", "right"):
        near = c.lateral(e, _p(u))
        side = near if how == "flank" else how if how in ("left", "right") else ("left" if near == "right" else "right")
        q = c.point(e, side)
        return _unit((q[0] - e["x"], q[1] - e["z"])) or c.front(e)
    return _unit((u["x"] - e["x"], u["z"] - e["z"])) or c.front(e)


def _ok(c, e, u, d, taken):
    if any(T.angle_between(d, t) < F3_MIN_DEG for t in taken):
        return False
    spear, a = T.is_spear(c.tac.db.get(e["type"]) or {}, c.role(e)), T.angle_between(c.front(e), d)
    return not (T.is_cav(c.role(u)) and (spear and a < F2.H2_BRACE_DEG or SPG.pike_front(a) and SPG.pike_db(c.tac, e)))


def _pick(c, e, u, first, taken):
    """First approach (natural, flank, rear, far) with a free angle, as (how, direction); None when none is free."""
    for how in (first, "flank", "rear", "far"):
        d = _dir(c, e, u, how)
        if _ok(c, e, u, d, taken):
            return how, d
    return None


def _taken(c, e, gang):
    """Directions already used at e: own units touching it, fixed attackers (H2 line foot, relief, general ...)."""
    out = [_unit((u["x"] - e["x"], u["z"] - e["z"])) for u in c.near_own.get(e["id"], [])]
    return [d for d in out if d] + [d for (_uid, d) in gang.get(e["id"], [])]


def _managed(c, g):
    """(unit, enemy) of an attack group F3 may spread, or None."""
    if g.get("task") != "attack" or len(g["units"]) != 1 or g.get("pursue") or g.get("keep_range_m"):
        return None
    u, e = c.st["by_id"].get(g["units"][0]), c.foes.get(g.get("target"))
    if u is None or e is None or u["id"] in c.skip or c.role(u) in F2.NO_HELP or e in c.touch.get(u["id"], []):
        return None
    if g["name"].startswith(F2.KEEP_PREFIX) or (T.FRONT2_ON and c.line_foot(u)):
        return None
    return u, e


def _fixed(c, g):
    """(unit, enemy) of another attack that keeps its angle (line foot, general, Claude's keep groups ...), or None."""
    if g.get("task") != "attack" or len(g["units"]) != 1 or g.get("pursue") or g.get("keep_range_m"):
        return None
    u, e = c.st["by_id"].get(g["units"][0]), c.foes.get(g.get("target"))
    if u is None or e is None or c.role(u) in F2.NO_HELP or e in c.touch.get(u["id"], []):
        return None
    return u, e


def _spread(c, mem, gang):
    tac, cands, fixed = c.tac, [], {}
    for i, g in enumerate(c.groups):
        m = _managed(c, g)
        if m and F3_ARB2_ON and not g["name"].startswith("F3 gang") and not _arb_ok(c, m[0]["id"]):
            # ARB2: held by another module: not re-aimed, its angle counts as used
            fixed.setdefault(m[1]["id"], []).append(_dir(c, m[1], m[0], g.get("attack_from")))
        elif m and not g["name"].startswith("F3 gang"):
            cands.append((T.dist(_p(m[0]), _p(m[1])), m[0]["id"], i, m[0], m[1]))
        elif not m and not g["name"].startswith("F3 gang") and _fixed(c, g):
            u, e = _fixed(c, g)
            fixed.setdefault(e["id"], []).append(_dir(c, e, u, g.get("attack_from")))
    taken = {}
    for _dd, uid, i, u, e in sorted(cands, key=lambda r: r[:2]):
        tk = taken.setdefault(e["id"], _taken(c, e, gang) + fixed.get(e["id"], []))
        g = c.groups[i]
        job = mem["walk"].get(uid)
        if job and (job["t"] != e["id"] or c.now - job["t0"] >= F2.H2_JOB_S):
            mem["walk"].pop(uid, None)
            job = None
        if not FL.may_round(tac, c.st, e, u):   # FL1b: free target: no angle job (frontal or wait, executor FL1)
            mem["walk"].pop(uid, None)
            tk.append(_dir(c, e, u, None))
            continue
        nat = job["side"] if job else g.get("attack_from")
        d = _dir(c, e, u, nat)
        if not tk or _ok(c, e, u, d, tk):
            tk.append(d)
            if job:
                c.groups[i] = dict(F2._side_group(c, u, e, job), name="F3 side %s" % uid)
            continue
        pk = _pick(c, e, u, nat, tk)
        claude = g["name"].startswith(F2.CLAUDE)
        if pk and pk[0] == "far" and not claude:
            job = mem["walk"][uid] = {"t": e["id"], "side": "left" if c.lateral(e, _p(u)) == "right" else "right",
                                      "t0": c.now}
            c.groups[i] = dict(F2._side_group(c, u, e, job), name="F3 side %s" % uid)
            text = "walks round to its %s flank" % job["side"]
        elif pk and pk[0] != "far":
            c.groups[i] = dict(g, attack_from=pk[0])
            text = "attacks from the %s" % pk[0]
        elif claude:
            text = "keeps Claude's attack (no free angle)"
        elif tac.roles.get(uid) in ("hammer_left", "hammer_right"):
            tac.block[(uid, e["id"])] = c.now + F3_BLOCK_S
            fwd, lat = tac.axes()
            s = 1 if tac.lat_of(u, tac.anchor, lat) >= 0 else -1
            c.groups[i] = tac.flank_order(c.st, u, c.foes_list, s, fwd, lat)
            text = "takes another target (every angle taken)"
        else:
            c.groups[i] = F2._grp(uid, e, "halt")
            c.groups[i]["name"] = "F3 waits %s" % uid
            text = "waits (every angle taken)"
        if pk:
            tk.append(pk[1])
        tac.notes[uid] = "F3: %s %s" % (e["id"], text)
        _say(tac, mem, ("a", uid, e["id"], text), c.now, "F3: %s on %s %s (two attackers never from one side)"
             % (uid, e["id"], text))


# --- 3. gang up -------------------------------------------------------------------------------------------------------
def _chaser_near(c, e, rider):
    return any(x["id"] != e["id"] and not c.tac.contacts(x, c.own) and T.dist(_p(x), _p(e)) < T.CHASER_IN
               and c.tac.chaser_threat(x, rider) for x in c.foes_list)


def _enemy_power(c, e):
    """Free helpers of e (H2 support range) for the strength ratio; the enemy side is 1.0 on that scale."""
    c.f3_help = [f for f in c.foes_list if f["id"] != e["id"] and not c.tac.contacts(f, c.own)
                 and T.dist(_p(f), _p(e)) <= F2.H2_SUPPORT_M]
    return 1.0


def _riders(c, mem, gof):
    """Free riders: shock or melee cavalry, not the general, not in melee, not riding out (F5), no chaser near, in a
    hammer, flank or idle group (not waiting for the hammer start, not pursuing, not about to hit its own target)."""
    out = []
    f5_out = (c.tac.__dict__.get("_f5") or {}).get("out") or {}
    for u in c.own:
        g = gof.get(u["id"])
        if (u["id"] in c.skip or c.tac.is_general(u) or c.role(u) not in GANG_ROLES or c.touch.get(u["id"])
                or u["id"] in f5_out or g is None or not g["name"].startswith(FREE_GROUPS) or "waits" in g["name"]
                or g.get("pursue") or not _arb_ok(c, u["id"])):   # ARB1d: a rider another module holds
            continue
        t = c.foes.get(g.get("target") or "")
        if (g.get("task") == "attack" and t is not None and T.dist(_p(t), _p(u)) < F3_BUSY_M
                and not g["name"].startswith("F3 gang")):
            continue
        if any(not c.tac.contacts(x, c.own) and T.dist(_p(x), _p(u)) < T.CHASER_IN and c.tac.chaser_threat(x, u)
               for x in c.foes_list):
            continue
        out.append(u)
    return out


def _target_ok(c, e, kind):
    if e["id"] not in c.foes or (kind == "away" and c.tac.contacts(e, c.own)):
        return False
    if (_h1(c.tac, e["id"]) or 0) >= F3_BREAK_SKIP:
        return False
    if CSP.SP2_FIELD_ON and not CSP.spear_ok(c.tac, c.st, None, e, (), "F3")[0]:
        return False            # SP2 fix 15.12.: no gang on free spears or on spears that just threw a rider out
    if WPC.veto(c.tac, c.st, None, e):
        return False            # REPLY1 fix 15.12.: the wing there is "cover" (outnumbered), no lone gang (also ends one)
    if kind == "general":
        if _mod("twai_cavjob").chess_owns(c.tac, e["id"]):
            return False        # CMD4 fix 15.12.: the cavalry job book hunts the general (CMD4_CHESS_ON)
        if ((c.tac.__dict__.get("_fe1h") or {}).get("hunt") or {}).get("eid") == e["id"]:
            return False        # FE1 hunts him already (twai_farfoes)
        return c.tac.is_general(e) and c.tac.target_safe(e, c.own, c.foes_list)
    if c.tac.is_general(e):
        return False            # a covered general is no "away" target
    fight = [u for u in c.own if u["id"] in c.melee] + [f for f in c.foes_list if c.tac.contacts(f, c.own)]
    return all(T.dist(_p(f), _p(e)) >= F3_AWAY_M for f in fight if f["id"] != e["id"])


def _ku1(c, e, team, power, need, go, old_go=None):
    """W2.1 KU1 shadow: the nearest gang rider against e with the gang's power over the enemy power (F3_GANG_RATIO is
    the gate) and F3's answer (a gang forms). Shadow: changes nothing. KU1 fix 15.12.: live, it counts the answer used
    (KU1's bar, see _form) beside the old one (old_go: F3_GANG_RATIO's)."""
    try:
        KU = __import__("twai_judge")
        if KU.KU1_MODE != "off" and team and need:
            KU.record(c.tac, c.st, "F3", team[0], e, KU.kind_of(c.tac, c.st, team[0], e, False, c.own), power / need, go,
                      go if old_go is None or not KU.is_live(KU_F3_ON) else old_go, F3_GANG_RATIO, on=KU_F3_ON)
    except Exception as ex:  # noqa: BLE001
        __import__("twai_diag").swallow(getattr(c.tac, "log", None), "KU1", ex)


def _bar(c, e, u):
    """The gang's ratio bar over the enemy power: F3_GANG_RATIO, or (KU1 fix 15.12., KU_F3_ON, twai_judge live) T of the
    goal for the kind of u against e."""
    KU = __import__("twai_judge")
    return KU.bar(c.tac, KU.kind_of(c.tac, c.st, u, e, False, c.own), old=F3_GANG_RATIO, on=KU_F3_ON) if KU.is_live(
        KU_F3_ON) else F3_GANG_RATIO


def _rejudge(c, rec, e, live, hit):
    """KU1 fix 15.12.: a held gang that is not in contact yet is judged again every KU1_REJUDGE_S (power of its living
    riders over the enemy power, KU1's keep bar). False: the gang ends (its ratio fell)."""
    KU = __import__("twai_judge")
    if not KU.is_live(KU_F3_ON) or hit or e is None or c.now - rec.get("jt", rec["t0"]) < KU.KU1_REJUDGE_S:
        return True
    rec["jt"] = c.now
    us = [u for u in c.own if u["id"] in live]
    need = _enemy_power(c, e)
    if not us or need <= 0:
        return True
    r = sum(_power(c, u, e) for u in us) * GP.flank_u(c.tac, us, [e] + list(c.f3_help)) / need
    return KU.decide(c.tac, c.st, "F3", us[0], e, KU.kind_of(c.tac, c.st, us[0], e, False, c.own), r, True,
                     F3_GANG_RATIO, key=("F3", "gang", e["id"]), on=KU_F3_ON)


def _form(c, e, kind, pool):
    """Riders for a gang on e (nearest first) and their approaches, or None (alone enough, short, chaser near)."""
    pool = sorted([u for u in pool if T.dist(_p(u), _p(e)) <= F3_GANG_M], key=lambda u: T.dist(_p(u), _p(e)))
    if len(pool) < 2 or _chaser_near(c, e, pool[0]):
        return None
    need = _enemy_power(c, e)
    if kind == "away" and max(_power(c, u, e) for u in pool) >= F3_ALONE_RATIO * need:
        return None
    team, total, n_e = [], 0.0, [e] + list(c.f3_help)
    gr = _bar(c, e, pool[0])   # KU1 fix 15.12.: KU1's bar (live) or F3_GANG_RATIO
    for u in pool[:F3_GANG_MAX]:
        team.append(u)
        total += _power(c, u, e)
        if len(team) >= 2 and total * GP.flank_u(c.tac, team, n_e) >= gr * need:   # GP2: flank (1.0 off)
            break
    ftot = total * GP.flank_u(c.tac, team, n_e)
    if ftot < gr * need:
        _ku1(c, e, team, ftot, need, False, False)   # W2.1: KU1 shadow, log only
        return None
    taken, out = _taken(c, e, {}), []
    for u in sorted(team, key=lambda u: -T.angle_between(c.front(e), (u["x"] - e["x"], u["z"] - e["z"]))):
        pk = _pick(c, e, u, None, taken)
        if pk:
            how = pk[0] if pk[0] != "far" else "left" if c.lateral(e, _p(u)) == "right" else "right"
            taken.append(pk[1])
            out.append((u, how, pk[1]))
    total = sum(_power(c, u, e) for u, _h, _d in out) * GP.flank_u(c.tac, [u for u, _h, _d in out], n_e)
    _ku1(c, e, [u for u, _h, _d in out] or team, total, need, len(out) >= 2 and total >= gr * need,
         len(out) >= 2 and total >= F3_GANG_RATIO * need)   # W2.1 / KU1 fix: the answer used, the old one
    return (out, total, need) if len(out) >= 2 and total >= gr * need else None


def _gang(c, mem):
    """Keeps or forms one gang per flank. Returns {enemy id: [(uid, direction)]} for the angle rule."""
    tac, gof, by = c.tac, CC._group_of(c.groups), c.st["by_id"]
    _f, lat = tac.axes()
    side = lambda u: 1 if tac.lat_of(u, tac.anchor, lat) >= 0 else -1      # noqa: E731
    pool = _riders(c, mem, gof)
    own_ids = {u["id"] for u in c.own}
    free = lambda x: (gof.get(x) is not None and gof[x]["name"].startswith(FREE_GROUPS)       # noqa: E731
                      and "waits" not in gof[x]["name"] and not gof[x].get("pursue"))
    for eid, rec in list(mem["gang"].items()):
        e = c.foes.get(eid)
        live = [x for x in rec["units"] if x in own_ids and x not in c.skip
                and (free(x) or (e is not None and e in c.touch.get(x, [])))
                and _arb_ok(c, x, True)]   # a new job (Claude, guard) or a higher claim (ARB1d) wins
        hit = any(e is not None and e in c.touch.get(x, []) for x in live)
        if e is None or len(live) < 2 or c.now - rec["t0"] >= F3_GANG_S or not (hit or (
                _target_ok(c, e, rec["kind"]) and not _chaser_near(c, e, by[live[0]]))) \
                or not _rejudge(c, rec, e, live, hit):
            mem["gang"].pop(eid)
            _arb_free(c, rec["units"])   # ARB1d: the job ended, F3's claims go
            _say(tac, mem, ("ge", eid), c.now, "F3: gang on %s ends" % eid)
        else:
            _arb_free(c, [x for x in rec["units"] if x not in live])   # ARB1d
            rec["units"] = live
    busy = {x for rec in mem["gang"].values() for x in rec["units"]}
    for s in (-1, 1):
        if any(rec["side"] == s for rec in mem["gang"].values()):
            continue
        mine = [u for u in pool if side(u) == s and u["id"] not in busy]
        for kind in ("general", "away"):
            tg = sorted([e for e in c.foes_list if e["id"] not in mem["gang"] and _target_ok(c, e, kind)],
                        key=lambda e: min([T.dist(_p(e), _p(u)) for u in mine] or [1e9]))
            got = next(((e, f) for e in tg for f in [_form(c, e, kind, mine)] if f), None) if len(mine) >= 2 else None
            if got:
                e, (team, total, need) = got
                mem["gang"][e["id"]] = {"units": [u["id"] for u, _h, _d in team], "t0": c.now, "side": s,
                                        "kind": kind, "how": {u["id"]: h for u, h, _d in team}}
                busy |= {u["id"] for u, _h, _d in team}
                _say(tac, mem, ("g", e["id"]), c.now, "F3: gang on %s (%s): %s (strength %.1f vs %.1f)" % (
                    e["id"], "enemy general, uncovered" if kind == "general" else "away from the fight, one alone "
                    "would not win", ", ".join(u["id"] for u, _h, _d in team), total, need))
                break
    out = {}
    for eid, rec in mem["gang"].items():
        e = c.foes[eid]
        for uid in rec["units"]:
            u, how = by[uid], rec["how"].get(uid)
            how = how if FL.may_round(tac, c.st, e, u, rec["units"]) else None   # FL1b: free target: straight
            g = {"name": "F3 gang %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
                 "on_target_lost": "halt"}
            if how in ("left", "right"):          # the far flank: walk to the H2 side point, then attack
                job = rec.setdefault("jobs", {}).setdefault(uid, {"t": eid, "side": how, "t0": c.now})
                g = dict(F2._side_group(c, u, e, job), name=g["name"], on_target_lost="halt")
            elif how:
                g["attack_from"] = how
            _single(c, uid, g)
            _mod("twai_arb5rider").offer(tac, uid, "F3", g, "gang", eid, c.now, rec["units"])   # ARB5 fix 15.12.
            _arb_mark(c, uid, eid)   # ARB1d: claim written (kept riders refreshed every tick)
            out.setdefault(eid, []).append((uid, _dir(c, e, u, how)))
            tac.notes[uid] = "F3: gangs up on %s%s" % (eid, " from the %s" % how if how else "")
    return out


def apply(tac, st, groups, foes):
    """F3 hook (Tactician.step, on the final field groups before F5 and H2). Changes groups in place; never raises."""
    keep = [dict(g) for g in groups]
    try:
        mem = _mem(tac, st["tick"])
        if getattr(tac, "hopeless", False):
            mem["claim"] = {}
            return
        c = F2._Ctx(tac, st, groups, foes)
        c.foes_list = list(foes)
        _pursuit(c, mem)
        if tac.phase in ("engage", "pursuit") and foes:
            gang = _gang(c, mem)
            _spread(c, mem, gang)
        groups[:] = [g for g in groups if g.get("units")]
    except Exception as e:      # a running battle must not stop because of one rule
        groups[:] = keep
        if not tac.__dict__.get("f3_broken"):
            tac.f3_broken = True
            tac.log("F3: error (%s: %s), the groups stay as they were this tick" % (type(e).__name__, e))
