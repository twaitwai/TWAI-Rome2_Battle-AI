"""twai_cavapproach.py - SN4b: cavalry final approach in the streets (siege attack), 2026-11-16.
Cause: session 20261116_005006: A1.13 dropped its way three times and each time rode a new long route at once
(zig-zag across the city), then hit the FRONT of the spear general E1.1 with a plain attack at the end of its way.
A. Final approach: a spear/pike target within CA_FINAL_M is attacked only from more than CA_SIDE_DEG off its front.
B. Else the rider goes to a rear point CA_REAR_M behind the target first (by a side point when it is in front of it);
   from there the attack. A rear point off the street net: the rider holds.
C. Lurk: after SN4 drops a way the rider halts at its last knot; a new route at most every CA_REPLAN_GAP_S, to the same
   target for CA_TARGET_HOLD_S; a free spear within CA_FACE_M that faces it keeps it lurking.
D. A spear is a cavalry target only after CA_PIN_S s pinned by own foot and when it does not move (tac.poshist).
Hooks (siege attack only): twai_route.Walker.order (final=), twai_streets.Spread (__init__, go, keep, _cav_step).
Switch CA_ON (off: SN4 as before). Approved for the owner's game test, so on.
E. SN4b fix 09.12. (CA_SET_ON, settlements only, session 20261209_103058): the way round (side point, rear point) is
   not taken when the target block fills its street (block width + 2 x CA_PASS_M at least the street width), when the
   side or rear point is not on the street proper (no +10 m tolerance) or when the way passes within half its width +
   CA_FRONT_CLEAR_M in its front arc: the rider holds (back at its last knot when near) as in B. Log "SN4b: ..."."""
import math
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

import twai_cavroute as CR
import twai_streets as STR

CA_ON = True               # switch SN4b
CA_FINAL_M = 80.0          # a spear target this near is attacked only from more than CA_SIDE_DEG off its front
CA_SIDE_DEG = 90.0
CA_GO_DEG = 120.0          # on the way round: this far off its front (or CA_AT_M from the rear point) the attack goes
CA_AT_M = 15.0
CA_REAR_M = 30.0           # the rear point is this far behind the target
CA_SIDE_M = 35.0           # ... a rider in front of the target rides there by a point this far beside it
CA_MOVE_M = 10.0           # the point is ordered anew only when it moved this much (the executor: RESEND_MOVE 25 m)
CA_REPLAN_GAP_S = 20       # lurk: a new route at most this often
CA_TARGET_HOLD_S = 30      # ... and only to the same target for this long (unless it is gone or routs)
CA_FACE_M = 60.0           # a free enemy spear this near that faces the rider keeps it lurking
CA_KNOT_BACK_M = 60.0      # lurk at the last passed knot when it is this near, else where it stands
CA_PIN_S = 5               # a spear is a target after this many seconds pinned by own foot without a break
CA_STILL_MS = 1.0          # ... and when it moves slower than this (over the last CA_SPEED_S s of tac.poshist)
CA_SPEED_S = 3
CA_LOG_S = 10              # "not a cavalry target yet" at most this often per enemy
CA_SET_ON = True           # SN4b fix 09.12. (owner): in a settlement no way round through the front or a filled street
CA_PASS_M = 10.0           # a rider needs this much free street beside the block on each side (guessed: a file of horses)
CA_FRONT_CLEAR_M = 15.0    # the way round keeps this far (plus half the block width) from the target in its front arc
CA_WAY_STEP_M = 5.0        # the way round is checked at points this far apart
CA_BLOCK_W = 20.0          # block width when the state has none (as the test units)
LBL = "Siege attack: street net: "
dist, pos = STR.dist, STR.pos


def _settle(tac):
    """A settlement battle (village or siege: battle kind "siege", as VIL5 and DG1 tell it)."""
    return (getattr(tac, "battle", None) or {}).get("kind") == "siege"


def _on_street(c, p):
    """p inside a node outline or within half the width of a street (no tolerance, unlike STR.locate)."""
    if c.node_at(p[0], p[1]) is not None:
        return True
    return any(STR.edge_dist(x, p) <= (x.get("width") or 30.0) / 2.0 for x in STR.edges(c) if x.get("kind") == "street")


def way_blocked(tac, e, here, to, rp):
    """SN4b fix: None = the way round e is free; else the reason it is not (settlement only, CA_SET_ON)."""
    if not CA_SET_ON or not _settle(tac):
        return None
    c = getattr(tac, "city", None)
    if c is None:
        return None
    bw = float(e.get("width") or CA_BLOCK_W)
    loc = STR.locate(c, pos(e))
    if loc and loc[0] == "e":
        st = next((x for x in STR.edges(c) if x.get("id") == loc[1]), None)
        sw = float((st or {}).get("width") or 30.0)
        if st is not None and st.get("kind") == "street" and bw + 2.0 * CA_PASS_M >= sw:
            return "the block (%.0f m) fills its street (%.0f m)" % (bw, sw)
    for p, what in ((to, "side point"), (rp, "rear point")):
        if not _on_street(c, p):
            return "its %s (%.0f, %.0f) is not on the street" % (what, p[0], p[1])
    r = bw / 2.0 + CA_FRONT_CLEAR_M
    for a, b in ((here, to), (to, rp)):
        n = max(1, int(dist(a, b) // CA_WAY_STEP_M))
        for i in range(n + 1):
            p = (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
            g = CR.off_front(e, p)
            if g is not None and g < CA_SIDE_DEG and dist(p, pos(e)) <= r:
                return "the way round passes its front at %.0f m" % dist(p, pos(e))
    return None


def _mem(sp):
    if getattr(sp, "ca", None) is None:      # lurk: uid -> {eid, since, next, pt, kn}; pin: eid -> (since, last)
        sp.ca = {"lurk": {}, "pin": {}, "said": {}}
    return sp.ca


def is_spear(tac, e):
    return STR.Spread.spear(tac, e) and not CR._sc().is_foe_cav(tac, e)


def _move(name, uid, p):
    return {"name": name, "units": [uid], "task": "move", "to": [p[0], p[1]], "shape": "free",
            "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "run": True, "free_form": True}


def _halt(name, uid):
    return {"name": name, "units": [uid], "task": "halt"}


def ok_pt(c, p):
    """A point a rider can be sent to: inside the walls, in a node outline or on a street of the street net."""
    if c.is_inside(p[0], p[1]) is not True:
        return False
    return c.node_at(p[0], p[1]) is not None or (STR.locate(c, p) or ("",))[0] == "e"


def rear_pt(t, m=CA_REAR_M):
    r = math.radians(t["bearing"])
    return (t["x"] - m * math.sin(r), t["z"] - m * math.cos(r))


def side_pt(t, p):
    """The point CA_SIDE_M beside t (square to its facing) on the side of p."""
    r = math.radians(t["bearing"])
    sx, sz = math.cos(r), -math.sin(r)
    if (p[0] - t["x"]) * sx + (p[1] - t["z"]) * sz < 0:
        sx, sz = -sx, -sz
    return (t["x"] + CA_SIDE_M * sx, t["z"] + CA_SIDE_M * sz)


# ---------------------------------------------------------------- A/B: final approach (twai_route.Walker.order)
def final(tac, st, u, e, w, add, name, label="street net", lbl=LBL):
    """The walker would strike e now (end of its way, e on the stretch, or striking already) and e is not in contact.
    Returns "walk" when it gave the order itself (side or rear point, or a halt), None: the walker strikes as before.
    State in the walker record w["ca"]: {"m": "rear"|"hold"|"hit", "pt"}. lbl: log prefix (SN5a: "Street cav: ")."""
    if not CA_ON or e.get("bearing") is None or not is_spear(tac, e):
        return None
    uid, here, ca = u["id"], pos(u), w.get("ca")
    if dist(here, pos(e)) > CA_FINAL_M:
        w.pop("ca", None)
        return None
    g = CR.off_front(e, here)
    if g is None:
        return None
    rp = rear_pt(e)
    if ca is not None and ca["m"] == "hit":
        if g > CA_SIDE_DEG:
            return None
        ca = None                            # it turned to the rider again
    elif ca is not None and (g > CA_GO_DEG or dist(here, rp) <= CA_AT_M):
        tac.log(lbl + "%s at the rear of %s (%.0f deg): attacks" % (uid, e["id"], g))
        w["ca"], w["strike"] = {"m": "hit"}, True
        return None
    if ca is None and g > CA_SIDE_DEG:
        return None
    w["strike"] = True                       # keeps Spread.keep's time limit and SN4 drop_now off while it rides round
    to = side_pt(e, here) if g < CA_SIDE_DEG else rp
    if not (ok_pt(tac.city, rp) and ok_pt(tac.city, to)):
        if ca is None or ca["m"] != "hold":
            tac.log(lbl + "%s final approach to %s: front (%.0f deg), its rear point (%.0f, %.0f) is off the streets, "
                    "holds" % (uid, e["id"], g, rp[0], rp[1]))
        w["ca"] = {"m": "hold"}
        add(_halt(name, uid), "%s: holds before the front of %s (no way to its rear)" % (label, e["id"]))
        return "walk"
    why = way_blocked(tac, e, here, to, rp)   # SN4b fix 09.12.: no way round through the front or a filled street
    if why:
        if ca is None or ca["m"] != "hold":
            tac.log("SN4b: %s final approach to %s: front (%.0f deg), %s: holds" % (uid, e["id"], g, why))
        w["ca"] = {"m": "hold"}
        K, k = w.get("knots") or [], w.get("k", 0)
        back = K[k - 1] if 0 < k <= len(K) and dist(here, K[k - 1]) <= CA_KNOT_BACK_M else None
        add(_move(name, uid, back) if back else _halt(name, uid),
            "%s: holds before the front of %s (SN4b: %s)" % (label, e["id"], why))
        return "walk"
    if ca is None or ca["m"] != "rear":
        tac.log(lbl + "%s final approach to %s: front (%.0f deg), goes to its rear point (%.0f, %.0f) first" % (
            uid, e["id"], g, rp[0], rp[1]))
        ca = w["ca"] = {"m": "rear", "pt": None}
    if ca["pt"] is None or dist(ca["pt"], to) > CA_MOVE_M:
        ca["pt"] = to
    add(_move(name, uid, ca["pt"]), "%s: rides round %s to its rear (no spear front)" % (label, e["id"]))
    return "walk"


# ---------------------------------------------------------------- C: lurk instead of zig-zag (twai_streets.Spread)
def facing(tac, st, u, foes=None):
    """The nearest free enemy spear within CA_FACE_M whose front faces u (no bearing: counts as facing), or None."""
    SC, own, here = CR._sc(), tac.own(st), pos(u)
    fs = [f for f in (SC.live(tac, st) if foes is None else foes)
          if dist(pos(f), here) <= CA_FACE_M and SC.free_spear(tac, own, f)
          and (CR.off_front(f, here) or 0.0) <= CR.CR_SPEAR_FACE_DEG]
    return min(fs, key=lambda f: dist(pos(f), here)) if fs else None


def drop(sp, tac, st, u, r, by):
    """Spread.keep: SN4 drop_now; with CA_ON a dropped way starts a lurk at the last passed knot."""
    w = sp.walker.rec.get(u["id"]) or {}
    if not CR.drop_now(tac, st, u, r, sp.walker, by):
        return False
    if CA_ON:
        K, k, here, now = w.get("knots") or [], w.get("k", 0), pos(u), st["tick"]
        kn = k if 0 < k <= len(K) and dist(here, K[k - 1]) <= CA_KNOT_BACK_M else None
        _mem(sp)["lurk"][u["id"]] = {"eid": w.get("eid"), "since": now, "next": now + CA_REPLAN_GAP_S,
                                     "pt": K[kn - 1] if kn else here, "kn": kn}
        f = facing(tac, st, u, list(by.values()))
        why = ("free spear %s faces it (%.0f m)" % (f["id"], dist(pos(f), here)) if f is not None else
               "its way to %s was dropped" % w.get("eid"))
        tac.log(LBL + "%s lurks %s: %s, next route in %d s" % (
            u["id"], "at knot %d" % kn if kn else "where it stands", why, CA_REPLAN_GAP_S))
    return True


def _hold(L, uid, add):
    name = "Cavalry %s" % uid
    add(_move(name, uid, L["pt"]) if L["kn"] else _halt(name, uid), "street net: lurks (no ride into spears, no ride "
        "across the city)")


def lurk(sp, tac, st, u, by, add, best=Ellipsis):
    """Spread._cav_step: True when u lurks this tick (order given). best=Ellipsis, before planning: it lurks while
    CA_REPLAN_GAP_S is not over or a free spear faces it. After planning: a route (best) ends the lurk; none keeps it
    for CA_TARGET_HOLD_S (or while a spear faces it), then the old orders."""
    L = _mem(sp)["lurk"].get(u["id"]) if CA_ON else None
    if L is None:
        return False
    now, uid = st["tick"], u["id"]
    f = facing(tac, st, u, list(by.values()))
    if best is Ellipsis:
        if now < L["next"] or f is not None:
            _hold(L, uid, add)
            return True
        return False
    if best is not None:
        sp.ca["lurk"].pop(uid)
        return False
    if f is None and now - L["since"] >= CA_TARGET_HOLD_S:
        sp.ca["lurk"].pop(uid)
        tac.log(LBL + "%s stops lurking after %d s: no route, old orders" % (uid, now - L["since"]))
        return False
    L["next"] = now + CA_REPLAN_GAP_S
    _hold(L, uid, add)
    return True


def pick(sp, uid, foes, by, now):
    """Spread._cav_step: in the first CA_TARGET_HOLD_S of a lurk only its target (unless that is gone or routs)."""
    L = _mem(sp)["lurk"].get(uid) if CA_ON else None
    if L is None or now - L["since"] >= CA_TARGET_HOLD_S or L["eid"] not in by:
        return foes
    return [f for f in foes if f["id"] == L["eid"]]


# ---------------------------------------------------------------- D: target suitability (twai_streets.Spread)
def speed(tac, e, now):
    """m/s of e over the last CA_SPEED_S s of tac.poshist [(tick, x, z)], None without history."""
    ph = [p for p in ((getattr(tac, "poshist", None) or {}).get(e["id"]) or []) if now - p[0] <= CA_SPEED_S]
    if len(ph) < 2 or ph[-1][0] - ph[0][0] < 1:
        return None
    return math.hypot(ph[-1][1] - ph[0][1], ph[-1][2] - ph[0][2]) / (ph[-1][0] - ph[0][0])


def unfit(m, tac, own, e, now):
    """Why the spear e is no cavalry target yet, or None."""
    p = m["pin"].get(e["id"])
    if not CR._sc().pinners(tac, own, e):
        m["pin"].pop(e["id"], None)
        return "no own foot in contact"
    p = m["pin"][e["id"]] = (now if p is None or now - p[1] > SPD.window(tac, 2) else p[0], now)   # SPD1
    v = speed(tac, e, now)
    if v is not None and v > CA_STILL_MS:
        return "reforming (%.1f m/s)" % v
    if now - p[0] < CA_PIN_S:
        return "pinned only %d s" % (now - p[0])
    return None


def fit(sp, tac, st, fronts, say=True):
    """Spread._cav_step, every tick: the pinned fronts whose spears are cavalry targets (each pinned by own foot,
    SN3a pinners, for CA_PIN_S s without a break and slower than CA_STILL_MS)."""
    if not CA_ON:
        return fronts
    m, now, own, out = _mem(sp), st["tick"], tac.own(st), []
    for fr in fronts:
        bad = [(e, unfit(m, tac, own, e, now)) for e in fr["foes"] if is_spear(tac, e)]
        bad = [(e, why) for e, why in bad if why]
        for e, why in bad:
            if say and now - m["said"].get(e["id"], -99) >= CA_LOG_S:
                m["said"][e["id"]] = now
                tac.log(LBL + "%s not a cavalry target yet: %s" % (e["id"], why))
        if not bad:
            out.append(fr)
    return out
