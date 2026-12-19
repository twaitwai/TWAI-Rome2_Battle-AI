"""twai_pairfront.py - PR1 (owner rules 3 and 4, 21.11.): frontal pairing of line 1.

Why: game test 20261121_202222. The pairing re-assigned line 1 units by matchup until melee, so units walked sideways
to their pairs, paths crossed and the line broke up. Owner 21.11.: "who fights whom is assigned by the unit stats, and
the order of the units in the line may be re-arranged to get the right pairs only until the line is about 100 m from
the enemy. After that the order is fixed, the line advances frontally, and paths never cross." Contact rule: "phalanx
line a, b, c, d, e against enemies 1 to 5. When d comes within 25 m of 4, d attacks 4. Then all the others are assigned
by distance, nearest pair first ... It must always be checked which unit is how near to which."

Rules (field only, twai_linekeep.gate; switch PR1_ON):
- Line: own line 1 foot (tac.roles line1, no missile foot, no cavalry) and the PKW1/PHX1 block members of the last tick
  (twai_pikewall.block_ids: pikes and hoplites of any role).
- Before the gap between the line and his foot (least distance, his cavalry and elephants left out) is PR1_REFORM_M:
  nothing changes, the old pairing may pair by matchup and re-order the line slots (start plan line order).
- At PR1_REFORM_M the line order is fixed (left to right by the executor slots of the last tick): "PR1: line order
  fixed at 100 m: A1.3, A1.2, A1.6, A1.8". From then on, until contact, no re-order and no crossing: before the battle
  phase the "Line 1" group keeps that order; in the battle phase every line unit in a role group (pair, line, free
  flank, others) advances straight ahead as "Line 1" (free positions: each unit at its lateral place of the fixing,
  at the depth of the nearest enemy foot in front of the line, walking, no engage reflex). Pairs are frozen: a pair stays
  while its enemy fights on; a unit without one gets the enemy foot straight ahead of it. A pair whose enemy is not
  straight ahead does not pull the unit sideways.
- Contact: as soon as a line unit is within CONTACT of an enemy foot unit, that unit attacks it, and at once all other
  line units get targets by greedy nearest assignment (all free (own, enemy) pairs sorted by distance, the nearest
  taken, both removed, until one side is used up): "PR1: contact A1.2 - E1.3 (22 m), assigned by distance: A1.6 - E1.2
  (31 m), ...". Rechecked every tick: a unit keeps its pair unless another enemy is PR1_SWITCH_M nearer. Units in
  melee keep their enemy (NR1). Blocked pairs (unreachable, LC1 refusal) are not taken. Pairs within PR1_PAIR_M (pikes
  and hoplites of the block within PR1_BLOCK_M: they move only straight ahead, owner rule 1); a unit
  left without a pair (more own than enemy units) holds its fixed place level with the fight ("Line 1", engage reflex
  kept), free for the flank jobs.
- The order is free again when his foot is more than PR1_RELEASE_M away (he went away).
Ownership: update_assign hook (twai_tactics, PR1 decides tac.assign for its line, the old pairing for the other units
passed), late pass hook at the start of twai_pikewall.apply (after LC1, before PKW1 and CO1). Never raises.
"""
import twai_linekeep as LK

PR1_ON = True            # owner 21.11.: new switches on
PR1_REFORM_M = 100.0     # from this gap between the line and his foot: line order and pairs fixed (owner "about 100 m")
PR1_RELEASE_M = 150.0    # the order is free again when his foot is farther than this from the line
PR1_SWITCH_M = 15.0      # in contact a unit switches to another enemy only when that one is this much nearer
PR1_MELEE_KEEP_M = 5.0   # a unit in melee keeps its pair while that one is within CONTACT + this (no edge flicker)
PR1_PAIR_M = 198.0       # in contact a unit is paired by distance with enemy foot up to this far (the old pairing's
                         # near radius ENGAGE_DIST x 2.2; a 90 m limit, skirmishers 50 m, lost 0.7 own units in the sim)
PR1_BLOCK_M = 90.0       # ... a block member (pike, hoplite: owner rule 1, only straight ahead) only this far (ENGAGE_DIST)
PR1_SPAN_M = 40.0        # "in front of the line": laterally within the line's span widened by this
PR1_CROSS_M2 = 400.0     # fix 22.11.: two contact pairs cross when own x enemy lateral offsets < -this (20 m x 20 m,
                         # the tactics test's crossing count); the greedy pick skips such a pair
PR1B_ON = True           # fix 02.12.2026 (game test 20261202_003728): a block member keeps the enemy in front of its
                         # slot (twai_brace.front_foe), no re-pair by distance (A1.2 went to E1.16 67 m, E1.2 in front)
FRONTAL = ("Pair", "Line 1", "Flank", "others")   # role groups whose line units advance frontally before contact


from twai_unitq import tick_or0 as _now


def _mem(tac, now):
    m = tac.__dict__.get("_pr1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_pr1"] = {"tick": None, "upd": None, "frozen": False, "order": None, "place": {},
                                    "contact": False, "first": None, "logged": False, "pairs": {}, "said": {},
                                    "inside": False}
    return m


def owns(tac):
    """True while PR1 owns the pairing of line 1 (switch on, line order fixed)."""
    m = tac.__dict__.get("_pr1")
    return bool(PR1_ON and m and m.get("frozen"))


def frozen_order(tac):
    """The fixed line order (left to right) while PR1 owns the pairing, else None."""
    m = tac.__dict__.get("_pr1")
    return list(m["order"]) if owns(tac) and m.get("order") else None


def contact_pairs(tac):
    """PR1's pairs {uid: eid} in contact, None before contact or when PR1 does not own the pairing."""
    m = tac.__dict__.get("_pr1")
    return dict(m.get("pairs") or {}) if owns(tac) and m.get("contact") else None


from twai_linekeep import is_missile_unit as _missile   # P2b T05 M1


def _phalanx(tac, u):
    """A pike (PKW1) or, with PHX1, a hoplite: a block unit that moves only straight ahead (owner rule 1)."""
    try:
        PKW = LK._mod("twai_pikewall")
        return bool(PKW.PKW1_ON and (LK.is_pike(tac, u) or (PKW.PHX1_ON and PKW.is_hoplite(tac, u))))
    except Exception:  # noqa
        return False


def _block_ids(tac, st):
    try:
        return set(LK._mod("twai_pikewall").block_ids(tac, st))
    except Exception:  # noqa
        return set()


def line_units(tac, st):
    """PR1's line: own line 1 foot (no missile foot, no cavalry, not retreating) and the block members of the last tick."""
    blk = _block_ids(tac, st)
    ret = getattr(tac, "retreating", None) or {}
    out = []
    for u in tac.own(st):
        uid = u["id"]
        if uid in ret or not LK.foot(tac, u) or _missile(tac, u):
            continue
        if (tac.roles or {}).get(uid) == "line1" or uid in blk:
            out.append(u)
    return out


def foot_foes(tac, foes):
    return [e for e in foes if not LK.mounted(tac, e)]


def _frame(tac):
    fwd, lat = LK.axes(tac)
    return tuple(getattr(tac, "anchor", None) or (0.0, 0.0)), fwd, lat


def _lat(p, a, lat):
    return LK.dot((p[0] - a[0], p[1] - a[1]), lat)


def ahead(tac, foes, line, base, reach=None):
    """Enemy foot in front of the line: laterally within the line's span (+-PR1_SPAN_M), not more than CONTACT behind
    base (a depth along fwd) and at most reach beyond it (None: any)."""
    if not line:
        return []
    a, fwd, lat = _frame(tac)
    ls = [_lat(LK.p_(u), a, lat) for u in line]
    lo, hi = min(ls) - PR1_SPAN_M, max(ls) + PR1_SPAN_M
    c = LK.T().CONTACT
    out = []
    for e in foot_foes(tac, foes):
        pe, le = LK.dot(LK.p_(e), fwd), _lat(LK.p_(e), a, lat)
        if lo <= le <= hi and pe >= base - c and (reach is None or pe <= base + reach):
            out.append(e)
    return out


def lane_enemy(tac, u, foes):
    """The enemy foot straight ahead of u (its lateral frontage overlaps u's), the nearest along fwd, or None."""
    a, fwd, lat = _frame(tac)
    lu, pu = _lat(LK.p_(u), a, lat), LK.dot(LK.p_(u), fwd)
    c = LK.T().CONTACT
    cand = [e for e in foot_foes(tac, foes) if abs(_lat(LK.p_(e), a, lat) - lu) <= (LK.width(u) + LK.width(e)) / 2.0
            and LK.dot(LK.p_(e), fwd) >= pu - c]
    return min(cand, key=lambda e: (LK.dot(LK.p_(e), fwd), e["id"])) if cand else None


def _slot_lats(tac, st, uids):
    """Lateral place of each unit by its executor slot of the last tick (the move group that held it), else where it
    stands."""
    a, _fwd, lat = _frame(tac)
    by = st.get("by_id") or {}
    out = {}
    for g in getattr(tac, "last_groups", None) or []:
        mine = [x for x in g.get("units") or [] if x in uids and x not in out]
        if not mine or g.get("task") != "move":
            continue
        sl = LK.slots(g, st)
        for x in mine:
            if x in sl:
                out[x] = _lat(sl[x], a, lat)
    for x in uids:
        if x not in out and x in by:
            out[x] = _lat(LK.p_(by[x]), a, lat)
    return out


def _gap(tac, line, foes):
    ff = foot_foes(tac, foes)
    if not line or not ff:
        return None
    return min(LK.d_(LK.p_(u), LK.p_(e)) for u in line for e in ff)


def update(tac, st, foes):
    """Once per tick: the fixed order latch and the contact latch. Returns the memory."""
    now = _now(st)
    m = _mem(tac, now)
    if m["upd"] == now:
        return m
    m["upd"] = m["tick"] = now
    line = line_units(tac, st)
    gap = _gap(tac, line, foes)
    a, _fwd, lat = _frame(tac)
    if not m["frozen"]:
        if gap is None or gap > PR1_REFORM_M:
            return m
        ids = [u["id"] for u in line]
        sl = _slot_lats(tac, st, set(ids))
        order = sorted(ids, key=lambda x: (sl.get(x, 0.0), x))
        order, sl = LK._mod("twai_blockorder").freeze(tac, st, order, sl)   # BO1 (own switch): the block in its order
        m.update(frozen=True, order=order, contact=False, first=None, logged=False, pairs={},
                 place={x: (a[0] + lat[0] * v, a[1] + lat[1] * v) for x, v in sl.items()})
        tac.log("PR1: line order fixed at %d m: %s" % (PR1_REFORM_M, ", ".join(order)))
    elif gap is None or gap > PR1_RELEASE_M:
        m.update(frozen=False, order=None, contact=False, first=None, logged=False, pairs={}, place={})
        tac.log("PR1: line order free again (his foot %s)" % ("gone" if gap is None else "%d m away" % round(gap)))
        return m
    new = [u for u in line if u["id"] not in m["order"]]
    if new:   # joined after the fixing (a reserve hoplite, a reliever): its lateral place, the others keep their order
        sl = _slot_lats(tac, st, set(m["order"]) | {u["id"] for u in new})
        for u in new:
            k = sum(1 for x in m["order"] if sl.get(x, 0.0) < sl.get(u["id"], 0.0))
            m["order"].insert(k, u["id"])
            v = sl.get(u["id"], 0.0)
            m["place"][u["id"]] = (a[0] + lat[0] * v, a[1] + lat[1] * v)
    if not m["contact"]:
        c = LK.T().CONTACT
        hit = sorted((LK.d_(LK.p_(u), LK.p_(e)), u["id"], e["id"]) for u in line for e in foot_foes(tac, foes)
                     if LK.d_(LK.p_(u), LK.p_(e)) <= c)
        if hit:
            m["contact"], m["first"], m["logged"] = True, (hit[0][1], hit[0][2], hit[0][0]), False
    return m


# ---------------------------------------------------------------- the pairing (update_assign hook)
def assign(tac, st, units, foes):
    """Hook at the top of Tactician.update_assign. None: the old pairing decides (switch off, no field battle, the line
    order is not fixed yet). Else {uid: eid} for the units passed: PR1 for its line, the old pairing for the rest."""
    if not PR1_ON:
        return None
    try:
        m = _mem(tac, _now(st))
        if m.get("inside") or not LK.gate(tac, st):
            return None
        m = update(tac, st, foes)
        if not m["frozen"]:
            return None
        return _assign(tac, st, m, units, foes)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "PR1", e)
        return None


def _assign(tac, st, m, units, foes):
    now = _now(st)
    line = line_units(tac, st)
    lids = {u["id"] for u in line}
    passed = {u["id"] for u in units}
    blk = _block_ids(tac, st)
    mine = [u for u in units if u["id"] in lids] + [u for u in line if u["id"] in blk and u["id"] not in passed]
    rest = [u for u in units if u["id"] not in lids]
    out = {}
    if rest:   # missile foot, cavalry, relievers: the old pairing as before
        m["inside"] = True
        try:
            out.update(tac.update_assign(st, rest, foes) or {})
        finally:
            m["inside"] = False
    pairs = _contact(tac, st, m, mine, foes) if m["contact"] else _frozen(tac, st, m, mine, foes)
    for u in mine:
        uid, eid = u["id"], pairs.get(u["id"])
        cur = tac.assign.get(uid)
        if eid is None:
            tac.assign.pop(uid, None)
        elif not cur or cur[0] != eid:
            tac.assign[uid] = (eid, now)
    mids = {u["id"] for u in mine}
    for u in line:   # PR1 owns line 1: a line unit another job took (DD1, plan, relief) keeps no stale pair
        if u["id"] not in mids and not _touch(u, foes):
            tac.assign.pop(u["id"], None)
    m["pairs"] = dict(pairs)
    out.update({uid: eid for uid, eid in pairs.items() if uid in passed})
    return out


def _touch(u, foes):
    c = LK.T().CONTACT
    return [e for e in foes if LK.d_(LK.p_(u), LK.p_(e)) < c]


def _melee_pair(tac, u, foes):
    """NR1: a unit in melee keeps its enemy (its pair while that one is within CONTACT + PR1_MELEE_KEEP_M, so the 25 m
    edge does not flicker; else the nearest enemy that touches it)."""
    t = _touch(u, foes)
    if not t:
        return None
    cur = (tac.assign.get(u["id"]) or (None,))[0]
    ce = next((e for e in foes if e["id"] == cur), None)
    if ce is not None and LK.d_(LK.p_(u), LK.p_(ce)) < LK.T().CONTACT + PR1_MELEE_KEEP_M:
        return cur
    return min(t, key=lambda e: (LK.d_(LK.p_(u), LK.p_(e)), e["id"]))["id"]


def _frozen(tac, st, m, mine, foes):
    """Before contact: pairs are frozen (kept while the enemy foot fights on), a unit without one gets the enemy foot
    straight ahead of it; nobody is pulled sideways (the groups advance frontally, see late). Two kept pairs that cross
    in the fixed order (his units ran across) are released for the enemies straight ahead (paths never cross)."""
    pg = LK._mod("twai_pairgreedy").pairs(tac, st, m, mine, foes)   # PG1 (own switch): nearest first, no crossing
    if pg is not None:
        return pg[0]
    now = _now(st)
    live = {e["id"]: e for e in foot_foes(tac, foes)}
    out, melee = {}, set()
    for u in mine:
        uid = u["id"]
        mp = _melee_pair(tac, u, foes)
        cur = (tac.assign.get(uid) or (None,))[0]
        if mp is not None:
            out[uid] = mp
            melee.add(uid)
        elif cur in live and not tac.blocked(uid, cur, now):
            out[uid] = cur
    kept = {x for x in out if x not in melee}

    def lane(u):
        e = lane_enemy(tac, u, foes)
        if e is not None and not tac.blocked(u["id"], e["id"], now):
            out[u["id"]] = e["id"]
    for u in mine:
        if u["id"] not in out:
            lane(u)
    a, _fwd, lat = _frame(tac)
    by = {e["id"]: e for e in foes}
    idx = {x: k for k, x in enumerate(m.get("order") or [])}
    c = LK.T().CONTACT
    for _round in range(len(kept)):   # the kept pair with the most crossings is released first, until none crosses
        seq = sorted((x for x in out if x in idx), key=lambda x: idx[x])
        cnt = {}
        for i, x in enumerate(seq):
            for y in seq[i + 1:]:
                ex, ey = by.get(out[x]), by.get(out[y])
                if ex is not None and ey is not None and ex["id"] != ey["id"] \
                        and _lat(LK.p_(ex), a, lat) - _lat(LK.p_(ey), a, lat) > c:
                    for z in {x, y} & kept:
                        cnt[z] = cnt.get(z, 0) + 1
        if not cnt:
            break
        x = max(sorted(cnt), key=lambda z: cnt[z])
        kept.discard(x)
        out.pop(x, None)
        lane(next(u for u in mine if u["id"] == x))
    return out


def _contact(tac, st, m, mine, foes):
    """In contact: melee pairs kept, then greedy nearest over all free (own, enemy foot) pairs within PR1_PAIR_M (block
    members within PR1_BLOCK_M), the current pair PR1_SWITCH_M nearer than it is (hysteresis). A unit left without a pair holds its place level with
    the fight (late), free for the flank jobs (PR2). Fix 22.11.: a candidate that crosses a melee pair or a pair chosen
    before it (_crosses) is skipped, the next one is taken; kept pairs are candidates too, so a kept pair that starts
    to cross is released for its next nearest non-crossing enemy every tick. Melee pairs are never released."""
    pg = LK._mod("twai_pairgreedy").pairs(tac, st, m, mine, foes)   # PG1 (own switch): nearest first, no crossing
    if pg is not None:
        _front_keep(tac, st, mine, foes, pg[0])   # PR1b
        _log_contact(tac, st, m, pg[0], pg[1])
        return pg[0]
    now = _now(st)
    ff = foot_foes(tac, foes)
    out, used = {}, set()
    free = []
    blk = {u["id"] for u in mine if _phalanx(tac, u)}
    for u in mine:
        mp = _melee_pair(tac, u, foes)
        if mp is not None:
            out[u["id"]] = mp
            used.add(mp)
        else:
            free.append(u)
    cand = []
    for u in free:
        cur = (tac.assign.get(u["id"]) or (None,))[0]
        for e in ff:
            if e["id"] in used or tac.blocked(u["id"], e["id"], now):
                continue
            d = LK.d_(LK.p_(u), LK.p_(e))
            if d > (PR1_BLOCK_M if u["id"] in blk else PR1_PAIR_M):
                continue
            cand.append((d - (PR1_SWITCH_M if e["id"] == cur else 0.0), d, u["id"], e["id"]))
    cand.sort()
    taken = []
    by = st.get("by_id") or {}
    for _k, d, uid, eid in cand:
        if uid in out or eid in used:
            continue
        if any(_crosses(tac, by, uid, eid, x, y) for x, y in out.items()):
            continue   # fix 22.11.: its path would cross a pair already chosen or a melee pair (no crossing after 100 m)
        out[uid] = eid
        used.add(eid)
        taken.append((uid, eid, d))
    _front_keep(tac, st, mine, foes, out)   # PR1b
    _log_contact(tac, st, m, out, taken)
    return out


def _front_keep(tac, st, mine, foes, out):
    """PR1b: a block member not in melee keeps the enemy foot in front of its slot (twai_brace.front_foe: braced foe,
    BA2 target in front, nearest in front within PR1_BLOCK_M); PR1/PG1 do not re-pair it by distance. Changes out."""
    if not PR1B_ON:
        return out
    try:
        BRC, ff, mark = LK._mod("twai_brace"), foot_foes(tac, foes), tac.__dict__.setdefault("_pr1b", {})
        took = set()
        for u in mine:
            uid = u["id"]
            ph = _phalanx(tac, u)
            if _touch(u, foes) or not LK._mod("twai_bracefirst").exempt(tac, st, u, ph, "PR1"):
                continue   # ARB7d: a braced unit keeps its front foe too (off: today's block rule)
            if not ph:   # ARB7d: a braced plain spear keeps its braced foot foe; it takes no foe from the block
                f = LK._mod("twai_bracefirst").front(tac, st, u, ff)
                if f:
                    out[uid] = f
                continue
            f = BRC.front_foe(tac, st, u, ff, PR1_BLOCK_M)
            if f is None or f in took or out.get(uid) == f:
                took.add(out.get(uid))
                continue
            was = out.get(uid)
            out[uid] = f
            took.add(f)
            if was is not None and mark.get(uid) != (f, was):
                mark[uid] = (f, was)
                tac.log("PR1b: %s keeps %s in front of its slot (PR1 by distance wanted %s)" % (uid, f, was))
    except Exception as e:  # noqa: BLE001
        if not tac.__dict__.get("_pr1b_err"):
            tac.__dict__["_pr1b_err"] = True
            tac.log("PR1b error: %s: %s" % (type(e).__name__, e))
    return out


def _crosses(tac, by, u1, e1, u2, e2):
    """Fix 22.11. (owner: paths never cross after 100 m): the pairs u1-e1 and u2-e2 cross when their lateral order is
    reversed by more than PR1_CROSS_M2 (the product of the own and the enemy lateral offsets, the tactics test's
    crossing count). Pairs on the same enemy never cross."""
    if e1 == e2 or u1 == u2 or not all(x in by for x in (u1, e1, u2, e2)):
        return False
    PG = LK._mod("twai_pairgreedy")
    if PG.PG1_ON:   # PG1: fixed slot laterals and a 5 m inversion instead of current positions and 400 m2
        return PG.crosses_by(tac, by, u1, e1, u2, e2)
    a, _fwd, lat = _frame(tac)
    la = _lat(LK.p_(by[u1]), a, lat) - _lat(LK.p_(by[u2]), a, lat)
    le = _lat(LK.p_(by[e1]), a, lat) - _lat(LK.p_(by[e2]), a, lat)
    return la * le < -PR1_CROSS_M2


def _log_contact(tac, st, m, out, taken):
    by = st.get("by_id") or {}
    if not m["logged"]:
        m["logged"] = True
        f = m.get("first") or (None, None, 0.0)
        rest = [t for t in taken if t[0] != f[0]]
        tac.log("PR1: contact %s - %s (%d m), assigned by distance: %s" % (
            f[0], f[1], round(f[2]), ", ".join("%s - %s (%d m)" % (u, e, round(d)) for u, e, d in rest) or "none"))
        m["said"] = {u: e for u, e in out.items()}
        return
    said = m["said"]
    for uid, eid in sorted(out.items()):
        if said.get(uid) not in (None, eid) and uid in by and eid in by:
            old = said[uid]
            tac.log("PR1: %s - %s (%d m) by distance, was %s%s" % (
                uid, eid, round(LK.d_(LK.p_(by[uid]), LK.p_(by[eid]))), old,
                " (%d m)" % round(LK.d_(LK.p_(by[uid]), LK.p_(by[old]))) if old in by else ""))
        said[uid] = eid


# ---------------------------------------------------------------- the frontal advance (late pass)
def late(tac, st, groups, foes):
    """Late pass (start of twai_pikewall.apply: after LC1, before PKW1 and CO1). Never raises."""
    if not PR1_ON:
        return
    try:
        if not LK.gate(tac, st):
            return
        m = update(tac, st, foes)
        if m["frozen"]:
            _late(tac, st, groups, foes, m)
            LK._mod("twai_pairside").apply(tac, st, groups, foes, m)   # PR2 (own switch, never raises): free units to
            # the sides of the fought enemies (owner foot.14)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "PR1", e)


def _late(tac, st, groups, foes, m):
    L = LK.find(groups, "Line 1")
    if L is not None and L.get("task") != "move":
        L = None
    if getattr(tac, "phase", None) not in ("engage", "pursuit"):
        if L is not None:   # before the battle phase: the "Line 1" group keeps the fixed order
            o = [x for x in m["order"] if x in L.get("units", [])]
            if len(o) >= 2:
                L["order"] = o
        return
    line = line_units(tac, st)
    gof = LK.group_of(groups)
    kinds = ("Line 1", "others") if m["contact"] else FRONTAL   # in contact the pairs and the flank jobs decide
    take = []
    for u in line:
        g = gof.get(u["id"])
        name = str((g or {}).get("name") or "")
        if g is None or not name.startswith(kinds) or LK.owner(g)[1] != "role" or LK.melee(u, foes):
            continue
        take.append(u["id"])
    if not take:
        return
    a, fwd, lat = _frame(tac)
    by = st["by_id"]
    prog = [LK.dot(LK.p_(by[x]), fwd) for x in take]
    if m["contact"]:   # no pair left for it: it holds its fixed place level with the fight (the rearmost in melee)
        fight = [LK.dot(LK.p_(u), fwd) for u in line if LK.melee(u, foes)]
        depth = max(LK.dot(a, fwd), min(fight)) if fight else max(LK.dot(a, fwd), min(prog))
    else:
        front = ahead(tac, foes, line, min(prog))
        depth = min(LK.dot(LK.p_(e), fwd) for e in front) if front else max(LK.dot(a, fwd), min(prog))
    if L is None:
        L = {"name": "Line 1", "units": [], "task": "move"}
        at = next((i for i, g in enumerate(groups) if gof.get(take[0]) is g), len(groups))
        groups.insert(at, L)
    old = LK.slots(L, st) if L.get("units") else {}
    for x in take:
        if x not in L["units"]:
            LK.put(groups, x, L)
    t0 = LK.dot(a, fwd)
    pos = []
    for x in L["units"]:   # each unit straight ahead of its fixed place (others in the group: their slot)
        p = m["place"].get(x) or old.get(x) or LK.p_(by[x])
        lo = _lat(p, a, lat)
        dx = LK.dot(LK.p_(by[x]), fwd) if LK._mod("twai_shieldwait").held(tac, st, by[x]) else depth   # UF2c: it waits
        pos.append({"unit": x, "x": a[0] + lat[0] * lo + fwd[0] * (dx - t0),
                    "z": a[1] + lat[1] * lo + fwd[1] * (dx - t0)})
    cx, cz = sum(q["x"] for q in pos) / len(pos), sum(q["z"] for q in pos) / len(pos)
    L.update(to=[cx, cz], face=[cx + fwd[0] * 2000.0, cz + fwd[1] * 2000.0], shape="free", positions=pos, run=False)
    for k in ("order", "gap") if m["contact"] else ("engage_within_m", "order", "gap"):
        L.pop(k, None)   # before contact no slot reflex: the contact rule decides who attacks whom
    for x in take:
        LK.note(tac, x, "PR1: advances straight ahead (line order fixed)")
