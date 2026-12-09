"""twai_blocktarget.py - BA2 (owner 23.11.): each unit of the phalanx block binds the enemy in front of its OWN slot.

Why: game test 20261123_200448 battle 1 (20:12 to 20:14). SO1/BA1 sent the block A1.3, A1.2, A1.6 into E1.4, E1.5,
E1.2; A1.3 and A1.6 stood on the same spot (BO1 order A1.3, A1.2, A1.6 while they still crossed) and both went onto
E1.4, H2 bounced them ("H2: A1.6 queued behind A1.3 vs E1.4" and back) for a minute, E1.5 and E1.2 stayed free.
Owner rule: two block units never go onto the same enemy while another enemy in front of the block (its frontage plus
a margin) is not bound by any own unit. Only when every enemy in front is bound may a spare join one, on its side.

Rule (`assign`, hook in twai_pikewall._battle after the per-slot pick):
- Enemies in front: not routing, depth from CONTACT behind the wall line to the engage distance beyond it (as PKW1),
  lateral span within the block frontage plus BA2_MARGIN_M.
- One to one by slot: block units in slot order (left to right) and the enemies by lateral place (left to right) are
  matched in order (no crossing), most pairs first, then the smallest sum of |slot - enemy| (an enemy already in melee
  with an own unit outside the block costs BA2_BOUND_PEN_M more, last tick's target BA2_KEEP_M less).
- More units than enemies: a spare joins the bound enemy that overlaps its own slot (beside the holder, its side),
  else it holds its slot as the block's flank (no target). Never behind another block unit.
- An enemy a block member in melee already binds (exempt from the wall, PKW1 `block_ids`) is no pair target for the
  others; only a spare overlapping it may join it.
- PR1 contact pairs of block members (`pr1`, hook in twai_pikewall._phx_battle): PR1 keeps distinct pairs; when two
  members share an enemy or one is on an enemy a member in melee binds, the slot owner keeps it, the others take their
  free BA2 target or hold their slot.
- H2 (`held`, hook in twai_front2._spread): a block member with a BA2 assignment of the last tick is not queued or sent
  elsewhere by H2 (it keeps the side it comes from in H2's book).
BA2b (switch BA2B_ON, OS1 30.11., game test 20261130_000308 battle 2: BA2 kept A1.3 on E1.4 that A1.2 already held
in front of its own slot, A1.3 walked onto A1.2): no pair beyond the lane (|slot - enemy| at most (own + enemy width) / 2
+ BA2B_LANE_M); a spare joins an enemy only when its holder is losing (twai_oneside.holder_losing, the H4 test) or no
own unit holds it; in `pr1` the member already touching a shared enemy keeps it, a spare joins it only beside a losing
holder.
BA2c (switch BA2C_ON, fix 05.12.2026, game test 20261205_130221: WS1b braced A1.6 against E1.6 28 m beside its slot
while BA2 gave it E1.4 straight ahead; the straight attack walked it 20 m sideways, a 22 m gap opened beside the pike):
`walks_off` says when a block member attacking an enemy head on (its centre walks onto the enemy's lateral place)
leaves the block's front: its centre more than BA2_MARGIN_M beyond the block frontage, or, for an enemy that is not its
BA2 slot target, an edge gap to a block neighbour's slot more than BA2C_TOL_M above the wall gap or as far into it.
BA2 pairs and spares keep the frontage rule (`_off`). WS1b (twai_brace: no new brace; a latched brace stays until
impact), PR1b's front foe and `pr1` (a PR1 pair goes to the free BA2 target, else it is dropped: the member holds its
slot as the block's flank) ask it. Riders never walk off (A2b: the brace against riders wins). A member within CONTACT
of its enemy (its melee, A3/A4) or braced keeps its target. No fresh BA2 map for the member: no change. Log
"BA2c: A1.6 does not take E1.6 (WS1b brace): it would walk 36 m off its slot (gap 38 m to A1.2), it holds its slot as
the block's flank", once per member, enemy and site.
Log "BA2:" only when the assignment changes. Never raises. Switch BA2_ON.
"""
import twai_linekeep as LK

BA2_ON = True             # owner 23.11.: new switches on
BA2_MARGIN_M = 20.0       # guessed: an enemy this far beside the block frontage still counts as in front of it
BA2_BOUND_PEN_M = 60.0    # guessed: an enemy in melee with an own unit outside the block counts as this much farther
BA2_KEEP_M = 8.0          # guessed: last tick's target counts as this much nearer (no flicker between two enemies)
BA2_HELD_S = 3            # an assignment this old (ticks) still keeps H2 off the member
BA2B_ON = True            # OS1 (owner 30.11.): lane cap, a spare joins only a losing holder, the touching member keeps
BA2B_LANE_M = 5.0         # chosen by us (brief): a pair may lie this far beyond the touching lane of slot and enemy
BA2C_ON = True            # fix 05.12.2026 (game test 20261205_130221): no block member walks off the block's front
BA2C_TOL_M = 8.0          # guessed, owner to tune: an attack may open the edge gap to a block neighbour by this much
                          # (2 m wall gap + 8 = 10 m, SKV1_GAP_M: from 10 m between two edges it is a gap)


def _now(st):
    return st.get("tick") or 0


def _mem(tac, now):
    m = tac.__dict__.get("_ba2")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_ba2"] = {"tick": None, "map": {}, "said": {}, "key": None}
    return m


def _front(foes, lat_of, prog, lo, hi, s_line, eng, contact):
    out = []
    for e in foes:
        if e.get("routing"):
            continue
        le, we = lat_of(e), LK.width(e) / 2.0
        if le + we >= lo - BA2_MARGIN_M and le - we <= hi + BA2_MARGIN_M and \
                s_line - contact <= prog(e) <= s_line + eng:
            out.append(e)
    return sorted(out, key=lambda e: (lat_of(e), e["id"]))


def _match(units, enemies, cost, ok=None):
    """Order preserving match of units (slot order) and enemies (lateral order): most pairs, then the least cost.
    ok(u, e) False: no pair (BA2b lane cap). {uid: enemy}."""
    n, k = len(units), len(enemies)
    big = 10.0 ** 6
    best = [[(0.0, None)] * (k + 1) for _ in range(n + 1)]   # best[i][j]: score of units[i:] with enemies[j:]
    for i in range(n - 1, -1, -1):
        for j in range(k, -1, -1):
            opts = [(best[i + 1][j][0], "skip_u")]
            if j < k:
                opts.append((best[i][j + 1][0], "skip_e"))
                if ok is None or ok(units[i], enemies[j]):
                    opts.append((best[i + 1][j + 1][0] + big - cost(units[i], enemies[j]), "pair"))
            best[i][j] = max(opts, key=lambda o: o[0])
    out, i, j = {}, 0, 0
    while i < n and j <= k:
        how = best[i][j][1]
        if how == "pair":
            out[units[i]["id"]] = enemies[j]
            i, j = i + 1, j + 1
        elif how == "skip_e":
            j += 1
        else:
            i += 1
    return out


def assign(tac, st, block, slot_lat, foes, s_line, eng, a, fwd, lat):
    """twai_pikewall._battle hook: {uid: enemy} for the block members (block in slot order), or None (switch off, a
    single member, no enemy in front: PKW1/PHX1's per-slot pick as before). Never raises."""
    if not BA2_ON or len(block) < 2:
        return None
    try:
        return _assign(tac, st, block, slot_lat, foes, s_line, eng, a, fwd, lat)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "BA2", e)
        return None


def _assign(tac, st, block, slot_lat, foes, s_line, eng, a, fwd, lat):
    now = _now(st)
    m = _mem(tac, now)
    lat_of = lambda u: LK.dot((u["x"] - a[0], u["z"] - a[1]), lat)   # noqa: E731
    prog = lambda u: LK.dot(LK.p_(u), fwd)   # noqa: E731
    units = sorted(block, key=lambda u: slot_lat[u["id"]])
    lo = min(slot_lat[u["id"]] - LK.width(u) / 2.0 for u in units)
    hi = max(slot_lat[u["id"]] + LK.width(u) / 2.0 for u in units)
    ahead = _front(foes, lat_of, prog, lo, hi, s_line, eng, LK.T().CONTACT)
    m["geo"] = {"a": (float(a[0]), float(a[1])), "lat": (float(lat[0]), float(lat[1])), "lo": lo, "hi": hi,
                "slot": {u["id"]: float(slot_lat[u["id"]]) for u in units}, "w": {u["id"]: LK.width(u) for u in units},
                "order": [u["id"] for u in units]}   # BA2c: the block's slot frame of this tick
    m["tick"] = now
    if not ahead:
        m["map"] = {}
        return None
    ids = {u["id"] for u in units}
    others = [u for u in tac.own(st) if u["id"] not in ids and not u.get("routing")]
    bound = {e["id"] for e in ahead if any(LK.d_(LK.p_(o), LK.p_(e)) <= LK.T().CONTACT for o in others)}
    last = dict(m.get("map") or {})
    held = _held(tac, st, ids, ahead)   # enemies a block member in melee (exempt from the wall) already binds
    m["held"] = held

    def cost(u, e):
        c = abs(slot_lat[u["id"]] - lat_of(e))
        if e["id"] in bound:
            c += BA2_BOUND_PEN_M
        if last.get(u["id"]) == e["id"]:
            c -= BA2_KEEP_M
        return c

    lane = (lambda u, e: abs(slot_lat[u["id"]] - lat_of(e)) <= (LK.width(u) + LK.width(e)) / 2.0   # noqa: E731
            + BA2B_LANE_M) if BA2B_ON else None   # BA2b: no pair beyond the lane
    wd, order = {u["id"]: LK.width(u) for u in units}, [u["id"] for u in units]
    inside = (lambda u, e: LK.is_cav_u(tac, e) or not _off(u["id"], lat_of(e), slot_lat, wd, order, lo, hi,   # noqa
                                                           True)) if BA2C_ON else (lambda u, e: True)
    if BA2C_ON:   # BA2c: no pair that walks the member off the block's front (frontage, gap to a neighbour)
        lane = (lambda u, e, f=lane: (f is None or f(u, e)) and inside(u, e))   # noqa: E731
    pairs = _match(units, [e for e in ahead if e["id"] not in held], cost, lane)
    taken = dict(held)
    taken.update({e["id"]: uid for uid, e in pairs.items()})
    out, why = dict(pairs), {}
    for u in units:
        if u["id"] in pairs:
            continue
        sl, wu = slot_lat[u["id"]], LK.width(u)
        lap = [e for e in ahead if abs(lat_of(e) - sl) <= (wu + LK.width(e)) / 2.0 and inside(u, e)]
        if lap:   # every enemy in front is bound: join the one overlapping its own slot, beside its holder
            e = min(lap, key=lambda f: (abs(lat_of(f) - sl), f["id"]))
            hu = _holder(tac, st, e, taken.get(e["id"]), others) if BA2B_ON else None
            if hu is not None and not _losing(tac, st, hu, foes):   # BA2b: only beside a losing holder
                why[u["id"]] = "holds its slot (%s holds %s, not losing)" % (hu["id"], e["id"])
                continue
            out[u["id"]] = e
            why[u["id"]] = "beside %s on %s" % (taken.get(e["id"], "the line"), e["id"])
        else:
            why[u["id"]] = "holds its slot as the block's flank"
    out = LK._mod("twai_phalclose").ba2_keep(tac, st, units, out, ahead, held, why, lane)   # PHC1: targets kept 20 s
    m["map"] = {u["id"]: (out[u["id"]]["id"] if u["id"] in out else None) for u in units}
    key = tuple(sorted(m["map"].items(), key=lambda kv: kv[0]))
    if key != m.get("key"):
        m["key"] = key
        parts = ["%s %s" % (u["id"], why.get(u["id"]) or ("on " + out[u["id"]]["id"])) for u in units]
        tac.log("BA2: block targets by slot: %s (enemy in front %s)" % (", ".join(parts),
                                                                        ", ".join(e["id"] for e in ahead[:6])))
    return out


def _holder(tac, st, e, hid, others):
    """BA2b: the own unit holding e: its block holder (pair or member in melee), else the nearest other own unit in
    contact with it, else None."""
    by = st.get("by_id") or {}
    if hid in by:
        return by[hid]
    near = [o for o in others if LK.d_(LK.p_(o), LK.p_(e)) <= LK.T().CONTACT]
    return min(near, key=lambda o: (LK.d_(LK.p_(o), LK.p_(e)), o["id"])) if near else None


def _losing(tac, st, h, foes):
    try:
        return bool(LK._mod("twai_oneside").holder_losing(tac, h, list(foes), _now(st)))
    except Exception:  # noqa
        return False


def _held(tac, st, ids, ahead):
    """{enemy id: holder} for the enemies in front that a phalanx member outside `ids` (exempt: in melee) touches."""
    try:
        phal = set(LK._mod("twai_pikewall").block_ids(tac, st)) - set(ids)
        by = st.get("by_id") or {}
        touch = LK._mod("twai_noretreat").touching
        out = {}
        for x in sorted(phal):
            if x in by:
                for e in touch(by[x], ahead):
                    out.setdefault(e["id"], x)
        return out
    except Exception:  # noqa
        return {}


def pr1(tac, st, attack, live):
    """twai_pikewall._phx_battle hook for PR1's contact pairs of block members {uid: enemy}. PR1 keeps its pairs while
    no two block members share an enemy and none is on an enemy a member in melee already binds (it owns the pairing
    in contact). Otherwise the slot owner BA2 gives that enemy keeps it, a spare BA2 lets join beside keeps it, the
    others take their free BA2 slot target, else they drop the pair and hold their slot (the flank). Without a BA2 map
    this tick: unchanged. Never raises."""
    try:
        m = tac.__dict__.get("_ba2")
        if not BA2_ON or not m or m.get("tick") != _now(st) or not m.get("map"):
            return attack
        mp, held = m["map"], m.get("held") or {}   # mp in slot order (left to right)
        attack = _no_walk(tac, st, attack, live, mp) if BA2C_ON else attack   # BA2c: no pair off the block's front
        on = {}
        for uid in mp:
            if uid in attack:
                on.setdefault(attack[uid]["id"], []).append(uid)
        bad = {eid for eid, us in on.items() if len(us) > 1 or eid in held}
        if not bad:
            return attack
        out = {uid: e for uid, e in attack.items() if uid not in mp or e["id"] not in bad}
        taken = set(held) | {e["id"] for e in out.values()}
        loose = [x for x in mp if x in attack and attack[x]["id"] in bad]
        keeper = dict(held)
        if BA2B_ON:   # BA2b: the member already touching a shared, not yet bound enemy keeps it
            by = st.get("by_id") or {}
            for uid in sorted([x for x in loose if x in by and attack[x]["id"] not in taken and LK.d_(
                    LK.p_(by[x]), LK.p_(attack[x])) <= LK.T().CONTACT],
                    key=lambda x: (LK.d_(LK.p_(by[x]), LK.p_(attack[x])), x)):
                eid = attack[uid]["id"]
                if eid not in taken:
                    out[uid] = attack[uid]
                    taken.add(eid)
                    keeper[eid] = uid
                    loose.remove(uid)
        for uid in list(loose):   # the slot owner of a shared, not yet bound enemy keeps it
            eid = attack[uid]["id"]
            if mp.get(uid) == eid and eid not in taken:
                out[uid] = attack[uid]
                taken.add(eid)
                keeper[eid] = uid
                loose.remove(uid)
        for uid in loose:
            eid, t = attack[uid]["id"], mp.get(uid)
            by = st.get("by_id") or {}
            if t == eid and BA2B_ON and keeper.get(eid) in by and not _losing(tac, st, by[keeper[eid]],
                                                                               live.values()):
                continue   # BA2b: no spare beside a holder that is not losing: it holds its slot
            if t == eid:   # BA2 lets this spare join beside the holder (no free enemy in front)
                out[uid] = attack[uid]
            elif t and t in live and t not in taken:
                out[uid] = live[t]
                taken.add(t)
        return out
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "BA2", e)
        return attack


def held(tac, uid, now):
    """twai_front2._spread hook: True when uid is a block member with a BA2 assignment of the last ticks (H2 neither
    queues it nor sends it elsewhere). Never raises."""
    try:
        m = tac.__dict__.get("_ba2")
        if not BA2_ON or not m or uid not in (m.get("map") or {}):
            return False
        return 0 <= (now or 0) - (m.get("tick") or 0) <= BA2_HELD_S
    except Exception:  # noqa
        return False


def _off(uid, le, slot, w, order, lo, hi, own):
    """BA2c geometry: why member uid with its centre on lateral le leaves the block's front, else "". slot, w, order:
    the block's slot frame; own: le is its BA2 slot target, the enemy in front of its own slot (frontage only: BA2b's
    lane and the owner's one-to-one rule of 23.11. already place it)."""
    su, wu = slot[uid], w[uid]
    out = max(lo - BA2_MARGIN_M - le, le - hi - BA2_MARGIN_M)   # its centre beyond the frontage and the margin
    if out > 0.0:
        return "%.0f m off its slot, %.0f m beyond the block frontage and its %.0f m margin" % (abs(le - su), out,
                                                                                            BA2_MARGIN_M)
    if own:
        return ""
    k = order.index(uid)
    for n in order[max(0, k - 1):k + 2]:
        if n == uid:
            continue
        side, half = (1.0 if slot[n] > su else -1.0), (wu + w[n]) / 2.0
        g0, g1 = side * (slot[n] - su) - half, side * (slot[n] - le) - half
        if g1 > g0 + BA2C_TOL_M:
            return "%.0f m off its slot (gap %.0f m to %s)" % (abs(le - su), g1, n)
        if g1 < g0 - BA2C_TOL_M:
            return "%.0f m off its slot (into %s, overlap %.0f m)" % (abs(le - su), n, -g1)
    return ""


def walks_off(tac, st, uid, e):
    """BA2c: why block member uid attacking enemy e head on (its centre walks onto e's lateral place) would leave the
    block's front ("" when it would not): its centre more than BA2_MARGIN_M beyond the block frontage, or, unless e is
    its BA2 slot target, an edge gap to a block neighbour's slot more than BA2C_TOL_M above the slot gap or as far
    into the neighbour. Riders never (A2b). No fresh BA2 map with uid: "". Never raises."""
    try:
        m = tac.__dict__.get("_ba2")
        g = (m or {}).get("geo")
        if not (BA2_ON and BA2C_ON) or e is None or not g or uid not in (m.get("map") or {}) \
                or uid not in g["slot"] or not 0 <= _now(st) - (m.get("tick") or 0) <= BA2_HELD_S \
                or LK.is_cav_u(tac, e):
            return ""
        le = LK.dot((float(e["x"]) - g["a"][0], float(e["z"]) - g["a"][1]), g["lat"])
        return _off(uid, le, g["slot"], g["w"], g["order"], g["lo"], g["hi"], m["map"].get(uid) == e["id"])
    except Exception as ex:  # noqa: BLE001
        _err_c(tac, ex)
        return ""


def _err_c(tac, ex):
    """BA2c errors are logged once per battle (walks_off runs per candidate, member and tick)."""
    m = tac.__dict__.get("_ba2")
    if m is None or not m.get("err_c"):
        if m is not None:
            m["err_c"] = True
        LK.err(tac, "BA2c", ex)


def _latched(tac, uid):
    """Read only: WS1b holds a brace latch for uid (its last computed tick). Never runs the brace update."""
    if not getattr(LK._mod("twai_brace"), "WS1B_ON", False):
        return False
    return bool(((tac.__dict__.get("_ws1b") or {}).get("lat") or {}).get(uid))


def _say_c(tac, uid, e, site, why, then):
    m = tac.__dict__.get("_ba2")
    if m is None:
        return
    key = "%s %s %s" % (uid, e["id"], site)
    said = m.setdefault("said_c", {})
    if key not in said:
        said[key] = True
        tac.log("BA2c: %s does not take %s (%s): it would walk %s, %s" % (uid, e["id"], site, why, then))


def keep_front(tac, st, uid, foes, site):
    """BA2c hook (twai_brace): foes without the enemies that would walk block member uid off the block's front
    (logged once per member, enemy and site). Switch off or no fresh BA2 map: foes unchanged. Never raises."""
    if not (BA2_ON and BA2C_ON) or not foes:
        return foes
    try:
        out = []
        for e in foes:
            why = walks_off(tac, st, uid, e)
            if why:
                _say_c(tac, uid, e, site, why, "it holds its slot as the block's flank")
            else:
                out.append(e)
        return out
    except Exception as ex:  # noqa: BLE001
        _err_c(tac, ex)
        return foes


def _no_walk(tac, st, attack, live, mp):
    """BA2c in `pr1`: a member's PR1 pair that walks it off the block goes to its free BA2 slot target, else it is
    dropped (the member holds its slot as the block's flank). A member within CONTACT of its enemy or braced keeps
    it."""
    try:
        out, by = dict(attack), st.get("by_id") or {}
        for uid in mp:
            e = out.get(uid)
            if e is None or (uid in by and LK.d_(LK.p_(by[uid]), LK.p_(e)) <= LK.T().CONTACT):
                continue   # its melee (owner A3/A4)
            why = walks_off(tac, st, uid, e)
            if not why or _latched(tac, uid):
                continue   # braced: WS1b keeps its one order until impact (ARB7d)
            t = mp.get(uid)
            taken = {x["id"] for k, x in out.items() if k != uid}
            if t and t != e["id"] and t in live and t not in taken and not walks_off(tac, st, uid, live[t]):
                out[uid] = live[t]
                _say_c(tac, uid, e, "PR1 pair", why, "it takes its slot target %s" % t)
            else:
                out.pop(uid, None)
                _say_c(tac, uid, e, "PR1 pair", why, "it holds its slot as the block's flank")
        return out
    except Exception as ex:  # noqa: BLE001
        _err_c(tac, ex)
        return attack
