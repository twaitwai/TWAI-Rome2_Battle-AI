"""twai_pairgreedy.py - PG1 (owner 23.11.): from the 100 m fixing on, line 1 is paired nearest first and nobody
crosses.

Why: game test G-FX23 (20261122_231325). Battle 2 GL978 "PR1: contact A1.7 - E1.2 (22 m), assigned by distance:
A1.2 - E1.2 (82 m), A1.6 - E1.4 (75 m)": A1.7's contact enemy was not reserved (a unit another job holds is not in
PR1's `mine`), the crossing test `_crosses` used current positions with a 400 m2 threshold (A1.2 and A1.6 overlapped
7 m apart, la * le = -154 passed), and A1.3 got nothing (E1.4 at 99 m beyond PR1_BLOCK_M 90).
Owner 23.11.: "the phalanx unit nearest to an enemy foot unit gets it, both are busy, then the next free own unit with
the nearest free enemy, and so on, so nobody crosses."

Rule (switch PG1_ON; hooks at the top of twai_pairfront._frozen and _contact, from the 100 m fixing on):
- Kept: a unit of PR1's line in melee keeps its enemy (NR1, PR1's _melee_pair).
- Reserved: every enemy foot unit in melee with any own unit (also one held by another job: a Claude hold, a plan
  task, a relief) or under an own attack order (last tick's groups) of a unit within PG1_RESERVE_M. A line unit of the
  fixed order in such a fight counts as a fixed pair for the crossing test.
- Candidates: enemy foot within PG1_PAIR_M of the unit (pikes and hoplites too, PR1_BLOCK_M 90 is not used here), not
  more than CONTACT behind it, inside its frontal lane: laterally within the half widths + PG1_LANE_M of its fixed
  slot lateral (owner rule FL1: no free enemy outside the lane). Blocked pairs (tac.blocked) are left out. The current
  pair counts PR1_SWITCH_M nearer (hysteresis).
- Pick: first the nearest pair of a phalanx unit (pike or hoplite), then the globally nearest free pair, and so on.
  A pair whose order is inverted against a pair taken before or a fixed pair by more than PG1_CROSS_M is skipped:
  the own order is the fixed slot laterals (PR1 place, BO1 order), never the current positions; the enemy order is
  their lateral places. A unit whose nearest enemy would cross takes the next non-crossing one or none (PR1's late
  pass then holds it level in its fixed slot).
- The fixed order is never changed (BO1 order wins, nothing swaps after 100 m).
- PG1b (owner 23.11., rebuilt 29.11., part switch PG1B_ON): an enemy foot unit that touches a line unit beside that
  unit's melee pair is busy too (the line unit fights both): no other line unit doubles on it. Only this pairing
  skips it; a free own unit takes another free enemy in its lane, and flank jobs of other modules are not touched.
  The busy mark and the melee pair are held PG1B_HOLD_S after the last touch (no thrashing at the 25 m edge).
Never raises: on an error PR1's own pairing runs ("PG1 error: ...").
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import twai_linekeep as LK
import twai_pikefront as PF   # PIKE1: a pike in the lane costs more (the cover first)

PG1_ON = True            # owner 23.11.: new switches on
PG1_PAIR_M = 150.0       # candidates: enemy foot within this of the unit (raises PR1_BLOCK_M 90 for the block)
PG1_LANE_M = 20.0        # frontal lane: laterally within the half widths + this of the unit's fixed slot lateral
PG1_CROSS_M = 5.0        # two pairs cross when the enemy order is inverted by more than this against the fixed order
PG1_RESERVE_M = 40.0     # an enemy under an own attack order of a unit this close is reserved for that unit
PG1B_ON = True           # PG1b (owner 23.11./29.11.): an enemy touching a line unit beside its melee pair is busy too
PG1B_HOLD_S = 5.0        # PG1b: a busy mark and a melee pair are held this long after the last touch (edge flicker)


def _prf():
    return LK._mod("twai_pairfront")


def pairs(tac, st, m, mine, foes):
    """(pairs {uid: eid}, taken [(uid, eid, d)]) for PR1's line units mine, or None (switch off, error: PR1 decides)."""
    if not PG1_ON:
        return None
    try:
        return _pairs(tac, st, m, mine, foes)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "PG1", e)
        return None


def _frame(tac):
    fwd, lat = LK.axes(tac)
    return tuple(getattr(tac, "anchor", None) or (0.0, 0.0)), fwd, lat


def slot_lats(tac, st, m):
    """Fixed slot lateral of each unit of PR1's order (PR1 place, from the anchor of this tick)."""
    a, _fwd, lat = _frame(tac)
    return {x: LK.dot((p[0] - a[0], p[1] - a[1]), lat) for x, p in (m.get("place") or {}).items()}


def crosses(sl, lat_e, u1, e1, u2, e2):
    """True when u1-e1 and u2-e2 cross: the enemy order is inverted against the fixed own order (sl: own fixed slot
    laterals) by more than PG1_CROSS_M. Pairs on the same enemy or of the same unit never cross."""
    if e1 == e2 or u1 == u2 or u1 not in sl or u2 not in sl or e1 not in lat_e or e2 not in lat_e:
        return False
    ds, de = sl[u1] - sl[u2], lat_e[e1] - lat_e[e2]
    return ds * de < 0 and abs(de) > PG1_CROSS_M


def crosses_by(tac, by, u1, e1, u2, e2):
    """twai_pairfront._crosses with PG1 on: crosses() on PR1's fixed slot laterals (current lateral for a unit
    without one) and the enemies' lateral places."""
    a, _fwd, lat = _frame(tac)
    lo = lambda x: LK.dot((by[x]["x"] - a[0], by[x]["z"] - a[1]), lat)   # noqa: E731
    sl = slot_lats(tac, {}, tac.__dict__.get("_pr1") or {})
    for x in (u1, u2):
        if x in by:
            sl.setdefault(x, lo(x))
    return crosses(sl, {x: lo(x) for x in (e1, e2) if x in by}, u1, e1, u2, e2)


def reserved(tac, st, mine, ff):
    """{eid: own uid} of enemy foot in melee with an own unit outside mine, or under an attack order (last tick's
    groups) of an own unit outside mine within PG1_RESERVE_M."""
    PRF = _prf()
    mids = {u["id"] for u in mine}
    by = st.get("by_id") or {}
    live = {e["id"]: e for e in ff}
    out = {}
    own = [o for o in tac.own(st) if o["id"] not in mids and not TRIP.rt(o, "T01-357", "twai_pairgreedy.reserved")]
    for o in own:
        for e in PRF._touch(o, ff):
            out.setdefault(e["id"], o["id"])
    for g in getattr(tac, "last_groups", None) or []:
        tgt = g.get("target")
        if g.get("task") != "attack" or tgt not in live:
            continue
        for x in g.get("units") or []:
            if x in mids or x not in by or by[x].get("side") != "A" or by[x].get("routing"):
                continue
            if LK.d_(LK.p_(by[x]), LK.p_(live[tgt])) <= PG1_RESERVE_M:
                out.setdefault(tgt, x)
    return out


def _busy(tac, PRF, now, mine, free, foes, ff, out, fixed, used):
    """PG1b: every enemy foot touching a line unit with a melee pair is busy (added to used), not only the pair. A
    melee pair and a busy mark are held PG1B_HOLD_S after the last touch while the enemy stays within CONTACT +
    PR1_MELEE_KEEP_M of the unit, so a touch flickering at the 25 m edge changes nothing (no target thrashing).
    Returns the units still free."""
    h = tac.__dict__.get("_pg1b")
    if not isinstance(h, dict) or now < h.get("tick", now):   # first call or a new battle (tick went back)
        h = tac.__dict__["_pg1b"] = {"tick": now, "melee": {}, "busy": {}}
    h["tick"] = now
    keep = LK.T().CONTACT + PRF.PR1_MELEE_KEEP_M
    live = {e["id"]: e for e in foes}
    near = lambda u, eid: eid in live and LK.d_(LK.p_(u), LK.p_(live[eid])) < keep   # noqa: E731
    rest = []
    for u in free:   # a unit whose melee pair left the touch a moment ago keeps it (held, still within keep)
        mp = (h["melee"].get(u["id"]) or (None, -1))
        if mp[0] not in used and now <= mp[1] and near(u, mp[0]):
            out[u["id"]] = fixed[u["id"]] = mp[0]
            used.add(mp[0])
        else:
            rest.append(u)
    units = {u["id"]: u for u in mine}
    for uid, eid in fixed.items():
        u = units[uid]
        if PRF._touch(u, [live[eid]] if eid in live else []):
            h["melee"][uid] = (eid, now + PG1B_HOLD_S)
        for e in PRF._touch(u, ff):
            h["busy"][e["id"]] = (uid, now + PG1B_HOLD_S)
    for eid, (uid, until) in list(h["busy"].items()):
        if now > until or eid not in live:
            h["busy"].pop(eid, None)
        elif uid in fixed and near(units[uid], eid):   # its line unit still fights its pair close to it
            used.add(eid)
    return rest


def _pairs(tac, st, m, mine, foes):
    PRF = _prf()
    now = st.get("tick") or 0
    a, fwd, lat = _frame(tac)
    ff = PRF.foot_foes(tac, foes)
    lat_of = lambda u: LK.dot((u["x"] - a[0], u["z"] - a[1]), lat)   # noqa: E731
    lat_e = {e["id"]: lat_of(e) for e in ff}
    sl = slot_lats(tac, st, m)
    for u in mine:
        sl.setdefault(u["id"], lat_of(u))
    out, used, fixed = {}, set(), {}
    free = []
    for u in mine:
        mp = PRF._melee_pair(tac, u, foes)
        if mp is not None:
            out[u["id"]] = fixed[u["id"]] = mp
            used.add(mp)
        else:
            free.append(u)
    if PG1B_ON:   # PG1b: an enemy beside a line unit's melee pair is busy too; marks and melee pairs held PG1B_HOLD_S
        free = _busy(tac, PRF, now, mine, free, foes, ff, out, fixed, used)
    by = st.get("by_id") or {}
    for eid, ox in reserved(tac, st, mine, ff).items():
        used.add(eid)
        if ox in by and ox in (m.get("order") or ()):   # a line unit held by another job: a fixed pair
            sl.setdefault(ox, lat_of(by[ox]))
            fixed.setdefault(ox, eid)
    c = LK.T().CONTACT
    cand = []
    for u in free:
        uid, lu, pu = u["id"], sl[u["id"]], LK.dot(LK.p_(u), fwd)
        cur = (tac.assign.get(uid) or (None,))[0]
        ph = PRF._phalanx(tac, u)
        for e in ff:
            eid = e["id"]
            if eid in used or tac.blocked(uid, eid, now):
                continue
            d = LK.d_(LK.p_(u), LK.p_(e))
            if d > PG1_PAIR_M or LK.dot(LK.p_(e), fwd) < pu - c:
                continue
            if abs(lat_e[eid] - lu) > (LK.width(u) + LK.width(e)) / 2.0 + PG1_LANE_M:
                continue
            pen = PF.pair_pen(tac, st, u, e) if PF.PIKE1_ON else 0.0   # PIKE1: a pike in the lane costs more
            cand.append((d - (PRF.PR1_SWITCH_M if eid == cur else 0.0) + pen, d, uid, eid, ph))   # PIKE1: pen
    cand.sort(key=lambda q: (q[0], q[1], q[2], q[3]))
    taken = []

    def ok(uid, eid):
        return not any(crosses(sl, lat_e, uid, eid, x, y) for x, y in list(fixed.items()) + list(out.items()))
    first = next((q for q in cand if q[4] and ok(q[2], q[3])), None)   # owner: the phalanx unit nearest gets it
    for q in ([first] if first else []) + cand:
        _k, d, uid, eid, _ph = q
        if uid in out or eid in used or not ok(uid, eid):
            continue
        out[uid] = eid
        used.add(eid)
        taken.append((uid, eid, d))
    return out, taken
