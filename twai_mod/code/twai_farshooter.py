"""twai_farshooter.py - VIS1e (owner decisions 26.11.): a defender goes for far archers, the general takes a hidden
shooter, both only when nothing more important is going on and always through the VIS1d check.

Owner decisions:
A) A TWAI defender also attacks enemy archers (missile units) that shoot at it from farther than its reaction range,
   visible ones and hidden shooters alike, "if there is nothing more important in the current situation".
B) The general and the special actions may also go for hidden shooters, "if there is nothing more important, and
   always re-check: if spears next to it become visible, or the power ratio changes, turn back, remember not to go
   there, and do other tasks" (twai_shooterrisk: check, break off with a back walk, danger zone).
TWAI never uses positions of enemies it has not seen: targets come only from Tactician.foes (visible enemies plus the
VIS1c hidden shooters outside danger zones), never ghosts, never units it has not seen.

Why: the defender waits in the phase hold. There the hammer riders hunt enemy missile units only in the phases advance
and engage (hammer_groups), the general strikes only in engage and pursuit, and only the own missile units shoot,
within their range + 80 m (missile_groups). An archer beyond that was never answered.
Fix 26.11. (owner): A also runs while the defender advances (the hammer hunt in advance attacks its prey first, so a
shooter it hunts is no VIS1e target), and enemy artillery is a target too (it shoots from far away).

A, far archers and artillery (field battle, TWAI the battle defender, phases VIS1E_PHASES):
- Target: an enemy foot missile unit or artillery (tac.db role missile_inf, javelin_inf or artillery; range from
  twai_seek._range, artillery from twai_artillery.ranges; ammunition not 0) in tac.foes that shoots at us: a hidden
  one is a VIS1 shooter by definition; a visible one needs VIS1's ammo drop (twai_enemyview memory "shot", kept for
  visible units too) within VIS1_SHOOT_HOLD_S, or the bridge flag under_fire
  on an own unit within its range + VIS1E_PAD_M. The unit it shoots at: the one with under_fire, else the nearest own
  unit within its range + VIS1E_PAD_M; none: it does not shoot at us.
- Far: no own group attacks it this tick, no VIS1c walk or VIS1d shoot order is on it (one unit per shooter).
- Nothing more important (checked before the send and every tick while it runs):
  1. no own line 1 or line 2 unit in contact (Tactician.contacts, CONTACT x 1.4, with a visible enemy);
  2. no known enemy melee foot within VIS1E_THREAT_M or rider (elephants, chariots too) within VIS1E_THREAT_CAV_M of
     an own line 1 unit (the anchor without one); enemies within VIS1D_GUARD_M of the target are the VIS1d check's;
  3. the unit is free: alive, not routing, VIS1E_MEN_SHARE of its start men, not the general, not line 1 (the line
     keeps its place), no elephant, chariot or artillery, no visible enemy within SEEK1_MELEE_M (no melee, not
     bound), not retreating, withdrawn, hands off or under a Claude directive, its group of this tick is of class role
     or calm in twai_arbiter (no exit, melee, emergency, directive, task, safety, shape, cycle or skirmish writer), no
     attack, no withdraw, and twai_arbclaim.may_take;
  4. twai_shooterrisk.allowed: no danger zone, no guards next to the spot or the way, the power ratio.
- The unit: riders first (time to the target, the fastest first) within VIS1E_RIDER_M, then own missile units with
  ammunition (they shoot from range), then foot with a json speed_run of VIS1E_FOOT_RUN or more, both within
  VIS1E_FOOT_M. At most VIS1E_MAX jobs at a time.
- Group "VIS1e far <uid>" (OWNERS class task): attack, missile units with keep_range_m (twai_seek._attack_group),
  on_target_lost halt. A hidden target: VIS1c (right after this hook) rewrites it into the walk onto the spot, VIS1d
  stops a missile unit and shoots once the shooter shows.
- Every tick: the conditions, then twai_shooterrisk.walk_off (the VIS1d check: break off, back walk, danger zone).
  Ends: target dead, routing or not in tac.foes (a ghost: a VIS1c walk on it goes on by itself; a danger zone), the
  unit gone, another writer takes it, the normal logic attacks the target, a condition fails, VIS1d broke it off,
  VIS1E_MAX_S. The same unit and target are not paired again for VIS1E_NO_S.

B, the general's strike on a hidden shooter (field battle, any side): the old strike of
Tactician.general_strike_target (GENERAL_ONLY_ROUTING and GENERAL_SKIRM_STRIKE on) takes visible prey only. When his
group of this tick is the plain "General" slot (no strike, rescue, escape, cover or other job: nothing more important),
in the phases engage or pursuit, not in the endgame, after his strike cool down and with 70 % of his start men, he
takes a hidden shooter with the old gates: within 110 + 15 x aggression m, skirm_prey, no other known enemy (ghosts
too) within GENERAL_SKIRM_CLEAR_M, target_safe, then twai_shooterrisk.allowed. A visible prey always goes first (the
old strike has taken it before this hook, so he is not in his slot then). Group "VIS1e general <uid>" (VIS1c walk,
VIS1d check every tick). Ends as A, also when the shooter shows (the old strike rules decide then) and after
STRIKE_COMMIT_MAX_S; then gen_cool as the old strike end.
Left visible-only, a hidden shooter is never their target kind: genplus hunt and pursuit2 (routers; a router is no
VIS1c shooter), GEN3 and H5 (bound or breaking foot in melee: within VIS1_REVEAL_M an enemy is visible), IR1 (bound
enemies, riders in melee), SU1 (contact enemies and flankers; its fire term sees hidden shooters through tac.foes
already), CMD4 (free enemy riders closing on the group), JG1 (the enemy general), the cmdskirm javelin focus
(elephants, heavy melee foot) and the CMD7b duel (twai_missileduel judges visible shooters; A sends own missile units).
Logs (one line per unit and kind per VIS1E_LOG_S): "VIS1e: A1.x goes for far archers|artillery E1.y (d m, shooting at
A1.z)", "VIS1e: general strike (A1.x) takes hidden shooter E1.y", "VIS1e: A1.x stops going for E1.y (<reason>)",
"VIS1e: no unit for far archers|artillery E1.y (<reason>)", "VIS1e error: ..." once.
Hook: Tactician.step right before SF.apply (after the last group writer). Works where VIS1d works (RK.active: VIS1D_ON,
VIS1C_ON, VIS1_ON, field path). No import of twai_tactics. Never raises.
"""
import math
import sys

import twai_arbclaim as AC
import twai_enemyview as VI
import twai_shooterfoe as SF
import twai_shooterrisk as RK

VIS1E_ON = True
VIS1E_MAX = 2              # at most this many own units go for far archers at a time (owner to confirm)
VIS1E_PHASES = ("form", "hold", "advance")   # A runs while the defender waits or advances (owner 26.11.)
VIS1E_PAD_M = 20.0         # an own unit within the archer's range + this counts as shot at (guess)
VIS1E_THREAT_M = 200.0     # enemy melee foot this near an own line 1 unit is more important (guess, as SEEK1_NEAR_M)
VIS1E_THREAT_CAV_M = 300.0  # enemy riders, elephants, chariots this near are more important (guess)
VIS1E_RIDER_M = 500.0      # a rider goes for an archer at most this far away (as SEEK1_HUNT_RIDER_M)
VIS1E_FOOT_M = 250.0       # own missile units and fast foot at most this far (guess)
VIS1E_FOOT_RUN = 4.0       # foot (not missile) needs at least this json speed_run in m/s (guess)
VIS1E_MEN_SHARE = 0.5      # the unit has at least this share of its start men (as SR1 hunter_ok)
VIS1E_MAX_S = 90           # a job ends after this long (guess, as IR1_MAX_S)
VIS1E_NO_S = 20            # after an end the same unit and target are not paired again this long (guess)
VIS1E_LOG_S = 20           # one log line per unit and kind in this many seconds
SRC = "VIS1e"
PRE = "VIS1e "
FAR = "VIS1e far "
GEN = "VIS1e general "
FREE_CLS = ("role", "calm")
PAUSE = ("F5", "SP2")      # the cavalry charge cycle on the target: a running job waits, it is not over (as IR1)
NO_ROLES = ("general", "elephant", "chariot", "artillery")   # never sent (own artillery too)
TARGET_ROLES = ("missile_inf", "javelin_inf", "artillery")   # foot missile units and artillery (owner 26.11.)


def _SK():
    import twai_seek as SK   # lazy, as twai_shooterrisk does
    return SK


def _T():
    return sys.modules.get("twai_tactics")


def _now(st):
    try:
        return int(st.get("tick") or 0)
    except (TypeError, ValueError):
        return 0


def _p(u):
    return float(u["x"]), float(u["z"])


def _d(a, b):
    return math.hypot(float(a["x"]) - float(b["x"]), float(a["z"]) - float(b["z"]))


def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")


def _fresh(now):
    return {"tick": now, "jobs": {}, "no": {}, "said": {}, "err": False}


def _mem(tac, now):
    m = tac.__dict__.get("_vis1e")
    if m is None or now < m.get("tick", 0):
        m = tac.__dict__["_vis1e"] = _fresh(now)
    m["tick"] = now
    return m


def _say(tac, m, key, now, text):
    last = m["said"].get(key)
    if last is not None and now - last < VIS1E_LOG_S:
        return
    m["said"][key] = now
    try:
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


def _err(tac, e):
    try:
        m = tac.__dict__.setdefault("_vis1e", _fresh(0))
        if not m.get("err"):
            m["err"] = True
            tac.log("VIS1e error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def active(tac):
    """VIS1e works where VIS1d works: every walk it starts gets the VIS1d check."""
    return VIS1E_ON and tac is not None and RK.active(tac)


def defender(tac):
    """TWAI is the defender of a field battle (tac.battle from twai_prebattle.txt), no city, no siege, not hopeless."""
    b = getattr(tac, "battle", None) or {}
    if b.get("kind") != "field" or b.get("ai") != "defender" or getattr(tac, "city", None) is not None:
        return False
    try:
        if tac.siege_known_def() or tac.siege_known_att():
            return False
    except Exception:  # noqa: BLE001
        pass
    return not getattr(tac, "hopeless", False)


def jobs(tac):
    """{uid: {"foe", "kind" far|gen, "t0"}} of the running VIS1e jobs (copies)."""
    m = (tac.__dict__.get("_vis1e") or {}) if tac is not None else {}
    return {k: dict(v) for k, v in (m.get("jobs") or {}).items()}


# ---------------------------------------------------------------- A: the far archers

def _shot(tac, e, now):
    sh = ((tac.__dict__.get("_vis1") or {}).get("shot") or {}).get(e["id"])
    return sh is not None and 0 <= now - sh[0] <= VI.VIS1_SHOOT_HOLD_S


def artillery(tac, e):
    return _SK()._role(tac, e) == "artillery"


def reach(tac, e):
    """Missile range of enemy e: artillery as twai_artillery.ranges (state, default projectile of twai_ammo.json, unit
    data), others as twai_seek._range (unit data, state)."""
    if artillery(tac, e):
        ART = sys.modules.get("twai_artillery") or __import__("twai_artillery")
        return float(ART.ranges(tac, e)[0])
    return _SK()._range(tac, e)


def _what(tac, e):
    return "artillery" if artillery(tac, e) else "archers"


def victim(tac, e, own):
    """The own unit e shoots at (under_fire first, else the nearest within its range + VIS1E_PAD_M), or None."""
    r = reach(tac, e) + VIS1E_PAD_M
    near = [x for x in own if _d(x, e) <= r]
    if not near:
        return None
    return min(near, key=lambda x: (not x.get("under_fire"), _d(x, e), x["id"]))


def far_archers(tac, st, groups, foes, own, now, skip=()):
    """[(archer, victim)] enemy foot missile units and artillery in foes that shoot at us and no own unit answers,
    nearest to their victim first."""
    SK = _SK()
    taken = {g.get("target") for g in groups or () if g.get("task") == "attack"} | set(skip)
    taken |= SF.targeted(tac, st, groups)
    taken |= {s.get("foe") for s in ((tac.__dict__.get("_vis1d") or {}).get("shoot") or {}).values()}
    out = []
    for e in foes:
        if e.get("side") != "E" or e["id"] in taken or not _alive(e) or SK._role(tac, e) not in TARGET_ROLES \
                or reach(tac, e) <= 0 or (e.get("ammo") is not None and e["ammo"] <= 0):
            continue
        v = victim(tac, e, own)
        if v is None:
            continue
        if e.get("visible") is not False and not (_shot(tac, e, now) or v.get("under_fire")):
            continue
        out.append((e, v))
    return sorted(out, key=lambda ev: (_d(ev[0], ev[1]), ev[0]["id"]))


def contact(tac, st, foes):
    """Id of an own line 1 or line 2 unit in contact with a visible enemy, or None."""
    vis = [e for e in foes if e.get("visible") is not False]
    for u in tac.with_role(st, "line1", "line2"):
        if tac.contacts(u, vis):
            return u["id"]
    return None


def threat(tac, st, e):
    """Id of a known enemy melee foot or rider that threatens the own line (not those within VIS1D_GUARD_M of the
    target e: the VIS1d check has them), or None."""
    SK = _SK()
    pts = [_p(u) for u in tac.with_role(st, "line1")] or [tuple(getattr(tac, "anchor", None) or (0.0, 0.0))]
    for x in RK._known(tac, st):
        if x["id"] == e["id"] or not RK._guard(tac, x) or _d(x, e) <= RK.VIS1D_GUARD_M:
            continue
        lim = VIS1E_THREAT_CAV_M if SK._rider(tac, x) else VIS1E_THREAT_M
        if any(math.hypot(x["x"] - p[0], x["z"] - p[1]) <= lim for p in pts):
            return x["id"]
    return None


def more_important(tac, st, foes, e):
    """None when nothing more important than A for target e is going on, else the reason."""
    if not defender(tac):
        return "not the defender of a field battle"
    if getattr(tac, "phase", None) not in VIS1E_PHASES:
        return "phase %s" % getattr(tac, "phase", None)
    c = contact(tac, st, foes)
    if c is not None:
        return "%s is in contact" % c
    t = threat(tac, st, e)
    if t is not None:
        return "%s threatens the line" % t
    return None


def _busy(tac, st, g, uid, now, pause=False):
    """Name of the writer that holds uid this tick (more important), or None. pause: an F5 or SP2 cycle group gives
    PAUSE (a running job waits)."""
    if g is not None:
        name = str(g.get("name") or "")
        if pause and name.startswith(PAUSE):
            return PAUSE
        if not name.startswith(PRE):
            if g.get("task") in ("withdraw", "attack") or AC.cls_of(name)[0] not in FREE_CLS:
                return name or g.get("task")
    if not AC.may_take(tac, uid, SRC, now):
        return "a claim"
    return None


def free(tac, st, u, g, vis, now):
    """None when own unit u may be sent (condition 3), else the reason."""
    SK = _SK()
    uid = u["id"]
    if not _alive(u):
        return "gone or routing"
    if SK._is_general(tac, u) or (getattr(tac, "roles", None) or {}).get(uid) == "line1":
        return "the general or line 1"
    if SK._role(tac, u) in NO_ROLES:
        return "role %s" % SK._role(tac, u)
    if u["men"] < VIS1E_MEN_SHARE * ((getattr(tac, "init_men", None) or {}).get(uid) or u["men"]):
        return "too few men"
    out = set(getattr(tac, "retreating", None) or ()) | set(getattr(tac, "withdrawn", None) or ()) \
        | set(getattr(tac, "hands_off", None) or ()) | set(getattr(tac, "directives", None) or ())
    if uid in out:
        return "withdrawn, retreating or under a directive"
    if any(_d(u, e) <= SK.SEEK1_MELEE_M for e in vis):
        return "in melee"
    return _busy(tac, st, g, uid, now)


def _kind(tac, u):
    """(order, reach m) of own unit u for A, or None: riders 0, missile units with ammunition 1, fast foot 2."""
    SK = _SK()
    if SK._rider(tac, u):
        return 0, VIS1E_RIDER_M
    if RK.missile(tac, u):
        return (None if u.get("ammo") is not None and u["ammo"] <= 0 else (1, VIS1E_FOOT_M))
    run = float((tac.db.get(u["type"]) or {}).get("speed_run") or 0)
    return (2, VIS1E_FOOT_M) if run >= VIS1E_FOOT_RUN else None


def candidates(tac, st, e, own, gm, vis, now, m, skip=()):
    """Free own units for target e in the order of A (riders by time to the target first)."""
    out = []
    for u in own:
        if u["id"] in skip or now < m["no"].get((u["id"], e["id"]), -1):
            continue
        k = _kind(tac, u)
        if k is None or _d(u, e) > k[1] or free(tac, st, u, gm.get(u["id"]), vis, now) is not None:
            continue
        run = float((tac.db.get(u["type"]) or {}).get("speed_run") or 0) or 1.0
        out.append(((k[0], _d(u, e) / run, u["id"]), u))
    return [u for _k, u in sorted(out, key=lambda x: x[0])]


def _group(tac, u, e, name):
    g = _SK()._attack_group(tac, u, e, name + "%s")
    g["on_target_lost"] = "halt"   # not "nearest": the rider must not ride on into his line
    return g


# ---------------------------------------------------------------- B: the general

def _gen_gates(tac, st, g, now):
    """None when the old strike gates let the general strike now, else the reason."""
    T = _T()
    if T is None or not getattr(T, "GENERAL_ONLY_ROUTING", False) or not getattr(T, "GENERAL_SKIRM_STRIKE", False):
        return "old strike rules off"
    if getattr(tac, "phase", None) not in ("engage", "pursuit") or getattr(tac, "endgame", None):
        return "phase %s" % getattr(tac, "phase", None)
    if now < (getattr(tac, "gen_cool", 0) or 0):
        return "strike cool down"
    if g["men"] < 0.7 * ((getattr(tac, "init_men", None) or {}).get(g["id"]) or g["men"]):
        return "too few men"
    return None


def gen_targets(tac, st, g, foes, own):
    """Hidden shooters the general may strike (the old gates of general_strike_target), nearest first."""
    T = _T()
    clear = float(getattr(T, "GENERAL_SKIRM_CLEAR_M", 80.0) or 80.0)
    try:
        radius = 110.0 + 15.0 * float(tac.aggression())
    except Exception:  # noqa: BLE001
        radius = 110.0
    known = RK._known(tac, st)
    out = []
    for e in foes:
        if e.get("visible") is not False or _d(e, g) >= radius or not tac.skirm_prey(e):
            continue
        if any(x["id"] != e["id"] and _d(x, e) < clear for x in known):
            continue
        if tac.target_safe(e, own, foes):
            out.append(e)
    return sorted(out, key=lambda e: (_d(e, g), e["id"]))


def _gen_free(tac, st, g, grp, now):
    if grp is None or str(grp.get("name") or "") != "General" or grp.get("task") == "attack":
        return (grp or {}).get("name") or "no slot group"
    if g["id"] in set(getattr(tac, "retreating", None) or ()) | set(getattr(tac, "directives", None) or ()):
        return "retreating or under a directive"
    return None if AC.may_take(tac, g["id"], SRC, now) else "a claim"


# ---------------------------------------------------------------- the per tick pass

def apply(tac, st, groups, foes=None):
    """Hook in Tactician.step right before SF.apply. Changes groups in place. Never raises."""
    if not VIS1E_ON or st is None or groups is None or tac is None:
        return groups
    try:
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
    return groups


def _end(tac, m, uid, j, why, now):
    m["jobs"].pop(uid, None)
    m["no"][(uid, j["foe"])] = now + VIS1E_NO_S
    _say(tac, m, (uid, "end"), now, "VIS1e: %s stops going for %s (%s)" % (uid, j["foe"], why))
    if j.get("kind") == "gen":
        try:
            tac.gen_cool = max(getattr(tac, "gen_cool", 0) or 0, now + 8)   # as the old strike end
        except Exception:  # noqa: BLE001
            pass
    try:
        cl = AC.claim_of(tac, uid)
        if cl is not None and cl.get("src") == SRC:
            AC.release(tac, uid)
    except Exception:  # noqa: BLE001
        pass


def _apply(tac, st, groups, foes):
    now = _now(st)
    m = _mem(tac, now)
    if not active(tac):
        for uid, j in list(m["jobs"].items()):
            _end(tac, m, uid, j, "VIS1e, VIS1d, VIS1c or VIS1 off, or siege", now)
        return
    m["no"] = {k: t for k, t in m["no"].items() if t > now}
    by = st.get("by_id") or {}
    foes = tac.foes(st) if foes is None else foes
    fid = {e["id"]: e for e in foes}
    vis = [e for e in foes if e.get("visible") is not False]
    own = tac.own(st)
    gm = {}
    for g in groups:
        for x in g.get("units") or ():
            gm.setdefault(x, g)
    T = _T()
    max_gen = int(getattr(T, "STRIKE_COMMIT_MAX_S", 45) or 45)
    others = {}
    for g in groups:
        if g.get("task") == "attack":
            for x in g.get("units") or ():
                others.setdefault(g.get("target"), set()).add(x)
    for uid, j in sorted(m["jobs"].items()):
        u, e = by.get(uid), by.get(j["foe"])
        gen = j.get("kind") == "gen"
        why = None
        if not _alive(u):
            why = "unit gone or routing"
        elif not _alive(e):
            why = "%s gone or routing" % j["foe"]
        elif j["foe"] not in fid:
            why = "%s out of sight or in a danger zone" % j["foe"]
        elif gen and e.get("visible") is not False:
            why = "%s shows, the old strike rules decide" % j["foe"]
        elif now - j["t0"] > (max_gen if gen else VIS1E_MAX_S):
            why = "time limit %d s" % (max_gen if gen else VIS1E_MAX_S)
        elif not gen and others.get(j["foe"], set()) - {uid}:   # A: one unit per shooter; the general strikes along
            why = "the normal logic attacks %s" % j["foe"]
        else:
            why = (_gen_gates(tac, st, u, now) or _gen_free(tac, st, u, gm.get(uid), now)) if gen \
                else (more_important(tac, st, foes, e) or _busy(tac, st, gm.get(uid), uid, now, pause=True))
            wait = why is PAUSE
            if why is not None and not wait:
                why = "more important: %s" % why
            elif RK.walk_off(tac, st, groups, u, e):
                why = "VIS1d: danger, the unit turns back"
            else:
                if not wait:   # a short claim (to the next tick): F5 may still start its cycle on the target
                    AC.take(tac, groups, uid, _group(tac, u, e, GEN if gen else FAR), SRC,
                            "goes for %s %s" % ("hidden shooter" if gen else "far archers", j["foe"]), now, now + 1)
                continue
        _end(tac, m, uid, j, why, now)
    busy = set(m["jobs"])
    held = {j["foe"] for j in m["jobs"].values()}
    far = [j for j in m["jobs"].values() if j.get("kind") == "far"]
    if len(far) < VIS1E_MAX:
        for e, v in far_archers(tac, st, groups, foes, own, now, skip=held):
            if len(far) >= VIS1E_MAX:
                break
            why = more_important(tac, st, foes, e)
            if why is not None:
                continue
            us = candidates(tac, st, e, own, gm, vis, now, m, skip=busy)
            pick, refused = None, None
            for u in us:
                ok, r = RK.allowed(tac, st, u, _p(e), e["id"])
                if ok:
                    pick = u
                    break
                refused = refused or r
            if pick is None:
                if refused or us == []:
                    _say(tac, m, (e["id"], "none"), now, "VIS1e: no unit for far %s %s (%s)" % (
                        _what(tac, e), e["id"], refused or "no free unit"))
                continue
            uid = pick["id"]
            m["jobs"][uid] = {"foe": e["id"], "kind": "far", "t0": now}
            far.append(m["jobs"][uid])
            busy.add(uid)
            held.add(e["id"])
            _say(tac, m, (uid, "far"), now, "VIS1e: %s goes for far %s %s (%d m, shooting at %s%s)" % (
                uid, _what(tac, e), e["id"], round(_d(e, v)), v["id"], ", hidden" if e.get("visible") is False else ""))
            AC.take(tac, groups, uid, _group(tac, pick, e, FAR), SRC, "goes for far %s %s" % (_what(tac, e), e["id"]),
                    now, now + 1)
    gens = [u for u in own if _SK()._is_general(tac, u) and u["id"] not in busy]
    for g in gens[:1]:
        if _gen_gates(tac, st, g, now) is not None or _gen_free(tac, st, g, gm.get(g["id"]), now) is not None:
            continue
        for e in gen_targets(tac, st, g, foes, own):
            if e["id"] in held or now < m["no"].get((g["id"], e["id"]), -1):
                continue
            if not RK.allowed(tac, st, g, _p(e), e["id"])[0]:
                continue
            m["jobs"][g["id"]] = {"foe": e["id"], "kind": "gen", "t0": now}
            _say(tac, m, (g["id"], "gen"), now, "VIS1e: general strike (%s) takes hidden shooter %s" % (
                g["id"], e["id"]))
            AC.take(tac, groups, g["id"], _group(tac, g, e, GEN), SRC, "strikes hidden shooter %s" % e["id"], now,
                    now + 1)
            break
