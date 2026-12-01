"""twai_disengage2.py - DG1b: the DG1 withdraw repeat (twai_disengage.py) for every leave from a melee.

Owner rule 23.11.: "Move orders, even if the spot is the same, are repeated every 2 seconds when a unit wants to pull
out of a melee, until it is out." Game test 20261123_014110 (inv_foot point 5): DG1 repeated only moves of more than
FAR_M 20 m, stopped 20 m before the target, never repeated halts, zones or defends, and ended a record on every re-aim
of more than SAME_M 10 m (40 of 41 records ended "new order", 11 right after the first repeat).

DG1b (switch DG1B_ON; False = DG1 exactly as before), called from twai_disengage._run at five places:
 1. kind():  a halt, zone or defend with a place counts as a leave order too (a pure halt has no place: never).
 2. start(): a fresh leave of FAR_M or less, or a fresh halt/zone/defend, started in melee by NR1's measure
    (twai_noretreat.touching and fighting: enemy within T.CONTACT on the same level, and an enemy within NR_CLOSE_M
    or own losses in NR_LOSS_S), target away from the nearest contact enemy, opens a DG1 record.
 3. cont():  a new order that still leads away from the same contact enemies (within CONT_DEG of the leave direction
    stored at the record start) continues the record instead of ending it.
 4. keep():  no "at its target" end: the last 20 m are repeated too (the free, cap, new order and routing ends stay).
 5. note():  log "DG1b: <unit> leave repeated (<kind>, <d> m)" at most once per LOG_S per unit.
No arbiter claim: TP1, BK1 (twai_cavbreak) and RP1 (twai_meleerepeat) stay above DG1; their attack ends the record.
"""
import math
import sys

DG1B_ON = True         # switch; False = DG1 (twai_disengage) exactly as before

LEAVE_KINDS = ("halt", "zone", "defend")   # order kinds with a place that may lead out of a melee (move: DG1 itself)
MIN_LEAVE_M = 2.0      # guessed: a target closer than this to the unit is no leave (a halt at the own spot)
AWAY_SHARE = 0.5       # guessed: a short leave must gain min(DG1 AWAY_M, this share of its length) from the enemy
CONT_DEG = 45.0        # guessed: a new order within this angle of the start leave direction continues the record
LOG_S = 10             # one DG1b log line per unit at most every this many seconds


def _DG():
    return sys.modules.get("twai_disengage") or __import__("twai_disengage")


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _place(o):
    """(x, z) of an order with a place, else None."""
    try:
        if o and len(o) > 2 and o[1] is not None and o[2] is not None:
            return float(o[1]), float(o[2])
    except (TypeError, ValueError):
        pass
    return None


def kind(o):
    """DG1b: True for a halt, zone or defend with a place (switch off: always False, DG1 handles moves only)."""
    return bool(DG1B_ON and o and o[0] in LEAVE_KINDS and _place(o) is not None)


def _leave(o):
    return bool(o and (o[0] == "move" or o[0] in LEAVE_KINDS) and _place(o) is not None)


def _away(tgt, p, ep, length):
    """The target is farther from the enemy point ep than the unit by more than min(AWAY_M, AWAY_SHARE x length)."""
    return _d(tgt, ep) > _d(p, ep) + min(_DG().AWAY_M, AWAY_SHARE * length)


def _unit_dir(a, b):
    n = _d(a, b)
    return None if n < 1e-6 else ((b[0] - a[0]) / n, (b[1] - a[1]) / n)


def _in_melee(com, s, u, foes, now):
    """NR1's melee measure: (enemies touching u on the same level, nearest first) when fighting, else []."""
    try:
        NR = sys.modules.get("twai_noretreat") or __import__("twai_noretreat")
        near = NR.touching(u, foes)
        if not near:
            return []
        p = (u["x"], u["z"])
        close = any(_d(p, (e["x"], e["z"])) <= NR.NR_CLOSE_M for e in near)
        if not close and _DG().lost(s, u["id"], now, u["men"], NR.NR_LOSS_S) <= 0:
            return []
        return sorted(near, key=lambda e: _d(p, (e["x"], e["z"])))
    except Exception:  # noqa
        return []


def start(com, s, u, o, far, foes, now, sent):
    """DG1b start: a new record (stored in s["rec"]) for a short leave or a halt/zone/defend in melee, else None."""
    if not DG1B_ON or u["id"] in s["closed"] or far < MIN_LEAVE_M:
        return None
    DG = _DG()
    if not ((o[0] == "move" and far <= DG.FAR_M) or kind(o)):
        return None   # a long move: DG1's own start
    uid = u["id"]
    tac = getattr(com, "tac", None)
    ex_sent = getattr(com.ex, "sent", None) or {}
    try:
        win = DG.SPD.window(tac, DG.FRESH_S, now)
    except Exception:  # noqa
        win = DG.FRESH_S
    if not (uid in sent or ex_sent.get(uid, -99) >= now - win):
        return None   # an old order (e.g. a unit holding at its spot is attacked): no leave
    near = _in_melee(com, s, u, foes, now)
    if not near:
        return None
    p, tgt = (u["x"], u["z"]), _place(o)
    ep = (near[0]["x"], near[0]["z"])
    if not _away(tgt, p, ep, far):
        return None   # an approach or a sideways nudge
    ids = DG.contact(u, foes) or [e["id"] for e in near]
    rec = {"start": now, "men0": u["men"], "foes": ids, "n": 0, "order": o, "t": now if uid in sent else -99,
           "dg1b": "short move" if o[0] == "move" else o[0], "dir": _unit_dir(p, tgt)}
    s["rec"][uid] = rec
    return rec


def _start_dir(rec, u, by):
    """Leave direction of the record: stored at its start, else from the nearest living contact enemy to the unit."""
    if rec.get("dir"):
        return rec["dir"]
    p = (u["x"], u["z"])
    _m, near, _nd = _DG().gap(u, rec, by)
    e = by.get(near) if near else None
    return _unit_dir((e["x"], e["z"]), p) if e else None


def cont(rec, u, o, by, mark=True):
    """DG1b: True when o continues the leave of rec: the same order, or a leave of at least MIN_LEAVE_M within CONT_DEG
    of the start direction whose target is away from the nearest living contact enemy (switch off: False)."""
    if not DG1B_ON or not rec or not _leave(o):
        return False
    old, tgt = rec.get("order"), _place(o)
    if old and old[0] == o[0] and _place(old) is not None and _d(_place(old), tgt) < _DG().SAME_M:
        return True
    p = (u["x"], u["z"])
    length = _d(p, tgt)
    nd, sd = _unit_dir(p, tgt), _start_dir(rec, u, by)
    if length < MIN_LEAVE_M or nd is None or sd is None:
        return False
    cosv = max(-1.0, min(1.0, nd[0] * sd[0] + nd[1] * sd[1]))
    if math.degrees(math.acos(cosv)) > CONT_DEG:
        return False
    _m, near, _nd = _DG().gap(u, rec, by)
    e = by.get(near) if near else None
    if e and not _away(tgt, p, (e["x"], e["z"]), length):
        return False
    if mark:
        rec["dg1b"] = "re-aimed " + o[0]
    return True


def keep(s, uid, rec, u, by):
    """DG1b: True = no "at its target" end (the last metres are repeated too). Stores the start direction and the
    record for the closed check (switch off: False)."""
    if not DG1B_ON:
        return False
    if "dir" not in rec:
        tgt = _place(rec.get("order"))
        rec["dir"] = _unit_dir((u["x"], u["z"]), tgt) if tgt else None
        if rec["dir"] is None or _d((u["x"], u["z"]), tgt) < 1.0:
            rec["dir"] = _start_dir(dict(rec, dir=None), u, by)
    s.setdefault("d2last", {})[uid] = rec
    return True


def note(com, s, uid, rec, o, far, now):
    """DG1b log line for a repeat DG1 alone would not send, at most once per LOG_S per unit."""
    if not DG1B_ON:
        return
    k = rec.get("dg1b") or (("last %.0f m" % _DG().FAR_M) if far <= _DG().FAR_M else None)
    if not k:
        return
    last = s.setdefault("d2log", {})
    if now - last.get(uid, -999) < LOG_S:
        return
    last[uid] = now
    _DG()._log(com, "DG1b: %s leave repeated (%s, %.0f m)" % (uid, k, far))
