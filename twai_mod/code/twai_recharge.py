# -*- coding: utf-8 -*-
"""twai_recharge.py - RCH1 (owner 18.12.): a rider that pulled out of a melee waits for the charge bonus to recharge
before it is sent in again.

Finding (owner 18.12.): Attila riders charged again before the charge bonus was back. The game's recharge time is the
_kv_rules value charge_cool_down_time (Attila 30 s; Rome II vanilla 10 s, DeI 7 s) and it runs from the moment the rider
is out of the melee. The old rules sent a rider in again after the out point was reached or after 15 s outside at the
latest, which in Attila gave about half the bonus.

Rule: in Attila (twai_game.CHARGE_RECHARGE_S set) a rider that left a melee gets no new charge order before
CHARGE_RECHARGE_S seconds after it left. Reaching the out point early only means it waits there (the out move stays).
Rome II has no twai_game.py and no such constant: ready() is always True there, so nothing changes.

Only the "charge again" decision waits. Safety moves (escape from enemy cavalry, spears, rout, ammunition, disengage),
Claude and owner directives and the first charge of a rider that never was in a melee (no "left" time) come first and
are not held. A rider that is touching an enemy again is in a new melee: the callers do not hold it.

This module is the one shared clock. The "left" time of a rider is kept by the module that pulled it out (the F5 out
record, the executor's cycle, the street cavalry record, GEN3), the decision "may it charge again" is ready(left, now).
Hooks (each one small, behind RCH1_ON through ready()): twai_exec.Executor.cycle_order (CYCLE_OUT_MAX),
twai_cavcycle._cav (F5_OUT_MAX_S; also the outs of CX1, SR1, GN1 and SP2, which F5 leads), twai_streetcav._rider
(SC_OUT_MAX_S), twai_genrear (GEN3_REST_S). Log prefix "RCH1:". The executor has no log: queue() / drain() hand its
line to the Commander. Never raises (the callers get "ready" on an error: the old rule).
Not touched: twai_strength.CHARGE_TIME, the melee times (CYCLE_MELEE, SC_MELEE_S, SP2_CONTACT_S).
"""
try:
    import twai_game as _GAME   # Attila only; Rome II has no twai_game.py
except Exception:  # noqa: BLE001
    _GAME = None

RCH1_ON = True


def seconds():
    """The recharge time in game seconds, or None when the game defines none (Rome II: old behaviour)."""
    try:
        v = getattr(_GAME, "CHARGE_RECHARGE_S", None)
        return float(v) if v is not None and float(v) > 0 else None
    except Exception:  # noqa: BLE001
        return None


def active():
    return bool(RCH1_ON) and seconds() is not None


def ready(left, now):
    """True when a rider that left its melee at tick `left` may be sent in again at `now`. No left time (the rider never
    was in a melee), the switch off, no game constant, a clock that went back or an error: True."""
    try:
        s = seconds() if RCH1_ON else None
        if s is None or left is None or now < left:
            return True
        return now - left >= s
    except Exception:  # noqa: BLE001
        return True


def wait_left(left, now):
    """Seconds still to wait (0 when ready)."""
    try:
        s = seconds()
        return 0 if ready(left, now) or s is None else max(0, int(round(left + s - now)))
    except Exception:  # noqa: BLE001
        return 0


def line(uid, left, now, where=""):
    """The one RCH1 log line of a held charge."""
    return "RCH1: %s holds back the next charge%s: out of the melee for %d s, the charge bonus needs %d s (%d s left)" % (
        uid, (" " + where) if where else "", max(0, now - left), seconds() or 0, wait_left(left, now))


def queue(owner, uid, left, now, where=""):
    """For code without a log (the executor): put the line once per (uid, left) on owner.__dict__["_rch1q"]."""
    try:
        q = owner.__dict__.setdefault("_rch1q", {"said": set(), "lines": []})
        key = (uid, left)
        if key not in q["said"]:
            q["said"].add(key)
            q["lines"].append(line(uid, left, now, where))
    except Exception:  # noqa: BLE001
        pass


def drain(owner):
    """The queued lines of owner (the Commander logs them); empty after the call."""
    try:
        q = owner.__dict__.get("_rch1q")
        if not q or not q["lines"]:
            return []
        out, q["lines"] = q["lines"], []
        return out
    except Exception:  # noqa: BLE001
        return []
