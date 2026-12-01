"""twai_twofront.py - TWO1 (owner 29.11.): his army comes from two sides: split into two fronts or beat one first.

Why: game test 20261129_172557 battle 2: TWAI faced south, the player's reinforcements came from the north east. FC1,
FACE1 and RF1 know one front only (RF1 turns the whole line to one new main threat), DD1 knows "one after another".
Owner rules 29.11.: the power ratio of the units that really take part decides; never a dumb move with a bad ratio;
two sides: the main body faces one side, a wing formation (plus line 2 / reserve) gets its own front against the other,
sized by the ratio; or the whole army beats one side first when it can do so before the other side joins.

Rule (plain field battle only: twai_localplan.plain_field as TERR2b, not ambush, village, fort, settlement, siege,
sea or river crossing; phases form, hold, advance, engage; switch TWO1_ON):
1. Sides. His known units (VIS1 view, Tactician.foes), alive, not routing, in single linkage groups (TWO1_LINK_M, as
   FACE1c). A group is a side when its foot (melee, spear, pike, special) holds at least TWO1_FOOT_SHARE of his known
   foot power. Three or more sides: nothing changes (the FC3 ring and the other rules stay exactly as before). One side:
   nothing (RF1 and the normal rules). Two sides count when their power weighted centres lie more than TWO1_SIDE_DEG
   apart seen from our army centre (the centre of our foot), or more than TWO1_GAP_M apart with at least TWO1_GAP_DEG
   between them (one straight behind the other stays DD1's "one after another").
2. Measure. O our power (Tactician.power, not routing), P_A, P_B the two sides, P_rest his other known units.
   T_win(A, r) = contact (line 1 centre to A's nearest unit, less TWO1_ENGAGE_M, at the speed of our slowest foot)
   + TWO1_BREAK_S / (r - 1), + TWO1_TURN_S when A stands more than TWO1_SIDE_DEG off the line facing (the main body
   turns first). T_join(B) = the slowest of B's important units (the strongest that make up TWO1_IMPORTANT of its
   power) to A's centre or to our army centre, whichever is nearer, less TWO1_ENGAGE_M.
   Second front: line 2, reserve and wing riders (hammer_left / hammer_right); never line 1, the general, missile foot,
   artillery, elephants, pikes or hoplites (BO1 puts each of them into the phalanx block; LF2 and FLD7 leave them
   too). The wing on B's side first (line 2 and reserve first when B's foot is mostly spears or pikes), then line 2,
   the reserve, the other wing, nearest to B first, until its power reaches TWO1_HOLD_R of B's (B's spears and pikes
   count TWO1_PIKE_F times against our rider share).
3. Decide (every TWO1_EVAL_S game seconds):
   a. split: O >= TWO1_SPLIT_R x (P_A + P_B + P_rest) and the second front reaches TWO1_HOLD_R against B;
   b. concentrate (defeat in detail): else O >= TWO1_DETAIL_R x P_A and T_win(A, O / P_A) + TWO1_TURN_S < T_join(B);
   c. one front: else (no split: the refused flank, terrain, ring and withdraw rules as before).
   A running mode is kept down to its threshold minus TWO1_BAND. A (the main front) is the side we beat fastest
   (T_win; within TWO1_TIE_S counts as a tie), then at the best ratio, then the one with his general; a running A is
   kept while it stays within TWO1_TIE_S of the best.
4. Act (split and concentrate; owns() is True): FACE1 and RF1 measure only against A's units (main_foes), so the main
   front faces A and RF1 turns line 1 to A when A stands off the front; DD1 yields; the FC3 ring yields. Split: the
   group "DD1 hold TWO1 second front" (DD1's arbitration class and keep rules: it does DD1's holding job) moves
   TWO1_HOLD_M (at most half way) from our army centre towards B's nearest unit, faces it, engages within
   TWO1_FRONT_ENGAGE_M; members in melee stay members and fight on under the engine; topped up when B grows.
   Concentrate: one fast free rider (missile riders first) delays B while B could join within TWO1_DELAY_S and the rest
   still holds TWO1_DETAIL_R against A (DD1's delay and back moves, groups "DD1 delay <uid>").
   A beaten or gone (one side left): TWO1 ends, every unit back to the engine, RF1 turns line 1 to the rest.
Log "TWO1: ..." on every change of the decision. Never raises. No import of twai_tactics.
All values are chosen by us (owner 29.11.: decisions left to us); the owner may change them.
"""
import math
import sys

TWO1_ON = True            # owner 29.11.: new switch on (he turns it off if his game test shows a problem)
TWO1_LINK_M = 250.0       # chosen by us: his units this close (chain) are one group (FACE1c link, DD1 gap)
TWO1_SIDE_DEG = 60.0      # chosen by us (brief): two sides when the centres are this far apart seen from our army
TWO1_GAP_M = 300.0        # chosen by us (brief): ... or this far apart from each other ...
TWO1_GAP_DEG = 30.0       # chosen by us: ... with at least this angle (one straight behind the other is DD1's case)
TWO1_FOOT_SHARE = 0.15    # chosen by us: a side holds at least this share of his known foot power (DD1 0.15)
TWO1_SPLIT_R = 1.2        # owner 29.11.: split when our power is at least this times his (both sides and the rest)
TWO1_HOLD_R = 0.8         # owner 29.11.: the second front holds at this local ratio
TWO1_DETAIL_R = 1.5       # owner 29.11.: concentrate on A when our power is at least this times A's ...
TWO1_TURN_S = 30.0        # chosen by us: ... and A is beaten this long (the turn) before B joins
TWO1_BAND = 0.1           # chosen by us: a running split or concentrate is kept down to its threshold minus this
TWO1_BREAK_S = 90.0       # chosen by us: fight time model T = this / (ratio - 1): 2.0 -> 90 s, 1.5 -> 180 s
TWO1_ENGAGE_M = 60.0      # chosen by us: contact counts from this distance (time model)
TWO1_SPEED = 3.0          # chosen by us: m/s when the unit json has no speed (DD1 3.0)
TWO1_IMPORTANT = 0.5      # chosen by us: B's important units: the strongest that make up this share of its power
TWO1_PIKE_F = 1.5         # chosen by us: his spears and pikes count this much against the rider share of our group
TWO1_TIE_S = 10.0         # chosen by us: T_win within this is a tie
TWO1_EVAL_S = 5           # chosen by us: the decision is made again every this many game seconds
TWO1_HOLD_M = 120.0       # chosen by us: the second front stands this far from our army towards B (at most half way)
TWO1_FRONT_ENGAGE_M = 50.0  # chosen by us: engage_within_m of the second front (DD1 hold 50)
TWO1_DELAY_S = 90.0       # chosen by us: concentrate: a rider delays B while B could join within this (DD1 90 s)
PHASES = ("form", "hold", "advance", "engage")
ACTIVE = ("split", "detail")
FOOT_ROLES = ("melee_inf", "spear_inf", "pike_inf", "special")
FRONT2_ROLES = ("line2", "reserve", "hammer_left", "hammer_right")
WINGS = ("hammer_left", "hammer_right")
NAME = "DD1 hold TWO1 second front"   # DD1's prefix: arbitration class task, twai_front2 keep, twai_pikes no recruit


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _unit(dx, dz):
    n = math.hypot(dx, dz)
    return (dx / n, dz / n) if n > 1e-6 else None


def _ang(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1]))))


def _r(p):
    return [round(p[0], 1), round(p[1], 1)]


def _brg(p, c):
    try:
        b = _mod("twai_exec").bearing_of(p[0] - c[0], p[1] - c[1])
        return 0 if b is None else int(round(b))
    except Exception:  # noqa: BLE001
        return 0


def _pw(tac, u):
    try:
        return max(0.0, float(tac.power(u)))
    except Exception:  # noqa: BLE001
        return float(u.get("men") or 0)


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def _foot(tac, u):
    return _role(tac, u) in FOOT_ROLES


def _rider(tac, u):
    try:
        return bool(_mod("twai_linekeep").is_cav_u(tac, u))
    except Exception:  # noqa: BLE001
        return u.get("kind") == "cav"


def _spear(tac, u):
    try:
        return bool(_mod("twai_linekeep").spear_type(tac, u))
    except Exception:  # noqa: BLE001
        return False


def _speed(tac, u):
    try:
        d = tac.db.get(u["type"]) or {}
        return float(d.get("speed_run") or d.get("speed_walk") or TWO1_SPEED)
    except Exception:  # noqa: BLE001
        return TWO1_SPEED


def _centre(us):
    us = list(us)
    return (sum(float(u["x"]) for u in us) / len(us), sum(float(u["z"]) for u in us) / len(us))


def _wcentre(tac, us):
    """Power weighted centre (plain centre without power)."""
    tot = sum(_pw(tac, u) for u in us)
    if tot <= 0:
        return _centre(us)
    return (sum(float(u["x"]) * _pw(tac, u) for u in us) / tot, sum(float(u["z"]) * _pw(tac, u) for u in us) / tot)


def _names(us):
    return ", ".join(sorted((u["id"] for u in us), key=lambda i: (len(i), i)))


def _gen(tac, u):
    try:
        return bool(tac.is_general(u))
    except Exception:  # noqa: BLE001
        return bool(u.get("general"))


def _mem(tac, now):
    m = tac.__dict__.get("_two1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_two1"] = {"tick": None, "mode": None, "main": set(), "second": set(), "t_eval": None,
                                     "f2": [], "delay": None, "banned": {}, "said": {}, "key": None, "dec": None}
    m["tick"] = now
    return m


def _say(tac, m, key, now, text, span=30):
    if now - m["said"].get(key, -10 ** 9) >= span:
        m["said"][key] = now
        tac.log(text)


def plain(tac, st):
    """The field step of a plain field battle (twai_localplan.plain_field, the gate of TERR2b and LV1): no ambush (AM1),
    village or fort (VIL1, FORT1), settlement, siege, sea or river crossing battle and no unknown battle type."""
    try:
        return bool(_mod("twai_linekeep").gate(tac, st)) and bool(_mod("twai_localplan").plain_field(tac)[0])
    except Exception:  # noqa: BLE001
        return False


def known(foes):
    """His alive, not routing units of the VIS1 view (no ships)."""
    return [e for e in foes or () if e.get("side") == "E" and (e.get("men") or 0) > 0 and not e.get("routing")
            and e.get("kind") != "ship"]


def sides(tac, his):
    """(sides strongest first, all groups): groups with at least TWO1_FOOT_SHARE of his known foot power."""
    cls = _mod("twai_frontface").clusters(list(his), TWO1_LINK_M)
    tot = sum(_pw(tac, e) for e in his if _foot(tac, e))
    if tot <= 0:
        return [], cls
    out = [c for c in cls if sum(_pw(tac, e) for e in c if _foot(tac, e)) >= TWO1_FOOT_SHARE * tot]
    out.sort(key=lambda c: (-sum(_pw(tac, e) for e in c), min(e["id"] for e in c)))
    return out, cls


def two_sides(oc, ca, cb):
    """(two sides yes/no, angle between the centres seen from oc in deg, distance between the centres in m)."""
    va, vb = _unit(ca[0] - oc[0], ca[1] - oc[1]), _unit(cb[0] - oc[0], cb[1] - oc[1])
    ang = _ang(va, vb) if va and vb else 180.0
    gap = _d(ca, cb)
    return (ang > TWO1_SIDE_DEG or (gap > TWO1_GAP_M and ang > TWO1_GAP_DEG)), ang, gap


def eff(tac, his, ours):
    """His power as our group meets it: spears and pikes count TWO1_PIKE_F against the rider share of ours."""
    po = sum(_pw(tac, u) for u in ours)
    rs = sum(_pw(tac, u) for u in ours if _rider(tac, u)) / po if po > 0 else 0.0
    k = 1.0 + (TWO1_PIKE_F - 1.0) * rs
    return sum(_pw(tac, e) * (k if _spear(tac, e) else 1.0) for e in his)


def ratio(tac, ours, his):
    e = eff(tac, his, ours)
    return sum(_pw(tac, u) for u in ours) / e if e > 0 else 99.0


def t_fight(r):
    return 1e9 if r <= 1.0 + 1e-6 else TWO1_BREAK_S / (r - 1.0)


def t_contact(tac, ref, own, A):
    LK = _mod("twai_linekeep")
    foot = [u for u in own if LK.foot(tac, u)]
    v = min((_speed(tac, u) for u in foot), default=TWO1_SPEED)
    d = min(_d(ref, _p(e)) for e in A)
    return max(0.0, d - TWO1_ENGAGE_M) / max(0.5, v)


def t_win(tac, ref, own, A, r):
    """Contact plus fight time; plus TWO1_TURN_S when A stands more than TWO1_SIDE_DEG off the line facing (the main
    body turns first)."""
    t = t_contact(tac, ref, own, A) + t_fight(r)
    try:
        ca = _wcentre(tac, A)
        v = _unit(ca[0] - ref[0], ca[1] - ref[1])
        if v is not None and _ang(tac.axes()[0], v) > TWO1_SIDE_DEG:
            t += TWO1_TURN_S
    except Exception:  # noqa: BLE001
        pass
    return t


def t_join(tac, B, A, oc):
    """Seconds until B's important units (strongest first, TWO1_IMPORTANT of its power) reach A's fight or our army:
    the slowest of them."""
    ca, tot = _centre(A), sum(_pw(tac, e) for e in B) or 1.0
    acc, worst = 0.0, 0.0
    for e in sorted(B, key=lambda x: (-_pw(tac, x), x["id"])):
        t = max(0.0, min(_d(_p(e), ca), _d(_p(e), oc)) - TWO1_ENGAGE_M) / max(0.5, _speed(tac, e))
        worst = max(worst, t)
        acc += _pw(tac, e)
        if acc >= TWO1_IMPORTANT * tot:
            break
    return worst


def army_centre(tac, body):
    """Our army centre: the centre of our foot (the body of the army; riders out on a wing do not pull it), else of
    every unit given."""
    LK = _mod("twai_linekeep")
    foot = [u for u in body if LK.foot(tac, u)]
    return _centre(foot or body)


def _side_of(tac, p):
    """-1 left, +1 right of the line facing (Tactician.axes: lat points right) seen from the anchor."""
    try:
        fwd, lat = tac.axes()
        a = tac.anchor or p
        return -1 if (p[0] - a[0]) * lat[0] + (p[1] - a[1]) * lat[1] < 0 else 1
    except Exception:  # noqa: BLE001
        return 1


def _spear_heavy(tac, B):
    foot = sum(_pw(tac, e) for e in B if _foot(tac, e))
    return foot > 0 and sum(_pw(tac, e) for e in B if _foot(tac, e) and _spear(tac, e)) >= 0.5 * foot


def busy(tac, st, used=()):
    """Units another module holds this tick (DD1's rule: used, directives, retreating, withdrawn, relief, PT1)."""
    try:
        return set(_mod("twai_detail")._busy(tac, st, set(used)))
    except Exception:  # noqa: BLE001
        return set(used) | set(getattr(tac, "directives", None) or {})


def pool(tac, st, own, foes, taken):
    """Own units the second front may take: line 2, reserve, wing riders; free, out of melee, no pike or hoplite unit
    (BO1 puts every one of them into the phalanx block, the centre of line 1; LF2 and FLD7 never take them either)."""
    LK, T, PRF = _mod("twai_linekeep"), _mod("twai_tactics"), _mod("twai_pairfront")
    try:
        blk = set(_mod("twai_pikewall").block_ids(tac, st))
    except Exception:  # noqa: BLE001
        blk = set()
    out = []
    for u in own:
        uid, r = u["id"], _role(tac, u)
        if (uid in taken or uid in blk or (tac.roles or {}).get(uid) not in FRONT2_ROLES or u.get("routing")
                or not (u.get("men") or 0) > 0 or _gen(tac, u) or r in ("artillery", "elephant")
                or (T.is_missile(r) and not _rider(tac, u)) or PRF._phalanx(tac, u) or LK.melee(u, foes)):
            continue
        out.append(u)
    return out


def pick(tac, B, cands, keep=()):
    """(members, local ratio): the kept members, then candidates by rank until the ratio reaches TWO1_HOLD_R."""
    mem = list(keep)
    if not B:
        return mem, 99.0
    cb = _centre(B)
    wing = "hammer_left" if _side_of(tac, cb) < 0 else "hammer_right"
    heavy = _spear_heavy(tac, B)

    def rank(u):
        role = (tac.roles or {}).get(u["id"])
        if role == wing:
            k = 2 if heavy else 0
        elif role == "line2":
            k = 0 if heavy else 1
        elif role == "reserve":
            k = 1 if heavy else 2
        else:
            k = 3
        return (k, _d(_p(u), cb), u["id"])
    r = ratio(tac, mem, B) if mem else 0.0
    for u in sorted((u for u in cands if all(u["id"] != x["id"] for x in mem)), key=rank):
        if r >= TWO1_HOLD_R:
            break
        mem.append(u)
        r = ratio(tac, mem, B)
    return mem, r


def decide(tac, st, line1, foes, prev=None):
    """The decision of this tick as a dict: mode None (one side or one direction), "ring" (three or more sides),
    "one" (two sides, no split), "split" or "detail" with A, B, numbers and why. prev: the memory of the last
    decision (running mode, A and second front kept by the hysteresis). Never raises in normal use."""
    his = known(foes)
    own = [u for u in tac.own(st) if not u.get("routing")]
    if not his or not own:
        return {"mode": None, "why": "no enemy seen"}
    S, _cls = sides(tac, his)
    if len(S) >= 3:
        return {"mode": "ring", "sides": S, "why": "%d sides" % len(S)}
    if len(S) < 2:
        return {"mode": None, "why": "one side"}
    body = [u for u in own if not _gen(tac, u)] or own
    oc = army_centre(tac, body)
    X, Y = S[0], S[1]
    cx, cy = _wcentre(tac, X), _wcentre(tac, Y)
    two, ang, gap = two_sides(oc, cx, cy)
    base = {"X": X, "Y": Y, "ang": ang, "gap": gap, "oc": oc}
    if not two:
        return dict(base, mode=None, why="one direction (%d deg, %d m apart)" % (round(ang), round(gap)))
    O = sum(_pw(tac, u) for u in own)
    pX, pY = sum(_pw(tac, e) for e in X), sum(_pw(tac, e) for e in Y)
    ids = {e["id"] for e in X} | {e["id"] for e in Y}
    pR = sum(_pw(tac, e) for e in his if e["id"] not in ids)
    l1 = [u for u in line1 or () if (u.get("men") or 0) > 0 and not u.get("routing")]
    ref = _centre(l1) if l1 else oc
    base.update(O=O, pX=pX, pY=pY, pR=pR)
    run = (prev or {}).get("mode")
    pmain = set((prev or {}).get("main") or ())
    by = st.get("by_id") or {}
    keep = [by[i] for i in (prev or {}).get("f2") or () if i in by and (by[i].get("men") or 0) > 0
            and not by[i].get("routing")] if run == "split" else []
    cands = pool(tac, st, own, foes, busy(tac, st))
    opts = []
    split_r = TWO1_SPLIT_R - (TWO1_BAND if run == "split" else 0.0)
    if O >= split_r * (pX + pY + pR):
        for A, B in ((X, Y), (Y, X)):
            kb = keep if pmain and pmain & {e["id"] for e in A} else []
            mem, rh = pick(tac, B, cands, kb)
            if rh < TWO1_HOLD_R:
                continue
            pa = sum(_pw(tac, e) for e in A) or 1.0
            r = (O - sum(_pw(tac, u) for u in mem)) / pa
            opts.append({"mode": "split", "A": A, "B": B, "f2": mem, "r_hold": rh, "r": r,
                         "tw": t_win(tac, ref, own, A, r)})
    if not opts:
        det_r = TWO1_DETAIL_R - (TWO1_BAND if run == "detail" else 0.0)
        for A, B in ((X, Y), (Y, X)):
            pa = sum(_pw(tac, e) for e in A) or 1.0
            r = O / pa
            if r < det_r:
                continue
            tw, tj = t_win(tac, ref, own, A, r), t_join(tac, B, A, oc)
            if tw + TWO1_TURN_S < tj:
                opts.append({"mode": "detail", "A": A, "B": B, "f2": [], "r": r, "tw": tw, "tj": tj})
    if not opts:
        why = ("own %d under %.1f x %d (both sides and the rest) and under %.1f x each side, or a side joins before "
               "the first is beaten" % (O, TWO1_SPLIT_R, pX + pY + pR, TWO1_DETAIL_R))
        return dict(base, mode="one", why=why)
    best = choose(tac, opts, pmain if run in ACTIVE else set())
    return dict(base, **best)


def choose(tac, opts, pmain=()):
    """The option that beats its A fastest (ties within TWO1_TIE_S), then at the best ratio, then with his general in
    A; a running A (pmain) is kept while its option stays within TWO1_TIE_S of the fastest."""
    fast = min(o["tw"] for o in opts)
    if pmain:
        run = [o for o in opts if pmain & {e["id"] for e in o["A"]} and o["tw"] <= fast + TWO1_TIE_S]
        if run:
            return run[0]
    ties = [o for o in opts if o["tw"] <= fast + TWO1_TIE_S]
    return min(ties, key=lambda o: (-round(o["r"], 1), 0 if any(_gen(tac, e) for e in o["A"]) else 1, o["tw"],
                                    min(e["id"] for e in o["A"])))


def update(tac, st, line1, foes):
    """Tactician.step hook before FC1, FACE1 and RF1: the decision of this tick (dict) or None. Never raises."""
    if not TWO1_ON:
        return None
    try:
        return _update(tac, st, line1, foes)
    except Exception as e:  # noqa: BLE001
        try:
            m = tac.__dict__.get("_two1")
            if m is not None:
                m["mode"] = None
            if not tac.__dict__.get("_two1_err"):
                tac.__dict__["_two1_err"] = True
                tac.log("TWO1 error: %s" % e)
        except Exception:  # noqa: BLE001
            pass
        return None


def _update(tac, st, line1, foes):
    now = int(st.get("tick") or 0)
    m = _mem(tac, now)
    if not plain(tac, st) or getattr(tac, "phase", None) not in PHASES:
        _adopt(tac, m, {"mode": None, "why": "no plain field step"}, now)
        return None
    if m["t_eval"] is not None and 0 <= now - m["t_eval"] < TWO1_EVAL_S:
        return m["dec"]
    m["t_eval"] = now
    dec = decide(tac, st, line1, foes, m)
    _adopt(tac, m, dec, now)
    return dec


def _side_txt(tac, c, oc):
    return "%s (power %d, bearing %d, %d m)" % (_names(c), round(sum(_pw(tac, e) for e in c)),
                                                _brg(_wcentre(tac, c), oc), round(min(_d(_p(e), oc) for e in c)))


def _adopt(tac, m, dec, now):
    mode, old = dec.get("mode"), m["mode"]
    m["dec"] = dec
    if mode in ACTIVE:
        main, second = {e["id"] for e in dec["A"]}, {e["id"] for e in dec["B"]}
        same = old == mode and bool(m["main"] & main)
        m["mode"], m["main"], m["second"] = mode, main, second
        if mode != "split":
            m["f2"] = []
        elif not same:
            m["f2"] = [u["id"] for u in dec["f2"]]
        if mode != "detail":
            m["delay"] = None
        if same:
            return
        A, B, oc = dec["A"], dec["B"], dec["oc"]
        head = "TWO1: two fronts, his %s and %s, %d deg and %d m apart; own power %d" % (
            _side_txt(tac, A, oc), _side_txt(tac, B, oc), round(dec["ang"]), round(dec["gap"]), round(dec["O"]))
        tot = dec["pX"] + dec["pY"] + dec["pR"]
        if mode == "split":
            tac.log("%s >= %.1f x %d: split, the main front beats %s (ratio %.2f, in about %d s), the second front %s "
                    "holds %s (ratio %.2f, needs %.1f)" % (
                        head, TWO1_SPLIT_R, round(tot), _names(A), dec["r"], round(dec["tw"]), _names(dec["f2"]),
                        _names(B), dec["r_hold"], TWO1_HOLD_R))
        else:
            tac.log("%s under %.1f x %d but %.2f x %s (needs %.1f): all on %s first (beaten in about %d s, turn %d s, "
                    "his %s joins in %d s), then %s (defeat in detail)" % (
                        head, TWO1_SPLIT_R, round(tot), dec["r"], _names(A), TWO1_DETAIL_R, _names(A),
                        round(dec["tw"]), round(TWO1_TURN_S), _names(B), round(dec["tj"]), _names(B)))
        m["key"] = (mode, min(main))
        return
    if old in ACTIVE:
        back = sorted(m["f2"] + ([m["delay"]["id"]] if m["delay"] else []))
        tac.log("TWO1: ends (%s): %s back to the engine, RF1 turns line 1 to the rest" % (
            dec.get("why") or "?", ", ".join(back) or "every unit"))
    m["mode"], m["main"], m["second"], m["f2"], m["delay"] = mode, set(), set(), [], None
    key = (mode, dec.get("why") if mode != "ring" else len(dec.get("sides") or ()))
    if mode == "ring" and m["key"] != key:
        tac.log("TWO1: his army stands on %d sides (%s): no split, the ring rules stay" % (
            len(dec["sides"]), "; ".join(_names(c) for c in dec["sides"])))
    elif mode == "one" and (m["key"] or (None,))[0] != "one":
        oc = dec["oc"]
        tac.log("TWO1: two fronts, his %s and %s, %d deg and %d m apart: one front (%s); the refused flank, terrain, "
                "ring and withdraw rules decide" % (_side_txt(tac, dec["X"], oc), _side_txt(tac, dec["Y"], oc),
                                                     round(dec["ang"]), round(dec["gap"]), dec["why"]))
    m["key"] = key


def owns(tac):
    """True while TWO1 splits or concentrates: DD1 and the FC3 ring yield."""
    m = tac.__dict__.get("_two1")
    return bool(TWO1_ON and m and m.get("mode") in ACTIVE)


def main_foes(tac, foes):
    """FACE1 and RF1 hook: while TWO1 splits or concentrates, only the known units of the main side A (all foes
    when none of them is in foes); else foes unchanged."""
    if not owns(tac):
        return foes
    main = tac.__dict__["_two1"]["main"]
    out = [e for e in foes or () if e.get("id") in main]
    return out or foes


def groups(tac, st, foes, used):
    """Tactician.step hook before DD1: the second front (split) or the delay rider (concentrate); their units join
    used. Never raises."""
    if not TWO1_ON:
        return []
    try:
        return _groups(tac, st, foes, used)
    except Exception as e:  # noqa: BLE001
        try:
            if not tac.__dict__.get("_two1_gerr"):
                tac.__dict__["_two1_gerr"] = True
                tac.log("TWO1 error (groups): %s" % e)
        except Exception:  # noqa: BLE001
            pass
        return []


def _groups(tac, st, foes, used):
    m = tac.__dict__.get("_two1")
    if not owns(tac):
        return []
    now = int(st.get("tick") or 0)
    his = known(foes)
    A = [e for e in his if e["id"] in m["main"]]
    B = [e for e in his if e["id"] in m["second"]]
    own = [u for u in tac.own(st) if not u.get("routing")]
    body = [u for u in own if not _gen(tac, u)] or own
    if not B or not body:
        return []
    oc = army_centre(tac, body)
    lead = min(B, key=lambda e: (min(_d(_p(e), _p(u)) for u in body), e["id"]))
    g = _front2(tac, st, m, foes, B, lead, oc, own, used, now) if m["mode"] == "split" else \
        _delay(tac, st, m, foes, A, B, lead, oc, own, used, now)
    if not g:
        return []
    used |= set(g["units"])
    return [g]


def _front2(tac, st, m, foes, B, lead, oc, own, used, now):
    LK, by = _mod("twai_linekeep"), st.get("by_id") or {}
    taken = busy(tac, st, used)
    m["f2"] = [i for i in m["f2"] if i in by and (by[i].get("men") or 0) > 0 and not by[i].get("routing")]
    gone = [i for i in m["f2"] if i in taken]
    if gone:
        tac.log("TWO1: the second front loses %s (taken by another module)" % ", ".join(gone))
        m["f2"] = [i for i in m["f2"] if i not in taken]
    mem = [by[i] for i in m["f2"]]
    cands = pool(tac, st, own, foes, taken)
    new, r = pick(tac, B, cands, mem)
    add = [u for u in new if u["id"] not in m["f2"]]
    if add:
        m["f2"] += [u["id"] for u in add]
        tac.log("TWO1: second front against %s: %s (power %d of his %d, ratio %.2f, needs %.1f)" % (
            _names(B), _names(new), round(sum(_pw(tac, u) for u in new)), round(sum(_pw(tac, e) for e in B)), r,
            TWO1_HOLD_R))
    if r < TWO1_HOLD_R:
        _say(tac, m, "short", now, "TWO1: the second front holds only %.2f against %s (no free unit out of line 1)" % (
            r, _names(B)))
    units = [i for i in m["f2"] if i not in taken and not LK.melee(by[i], foes)]
    if not units:
        return None
    k = min(TWO1_HOLD_M, 0.5 * _d(oc, _p(lead)))
    v = _unit(lead["x"] - oc[0], lead["z"] - oc[1]) or (0.0, 1.0)
    hp = (oc[0] + v[0] * k, oc[1] + v[1] * k)
    for i in units:
        tac.notes[i] = "TWO1: second front, holds against %s" % lead["id"]
    return {"name": NAME, "units": units, "task": "move", "to": _r(hp), "shape": "line", "face": _r(_p(lead)),
            "run": True, "engage_within_m": TWO1_FRONT_ENGAGE_M}


def _delay(tac, st, m, foes, A, B, lead, oc, own, used, now):
    """Concentrate: at most one fast rider delays B (DD1's delay and back moves). Returns its group or None."""
    DD, LK, T, by = _mod("twai_detail"), _mod("twai_linekeep"), _mod("twai_tactics"), st.get("by_id") or {}
    taken = busy(tac, st, used)
    d = m["delay"]
    if d:
        u = by.get(d["id"])
        if u is None or not (u.get("men") or 0) > 0 or u.get("routing"):
            tac.log("TWO1: delay rider %s %s" % (d["id"], "routs" if u is not None and (u.get("men") or 0) > 0
                                                   else "is lost"))
            d = m["delay"] = None
        elif d["id"] in taken:
            tac.log("TWO1: delay rider %s taken by another module" % d["id"])
            d = m["delay"] = None
    tj = t_join(tac, B, A or B, oc) if A else 1e9
    if d and d["mode"] == "out":
        u = by[d["id"]]
        close = [e for e in foes if _d(_p(e), _p(u)) <= DD.DD_SURROUND_M and not e.get("routing")]
        spears = [e for e in tac.contacts(u, foes) if _spear(tac, e)]
        why = ("%d enemies within %d m" % (len(close), DD.DD_SURROUND_M) if len(close) >= 2 else
               "half its men lost" if (u.get("men") or 0) < DD.DD_WORN * d["m0"] else
               "in contact with the spears %s" % spears[0]["id"] if spears else
               "his %s stays away (%d s)" % (_names(B), round(tj)) if tj > TWO1_DELAY_S * DD.DD_AWAY else None)
        if why:
            d["mode"], d["tb"] = "back", now
            tac.log("TWO1: delay rider %s falls back to the army (%s)" % (d["id"], why))
    if d and d["mode"] == "back":
        u = by[d["id"]]
        if _d(_p(u), oc) <= DD.DD_BACK_DONE_M or now - d["tb"] >= DD.DD_BACK_S:
            tac.log("TWO1: delay rider %s is back with the army" % d["id"])
            m["banned"][d["id"]] = now
            m["delay"] = None
            return None
        return DD._back_group(tac, u, oc)
    if d is None and tj < TWO1_DELAY_S:
        O = sum(_pw(tac, u) for u in own)
        pa = sum(_pw(tac, e) for e in A) or 1.0
        best = None
        for u in own:
            uid = u["id"]
            if (uid in taken or (tac.roles or {}).get(uid) not in WINGS or _gen(tac, u) or not _rider(tac, u)
                    or LK.melee(u, foes) or now - m["banned"].get(uid, -10 ** 9) < DD.DD_REUSE_S):
                continue
            if (O - _pw(tac, u)) / pa < TWO1_DETAIL_R - TWO1_BAND:
                continue   # not cheap: the rest would not hold the ratio against A
            mc = _role(tac, u) == "missile_cav"
            key = (0 if mc else 1, -_speed(tac, u), _d(_p(u), _p(lead)), uid)
            if best is None or key < best[0]:
                best = (key, u)
        if best is None:
            _say(tac, m, "nodelay", now, "TWO1: no cheap fast rider to delay his %s (joins in %d s)" % (
                _names(B), round(tj)))
            return None
        u = best[1]
        d = m["delay"] = {"id": u["id"], "m0": max(1, u.get("men") or 1), "t0": now, "mode": "out", "tb": None}
        tac.log("TWO1: delay rider %s against his %s (joins in %d s), the rest beats %s" % (
            u["id"], _names(B), round(tj), _names(A)))
    if d:
        return DD._delay_group(tac, st, by[d["id"]], B, lead, oc)
    return None
