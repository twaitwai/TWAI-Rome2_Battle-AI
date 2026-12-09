"""twai_wingguard.py - SP3b (owner 22.11.): the SP3 wing guard redesigned. Switch SP3B_ON.

Why: the SP3 wing guard (twai_genrescue2.wing_guards) stood 20 m behind the end of line 1 and only faced the cavalry;
8 sim seeds with it on lost about 2 units against off (Nachtrag_SP3), so SP3_WING_ON stayed off.
Owner rule 22.11. (exact): "Spears attack only riders that attack them themselves, are bound (in melee), or stand at
most 20 m away. Otherwise they stand practically back to back with the line, but rather frontally towards the flanking
riders."

Rule (field only, the SP3 gates: SP3_ON, SP3_WING_ON, field, not hopeless):
- A side is active while enemy cavalry (not routing; free or bound in melee) on that side of the line is within
  twai_genrescue2.SP3_SIDE_M of the end of line 1.
- Guard pick as SP3: the nearest plain spear unit (twai_genrescue2.plain) of line 2 or the reserve, not in contact,
  not in a Claude, Plan or general group, the claim allows src SP3; the kept guard stays (also in a melee with riders,
  not in one with foot). None: the outermost line 1 unit, when plain spears, guards in place (no group, log only):
  line 1 never leaves the line. At most one guard per side.
- Post: SP3B_BACK_M behind the end unit of line 1, its outer edge flush with the line end (back to back), facing the
  threat rider (the nearest active rider to the end): "Spear guard SP3b <uid>" move, shape free, run.
- Strike (attack group "Spear guard SP3b <uid>", on_target_lost halt) on a rider only when
  (a) it attacks the guard: in melee with it (NR1 touching), or within SP3B_ATTACK_M closing at SP3B_CLOSE_MS or more
      (moving and heading at it without history),
  (b) it is bound in melee with another own unit and within SP3B_BOUND_M of the post,
  (c) it is within SP3B_STRIKE_M (owner value 20 m) of the guard.
  Not when the H2 suicide check says no (twai_front2.H2_SUICIDE_RATIO times the power: free enemies within
  H2_SUPPORT_M of the rider against the guard and own units within H2_SUPPORT_M of them), unless the rider is in melee
  with the guard already. Hysteresis: a strike goes on while a condition holds with SP3B_HYST_M more reach, then
  SP3B_HOLD_S more seconds while the target stays within SP3B_CHASE_M of the post; then back to the post.
- Claim twai_arbclaim src "SP3" (class safety, the group name keeps the "Spear guard SP3" prefix of twai_arbiter.OWNERS
  and the "Spear" prefix of twai_front2.KEEP_PREFIX). SW1 (twai_spearwait) runs later: an attack on a free rider that
  closes in becomes its standing take-the-charge and strike back; a bound rider is pinned, the attack stays.
Logs "SP3b: ...". State tac._sp3b. Hook: twai_genrescue2.wing_guards (3 lines). No import of twai_tactics.
Never raises ("SP3b error: ...").

SP3c (fix 23.11., session 20261123_014110): A1.8 flipped "guards the right end in the line" / "keeps the right end (0 s
there ...)" / "released (not free)" 44 times. The in-line guard never set its start time, so _stay saw 0 s, and the kept
guard was re-tested with line 2 and the reserve only, so it was released. Now the in-line guard stores its start, _stay
stores a missing start, a kept in-line guard is re-tested as line 1, and a guard is not released for "no cavalry within"
until SP3C_HOLD_S game seconds after the last rider near its end (it faces the nearest rider; a rider on the 300 m
edge does not flip it). Switch SP3C_ON (off: exactly as before).
"""
import math
import sys
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed
import twai_cmdcav as CMD4   # CMD4: a rider the cavalry group answers needs no wing guard
import twai_reliefhold as RH   # H4c: a reliever on a live H4 loan is no wing guard (RH.H4C_ON)

SP3B_ON = True            # owner 17.11.: new switches on
SP3B_BACK_M = 15.0        # LF1 (owner 23.11.): post centre this far behind the end unit's centre (was 10, kept with LF1 off)
SP3B_BACK_OLD_M = 10.0    # the old post depth (LF1_ON off)
SP3B_SWITCH_S = 15        # LF1 (owner 23.11.): a guard changes ends only after this many seconds at its end ...
SP3B_SWITCH_M = 60.0      # ... and when the threat on the other side is this much nearer to that end
SP3B_VIA_M = 30.0         # LF1: a guard on the wrong side walks over a waypoint this far behind the block centre
SP3B_STRIKE_M = 20.0      # owner value: a rider this close to the guard is struck
SP3B_BOUND_M = 40.0       # guessed: a rider bound in melee with an own unit this close to the post is struck
SP3B_ATTACK_M = 80.0      # guessed: a rider closing on the guard attacks it only within this
SP3B_CLOSE_MS = 0.5       # guessed (as SW1_CLOSE_MS): closing speed towards the guard that counts as attacking it
SP3B_HEAD_DEG = 45.0      # guessed (as SW1_HEAD_DEG): without history a moving rider heading this close attacks
SP3B_HYST_M = 10.0        # guessed: a running strike keeps its condition with this much more reach
SP3B_HOLD_S = 3           # guessed: after the last condition the strike goes on this many seconds
SP3B_CHASE_M = 60.0       # guessed: a strike ends at once when its target is this far from the post (no chase)
SP3B_SAY_S = 10           # a hold line for the same guard and rider at most this often
SP3B_NAME = "Spear guard SP3b %s"
SP3C_ON = True            # fix 23.11. (owner: new switches on); False = the old latch
SP3C_HOLD_S = 8           # guessed: a guard decision holds this many game seconds against "no cavalry within"


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _R5():
    return _mod("twai_genrescue2")


def _GE():
    return _mod("twai_genescape")


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _bearing(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0


def _off(a, b):
    return abs((b - a + 180.0) % 360.0 - 180.0)


def _lf_on():
    """LF1 (twai_linefront.LF1_ON) switches the post depth, the end change rule and the route behind the block."""
    try:
        return bool(_mod("twai_linefront").LF1_ON)
    except Exception:  # noqa
        return False


def _back():
    return SP3B_BACK_M if _lf_on() else SP3B_BACK_OLD_M


def _side(s_):
    return "right" if s_ > 0 else "left"


def _err(tac, ex):
    msg = "%s: %s" % (type(ex).__name__, ex)
    try:
        seen = tac.__dict__.setdefault("_sp3b_err", set())
        if msg not in seen:
            seen.add(msg)
            tac.log("SP3b error: %s" % msg)
    except Exception:  # noqa
        pass


def _touch(u, foes):
    """NR1's melee test (enemies within CONTACT on the same level)."""
    return _mod("twai_noretreat").touching(u, foes)


def _mem(tac, now):
    m = tac.__dict__.get("_sp3b")
    if not isinstance(m, dict) or now < m.get("tick", now):
        m = tac.__dict__["_sp3b"] = {"tick": now, "side": {}, "strike": {}, "prev": {}, "said": {}, "since": {},
                                     "via": {}}
    m["tick"] = now
    return m


def _power(tac, u):
    try:
        return float(tac.power(u))
    except Exception:  # noqa
        return float(u.get("men") or 0)


def _hold_name(groups, uid):
    g = next((x for x in groups if uid in (x.get("units") or [])), None)
    return str((g or {}).get("name") or "")


# ---------------------------------------------------------------- the three strike conditions
def closing(m, e, here, now):
    """Closing speed of rider e towards here (m/s) from its last seen tick; without history a moving rider heading at
    here counts as closing (2 * SP3B_CLOSE_MS)."""
    h = m["prev"].get(e["id"])
    if h and 0 < now - h[0] <= SPD.window(None, 3, now):   # SPD1
        return (_d((h[1], h[2]), here) - _d(_p(e), here)) / float(now - h[0])
    b = e.get("bearing")
    if e.get("moving") and b is not None and _off(float(b), _bearing(_p(e), here)) < SP3B_HEAD_DEG:
        return SP3B_CLOSE_MS * 2
    return 0.0


def why(m, tac, a, e, post, pins, now, extra=0.0):
    """The reason a guard a may strike rider e ("attacks it", "bound with A1.3", "18 m") or None. extra: more reach
    for a running strike (hysteresis)."""
    here = _p(a)
    dist = _d(_p(e), here)
    if dist <= SP3B_STRIKE_M + extra:                                       # (c)
        return "%.0f m" % dist
    if a["id"] in pins.get(e["id"], ()):                                    # (a) in melee with the guard
        return "attacks it"
    if dist <= SP3B_ATTACK_M + extra and closing(m, e, here, now) >= SP3B_CLOSE_MS:   # (a) closing on it
        return "attacks it"
    mates = sorted(pins.get(e["id"], set()) - {a["id"]})
    if mates and _d(_p(e), post) <= SP3B_BOUND_M + extra:                  # (b)
        return "bound with %s" % mates[0]
    return None


def suicide(tac, a, e, foes, own, pins):
    """(True when the strike is clearly bad, own power, enemy power): H2's rule (twai_front2.H2_SUICIDE_RATIO,
    H2_SUPPORT_M). A rider in melee with the guard is never refused (the fight is there already)."""
    if a["id"] in pins.get(e["id"], ()):
        return False, 0.0, 0.0
    F2 = _mod("twai_front2")
    reach, ratio = float(F2.H2_SUPPORT_M), float(F2.H2_SUICIDE_RATIO)
    grp = [f for f in foes if f["id"] != e["id"] and _d(_p(f), _p(e)) <= reach and not pins.get(f["id"])] + [e]
    mates = [o for o in own if o["id"] != a["id"] and not o.get("routing")
             and any(_d(_p(o), _p(f)) <= reach for f in grp)]
    mine = _power(tac, a) + sum(_power(tac, o) for o in mates)
    theirs = sum(_power(tac, f) for f in grp)
    return theirs >= ratio * max(mine, 1.0), mine, theirs


# ---------------------------------------------------------------- post
def post(tac, ln, k, s_, a, fwd, lat):
    """The guard post: SP3B_BACK_M (LF1 off: SP3B_BACK_OLD_M) behind the centre of the end unit ln[k], the guard's outer
    edge flush with the end of line 1 on side s_."""
    e_ = ln[k]
    lt = e_["x"] * lat[0] + e_["z"] * lat[1]
    end = lt + s_ * 0.5 * float(e_.get("width") or 0.0)
    L = end - s_ * 0.5 * float(a.get("width") or 0.0)
    f = e_["x"] * fwd[0] + e_["z"] * fwd[1] - _back()
    p = (fwd[0] * f + lat[0] * L, fwd[1] * f + lat[1] * L)
    try:
        return tuple(tac.clamp_to_map(p))
    except Exception:  # noqa
        return p


# ---------------------------------------------------------------- hook
def apply(tac, st, groups, foes, used):
    """Hook in twai_genrescue2.wing_guards (after its SP3 gates) instead of the old body. Never raises."""
    try:
        if not SP3B_ON or st is None or groups is None:
            return
        _apply(tac, st, groups, foes or [], used if used is not None else set())
    except Exception as ex:  # noqa
        _err(tac, ex)


def _cav(tac, e):
    return _GE()._cav(tac, e)


def _apply(tac, st, groups, foes, used):
    import twai_arbclaim as ACL
    R5, GE = _R5(), _GE()
    now = st["tick"]
    m = _mem(tac, now)
    fwd, lat = tac.axes()
    ln = [u for u in tac.with_role(st, "line1") if tac.alive(u)]
    own = tac.own(st)
    riders = [e for e in foes if not e.get("routing") and _cav(tac, e) and GE._alive(e)] if ln else []
    riders = [e for e in riders if not CMD4.answers(tac, e["id"], now)]   # CMD4: the cavalry group answers it
    try:
        if not riders:
            for s_, uid in list(m["side"].items()):
                tac.log("SP3b: %s released from the %s end of the line (no cavalry)" % (uid, _side(s_)))
            m["side"].clear()
            m["strike"].clear()
            return
        pins = {}
        for o in own:
            for e in _touch(o, riders):
                pins.setdefault(e["id"], set()).add(o["id"])
        lt = [u["x"] * lat[0] + u["z"] * lat[1] for u in ln]
        half = [0.5 * float(u.get("width") or 0.0) for u in ln]
        mid = sum(lt) / len(lt)
        taken = set()
        stay = _stay(tac, m, R5, ln, lt, half, mid, riders, fwd, lat, now) if _lf_on() else {}
        for s_ in (-1, 1):
            _one(tac, st, groups, foes, used, m, R5, ACL, own, ln, lt, half, mid, riders, pins, taken, s_, fwd, lat,
                 now, stay)
    finally:
        m["prev"] = {e["id"]: (now, float(e["x"]), float(e["z"])) for e in riders}


def _end(ln, lt, half, s_, fwd, lat):
    """(index of the end unit, the end point of line 1 on side s_)."""
    k = max(range(len(ln)), key=lambda i: s_ * lt[i])
    L = lt[k] + s_ * half[k]
    f = ln[k]["x"] * fwd[0] + ln[k]["z"] * fwd[1]
    return k, (fwd[0] * f + lat[0] * L, fwd[1] * f + lat[1] * L)


def _near(R5, riders, end, mid, s_, lat):
    return [e for e in riders if s_ * (e["x"] * lat[0] + e["z"] * lat[1] - mid) > 0
            and _d(_p(e), end) <= R5.SP3_SIDE_M]


def _stay(tac, m, R5, ln, lt, half, mid, riders, fwd, lat, now):
    """LF1 (owner 23.11.): {side: guard} for guards that keep their end although the threat went to the other side: a
    guard changes ends only after SP3B_SWITCH_S at its end AND when the threat on the other side is SP3B_SWITCH_M
    nearer to that end than the nearest rider is to its own end (a rider hovering in front of the centre flipped A1.8
    13 and 11 times in G-FX23)."""
    out = {}
    for s_, uid in list(m["side"].items()):
        if m["side"].get(-s_) is not None:
            continue   # the other end has its own guard: no change of ends
        _k, end = _end(ln, lt, half, s_, fwd, lat)
        _k2, end2 = _end(ln, lt, half, -s_, fwd, lat)
        other = _near(R5, riders, end2, mid, -s_, lat)
        if not other:
            continue
        d_other = min(_d(_p(e), end2) for e in other)
        d_own = min(_d(_p(e), end) for e in riders)
        since = m.setdefault("since", {}).setdefault(s_, now) if SP3C_ON else m.setdefault("since", {}).get(s_, now)
        if now - since >= SP3B_SWITCH_S and d_other + SP3B_SWITCH_M <= d_own:
            continue
        out[s_] = uid
        if m["said"].get(("stay", uid)) != s_:
            m["said"][("stay", uid)] = s_
            tac.log("SP3b: %s keeps the %s end (%d s there, threat on the other side %d m, own end %d m)" % (
                uid, _side(s_), now - since, round(d_other), round(d_own)))
    for key in [k for k in m["said"] if isinstance(k, tuple) and k[0] == "stay" and k[1] not in out.values()]:
        m["said"].pop(key, None)
    return out


def _via(tac, st, m, a, s_, fwd, lat):
    """LF1: a guard on the other side of the block centre than its post walks over a waypoint SP3B_VIA_M behind the
    block centre (never in front of the line); None when it may walk straight. Block: twai_pikewall.block_ids of the
    last pass, else line 1."""
    by = st.get("by_id") or {}
    try:
        ids = _mod("twai_pikewall").block_ids(tac, st)
    except Exception:  # noqa
        ids = set()
    us = [by[x] for x in ids if x in by] or [u for u in tac.with_role(st, "line1") if tac.alive(u)]
    if not us:
        return None
    cl = sum(u["x"] * lat[0] + u["z"] * lat[1] for u in us) / len(us)
    cf = sum(u["x"] * fwd[0] + u["z"] * fwd[1] for u in us) / len(us) - SP3B_VIA_M
    rec = m.setdefault("via", {}).get(a["id"])
    if rec is None or rec.get("side") != s_:
        rec = m["via"][a["id"]] = {"side": s_, "done": False}
    ga, gf = a["x"] * lat[0] + a["z"] * lat[1], a["x"] * fwd[0] + a["z"] * fwd[1]
    if rec["done"] or s_ * (ga - cl) >= 0:
        return None
    wp = (fwd[0] * cf + lat[0] * cl, fwd[1] * cf + lat[1] * cl)
    if gf <= cf or _d(_p(a), wp) <= float(getattr(_mod("twai_exec"), "WAYPOINT_REACHED", 25.0)):
        rec["done"] = True
        return None
    if not rec.get("said"):
        rec["said"] = True
        tac.log("SP3b: %s goes to the %s end behind the block (waypoint (%d, %d))" % (
            a["id"], _side(s_), round(wp[0]), round(wp[1])))
    return wp


def _one(tac, st, groups, foes, used, m, R5, ACL, own, ln, lt, half, mid, riders, pins, taken, s_, fwd, lat, now,
         stay=None):
    stay = stay or {}
    k, end = _end(ln, lt, half, s_, fwd, lat)
    near = _near(R5, riders, end, mid, s_, lat)
    keep = m["side"].get(s_)
    held = keep is not None and stay.get(s_) == keep
    if SP3C_ON and near:
        m.setdefault("seen", {})[s_] = now   # SP3c: the last tick with a rider near this end
    if not near and held:
        near = list(riders)   # LF1: it keeps its end, facing the nearest rider
    if not near and SP3C_ON and keep is not None and now - m.setdefault("seen", {}).get(s_, -SP3C_HOLD_S) < SP3C_HOLD_S:
        near = list(riders)   # SP3c: the guard decision holds SP3C_HOLD_S after the last rider near, facing the nearest
    if not near:
        if keep is not None:
            tac.log("SP3b: %s released from the %s end of the line (no cavalry within %d m)"
                    % (keep, _side(s_), R5.SP3_SIDE_M))
            m["side"].pop(s_, None)
            m["strike"].pop(s_, None)
        return
    e0 = min(near, key=lambda e: _d(_p(e), end))

    def free(a, roles, kept=False):
        hn = _hold_name(groups, a["id"])
        if a["id"] in taken or (a["id"] in stay.values() and a["id"] != keep) or not _GE()._alive(a) \
                or a.get("kind") == "ship" or not R5.plain(tac, a) \
                or tac.roles.get(a["id"]) not in roles \
                or hn.startswith(("Claude:", "Plan:", "Guard general", "General")) \
                or not ACL.may_take(tac, a["id"], "SP3", now):
            return False
        if RH.holds(tac, a, "SP3b", own, foes, groups=groups, now=now):   # H4c: a reliever on its H4 loan
            return False
        if kept:                    # the kept guard: a melee with riders is its job, one with foot is not
            return not any(not _cav(tac, e) for e in _touch(a, foes))
        return not tac.contacts(a, foes)
    c = [x for x in own if x["id"] == keep and free(x, ("line2", "reserve"), True)] \
        or [x for x in own if free(x, ("line2", "reserve"))]          # line 1 stays in the line (owner 21.11.)
    if held and not (c and c[0]["id"] == keep):
        c = []   # LF1: the kept guard is not free any more: released as before
    if c:
        a = c[0] if c[0]["id"] == keep else min(c, key=lambda x: _d(_p(x), _p(e0)))
    elif free(ln[k], ("line1",)) and (not held or (SP3C_ON and keep == ln[k]["id"])):   # the outermost line 1 unit
        a = ln[k]                                                                     # is plain spears
        taken.add(a["id"])
        m["strike"].pop(s_, None)
        if keep != a["id"]:
            m["side"][s_] = a["id"]
            if SP3C_ON:
                m.setdefault("since", {})[s_] = now   # SP3c: its start, for _stay and the hold
            tac.log("SP3b: %s guards the %s end in the line against %s" % (a["id"], _side(s_), e0["id"]))
        return
    else:
        if keep is not None:
            tac.log("SP3b: %s released from the %s end of the line (not free)" % (keep, _side(s_)))
        m["side"].pop(s_, None)
        m["strike"].pop(s_, None)
        return
    taken.add(a["id"])
    if keep != a["id"]:
        m["strike"].pop(s_, None)
    p = post(tac, ln, k, s_, a, fwd, lat)
    grp = _strike(tac, st, m, a, p, riders, foes, own, pins, s_, now)
    if grp is None:
        grp = {"name": SP3B_NAME % a["id"], "units": [a["id"]], "task": "move", "to": [p[0], p[1]], "shape": "free",
               "positions": [{"unit": a["id"], "x": p[0], "z": p[1]}], "face": [e0["x"], e0["z"]], "run": True}
        what = "faces %s at the %s end" % (e0["id"], _side(s_))
        wp = _via(tac, st, m, a, s_, fwd, lat) if _lf_on() else None
        if wp is not None:
            grp["waypoints"] = [[wp[0], wp[1]]]   # LF1: behind the block, never in front of it
    else:
        what = "strikes %s" % grp["target"]
    ACL.take(tac, groups, a["id"], grp, "SP3", "SP3b wing guard: %s" % what, now)
    used.add(a["id"])
    tac.notes[a["id"]] = "SP3b: wing guard, %s" % what
    if keep != a["id"]:
        m["side"][s_] = a["id"]
        m.setdefault("since", {})[s_] = now
        tac.log("SP3b: %s guards the %s end facing %s (%.0f m)" % (a["id"], _side(s_), e0["id"], _d(_p(e0), end)))


def _strike(tac, st, m, a, p, riders, foes, own, pins, s_, now):
    """The attack group of a running or new strike, or None (the guard holds its post)."""
    rec = m["strike"].get(s_)
    if rec is not None and rec.get("uid") == a["id"]:
        e = st["by_id"].get(rec["eid"])
        alive = e is not None and _GE()._alive(e) and e["id"] in {x["id"] for x in riders}
        if alive and why(m, tac, a, e, p, pins, now, SP3B_HYST_M):
            rec["last"] = now
        if not alive or now - rec["last"] > SP3B_HOLD_S or _d(_p(e), p) > SP3B_CHASE_M:
            m["strike"].pop(s_, None)
            tac.log("SP3b: %s back to its post" % a["id"])
            return None
        return _attack(a, e)
    m["strike"].pop(s_, None)
    best = None
    for e in sorted(riders, key=lambda x: _d(_p(x), _p(a))):
        w = why(m, tac, a, e, p, pins, now)
        if not w:
            continue
        bad, mine, theirs = suicide(tac, a, e, foes, own, pins)
        if bad:
            key = (a["id"], e["id"])
            if now - m["said"].get(key, -10 ** 9) >= SP3B_SAY_S:
                m["said"][key] = now
                tac.log("SP3b: %s holds: %s too strong (power %.0f against %.0f)" % (a["id"], e["id"], theirs, mine))
            continue
        best = (e, w)
        break
    if best is None:
        return None
    e, w = best
    m["strike"][s_] = {"uid": a["id"], "eid": e["id"], "t0": now, "last": now}
    tac.log("SP3b: %s strikes %s (%s)" % (a["id"], e["id"], w))
    return _attack(a, e)


def _attack(a, e):
    return {"name": SP3B_NAME % a["id"], "units": [a["id"]], "task": "attack", "target": e["id"], "run": True,
            "on_target_lost": "halt"}
