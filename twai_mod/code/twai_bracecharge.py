"""twai_bracecharge.py - BR1 (owner rule 01.12.2026): spears, hoplites and pikes brace for a charge.

Owner: "For all spears, hoplites and pikes: when an enemy runs at them frontally to attack, they halt at once. Not a
move back to their position, a halt. If available and there is time, 'Reform the Line' once, so they stand in time,
reflect the charge and do maximum damage. A few seconds later they get the normal attack orders." Against cavalry and
foot. Phalanx units keep their phalanx (Reform the Line does not break it). Stand still when the enemy is already
close; Reform the Line once when it is still some metres away but clearly attacking. The bracing unit turns only so
far that the charge hits it at most BR1_IMPACT_MAX_DEG off its front (owner); no turn in melee.

BR1 widens SW1 (twai_spearwait.py), no second copy: the SW1 halt group "SW1 <id> takes the charge", the impact and the
strike time SW1_STRIKE_S, the pinned rule (SW1_PINNED_OK), the field gate and st["sw1_wait"] are reused.
- Unit set: SW1's plain spears plus hoplites (twai_genrescue2.is_hoplite) and pikes (twai_genrescue2.is_pike), own
  foot, not the general.
- A charger (threat): an enemy (cavalry, chariot, elephant or foot) within the SW1 radius that is not pinned and runs at
  the unit: closing speed (enemy motion only, SW1 closing) at least BR1_CHARGE_K times its json speed_run, its path
  within BR1_PATH_DEG of the line to the unit (history needed: no reading, no charge). Foot only from the unit's front
  arc (BR1_FRONT_DEG). A slow walker or an enemy that passes by is no charger: the line advance goes on.
- Hoplites and pikes: only BR1 chargers (SW1's defender foot rule and the attack-to-halt path stay for plain spears).
  Executor gate (st["sw1_wait"]) only for the charger itself while waiting or hit. Facing: no turn when the charger
  comes at most BR1_IMPACT_MAX_DEG off the front; else a turn of (angle - BR1_IMPACT_MAX_DEG) towards it, from the
  bearing at the start of the wait. A unit already in a halt group that needs no turn keeps its group (pike walls).
  SW1_STRIKE_S after the impact the unit gets its normal orders back (NR1, RP1, RP1p, NR1d phalanx hold), no strike
  group. Plain spears: SW1 as it is, plus the frontal foot charger when SW1 gates no enemy.
- Reform the Line ("steady_retreat") once per charge when the time to contact is BR1_REFORM_MIN_S .. BR1_REFORM_MAX_S;
  closer: halt only. Only when the type has the ability, the game did not refuse it, no other formation (phalanx keys
  excepted) is on and the shared Tactician.reform_t gap (BR1_REFORM_GAP_S, the in-melee rule's 30 s) is over. Field only
  (SW1 field gate). The lines go out the same step (hook after SWT.apply in Tactician.step).
Logs: "BR1: A1.3 braces for the charge of E1.1 (cavalry, 45 m, turn 35 deg)", "BR1: A1.3 reforms the line before the
charge of E1.1 (4.0 s)", "BR1: A1.3 back to its orders after the impact of E1.1". Switch BR1_ON. Never raises.
Hooks: twai_spearwait (_apply, _unit, _kept), twai_tactics.Tactician.step (import, 2 lines after SWT.apply).

BR1b (owner 01.12.2026, switch BR1B_ON): a PKW1/PHX1 block member in a brace (BR1 record "wait" or "hit") keeps the
block closed. Its row: block members (twai_alone.block) within BR1B_ROW_M depth of it, chained along the lateral axis
(LK.axes) while the edge gap is at most BR1B_NEIGHBOUR_M. The nearest member left and right halt facing their current
facing (no turn, no move back), unless in melee, bracing or already halted. The other row members with an enemy in front
of their frontage (twai_linedirect.in_front), not in melee, get a move or attack target at most BR1B_AHEAD_M ahead of
the braced unit (same lateral; a halt when already there). A free member (no enemy in front) keeps its orders, flank
moves included. All ends when the brace record ends. Logs "BR1b: A1.4 halts beside the braced A1.3", "BR1b: A1.5 held
to 15 m ahead of the braced A1.3". Hook: twai_spearwait._apply (end).
"""
import math
import sys

BR1_ON = True    # owner 09.12.2026: on again, halt and turn only (BR1_REFORM_ON False); was off since game test 20261201_220837
BR1_REFORM_ON = False  # owner 09.12.: halt and turn only, no Reform the Line
BR1_CHARGE_K = 0.7         # guessed, owner to tune: a charger closes at least this share of its json speed_run
BR1_FOOT_MS = 2.0          # guessed, owner to tune: charge speed (m/s) for foot without json speed_run
BR1_CAV_MS = 4.0           # guessed, owner to tune: ... for cavalry, chariots, elephants
BR1_PATH_DEG = 30.0        # guessed, owner to tune: the charger's path within this of the line to the unit
BR1_FRONT_DEG = 90.0       # guessed, owner to tune: foot charges only from within this of the unit's front
BR1_IMPACT_MAX_DEG = 45.0  # owner value: the charge hits at most this far off the front (turn = angle - this)
BR1_REFORM_MIN_S = 1.0     # owner 01.12.: the line is usable at once, the full formation stands after about 3 s; only under 1 s: halt only
BR1_REFORM_MAX_S = 6.0     # guessed, owner to tune: ... and at most this
BR1_REFORM_GAP_S = 30      # the in-melee reform rule's gap (Tactician.abilities), shared through tac.reform_t
BR1_FACE_M = 200.0         # face point this far out along the new facing (the executor turns to the point)
BR1B_ON = False   # owner 01.12.2026 after game test 20261201_220837: off (no halt, no Reform the Line on a charge)
BR1B_NEIGHBOUR_M = 40.0    # guessed, owner to tune: a direct neighbour stands at most this edge gap beside the braced unit
BR1B_ROW_M = 50.0          # guessed, owner to tune: block members within this depth of the braced unit form its row
BR1B_AHEAD_M = 15.0        # owner value: the other members go at most this far ahead of the braced unit
HELD = "BR1b %s halts beside %s"
CLAMP = "BR1b %s held near %s"
REFORM = "steady_retreat"
PHALANX = ("dylans_test_2", "form_hoplite_phalanx", "form_pike_wall", "form_pike_phalanx")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _SW():
    return _mod("twai_spearwait")


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _bearing(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0


def _signed(a, b):
    """b - a in -180 .. 180."""
    return (b - a + 180.0) % 360.0 - 180.0


def _say(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa
        pass


# ---------------------------------------------------------------- definitions
def member(tac, u):
    """Own hoplite or pike foot unit, not the general (the units BR1 adds to SW1's plain spears)."""
    try:
        LK = _mod("twai_linekeep")
        if u.get("general") or not LK.foot(tac, u) or tac.db.role_of(u) == "general":
            return False
        G = _mod("twai_genrescue2")
        return bool(G.is_hoplite(tac, u) or G.is_pike(tac, u))
    except Exception:  # noqa
        return False


def label(tac, e):
    """"cavalry", "chariot", "elephant", "foot" or None."""
    try:
        LK = _mod("twai_linekeep")
        r = tac.db.role_of(e)
        if r in ("elephant", "chariot"):
            return r
        if LK.is_cav_u(tac, e):
            return "cavalry"
        if LK.foot(tac, e):
            return "foot"
    except Exception:  # noqa
        pass
    return None


def charge_ms(tac, e, k):
    try:
        v = (tac.db.get(e.get("type")) or {}).get("speed_run")
    except Exception:  # noqa
        v = None
    if v:
        return BR1_CHARGE_K * float(v)
    return BR1_FOOT_MS if k == "foot" else BR1_CAV_MS


def runs_at(m, e, here, now):
    """(closing speed, path angle) of e towards here from the last tick, or None without history."""
    SW = _SW()
    h = m["prev"].get(e["id"])
    if not h or now is None or not 0 < now - h[0] <= _mod("twai_gamespeed").window(None, 3, now):
        return None
    dt = float(now - h[0])
    vx, vz = (float(e["x"]) - h[1]) / dt, (float(e["z"]) - h[2]) / dt
    if math.hypot(vx, vz) < 1e-6:
        return 0.0, 180.0
    path = abs(_signed(math.degrees(math.atan2(vx, vz)) % 360.0, _bearing(_p(e), here)))
    return SW.closing(m, e, here, now), path


def threat(tac, m, u, foes, now):
    """The nearest enemy that charges u (BR1 rule), or None."""
    SW = _SW()
    here, best, b = _p(u), None, u.get("bearing")
    for e in foes:
        if e.get("routing") or (e.get("men") or 0) <= 0 or e.get("visible") is False:
            continue
        k = label(tac, e)
        if k is None or not SW.free(m, e, u["id"]):
            continue
        d = _d(here, _p(e))
        if d > SW.radius(tac, e, "foot" if k == "foot" else "cavalry"):
            continue
        r = runs_at(m, e, here, now)
        if r is None or r[0] < charge_ms(tac, e, k) or r[1] > BR1_PATH_DEG:
            continue
        if k == "foot" and b is not None and abs(_signed(float(b), _bearing(here, _p(e)))) > BR1_FRONT_DEG:
            continue
        if best is None or d < best[0]:
            best = (d, e)
    return best[1] if best else None


def kept(tac, m, rec, u, by, now):
    """A BR1 wait goes on: after a ride off at least SW1_STAY_S; its enemy (not routing, visible) within the keep radius
    and still coming (SW1_CLOSE_MS). An enemy that stops: the normal orders again (no standing against a slow
    approach)."""
    SW = _SW()
    if rec["state"] == "stay" and now - rec.get("t_stay", now) < SW.SW1_STAY_S and rec["eid"] in by:
        return True
    e = by.get(rec["eid"])
    if e is None or e.get("routing") or (e.get("men") or 0) <= 0 or e.get("visible") is False:
        return False
    k = label(tac, e)
    if k is None or not SW.free(m, e, u["id"]):
        return False
    here = _p(u)
    return (_d(here, _p(e)) <= SW.SW1_KEEP_K * SW.radius(tac, e, "foot" if k == "foot" else "cavalry")
            and SW.closing(m, e, here, now) >= SW.SW1_CLOSE_MS)


def gated(tac, e):
    """A kind a BR1 wait counts as the hitter in contact (any enemy BR1 braces against)."""
    return label(tac, e) is not None


def turn(b0, here, at):
    """(new bearing, turn in degrees) so the charge from at hits at most BR1_IMPACT_MAX_DEG off the front."""
    off = _signed(float(b0), _bearing(here, at))
    if abs(off) <= BR1_IMPACT_MAX_DEG:
        return float(b0) % 360.0, 0.0
    t = math.copysign(abs(off) - BR1_IMPACT_MAX_DEG, off)
    return (float(b0) + t) % 360.0, t


def face(rec, here, at):
    """Sets rec face (a point BR1_FACE_M out along the new facing) and turn; without a bearing: face the charger."""
    b0 = rec.get("b0")
    if b0 is None:
        rec["face"], rec["turn"] = at, None
        return
    nb, t = turn(b0, here, at)
    r = math.radians(nb)
    rec["face"] = (here[0] + BR1_FACE_M * math.sin(r), here[1] + BR1_FACE_M * math.cos(r))
    rec["turn"] = t


# ---------------------------------------------------------------- tactician side (through twai_spearwait)
def wait(tac, st, m, u, g, foes, now, by, rec):
    """The wait part of twai_spearwait._unit for a hoplite or pike unit: (new group or None, allowed enemy ids)."""
    SW = _SW()
    uid, here = u["id"], _p(u)
    e = threat(tac, m, u, foes, now)
    if rec is not None and (e is None or e["id"] != rec["eid"]) and kept(tac, m, rec, u, by, now):
        cur = by[rec["eid"]]   # hysteresis as SW1
        if e is None or _d(here, _p(e)) > _d(here, _p(cur)) - SW.SW1_SWITCH_M:
            e = cur
    if e is None:
        m["rec"].pop(uid, None)
        return None, set()
    if rec is None or rec["eid"] != e["id"]:
        k = label(tac, e) or "cavalry"
        rec = m["rec"][uid] = {"state": "wait", "eid": e["id"], "kind": k, "t0": now, "br1": True, "rel": True,
                               "b0": u.get("bearing"), "aim": _p(e)}
        face(rec, here, _p(e))
        t = rec["turn"]
        _say(tac, "BR1: %s braces for the charge of %s (%s, %.0f m, %s)" % (
            uid, e["id"], k, _d(here, _p(e)), "faces it" if t is None else "turn %.0f deg" % abs(t)))
    elif abs(_signed(_bearing(here, rec["aim"]), _bearing(here, _p(e)))) > SW.SW1_TURN_DEG:
        rec["aim"] = _p(e)
        face(rec, here, _p(e))
    reform(tac, u, e, rec, m, now)
    if g.get("task") == "halt" and rec.get("turn") == 0.0:
        return None, set()   # already standing, no turn needed: its group stays (pike wall, PIKE1 slot)
    return SW._halt(tac, uid, rec), set()


def release(tac, m, uid, rec, ids):
    """SW1_STRIKE_S after the impact: a hoplite or pike gets its normal orders back (no strike group)."""
    m["rec"].pop(uid, None)
    _say(tac, "BR1: %s back to its orders after the impact of %s" % (uid, rec["eid"]))
    return None, ids


def threat_plain(tac, m, u, foes, now):
    """A plain spear: a frontal foot charger (SW1 gates no foot for it now), or None."""
    e = threat(tac, m, u, foes, now)
    return e if e is not None and label(tac, e) == "foot" else None


def gate(tac, m, u, ids):
    """st["sw1_wait"] ids of u: a hoplite or pike only its charger while waiting or hit; a plain spear SW1's ids plus a
    BR1 foot charger."""
    rec = m["rec"].get(u["id"])
    live = rec is not None and rec.get("br1") and rec["state"] in ("wait", "hit")
    if not _SW().plain(tac, u):
        return [rec["eid"]] if live else []
    return ids + [rec["eid"]] if live and rec["eid"] not in ids else ids


def reform(tac, u, e, rec, m, now):
    """Reform the Line once per charge in the time window (queued for lines())."""
    if rec.get("ref") or rec["state"] != "wait":
        return
    try:
        here = _p(u)
        v = _SW().closing(m, e, here, now)
        if v <= 0:
            return
        eta = max(0.0, _d(here, _p(e)) - _mod("twai_tactics").CONTACT) / v
        if eta > BR1_REFORM_MAX_S:
            return   # still far: later
        rec["ref"] = True   # once per charge, also when too close (halt only)
        uid = u["id"]
        if not BR1_REFORM_ON or eta < BR1_REFORM_MIN_S or not available(tac, u, now):
            return
        tac.__dict__.setdefault("_br1_lines", []).append("o=%s,ability,%s" % (uid, REFORM))
        tac.reform_t[uid] = now
        _say(tac, "BR1: %s reforms the line before the charge of %s (%.1f s)" % (uid, e["id"], eta))
    except Exception as ex:  # noqa: BLE001
        _say(tac, "BR1 error: %s" % ex)


def available(tac, u, now):
    """The type has Reform the Line, the game did not refuse it, no other formation is on, the shared gap is over."""
    uid = u["id"]
    keys = set((tac.db.get(u["type"]) or {}).get("active_abilities") or [])
    if REFORM not in keys or (uid, REFORM) in getattr(tac, "abil_bad", ()):
        return False
    on = (getattr(tac, "ability_on", None) or {}).get(uid)
    if on and on not in PHALANX:
        return False
    return now - (getattr(tac, "reform_t", None) or {}).get(uid, -99) > BR1_REFORM_GAP_S


def lines(tac):
    """Tactician.step hook after SWT.apply: the queued Reform the Line lines of this step."""
    try:
        return tac.__dict__.pop("_br1_lines", None) or []
    except Exception:  # noqa
        return []


# ---------------------------------------------------------------- BR1b: the block stays closed (twai_spearwait._apply end)
def block(tac, st, groups, foes, m, now):
    """BR1b: the direct neighbours of a braced block member halt, the other row members with an enemy in front go at
    most BR1B_AHEAD_M ahead of it. Never raises."""
    if not (BR1_ON and BR1B_ON):
        return
    try:
        _block(tac, st, groups, foes, m)
    except Exception as ex:  # noqa: BLE001
        _say(tac, "BR1b error: %s" % ex)


def _row(rows, b, dep, sid, hw):
    """(direct neighbours, other chained members) of the braced b in its row along the lateral axis."""
    row = sorted((u for u in rows if not u.get("routing") and abs(dep(_p(u)) - dep(_p(b))) <= BR1B_ROW_M),
                 key=lambda u: sid(_p(u)))
    i = next(k for k, u in enumerate(row) if u["id"] == b["id"])
    near, far = [], []
    for step in (-1, 1):
        j = i
        while 0 <= j + step < len(row):
            a, c = row[j], row[j + step]
            if abs(sid(_p(a)) - sid(_p(c))) - hw(a) - hw(c) > BR1B_NEIGHBOUR_M:
                break
            (near if j == i else far).append(c)
            j += step
    return near, far


def _block(tac, st, groups, foes, m):
    mem = tac.__dict__.setdefault("_br1b", {"halt": {}, "held": set()})
    rows = _mod("twai_alone").block(tac, st)
    brace = [u for u in rows if (m["rec"].get(u["id"]) or {}).get("br1")
             and m["rec"][u["id"]]["state"] in ("wait", "hit")]
    if not brace:
        mem["halt"], mem["held"] = {}, set()
        return
    LK = _mod("twai_linekeep")
    fwd, lat = LK.axes(tac)
    dep = lambda p: p[0] * fwd[0] + p[1] * fwd[1]   # noqa: E731
    sid = lambda p: p[0] * lat[0] + p[1] * lat[1]   # noqa: E731
    hw = _mod("twai_patharound").half_width
    live = [e for e in foes if not e.get("routing")]
    braced = {u["id"] for u in brace}
    halt, cap = {}, {}
    for b in brace:
        near, far = _row(rows, b, dep, sid, hw)
        for c in near:
            halt.setdefault(c["id"], b["id"])
        lim = dep(_p(b)) + BR1B_AHEAD_M
        for c in far:
            if c["id"] not in cap or cap[c["id"]][1] > lim:
                cap[c["id"]] = (b["id"], lim)
    by = st.get("by_id") or {}
    for uid, bid in halt.items():
        u, g = by.get(uid), _group(groups, uid)
        if u is None or g is None or uid in braced or g.get("task") == "halt" or LK.melee(u, live):
            continue
        _SW()._move_out(groups, g, uid, {"name": HELD % (uid, bid), "units": [uid], "task": "halt",
                                         "face": _ahead(u, fwd)}, st)
        if mem["halt"].get(uid) != bid:
            _say(tac, "BR1b: %s halts beside the braced %s" % (uid, bid))
    mem["halt"] = {k: v for k, v in halt.items() if k not in braced}
    held = set()
    for uid, (bid, lim) in cap.items():
        u, g = by.get(uid), _group(groups, uid)
        if u is None or g is None or uid in braced or uid in halt or LK.melee(u, live):
            continue
        if not any(_mod("twai_linedirect").in_front(tac, u, e) for e in live):
            continue   # owner: a free member keeps its orders (flank moves too)
        if g.get("task") == "move":
            to, face = LK.slots(g, st).get(uid), g.get("face")
        elif g.get("task") == "attack" and by.get(g.get("target")) is not None:
            to = _p(by[g["target"]])
            face = list(to)
        else:
            continue
        if to is None or dep(to) <= lim:
            continue
        if dep(_p(u)) >= lim - 0.5:
            grp = {"name": CLAMP % (uid, bid), "units": [uid], "task": "halt", "face": _ahead(u, fwd)}
        else:
            s = sid(to)
            pt = [s * lat[0] + lim * fwd[0], s * lat[1] + lim * fwd[1]]
            grp = {"name": CLAMP % (uid, bid), "units": [uid], "task": "move", "to": pt, "shape": "line",
                   "face": list(face) if face else [pt[0] + BR1_FACE_M * fwd[0], pt[1] + BR1_FACE_M * fwd[1]],
                   "run": bool(g.get("run"))}
        _SW()._move_out(groups, g, uid, grp, st)
        key = (uid, bid, m["rec"][bid].get("t0"))
        held.add(key)
        if key not in mem["held"]:
            _say(tac, "BR1b: %s held to %.0f m ahead of the braced %s" % (uid, BR1B_AHEAD_M, bid))
    mem["held"] = held | {k for k in mem["held"] if k[1] in braced}


def _group(groups, uid):
    return next((x for x in groups if uid in (x.get("units") or ())), None)


def _ahead(u, fwd):
    """A face point along u's current facing (no turn), the army front when it has no bearing."""
    here = _p(u)
    try:
        r = math.radians(float(u["bearing"]))
        d = (math.sin(r), math.cos(r))
    except (KeyError, TypeError, ValueError):
        d = fwd
    return [here[0] + BR1_FACE_M * d[0], here[1] + BR1_FACE_M * d[1]]
