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
    pairs = _match(units, [e for e in ahead if e["id"] not in held], cost, lane)
    taken = dict(held)
    taken.update({e["id"]: uid for uid, e in pairs.items()})
    out, why = dict(pairs), {}
    for u in units:
        if u["id"] in pairs:
            continue
        sl, wu = slot_lat[u["id"]], LK.width(u)
        lap = [e for e in ahead if abs(lat_of(e) - sl) <= (wu + LK.width(e)) / 2.0]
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
