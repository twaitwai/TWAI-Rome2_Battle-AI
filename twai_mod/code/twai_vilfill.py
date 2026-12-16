"""twai_vilfill.py - the village attack: late units fill the weakest gap, a 4th side for big masses (the VIL4d fix of
15.12., VIL sides step 4; the VIL4d package is twai_vilattr / twai_village), its own module and switches.

Why: game test 15.12. (session 20261215_012707, battle 2, Patavium, roman_minor_city_c): the village mass plan kept North 9,
East 10, Southeast 9 foot units. Southwest (way 219 m, bearing -115) lost on the walk term of the gap ranking and on the
3-gap limit, so the whole south-west was free. The late units A1.36 to A1.40 arrived one second after the plan and
twai_village._attack_plan sent every unplanned foot unit to the main gap (North), so all of them stood in the North fight.

Rules (all from stats, no new numbers about men):
1. late_gap (switch VIL4D_LATE_FILL_ON): an unplanned foot unit joins the planned attack gap where our own planned power
   is lowest against his holders there: ratio = own power of the gap's live group / (his known foot power within
   VIL1_QUIET_M of the gap, missiles at VIL4D_WEAK_MSL, plus the unit's own power so that an empty gap does not divide by
   0). Ratios within VIL4D_FILL_TIE of the lowest count as tied, the nearest by the walk round the outside (_walk_way,
   the legs of twai_vilring) wins. The pick stays in the plan (ap["want"]), so the next late unit sees it.
2. big mass (switch VIL4D_SIDES_ON): more foot units than 3 gaps x VIL4D_BIG_PER_GAP (8, chosen: the plan has no per-gap
   cap, VIL4D_PER_GAP = 2 is the minimum) allow a 4th gap (VIL4D_BIG_GAPS_MAX), only on a side with no gap yet (bearings
   VIL4D_SIDE_DEG apart) and an open way (the plan's way limit), so Southwest is no longer dropped only for the 3-gap limit.
   The ranking and the main gap stay as they were (the 4th is the best ranked free side).
3. BO2 (switch VIL4D_BO2_ON): a running BO2 swap (twai_blockswap) drops members whose group the village or fort plan owns
   (twai_village.plan_owned), like front2, mcover and pikewall do.
4. PHX1 (switch VIL4D_PHX_ON): while VIL1 leads a village attack, a general (GE4 home, normal general behaviour) is not
   a member of the phalanx block (twai_pikewall._sort): no one-unit block of a general round which LF1 levels the foot.
5. replan (switch VIL4D_REPLAN_ON, VIL4d fix 15.12., session 20261215_083702): the mass plan is made again, latched per reason,
   while the go has not been given: replan(tac, s, why) is the one callable for it. The first caller is the big mass:
   the plan was made with foot not above the big limit, late units pushed the foot over it (VIL4D_BIG_PER_GAP x
   VIL4D_BIG_GAPS), so the 4th side and the side keep (the lone far side) apply now (maybe_big). A later package may call
   replan from any event trigger (LATE1 reinforcements, a relief army, a lost general): the reason text goes to the log.
6. missile wait (switch VIL4B_WAIT_ON, VIL4b fix 15.12.): a VIL1 missile unit far from its stage spot does not walk alone
   ahead of its gap group: before the go it goes only as far as the own foot of its gap that is nearest to it (wait_spot),
   until the lead of the group is at the stage.
7. stuck unit (switch VIL4D_STUCK_ON, VIL4d fix 15.12. c, reworked 15.12. d, session 20261215_193043, roman_minor_city_c):
   after the go a foot unit of the plan outside the ring that cannot reach its way is dealt again like a late unit: it is
   more than VIL4D_STUCK_FAR_M from the point it walks to (the next ring leg, else its gap point), it has come no closer than
   VIL4D_STUCK_MOVE_M to it for VIL4D_STUCK_S (parked at the nearest reachable point, or the executor's E503R drift resends
   walk it back and forth: both show as no progress), and no enemy is in contact. It goes to the gap with the lowest
   own/his ratio (pick_rows) except the gap it could not reach, and a gap the ring has no open way to (VR.open_way); its way is
   the VIL4g ring legs anew. The tail goes first, one unit per step, so the next unit sees the new ratios. Per unit one look
   per VIL4D_STUCK_HOLD_S, and a gap it left is not a target again. NOT dealt again: a unit that PA1 holds behind own units
   ("PA1: holds ... (own)" in the executor status) and the units of an attrition queue, while they stand within
   VIL4D_STUCK_DEEP_M of their own gap point (owner 15.12.: the snake that waits in its gap street to come forward and relieve
   the tired unit is right; a bunch parked far away is not a queue), a unit in contact, a unit inside the ring or more than VIL1_THROUGH_M
   past the gate point of its gap and within VIL4D_STUCK_DEEP_M of it (no outside way out; the through latch itself is no reason: units at the mouth latch it).
   The executor's own drift record (twai_exec Executor.drift) cannot be read from here (no handle on the executor), so the
   progress test is the signal; both the parked and the drifting unit make no progress.
Never raises (old behaviour on any error).
"""
import sys

VIL4D_LATE_FILL_ON = True    # late foot unit to the gap with the lowest own power vs his holders (off: the main gap)
VIL4D_SIDES_ON = True        # big mass: a 4th gap and a smaller walk weight in the ranking
VIL4D_BO2_ON = True          # BO2 swap leaves village plan units alone
VIL4D_PHX_ON = True          # no PHX1 block of a general while VIL1 leads
VIL4D_SIDE_KEEP_ON = True    # VIL4d fix 15.12. (owner: several sides): the arrival prune keeps the only gap of a side of a big mass
VIL4D_REPLAN_ON = True       # VIL4d fix 15.12.: the mass plan is made again once when late units make the foot a big mass
VIL4B_WAIT_ON = True         # VIL4b fix 15.12.: a missile unit waits by the own foot of its gap before the group is at the stage
VIL4B_WAIT_FAR_M = 120.0     # chosen: a missile unit nearer than this to its stage spot is not held back
VIL4B_WAIT_READY_M = 45.0    # chosen (VIL1_READY_M 30 plus a step): the group is at its stage when its nearest foot is this close
VIL4D_STUCK_ON = True        # VIL4d fix 15.12. c (session 20261215_193043): a tail unit stuck behind own units in a street is dealt again
VIL4D_STUCK_S = 30.0         # chosen: no progress to the way point for this long (two PA1 hold rounds, 2 x PA1_WIDE_S 15 s)
VIL4D_STUCK_FAR_M = 50.0     # owner 15.12. d: only a unit more than this from the point it walks to can be stuck (not one at its gate)
VIL4D_STUCK_HOLD_S = 60.0    # chosen: 2 x VIL4D_STUCK_S, one look per unit per this time (no bounce, no log spam)
VIL4D_STUCK_DEEP_M = 150.0   # chosen: a unit this near its gap point and behind it (inside the street) has no way out; farther away it is no street unit
VIL4D_STUCK_MOVE_M = 5.0     # chosen: a few metres, below PA1_STAY_M 10 (a unit that came this much closer is not stuck)
VIL4D_STUCK_GRACE_S = 5.0    # chosen: a hold seen this long ago still counts (the status flips for a tick at a side change)
VIL4D_FILL_TIE = 1.10        # chosen: ratios within 10 % of the lowest are tied (the nearest by walk decides)
VIL4D_BIG_PER_GAP = 8        # chosen: gap capacity for the big-mass test (the plan has no cap; VIL4D_PER_GAP = 2 is a minimum)
VIL4D_BIG_GAPS = 3           # the gaps the capacity is counted over (VIL4D_GAPS_MAX of twai_village)
VIL4D_BIG_GAPS_MAX = 4       # chosen (owner question 3 open): a big mass may use this many gaps


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def big(n_foot):
    """True when the foot exceeds VIL4D_BIG_GAPS x VIL4D_BIG_PER_GAP units. Switch VIL4D_SIDES_ON."""
    return bool(VIL4D_SIDES_ON and n_foot > VIL4D_BIG_GAPS * VIL4D_BIG_PER_GAP)


def gaps_max(n, base, n_foot, n_ranked):
    """Gap limit for a side that has no gap yet: n (the plan's limit) plus one for a big mass once n reached base
    (VIL4D_GAPS_MAX), at most VIL4D_BIG_GAPS_MAX and the gaps of the map. The caller allows it on a free side only."""
    if big(n_foot) and n >= base:
        return min(VIL4D_BIG_GAPS_MAX, n_ranked, n + 1)
    return n


def _pw(V, tac, u):
    try:
        return max(float(V._power(tac, u) or 0.0), 1.0)
    except Exception:  # noqa
        return 1.0


def pick_rows(tac, s, ap, by_id, gl, his, u, m, skip=()):
    """(pick row, all rows) of the gap unit u would join: rows (own/his ratio, walk m, plan index, gap name) over the planned
    gaps not in skip; the pick is the lowest ratio, ties (VIL4D_FILL_TIE) by the shortest walk. None without a gap."""
    V = _V()
    pu = _pw(V, tac, u)
    rows, shut = [], []
    for k, name in enumerate(ap["gaps"]):
        if name in skip:
            continue
        g = gl[name]
        own = sum(_pw(V, tac, by_id[x]) for x in ap["want"].get(name, ()) if x in by_id)
        mel, msl = V.VA.holders(tac, his or [], g, V.VIL1_QUIET_M)
        hold = mel + V.VA.VIL4D_WEAK_MSL * msl
        row = (own / (hold + pu), V._walk_way(m, V._pos(u), g, V._stage_m(s, name)), k, name)
        # VIL4g fix 15.12. d: a gap the ring has no open way to from the unit (houses) is not offered, unless none is
        (rows if V.VR.open_way(tac, m, V._pos(u), V._add(g["pt"], g["out"], V._stage_m(s, name))) else shut).append(row)
    rows = rows or shut
    if not rows:
        return None
    low = min(r[0] for r in rows)
    tied = [r for r in rows if r[0] <= low * VIL4D_FILL_TIE + 1e-9]
    return min(tied, key=lambda r: (r[1], r[2])), rows


def _ratios(rows):
    return ", ".join("%s %.2f" % (r[3], r[0]) for r in rows)


def late_gap(tac, s, ap, by_id, gl, his, u, m):
    """Name of the planned gap an unplanned foot unit u joins (see the module text), or None (the caller: main gap).
    ap: the attack plan (gaps, want), by_id: live foot, gl: {gap name: gap}. Never raises."""
    try:
        if not VIL4D_LATE_FILL_ON or not ap.get("gaps"):
            return None
        pick, rows = pick_rows(tac, s, ap, by_id, gl, his, u, m)
        if len(rows) > 1:
            tac.log("VIL4d: %s joins %s (own/his %s, the lowest; walk %d m)" % (
                u["id"], pick[3], _ratios(rows), round(pick[1])))
        return pick[3]
    except Exception:  # noqa
        return None


def _hold_own(tac, uid):
    """True when the executor's status of the last step says PA1 holds the unit behind an own unit."""
    try:
        txt = str((getattr(tac, "ex_status", None) or {}).get(uid) or "")
        return txt.startswith("PA1: holds") and "(own)" in txt
    except Exception:  # noqa
        return False


def _walks_to(s, uid, g):
    """The point unit uid walks to: the next pending ring leg (VIL4g, s["rleg"]), else the gate point of its gap."""
    try:
        L = (s.get("rleg") or {}).get(uid)
        if L and L["i"] < len(L["pts"]):
            return tuple(L["pts"][L["i"]])
    except Exception:  # noqa
        pass
    return tuple(g["pt"])


def _queued(s, uid, gap):
    """True when uid stands in the attrition queue of its gap (the relief snake, s["va"])."""
    a = s.get("va") or {}
    return a.get("gap") == gap and uid in (a.get("order") or ())


def stuck(tac, st, s, ap, by_id, gl, his, m):
    """Rule 7: deals a foot unit that cannot reach its way again (one unit per step, the tail first). The plan ap is changed
    in place (ap["want"]). Returns the uid dealt again or None. Switch VIL4D_STUCK_ON. Never raises."""
    try:
        if not VIL4D_STUCK_ON or not s.get("go") or not ap or len(ap.get("gaps") or ()) < 2:
            return None
        V = _V()
        now = (st or {}).get("tick") or 0
        mem = s.setdefault("vf_stuck", {})
        for k in [k for k in mem if k not in by_id]:
            mem.pop(k, None)
        cm = V._contact() * 1.4
        cand = []
        for uid, u in by_id.items():
            gap = next((n for n, us in ap["want"].items() if uid in us), None)
            if gap is None:
                continue
            p, g = V._pos(u), gl[gap]
            tg = _walks_to(s, uid, g)
            d = V._d(p, tg)
            r = mem.setdefault(uid, {"gap": gap, "tg": tg, "mark": d, "t0": now, "hl": None, "re": None, "out": []})
            if _hold_own(tac, uid):
                r["hl"] = now
            queue = V._d(p, g["pt"]) <= VIL4D_STUCK_DEEP_M and (   # the queue is the one in its own gap street
                (r["hl"] is not None and now - r["hl"] <= VIL4D_STUCK_GRACE_S) or _queued(s, uid, gap))
            if (queue or r["gap"] != gap or V._d(tg, r["tg"]) > 1.0 or d <= VIL4D_STUCK_FAR_M or d <= r["mark"] - VIL4D_STUCK_MOVE_M
                    or V._nearest(u, his or [], within=cm) is not None):
                r.update(gap=gap, tg=tg, mark=d, t0=now)   # the queue, a new way point, near it, closer, in contact: the clock starts again
                continue
            if now - r["t0"] < VIL4D_STUCK_S or (r["re"] is not None and now - r["re"] < VIL4D_STUCK_HOLD_S):
                continue
            if m.is_inside(*p) or (V._d(p, g["pt"]) <= VIL4D_STUCK_DEEP_M and (p[0] - g["pt"][0]) * g["out"][0]
                                   + (p[1] - g["pt"][1]) * g["out"][1] < -V.VIL1_THROUGH_M):
                continue   # inside the ring or deeper than the gate zone in the street of its gap: no outside way to another gap
            cand.append((-V._d(p, g["pt"]), uid, gap))
        for _, uid, gap in sorted(cand):   # the farthest from its gap (the tail) first
            u, r = by_id[uid], mem[uid]
            r["re"] = now   # this look is the one of the hold time, moved or not
            ap2 = {"gaps": ap["gaps"], "want": {n: [x for x in us if x != uid] for n, us in ap["want"].items()}}
            res = pick_rows(tac, s, ap2, by_id, gl, his, u, m, skip=list(r["out"]) + [gap])   # not the gap it could not reach
            if res is None:
                continue
            new, held, far = res[0][3], now - r["t0"], V._d(V._pos(u), r["tg"])
            ap["want"][gap].remove(uid)
            ap["want"][new].append(uid)
            r["out"].append(gap)
            r.update(gap=new, tg=tuple(gl[new]["pt"]), mark=1e9, t0=now)
            s["through"].pop(uid, None)
            s.get("nowp", set()).discard(uid)
            s.get("rleg", {}).pop(uid, None)
            tac.log("VIL4d: %s cannot reach %s (no progress for %d s, %d m from its way point): re-dealt to %s (own/his %s; "
                    "walk %d m)" % (uid, gap, round(held), round(far), new, _ratios(res[1]), round(res[0][1])))
            return uid
        return None
    except Exception:  # noqa
        return None


def plan_unit(groups, uid):
    """True when unit uid sits in a group the village or fort plan owns (BO2 hook). Switch VIL4D_BO2_ON. Never raises."""
    try:
        if not VIL4D_BO2_ON:
            return False
        for g in groups or ():
            if uid in (g.get("units") or ()):
                return bool(_V().plan_owned(g))
        return False
    except Exception:  # noqa
        return False


def leads(tac, st):
    """True while VIL1 leads a village attack: the attack step published its gap groups within GE4H_STALE_S (twai_genhome)."""
    try:
        GH = sys.modules.get("twai_genhome") or __import__("twai_genhome")
        pub = GH.published(tac)
        now = st.get("tick") or 0
        return bool(GH._attacker(tac) and pub and pub.get("rows") and now - pub["tick"] <= GH.GE4H_STALE_S)
    except Exception:  # noqa
        return False


def general_free(tac, st, u):
    """PHX1 hook (twai_pikewall._sort): True when general u is no block member now (VIL1 leads, GE4 home). Switch
    VIL4D_PHX_ON. Never raises."""
    try:
        if not VIL4D_PHX_ON:
            return False
        GH = sys.modules.get("twai_genhome") or __import__("twai_genhome")
        return bool(GH.vil_skip(tac, st, u) and leads(tac, st))
    except Exception:  # noqa
        return False


def replan(tac, s, why, key=None, after_go=False):
    """Make the mass plan again: drops the attack plan (s["aplan"]) so that the next _attack_plan deals the gaps anew from
    where every unit stands. Latched per key (default: the reason text): one call per reason and battle. Not after the go
    unless after_go (the groups are marching). True when the plan was dropped (the reason goes to the log). Switch
    VIL4D_REPLAN_ON. Never raises."""
    try:
        if not VIL4D_REPLAN_ON or s.get("aplan") is None or (s.get("go") and not after_go):
            return False
        done = s.setdefault("vf_replan", set())
        key = key or why
        if key in done:
            return False
        done.add(key)
        s["aplan"] = None
        tac.log("VIL4d: the mass plan is made again: %s" % why)
        return True
    except Exception:  # noqa
        return False


def maybe_big(tac, s, ap, n_foot):
    """Hook of twai_village._attack_plan: the plan ap was made with a foot count not above the big limit, now it is above:
    replan once. ap["big"] holds the test of the plan's own moment. True when the plan was dropped."""
    try:
        if ap is None or ap.get("big") is None:
            return False
        if ap["big"] or not big(n_foot):
            return False
        return replan(tac, s, "%d foot units now, over %d: the 4th side and the far sides stay open" % (
            n_foot, VIL4D_BIG_GAPS * VIL4D_BIG_PER_GAP), key="big")
    except Exception:  # noqa
        return False


def wait_spot(tac, s, u, g, us, spot, stage_pt):
    """VIL4b fix 15.12.: where a missile unit u of gap g (foot units us) goes before the go. spot: its old stage spot,
    stage_pt: the gap's stage point. The old spot when the unit is near it, the group is at its stage (the nearest foot
    within VIL4B_WAIT_READY_M), the group has no foot or the switch is off; else the position of the own foot nearest to u
    (it never walks ahead of its group). Never raises."""
    try:
        V = _V()
        if not VIL4B_WAIT_ON or s.get("go") or not us:
            return spot
        pu = V._pos(u)
        if V._d(pu, spot) <= VIL4B_WAIT_FAR_M:
            return spot
        if min(V._d(V._pos(x), stage_pt) for x in us) <= VIL4B_WAIT_READY_M:
            return spot
        near = min(us, key=lambda x: (V._d(V._pos(x), pu), x["id"]))
        return tuple(V._pos(near))
    except Exception:  # noqa
        return spot
