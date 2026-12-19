"""twai_disengage.py - DG1: withdraw from a melee until the unit is really free.

Rome 2 stops a unit as soon as a part of it is attacked in melee, so the march order of a unit that leaves a melee
must be repeated. The old rule (twai_general2.Commander.disengage) repeated only while the unit centroid moved under
2.5 m and an enemy centroid was within 25 m. Game test 17.11. (session 20261117_210518, 21:15:13 to 21:15:48): the
general A1.1 pulled out of the rear of the pikes E1.2, got one repeat, most riders came out, the centroid moved, the
repeats stopped and a few riders stayed trapped and died. Owner: two or three more repeats would have got them out.

DG1 keeps a withdraw record per own unit from the moment a move order leads it out of melee contact and repeats the
same order every 2 s until the withdraw is finished (at least 3 repeats, no men lost in the last 4 s, at least 35 m
plus half the unit widths from every contact enemy) or aborted (another order, routed or dead, 30 s cap, at the wall,
at its move target). Same rule for every unit kind (infantry, cavalry, general). Fix 19.11. (DG1_REAL, field only): a
record starts only after real melee, men lost in the last 10 s or an enemy centroid within 25 m; sieges keep the start.

The module gets the commander (com: ex, tac, log, _dis_t, _dis_prev) and the order formatter as arguments, so it
imports nothing of the TWAI code at load time (GE1: twai_genescape lazily). It never raises: on an error it logs once
and returns None, the caller then runs the old rule.
"""
import math
import sys
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

DG1_ON = True          # switch; False = the old disengage rule of twai_general2 unchanged

REPEAT_S = 2           # seconds between two repeats of the same move order
CONTACT_M = 25.0       # contact: enemy centroid within this plus half the two unit widths when the withdraw starts
FREE_M = 35.0          # free: at least this plus half the two unit widths from every contact enemy
LOSS_S = 4             # free only when the unit lost no men in this many seconds
MIN_REPEATS = 3        # free only after this many repeats (a repeat of a move the unit follows costs nothing)
CAP_S = 30             # a withdraw ends after this many seconds
FAR_M = 20.0           # old rule: only orders that lead more than this far away are repeated
STUCK_M = 2.5          # old stuck rule: centroid moved less than this since the last tick
FRESH_S = 2            # a move order sent within this many seconds counts as just started
SAME_M = 10.0          # a move target shifted by less than this is the same withdraw (executor re-aim)
AWAY_M = 5.0           # a fresh move is a withdraw only when its target is this much farther from the nearest
                       # contact enemy than the unit is now (approach moves such as hammer runs start no record)
LOG_EVERY = 5          # log the first repeat and every 5th
DG1_REAL = True        # fix 19.11. (field only): a new withdraw needs real melee, men lost in START_LOSS_S or an enemy
                       # centroid within CONTACT_M (game test 20261119_113034: 21 of 25 repeats were new moves, detours
                       # and re-aims 31 to 57 m from the enemy without losses); False = the start of 17.11.
START_LOSS_S = 10      # ... men lost within this many seconds (as NR1's melee rule); the free test keeps LOSS_S


from twai_unitq import dist_pt as _dist


from twai_unitq import half_widths as _half


def _state(com):
    s = getattr(com, "_dg1", None)
    if s is None:
        s = {"rec": {}, "men": {}, "closed": {}}
        setattr(com, "_dg1", s)
    return s


def _log(com, text):
    f = getattr(com, "log", None)
    if f is not None:
        try:
            f(text)
        except Exception:  # noqa
            pass


def _same(a, b):
    """Same withdraw order: both moves and the target shifted by less than SAME_M."""
    if not a or not b or a[0] != "move" or b[0] != "move":
        return False
    try:
        return _dist((a[1], a[2]), (b[1], b[2])) < SAME_M
    except (TypeError, IndexError):
        return False


def _track_men(s, st, now):
    """Men history of the own units for the last LOSS_S (fix 19.11.: and START_LOSS_S) seconds."""
    hist = s["men"]
    seen = set()
    keep = max(LOSS_S, START_LOSS_S)
    for u in st.get("units") or []:
        if u.get("side") != "A":
            continue
        uid = u.get("id")
        seen.add(uid)
        h = [(t, m) for t, m in hist.get(uid, []) if now - keep <= t < now]
        h.append((now, u.get("men") or 0))
        hist[uid] = h
    for uid in [k for k in hist if k not in seen]:
        hist.pop(uid, None)


def lost(s, uid, now, men, span=LOSS_S):
    """Men the unit lost in the last span seconds (default LOSS_S; 0 without history)."""
    h = [m for t, m in s["men"].get(uid, []) if t >= now - span]
    return max(0, max(h) - men) if h else 0


def _field(com):
    """Fix 19.11.: True in a field battle. A siege (attack or defence) or an error keeps the start of 17.11."""
    try:
        tac = com.tac
        return not (tac.siege_def() or tac.siege_att())
    except Exception:  # noqa
        return False


def contact(u, foes):
    """Enemy ids in melee contact with u (centroid within CONTACT_M plus half widths), nearest first."""
    p = (u["x"], u["z"])
    near = []
    for e in foes:
        d = _dist(p, (e["x"], e["z"]))
        if d <= CONTACT_M + _half(u, e):
            near.append((d, e["id"]))
    return [i for _d, i in sorted(near)]


def gap(u, rec, by):
    """(smallest margin to the free distance over the living contact enemies, nearest id, its distance).
    Margin >= 0 means far enough from all. No living contact enemy: (inf, None, None)."""
    p = (u["x"], u["z"])
    best, near, nd = float("inf"), None, None
    for eid in rec["foes"]:
        e = by.get(eid)
        if not e or (e.get("men") or 0) <= 0 or e.get("routing"):
            continue
        d = _dist(p, (e["x"], e["z"]))
        best = min(best, d - FREE_M - _half(u, e))
        if nd is None or d < nd:
            near, nd = eid, d
    return best, near, nd


def _end(com, s, uid, why, now):
    rec = s["rec"].pop(uid, None)
    if rec and rec["n"] > 0:
        if why == "free":
            _log(com, "DG1: %s free after %d s, %d repeats" % (uid, now - rec["start"], rec["n"]))
        else:
            _log(com, "DG1: %s withdraw ended: %s" % (uid, why))


def _sv1(com, uid):
    """SV1 (owner 19.11.): True while twai_skirmevade owns the evade move of uid (module not loaded: False)."""
    try:
        SV = sys.modules.get("twai_skirmevade")
        return bool(SV is not None and SV.evading(com.tac, uid))
    except Exception:  # noqa
        return False


def _wall(com, u):
    """Z13z3: the existing siege wall skip (on or at the wall the unit fights where it is)."""
    try:
        return bool(com.tac.siege_wall_close(u))
    except Exception:  # noqa
        return False


def _ge1_keep(com, u, men_lost, foes):
    """GE1 (owner 18.11., twai_genescape.dg1_keep): the general's withdraw goes on at its target while he loses men."""
    try:
        import twai_genescape as GE   # lazy: this module imports nothing from TWAI at load time
        return GE.dg1_keep(com, u, men_lost, foes)
    except Exception:  # noqa
        return False


def _vr(com, st, uid):
    """VRIDER (switch twai_vrider.VRIDER_DG1_ON): the rider keeps a committed charge this tick (lazy, never raises)."""
    try:
        VR = sys.modules.get("twai_vrider") or __import__("twai_vrider")
        return bool(VR.VRIDER_DG1_ON and VR.holds(com.tac, st, uid))
    except Exception:  # noqa
        return False


def _V5():
    return sys.modules.get("twai_vil5") or __import__("twai_vil5")   # VIL5, lazy (no load-time import)


def _GH6():
    return sys.modules.get("twai_guardhold") or __import__("twai_guardhold")   # GE6, lazy (no load-time import)


def _run(com, st, lines, fmt):
    s = _state(com)
    now = st["tick"]
    units = st["units"]
    by = st.get("by_id") or {u["id"]: u for u in units}
    sent = {l.split(",")[0][2:] for l in lines}
    foes = [u for u in VI.units(getattr(com, "tac", None), st) if u["side"] == "E" and u["men"] > 0 and not u["routing"]]
    prev = getattr(com, "_dis_prev", None) or {}
    ex_sent = getattr(com.ex, "sent", None) or {}
    dis_t = getattr(com, "_dis_t", None)
    _track_men(s, st, now)
    import twai_disengage2 as D2   # DG1b (switch D2.DG1B_ON): every leave from a melee repeated, re-aims continue
    out, cur = [], {}
    for u in units:
        if u["side"] != "A":
            continue
        uid = u["id"]
        if u["routing"] or u["men"] <= 0:
            _end(com, s, uid, "routed" if u["routing"] else "dead", now)
            s["closed"].pop(uid, None)
            continue
        if _sv1(com, uid):   # SV1 (twai_skirmevade): the rider's own evade move, no DG1 repeat of any order
            _end(com, s, uid, "SV1 evade", now)
            s["closed"].pop(uid, None)
            continue
        if _GH6().held(getattr(com, "tac", None), uid, now):   # GE6: a guard held in melee at the general stays
            _end(com, s, uid, "GE6 guard holds", now)
            continue
        if _vr(com, st, uid):   # VRIDER: a committed village charge is no withdraw (a lost man is no emergency)
            _end(com, s, uid, "VRIDER committed charge", now)
            continue
        o = com.ex.last.get(uid)
        if not o or (o[0] != "move" and not D2.kind(o)):   # DG1b: a halt, zone or defend with a place too
            _end(com, s, uid, "new order", now)
            s["closed"].pop(uid, None)
            continue
        if _wall(com, u):
            _end(com, s, uid, "at the wall", now)
            continue
        p = (u["x"], u["z"])
        cur[uid] = p
        far = _dist((o[1], o[2]), p)
        rec = s["rec"].get(uid)
        if rec is not None and not _same(rec["order"], o) and not D2.cont(rec, u, o, by):   # DG1b: re-aimed
            _end(com, s, uid, "new order", now)
            rec = None
        if s["closed"].get(uid) is not None and not _same(s["closed"][uid], o) \
                and not D2.cont(s.get("d2last", {}).get(uid), u, o, by, False):   # DG1b: a re-aim stays capped
            s["closed"].pop(uid, None)
        men_lost = lost(s, uid, now, u["men"])
        if rec is None and _V5().approach(com, uid):
            continue   # VIL5: the executor's move of an attack (flank point, PA1 way to an enemy) is no withdraw
        if rec is None:
            rec = D2.start(com, s, u, o, far, foes, now, sent)   # DG1b: a short leave or a halt/zone/defend
        if rec is None:
            if far <= FAR_M or o[0] != "move" or uid in s["closed"]:
                continue
            ids = contact(u, foes)
            if not ids:
                continue
            fresh = uid in sent or ex_sent.get(uid, -99) >= now - SPD.window(getattr(com, "tac", None), FRESH_S, now)
            q = prev.get(uid)
            stuck = q is not None and _dist(q, p) < STUCK_M * SPD.dt(getattr(com, "tac", None), now)   # SPD1
            e0 = by.get(ids[0]) or {}
            ep = (e0.get("x", p[0]), e0.get("z", p[1]))
            away = _dist((o[1], o[2]), ep) > _dist(p, ep) + AWAY_M
            if not (stuck or ((fresh or men_lost > 0) and away)):
                continue   # an approach move (target not away from the nearest contact enemy) is no withdraw
            if DG1_REAL and lost(s, uid, now, u["men"], START_LOSS_S) <= 0 and _dist(p, ep) > CONTACT_M \
                    and _field(com):
                continue   # fix 19.11. (field): no losses, nearest enemy beyond 25 m: a new move or detour, no melee
            rec = {"start": now, "men0": u["men"], "foes": ids, "n": 0, "order": o,
                   "t": now if uid in sent else -99}
            s["rec"][uid] = rec
        rec["order"] = o
        if not D2.keep(s, uid, rec, u, by) and far <= FAR_M and not _ge1_keep(com, u, men_lost, foes):   # GE1: the general losing men repeats
            _end(com, s, uid, "at its target", now)
            continue
        margin, near, nd = gap(u, rec, by)
        if now - rec["start"] >= CAP_S and not _V5().goes_on(com, uid, men_lost, margin, now, nd):   # VIL5: re-check
            o2 = _V5().reaim(com, st, u, rec, now) if men_lost > 0 and margin < 0 and rec.get("re", 0) < 3 else None
            if o2 is not None:   # VIL5: no way out on this line: a new escape along the street net, a new record
                com.ex.last[uid] = o2
                rec.update(order=o2, start=now, t=now, re=rec.get("re", 0) + 1)
                out.append(fmt(uid, o2))
                continue
            _end(com, s, uid, "%d s cap" % CAP_S, now)
            s["closed"][uid] = o
            continue
        if rec["n"] >= MIN_REPEATS and men_lost == 0 and margin >= 0:
            _end(com, s, uid, "free", now)
            continue
        if uid in sent:
            rec["t"] = now   # the order itself went out this tick: next repeat 2 s later
            continue
        if now - rec["t"] < REPEAT_S:
            continue
        out.append(fmt(uid, o))
        rec["t"] = now
        rec["n"] += 1
        D2.note(com, s, uid, rec, o, far, now)   # DG1b log
        if dis_t is not None:
            dis_t[uid] = now
        if rec["n"] == 1 or rec["n"] % LOG_EVERY == 0:
            where = ("%.0f m from %s" % (nd, near)) if near else "no contact enemy left"
            _log(com, "DG1: %s withdraw from %s: repeat %d (lost %d men in %d s, %s)"
                 % (uid, rec["foes"][0], rec["n"], men_lost, LOSS_S, where))
    setattr(com, "_dis_prev", cur)
    publish(com, s, now)   # PT1b: the forecast in the tactician sees who withdraws
    return out


def publish(com, s, now):
    """PT1b: the units with a withdraw record this tick, on the tactician (read by withdrawing). Never raises."""
    tac = getattr(com, "tac", None)
    if tac is not None:
        tac.__dict__["_dg1_pub"] = (now, set(s.get("rec") or ()))


def withdrawing(tac, now, age=3):
    """PT1b: ids with a DG1 withdraw record published at most age seconds ago (empty when none)."""
    p = tac.__dict__.get("_dg1_pub")
    return set(p[1]) if p and 0 <= now - p[0] <= age else set()


def repeat(com, st, lines, fmt):
    """Repeat lines for withdrawing units this tick, or None on an error (the caller then uses the old rule)."""
    try:
        return _run(com, st, lines, fmt)
    except Exception as e:  # noqa
        if not getattr(com, "_dg1_err", False):
            setattr(com, "_dg1_err", True)
            _log(com, "DG1: error %s: %s, old disengage rule used" % (type(e).__name__, e))
        return None
