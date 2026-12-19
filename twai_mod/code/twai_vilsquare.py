"""twai_vilsquare.py - VIL4e: a village defence with too few holders for its gaps holds the street entries of the square.

Why: game test 20261207_011840 battle C (the AI defends a village, roman_minor_city_c, 4 units against 12): VIL1 had
4 units for 6 gaps, so 4 gaps stood open ("hold check no", G1733-1734), and the holders stood far apart at the edge of
the village. Owner: "It should have stood and, as in the other town, found and blocked the smallest possible number
of street accesses at the square." Owner rule settlement.5: fall back street by street to the square without being
encircled; fight to the end, no withdraw. The orchestrator confirmed the rule under the owner's mandate (07.12.).

Rule (VIL1 defence in "hold" mode only, src VIL1: FORT1 is left out, a fort has no houses):
- Trigger: fewer live gap holders than gaps, or the hold check of those holders fails. The holders are VIL1's own
  gap holder plan (twai_village.assign_holders / s["hplan"]: pikes, hoplites, spears, swords; VIL1's spare does NOT
  count) plus the units Claude posted at a gap (a valid VIL2j move directive ending within VIL4E_POST_M of the gap).
  Fix 07.12. (critic H2, owner decision through the orchestrator): re-checked every VIL4E_RECHECK_S, not decided once;
  the switch is one-way (never back to the gaps in the same battle, no flip-flop) and logs one "VIL4e:" line. The
  memory is keyed to the village model; the one-way latch survives a new model.
- Fix 07.12. (critic M1): a new or replacement entry holder is never taken out of melee (no enemy within 1.4 x CONTACT):
  with no free holder out of contact the entry stays open (logged once) until one is free; a holder or reserve unit in
  contact keeps fighting its enemy instead of walking to its entry or the capture point.
- Fix 07.12. (critic M2): a unit Claude posted (VIL2j move directive, valid) at a gap or a square entry counts as the
  holder of that gap or entry; VIL4e never sends it elsewhere while the directive holds (the directive leads, its time
  stays); in square mode a Claude gap holder keeps its gap and the entries are filled by the others.
- The entries: SHR1's mouth finder (twai_cityshrink.mouths, reused with the village model as the street net): the
  streets that end on the square knot. SB2's way search (twai_chokepick.ways: all ways from every gap's entry knot to
  the square knot at most SB2_LEN_TOL longer than the fastest) keeps only the entries the ways of the gaps end through
  and ranks them by the threat on their gaps (twai_village._threat). Used only when there are fewer entries than gaps
  (on all 28 minor maps: 2 to 6 entries for 5 to 12 gaps).
- Each entry holder stands where its street crosses SB2_SQUARE_M (60 m) round the capture point, VIL1_HOLD_IN_M inside,
  facing out along the street; it fights an enemy in contact within VIL1_FIGHT_M of its slot (no chase out). One holder
  per entry, the best holder on the most threatened entry; sticky; a fallen holder's entry gets the best spare. More
  entries than holders: the most threatened are held, the rest stays open (logged).
- Missiles stand VIL1_MISSILE_BACK_M behind the holders inside the square (round robin over the held entries) and shoot
  (twai_village._shoot_or_stand); the spare melee foot (reserve) and the riders wait at the capture point and attack an
  enemy inside the square (riders after VIL3's force check) or help a holder outnumbered in its fight; the general
  stands at the capture point. No withdraw.
Group names keep VIL1's prefix and claims (VIL3 holds them, the ARB row "VIL1 "): "hold square <street> <uid>",
"missiles square <uid>", "reserve <uid>", "riders <uid>", "general <uid>". Log prefix "VIL4e:". Memory in VIL1's state
(key "vil4e"). Switch VIL4E_ON. Never raises: on an error VIL1's gap holders lead (logged once)."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

import twai_strength as STR1M   # STR1 fix 09.12.

VIL4E_ON = True          # owner 17.11.: new switches default ON (only better: see test_twai_vil4e)
LBL = "VIL4e: "
VIL4E_RECHECK_S = 5      # critic H2 fix 07.12.: the trigger is re-checked every 5 s: a fallen gap holder is seen within
#                          5 s (his foot needs 20 s or more from a gap to the square), and at most one check per 5 s
VIL4E_POST_M = 40.0      # guessed: a Claude post (VIL2j move) ending this close to a gap point or entry slot holds it
VIL4E_CONTACT_K = 1.4    # M1: a unit with an enemy within this x CONTACT is in contact (VIL1's own fight distance)
# critic round 2 fixes 07.12. (orchestrator for the owner):
VIL4E_FREE_ON = True     # H1: reserve, riders, general and square missiles go out as free single points (the executor's
VIL4E_RING_M = 20.0      # resolve_overlaps shifted them 70-175 m out); reserve and riders on sticky slots of this ring
#                          (at most 25 m) round the capture point, the general on the point
VIL4E_PRESENT_ON = True  # H2(b) + H3: the re-check counts a planned gap holder only while it is at its gap, and
VIL4E_AT_GAP_M = 40.0    # switches on a breach; "at its gap" = this close to the gap point or fighting there
VIL4E_WAY_S = 20.0       # a holder on its way counts for its walk time (json speed_run) plus this, then it is missing
VIL4E_KEEP_ON = True     # L0: a square missile unit keeps last tick's target within VIL4B_KEEP_K x range
VIL4E_POST_END_ON = True   # M1: at the switch a Claude gap post this far from every other holder's place ends and
VIL4E_ORDER_ON = True    # 08.12. fix: entries are blocked in the order he can reach them (street way / speed), see order()
VIL4E_ORDER_S = 5.0      # guessed: the arrival times are recomputed at most this often (one street-net search per foe)
VIL4E_ORDER_HYST_S = 8.0   # guessed: two entries swap places only when the later one is this much earlier (no flip-flop)
VIL4E_PICK_S = 6.0       # guessed: holders whose walk to the entry differs by less than this count as equally near
VIL4E_POST_END_M = 100.0   # Claude is asked again ("Plan task broken", the PT1 path; level easy has no Claude posts)
VIL4E_FACE_ON = True     # 08.12. fix (2): waiting units face his missiles (shields), else his earliest arrival street
VIL4E_FACE_THREAT_ON = True   # owner 08.12.: in contact or a charge closing in: face it first (no hysteresis); his missiles
#                               only within their own range of the unit or its spot
VIL4E_FACE_DEG = 30.0    # guessed: a waiting unit turns only when the new face is this many degrees off its last one
VIL4E_FACE_S = 4.0       # guessed: and at most once per this many seconds (no turning back and forth)
VIL4E_HELP_ON = True     # fix 09.12. (owner game test 20261209_010139), power from stats (twai_strength.ratio_power):
#   (4) an inside foe already held by VIL4E_HELP_K x its power of own units within contact is no target of a further
#   foot reserve (A1.2 left the Northwest fight for E1.2, which six own units already fought); (1) an entry whose
#   arriving foe (his arrival, within VIL4E_FIT_S) has over 1 / VIL4E_FIT_K x its holder's power gets free foot beside
#   the holder before contact (a 27-man town guard held the East street alone). Off: the old reserve rule
VIL4E_REACH_ON = True    # VIL7 (owner 17.12., game test 20261217_134551): the entry holder is picked by reach (street way against his
#   arrival at the entry), then by class: A1.2 was sent 240 m to the West street he reached 18 s later than E1.7
VIL4E_CITY7_ON = True    # VIL7 (owner 17.12. Q1): the square only when a hot block fell or wavers (city.7, SHR1), at the start only
VIL4E_FEW_K = 0.5        #   with clearly too few holders: live gap holders (walking ones too) under this share of the hot posts
VIL4E_LINE_PAST_M = 30.0 # VIL7 (Q2): his foot this much nearer the plaza than the middle line has passed it (Z13z9 "past")
VIL4E_COVER_ON = True    # VIL7 (owner 17.12.): cover of the fall back: the strongest holder in contact stays as rear guard (Z13z9 rule),
VIL4E_CHASE_M = 60.0     #   a foe this near an own holder that still walks to its entry is a chaser
VIL4E_COVER_S = 60.0     #   square missiles shoot the foe that chases an own unit on its way to its entry, this long after the latch
VIL4E_HELP_K = 1.2       # guessed: own power within contact of an inside foe (x his) that counts as enough there
VIL4E_FIT_S = 40.0       # guessed (H4's reach R2_REACH_S): his arrival this soon makes an entry's holder fit check
VIL4E_FIT_K = 0.5        # guessed: a holder under this share of the arriving foe's power is too weak (the 27-man town
#                          guard against a full unit); the helpers fill it up to at least even


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def _vdf():
    return sys.modules.get("twai_vildef") or __import__("twai_vildef")   # VIL4h: lend, general side step and hammer


def _cp():
    return sys.modules.get("twai_chokepick") or __import__("twai_chokepick")


def _shr():
    return sys.modules.get("twai_cityshrink") or __import__("twai_cityshrink")


def _mem(s, m=None):
    v = s.get("vil4e")
    if v is None or (m is not None and v.get("m") not in (None, id(m))):
        v = s["vil4e"] = {"on": False, "next": None, "entries": None, "hold": {}, "err": False, "m": None,
                          "open": set()}
        v["on"] = bool(s.get("vil4e_latch"))   # one-way per battle: a new model keeps the square mode
    if m is not None:
        v["m"] = id(m)
    return v


def _contact(u, foes):
    """M1: True when an enemy stands within VIL4E_CONTACT_K x CONTACT of u (VIL1's fight distance)."""
    V = _V()
    cm = V._contact() * VIL4E_CONTACT_K
    return any(V._d(V._pos(e), V._pos(u)) < cm for e in foes or ())


def posts(tac, st, m, ents=None):
    """M2: {uid: ("gap", gap name) or ("entry", entry e)} of the living units Claude posted with a valid VIL2j move
    directive (tac.directives: uid -> (directive, valid until, issued)) that ends within VIL4E_POST_M of a gap point
    or (ents given) of a square entry slot. Never raises."""
    V = _V()
    out = {}
    try:
        by = st.get("by_id") or {u["id"]: u for u in st.get("units") or []}
        now = st.get("tick") or 0
        for uid, rec in list((getattr(tac, "directives", None) or {}).items()):
            d = rec[0] if isinstance(rec, tuple) else rec
            until = rec[1] if isinstance(rec, tuple) and len(rec) > 1 else None
            u = by.get(uid)
            if (not isinstance(d, dict) or not d.get("vil2j") or d.get("action") != "move" or u is None
                    or not V._alive(u) or d.get("x") is None or d.get("z") is None
                    or (until is not None and now > until)):
                continue
            p = (float(d["x"]), float(d["z"]))
            best = [(V._d(p, x["slot"]), "entry", x["e"]) for x in ents or ()]
            best += [(V._d(p, g["pt"]), "gap", g["name"]) for g in m.gaps]
            dd, kind, key = min(best, key=lambda r: r[0]) if best else (1e9, None, None)
            if dd <= VIL4E_POST_M:
                out[uid] = (kind, key)
    except Exception:  # noqa
        return out
    return out


def _holder_gaps(tac, st, s, m, free):
    """[(unit, gap name)] of VIL1's own live gap holder plan (s["hplan"]; before VIL1's first plan the plan
    twai_village.assign_holders builds from the free units), VIL1's spare not in it."""
    V = _V()
    by = st.get("by_id") or {u["id"]: u for u in st.get("units") or []}
    hp = s.get("hplan")
    if hp is None:
        _r, plan, _rest = V.assign_holders(tac, st, m.gaps, free, s)
        return V._vt6().hot_pairs(tac, s, [(u, k) for k, v in plan.items() for u in v])   # VIL6: hot posts only
    return V._vt6().hot_pairs(tac, s, [(by[x], k) for k, v in hp["plan"].items() for x in v if x in by and V._alive(by[x])])


def gap_holders(tac, st, s, m, free, foes=None, now=None, away=None):
    """H2: the live gap holders the trigger counts: VIL1's own holder plan (dead or routing ones dropped), VIL1's spare
    NOT counted, plus the units Claude posted at a gap (M2). Round 2 H2(b) (foes and now given, VIL4E_PRESENT_ON): a
    planned holder counts only while present at its gap (_present); the missing ones go to the list away."""
    V = _V()
    by = st.get("by_id") or {u["id"]: u for u in st.get("units") or []}
    us = []
    for u, k in _holder_gaps(tac, st, s, m, free):
        if foes is None or not VIL4E_PRESENT_ON or _present(tac, s, m, u, k, foes, now):
            us.append(u)
        elif away is not None:
            away.append((u, k))
    ids = {u["id"] for u in us} | {u["id"] for u, _k in away or ()}
    us += [by[x] for x, (kind, _k) in sorted(posts(tac, st, m).items()) if kind == "gap" and x not in ids]
    return us


def _present(tac, s, m, u, gap, foes, now):
    """H2(b): True while the planned holder u stands within VIL4E_AT_GAP_M of its gap point or fights there (VIL1's
    gap fight), or is on its way for at most its walk time (distance when first seen away / json speed_run, else
    VIL4D_WALK_MPS) plus VIL4E_WAY_S; after that it counts as missing (ALN1 or anything else keeps it away)."""
    V = _V()
    way = _mem(s).setdefault("way", {})
    g = V.post_of(s, m, gap)   # VIL6b: a street block; VIL8: the moved post
    if g is None:
        return True
    dd = V._d(V._pos(u), g["pt"])
    if dd <= VIL4E_AT_GAP_M or V.gap_fight(u, g, foes) is not None:
        way.pop(u["id"], None)
        return True
    w = way.get(u["id"])
    if w is None or w[0] != gap:
        sp = (sys.modules.get("twai_noretreat") or __import__("twai_noretreat")).speed(tac, u) or V.VIL4D_WALK_MPS
        w = way[u["id"]] = (gap, (now or 0) + dd / max(0.5, sp) + VIL4E_WAY_S)
    return (now or 0) <= w[1]


def breach(tac, m, foes, free=(), holders=()):
    """H3: (his foot inside the ring past the gap line toward the square, their power, the free reserve's power) when
    that power exceeds the power of VIL1's free reserve (free melee foot that holds no gap; a lone unit the reserve
    can take does not switch), else None. "Past the gap line" is VIL1's own inside test (twai_village.inside_foes);
    "toward the square": nearer the capture point than its nearest gap point."""
    V = _V()
    ins = passed(tac, m, foes)
    if not ins:
        return None
    hid = {u["id"] for u in holders}
    res = [u for u in free if u["id"] not in hid and not V._is_cav(tac, u) and not V._is_general(tac, u)
           and V._role(tac, u) not in V.MISSILE_FOOT + ("artillery", "elephant", "chariot")]
    hp, rp = sum(V._power(tac, e) for e in ins), sum(V._power(tac, u) for u in res)
    return (ins, hp, rp) if hp > rp else None


def passed(tac, m, foes):
    """H3: his foot units inside the ring past the gap line and nearer the capture point than their nearest gap."""
    V = _V()
    out = []
    for e in V.inside_foes(m, foes, tac):
        if V._is_cav(tac, e) or not m.gaps:
            continue
        g = min(m.gaps, key=lambda x: V._d(V._pos(e), x["pt"]))
        if V._d(V._pos(e), m.plaza) < V._d(g["pt"], m.plaza):
            out.append(e)
    return out


def passed_gaps(tac, s, m, foes):
    """H3: {gap name} his foot already passed (the nearest gap of each unit of passed()); VIL1's spare does not refill
    such a gap (it stays in the reserve that answers the enemy inside). Empty with VIL4E_PRESENT_ON off, FORT1."""
    V = _V()
    if not (VIL4E_ON and VIL4E_PRESENT_ON) or V._src(s) != V.SRC:
        return set()
    try:
        return {min(m.gaps, key=lambda x: V._d(V._pos(e), x["pt"]))["name"] for e in passed(tac, m, foes)}
    except Exception:  # noqa
        return set()


def _cross(pts, c, r):
    """First point of the polyline pts (from the square outwards) at distance r from c, interpolated; None if the
    line never leaves the circle."""
    V = _V()
    for a, b in zip(pts, pts[1:]):
        da, db = V._d(a, c), V._d(b, c)
        if da < r <= db:
            k = (r - da) / (db - da) if db > da else 0.0
            return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
    return None


def entries(tac, st, s, m):
    """[{"e", "name", "slot", "face", "gaps", "ways"}] of the square's street entries the gaps' ways end through,
    most threatened first; [] when the net gives no entry. Cached per battle (the net does not change)."""
    v = _mem(s, m)
    if v["entries"] is not None:
        return v["entries"]
    V, CP, SH = _V(), _cp(), _shr()
    S = V._S()
    n0 = SH._sq_node(tac, m)
    out = []
    if n0 is not None:
        ms = {x["e"]: x for x in SH.mouths(tac, st, [], c=m)}
        edges = {e["id"]: e for e in list(m.streets) + list(m.links)}
        use, nways, noway = {}, {}, []
        for g in m.gaps:
            got = False
            for i in g["nodes"]:
                for _L, w in CP.ways(m, i, n0):
                    if w and w[-1]["id"] in ms:
                        use.setdefault(w[-1]["id"], set()).add(g["name"])
                        nways[w[-1]["id"]] = nways.get(w[-1]["id"], 0) + 1
                        got = True
            if not got:
                noway.append(g["name"])
        sq = tuple(m.nodes[n0]["c"])
        R = CP.SB2_SQUARE_M
        his = V._his(st, tac)
        gl = {g["name"]: g for g in m.gaps}
        for eid, gaps in use.items():
            x = ms[eid]
            pts = [sq] + CP._poly(m, [dict(edges[eid], frm=n0, to=x["n"])]) + [tuple(m.nodes[x["n"]]["c"])]
            p = _cross(pts, m.plaza, R) or x["pt"]
            out_v = V._norm(p[0] - m.plaza[0], p[1] - m.plaza[1])
            slot = V._add(p, out_v, -V.VIL1_HOLD_IN_M)
            far = _cross(pts, m.plaza, R + 40.0) or x["face"]
            nm = S.NAME8[S._dir_idx(slot[0] - m.plaza[0], slot[1] - m.plaza[1])] + " street"
            out.append({"e": eid, "name": nm, "slot": slot, "face": tuple(far), "out": out_v, "w": x["w"],
                        "gaps": sorted(gaps), "ways": nways[eid],
                        "threat": sum(V._threat(tac, his, gl[k]) for k in gaps)})
        out.sort(key=lambda x: (-x["threat"], -len(x["gaps"]), x["e"]))
        seen = {}
        for x in out:   # two entries in the same direction: "West street 1", "West street 2"
            seen[x["name"]] = seen.get(x["name"], 0) + 1
        cnt = {}
        for x in out:
            if seen[x["name"]] > 1:
                cnt[x["name"]] = cnt.get(x["name"], 0) + 1
                x["name"] = "%s %d" % (x["name"], cnt[x["name"]])
        if noway:
            tac.log(LBL + "no street way from %s to the square (open ground?)" % ", ".join(noway))
    v["entries"] = out
    return out


def order(tac, st, s, m, ents, foes, now):
    """08.12. fix: the entries sorted by his arrival, earliest first. Time of an entry = the shortest street-net way
    (twai_streets.path, as SHR1 mouths) from his nearest non-routing foe to the square, ending through this entry, at
    that foe's json speed. Entries no foe reaches come last (threat order). Hysteresis: the last order stays unless a
    later entry is VIL4E_ORDER_HYST_S earlier. Logs the order when it changes. Never raises."""
    if not VIL4E_ORDER_ON or len(ents) < 2:
        return ents
    v = _mem(s, m)
    try:
        if v.get("ord_t") is not None and now is not None and now < v["ord_t"]:
            times = v["times"]
        else:
            import twai_streets as STR
            import twai_streetcav as SC
            V = _V()
            n0 = _shr()._sq_node(tac, m)
            times, who = {}, {}
            for f in foes:
                if f.get("routing") or n0 is None:
                    continue
                k, src = SC._src(m, V._pos(f))
                r = STR.path(m, src, n0) if src else None
                if not r or not r[1]:
                    continue
                t = r[0] / V._speed(tac, f)
                eid = r[1][-1]["id"]
                if t < times.get(eid, 1e18):
                    times[eid], who[eid] = t, f["id"]
            v["times"], v["who"] = times, who
            v["ord_t"] = (now or 0) + VIL4E_ORDER_S
        big = 1e9
        tt = lambda x: times.get(x["e"], big)
        byid = {x["e"]: x for x in ents}
        prev = [e for e in v.get("order", []) if e in byid]
        if not prev:
            cur = sorted(ents, key=tt)   # stable: equal times keep the threat order
        else:
            cur = [byid[e] for e in prev] + [x for x in ents if x["e"] not in prev]
            moved = True
            while moved:
                moved = False
                for i in range(len(cur) - 1):
                    a, b = tt(cur[i]), tt(cur[i + 1])
                    if b < big and (a >= big or b + VIL4E_ORDER_HYST_S < a):
                        cur[i], cur[i + 1] = cur[i + 1], cur[i]
                        moved = True
        ids = [x["e"] for x in cur]
        if ids != v.get("order"):
            v["order"] = ids
            tac.log(LBL + "entry order by his arrival: " + ", ".join(
                "%s %s" % (x["name"], ("%d s (%s)" % (round(tt(x)), v["who"][x["e"]])) if tt(x) < big else "no way")
                for x in cur))
        return cur
    except Exception as ex:  # noqa
        if not v.get("ord_err"):
            v["ord_err"] = True
            tac.log(LBL + "entry order error %s: %s (threat order)" % (type(ex).__name__, ex))
        return ents


def _pick(tac, pool, x, rank, s=None):
    """The holder for entry x, removed from pool: the best holder class first (VIL1's rank), among those the one
    that reaches the entry slot earliest (own json speed); switch off: the first of the pool.
    VIL7 (VIL4E_REACH_ON, s given): first the holders whose street way to the slot is shorter than his arrival at the entry
    (order() times), then the class as before; none can be there first: the nearest one."""
    if not VIL4E_ORDER_ON:
        return pool.pop(0)
    V = _V()
    if VIL4E_REACH_ON and s is not None:
        try:
            m, v = s.get("model"), _mem(s)
            vt = V._vt6()
            tw = {u["id"]: vt.street_m(m, V._pos(u), x["slot"]) / V._speed(tac, u) for u in pool} if m is not None else {}
            his = (v.get("times") or {}).get(x["e"])
            if tw:
                ok = [u for u in pool if his is None or tw[u["id"]] <= his]
                if his is not None and not ok:
                    u = min(pool, key=lambda u: (tw[u["id"]], rank(u)))
                    pool.remove(u)
                    tac.log(LBL + "%s is the nearest holder for the %s: there in %d s, he in %d s (none is there first)" % (
                        u["id"], x["name"], round(tw[u["id"]]), round(his)))
                    return u
                if ok and len(ok) < len(pool):
                    best = V.holder_rank(tac, ok[0])
                    c = [u for u in ok if V.holder_rank(tac, u) == best]
                    t0 = min(tw[u["id"]] for u in c)
                    u = min([u for u in c if tw[u["id"]] <= t0 + VIL4E_PICK_S], key=rank)
                    pool.remove(u)
                    tac.log(LBL + "%s holds the %s: there in %d s before him in %d s" % (
                        u["id"], x["name"], round(tw[u["id"]]), round(his)))
                    return u
        except Exception:  # noqa: BLE001
            pass
    best = V.holder_rank(tac, pool[0])
    c = [u for u in pool if V.holder_rank(tac, u) == best]
    w = {u["id"]: V._d(V._pos(u), x["slot"]) / V._speed(tac, u) for u in c}
    t0 = min(w.values())
    u = min([u for u in c if w[u["id"]] <= t0 + VIL4E_PICK_S], key=rank)   # near-equal walks: the stronger holder
    pool.remove(u)
    return u


def _plan(tac, st, s, ents, holders, foes=(), posted=()):
    """Sticky {uid: entry e}: every entry one holder, the best holder on the most threatened entry. M1: a new holder
    is never taken out of contact (the entry waits, logged once); M2: an entry Claude posted a unit at (posted) is held."""
    V = _V()
    v = _mem(s)
    v.setdefault("open", set())
    rank = lambda u: (V.holder_rank(tac, u), -V._power(tac, u), u["id"])
    ids = {u["id"] for u in holders}
    ids |= _vdf().keep(tac, st, v, ids, holders, foes)   # VIL4h (b): a lent holder keeps its entry until recalled
    hold = {uid: e for uid, e in v["hold"].items() if uid in ids and e not in posted}
    for uid in set(v["hold"]) - set(hold) - ids:
        tac.log(LBL + "the holder %s of the %s is gone" % (uid, next((x["name"] for x in ents if x["e"] == v["hold"][uid]),
                                                                      "entry")))
    pool = sorted([u for u in holders if u["id"] not in hold and not _contact(u, foes)], key=rank)
    for x in ents:
        if x["e"] in hold.values() or x["e"] in posted:
            v["open"].discard(x["e"])
        elif pool:
            hold[_pick(tac, pool, x, rank, s).get("id")] = x["e"]
            v["open"].discard(x["e"])
        elif x["e"] not in v["open"] and any(u["id"] not in hold for u in holders):
            v["open"].add(x["e"])
            tac.log(LBL + "the %s stays open: every free holder is in contact (none is taken out of melee)" % x["name"])
    v["hold"] = hold
    return hold


def _fallen(tac, st, s, m, post_names):
    """VIL7 (Q1, city.7 and SHR1): text when a block of the posts fell (every holder gone, recorded by VIL6's fell()) or
    wavers (a holder routs or is at H1 level SHR1_WAVER or worse), else None."""
    v6 = s.get("vil6") or {}
    names = set(post_names)
    hp, by, h1 = s.get("hplan"), st.get("by_id") or {}, getattr(tac, "h1", None)
    fell = set(k for k in (v6.get("fell") or {}) if k in names)
    for k in names:   # every planned holder is dead before the plan was filtered (VIL1 filters it every tick)
        ids = ((hp or {}).get("plan") or {}).get(k) or ()
        if ids and not any(by.get(x) is not None and _V()._alive(by[x]) for x in ids):
            fell.add(k)
    if fell:
        return "the block at the %s fell" % ", ".join(sorted(fell))
    lvl = _shr().SHR1_WAVER
    for k in sorted(names):
        for x in ((hp or {}).get("plan") or {}).get(k, ()):
            u = by.get(x)
            if u is not None and (u.get("routing") or (h1 is not None and (h1.level(x) or 0) >= lvl)):
                return "the holder %s of the %s %s" % (x, k, "routs" if u.get("routing") else "wavers")
    return None


def _city7(tac, st, s, m, v, foes, gh, away, br, ng, now):
    """VIL7 (VIL4E_CITY7_ON, owner 17.12. Q1 and Q2): True = hold the square's street entries now, False = the gaps (blocks,
    the middle line) stay. As in the city (city.7, SHR1): a hot block that fell or wavers (or the breach) sends the defence
    back, first to ONE middle line on the trunk where his ways merge (Z13z9 fallback_line, through twai_vilcity.scope; stage
    "line"), then to the square when the line falls, wavers or is passed; at once to the square when the melee units are
    fewer and the power ratio is under SHR1_RATIO (SHR1) or no usable line exists. At the start only clearly too few holders
    (live gap holders, walking ones too, under VIL4E_FEW_K x the hot posts) go straight to the square."""
    V = _V()
    vt, v6 = V._vt6(), s.get("vil6") or {}
    ln = v6.get("line")
    if ln:   # stage line
        why = _fallen(tac, st, s, m, [ln["name"]])
        if why is None:
            pa = [e for e in foes if not e.get("routing") and not V._is_cav(tac, e) and m.is_inside(*V._pos(e)) is True
                  and V._d(V._pos(e), m.plaza) + VIL4E_LINE_PAST_M < V._d(ln["pt"], m.plaza)]
            if pa:
                why = "his foot %s is past the line" % ", ".join(e["id"] for e in pa)
        if why is not None:
            v["why7"] = "the middle line at the %s gives way (%s)" % (ln["name"], why)
        return why is not None
    ev = _fallen(tac, st, s, m, v6.get("posts") or ()) or (
        "breach: his foot %s is inside past the gaps" % ", ".join(e["id"] for e in br[0]) if br is not None else None)
    few = len(gh) + len(away) < VIL4E_FEW_K * ng
    if ev is None:
        if few:
            v["why7"] = "too few holders for the gaps (clearly too few at the start: %d live gap holders for %d hot posts)" % (len(gh) + len(away), ng)
        return few
    own, foe, r = _shr().numbers(tac, st)
    if own < foe and r < _shr().SHR1_RATIO:
        v["why7"] = "%s; %d against %d melee units, power ratio %.2f (under %.1f): the square at once (SHR1)" % (
            ev, own, foe, r, _shr().SHR1_RATIO)
        return True
    if vt.line(tac, st, s, m, foes, ev):
        return False
    v["why7"] = "%s, no middle line fits" % ev
    return True


def groups(tac, st, s, m, foes, used, now, free):
    """Hook twai_village._defend (hold mode, after the free units): VIL1's groups for the square entries, or None
    (switch off, FORT1, no trigger, no usable entries: VIL1's gap holders lead). Never raises."""
    if not VIL4E_ON:
        return None
    V = _V()
    if V._src(s) != V.SRC:
        return None
    v = _mem(s, m)
    try:
        free = _vdf().not_resting(tac, free)   # VIL4h (b): a relieved unit pulling back to rest is not taken again
        holders = [u for u in free if V.holder_rank(tac, u) is not None]
        if not v["on"]:
            if v["next"] is not None and now < v["next"]:   # H2 fix: re-checked every VIL4E_RECHECK_S
                return None
            v["next"] = now + VIL4E_RECHECK_S
            away = []
            gh = gap_holders(tac, st, s, m, free, foes, now, away)   # round 2 H2(b): present holders only
            ok, why = V.hold_check(tac, st, m.gaps, gh)
            br = breach(tac, m, foes, free, gh + [u for u, _k in away]) if VIL4E_PRESENT_ON else None   # H3
            ng = len(V._vt6().only_hot(tac, m.gaps))   # VIL6: his hot gaps (their street blocks) are the ones to hold
            if VIL4E_CITY7_ON:
                if not _city7(tac, st, s, m, v, foes, gh, away, br, ng, now):   # VIL7: city.7 / SHR1 trigger, middle line (Q1, Q2)
                    return None
            elif len(gh) >= ng and ok and br is None:
                return None
            ents = V._vt6().hot_entries(tac, s, entries(tac, st, s, m))   # VIL6b: the entries of the hot ways
            if not ents or len(ents) >= len(m.gaps):
                return None
            v["on"] = s["vil4e_latch"] = True   # one-way: never back to the gaps in this battle (no flip-flop)
            v["cover_t"] = now   # VIL7: the fall back starts now (VIL4E_COVER_ON)
            txt = "; ".join("%s at (%d, %d) %d m from the centre, from %s" % (
                x["name"], round(x["slot"][0]), round(x["slot"][1]), round(V._d(x["slot"], m.plaza)),
                ", ".join(x["gaps"])) for x in ents)
            aw = (" (away from their gap too long: %s)" % ", ".join("%s %s %d m" % (u["id"], k, round(V._d(
                V._pos(u), (V.post_of(s, m, k) or {"pt": m.plaza})["pt"]))) for u, k in away)) if away else ""   # VIL8
            if v.get("why7"):   # VIL7: the city.7 / SHR1 trigger, the middle line gave way
                tac.log(LBL + "%s: hold the %d street entr%s of the square instead (settlement.5, no withdraw): %s" % (
                    v.pop("why7"), len(ents), "y" if len(ents) == 1 else "ies", txt))
            elif len(gh) >= ng and ok and br is not None:
                tac.log(LBL + "breach: his foot %s (power %d) is inside the village past the gaps, more than the free "
                        "reserve (power %d), while the gap holders still stand: hold the %d street entr%s of the "
                        "square instead (settlement.5, no withdraw): %s" % (", ".join(e["id"] for e in br[0]), br[1],
                                                                           br[2], len(ents), "y" if len(ents) == 1
                                                                           else "ies", txt))
            else:
                tac.log(LBL + "too few holders for the gaps (%d live gap holders%s, VIL1's spare not counted, %d gaps; "
                        "hold check %s: %s): hold the %d street entr%s of the square instead (settlement.5, no "
                        "withdraw): %s" % (len(gh), aw, ng, "yes" if ok else "no", why, len(ents),
                                           "y" if len(ents) == 1 else "ies", txt))
            _end_far_posts(tac, st, m, ents)   # round 2 M1
        return _orders(tac, st, s, m, foes, used, now, free, holders, V._vt6().hot_entries(tac, s, entries(tac, st, s, m)))
    except Exception as ex:  # noqa
        if not v["err"]:
            v["err"] = True
            tac.log(LBL + "error %s: %s (VIL1's gap holders lead)" % (type(ex).__name__, ex))
        v["on"] = s["vil4e_latch"] = False   # VIL7 fault 2: latch and on stay together (the check runs again)
        return None


def _end_far_posts(tac, st, m, ents):
    """Round 2 M1 (at the switch): a Claude gap post (VIL2j) farther than VIL4E_POST_END_M from every other holder's
    place (the square entry slots the others go to, the gap points of Claude's other posts) would fight alone: its
    directive ends (one log line) and Claude is asked again through the PT1 "Plan task broken" path (asked at once at
    levels normal and hard; level easy has no Claude and no VIL2j post). The reflexes keep working. Never raises."""
    if not VIL4E_POST_END_ON:
        return
    V = _V()
    try:
        gp = {g["name"]: g["pt"] for g in m.gaps}
        ps = {x: k for x, (kind, k) in posts(tac, st, m).items() if kind == "gap"}
        for uid, k in sorted(ps.items()):
            mates = [x["slot"] for x in ents] + [gp[k2] for x, k2 in ps.items() if x != uid]
            dd = min((V._d(gp[k], p) for p in mates), default=1e9)   # its post (the gap), not where it walks now
            if dd <= VIL4E_POST_END_M:
                continue
            tac.directives.pop(uid, None)
            (getattr(tac, "directive_queue", None) or {}).pop(uid, None)
            tac.log(LBL + "Claude's gap post %s at the %s ends: %d m from every other holder in square mode (alone, "
                    "settlement.5); Claude is asked again" % (uid, k, round(dd)))
            (sys.modules.get("twai_plancheck") or __import__("twai_plancheck")).ask(
                tac, st, uid, "VIL4e square mode: its gap post at the %s ended, %d m from the other holders" % (
                    k, round(dd)))
    except Exception as ex:  # noqa
        tac.log(LBL + "post end error %s: %s" % (type(ex).__name__, ex))


def _fp(uid, p):
    """Round 2 H1: the shape of a one-unit square move to p: a free single point (resolve_overlaps skips it), else
    the old line (VIL4E_FREE_ON off)."""
    if VIL4E_FREE_ON:
        return {"shape": "free", "positions": [{"unit": uid, "x": float(p[0]), "z": float(p[1])}]}
    return {"shape": "line"}


def _ring(s, m, ents, uid, centre=None):
    """Round 2 H1: the sticky slot of a reserve or rider unit round the capture point: slot k (the first free one,
    kept per unit for the battle) on VIL4E_RING_M, 8 slots 45 deg apart between the street entries' directions (the
    first entry fixes the angle), a 9th and later on half the ring. centre (FORT1f): the ring's centre instead of the
    plaza (the fort's reserve point)."""
    V = _V()
    v = _mem(s)
    c = centre if centre is not None else m.plaza
    rg = v.setdefault("ring", {})
    if uid not in rg:
        rg[uid] = min(set(range(len(rg) + 1)) - set(rg.values()))
    if v.get("ring_a") is None:
        x = ents[0]["slot"] if ents else (c[0], c[1] + 1.0)
        v["ring_a"] = math.atan2(x[1] - c[1], x[0] - c[0])
    k = rg[uid]
    a = v["ring_a"] + math.radians(45.0 * (k % 8) + 22.5 * (1 + k // 8))
    r = VIL4E_RING_M if k < 8 else VIL4E_RING_M / 2.0
    return (c[0] + r * math.cos(a), c[1] + r * math.sin(a))


def wait_face(tac, s, m, u, spot, foes, ents, old, now):
    """08.12. fix (2): face point of a waiting (non-blocking) unit u standing at spot. 1. his nearest non-routing missile
    unit (faceflank.MISSILE_ROLES: shields toward the arrows); 2. else the far point of the entry he reaches first
    (ents in arrival order from order(), only when a foe has a street way to it); 3. else old (the face before the fix).
    Hysteresis: a turn needs VIL4E_FACE_DEG and VIL4E_FACE_S since the last turn. Logs each turn. Never raises."""
    if not VIL4E_FACE_ON:
        return old
    try:
        import twai_faceflank as FA1
        V = _V()
        v = _mem(s, m)
        here = V._pos(u)
        live = [e for e in foes if not e.get("routing") and e.get("men", 1) > 0]
        urgent = False
        con = [e for e in live if V._d(V._pos(e), here) <= V._contact() * VIL4E_CONTACT_K] if VIL4E_FACE_THREAT_ON else []
        chg = []
        if VIL4E_FACE_THREAT_ON and not con:   # owner 08.12.: an attack or a charge to receive frontally comes first
            try:
                fb = FA1.bearing(spot, tuple(old)) or 0.0
                chg = [t for t in FA1.threats(tac, FA1._mem(tac, now), u, live, now, fb, False)
                       if t[2] not in FA1.MISSILE_ROLES and t[5] >= FA1.FA1_CLOSE_MS]
            except Exception:  # noqa
                chg = []
        msl = [e for e in live if FA1._role(tac, e) in FA1.MISSILE_ROLES
               and (not VIL4E_FACE_THREAT_ON
                    or min(V._d(V._pos(e), here), V._d(V._pos(e), spot)) <= V._range(tac, e))]
        times = v.get("times") or {}
        if con:
            e = min(con, key=lambda x: V._d(V._pos(x), here))
            p, key, txt, urgent = V._pos(e), "c" + str(e["id"]), "%s attacking it (front)" % e["id"], True
        elif chg:
            t = max(chg, key=lambda x: x[0])
            p, key, txt, urgent = V._pos(t[1]), "k" + str(t[1]["id"]), "the charge of %s (front)" % t[1]["id"], True
        elif msl:
            e = min(msl, key=lambda x: V._d(V._pos(x), spot))
            p, key, txt = V._pos(e), "m" + str(e["id"]), "his missiles %s (shields)" % e["id"]
        elif ents and ents[0]["e"] in times:
            x = ents[0]
            p, key, txt = tuple(x["face"]), "e" + str(x["e"]), "the %s (his arrival)" % x["name"]
        else:
            p, key, txt = tuple(old), None, None
        fm = v.setdefault("face", {})
        last = fm.get(u["id"])
        b = FA1.bearing(spot, p)
        if last is not None and b is not None:
            lb = FA1.bearing(spot, last["p"])
            turn = abs((b - lb + 180.0) % 360.0 - 180.0) if lb is not None else 360.0
            if not urgent and (turn < VIL4E_FACE_DEG or (now is not None and now - last["t"] < VIL4E_FACE_S)):
                return list(last["p"])
        fm[u["id"]] = {"p": p, "t": now if now is not None else 0.0, "k": key}
        if key is not None and (last is None or last.get("k") != key):
            tac.log(LBL + "%s faces %s" % (u["id"], txt))
        return list(p)
    except Exception as ex:  # noqa
        if not _mem(s, m).get("face_err"):
            _mem(s, m)["face_err"] = True
            tac.log(LBL + "wait face error %s: %s (old face)" % (type(ex).__name__, ex))
        return old


def _help(tac, st, s, foes, holders, free, hold, ents, fighting):
    """Fix 09.12. (VIL4E_HELP_ON): this tick's help book, or None (old rule). "on": own power within VIL4E_CONTACT_K x
    CONTACT of each foe; "need": the entries his arrival reaches within VIL4E_FIT_S (before contact) whose holder has
    under VIL4E_FIT_K x his power. Power from stats. (A per-fight need up to VIL4E_HELP_K x his was built and reverted:
    it changed the proxy flow of test_twai_vil4e_fix2 H1; the old one-helper rule stays.)"""
    try:
        V = _V()
        cm = V._contact() * VIL4E_CONTACT_K
        pw = lambda x: STR1M.ratio_power(tac, x)
        near = lambda a, b: V._d(V._pos(a), V._pos(b)) < cm
        own = [o for o in tac.own(st) if not TRIP.rt(o, "T01-597", "twai_vilsquare._help")] if hasattr(tac, "own") else []
        ids = {o["id"] for o in own}
        own += [o for o in list(holders) + list(free) if o["id"] not in ids and not o.get("routing")]
        live = [e for e in foes if not e.get("routing")]
        by_e = {x["e"]: x for x in ents}
        on = {e["id"]: sum(pw(o) for o in own if near(o, e)) for e in live}
        need = []
        v = _mem(s)
        who, times, fid = v.get("who") or {}, v.get("times") or {}, {e["id"]: e for e in live}
        for uid, k in hold.items():
            hu = next((o for o in holders if o["id"] == uid), None)
            f = fid.get(who.get(k))
            if hu is None or f is None or k in fighting or k not in by_e or (times.get(k) or 1e9) > VIL4E_FIT_S:
                continue
            x = by_e[k]
            mine = {o["id"]: o for o in own if V._d(V._pos(o), x["slot"]) <= V.VIL1_FIGHT_M}
            mine[uid] = hu   # the holder counts, also on its way
            want, have = pw(f), sum(pw(o) for o in mine.values())   # fits: at least VIL4E_FIT_K x his before contact
            if have < VIL4E_FIT_K * want:
                need.append({"x": x, "foes": [f], "own": have, "want": want, "slot": True, "n": 0, "his": want})
        return {"on": on, "pw": pw, "need": need}
    except Exception as ex:  # noqa: BLE001
        v = _mem(s)
        if not v.get("help_err"):
            v["help_err"] = True
            tac.log(LBL + "help book error %s: %s (old rule)" % (type(ex).__name__, ex))
        return None


def _held(hp, e):
    """Fix 09.12. (4): own power at foe e is at least VIL4E_HELP_K x his: no further reserve goes there."""
    return hp["on"].get(e["id"], 0.0) >= VIL4E_HELP_K * hp["pw"](e)


def _need(hp, u):
    """Fix 09.12. (1): the open threatened entry for free foot unit u: the lowest own share of his power, then the
    nearest."""
    V = _V()
    c = [n for n in hp["need"] if n["own"] < n["want"]]
    if not c:
        return None
    return min(c, key=lambda n: (n["own"] / (n["want"] or 1.0), V._d(V._pos(u), n["x"]["slot"])))


def _sent(tac, s, hp, u, e):
    """Fix 09.12. (4): u goes at foe e: its power counts at e from now on (the next reserve sees e held)."""
    hp["on"][e["id"]] = hp["on"].get(e["id"], 0.0) + hp["pw"](u)


def _to_slot(tac, s, m, out, used, u, n, hp, now):
    """Fix 09.12. (1): a free foot unit stands beside the holder of an entry whose arriving foe outweighs it."""
    V = _V()
    x = n["x"]
    lat = (x["out"][1], -x["out"][0])
    spot = V._add(x["slot"], lat, (1 if n["n"] % 2 == 0 else -1) * 15.0 * (1 + n["n"] // 2))
    n["n"] += 1
    have = n["own"]
    n["own"] += hp["pw"](u)
    sd = _mem(s).setdefault("help_said", {})
    if sd.get(u["id"]) != (x["e"], None):
        sd[u["id"]] = (x["e"], None)
        tac.log(LBL + "%s joins the holder of the %s: %s arrives (own %.0f vs his %.0f, wanted at least even)" % (
            u["id"], x["name"], n["foes"][0]["id"], have, n["his"]))
    V._group(tac, s, out, used, u["id"], "reserve %s at %s" % (u["id"], x["name"]), now, task="move", to=list(spot),
             face=list(x["face"]), run=V._d(V._pos(u), spot) > 60.0, **_fp(u["id"], spot))


def _cover(tac, st, s, m, v, foes, hold, free, now):
    """VIL7 (VIL4E_COVER_ON, owner 17.12.): the cover of the fall back, in the first VIL4E_COVER_S after the latch. (1) Rear
    guard, the walled Z13z9 rule (Tactician.fallback_override): ONE melee unit that holds no entry, the strongest one in
    contact, else the one nearest to the enemy, holds him (attack, nearest) for SIEGE_FB_REAR_S while the others walk. Never
    an entry holder (RGL1 and RG1 stay as they are). (2) chasers: his units within VIL4E_CHASE_M of an own holder still
    walking to its entry; the square missiles shoot them first. {"rear": uid or None, "chase": [foes]} or None."""
    t0 = v.get("cover_t")
    if not VIL4E_COVER_ON or t0 is None or now - t0 > VIL4E_COVER_S or not foes:
        return None
    V = _V()
    by = st.get("by_id") or {}
    rs = _bb("SIEGE_FB_REAR_S", 45.0)
    rear = v.get("rear")
    if rear and (rear[0] not in by or not V._alive(by[rear[0]]) or now - rear[1] > rs):
        v["rear"] = rear = (None, now) if rear[0] and rear[0] in by and V._alive(by[rear[0]]) else None
    if not rear:
        mel = [u for u in free if u["id"] not in hold and not V._is_cav(tac, u) and not V._is_general(tac, u)
               and V._role(tac, u) not in V.MISSILE_FOOT + ("artillery", "elephant", "chariot") and not u.get("routing")]
        cont = [u for u in mel if _contact(u, foes)]
        pick = max(cont, key=lambda u: u["men"]) if cont else (
            min(mel, key=lambda u: min(V._d(V._pos(u), V._pos(e)) for e in foes)) if mel else None)
        if pick is not None and V._nearest(pick, foes, within=V.VIL1_NEAR_FOE_M) is not None:
            v["rear"] = rear = (pick["id"], now)
            v["rear_pt"] = V._pos(pick)   # SPR1 fix 19.12.: a spear rear guard holds here (its blocking post), no charge
            tac.log(LBL + "%s is the rear guard (%s), holds the enemy %d s while the others walk to the square entries" % (
                pick["id"], "strongest in contact" if cont else "nearest to him", rs))
    walkers = [u for u in free if hold.get(u["id"]) is not None]
    ents = {x["e"]: x for x in (v.get("entries") or ())}
    walk = [u for u in walkers if ents.get(hold[u["id"]]) and V._d(V._pos(u), ents[hold[u["id"]]]["slot"]) > VIL4E_AT_GAP_M]
    chase = [e for e in foes if not e.get("routing") and any(V._d(V._pos(e), V._pos(u)) <= VIL4E_CHASE_M for u in walk)]
    return {"rear": rear[0] if rear else None, "chase": chase}


def _bb(name, default):
    """A constant of the walled defence (twai_tactics), read lazily (no import cycle)."""
    t = sys.modules.get("twai_tactics")
    return getattr(t, name, default) if t is not None else default


def _orders(tac, st, s, m, foes, used, now, free, holders, ents):
    V = _V()
    ents0 = ents   # missiles, general and reserve keep the threat order (08.12. fix: only the holders go by arrival)
    ents = order(tac, st, s, m, ents, foes, now)   # 08.12. fix: earliest arrival first
    pe = {k: uid for uid, (kind, k) in sorted(posts(tac, st, m, ents).items()) if kind == "entry"}   # M2: Claude's
    hold = _plan(tac, st, s, ents, holders, foes, pe)
    cov = _cover(tac, st, s, m, _mem(s), foes, hold, free, now)   # VIL7: rear guard and chasers in the first seconds
    by_e = {x["e"]: x for x in ents}
    plan_txt = "; ".join("%s: %s" % (x["name"], ", ".join(
        "%s (%s)" % (u["id"], V.HOLDER_WORD[V.holder_rank(tac, u)]) for u in holders if hold.get(u["id"]) == x["e"])
        or ("%s (Claude)" % pe[x["e"]] if x["e"] in pe else "open")) for x in ents)
    if s.get("vil4e_plan") != plan_txt:
        s["vil4e_plan"] = plan_txt
        tac.log(LBL + "square entry holders " + plan_txt)
    out = []
    cm = V._contact()
    fighting = {}
    for u in holders:
        x = by_e.get(hold.get(u["id"]))
        if x is None:
            continue
        e = next((e for e in foes if V._d(V._pos(e), V._pos(u)) < cm * 1.4
                  and V._d(V._pos(e), x["slot"]) <= V.VIL1_FIGHT_M), None)
        e = e or V._nearest(u, foes, within=cm * VIL4E_CONTACT_K)   # M1: in contact on its way: it fights there
        br = _vdf()._mod("twai_vil5").brace(tac, u, e, x, now) if e is not None else None   # VIL5: spears receive
        if br is None and e is not None:   # SPR1: a spear entry holder holds its slot (also a standing or passing enemy)
            br = (sys.modules.get("twai_spearblock") or __import__("twai_spearblock")).hold(tac, st, u, e, x["slot"],
                                                                                         "square entry")
        if br is not None:
            fighting.setdefault(x["e"], (u, []))[1].append(e)
            V._group(tac, s, out, used, u["id"], "hold square %s %s brace" % (x["name"], u["id"]), now, **br)
        elif e is not None:
            fighting.setdefault(x["e"], (u, []))[1].append(e)
            V._group(tac, s, out, used, u["id"], "hold square %s %s fight" % (x["name"], u["id"]), now, task="attack",
                     target=e["id"], on_target_lost="halt")
        else:
            V._group(tac, s, out, used, u["id"], "hold square %s %s" % (x["name"], u["id"]), now, task="move",
                     to=list(x["slot"]), face=list(x["face"]), shape="line", run=V._d(V._pos(u), x["slot"]) > 60.0)
    held = [x for x in ents0 if x["e"] in hold.values() or x["e"] in pe] or ents0
    centre = m.plaza
    R = _cp().SB2_SQUARE_M
    inside = [e for e in foes if V._d(V._pos(e), centre) <= R]
    helped = set()
    hp = _help(tac, st, s, foes, holders, free, hold, ents, fighting) if VIL4E_HELP_ON else None   # fix 09.12.
    mi = 0
    for u in free:
        if u["id"] in used:
            continue
        r = V._role(tac, u)
        if cov and cov["rear"] == u["id"]:   # VIL7: the rear guard holds the nearest enemy (Z13z9)
            e = V._nearest(u, foes, within=V.VIL1_NEAR_FOE_M)
            if e is not None:
                hb = V._spr().hold(tac, st, u, e, _mem(s).get("rear_pt"), "rear guard") if V._src(s) == V.SRC else None
                if hb is not None:   # SPR1 fix 19.12. (owner: spears that block stay standing): hold its post facing e
                    V._group(tac, s, out, used, u["id"], "Rearguard %s on %s" % (u["id"], e["id"]), now, **hb)
                    continue
                V._group(tac, s, out, used, u["id"], "Rearguard %s on %s" % (u["id"], e["id"]), now, task="attack",
                         target=e["id"], on_target_lost="nearest")
                continue
        if V._is_general(tac, u):
            if _vdf().general(tac, st, s, m, u, foes, held, out, used, now):   # VIL4h: (d) hammer or (c) side step
                continue
            V._group(tac, s, out, used, u["id"], "general %s" % u["id"], now, task="move", to=list(centre),
                     face=wait_face(tac, s, m, u, centre, foes, ents, list(held[0]["slot"]), now),   # fix (2)
                     run=V._d(V._pos(u), centre) > 80.0, **_fp(u["id"], centre))
            continue
        if r in V.MISSILE_FOOT:
            x = held[mi % len(held)]
            spot = V.missile_spot(tac, s, m, x, mi // len(held), foes, u=u, now=now)   # VIL7: the one missile spot function (Q3; VILH1: with the unit)
            mi += 1
            fc = wait_face(tac, s, m, u, spot, foes, ents, x["face"], now)   # fix (2): used only when it stands
            V._shoot_or_stand(tac, s, out, used, u, spot, fc, foes, "missiles square %s" % u["id"], now,
                              place=_fp(u["id"], spot), keep=VIL4E_KEEP_ON, prefer=(cov or {}).get("chase") or ())   # round 2 H1, L0; VIL7
            continue
        cav = V._is_cav(tac, u)
        if cav and r not in V.RIDERS:
            continue
        if not cav and r in ("artillery", "elephant", "chariot"):
            continue
        ins = inside if hp is None or cav else [x for x in inside if not _held(hp, x)]   # fix 09.12. (4)
        e = V._nearest(u, ins)
        if e is None and not cav:   # M1: a foot unit in contact keeps fighting (never walks out of melee)
            e = V._nearest(u, foes, within=V._contact() * VIL4E_CONTACT_K)
        if e is None and not cav:
            for k, (hu, es) in fighting.items():
                if k not in helped and sum(STR1M.ratio_power(tac, x) for x in es) > STR1M.ratio_power(tac, hu):
                    helped.add(k)
                    e = min(es, key=lambda x: V._d(V._pos(x), V._pos(u)))
                    break
        if e is None and not cav and hp is not None:   # fix 09.12. (1): a too weak holder gets a unit beside it
            n = _need(hp, u)
            if n is not None:
                _to_slot(tac, s, m, out, used, u, n, hp, now)
                continue
        if e is not None and cav and not V._vc().rider_go(tac, st, u, e, foes):   # VIL3 force check
            e = None
        kind, how, v5 = "riders" if cav else "reserve", "rear" if cav else None, sys.modules.get("twai_vil5")
        if v5 and v5.keep_on():   # VIL5 fix 08.12.: OS1 judges the target here once, the pick is kept (no flips)
            e, how = v5.reserve_pick(tac, st, s, u, e, ins, foes, how, lambda x, u=u, c=cav: not c or
                                     V._vc().rider_go(tac, st, u, x, foes), now)
        if e is not None and hp is not None and not cav:
            _sent(tac, s, hp, u, e)   # fix 09.12.: its power counts at its target from now on
        if e is not None:
            extra = dict({"attack_from": how} if how else {}, **({"vil5_kept": True} if v5 and v5.keep_on() else {}))
            V._group(tac, s, out, used, u["id"], "%s %s on %s" % (kind, u["id"], e["id"]), now, task="attack",
                     target=e["id"], on_target_lost="halt", **extra)
        else:
            p = _ring(s, m, ents, u["id"]) if VIL4E_FREE_ON else centre   # round 2 H1: its sticky ring slot
            V._group(tac, s, out, used, u["id"], "%s %s" % (kind, u["id"]), now, task="move", to=list(p),
                     face=wait_face(tac, s, m, u, p, foes, ents, list(held[0]["slot"]), now),   # fix (2)
                     run=V._d(V._pos(u), p) > 80.0, **_fp(u["id"], p))
    return out
