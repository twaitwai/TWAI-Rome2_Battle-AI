"""twai_spearwait.py - SW1 (owner rule karte field.4, interviews 20.11., detail 22.11.): plain spears take the charge
standing and strike back 5 s after the impact.

Owner: plain spear units (not hoplites, not pikes) do not charge when they can avoid it. They take the charge standing
(the brace bonus) and attack the unit that hit them 5 s after the impact. Against cavalry always. Against foot only
when TWAI is the battle defender (the timer works for it) and has no power advantage. When enemy cavalry rides off
again after the impact the spears stay where they are: they never chase riders, they strike back only while the rider
is still in contact.

Definitions (reused, not copied): plain spear = twai_genrescue2.plain (SP3) on own foot; battle defender =
tac.battle["ai"] == "defender"; no power advantage = F1 ratio (twai_posture.ratio) at or under
twai_engineposture.PS1_ATTACK_OVER and the posture is not attack; contact = the NR1 test (twai_linekeep.melee:
twai_noretreat.touching, an enemy within CONTACT on the same level). Field only (twai_engineposture.is_field and
twai_linekeep.gate: no siege, not the deployment, not hopeless).

Gated kind: enemy cavalry (twai_linekeep.is_cav_u: cavalry roles, chariots, kind cav) always, also routing (never chase
riders); enemy foot (twai_linekeep.foot) under the defender rule above, not while it routs. An enemy in melee with
another own unit is pinned (SW1_PINNED_OK, guessed): while it fights it charges nobody, so an attack on it (H2 side,
PR2, free flank, SU1 help) stays and it is no threat; once it is out of that melee it is gated again.
A threat: a gated enemy within its radius (SW1_LEAD_S at its json charge speed, clamped SW1_R_MIN .. SW1_R_MAX) that
closes on the spear (SW1_CLOSE_MS from the last tick, or moving at it without history). A kept wait goes on while its
enemy stays within SW1_KEEP_K times the radius.

Tactician side (apply, Tactician.step right after the LC1/PKW1/CO1 late pass, before the ARB0 meter: the last field
group writer, so PR2, LC1 pairs and CO1 are seen too). For each own plain spear unit in a group that is not exempt:
- In contact with an enemy of a free kind, or in contact without a wait record: left alone (never pulled out, NR1).
- Wait (no contact yet): an attack on a gated enemy, or a threat closing on it (whatever its group: a line march, a
  pair on foot while TWAI attacks, a halt with engage_within) -> halt group "SW1 <id> takes the charge", facing the
  threat ("face", kept until the bearing turns SW1_TURN_DEG; SW1 runs after FA1, so it faces the threat itself).
- Impact: the waited for enemy (or another gated one) comes into contact: the halt stays. SW1_STRIKE_S after the
  impact, still in contact: attack group "SW1 <id> strikes back <eid>" (on_target_lost halt), kept while that enemy
  (or another gated one) stays in contact; then NR1 and the normal rules hold the melee.
- The hitter leaves the contact: the spear stays (halt) at least SW1_STAY_S and while that enemy is within the keep
  radius; a new impact starts the 5 s again. No threat, no gated target, nothing kept: the normal group stays.
st["sw1_wait"] = {uid: enemy ids} for the executor: the gated enemies a plain spear may not start an attack on this
tick (the struck enemy and the enemies of an untouched melee are allowed). Gates: twai_patharound.may_engage (the
engage_within reflex "defends slot against", also with PA1 off) and twai_exec.Executor.attack_order (the nearest
retarget of on_target_lost "nearest"). Sieges never set st["sw1_wait"].
Exempt (unchanged, no executor gate): exit groups (withdraw, retreat, last stand, hopeless, endgame), every "Guard
general" group (GE1 to GE5, GW2 guards, GE4 escort, the Z13z7 guard box) and units with a live ARB1c emergency claim
(guarding the general cannot be avoided), "DW1 keep away", tasks other than move, halt and attack (release to the game
AI, siege tasks). A Claude directive or plan task ("Claude:", "Plan:") that attacks foot is left as it is (Claude
decided), only cavalry stays gated in the executor; one against cavalry is gated.
Logs: "SW1: A1.x takes the charge of E1.y standing (cavalry, 40 m)", "SW1: A1.x hit by E1.y: strikes back in 5 s",
"SW1: A1.x strikes back at E1.y", "SW1: E1.y rode off: A1.x stays" (foot: "fell back"), the foot rule once per change.
Hooks: twai_tactics (import, 2 lines in Tactician.step), twai_patharound.may_engage (import, 2 lines), twai_exec
(import, 1 line in attack_order); "SW1 " in twai_front2.KEEP_PREFIX, twai_pikes.NO_RECRUIT, twai_arbiter.OWNERS.
No import of twai_tactics or twai_exec. Never raises ("SW1 error: ..."). Switch SW1_ON.
SW1b (23.11., SW1B_ON): a helper attack (H2b flank, RL2 relieve, any attack) on a foot enemy that hits an own unit
within SW1B_NEAR_M in its flank or rear while that unit loses men is not undone while every free enemy cavalry is
farther than SW1B_CAV_M and none charges (closing, at the spear within SW1B_ETA_S). The wait record is dropped: in
contact it is the old melee case (never pulled out); riders near again before the contact: the normal halt.
Log "SW1b: A1.x released to help A1.y (enemy riders 70 m)" once per helped unit.
"""
import math
import sys
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

import twai_bracecharge as BRC   # BR1: hoplites and pikes brace too, Reform the Line once (BRC.BR1_ON)
import twai_linekeep as LK
import twai_reliefhold as RH   # H4c: a reliever on a live H4 loan takes no standing brace (RH.H4C_ON)

SW1_ON = True             # owner 20.11. / 22.11.: new switches on
SW1_STRIKE_S = 5          # owner value: strike back this many seconds after the impact
SW1_LEAD_S = 8.0          # guessed: threat radius = this many seconds at the enemy's json charge speed ...
SW1_R_MIN = 40.0          # guessed: ... at least this (foot) ...
SW1_R_MAX = 90.0          # guessed: ... at most this (cavalry)
SW1_R_CAV = 80.0          # guessed: radius without speed data for cavalry (foot: SW1_R_MIN)
SW1_KEEP_K = 1.25         # guessed: a wait is kept while its enemy stays within this times its radius
SW1_CLOSE_MS = 0.5        # guessed: closing speed (m/s) towards the spear that counts as closing in (as FA1_CLOSE_MS)
SW1_HEAD_DEG = 45.0       # guessed: without history a moving enemy heading this close to the spear counts as closing
SW1_STAY_S = 10           # guessed: after the hitter rode off the spear stays at least this long
SW1_TURN_DEG = 30.0       # guessed: the facing of a waiting spear follows its enemy only when it turned this much
SW1_SWITCH_M = 15.0       # guessed: a waiting spear turns to another threat only when that one is this much nearer
SW1_PINNED_OK = True      # guessed (open for the owner): an enemy in melee with another own unit is pinned: no charge
SW1B_ON = True            # SW1b (23.11., game test 20261123_014110): a waiting spear may help an own unit hit in flank/rear
SW1B_NEAR_M = 60.0        # guessed: the own unit hit in its flank or rear at most this far from the spear
SW1B_CAV_M = 50.0         # guessed: every free enemy cavalry farther than this from the spear
SW1B_ETA_S = 10.0         # guessed: a rider closing (SW1_CLOSE_MS) that would reach the spear within this long charges
SW1B_LOSS_S = 10          # guessed: the own unit lost men within this many s (NR1's melee evidence span)
#                           to take and no chase, so attacks on it stay (H2, PR2, free flank, SU1 on a pinned rider)
HALT = "SW1 %s takes the charge"
STRIKE = "SW1 %s strikes back %s"
GUARD = "Guard general"
CLAUDE = ("Claude:", "Plan:")
FREE_TASKS = ("move", "halt", "attack")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _bearing(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0


def _off(a, b):
    return abs((b - a + 180.0) % 360.0 - 180.0)


# ---------------------------------------------------------------- definitions
def plain(tac, u):
    """Own plain spear foot (SP3 definition), not the general."""
    try:
        if u.get("general") or not LK.foot(tac, u) or tac.db.role_of(u) == "general":
            return False
        return bool(_mod("twai_genrescue2").plain(tac, u))
    except Exception:  # noqa
        return False


def field(tac, st):
    try:
        return bool(_mod("twai_engineposture").is_field(tac)) and LK.gate(tac, st)
    except Exception:  # noqa
        return False


def foot_rule(tac, st):
    """(True when foot is gated too, power ratio or None, reason): battle defender, posture not attack, ratio at or
    under PS1_ATTACK_OVER."""
    b = getattr(tac, "battle", None) or {}
    if b.get("ai") != "defender":
        return False, None, "not the battle defender"
    if tac.posture() == "attack":
        return False, None, "posture attack"
    r = _mod("twai_posture").ratio(tac, st)
    lim = _mod("twai_engineposture").PS1_ATTACK_OVER
    if r is None:
        return False, None, "no power ratio"
    if r > lim:
        return False, r, "power ratio %.2f over %.1f" % (r, lim)
    return True, r, "power ratio %.2f" % r


def kind(tac, e, foot_on):
    """"cavalry" (always, also routing), "foot" (only with the foot rule, not routing) or None."""
    try:
        if LK.is_cav_u(tac, e):
            return "cavalry"
        if foot_on and not e.get("routing") and LK.foot(tac, e):
            return "foot"
    except Exception:  # noqa
        pass
    return None


def radius(tac, e, k):
    try:
        d = tac.db.get(e.get("type")) or {}
    except Exception:  # noqa
        d = {}
    v = d.get("speed_charge") or d.get("speed_run")
    if not v:
        return SW1_R_CAV if k == "cavalry" else SW1_R_MIN
    return max(SW1_R_MIN, min(SW1_R_MAX, SW1_LEAD_S * float(v)))


def closing(m, e, here, now):
    """Closing speed of e towards here (m/s) from the last tick; without history a moving enemy heading at us counts."""
    h = m["prev"].get(e["id"])
    if h and now is not None and 0 < now - h[0] <= SPD.window(None, 3, now):   # SPD1
        return (_d((h[1], h[2]), here) - _d(_p(e), here)) / float(now - h[0])
    b = e.get("bearing")
    if e.get("moving") and b is not None and _off(float(b), _bearing(_p(e), here)) < SW1_HEAD_DEG:
        return SW1_CLOSE_MS * 2
    return 0.0


def pins(tac, st, foes):
    """{enemy id: own ids in melee with it (NR1 touching)} for this tick."""
    out = {}
    NR = LK._mod("twai_noretreat")
    for o in tac.own(st):
        for e in NR.touching(o, foes):
            out.setdefault(e["id"], set()).add(o["id"])
    return out


def free(m, e, uid):
    """True when no other own unit is in melee with e (always True with SW1_PINNED_OK off)."""
    return not SW1_PINNED_OK or not ((m.get("pin") or {}).get(e["id"], set()) - {uid})


def exempt(tac, st, u, g, now):
    """"all" (left alone, no executor gate), "foot" (a Claude attack on foot: left alone, cavalry still gated in the
    executor) or None."""
    name = str(g.get("name") or "")
    if g.get("task") not in FREE_TASKS or name.startswith((GUARD, "DW1 ")):
        return "all"
    try:
        if _mod("twai_arbiter").owner_of(name)[1] == "exit":
            return "all"
        c = _mod("twai_arbclaim").claim_of(tac, u["id"], now)
        if c and c.get("cls") == "emergency":
            return "all"
    except Exception:  # noqa
        pass
    if name.startswith(CLAUDE) and g.get("task") == "attack":
        t = (st.get("by_id") or {}).get(g.get("target") or "")
        if t is None or not LK.is_cav_u(tac, t):
            return "foot"
    return None


# ---------------------------------------------------------------- memory and logs
def _mem(tac, now):
    m = tac.__dict__.get("_sw1")
    if m is None or (m.get("tick") is not None and now is not None and now < m["tick"]):
        m = tac.__dict__["_sw1"] = {"prev": {}, "rec": {}, "pin": {}, "rule": None, "tick": None}
    return m


def _say(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa
        pass


# ---------------------------------------------------------------- tactician side
def apply(tac, st, groups, foes):
    """Tactician.step hook (field, after the late pass, before ARB0): the SW1 halt and strike back groups and
    st["sw1_wait"]. Never raises."""
    if not SW1_ON:
        return
    try:
        now = st.get("tick")
        m = _mem(tac, now)
        if not field(tac, st):
            m["rec"] = {}
            return
        _apply(tac, st, groups, foes, m, now)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "SW1", e)


def _apply(tac, st, groups, foes, m, now):
    by = st.get("by_id") or {}
    foot_on, r, why = foot_rule(tac, st)
    if m["rule"] != foot_on:
        m["rule"] = foot_on
        _say(tac, "SW1: battle defender without power advantage (%s): plain spears wait for foot too" % why
             if foot_on else "SW1: plain spears wait for cavalry only (%s)" % why)
    wait, seen = {}, set()
    m["pin"] = pins(tac, st, foes)
    for u in tac.own(st):
        uid = u["id"]
        if not (plain(tac, u) or (BRC.BR1_ON and BRC.member(tac, u))):   # BR1: hoplites and pikes too
            continue
        g = next((x for x in groups if uid in (x.get("units") or ())), None)
        if g is None:
            continue
        seen.add(uid)
        ex = exempt(tac, st, u, g, now)
        if ex == "all":
            m["rec"].pop(uid, None)
            continue
        if ex == "foot":
            m["rec"].pop(uid, None)
            allowed, f_on = set(), False
        else:
            grp, allowed = _unit(tac, st, m, u, g, foes, foot_on, now, by)
            if grp is not None:
                _move_out(groups, g, uid, grp, st)
                __import__("twai_ladder").note(tac, uid, "SW1", "halt" if grp.get("task") == "halt" else "strike", now)
            f_on = foot_on
        ids = [e["id"] for e in foes if e["id"] not in allowed and kind(tac, e, f_on) and free(m, e, uid)]
        if BRC.BR1_ON:   # BR1: a hoplite or pike gates only its charger, a plain spear also a foot charger
            ids = BRC.gate(tac, m, u, ids)
        if ids:
            wait[uid] = set(ids)
            __import__("twai_ladder").note(tac, uid, "SW1", "wait", now)   # LAD1: plan-time R row (record only)
    for uid in [k for k in m["rec"] if k not in seen]:
        m["rec"].pop(uid, None)
    m["prev"] = {e["id"]: (now, float(e["x"]), float(e["z"])) for e in foes}
    m["tick"] = now
    if BRC.BR1B_ON:   # BR1b: the braced member's block neighbours halt, the others go at most 15 m ahead of it
        BRC.block(tac, st, groups, foes, m, now)
    st["sw1_wait"] = wait


def _move_out(groups, g, uid, grp, st):
    """uid from its group g into grp (at g's place). A line or column march it leaves keeps its other units on their
    old slots (shape free with the slots of g), so the line does not close up over the standing spear."""
    at = next((i for i, x in enumerate(groups) if x is g), None)
    rest = [x for x in g.get("units") or () if x != uid]
    sl = LK.slots(g, st) if g.get("task") == "move" and (g.get("shape") or "line") != "free" and rest else {}
    LK.put(groups, uid, grp, at)
    if not sl or not all(x in sl for x in rest):
        return
    for i, x in enumerate(groups):
        if x is not grp and x.get("name") == g.get("name") and list(x.get("units") or ()) == rest:
            groups[i] = dict(x, shape="free", positions=[{"unit": y, "x": sl[y][0], "z": sl[y][1]} for y in rest])
            return


def _halt(tac, uid, rec):
    LK.note(tac, uid, "SW1: takes the charge of %s standing" % rec["eid"])
    return {"name": HALT % uid, "units": [uid], "task": "halt", "face": [rec["face"][0], rec["face"][1]]}


def _strike(tac, uid, eid):
    LK.note(tac, uid, "SW1: strikes back at %s" % eid)
    return {"name": STRIKE % (uid, eid), "units": [uid], "task": "attack", "target": eid, "run": True,
            "on_target_lost": "halt"}


def _unit(tac, st, m, u, g, foes, foot_on, now, by):
    """(new group or None, enemy ids the executor may still attack)."""
    uid = u["id"]
    here = _p(u)
    rec = m["rec"].get(uid)
    near = LK._mod("twai_noretreat").touching(u, foes)
    if near:
        br = rec is not None and rec.get("br1")   # BR1: a brace counts every enemy kind in contact
        if rec is None or any(kind(tac, e, foot_on) is None and not (br and BRC.gated(tac, e)) for e in near):
            m["rec"].pop(uid, None)   # in melee without a wait, or with a free enemy: never pulled out (NR1)
            return None, {e["id"] for e in near}
        ids = {e["id"] for e in near}
        first = min(near, key=lambda e: _d(here, _p(e)))["id"]
        if rec["state"] in ("wait", "stay"):
            rec.update(state="hit", t_hit=now, eid=rec["eid"] if rec["eid"] in ids else first)
            _say(tac, "SW1: %s hit by %s: strikes back in %d s" % (uid, rec["eid"], SW1_STRIKE_S))
        elif rec["eid"] not in ids:
            rec["eid"] = first   # another gated enemy keeps the contact
        if rec["state"] == "hit" and now - rec["t_hit"] >= SW1_STRIKE_S:
            if rec.get("rel"):   # BR1: a hoplite or pike gets its normal orders back (NR1, RP1p, NR1d hold)
                return BRC.release(tac, m, uid, rec, ids)
            rec["state"] = "struck"
            _say(tac, "SW1: %s strikes back at %s" % (uid, rec["eid"]))
        if rec["state"] == "hit":
            return _halt(tac, uid, rec), set()
        return _strike(tac, uid, rec["eid"]), {rec["eid"]}
    if rec is not None and rec["state"] in ("hit", "struck"):
        e0 = by.get(rec["eid"]) or {}
        _say(tac, "SW1: %s %s: %s stays" % (rec["eid"], "rode off" if LK.is_cav_u(tac, e0) else "fell back", uid))
        rec.update(state="stay", t_stay=now)
    if BRC.BR1_ON and not plain(tac, u):   # BR1: a hoplite or pike braces by the BR1 charge test only
        return BRC.wait(tac, st, m, u, g, foes, now, by, rec)
    threat = _threat(tac, m, u, foes, foot_on, now)
    tgt = None
    if g.get("task") == "attack":
        t = by.get(g.get("target") or "")
        if t is not None and (t.get("men") or 0) > 0 and kind(tac, t, foot_on) and free(m, t, uid):
            tgt = t
    e = threat or tgt
    if rec is not None and (e is None or e["id"] != rec["eid"]) and _kept(tac, m, rec, u, by, foot_on, now):
        cur = by[rec["eid"]]   # hysteresis: the kept enemy stays the faced one unless another is SW1_SWITCH_M nearer
        if e is None or _d(here, _p(e)) > _d(here, _p(cur)) - SW1_SWITCH_M:
            e = cur
    if e is None and BRC.BR1_ON:   # BR1: a plain spear braces against a frontal foot charge too
        e = BRC.threat_plain(tac, m, u, foes, now)
    if e is None:
        m["rec"].pop(uid, None)
        return None, set()
    if RH.holds(tac, u, "SW1", tac.own(st), foes, g=g, now=now):   # H4c: a reliever on its H4 loan, no charge at it
        m["rec"].pop(uid, None)
        return None, {g["target"]}
    if SW1B_ON:   # SW1b: the helper attack (H2b flank, RL2 relieve, ...) stays while the riders are far
        rel = _release(tac, st, m, u, g, foes, now, by)
        if rel is not None:
            return rel
    k = kind(tac, e, foot_on) or (BRC.BR1_ON and "foot charge") or "cavalry"
    if rec is None or rec["eid"] != e["id"]:
        rec = m["rec"][uid] = {"state": "wait", "eid": e["id"], "face": _p(e), "kind": k, "t0": now}
        if k == "foot charge":
            rec["br1"] = True
        _say(tac, "SW1: %s takes the charge of %s standing (%s, %.0f m)" % (uid, e["id"], k, _d(here, _p(e))))
    elif _off(_bearing(here, rec["face"]), _bearing(here, _p(e))) > SW1_TURN_DEG:
        rec["face"] = _p(e)
    if BRC.BR1_ON:   # BR1: Reform the Line once before the impact
        BRC.reform(tac, u, e, rec, m, now)
    return _halt(tac, uid, rec), set()


def _release(tac, st, m, u, g, foes, now, by):
    """SW1b: (None, {target}) when g is an attack on a foot enemy that hits an own unit within SW1B_NEAR_M in its flank
    or rear (in melee, losses) and no free enemy cavalry is within SW1B_CAV_M or charging; else None. The wait record
    is dropped, so contact with the target is the old melee case (never pulled out); riders near again before the
    contact: the normal SW1 halt."""
    uid = u["id"]
    rel = m.setdefault("rel", {})
    own = _victim(tac, st, u, g, foes, now, by)
    d = _riders(tac, m, u, foes, now) if own is not None else False
    if d is False:
        rel.pop(uid, None)
        return None
    m["rec"].pop(uid, None)
    if rel.get(uid) != own:
        rel[uid] = own
        _say(tac, "SW1b: %s released to help %s (enemy riders %s)" % (uid, own, "none" if d is None else "%.0f m" % d))
    return None, {g["target"]}


def _victim(tac, st, u, g, foes, now, by):
    """The nearest own unit within SW1B_NEAR_M that g's foot target touches outside its front cone while it loses men."""
    t = by.get(g.get("target") or "") if g.get("task") == "attack" else None
    if t is None or (t.get("men") or 0) <= 0 or LK.is_cav_u(tac, t):
        return None
    NR, F2B, here, best = LK._mod("twai_noretreat"), _mod("twai_front2b"), _p(u), None
    for v in tac.own(st):
        d = _d(here, _p(v))
        if v["id"] == u["id"] or v.get("routing") or (v.get("men") or 0) <= 0 or d > SW1B_NEAR_M \
                or v.get("bearing") is None or F2B._facing(v, t) or t["id"] not in {e["id"] for e in NR.touching(v, foes)}:
            continue
        try:
            if tac.losses(v["id"], now, SW1B_LOSS_S) <= 0:
                continue
        except Exception:  # noqa
            continue
        if best is None or d < best[0]:
            best = (d, v["id"])
    return best[1] if best else None


def _riders(tac, m, u, foes, now):
    """Distance of the nearest free enemy cavalry (None without any), or False when one is within SW1B_CAV_M or
    charging (closing at SW1_CLOSE_MS or more and at the spear within SW1B_ETA_S)."""
    here, best = _p(u), None
    for e in foes:
        if e.get("routing") or (e.get("men") or 0) <= 0 or not LK.is_cav_u(tac, e) or not free(m, e, u["id"]):
            continue
        d = _d(here, _p(e))
        v = closing(m, e, here, now)
        if d <= SW1B_CAV_M or (v >= SW1_CLOSE_MS and d / v <= SW1B_ETA_S):
            return False
        best = d if best is None else min(best, d)
    return best


def _threat(tac, m, u, foes, foot_on, now):
    """The nearest gated enemy within its radius that closes on u, or None."""
    here, best = _p(u), None
    for e in foes:
        if e.get("routing") or (e.get("men") or 0) <= 0:
            continue
        k = kind(tac, e, foot_on)
        if k is None or not free(m, e, u["id"]):
            continue
        d = _d(here, _p(e))
        if d > radius(tac, e, k) or closing(m, e, here, now) < SW1_CLOSE_MS:
            continue
        if best is None or d < best[0]:
            best = (d, e)
    return best[1] if best else None


def _kept(tac, m, rec, u, by, foot_on, now):
    """A wait goes on: after a ride off at least SW1_STAY_S; its enemy (not routing, visible, still gated) within the
    keep radius."""
    if rec.get("br1"):   # BR1: a charge is kept while the charger still comes
        return BRC.kept(tac, m, rec, u, by, now)
    if rec["state"] == "stay" and now - rec.get("t_stay", now) < SW1_STAY_S and rec["eid"] in by:
        return True
    e = by.get(rec["eid"])
    if e is None or e.get("routing") or (e.get("men") or 0) <= 0 or e.get("visible") is False:
        return False
    k = kind(tac, e, foot_on)
    return k is not None and free(m, e, u["id"]) and _d(_p(u), _p(e)) <= SW1_KEEP_K * radius(tac, e, k)


# ---------------------------------------------------------------- executor side
def no_engage(u, e, st):
    """twai_patharound.may_engage top: True when SW1 forbids u to start an attack on e this tick."""
    try:
        w = (st or {}).get("sw1_wait") if SW1_ON else None
        return bool(w) and e.get("id") in (w.get(u.get("id")) or ())
    except Exception:  # noqa
        return False


def pool(u, foes, st):
    """twai_exec.Executor.attack_order nearest retarget: foes without the ones SW1 forbids for u."""
    try:
        w = ((st or {}).get("sw1_wait") or {}).get(u.get("id")) if SW1_ON else None
        return [e for e in foes if e.get("id") not in w] if w else foes
    except Exception:  # noqa
        return foes
