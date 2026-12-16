"""twai_spearring.py - SR1 (owner 23.11., game test G-FX23 session 20261122_231325 battle 1): riders keep away from
enemy spears.

Why: CS1 sent A1.5 (ammunition 0) and the wavering A1.4 (36/90 men) to hunt the enemy general E1.1 right after
Claude's "pull back to recover" directive ran out; the hunt paths ran round the spears E1.2 and E1.3. E1.1 caught A1.5
at (-204, -62) with E1.3 30 to 40 m away; F5 "no back turned" held both riders in the melee (GL258, GL281), they left
only after SP2's 5 s of spear contact (GL272, GL297) and both broke (GL307, GL309). Owner: "his general caught ours
near his spears until the spears joined"; riders keep away from enemy spears.

Rules (a free spear = an enemy spear, pike or hoplite foot unit that no own foot, artillery or elephant unit binds:
own riders beside it do not pin it):
1. Ring: no CS1 hunt target within SR1_RING_M of a free spear (twai_cavsweep._covered), and no hunt path that passes
   within SR1_PATH_M of a free spear on the way (path_spear, a corridor check on the straight line rider -> target;
   a spear the rider already rides away from does not block). CS1 ahead points keep SR1_AHEAD_FOOT_M from enemy foot.
2. Hunters (hunter_ok): no rider that is wavering (H1 level SR1_WAVER_LEVEL or more), has under SR1_MEN_MIN of its
   men, is missile cavalry with ammunition 0, or is under the recover lock: a Claude pull-back directive (a move away
   from the nearest enemy, or a withdraw) keeps the rider out of CS1 while it runs and SR1_LOCK_S after it ends.
3. Break off (f5_out, hook in twai_cavcycle before F5's "no back turned"): a rider in melee whose nearest free spear
   (not in contact yet) within SR1_BREAK_M closes in with contact in SR1_ETA_S or less runs SR1_OUT_M away from the
   spear and its melee at once (F5 out record, why "spears": no counter-charge, GN1 rule e).
4. Contact (sp2_now, hook in twai_cavspear.spear_out): a rider in contact with a free spear that it does not touch
   from the rear leaves at once instead of after SP2's 5 s. Rear charges and spears pinned by own foot keep SP2's 5 s.
Never raises: on an error the old behaviour stays ("SR1 error: ..." once). No import of twai_tactics at load time.
Switch SR1_ON. State tac._sr1.
"""
from twai_unitq import log as _ulog   # P2b T17 M1
import math
import sys

import twai_linekeep as LK

SR1_ON = True              # owner 23.11.: new switches on; False = CS1, F5 and SP2 exactly as before
SR1_WAIT_ON = True         # fix 16.12.: the wait point of a hammer rider lies at own foot and outside the ring of free spears
SR1_RING_M = 80.0          # owner brief: no rider hunt target this close to a free enemy spear, pike or hoplite unit
SR1_PATH_M = 50.0          # owner brief: a hunt path passes no free spear closer than this (corridor half width)
SR1_AHEAD_FOOT_M = 100.0   # owner brief: a CS1 ahead point keeps at least this far from enemy foot
SR1_BREAK_M = 60.0         # owner brief: a free spear this close that closes in ...
SR1_ETA_S = 12.0           # ... with contact in this many seconds or less: the rider breaks off at once
SR1_MEN_MIN = 0.5          # owner brief: a rider under this share of its men is no hunter
SR1_WAVER_LEVEL = 4        # owner brief: H1 combat state 4 "wavering" (twai_combatstate.LABELS) or worse: no hunter
SR1_LOCK_S = 60            # owner brief: a Claude pull-back directive keeps the rider out of CS1 this long after it ends
SR1_OUT_M = 100.0          # guessed: the break off runs this far (out of the 80 m ring of a spear within 60 m soon)
SR1_PIN_M = 35.0           # as twai_flankrule.FL1_BOUND_M / SP2_MELEE_M: own foot this close binds the spear
SR1_MIN_V = 0.5            # guessed: closing slower than this (m/s) is no closing
SR1_HIST_MIN_S = 2         # guessed: the closing speed is measured over at least this many s of position history ...
SR1_HIST_MAX_S = 10        # ... and at most this many
SR1_BACK_M = 20.0          # guessed: a Claude move ending this much farther from the nearest enemy is a pull back
SR1_REAR_DEG = 110.0       # as twai_cavspear.SP2_REAR_DEG: a rider this far off the spear front touches its rear
PULL_ACTIONS = ("withdraw", "retreat")


from twai_unitq import mod_get as _mod


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


def _seg_k(p, a, b):
    """(distance from p to the segment a-b, position k 0..1 of the nearest point)."""
    vx, vz = b[0] - a[0], b[1] - a[1]
    n = vx * vx + vz * vz
    k = 0.0 if n < 1e-9 else max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vz) / n))
    return _d(p, (a[0] + k * vx, a[1] + k * vz)), k


def _mem(tac, now=None):
    m = tac.__dict__.get("_sr1")
    if m is None or (now is not None and m.get("tick") is not None and now < m["tick"]):
        m = tac.__dict__["_sr1"] = {"rec": {}, "dir": {}, "said": set(), "tick": None, "err": False}
    if now is not None:
        m["tick"] = now
    return m


def _err(tac, e):
    m = _mem(tac)
    if not m.get("err"):
        m["err"] = True
        LK.err(tac, "SR1", e)


def _say(tac, key, text):
    m = _mem(tac)
    if key in m["said"]:
        return
    m["said"].add(key)
    _ulog(tac, text)   # P2b T17 M1


def _rider(tac, u):
    try:
        return bool(LK.is_cav_u(tac, u)) and tac.db.role_of(u) != "elephant"
    except Exception:  # noqa
        return u.get("kind") == "cav"


from twai_unitq import alt_ok as _alt_ok


# ---------------------------------------------------------------- free spears
def pinned(tac, st, s):
    """The enemy spear unit s is bound by own foot, artillery or an elephant (SR1_PIN_M, or PK2's pin by one)."""
    try:
        by = st.get("by_id") or {}
        pin = (st.get("pk1_pinned") or {}).get(s["id"])
        if pin is not None and pin in by and not _rider(tac, by[pin]):
            return True
        for a in st.get("units") or ():
            if a.get("side") != "A" or a.get("kind") == "ship" or (a.get("men") or 0) <= 0 or a.get("routing"):
                continue
            if not _rider(tac, a) and _d(_p(a), _p(s)) < SR1_PIN_M and _alt_ok(a, s):
                return True
    except Exception:  # noqa
        pass
    return False


def free_spears(tac, st):
    """Enemy spear, pike and hoplite foot units, alive, not routing, visible, not bound by own foot."""
    out = []
    for s in st.get("units") or ():
        if s.get("side") != "E" or s.get("kind") == "ship" or (s.get("men") or 0) <= 0 or s.get("routing") \
                or s.get("visible") is False:
            continue
        if LK.foot(tac, s) and LK.spear_type(tac, s) and not pinned(tac, st, s):
            out.append(s)
    return out


def ring(tac, st, p, extra=0.0, spears=None):
    """The nearest free spear within SR1_RING_M + extra of point p, or None."""
    sp = [s for s in (free_spears(tac, st) if spears is None else spears) if _d(_p(s), p) <= SR1_RING_M + extra]
    return min(sp, key=lambda s: (_d(_p(s), p), s["id"])) if sp else None


def wait_mates(tac, uid, own):
    """SR1 fix 16.12.: the units a hammer rider without a target may wait at when no spear and no line 1 is left: own foot, not
    another rider (who rides about, kf1_replay: past the enemy spears). Switch off or an error: own."""
    try:
        return [a for a in own if a["id"] != uid and not tac.is_cav_unit(a)] if SR1_WAIT_ON else own
    except Exception:  # noqa
        return own


def off_ring(tac, st, u, p):
    """SR1 fix 16.12. (kf1_replay R6): the wait point p of rider u, pushed out of the SR1_RING_M ring of free spears, away from the
    nearest one (three pushes at most; still inside: the rider stays where it is when that is farther off, else p). Never raises."""
    if not (SR1_ON and SR1_WAIT_ON):
        return p
    try:
        sp, q = free_spears(tac, st), (float(p[0]), float(p[1]))
        if ring(tac, st, q, 0.0, sp) is None:
            return p
        for _ in range(3):
            s = ring(tac, st, q, 0.0, sp)
            if s is None:
                break
            d = _d(_p(s), q)
            v = ((q[0] - s["x"]) / d, (q[1] - s["z"]) / d) if d > 1.0 else ((u["x"] - s["x"]), (u["z"] - s["z"]))
            n = math.hypot(*v) or 1.0
            q = (s["x"] + v[0] / n * (SR1_RING_M + 5.0), s["z"] + v[1] / n * (SR1_RING_M + 5.0))
        if ring(tac, st, q, 0.0, sp) is not None and ring(tac, st, _p(u), 0.0, sp) is None:
            q = _p(u)
        return q
    except Exception:  # noqa
        return p


def path_spear(tac, st, a, b, spears=None):
    """The first free spear within SR1_PATH_M of the straight path a -> b that the path comes nearer to (a spear the
    rider rides away from does not block), or None."""
    best = None
    for s in (free_spears(tac, st) if spears is None else spears):
        dd, k = _seg_k(_p(s), a, b)
        if dd < SR1_PATH_M and k > 1e-6 and dd < _d(_p(s), a) - 1e-6:
            if best is None or k < best[0]:
                best = (k, s)
    return best[1] if best else None


def foot_gap(base):
    """CS1 ahead point: the gap to enemy foot (SR1_AHEAD_FOOT_M under SR1, else base)."""
    return max(base, SR1_AHEAD_FOOT_M) if SR1_ON else base


# ---------------------------------------------------------------- hunters
def _pullback(tac, st, u, d):
    a = str((d or {}).get("action") or "")
    if a in PULL_ACTIONS:
        return True
    if a != "move" or d.get("x") is None or d.get("z") is None:
        return False
    foes = [e for e in st.get("units") or () if e.get("side") == "E" and e.get("kind") != "ship"
            and (e.get("men") or 0) > 0 and not e.get("routing") and e.get("visible") is not False]
    if not foes:
        return False
    here, to = _p(u), (float(d["x"]), float(d["z"]))
    e = min(foes, key=lambda f: _d(_p(f), here))
    return _d(to, _p(e)) >= _d(here, _p(e)) + SR1_BACK_M


def track(tac, st, now):
    """Remembers Claude's pull-back directives on own riders (CS1 calls it every field step). Never raises."""
    if not SR1_ON:
        return
    try:
        m = _mem(tac, now)
        by = st.get("by_id") or {}
        for uid, rec in list((getattr(tac, "directives", None) or {}).items()):
            u = by.get(uid)
            if u is None or not _rider(tac, u) or not isinstance(rec, (tuple, list)) or len(rec) < 3:
                continue
            d, until, t0 = rec[0], rec[1], rec[2]
            key = (t0, str((d or {}).get("action")), d.get("x"), d.get("z"))
            old = m["dir"].get(uid)
            if old is None or old[0] != key:
                m["dir"][uid] = old = (key, _pullback(tac, st, u, d))
            if old[1] and now <= until:
                if uid not in m["rec"] or m["rec"][uid][1] != t0:
                    _say(tac, ("pull", uid, t0), "SR1: %s pulls back by Claude's directive: no CS1 hunt until %d s "
                                                 "after it ends" % (uid, SR1_LOCK_S))
                m["rec"][uid] = (now, t0)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def locked(tac, uid, now):
    """True while a Claude pull-back directive on uid runs or ended at most SR1_LOCK_S ago."""
    r = _mem(tac)["rec"].get(uid)
    return r is not None and 0 <= now - r[0] <= SR1_LOCK_S


def hunter_ok(tac, st, u, now):
    """(True, "") or (False, why): wavering, under half its men, missile cavalry with ammunition 0, recover lock."""
    if not SR1_ON:
        return True, ""
    try:
        uid = u["id"]
        lv = None
        f = getattr(getattr(tac, "h1", None), "level", None)
        try:
            lv = f(uid) if f else None
        except Exception:  # noqa
            lv = None
        if lv is not None and lv >= SR1_WAVER_LEVEL:
            return False, "wavering (H1 level %d)" % lv
        m0 = (getattr(tac, "init_men", None) or {}).get(uid) or u.get("men") or 1
        if (u.get("men") or 0) < SR1_MEN_MIN * m0:
            return False, "%d/%d men" % (u.get("men") or 0, m0)
        try:
            role = tac.db.role_of(u)
        except Exception:  # noqa
            role = None
        if role == "missile_cav" and u.get("ammo") is not None and float(u["ammo"]) <= 0:
            return False, "missile cavalry without ammunition"
        if locked(tac, uid, now):
            return False, "recovers (Claude's pull back, %d s lock)" % SR1_LOCK_S
        return True, ""
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return True, ""


# ---------------------------------------------------------------- break off before the spears arrive
def eta(tac, s, u, now):
    """Seconds until the spear s reaches the rider u from its closing speed over the position history, or None."""
    ph = (getattr(tac, "poshist", None) or {}).get(s["id"]) or []
    old = [q for q in ph if SR1_HIST_MIN_S <= now - q[0] <= SR1_HIST_MAX_S]
    if not old:
        return None
    t0, x0, z0 = old[-1][0], old[-1][1], old[-1][2]
    here, d = _p(u), _d(_p(s), _p(u))
    v = (_d((x0, z0), here) - d) / float(max(1, now - t0))
    if v < SR1_MIN_V:
        return None
    try:
        c = float(LK.T().CONTACT)
    except Exception:  # noqa
        c = 25.0
    return max(0.0, d - c) / v


def closing(tac, st, u, near, now):
    """(spear, eta) of the nearest free spear within SR1_BREAK_M, not in contact with u, with contact in SR1_ETA_S or
    less, or None."""
    ids = {e["id"] for e in near or ()}
    best = None
    for s in free_spears(tac, st):
        if s["id"] in ids or _d(_p(s), _p(u)) > SR1_BREAK_M:
            continue
        t = eta(tac, s, u, now)
        if t is not None and t <= SR1_ETA_S and (best is None or t < best[1]):
            best = (s, t)
    return best


def _away(tac, u, pts, dist):
    q = [0.0, 0.0]
    for p in pts:
        dd = _d(_p(u), p) or 1.0
        q[0] += (u["x"] - p[0]) / dd
        q[1] += (u["z"] - p[1]) / dd
    n = math.hypot(q[0], q[1])
    if n < 1e-6:
        try:
            f = tac.axes()[0]
        except Exception:  # noqa
            f = (0.0, 1.0)
        q, n = [-f[0], -f[1]], 1.0
    to = (u["x"] + q[0] / n * dist, u["z"] + q[1] / n * dist)
    try:
        to = tac.clamp_to_map(to)
    except Exception:  # noqa
        pass
    return (float(to[0]), float(to[1]))


def f5_out(tac, st, u, near, foes, now):
    """twai_cavcycle hook (rider in melee, before "no back turned"): an F5 out record (why "spears") when a free spear
    closes in (rule 3), else None. Never raises."""
    if not SR1_ON or not near:
        return None
    try:
        hit = closing(tac, st, u, near, now)
        if hit is None:
            return None
        s, t = hit
        mc = (sum(e["x"] for e in near) / len(near), sum(e["z"] for e in near) / len(near))
        to = _away(tac, u, [_p(s), mc], SR1_OUT_M)
        to = _mod("twai_cavexit").exit_to(tac, st, u, foes, to, now, "SR1")   # CX1: one exit point, around units
        tac.log("SR1: %s breaks off from %s at once: free enemy spears %s close in (%d m, contact in %d s), runs to "
                "(%d, %d)" % (u["id"], ", ".join(e["id"] for e in near), s["id"], round(_d(_p(u), _p(s))),
                              round(t), round(to[0]), round(to[1])))
        return {"why": "spears", "to": to, "face": (float(s["x"]), float(s["z"])), "t0": now}
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def _rear(s, u):
    try:
        SPG = _mod("twai_spearguard")
        f = SPG._face(s)
        if not f:
            return False
        return SPG._angle(f, (u["x"] - s["x"], u["z"] - s["z"])) >= SR1_REAR_DEG
    except Exception:  # noqa
        return False


def sp2_now(tac, st, u, sp, now):
    """twai_cavspear.spear_out hook: True when the rider touches a free spear (not pinned by own foot) and not from
    its rear: it leaves at once instead of after SP2's 5 s (rule 4). Never raises."""
    if not SR1_ON or not sp:
        return False
    try:
        hit = [s for s in sp if not pinned(tac, st, s) and not _rear(s, u)]
        if not hit:
            return False
        tac.log("SR1: %s leaves the free spears %s at once (no 5 s in contact, riders keep away from spears)" % (
            u["id"], ", ".join(s["id"] for s in hit)))
        return True
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False
