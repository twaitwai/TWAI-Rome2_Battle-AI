"""twai_depth.py - DP1: formation depth of pikes and hoplites in field battles (owner rule karte spears.14, 22.11.).

Owner 22.11.: every own pike unit stands 5 ranks deep, every own hoplite unit (Triarii and Pedites Extraordinarii
count as hoplites, PHX1) 6 ranks deep. Sieges and street fights do not change.

How:
- Tactician side (`widths`, called right after the PA1 field flag in Tactician.step, so only in field battles): one
  width in metres per member unit, written to st["dp1_width"]. Width = ceil(men / ranks) x file spacing x
  DP1_SPACING_FACTOR.
- Executor side (`apply`, right after Executor.unit_order): the width goes into the unit's facing move or halt-as-move
  order (goto_location_angle_width in the bridge). Free-form moves, pure halts, attacks and all other units stay as
  they are. Without st["dp1_width"] (siege, streets) nothing changes.
- File spacing per man: (1) the unit json "spacing" [close horizontal, close vertical] (twai_units_build from
  unit_spacings), (2) measured: the first width and men seen for the unit, width / (men / json rank_depth) (the game
  deploys a unit at its json rank_depth), (3) none: no DP1 width, the game keeps its width (logged once).
- Hysteresis: the last DP1 width stays unless the new target differs by more than DP1_STEP_M. A unit in melee
  (twai_linekeep.melee = NR1's contact test twai_noretreat.touching) gets no new width; it keeps the last one.

Members: own foot pikes (twai_linekeep.is_pike) and hoplites (twai_pikewall.is_hoplite), the PHX1 block set.
No import of twai_tactics (it imports this module). Never raises.
"""
import math

import twai_linekeep as LK
import twai_pikewall as PKW

DP1_ON = True                # DP1 (owner 22.11.: new switches on)
DP1_PIKE_RANKS = 5           # owner 22.11.: pikes 5 ranks deep
DP1_HOPLITE_RANKS = 6        # owner 22.11.: hoplites (Triarii, Pedites Extraordinarii) 6 ranks deep
DP1_SPACING_FACTOR = 1.0     # calibration of the model width against the game (after the game test)
DP1_STEP_M = 3.0             # hysteresis: a new width only when it differs from the last by more than this
DP1_MEAS_MIN_M = 0.3         # a measured spacing outside this range is a bad sample (not a spacing value) ...
DP1_MEAS_MAX_M = 3.0         # ... and is not used


def _mem(tac, now):
    m = tac.__dict__.get("_dp1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_dp1"] = {"w": {}, "meas": {}, "seen": set(), "nosp": set(), "tick": None}
    m["tick"] = now
    return m


def _num(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def kind(tac, u):
    """"pike", "hoplite" or None (own foot units only)."""
    if not LK.foot(tac, u):
        return None
    if LK.is_pike(tac, u):
        return "pike"
    if PKW.is_hoplite(tac, u):
        return "hoplite"
    return None


def _data(tac, u):
    try:
        return tac.db.get(u["type"]) or {}
    except Exception:  # noqa
        return {}


def _measure(tac, m, u):
    """Spacing from the first width and men seen for this unit id (before any DP1 width)."""
    uid = u["id"]
    if uid in m["seen"] or uid in m["w"]:
        return
    w, men, rd = _num(u.get("width")), _num(u.get("men")), _num(_data(tac, u).get("rank_depth"))
    if w is None or men is None:
        return   # no width in the state yet: try again next tick
    m["seen"].add(uid)
    if rd is None:
        return
    sp = w / (men / rd)
    if DP1_MEAS_MIN_M <= sp <= DP1_MEAS_MAX_M:
        m["meas"][uid] = sp


def spacing(tac, u, m=None):
    """(file spacing in metres, "data" | "measured") or (None, None)."""
    sp = _data(tac, u).get("spacing")
    if isinstance(sp, (list, tuple)) and sp and _num(sp[0]):
        return float(sp[0]), "data"
    if m is not None and u["id"] in m["meas"]:
        return m["meas"][u["id"]], "measured"
    return None, None


def target(men, ranks, sp):
    return math.ceil(men / float(ranks)) * sp * DP1_SPACING_FACTOR


def _f(x):
    return "?" if x is None else ("%.1f" % x).rstrip("0").rstrip(".")


def widths(tac, st):
    """{uid: width in metres} for the own pikes and hoplites of this tick (field battles only). Never raises."""
    if not DP1_ON:
        return {}
    try:
        return _widths(tac, st)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "DP1", e)
        return {}


def _widths(tac, st):
    m = _mem(tac, st.get("tick") or 0)
    foes = tac.foes(st)
    out = {}
    for u in tac.own(st):
        k = kind(tac, u)
        if k is None:
            continue
        uid = u["id"]
        _measure(tac, m, u)
        last = m["w"].get(uid)
        if LK.melee(u, foes):
            if last is not None:
                out[uid] = last   # in melee: no new width, the last one stays (no set/unset flip)
            continue
        sp, src = spacing(tac, u, m)
        men = _num(u.get("men"))
        if sp is None or men is None:
            if uid not in m["nosp"] and uid in m["seen"]:
                m["nosp"].add(uid)
                tac.log("DP1: no spacing for %s (%s): width left to the game" % (uid, u.get("type")))
            if last is not None:
                out[uid] = last
            continue
        ranks = DP1_PIKE_RANKS if k == "pike" else DP1_HOPLITE_RANKS
        w = target(men, ranks, sp)
        if last is not None and abs(w - last) <= DP1_STEP_M:
            w = last
        else:
            tac.log("DP1: %s %s %d ranks: %d men, spacing %.2f m (%s), width %s -> %s m" % (
                uid, k, ranks, int(men), sp, src, _f(last if last is not None else _num(u.get("width"))), _f(w)))
            m["w"][uid] = w
        out[uid] = w
    return out


def apply(u, o, st):
    """Executor: the DP1 width in the unit's facing move or halt-as-move order; every other order unchanged."""
    try:
        w = (st.get("dp1_width") or {}).get(u["id"])
        if w is None or not o:
            return o
        if o[0] == "move" and len(o) in (5, 6) and o[4] is not None:
            return tuple(o[:5]) + (w,)   # also the PA1 detour move (5-tuple without width)
        if o[0] == "halt" and len(o) in (4, 5) and o[3] is not None:
            return tuple(o[:4]) + (w,)
    except Exception:  # noqa
        pass
    return o
