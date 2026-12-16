"""twai_scvspear.py - SCV1 fix 15.12.: a rider is not kept in melee with, and is not sent through, spears the pin gate refuses.

Why (owner game test 20261215_083702, village roman_minor_city_c, AI attacker): VIL3 gave three riders a "go" on the pinned
E1.8 while the unpinned spear E1.7 stood on the ride line. The riders ended in a frontal melee with E1.7 and the SCV1 keep
(twai_siegecav.vil_riders, "fights in the village: keeps its melee") held them there: it checks no spear front and no pin
(only the general has gen_out). Neither SP2 (5 s on spears) nor SR1 (free spears at once) ever ran for a kept rider (0 lines
in the whole battle): F5 does not see a rider whose group is the SCV1 keep.

1. `melee_out` (village keep and city keep): a rider in contact with a spear unit that the pin gate refuses (a village:
   twai_siegecav.vil_spear_no; a city: no own foot pins it, twai_spearring.pinned) and that it does not touch from the rear
   is not kept. A free spear (no own foot in contact, SR1) means out at once, any other refused spear after
   twai_cavspear.SP2_CONTACT_S s of contact (the owner's "out of spears after about 5 s"). The rider gets a move out of the
   spear front (the shared escape point, else straight away from the spear, twai_gen4.GEN4_PULL_M) and the spears are
   marked (twai_cavspear._set_mark): no recharge into the same spear front for SP2_SET_S (30 s, twai_cavspear.no_recharge);
   while the mark holds and the rider is still near those spears it goes out at once again (no new 5 s wait: no move, keep,
   move flip).
   Pinned or fit spears and the rear of a spear keep the melee as before (NR1).
2. `rider_no` (twai_vilcmd.rider_go, twai_vilrider.strike_no): a village rider does not strike while a refused spear stands
   within twai_cavspear.SP2_LANE_M of the straight ride to the target (it would end in that spear front, the forecast only
   says "+E1.7 in 25 s"). The target itself stays the pin gate's (vil_spear_no).
Switches: SCV1_OUT_ON, SCV1_LANE_ON (default on; off: the old keep and the old force check). Log prefix "SCV1: ".
Never raises."""
import twai_cavspear as CSP
import twai_spearring as SR
from twai_unitq import clamp_pt as _clamp
from twai_unitq import dist_pt as _d
from twai_unitq import mod_get as _mod
from twai_unitq import seg_dist as _seg
from twai_unitq import xz_pos as _p

SCV1_OUT_ON = True    # SCV1 fix 15.12.: a kept rider leaves a refused spear front (village and city keep)
SCV1_LANE_ON = True   # SCV1 fix 15.12.: no strike through a refused spear on the ride line (rider_go, strike_no)
LBL = "SCV1: "
SAY_S = 20            # a repeated line per key at most this often


def _mem(tac):
    m = tac.__dict__.get("_scvspear")
    if not isinstance(m, dict):
        m = tac.__dict__["_scvspear"] = {"c": {}, "said": {}, "n": 0}
    return m


def _say(tac, key, now, text):
    m = _mem(tac)
    if now - m["said"].get(key, -10 ** 9) >= SAY_S or now < m["said"].get(key, 0):
        m["said"][key] = now
        tac.log(LBL + text)


def _SC():
    return _mod("twai_siegecav")


def refused(tac, st, e):
    """Why the rider pin gate refuses the spear unit e (a string), or None. Village: twai_siegecav.vil_spear_no. City: no
    own foot pins it (twai_spearring.pinned). Not a spear, routing, or switch off: None. Never raises."""
    try:
        SC = _SC()
        if e.get("routing") or not SC.CA.is_spear(tac, e):
            return None
        if st.get("vil1"):
            return SC.vil_spear_no(tac, st, e)
        return None if SR.pinned(tac, st, e) else "no own foot in contact"
    except Exception:  # noqa
        return None


def _out_point(tac, st, u, ref):
    """The way out: the shared escape point (ARB7c live), else straight away from the nearest refused spear."""
    G4 = _mod("twai_gen4")
    L = G4.GEN4_PULL_M
    q = _mod("twai_exitpoint").escape(tac, st, u, L)
    here = _p(u)
    if q is not None and _d(tuple(q[:2]), here) >= 1.0:
        return (float(q[0]), float(q[1]))
    e = min(ref, key=lambda x: (_d(here, _p(x)), x["id"]))
    ep = _p(e)
    n = _d(here, ep) or 1.0
    dx, dz = ((here[0] - ep[0]) / n, (here[1] - ep[1]) / n) if _d(here, ep) > 0.5 else (0.0, 1.0)
    q = _clamp(tac, (here[0] + dx * L, here[1] + dz * L))
    return (round(q[0], 1), round(q[1], 1))


def melee_out(tac, st, u, live, now):
    """The keep of a rider in melee (village and city): ((x, z), ids of the spears) when it leaves, else None (keep as
    before: not in contact with a refused spear, the spear is pinned or fit, the rider is behind it, the 5 s have not run,
    switch off, the general (gen_out), no way out). Never raises."""
    if not SCV1_OUT_ON:
        return None
    try:
        SC = _SC()
        if not SC.SCV1_ON or SC._is_gen(tac, u):
            return None
        m = _mem(tac)
        c = m["c"]
        uid = u["id"]
        near = [e for e in live if _d(_p(u), _p(e)) <= SC.SCV1_MELEE_M and not e.get("routing") and SC.CA.is_spear(tac, e)]
        ref = [e for e in near if not CSP.rear(e, u) and refused(tac, st, e)]
        rec = c.get(uid)
        if not ref:
            if rec is not None and now - rec[1] > CSP.SPD.window(tac, CSP.SP2_GAP_S):
                c.pop(uid, None)
            return None
        if rec is None or now < rec[1] or now - rec[1] > CSP.SPD.window(tac, CSP.SP2_GAP_S):
            rec = c[uid] = [now, now]
        rec[1] = now
        free = SR.SR1_ON and any(not SR.pinned(tac, st, e) for e in ref)
        mk = (CSP._mem(tac).get("set") or {}).get(uid)   # pulled out of these spears a moment ago: never recharge, no new wait
        again = mk is not None and 0 <= now - mk[0] <= CSP.SP2_SET_S and bool(mk[1] & {e["id"] for e in ref})
        if not (free or again) and now - rec[0] < CSP.SP2_CONTACT_S:
            return None
        q = _out_point(tac, st, u, ref)
        if q is None or _d(q, _p(u)) < 1.0:
            return None
        c.pop(uid, None)
        CSP._set_mark(tac, uid, ref, now)
        m["n"] += 1
        _say(tac, ("out", uid), now, "%s is not kept in the melee with the spears %s that the pin gate refuses (%s): "
             "out to (%.0f, %.0f), no recharge into them for %d s" % (
                 uid, ", ".join(e["id"] for e in ref), "free, no own foot" if free else "%d s in contact" %
                 CSP.SP2_CONTACT_S, q[0], q[1], CSP.SP2_SET_S))
        return q, [e["id"] for e in ref]
    except Exception:  # noqa
        return None


def rider_no(tac, st, u, e, foes):
    """Why the village rider u must not strike e now (a string), or None: a refused spear other than e stands within
    CSP.SP2_LANE_M of the straight ride u to e (the target itself is the pin gate's, vil_spear_no). Only in a village
    attack. Switch off: None. Never raises."""
    if not SCV1_LANE_ON:
        return None
    try:
        SC = _SC()
        if not SC.SCV1_ON or not st.get("vil1"):
            return None
        now = st.get("tick") or 0
        a, b, why = _p(u), _p(e), None
        for s in foes or ():
            if s["id"] == e["id"] or s.get("routing") or (s.get("men") or 0) <= 0 or _d(_p(s), a) < 1.0:
                continue
            if _seg(_p(s), a, b) <= CSP.SP2_LANE_M and refused(tac, st, s):
                why = "the spears %s stand on its ride line (%.0f m off, the pin gate refuses them)" % (
                    s["id"], _seg(_p(s), a, b))
                break
        if why:
            _say(tac, ("lane", u["id"], e["id"]), now, "%s does not strike %s: %s" % (u["id"], e["id"], why))
        return why
    except Exception:  # noqa
        return None


def rider_no_id(tac, st, uid, e):
    """rider_no for a rider by id (twai_vilrider.strike_no has the id, not the unit). Never raises."""
    try:
        u = (st.get("by_id") or {}).get(uid)
        return None if u is None else rider_no(tac, st, u, e, tac.foes(st))
    except Exception:  # noqa
        return None
