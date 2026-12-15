"""twai_phaltruth.py - PH4: the phalanx state from the bridge; PH3: the phalanx stays on near his foot (latch).

Game test G-FX23 (session 20261122_231325): perform_special_ability is a pure toggle and the bridge wrote field 20
(current special ability) only for enemy units, so PH1 believed. Battle 2: A1.3/A1.6 started ON (TWAI was the battle
defender), PH1 assumed off, every toggle was inverted. Speed evidence: dylans_test_2 walked 0.69 of 1.25 m/s (x0.55).
Block members toggled 12 and 33 times per battle: PHX1's 150 m rule reacted to the hovering enemy general and switched
"off (marches)" beyond 150 m without hysteresis.

Owner rules 23.11. (owner, DeI): the phalanx stays on when running or charging. The battle defender's phalanx units
start ON, the attacker's OFF. The button is never greyed. Switch it on in time before the melee, off when the unit pulls
out of a melee.

PH4 (switch PH4_ON, hooks in twai_phalanx.unit / _may):
1. Truth: with the bridge cap own_sa and a usable reading the reading is the belief, every tick (log "PH4: A1.3 belief
   corrected to on (bridge)"). Usable: the value is one of the unit's phalanx keys (on), or empty ("-", "none") once
   the game has shown that key for some unit in this battle (off). It is unproven whether the game reports formations
   in current_special_ability, so an empty value alone means nothing. After our own toggle the readings are ignored for
   PH4_SETTLE_TICKS plus two Python steps (the bridge executes the order after it wrote the next state); a reading
   against the toggle after that counts only when it holds PH4_CONFIRM_TICKS; PH4_UNFOLLOWED_MAX such toggles in a row
   and the reading is not used for that unit any more.
2. Fallback start: battle defender in a field battle (tac.battle kind field, ai defender) on, else as PH1 (game
   deployment of a siege defence on, else off). Re-checked every tick until the first toggle (the battle info may come
   after the first tick).
3. Fallback speed evidence on the real order: tac.last_groups (the final groups of the previous step, after the
   PKW1/CO1 late pass) and tac.ex_status (the executor's status of that step). Walk order, status marching or attacks,
   the same job, moving, over PH4_SPAN_TICKS game seconds, straight, at least PH4_EVID_M, no enemy within
   PH4_CLEAR_M, no own toggle in the window, not tired. Speed / own json walk speed below PH4_ON_K on, above PH4_OFF_K
   off; two agreeing readings correct the belief without a toggle. Block members too (replaces PH1_BLOCK_FIX_ON).
   Only for formations that slow at least PH4_EVID_MULT (pikes, form_pike_wall 0.85: no readable speed).
   RT1 30.11. (switch PH4_RUN_ON): the window is the run of samples of that one order, up to PH4_HIST, at least
   PH4_SPAN_TICKS and PH4_EVID_M; the fixed 6 s window never reached 6 m at phalanx speed (0.69 m/s x 6 s = 4.1 m).
   PH4c 05.12. (switch PH4C_ON, field only): the window counts only when the unit walked freely to a fixed point: not
   while the PKW2 block held or moved its march depth, not to a moving slot (a slot re-sent as it moves sets the
   pace: session 0.85 m/s for a 1.25 m/s walk), no stop, no turn (`paced`). Log "PH4c:" once per unit. PH4_ON_K stays 0.70 (DeI x0.55 reads 0.55).
   PH4d 06.12. (switch PH4D_ON, field only): an "on" reading also needs speed / (walk x ground factor x slope factor)
   under PH4_ON_K over the window (heights: the unit's own alt; ground: TR1 source, GRD2 immunity); no height or no
   ground: no "on" reading (`slowed`). Against the belief of our own last toggle two agreeing readings with disjoint
   windows. Session 20261206_000910: A1.6 (really off) read 0.82 m/s uphill, the toggles inverted.
4. Timing: an attack order on a not routing enemy within PH4_ATTACK_M switches on (at the latest with the attack).
   Off when the unit pulls out of a melee: exit groups (withdraw, retreat, last stand), a withdraw task, a retreating
   unit, or a move that leads it PH4_OUT_M farther from its contact enemy, seen on two steps and not held by NR1 (the
   executor status of the previous step). The pull-out stays off while the same move goes on (PH4_OUT_MAX_S).
   Reason "pulls out ...": it may undo a toggle at once (as "marches"). A refusal keeps PH1's refused path.
PH3 (switch PH3_ON): once a phalanx unit is on with enemy FOOT in front within PHX1_FORM_M (150 m), it stays on until
   the nearest enemy foot in front is beyond PH3_OFF_M (200 m) for PH3_OFF_S game seconds (ticks, so any tick jump), or
   it pulls out. An enemy rider alone does not trigger PHX1's 150 m rule (only enemy foot is passed to it). The latch
   reason does not start with "marches" (twai_phalanx.HARD), so ABILITY_HOLD_S applies.
Field battle step only (twai_linekeep.gate) for PH3 and the timing; truth and start everywhere. Never raises.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

import twai_gamespeed as SPD
from twai_unitq import mem_get as _mem_get   # P2b B mem

PH4_ON = True
PH3_ON = True

PH4_CAP = "own_sa"          # cap token of a bridge that writes field 20 for own units
PH4_EMPTY = ("", "-", "none", "nil", "null", "false")
PH4_SETTLE_TICKS = 3        # after our own toggle: readings ignored this many ticks plus two Python steps
PH4_CONFIRM_TICKS = 6       # a reading against our last toggle counts when it holds this long (a 5-tick slot)
PH4_UNFOLLOWED_MAX = 2      # this many toggles in a row the reading did not follow: reading not used for the unit
PH4_SPAN_TICKS = 6          # speed window (game seconds; PH4_RUN_ON: at least this long)
PH4_EVID_M = 6.0            # ... at least this far (x0.55 walks 0.69 m/s: about 9 s)
PH4_RUN_ON = True           # RT1 30.11.: window = the run of samples of one walk order (else a fixed 6 s window)
PH4_STRAIGHT = 0.9          # ... net displacement at least this share of the walked path
PH4_CLEAR_M = 40.0          # ... no enemy this close
PH4_ON_K = 0.70             # speed / own walk speed below this: on (dylans_test_2 x0.55)
PH4_OFF_K = 0.90            # ... above this: off
PH4_EVID_MULT = 0.7         # speed evidence only for formations slowing at least this much (json stat_speed)
PH4_READ_GAP = 3            # two agreeing readings at least this many ticks apart ...
PH4_READ_KEEP = 30          # ... and at most this many
PH4_HIST = 12               # samples kept per unit
PH4B_ON = True              # PH4b (game test 20261123_151227): an "off" speed reading needs the long window to agree
PH4B_LONG_S = 20            # ... net speed over this many game seconds ...
PH4B_LONG_K = 0.80          # ... at least this share of the own walk speed (a pike or hoplite in phalanx stays at 0.55)
PH4B_HIST = 40              # samples kept per unit while PH4b is on
PH4C_ON = True              # PH4c (game test 20261205_130221): speed evidence only from a unit that walks freely to a
                            # fixed point (not paced by the PKW2 block or a slow moving slot, no stop, no turn)
PH4C_FIX_M = 1.5            # ... the order point (and the PKW2 depth) moves at most this much over the window
PH4C_STOP_K = 0.25          # ... one step slower than this share of the own walk: it stopped
PH4C_TURN_DEG = 30.0        # ... one step (or the way to the point) more than this off the net walk: it turned
PH4C_FRESH_S = 2            # ... PKW2 data at most this many ticks old (or two Python steps) counts as membership
PH4D_ON = True              # PH4d (game test 20261206_000910): an "on" reading is corrected for slope and ground
PH4D_SLOPE_K = 2.0          # guessed (owner question): uphill walk factor 1 - K x grade (no downhill speed-up)
PH4D_SLOPE_MIN = 0.5        # ... at least this factor
PH4_ATTACK_M = 200.0        # guessed: an attack on an enemy within this switches on
PH4_OUT_M = 20.0            # a move this much farther from the contact enemy than the unit is now: pulls out
PH4_OUT_SAME_M = 10.0       # the same pull-out move (target shifted by less)
PH4_OUT_MAX_S = 30          # a pull-out keeps the phalanx off at most this long (DG1 CAP_S)
PH3_OFF_M = 200.0           # the latch holds while his nearest foot in front is within this ...
PH3_OFF_S = 10              # ... or beyond it for less than this many game seconds
PULL = "pulls out"          # reason prefix that may undo a toggle at once (twai_phalanx._may)
MARCH = ("marching", "attacks")   # executor status of a unit that walks its order


def _PH():
    return sys.modules.get("twai_phalanx") or __import__("twai_phalanx")


def _LK():
    return sys.modules.get("twai_linekeep") or __import__("twai_linekeep")


def _T():
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _mem(tac):
    return _mem_get(tac, "_ph4", lambda: {"proven": set(), "isk": {}, "contra": {}, "follow": {}, "unf": {},
                                          "untrusted": set(), "said": set(), "ev": {}, "reads": {}, "latch": {},
                                          "out": {}, "cand": {}, "tick": None})


from twai_unitq import say_once_m as _say


def _err(tac, where, e):
    try:
        _say(tac, _mem(tac), ("err", where), "PH4 error (%s): %s" % (where, e))
    except Exception:  # noqa
        pass


from twai_unitq import dist_pt as _d


from twai_unitq import xz_float as _p


def hard(why):
    """twai_phalanx._may: a pull-out may undo a toggle at once (ABILITY_GAP still applies)."""
    return (PH4_ON or PH3_ON) and str(why or "").startswith(PULL)


# ---------------------------------------------------------------- start belief

def _defender_field(tac):
    b = getattr(tac, "battle", None) or {}
    try:
        siege = tac.siege_known_def() or tac.siege_known_att()
    except Exception:  # noqa
        siege = False
    return b.get("kind") == "field" and b.get("ai") == "defender" and not siege


def start(tac):
    """(belief, reason) at the first sight of a phalanx unit (PH4 on)."""
    try:
        if _PH().game_deploys(tac):
            return "on", "game deployment"
        if _defender_field(tac):
            return "on", "battle defender (PH4)"
        if (getattr(tac, "battle", None) or {}).get("ai") == "attacker":
            return "off", "battle attacker (PH4)"
    except Exception as e:  # noqa
        _err(tac, "start", e)
    return "off", "battle start"


def _start_fix(tac, S, uid):
    """The start belief follows the battle info until the first toggle of the unit."""
    if S.why.get(uid) != "start" or uid in S.sent:
        return
    b, txt = start(tac)
    if b != S.belief.get(uid):
        _PH()._set(tac, S, uid, b, "start", "assumed %s (%s)" % (b, txt))


# ---------------------------------------------------------------- truth from the bridge

def _is_key(tac, m, v):
    if v not in m["isk"]:
        try:
            m["isk"][v] = bool(_PH().key_info(tac.db, v)[0])
        except Exception:  # noqa
            m["isk"][v] = False
    return m["isk"][v]


def _scan(tac, m, st):
    """Once per tick: phalanx keys the game shows for any unit (either side) prove that it reports them."""
    if m["tick"] == st.get("tick"):
        return
    m["tick"] = st.get("tick")
    if PH4_CAP not in (st.get("caps") or ()):
        return
    _say(tac, m, "cap", "PH4: the bridge reports the special ability of own units (cap own_sa)")
    for u in st.get("units") or ():
        v = u.get("ability")
        if v and v not in m["proven"] and _is_key(tac, m, v):
            m["proven"].add(v)
            tac.log("PH4: the bridge shows %s for %s: the reading is the phalanx truth for this key" % (v, u.get("id")))


def reading(tac, u, pk, st):
    """"on", "off" or None (no usable reading) for an own unit with the phalanx keys pk."""
    if not PH4_ON or PH4_CAP not in (st.get("caps") or ()) or not u.get("sa_read"):
        return None
    m = _mem(tac)
    v = str(u.get("ability") or "").strip()
    if v in pk:
        m["proven"].add(v)
        return "on"
    if v.lower() in PH4_EMPTY:
        return "off" if any(k in m["proven"] for k in pk) else None
    return None   # another ability: says nothing about the phalanx


def settle(tac):
    return PH4_SETTLE_TICKS + SPD.window(tac, 2)


def truth(tac, S, u, pk, st):
    """Hook in twai_phalanx.unit: start belief re-check, then belief := reading. Returns the usable reading or None."""
    try:
        return _truth(tac, S, u, pk, st)
    except Exception as e:  # noqa
        _err(tac, "truth", e)
        return None


def _truth(tac, S, u, pk, st):
    if not PH4_ON:
        return None
    m = _mem(tac)
    uid, now = u["id"], st["tick"]
    _start_fix(tac, S, uid)
    _scan(tac, m, st)
    if uid in m["untrusted"]:
        return None
    r = reading(tac, u, pk, st)
    if r is None:
        if PH4_CAP in (st.get("caps") or ()):
            _say(tac, m, "fallback", "PH4: no phalanx key in the bridge reading yet (%s): start rule and speed "
                                     "evidence" % uid)
        return None
    b = S.belief.get(uid)
    s = S.sent.get(uid)
    if s is not None and s[1] in pk and m["follow"].get(uid) != s[0]:
        if now - s[0] <= settle(tac):
            return r   # the bridge may not have executed it yet
        if r == b:
            m["follow"][uid] = s[0]
            m["unf"][uid] = 0
            m["contra"].pop(uid, None)
            return r
        c = m["contra"].get(uid)
        if c is None or c[1] != r:
            m["contra"][uid] = (now, r)
            return r
        if now - c[0] < PH4_CONFIRM_TICKS:
            return r
        m["follow"][uid] = s[0]
        n = m["unf"][uid] = m["unf"].get(uid, 0) + 1
        if n >= PH4_UNFOLLOWED_MAX:
            m["untrusted"].add(uid)
            tac.log("PH4: %s: the bridge reading did not follow %d toggles: not used for this unit" % (uid, n))
            return None
    elif r == b:
        m["contra"].pop(uid, None)
        return r
    m["contra"].pop(uid, None)
    PH = _PH()
    PH._set(tac, S, uid, r, None, None)
    S.reads.pop(uid, None)
    m["reads"].pop(uid, None)
    PH._mirror(tac, S, uid, pk[0])
    tac.log("PH4: %s belief corrected to %s (bridge)" % (uid, r))
    return r


# ---------------------------------------------------------------- speed evidence on the real order

def _real(tac, uid):
    """(signature, run) of the unit's final group of the previous step, or (None, None)."""
    for g in getattr(tac, "last_groups", None) or ():
        if uid in (g.get("units") or ()):
            p = next((p for p in g.get("positions") or [] if p.get("unit") == uid), None)
            to = (p["x"], p["z"]) if p else (g.get("to") or (0, 0))
            dest = (round(float(to[0]) / 10.0), round(float(to[1]) / 10.0))
            return (g.get("task"), g.get("target"), dest, g.get("name")), bool(g.get("run"))
    return None, None


def long_off_ok(h, now, gv):
    """PH4b: True when the net speed over the last PH4B_LONG_S seconds of the history is at least PH4B_LONG_K of the
    walk speed gv. No sample that old, or an error: False (no correction to off). Session 20261123_151227: A1.6 walked
    0.67 m/s for 54 s in phalanx, a 6 s burst of 1.5 m/s while going round A1.2 corrected the belief to off, the next
    toggle switched the real phalanx off before the melee."""
    try:
        old = [p for p in h if now - p[0] >= PH4B_LONG_S]
        if not old or gv <= 0:
            return False
        a, b = old[-1], h[-1]
        return math.hypot(b[1] - a[1], b[2] - a[2]) / (b[0] - a[0]) / gv >= PH4B_LONG_K
    except Exception:  # noqa
        return False


def _slot(tac, uid):
    """PH4c: (x, z, own) the unrounded point of the unit's final group of the previous step, or None. own: the
    group has a position for the unit (its slot); else the point is the group's `to` (a line centre)."""
    try:
        for g in getattr(tac, "last_groups", None) or ():
            if uid in (g.get("units") or ()):
                q = _dest(g, uid)
                own = any(p.get("unit") == uid for p in g.get("positions") or [])
                return (q[0], q[1], own) if q else None
    except Exception:  # noqa
        pass
    return None


def _pkw2_info(tac, uid, now):
    """PH4c: (tick, depth, holds) of the PKW2 block march while uid is a fresh member of it, else None. Fresh: the
    march ran and observed uid within PH4C_FRESH_S ticks (or two Python steps); an old block state is no membership."""
    try:
        m2 = tac.__dict__.get("_pkw2")
        if not isinstance(m2, dict) or m2.get("t") is None or m2.get("d") is None:
            return None
        fresh = max(PH4C_FRESH_S, SPD.window(tac, 2))
        if not 0 <= now - m2["t"] <= fresh:
            return None
        if not any(0 <= now - t <= fresh for t in ((m2.get("wl") or {}).get(uid) or {})):
            return None
        return (m2["t"], float(m2["d"]), m2.get("hold") is not None)
    except Exception:  # noqa
        return None


def _cos(a, b):
    la, lb = math.hypot(a[0], a[1]), math.hypot(b[0], b[1])
    return (a[0] * b[0] + a[1] * b[1]) / (la * lb) if la > 0 and lb > 0 else 1.0


def paced(w, gv):
    """PH4c: why the walk of window w (samples of _evidence) is set by someone else, or None when the unit walked
    freely to a fixed point. Session 20261205_130221: A1.6 (phalanx really off) walked 0.85 m/s behind the PKW2 block
    that held its depth for it (slot 8 m ahead, moving with it); k 0.68 corrected the belief to on, the next two
    toggles left the phalanx off at the melee."""
    if len(w) < 2 or any(len(p) < 9 for p in w):
        return "no order point"
    dt = float(w[-1][0] - w[0][0])
    pk = [p[8] for p in w if p[8] is not None]
    if any(x[2] for x in pk):
        return "the phalanx block held its march"
    if len(pk) >= 2 and pk[-1][0] > pk[0][0]:
        dd = pk[-1][1] - pk[0][1]
        if abs(dd) > PH4C_FIX_M:
            return "the phalanx block marched %.2f m/s" % (dd / float(pk[-1][0] - pk[0][0]))
    pts = [p[7] for p in w]
    if any(q is None for q in pts):
        return "no order point"
    if max(_d(pts[0], q) for q in pts) > PH4C_FIX_M:
        return "its slot moved %.2f m/s" % (_d(pts[0], pts[-1]) / dt)
    net = (w[-1][1] - w[0][1], w[-1][2] - w[0][2])
    ct = math.cos(math.radians(PH4C_TURN_DEG))
    for a, b in zip(w, w[1:]):
        s = math.hypot(b[1] - a[1], b[2] - a[2])
        if s / float(b[0] - a[0]) < PH4C_STOP_K * gv:
            return "it stopped"
        if s > 0.3 and _cos((b[1] - a[1], b[2] - a[2]), net) < ct:
            return "it turned"
    aim = (pts[-1][0] - w[0][1], pts[-1][1] - w[0][2])
    own = pts[-1][2] if len(pts[-1]) > 2 else True   # the line centre of a group without positions: no aim check
    if own and math.hypot(aim[0], aim[1]) > PH4C_FIX_M and _cos(aim, net) < ct:
        return "it did not walk to its point"
    return None


def _alt(p):
    """PH4d: the unit's height in a sample (index 9), or None."""
    return p[9] if len(p) > 9 else None


def slowed(tac, u, w, gv):
    """PH4d: (expected walk m/s, text) over the window w: gv x ground factor x slope factor; (None, why) without a
    height at both ends or a known ground at every sample. Session 20261206_000910: A1.6 (phalanx really off) read
    0.82 m/s of 1.25 on a 10 to 20 % climb (h 406.6 to 408.3), the belief went to on and every later toggle inverted."""
    import twai_groundall as GA
    import twai_groundfx as GX
    import twai_terrainmap as TM
    a0, a1 = _alt(w[0]), _alt(w[-1])
    net = math.hypot(w[-1][1] - w[0][1], w[-1][2] - w[0][2])
    if a0 is None or a1 is None or net <= 0:
        return None, "no height"
    grade = (float(a1) - float(a0)) / net
    fs = 1.0 if grade <= 0 else max(PH4D_SLOPE_MIN, 1.0 - PH4D_SLOPE_K * grade)
    bt, eff = TM.terrain(tac), TM.effects(tac)
    if bt is None or not bt.features():
        return None, "no ground"
    cat = GX.category(tac, u)
    du = tac.db.get(u["type"]) if GA.GRD2_ON else None
    inv, worst = 0.0, (1.0, None)
    for p in w:
        g = bt.ground(p[1], p[2])
        if g is None:
            return None, "no ground"
        f = GX.speed(eff, cat, g)
        f = GA.speed_ok(eff, g, du, f) if du is not None else f
        inv += 1.0 / max(0.05, f)
        worst = min(worst, (f, g), key=lambda x: x[0])
    fg = len(w) / inv
    text = ("uphill %.0f %%" % (grade * 100) if grade >= 0.005 else
            "downhill %.0f %%" % (-grade * 100) if grade <= -0.005 else "flat")
    if worst[1] is not None and worst[0] < 1.0:
        text += ", %s %.2f" % (worst[1], fg)
    return gv * fs * fg, text


def _ph4d(tac, m, S, u, w, v, gv, vd, now):
    """PH4d: the read gap for this reading, or None when it does not count. An "on" reading needs the speed under
    PH4_ON_K of the walk corrected for slope and ground (`slowed`); a reading against the belief of our own last toggle
    needs a second agreeing reading whose window starts after the first reading (not two views of one slope)."""
    uid = u["id"]
    if vd == "on":
        exp, text = slowed(tac, u, w, gv)
        if exp is None or v / exp >= PH4_ON_K:
            last = m.setdefault("dign", {})
            if now - last.get(uid, -999) > PH4_READ_KEEP:   # once per stretch of ignored readings
                tac.log("PH4d: %s reading ignored (%s%s, walked %.2f m/s, walk %.2f m/s)" % (
                    uid, text, "" if exp is None else ", expected %.2f m/s" % exp, v, gv))
            last[uid] = now
            return None
    s = S.sent.get(uid)
    own = s is not None and m.get("dfix", {}).get(uid, -999) < s[0] and S.belief.get(uid) != vd
    return max(PH4_READ_GAP, now - w[0][0] + 1) if own else PH4_READ_GAP


def evidence(tac, S, u, g, foes, st, key):
    """Replaces twai_phalanx._evidence while PH4 is on (only without a usable bridge reading)."""
    try:
        _evidence(tac, S, u, foes, st, key)
    except Exception as e:  # noqa
        _err(tac, "evidence", e)


def _evidence(tac, S, u, foes, st, key):
    PH = _PH()
    m = _mem(tac)
    uid, now = u["id"], st["tick"]
    mult = PH.key_info(tac.db, key)[1]
    if mult is None or mult > PH4_EVID_MULT:
        return   # pikes (form_pike_wall 0.85): no readable speed
    sig, run = _real(tac, uid)
    stat = str((getattr(tac, "ex_status", None) or {}).get(uid) or "")
    h = m["ev"].setdefault(uid, [])
    if h and h[-1][0] >= now:
        return
    h.append((now, float(u["x"]), float(u["z"]), bool(u.get("moving")), stat.startswith(MARCH), sig, run)
             + ((_slot(tac, uid), _pkw2_info(tac, uid, now)) if PH4C_ON else ((None, None) if PH4D_ON else ()))
             + ((u.get("alt"),) if PH4D_ON else ()))
    del h[:-(PH4B_HIST if PH4B_ON else PH4_HIST)]
    if PH4_RUN_ON:   # RT1: the samples of one walk order the executor marches all through (each one closes a step)
        w = []
        for p in reversed(h[-PH4_HIST:]):
            if p[5] is None or p[5] != sig or p[6] or not p[3] or not p[4]:
                break
            w.insert(0, p)
        if len(w) < 2 or now - w[0][0] < PH4_SPAN_TICKS:
            return
    else:
        old = [i for i, p in enumerate(h) if now - p[0] >= PH4_SPAN_TICKS]
        if not old:
            return
        w = h[old[-1]:]
        if any(p[5] is None or p[5] != sig or p[6] or not p[3] or not p[4] for p in w):
            return   # not one walk order the executor marches all through the window
    if now - tac.ability_t.get(uid, -999) < (now - w[0][0]) + SPD.window(tac, 2):
        return   # an own toggle in or just before the window
    if any(_d(_p(e), _p(u)) < PH4_CLEAR_M for e in foes):
        return
    dt = w[-1][0] - w[0][0]
    path = sum(math.hypot(b[1] - a[1], b[2] - a[2]) for a, b in zip(w, w[1:]))
    net = math.hypot(w[-1][1] - w[0][1], w[-1][2] - w[0][2])
    if dt <= 0 or net < PH4_EVID_M or net < PH4_STRAIGHT * path:
        return
    try:
        lv = tac.fatigue.level(uid) if getattr(tac, "fatigue", None) is not None else None
        import twai_fatigue as FA
        if lv is not None and lv > FA.WALK_ABOVE_LEVEL:
            return   # tired units walk slower
    except Exception:  # noqa
        pass
    gv = (tac.db.get(u["type"]) or {}).get("speed_walk")
    if not gv:
        return
    if PH4C_ON and st.get("pa1_field"):   # PH4c: field battles only
        why = paced(w, float(gv))
        if why:
            _say(tac, m, ("ph4c", uid), "PH4c: %s no speed evidence while paced (%s)" % (uid, why))
            return
    v = net / dt
    k = v / float(gv)
    vd = "on" if k < PH4_ON_K else ("off" if k > PH4_OFF_K else None)
    if vd is None:
        return
    if vd == "off" and PH4B_ON and not long_off_ok(h, now, float(gv)):
        return   # PH4b: a short burst (slot catch-up, going round) is no proof; the long net speed must be fast too
    gap = _ph4d(tac, m, S, u, w, v, float(gv), vd, now) if PH4D_ON and st.get("pa1_field") else PH4_READ_GAP
    if gap is None:
        return   # PH4d: slope or ground explain the slow walk, or no height or ground known
    r = m["reads"].get(uid)
    if r is not None and r[1] == vd and gap <= now - r[0] <= PH4_READ_KEEP:
        m["reads"].pop(uid, None)
        if S.belief.get(uid) != vd or not S.sure.get(uid):
            changed = S.belief.get(uid) != vd
            PH._set(tac, S, uid, vd, None, None)
            PH._mirror(tac, S, uid, key)
            if PH4D_ON:
                m.setdefault("dfix", {})[uid] = now   # PH4d: the belief now comes from the speed evidence
            if changed:
                tac.log("PH4: %s belief corrected to %s (speed %.2f m/s, walk %.2f m/s)" % (uid, vd, v, float(gv)))
    elif r is None or r[1] != vd or now - r[0] > PH4_READ_KEEP:
        m["reads"][uid] = (now, vd)


# ---------------------------------------------------------------- timing and the PH3 latch

def wish_foes(tac, foes, st):
    """PHX1's 150 m rule sees only enemy foot (PH3: an enemy rider alone does not switch the block on)."""
    if not PH3_ON:
        return foes
    try:
        LK = _LK()
        if not LK.gate(tac, st):
            return foes
        return [e for e in foes if LK.foot(tac, e)]
    except Exception as e:  # noqa
        _err(tac, "foes", e)
        return foes


def _foot_front(tac, u, foes):
    """(enemy, distance) of the nearest not routing enemy foot in front (PH2's front test), or None."""
    LK = _LK()
    fwd, c = LK.axes(tac)[0], LK.T().CONTACT
    ff = [e for e in foes if not TRIP.rt(e, "T01-367", "twai_phaltruth._foot_front") and LK.foot(tac, e)
          and LK.dot((e["x"] - u["x"], e["z"] - u["z"]), fwd) >= -c]
    if not ff:
        return None
    e = min(ff, key=lambda e: (_d(_p(e), _p(u)), e["id"]))
    return e, _d(_p(e), _p(u))


def _dest(g, uid):
    p = next((p for p in (g or {}).get("positions") or [] if p.get("unit") == uid), None)
    if p:
        return float(p["x"]), float(p["z"])
    to = (g or {}).get("to")
    return (float(to[0]), float(to[1])) if to else None


def _pull(tac, m, u, g, foes, st):
    """Reason when the unit pulls out of a melee, else None."""
    LK = _LK()
    uid, now = u["id"], st["tick"]
    g = g or {}
    if g.get("task") == "withdraw" or LK.owner(g)[1] == "exit":
        return "%s (%s)" % (PULL, (g.get("name") or "withdraw")[:40])
    if uid in (getattr(tac, "retreating", None) or {}):
        return "%s (retreat)" % PULL
    stat = str((getattr(tac, "ex_status", None) or {}).get(uid) or "")
    dest = _dest(g, uid) if g.get("task") == "move" else None
    o = m["out"].get(uid)
    if o is not None:
        if dest is not None and _d(dest, o[1]) <= PH4_OUT_SAME_M and now - o[0] <= PH4_OUT_MAX_S and "NR1" not in stat:
            return o[2]
        m["out"].pop(uid, None)
    if dest is None:
        m["cand"].pop(uid, None)
        return None
    T = _T()
    near = [e for e in foes if _d(_p(e), _p(u)) <= T.CONTACT]
    if not near:
        m["cand"].pop(uid, None)
        return None
    e = min(near, key=lambda e: _d(_p(e), _p(u)))
    if _d(dest, _p(e)) < _d(_p(u), _p(e)) + PH4_OUT_M:
        m["cand"].pop(uid, None)
        return None
    c = m["cand"].get(uid)
    if c is None or _d(c[1], dest) > PH4_OUT_SAME_M or "NR1" in stat:
        m["cand"][uid] = (now, dest)
        return None   # seen once: the executor of this step shows whether NR1 holds it
    why = "%s of the melee with %s (disengage)" % (PULL, e["id"])
    m["out"][uid] = (now, dest, why)
    m["cand"].pop(uid, None)
    return why


def adjust(tac, S, u, g, foes, st, wish, why):
    """Hook in twai_phalanx.unit after want(): (wish, reason) with the pull-out, the PH3 latch and the attack rule."""
    try:
        return _adjust(tac, S, u, g, foes, st, wish, why)
    except Exception as e:  # noqa
        _err(tac, "adjust", e)
        return wish, why


def _adjust(tac, S, u, g, foes, st, wish, why):
    if not (PH4_ON or PH3_ON):
        return wish, why
    LK = _LK()
    if not LK.gate(tac, st) or TRIP.rt(u, "T01-368", "twai_phaltruth._adjust"):
        return wish, why
    m = _mem(tac)
    uid, now = u["id"], st["tick"]
    if uid in (getattr(tac, "pk1_free", None) or ()):
        m["latch"].pop(uid, None)
        return wish, why   # PK1 gives ground: PH1's own off
    PHC = sys.modules.get("twai_phalclose") or __import__("twai_phalclose")   # PHC1 (switch PHC.PHC1_ON)
    hc = PHC.wish(tac, u, st)   # on for its closing attack
    if hc:
        return hc
    out = None if PHC.keeps_slot(tac, u, g, st) else _pull(tac, m, u, g, foes, st)   # no pull-out from its own slot
    if out:
        if m["latch"].pop(uid, None) is not None:
            tac.log("PH3: %s latch released (%s)" % (uid, out))
        return "off", out
    flanked = wish is None and str(why).startswith("holds, flanked")
    if PH3_ON:
        import twai_pikewall as PKW
        ff = _foot_front(tac, u, foes)
        L = m["latch"].get(uid)
        if L is None and S.belief.get(uid) == "on" and ff and ff[1] <= PKW.PHX1_FORM_M:
            L = m["latch"][uid] = {"far": None}
            tac.log("PH3: %s latched on (his foot %s %d m)" % (uid, ff[0]["id"], round(ff[1])))
        if L is not None:
            if ff is None or ff[1] > PH3_OFF_M:
                if L["far"] is None:
                    L["far"] = now
                if now - L["far"] >= PH3_OFF_S:
                    m["latch"].pop(uid, None)
                    tac.log("PH3: %s latch released (his foot beyond %d m for %d s)" % (uid, PH3_OFF_M, now - L["far"]))
                    L = None
            else:
                L["far"] = None
        if L is not None:
            if wish == "on" or flanked:
                return wish, why
            return "on", "holds the phalanx near his foot (PH3 latch, %s)" % (
                ("%s %d m" % (ff[0]["id"], round(ff[1]))) if ff else "his foot not in front")
    if PH4_ON and wish != "on" and not flanked and (g or {}).get("task") == "attack" and not (g or {}).get("pursue"):
        t = (st.get("by_id") or {}).get((g or {}).get("target"))
        if (t is not None and t.get("side") == "E" and not t.get("routing") and (t.get("men") or 0) > 0
                and _d(_p(t), _p(u)) <= PH4_ATTACK_M):
            return "on", "attacks %s (PH4: on before the melee)" % t["id"]
    return wish, why
