"""twai_vilrider.py - the riders of a village attack ride on two sides, strike only bound defenders, and keep one job (the
VIL4d fix of 15.12., VIL sides step 3; the VIL4d package is twai_vilattr / twai_village), its own module and switch.

Why: game test 15.12. (session 20261215_012707, battle 2, Patavium, roman_minor_city_c, general log 01:37 to 01:50): VIL1's rider
lurk fell back to others[0] (the holder shares were 0.00), so all 8 riders (A1.4, A1.6, A1.7, A2.4, A2.5, A1.29, A1.34, A1.35)
stood at the East gap and nobody reached the Southeast gap. The VIL3 force check said go on E1.8 several times, but E1.8
stood in the gap mouth: twai_village drops a target inside the ring (the street net is for it) while no gap was open for
the street net, so the riders stood about 6 minutes. IR1 logged "pinned only 0 s" 57 times (twai_siegecav.vil_spear_no probed
a stale copy of the pin clock: SCV1_PIN_LIVE_ON). VIL1's rider branch and SCV1's street net wrote different points in turn.
Owner: riders and light units walk round the village and attack from several sides where the streets are free, or strike
defenders bound by own foot (rear, side).

Rules (switch VIL4D_RIDER_SIDES_ON):
1. sides: the riders are split over 2 gaps of the attack plan other than the main gap that lie on different sides (bearings
   VIL4D_SIDE_DEG apart from the plaza; the main gap only as filler when the plan has fewer than 3), at most ceil(riders / 2) per gap. Ranking of the gaps, with or without holder data: most of his foot
   bound by own foot near the gap (VIL1_QUIET_M, the rear strike chance), then the weakest held share (VIL4D_WEAK_RIDER_ON's
   measure, the foot opens it for them), then the plan order. The pair and each rider's side are latched (no flip); the pair
   is chosen again only when a gap leaves the plan. They lurk at the lurk point of their gap (the k-th of that gap beside
   its axis) and walk there on the outside legs of twai_vilring (VIL4G_RING_ON). SCV1's wait spot uses the same gap.
2. strike: a VIL1 rider strikes a defender at the gap mouth (within VIL1_LURK_M of a plan gap point; the old rule dropped it
   because it is inside the ring) from outside by the rear way (attack_from rear: HS1's rear_way in the executor), after the
   VIL3 force check (twai_vilcav.rider_go) as before. A spear unit only after the pin gate (twai_siegecav.vil_spear_no, the
   live pin clock, CA_PIN_S): else the rider waits at its side's lurk point, outside spear reach.
3. one job: a rider that SCV1's street net took keeps that job the hold time after its last street order
   (twai_commit.hold_for("F"), 10 s: it waits at SCV1's spot, no flip to the lurk point when a gap flickers shut), and a
   rear strike keeps the rider from the street net for as long.
4. one owner: VIL1's rider groups are offered to the ARB5 rider owner (twai_arb5rider.offer, like HS1); a VIL1 rider
   group counts as a job there (JOB_SRCS) and every attack offer on a spear unit in a village attack must pass the pin gate
   (twai_arb5rider._rule_all), so no later writer (IR1, F3, CS1, FE1) sends a rider at a spear that is not pinned.
Logs "VIL4d riders: ...". State: village state s["rside"], s["rscv"], s["rstrike"]. Never raises (old behaviour on any error).
"""
import math
import sys

VIL4D_RIDER_SIDES_ON = True   # riders on 2 sides, mouth strike behind the pin gate, one job, offers to the rider owner
LOG_S = 20                    # a repeated line per key at most this often
LATCH_S = 30                  # a rider not seen this long gives up its latched side (dead or used elsewhere)


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def _SC():
    return sys.modules.get("twai_siegecav") or __import__("twai_siegecav")


def on():
    return bool(VIL4D_RIDER_SIDES_ON)


def _say(tac, s, key, now, text):
    try:
        said = s.setdefault("rsaid", {})
        if now - said.get(key, -10 ** 9) >= LOG_S:
            said[key] = now
            tac.log("VIL4d riders: " + text)
    except Exception:  # noqa
        pass


def _hold_s():
    try:
        return int(__import__("twai_commit").hold_for("F"))
    except Exception:  # noqa
        return 10


# ---------------------------------------------------------------- 1. the two sides

def _bear(c, g):
    """The bearing of gap g seen from c (his foot's centre, as the mass plan's side test), degrees."""
    return math.degrees(math.atan2(g["pt"][0] - c[0], g["pt"][1] - c[1]))


def _apart(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def _rank(s, gs, engaged):
    """The gaps of the plan, best first: his foot bound by own foot near the gap (more first), then the weakest held share."""
    V = _V()
    h = (s.get("va") or {}).get("hold") or {}
    d = V._d

    def key(i):
        g = gs[i]
        nb = sum(1 for e in engaged if d(V._pos(e), g["pt"]) <= V.VIL1_QUIET_M)
        return (-nb, round(h.get(g["name"], 0.0), 3), i)
    return [gs[i] for i in sorted(range(len(gs)), key=key)]


def sides(tac, st, s, m, gs, engaged, riders, now):
    """{rider id: (gap dict, k)}: the plan gap each rider lurks at and its slot k beside that gap's axis. {} when the switch is
    off, the plan has fewer than 2 gaps or there is no rider (the old rider_gap pick). Latched, memo per tick. Never raises."""
    try:
        if not on() or len(gs) < 2 or not riders:
            return {}
        V = _V()
        names = {g["name"]: g for g in gs}
        try:   # his centre, the origin of the plan's side bearings (the plaza when none of his foot is known)
            hf = [e for e in V._his(st) if not V._is_cav(tac, e)]
            hc = V._mean(V._pos(e) for e in hf) if hf else m.plaza
        except Exception:  # noqa
            hc = m.plaza
        store = s.setdefault("rside", {"pair": None, "u": {}, "t": None, "out": {}})
        if store["t"] == now:
            return store["out"]
        pair = store["pair"]
        if not pair or any(n not in names for n in pair):
            side = [g for g in gs if g is not gs[0]]   # another side than the main gap (the foot's); the main one only as filler
            ranked = _rank(s, side, engaged) + ([gs[0]] if len(side) < 2 else [])
            first = ranked[0]
            second = next((g for g in ranked[1:] if _apart(_bear(hc, first), _bear(hc, g)) >= V.VIL4D_SIDE_DEG), ranked[1])
            pair = store["pair"] = (first["name"], second["name"])
            store["u"] = {}
            tac.log("VIL4d riders: %d riders on 2 sides: %s and %s (his foot bound near: %s)" % (
                len(riders), pair[0], pair[1], ", ".join("%s %d" % (g["name"], sum(
                    1 for e in engaged if V._d(V._pos(e), g["pt"]) <= V.VIL1_QUIET_M)) for g in (first, second))))
        ids = sorted(u["id"] for u in riders)
        seen = store.setdefault("seen", {})
        for uid in ids:
            seen[uid] = now
        for uid in [u for u, t0 in seen.items() if now - t0 > LATCH_S]:   # a rider gone for a while leaves the count
            seen.pop(uid)
            store["u"].pop(uid, None)
        lat = {u: n for u, n in store["u"].items() if n in pair}   # latched riders (present or only missing for a while)
        cnt = {n: sum(1 for x in lat.values() if x == n) for n in pair}
        for uid in ids:   # a new rider takes the side with fewer riders: at most ceil(riders / 2) per gap
            if uid not in lat:
                n = min(pair, key=lambda x: (cnt[x], pair.index(x)))
                lat[uid] = n
                cnt[n] += 1
        store["u"] = lat
        k = {n: 0 for n in pair}
        slot = {}
        for uid in sorted(lat):   # the slot beside the gap axis is the rank among its latched riders: a missing one leaves a hole
            slot[uid] = k[lat[uid]]
            k[lat[uid]] += 1
        out = {uid: (names[lat[uid]], slot[uid]) for uid in ids}
        store["t"], store["out"] = now, out
        return out
    except Exception as ex:  # noqa
        tac.log("VIL4d riders error: %s: %s (the old gap pick)" % (type(ex).__name__, ex))
        return {}


def side_names(s):
    """The latched side gap name per rider (twai_village passes it to SCV1's street net step). {} when the switch is off."""
    try:
        return dict((s.get("rside") or {}).get("u") or {}) if on() else {}
    except Exception:  # noqa
        return {}


def entry_for(ents, uid, where, default):
    """SCV1's wait entry of rider uid: the entry of its side's gap (where: rider id -> gap name), else default."""
    try:
        n = (where or {}).get(uid)
        return next((e for e in ents if e["name"] == n), default) if n else default
    except Exception:  # noqa
        return default


def legs(rc, u, g, lurk, now, kp):
    """The outside legs (twai_vilring) of a lurk walk to its side's gap: {"waypoints": ...} or {}."""
    try:
        if not on() or kp is not None:
            return {}
        import twai_vilring as VR
        return VR.wp(rc, u, g["name"], lurk, now)
    except Exception:  # noqa
        return {}


# ---------------------------------------------------------------- 2. the mouth strike behind the pin gate

def mouth(tac, st, s, e, gs, now):
    """True: the foe e stands in a gap mouth of the plan (within VIL1_LURK_M of a gap point). It is bound by own foot (the
    caller took it from the engaged foes), so the rear strike from outside is allowed although e is inside the ring."""
    try:
        if not on():
            return False
        V = _V()
        hit = any(V._d(V._pos(e), g["pt"]) <= V.VIL1_LURK_M for g in gs)
        if hit:
            _say(tac, s, ("mouth", e["id"]), now, "%s stands in a gap mouth, bound by own foot: the rear strike from outside "
                 "stays a target (the street net has no open way)" % e["id"])
        return hit
    except Exception:  # noqa
        return False


def strike_no(tac, st, s, uid, e, now):
    """Why rider uid must not strike e yet (the pin gate with the live clock), or None. Switch off: None."""
    try:
        if not on():
            return None
        why = _SC().vil_spear_no(tac, st, e) or __import__("twai_scvspear").rider_no_id(tac, st, uid, e)   # SCV1 fix 15.12.
        if why:
            _say(tac, s, ("wait", uid, e["id"]), now, "%s waits for the strike on %s: %s" % (uid, e["id"], why))
        return why
    except Exception:  # noqa
        return None


def pin_fail(tac, st, e):
    """twai_arb5rider._rule_all: an attack offer on e fails in a village attack while the pin gate refuses e."""
    try:
        return bool(on() and st.get("vil1") and _SC().vil_spear_no(tac, st, e))
    except Exception:  # noqa
        return False


def job_src(src, st, g0):
    """twai_arb5rider._rule_all: a VIL1 rider group (a move or an attack) is a rider job the owner weighs."""
    try:
        return bool(on() and src == "VIL1" and st.get("vil1") and (g0 or {}).get("task") in ("attack", "move"))
    except Exception:  # noqa
        return False


# ---------------------------------------------------------------- 3. one job

def strike_start(s, uid, tid, now):
    """VIL1's rider branch wrote an attack on tid: the rider belongs to that strike for the hold time."""
    try:
        if on():
            h = s.setdefault("rstrike", {})
            if h.get(uid, (None, 0))[0] != tid:
                h[uid] = (tid, now)
    except Exception:  # noqa
        pass


def striking(s, uid, now):
    try:
        h = (s.get("rstrike") or {}).get(uid)
        return bool(on() and h and now - h[1] < _hold_s())
    except Exception:  # noqa
        return False


def scv_keep(s, got, now):
    """After SCV1's street net step: the riders it gave an order (got, not counting the kept waits) keep that job for the
    hold time after the last order. Returns nothing."""
    try:
        if not on():
            return
        h = s.setdefault("rscv", {})
        for uid in got:
            h[uid] = now
        for uid in [u for u, t in h.items() if now - t >= 4 * _hold_s()]:
            h.pop(uid)
    except Exception:  # noqa
        pass


def kept(s, now):
    """The riders SCV1 keeps (its order is not given up while a gap flickers shut)."""
    try:
        return {u for u, t in (s.get("rscv") or {}).items() if on() and now - t < _hold_s()}
    except Exception:  # noqa
        return set()


# ---------------------------------------------------------------- 4. the offers

def offer_last(tac, st, out, uid, now):
    """Offer the rider group just written for uid (the last group of out) to the ARB5 rider owner. A general is no job."""
    try:
        if not on() or not out or out[-1].get("units") != [uid]:
            return
        u, V = (st.get("by_id") or {}).get(uid), _V()
        if u is None or V._is_general(tac, u) or not V._is_cav(tac, u) or V._role(tac, u) not in V.RIDERS:
            return
        g = out[-1]
        ar = __import__("twai_arb5rider")
        if g.get("task") == "attack" and g.get("target"):
            ar.offer(tac, uid, "VIL1", g, "rear", g["target"], now)
        elif g.get("task") == "move" and g.get("to"):
            ar.offer(tac, uid, "VIL1", g, "wait", None, now)
    except Exception:  # noqa
        pass
