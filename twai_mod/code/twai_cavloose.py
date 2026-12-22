"""twai_cavloose.py - SCV1 fix 22.12. (owner, game test 20261222_004718): siege attack on a walled city, the riders may
also ride at free missile units. Before, SCV1 let a rider strike only at a front own foot pins, so two riders waited more
than two minutes outside an open gate while the archers near the square stood alone.

Rule: a missile unit no own foot pins is a target too, as long as no free enemy spear (not
pinned by own foot) stands within LOOSE_HELP_M of the missile unit and could come to its help. Everything else stays:
the blockade (no ride through streets with other free enemies), THR1, the traps and the force check ride_ok / strike.
During the ride a free spear within LOOSE_KEEP_M of the target ends it: inside the city the rider lurks (SN4b), outside
it waits at its spot (SCV1).
Pinned enemies come first (old rule); free missiles only when there is no way to those or the force check refuses.
The riders go one after the other through the gate but count together (mates); before the strike only those there count.
A pinned spear in the way is struck from its side or rear when the force check allows it (shun), a free one ends the ride.
Villages keep their own rider rule (sa.village).

Hooks: twai_streets.Spread._cav_step, go and keep, twai_siegecav.is_open, ride_ok and strike. Switch LOOSE_ON, log prefix "SCV1 fix free missiles:"."""
import twai_cavapproach as CA
import twai_cavroute as CR
import twai_streets as STR

LOOSE_ON = True
LOOSE_HELP_M = 60.0      # a free spear this close to the missile unit counts as its help (guessed, as CA_FACE_M)
LOOSE_KEEP_M = 50.0      # during the ride: it ends only when the spear is this close (margin against flicker, guessed)
LOOSE_HOLD_S = 40        # the first rider waits this long before the strike for the next one (guessed; the gate took 22 s)
LOOSE_GATE_M = 600.0     # is_open: free missiles farther than this by the streets do not open the gate (guessed)
LOOSE_CHECK_S = 5        # the force check against a pinned spear in the way is asked again after this time
LOOSE_LOG_S = 30
ROLES = ("missile_inf", "javelin_inf", "artillery")
WHY = "free missiles, no free spear near them"
LBL = "SCV1 fix free missiles: "


def on(sa):
    return LOOSE_ON and not getattr(sa, "village", False)


def helper(tac, own, e, live, m=None):
    """The nearest free enemy spear within m (LOOSE_HELP_M) of the missile unit e, or None."""
    m = LOOSE_HELP_M if m is None else m
    fs = [f for f in live if f["id"] != e["id"] and STR.dist(STR.pos(f), STR.pos(e)) <= m
          and CR._sc().free_spear(tac, own, f)]
    return min(fs, key=lambda f: STR.dist(STR.pos(f), STR.pos(e))) if fs else None


def targets(sa, st, live, F):
    """{front key: [missile units]}: the missile units no own foot pins and no free enemy spear can help. A front may be
    a whole open area (the square): a pinned or a far spear elsewhere on it does not protect them."""
    if not on(sa):
        return {}
    tac, own, out = sa.tac, sa.tac.own(st), {}
    for k, fr in F.items():
        ok = []
        for e in fr["foes"]:
            if tac.foe_role(e) not in ROLES or STR.Spread.spear(tac, e) or CR._sc().pinners(tac, own, e):
                continue
            h = helper(tac, own, e, live)
            if h is None:
                ok.append(e)
            else:
                _say(sa, e["id"], st["tick"], "%s is no target: free spear %s %.0f m from it" % (
                    e["id"], h["id"], STR.dist(STR.pos(h), STR.pos(e))))
        if ok:
            out[k] = ok
    return out


def near(tac, u, metres):
    """A way of so many street metres is short enough for SCV1_RIDE_MAX_S."""
    import twai_siegecav as SCV    # here, not at the top: twai_siegecav imports this module
    return metres / max(1.0, STR.Spread.speed(tac, u)) <= SCV.SCV1_RIDE_MAX_S


def ids(sa, st, live, entry):
    """twai_siegecav.is_open: the free missile units inside that a rider can reach from this gate in time (sorted ids)."""
    if not on(sa):
        return []
    c, tg = sa.tac.city, sa.inner_target(entry)
    n0 = c.node_at(tg[0], tg[1], near_m=120.0) if getattr(c, "nodes", None) else None
    if n0 is None:
        return []
    F, out = STR.fronts(c, live), []
    for k, es in targets(sa, st, live, F).items():
        fr = F[k]
        ends = [fr["node"]] if fr["edge"] is None else [fr["edge"]["a"], fr["edge"]["b"]]
        ws = [w for w in (STR.path(c, {n0: 0.0}, n) for n in ends) if w]
        if ws and min(w[0] for w in ws) <= LOOSE_GATE_M:
            out += [e["id"] for e in es]
    return sorted(out)


def mates(sp, sa, st, u, pl):
    """twai_siegecav.ride_ok: ids of the riders that go with u at free missiles: those on a ride at the same units and
    those that wait near u without a ride (GQ1b lets them in one after the other). The strike check at the end counts
    only riders that are really there (twai_siegecav.strike)."""
    if not pl.get("loose") or not on(sa):
        return set()
    import twai_siegecav as SCV
    tac, own, mine = sa.tac, sa.tac.own(st), set(pl.get("eids") or ())
    foes = [f for f in st["units"] if f["side"] != u["side"] and not f.get("routing")]
    out = set()
    for v in own:
        if v["id"] == u["id"] or v.get("routing") or not (v.get("men") or 0) or not tac.is_cav_unit(v) or SCV._is_gen(tac, v):
            continue
        q = sp.plan.get(v["id"])
        if q is not None:
            if q.get("cav") and set(q.get("eids") or ()) & mine:
                out.add(v["id"])
        elif STR.dist(STR.pos(v), STR.pos(u)) <= SCV.SCV1_MATE_M and not any(
                STR.dist(STR.pos(v), STR.pos(f)) <= SCV.SCV1_MELEE_M for f in foes):
            out.add(v["id"])
    return out


def shun(sp, sa, st, u, r, live, old):
    """Spread.go: the walker's old shun rule; on a ride at free missiles a spear in the way does not end the ride when it
    is no danger: own foot pins it (twai_cavapproach.unfit), the rider is not at its front and the force check says yes
    (then the walker strikes its side or rear, the same blow as "the rear of the pinned enemy")."""
    if not r.get("loose") or not on(sa):
        return old

    def no(e):
        if not old(e):
            return False
        tac, now, own = sa.tac, st["tick"], sa.tac.own(st)
        if not CA.is_spear(tac, e) or CA.unfit(CA._mem(sp), tac, own, e, now):
            return True
        g = CR.off_front(e, STR.pos(u))
        if g is None or g < CA.CA_SIDE_DEG:
            return True
        t, go = r.setdefault("lo_go", {}).get(e["id"], (-99, False))
        if now - t >= LOOSE_CHECK_S:
            import twai_siegecav as SCV
            ms = (SCV._pinners(tac, st, [e]) | mates(sp, sa, st, u, r)) - {u["id"]}
            go = bool(SCV.FC.decide(tac, st, u, e, live, own, mates=tuple(sorted(ms)), who="SCV1")[0])
            r["lo_go"][e["id"]] = (now, go)
        return not go
    return no


def hold_s(sp, uid, old):
    """twai_siegecav.strike: how long a rider holds before the strike: LOOSE_HOLD_S while another rider is on its way to
    the same free missiles, else the old value."""
    r = sp.plan.get(uid) or {}
    if LOOSE_ON and r.get("loose") and any(x != uid and q.get("cav") and set(q["eids"]) & set(r["eids"])
                                           for x, q in sp.plan.items()):
        return max(old, LOOSE_HOLD_S)
    return old


def drop(sp, sa, st, u, r, by):
    """Spread.keep: True when a running ride at free missiles (r["loose"]) ends, a free spear came to their help. A rider
    that strikes or fights already goes on. Inside the city it lurks (SN4b record), outside SCV1's wait takes over."""
    if not r.get("loose") or not on(sa):
        return False
    tac, uid, now = sa.tac, u["id"], st["tick"]
    w = sp.walker.rec.get(uid) or {}
    t, live = by.get(w.get("eid")), list(by.values())
    if t is None or CR._busy(tac, st, u, t, w, live):
        return False
    h = helper(tac, tac.own(st), t, live, LOOSE_KEEP_M)
    if h is None:
        return False
    inside = tac.city.is_inside(u["x"], u["z"]) is True
    if inside and CA.CA_ON:
        CA._mem(sp)["lurk"][uid] = {"eid": t["id"], "since": now, "next": now + CA.CA_REPLAN_GAP_S,
                                    "pt": STR.pos(u), "kn": None}
    tac.log(LBL + "%s ends its ride at %s: free spear %s came to its help, %s" % (
        uid, t["id"], h["id"], "lurks" if inside else "waits outside"))
    return True


def _say(sa, key, now, text):
    said = sa.__dict__.setdefault("_scv1loose", {})
    if now - said.get(key, -99999) >= LOOSE_LOG_S or now < said.get(key, 0):
        said[key] = now
        sa.tac.log(LBL + text)
