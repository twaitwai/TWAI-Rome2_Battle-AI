"""twai_elshock.py - EL2: elephant shock doctrine (owner 18.11., switch ELSHOCK_ON below; hook in twai_elephant.py).

Owner (1000+ h DeI): elephants work best when they run into enemy units, frontally too, except into pikes from the
front. Once in, they stay in while other own units hit the same enemy: it is in chaos and busy with the elephants.
Session 20261118_221526 (battle 1, A1.9): E1 charged five enemies one after another and reached a held melee only
once. Causes: E1 treated spears with a bonus above 14 against elephants (Hastati, Principes) like pikes (side or rear
only), re-ran that test every tick and gave up when the angle changed; it took cavalry bound by an own rider and gave
it up 2 s later when the rider left; F3 re-angled the elephant attack ("attacks from the rear", "walks round to its
right flank"), and DG1 repeated those walks as withdrawals; the "114 s no contact" was mostly rout time (the record
kept its start time while the elephant routed).

Rules here:
1. Target: the best enemy foot (no cavalry) within EL2_REACH_M: near, already fighting own units or about to, missile
   foot a little more. Straight in from where it stands; real pikes (HOP1: twai_pikes.pike) only when it stands
   outside their front (E1 EL_SIDE_DEG); a pike target already taken is dropped only deep in its front (hysteresis).
2. In contact it stays until the target routs. It leaves to the free side (E1 exit_point) only when about to break
   (H1 break score, else men lost). After that no new charge for EL2_REST_S while the break score is high.
3. While in contact, up to EL2_HELP_MAX free own foot or riders within EL2_HELP_M attack the same enemy from the flank
   or the rear (not the general, not elephants or missile units, not reserve, not withdrawn, retreating, relief,
   PT1 locked or already fighting another enemy).
4. Chase: given up only when no metre is gained for EL2_STUCK_S or the run takes far longer than the distance needs
   (speed_run from the db); a much nearer target replaces a far one. A record of an elephant that was out of the own
   list (routed) starts fresh.
The groups "Elephant EL2 <id>" and "EL2 help <id>" are in twai_front2.KEEP_PREFIX, so F3 and H2 keep their angle.
No import of twai_tactics. Errors are caught by twai_elephant.Elephants.groups (the E1 fault path).
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

import twai_elephant as EL
import twai_flankrule as FL   # FL1b (switch FL.FL1B_ON): pikes and hoplites are no flank helpers
import twai_linekeep as LK   # LC2: a helper takes a line 1 unit only near and suited (LK.LC2_ON)
import twai_elescort as E3   # EL3 (switch E3.EL3_ON): no charge without a backup (owner 23.11.)
import twai_elchain as E4    # EL4 (switch E4.EL4_ON): on to the next melee once the backup is in (owner 23.11.)
import twai_cmdeleph as C9   # CMD9a (switch C9.CMD9A_ON): the elephant leader commits by the sector goal
import twai_elstrength as ES  # EL6 (switch ES.EL6_ON): gang strength in the target score (owner 25.11.)

ELSHOCK_ON = True          # EL2 switch (owner 17.11.: new switches on); False = E1 exactly as before
EL2_SET_ON = True          # EL2 fix 09.12. (owner): in a settlement no charge at braced spears or pikes ...
EL2_SET_GANG = 1.0         # ... while the gang strength ratio (twai_elstrength.gang) is under this

EL2_REACH_M = 250.0        # no target farther away than this (E1 350 m: a far target is a long walk without contact)
EL2_SOON_M = 60.0          # an own unit this close to an enemy is about to fight it
EL2_HELP_M = 150.0         # helpers come from this close to the elephant's enemy ...
EL2_HELP_MAX = 2           # ... at most this many per elephant
EL2_LINE_COST_M = 40.0     # a first line unit counts this much farther as a helper (others first)
EL2_EXIT_BREAK = 70        # in melee: leaves when the break score reaches this (band "near break") ...
EL2_EXIT_WAVER = 50        # ... or when wavering (H1 level 4+) with at least this score
EL2_REST_BREAK = 50        # after an exit: no new charge while the break score is at or above this ...
EL2_REST_S = 40            # ... for at most this long after the exit (a worn elephant still charges the next one)
EL2_WORN_MEN = 0.35        # without H1: about to break below this share of the start men
EL2_PIKE_KEEP_DEG = 40.0   # a pike target already taken is dropped only when the elephant stands this deep in its front
EL2_CHASE_S = 30           # chase limit: this plus EL2_CHASE_K times the running time for the start distance
EL2_CHASE_K = 2.5
EL2_STUCK_S = 20           # no gain of EL2_GAIN_M on the target in this long: unreachable, given up
EL2_GAIN_M = 5.0
EL2_SWITCH_M = 50.0        # a target this much nearer than the chased one replaces it
EL2_GONE_S = 3             # out of the own list (routed) longer than this: the record starts fresh
EL2_SAY_S = 30             # the same log line again after this long at the earliest
EL2_FOLLOW_ON = True       # fix 21.11.: without a target (fight on) it follows the line instead of holding far back
EL2_FOLLOW_BEHIND_M = 30.0 # follow point: this far behind the own foot unit nearest the enemy (away from the enemy)
EL2_FOLLOW_NEAR_M = 25.0   # this close to the follow point: it holds there
EL2_FOLLOW_RUN_M = 60.0    # follow: start running when the gap to the follow point is larger than this
EL2_FOLLOW_WALK_M = 35.0   # follow: walk again when the gap is smaller than this (between the two: keep the state)
NO_HELP_ROLES = ("missile_inf", "javelin_inf", "artillery", "missile_cav", "elephant")


from twai_unitq import dist_xz as _d
from twai_unitq import say_every as _say_every   # P2b B say


def front_deg(u, e):
    """Angle (deg) between e's facing and the line from e to u: 0 = u stands straight in front. None without bearing."""
    f = EL._facing(e.get("bearing"))
    if f is None:
        return None
    return EL._angle(f, (u["x"] - e["x"], u["z"] - e["z"]))


def is_pike(tac, e):
    """Real pikes (HOP1: twai_elephant.is_pike; hoplites are normal targets, large.3)."""
    return EL.is_pike(tac, e)


def is_cav(tac, e):
    return tac.db.role_of(e) in EL.CAV_ROLES or e.get("kind") == "cav"


def allowed(tac, u, e, own, reach, keep=False):
    """(ok, attack_from, reason). keep: e is already its target (cavalry it touches, pikes until deep in their front)."""
    if is_cav(tac, e):
        if keep and EL.touching(u, e, reach):
            return True, None, ""
        return False, None, "cavalry, elephants charge foot"
    if is_pike(tac, e):
        a = front_deg(u, e)
        if a is None or a < (EL2_PIKE_KEEP_DEG if keep else EL.EL_SIDE_DEG):
            return False, None, "pikes from the front"
    return True, None, ""


def about_to_break(tac, u, rest=False):
    """In melee (rest False): leave. Out of it (rest True): no new charge. H1 break score, else men lost."""
    h1 = getattr(tac, "h1", None)
    lvl = sc = None
    if h1 is not None:
        try:
            lvl, sc = h1.level(u["id"]), h1.score(u["id"])
        except Exception:  # noqa
            lvl = sc = None
    if sc is None:
        m0 = (getattr(tac, "init_men", {}) or {}).get(u["id"]) or u["men"]
        return u["men"] < EL2_WORN_MEN * m0
    if rest:
        return sc >= EL2_REST_BREAK
    return sc >= EL2_EXIT_BREAK or ((lvl or 0) >= 4 and sc >= EL2_EXIT_WAVER)


def _mates(tac, u, own):
    return [a for a in own if a["id"] != u["id"] and not EL.is_elephant(tac, a)]


def pick(tac, st, u, foes, own, r, reach, skip=None, used=None):
    """(enemy, why) of the best target or (None, "")."""
    now, best, bv, bwhy = st["tick"], None, -1e18, ""
    mates = _mates(tac, u, own)
    for e in foes:
        d = _d(u, e)
        if e is skip or d > EL2_REACH_M or r["bar"].get(e["id"], -1) > now or not allowed(tac, u, e, own, reach)[0]:
            continue
        if E3.EL3B_ON and E3.held(tac, st, u, e, own, foes, used, reach):   # EL3b: left without backup, none yet
            continue
        bound = [a for a in mates if EL.touching(a, e, reach)]
        if C9.CMD9A_ON and C9.veto(tac, st, u, e, bound):   # CMD9a: free skirmishers, worn, timing gate
            continue
        soon = [] if bound else [a for a in mates if _d(a, e) < EL2_SOON_M]
        touch = EL.touching(u, e, reach)
        v = -d / 30.0 + (8.0 if bound else 4.0 if soon else 0.0) + (12.0 if touch else 0.0)
        v += C9.bonus(tac, st, u, e) if C9.CMD9A_ON else 0.0   # CMD9a: commit sector, request, loan threat
        if tac.db.role_of(e) in EL.MISSILE_ROLES:
            v += 3.0
        gv, gr = ES.gang_bonus(tac, u, e, bound, foes) if ES.EL6_ON else (0.0, None)   # EL6: gang strength ratio
        if set_skip(tac, st, u, e, bound, foes, gr):   # EL2 fix 09.12.: settlement, braced spears, gang under 1.0
            continue
        v += gv
        if v > bv:
            why = "in contact" if touch else ("fights %s" % bound[0]["id"]) if bound else (
                "%s about to fight it" % soon[0]["id"]) if soon else "nearest foot"
            best, bv, bwhy = e, v, "%s, %d m%s%s" % (why, d, ", pikes from the side" if is_pike(tac, e) else "",
                                                    ", gang strength %.2f" % gr if gr is not None else "")
    return best, bwhy


def set_skip(tac, st, u, e, bound, foes, gr=None):
    """EL2 fix 09.12. (owner, session 20261209_103058: A1.9 charged E1.3 at gang strength 0.73; EL6's ratio was only a
    score term, no gate): in a settlement (battle kind "siege") a braced spear or pike unit (not moving, not routing)
    is no target while the gang strength ratio (twai_elstrength.gang) is under EL2_SET_GANG. Off or field: False."""
    if not EL2_SET_ON or (getattr(tac, "battle", None) or {}).get("kind") != "siege":
        return False
    if e.get("moving") or e.get("routing"):
        return False
    import twai_spearguard as SG   # lazy, read only (SP1 spear and pike test from the json)
    if not (SG.spear_db(tac, e) or SG.pike_db(tac, e)):
        return False
    if gr is None:
        try:
            gr = ES.gang(tac, u, e, bound, foes)
        except Exception:  # noqa
            return False
    if gr >= EL2_SET_GANG:
        return False
    m = tac.__dict__.setdefault("_el2set", {})
    if st["tick"] - m.get((u["id"], e["id"]), -10 ** 9) >= EL2_SAY_S:
        m[(u["id"], e["id"])] = st["tick"]
        tac.log("EL2: %s does not charge %s: braced spears or pikes in a settlement, gang strength %.2f under %.1f" % (
            u["id"], e["id"], gr, EL2_SET_GANG))
    return True


def limit(tac, u, e):
    sp = (tac.db.get(u["type"]) or {}).get("speed_run") or 4.0
    return EL2_CHASE_S + EL2_CHASE_K * _d(u, e) / max(float(sp), 1.0)


def _say(tac, m, key, now, text):
    _say_every(tac, m, key, now, text, EL2_SAY_S)


def _charge(uid, t):
    return {"name": "Elephant EL2 %s" % uid, "units": [uid], "task": "attack", "target": t["id"], "run": True,
            "melee": True, "on_target_lost": "halt"}


def _out(uid, p):
    return {"name": "Elephant out %s" % uid, "units": [uid], "task": "move", "to": list(p), "shape": "free",
            "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "run": True}


def _start(tac, r, m, u, t, now):
    r.update(t=t["id"], since=now, limit=limit(tac, u, t), melee_t=None, **{"from": None})
    m.update(t=t["id"], best=_d(u, t), best_t=now, help={})


def _busy(tac, st):
    out = set(getattr(tac, "withdrawn", ()) or ()) | set(getattr(tac, "retreating", {}) or {})
    rel = getattr(tac, "relief", {}) or {}
    out |= set(rel) | set(rel.values())
    try:
        out |= set(__import__("twai_plantask").locked(tac, st))   # PT1 runs after this hook: its units are not in used
    except Exception:  # noqa
        pass
    return out


def helpers(tac, st, u, t, own, foes, reach, used, m):
    """Attack groups for up to EL2_HELP_MAX free own units on t (flank or rear); logs new helpers."""
    now, busy, cands = st["tick"], _busy(tac, st), []
    for a in own:
        aid = a["id"]
        if aid == u["id"] or aid in used or aid in busy or tac.is_general(a) or EL.is_elephant(tac, a) \
                or tac.roles.get(aid) == "reserve" or tac.eff_role(a) in NO_HELP_ROLES:
            continue
        d = _d(a, t)
        if d > EL2_HELP_M or any(e["id"] != t["id"] and EL.touching(a, e, reach) for e in foes):
            continue
        if LK.LC2_ON and not LK.may_side(tac, st, a, t):
            continue                                   # LC2: no far or unsuited line 1 helper, the next one is taken
        if FL.no_round(tac, a):
            continue                                   # FL1b: pikes and hoplites never walk round (no flank helper)
        if __import__("twai_cmdroute").yields(tac, aid, "EL2", now):
            continue                                   # CMD8a: a unit another leader holds is no helper
        cost = d + (EL2_LINE_COST_M if tac.roles.get(aid) == "line1" else 0.0)
        cands.append((0 if aid in m["help"] else 1, cost, aid, a))
    cands.sort(key=lambda c: c[:3])
    ang = front_deg(u, t)
    sides = ("flank", "rear") if ang is None or ang < 60.0 else ("rear", "flank") if ang < 120.0 else ("flank", "flank")
    out, keep = [], {}
    for k, (_o, _c, aid, a) in enumerate(cands[:EL2_HELP_MAX]):
        keep[aid] = m["help"].get(aid, now)
        out.append({"name": "EL2 help %s" % aid, "units": [aid], "task": "attack", "target": t["id"], "run": True,
                    "on_target_lost": "nearest", "attack_from": sides[k]})
        tac.notes[aid] = "EL2: helps elephant %s on %s from the %s" % (u["id"], t["id"], sides[k])
        if aid not in m["help"]:
            tac.log("EL2: %s in melee with %s: helper %s sent from the %s (%d m)" % (u["id"], t["id"], aid, sides[k], _d(a, t)))
    m["help"] = keep
    return out


def follow(tac, st, u, foes, own, m):
    """Fix 21.11. (game 20261121_101943, A1.9 held 80 s far behind the advancing line): the move group to the point
    EL2_FOLLOW_BEHIND_M behind the own foot unit nearest the enemy foot nearest to u, or None (old halt)."""
    efoot = [e for e in foes if not e.get("routing") and not is_cav(tac, e) and not EL.is_elephant(tac, e)]
    if not efoot:
        return None
    e = min(efoot, key=lambda f: _d(u, f))
    out = set(getattr(tac, "withdrawn", ()) or ()) | set(getattr(tac, "retreating", {}) or {})
    mine = [a for a in own if a["id"] != u["id"] and a["id"] not in out and not TRIP.rt(a, "T01-152", "twai_elshock.follow")
            and not tac.is_general(a) and not EL.is_elephant(tac, a) and not is_cav(tac, a)
            and tac.eff_role(a) not in NO_HELP_ROLES]                  # line foot only, no skirmish screen
    if not mine:
        return None
    a = min(mine, key=lambda f: _d(f, e))
    d = _d(a, e)
    dx, dz = ((a["x"] - e["x"]) / d, (a["z"] - e["z"]) / d) if d > 1e-6 else (0.0, -1.0)
    p = (a["x"] + dx * EL2_FOLLOW_BEHIND_M, a["z"] + dz * EL2_FOLLOW_BEHIND_M)
    gap = math.hypot(u["x"] - p[0], u["z"] - p[1])
    if gap < EL2_FOLLOW_NEAR_M:
        return None
    uid = u["id"]
    if m.get("follow") != a["id"]:
        m["follow"] = a["id"]
        m["follow_run"] = False                # new anchor: start walking
        _say(tac, m, ("follow", a["id"]), st["tick"], "EL2: %s no target within %d m: follows the line behind %s (%d m)" % (
            uid, EL2_REACH_M, a["id"], gap))
    if gap > EL2_FOLLOW_RUN_M:                 # run state with hysteresis: the gap between the two marks keeps it
        m["follow_run"] = True
    elif gap < EL2_FOLLOW_WALK_M:
        m["follow_run"] = False
    run = bool(m.get("follow_run"))
    tac.notes[uid] = "Elephant EL2: no target, follows the line behind %s" % a["id"]
    return {"name": "Elephant EL2 follows %s" % a["id"], "units": [uid], "task": "move", "to": list(p), "shape": "free",
            "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "run": run}


def groups(el, tac, st, foes, own, reach, fight_on, used):
    """EL2 groups of every elephant (and its helpers); units taken are added to used."""
    out = []
    for u in own:
        if u["id"] in used or u["id"] in getattr(tac, "withdrawn", ()) or not EL.is_elephant(tac, u):
            continue
        gl = one(el, tac, st, u, foes, own, reach, fight_on, used)
        if E3.EL3_ON:   # EL3: the backup attacks with it, or it waits or leaves
            gl = E3.step(el, tac, st, u, gl, foes, own, reach, used)
        for g in gl:
            out.append(g)
            used.update(g["units"])
    return out


def one(el, tac, st, u, foes, own, reach, fight_on, used):
    uid, now = u["id"], st["tick"]
    r = el._r(uid, now)
    m = r.setdefault("el2", {"seen": now, "t": None, "best": None, "best_t": now, "help": {}, "said": {}})
    if now - m["seen"] > SPD.window(tac, EL2_GONE_S):   # SPD1     # routed or away: no old chase clock (game 18.11.: "114 s" of rout time)
        r.update(t=None, melee_t=None, exit=None)
        m.update(t=None, help={})
    m["seen"] = now
    if r["exit"] is not None:          # E1 way out to the free side
        if math.hypot(u["x"] - r["exit"][0], u["z"] - r["exit"][1]) < 15.0 or now - r["exit_t"] >= EL.EL_EXIT_S:
            r["exit"] = None
        else:   # EL3b: an EL3 no-backup exit keeps its own note (exit_note set by twai_elescort, only with EL3B_ON)
            xn = r.get("exit_note")
            tac.notes[uid] = xn[1] if xn and xn[0] == r["exit"] else "Elephant EL2: out to the free side (about to break)"
            return [_out(uid, r["exit"])]
    t = st["by_id"].get(r["t"] or "")
    if t is not None and (not tac.alive(t) or t.get("visible") is False):
        if t.get("routing"):
            tac.log("EL2: %s: %s routs, next charge" % (uid, t["id"]))
        t = None
        r.update(t=None, melee_t=None)
        m.update(t=None, help={})
    if t is not None and m["t"] != t["id"]:    # a target set by E1 (Claude's directive): EL2 chase clock
        r["limit"] = limit(tac, u, t)
        m.update(t=t["id"], best=_d(u, t), best_t=now, help={})
    if t is not None and not EL.touching(u, t, reach):
        r["melee_t"] = None
        block = next((e for e in foes if e["id"] != t["id"] and EL.touching(u, e, reach)
                      and allowed(tac, u, e, own, reach)[0]
                      and not (E4.EL4_ON and E4.left(tac, uid, e["id"], now))   # EL4: not the one it left
                      and not (E3.EL3B_ON and E3.held(tac, st, u, e, own, foes, used, reach))), None)   # EL3b
        d = _d(u, t)
        if m["best"] is None or d < m["best"] - EL2_GAIN_M:
            m.update(best=d, best_t=now)
        ok, _f, why = allowed(tac, u, t, own, reach, keep=True)
        if block is not None:
            tac.log("EL2: %s meets %s on the way to %s: fights it" % (uid, block["id"], t["id"]))
            _start(tac, r, m, u, block, now)
            t = block
        elif not ok or now - m["best_t"] > EL2_STUCK_S or now - r["since"] > r["limit"]:
            r["bar"][t["id"]] = now + EL.EL_BAR_S
            tac.log("EL2: %s gives up %s (%s)" % (uid, t["id"], why if not ok else (
                "no metre gained for %d s, unreachable" % (now - m["best_t"]) if now - m["best_t"] > EL2_STUCK_S
                else "no contact after %d s" % (now - r["since"]))))
            t = None
            r["t"] = None
            m.update(t=None, help={})
        else:
            n, nwhy = pick(tac, st, u, foes, own, r, reach, skip=t, used=used)
            if n is not None and _d(u, n) < d - EL2_SWITCH_M:
                tac.log("EL2: %s takes the nearer %s instead of %s (%s)" % (uid, n["id"], t["id"], nwhy))
                _start(tac, r, m, u, n, now)
                t = n
    if t is None:
        if m.get("out_t") is not None and now - m["out_t"] < EL2_REST_S and about_to_break(tac, u, rest=True):
            _say(tac, m, ("rest",), now, "EL2: %s rests (about to break), no new charge" % uid)
            tac.notes[uid] = "Elephant EL2: rests (about to break)"
            return [{"name": "Elephant EL2 rests %s" % uid, "units": [uid], "task": "halt"}]
        t, why = pick(tac, st, u, foes, own, r, reach, used=used)
        g9 = C9.gate(tac, st, u, t, fight_on, own, m) if C9.CMD9A_ON else None   # CMD9a: wait, park, plan place
        if g9 is not None:
            return g9
        if t is not None and not fight_on and _d(u, t) > EL.EL_START_M:
            return []                          # the fight has not begun: it keeps its place in the plan
        if t is None and __import__("twai_vilattr").knot_wait(tac, st, u):   # VIL4d fix 09.12.: in a village attrition
            return []                          # the elephant without a target waits at VIL1's street knot (no follow)
        if t is None:
            g = follow(tac, st, u, foes, own, m) if fight_on and EL2_FOLLOW_ON else None
            if g is not None:
                return [g]
            m.pop("follow_run", None)          # follow gave None: the run state starts fresh next time
            tac.notes[uid] = "Elephant EL2: no target it may attack, holds"
            return [{"name": "Elephant holds %s" % uid, "units": [uid], "task": "halt"}]
        if E3.EL3_ON and not E3.gate(tac, st, u, t, own, foes, used, reach):   # EL3: never alone (owner 23.11.)
            return E3.wait(tac, st, u, t, foes, own, m)
        _start(tac, r, m, u, t, now)
        tac.log("EL2: %s charges %s (%s)" % (uid, t["id"], why))
    if t is not None and EL.touching(u, t, reach):
        if r["melee_t"] is None:
            r["melee_t"] = now
            _say(tac, m, ("in", t["id"]), now, "EL2: %s in melee with %s: stays in until it routs" % (uid, t["id"]))
        r["since"] = now
        m.update(best=_d(u, t), best_t=now)
        if about_to_break(tac, u):
            p = el.exit_point(tac, u, t, foes)
            p = C9.exit_away(tac, st, u, t, foes, own, p) if C9.CMD9A_ON else p   # CMD9a: away from own units
            r.update(exit=p, exit_t=now, last=t["id"], t=None, melee_t=None)
            m.update(t=None, help={}, out_t=now)
            tac.log("EL2: %s leaves the melee with %s (about to break): out to the free side at (%.0f, %.0f)" % (
                uid, t["id"], p[0], p[1]))
            tac.notes[uid] = "Elephant EL2: out to the free side (about to break)"
            return [_out(uid, p)]
        if E4.EL4_ON:   # EL4: backup in contact 2 s, or bound target 10 s: on to the next melee
            g4 = E4.step(el, tac, st, u, t, foes, own, reach, used, r, m)
            if g4 is not None:
                return g4
        tac.notes[uid] = "Elephant EL2: stays in the melee with %s" % t["id"]
        return [_charge(uid, t)] + helpers(tac, st, u, t, own, foes, reach, used, m)
    tac.notes[uid] = "Elephant EL2: charges %s" % t["id"]
    return [_charge(uid, t)]
