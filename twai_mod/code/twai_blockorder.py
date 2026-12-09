"""twai_blockorder.py - BO1 (owner 22.11.): one fixed order of the pike and hoplite block for the whole battle. The pikes
stand in the middle of the block, the hoplites left and right of them. PHX1 (twai_pikewall), PR1 (twai_pairfront) and
the contact rule below use this one order, so the block works as one continuous phalanx line and attacks frontally.

Why: game test 20261122_194728. Three different line orders per battle (PHX1 GL30/492/1490, PT1 GL520/1483, PR1 freeze
GL124/587/1560): PR1 froze the order from the last tick's slots, not from the block order. Battle 3 the pike walked
behind A1.3 and A1.6 ("PA1: goes round A1.3/A1.6 (own)"), battle 2 A1.6 and A1.2 swapped places. Claude and PT1 pulled
members onto side targets (GL515/520, GL692/693), BA1 kept a directive in contact (GL700), A1.3 drifted 45 m sideways.

Rules (switch BO1_ON):
- block_order: decided once per battle on the first field tick (the deployment lateral places): the pikes by their
  lateral place in the middle, the hoplites split left and right of them (by their lateral place, the larger half on
  the side where more of them stood). Kept for the battle; a member that dies (gone from the state, no men) leaves
  the order and the others close up; a unit that joins later goes next to the pikes (pike) or to the outer end of the
  side it stands on (hoplite). A routing member stays in the order (it may rally).
- freeze (twai_pairfront.update, one line): PR1's fixed order keeps the block contiguous in the BO1 order at the
  block's mean place; the lateral places are handed out again in the new order (still left to right).
- drops (twai_pikewall._sort, before the BA1 question): in contact (PR1 contact latch, or a block member in melee) a
  Claude directive or a PT1 task of a block member whose target does not lie within its slot frontage (half its width)
  plus BO1_FRONT_M is dropped for that member: the Claude directive is popped, the PT1 task is ignored this tick and the
  member stays in the block (it fights the enemy in front of its slot). Log once per target: "BO1: A1.3 keeps its front:
  target E1.4 is not in front of its slot (drops the Claude directive)".
Field only (twai_linekeep.gate), never raises (falls back to the old behaviour).
"""
import twai_linekeep as LK

BO1_ON = True             # owner 22.11.: new switches on
BO1_FRONT_M = 10.0        # in contact a member's directive target may lie this far beyond its slot frontage


def _now(st):
    return st.get("tick") or 0


def _mem(tac, now):
    m = tac.__dict__.get("_bo1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_bo1"] = {"tick": None, "order": None, "said": {}}
    m["tick"] = now
    return m


def _pkw():
    return LK._mod("twai_pikewall")


def _lat_of(tac):
    fwd, lat = LK.axes(tac)
    a = tuple(getattr(tac, "anchor", None) or (0.0, 0.0))
    return lambda u: LK.dot((u["x"] - a[0], u["z"] - a[1]), lat)


def _units(tac, st):
    """All own pike and hoplite units with men left (routing ones too), as PKW1/PHX1 count them."""
    PKW = _pkw()
    out = []
    for u in st.get("units") or []:
        if u.get("side") != "A" or u.get("kind") == "ship" or not (u.get("men") or 0) > 0 or not LK.foot(tac, u):
            continue
        if LK.is_pike(tac, u) or (PKW.PHX1_ON and PKW.is_hoplite(tac, u)):
            out.append(u)
    return out


def _decide(tac, us):
    """Pikes in the middle (by lateral place), hoplites split left and right."""
    lo = _lat_of(tac)
    pikes = sorted((u for u in us if LK.is_pike(tac, u)), key=lambda u: (lo(u), u["id"]))
    hop = sorted((u for u in us if not LK.is_pike(tac, u)), key=lambda u: (lo(u), u["id"]))
    if not pikes:
        return [u["id"] for u in hop]
    mp = sum(lo(u) for u in pikes) / float(len(pikes))
    n = len(hop)
    n_left = (n + 1) // 2 if sum(1 for u in hop if lo(u) < mp) > n / 2.0 else n // 2
    return [u["id"] for u in hop[:n_left]] + [u["id"] for u in pikes] + [u["id"] for u in hop[n_left:]]


def _join(tac, order, by, u):
    """A unit that joins after the decision: a pike next to the pikes, a hoplite at the outer end of its side."""
    lo = _lat_of(tac)
    pk = [k for k, x in enumerate(order) if x in by and LK.is_pike(tac, by[x])]
    if not pk:
        k = sum(1 for x in order if x in by and lo(by[x]) < lo(u))
    elif LK.is_pike(tac, u):
        k = pk[0] + sum(1 for k2 in pk if lo(by[order[k2]]) < lo(u))
    else:
        mp = sum(lo(by[order[k2]]) for k2 in pk) / float(len(pk))
        k = 0 if lo(u) < mp else len(order)
    order.insert(k, u["id"])


def block_order(tac, st, members=None):
    """BO1: the block order (ids left to right) of all own pikes and hoplites, filtered to members (units or ids) when
    given; None when the switch is off, outside a field battle, or on an error (callers keep the old order)."""
    if not BO1_ON:
        return None
    try:
        if not LK.gate(tac, st):
            return None
        return _block_order(tac, st, members)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "BO1", e)
        return None


def _block_order(tac, st, members):
    m = _mem(tac, _now(st))
    us = _units(tac, st)
    by = {u["id"]: u for u in us}
    if m["order"] is None:
        if not us:
            return [] if members is not None else []
        m["order"] = LK._mod("twai_blockswap").decide(tac, st, _decide(tac, us), us)   # BO2 (own switch): swap only far
        tac.log("BO1: block order %s (pikes in the middle, hoplites beside them, fixed for the battle)"
                % ", ".join(m["order"]))
    else:
        gone = [x for x in m["order"] if x not in by]
        if gone:
            m["order"] = [x for x in m["order"] if x in by]
            tac.log("BO1: %s gone: the block closes up (%s)" % (", ".join(gone), ", ".join(m["order"]) or "empty"))
        new = sorted((u for u in us if u["id"] not in m["order"]), key=lambda u: u["id"])
        for u in new:
            _join(tac, m["order"], by, u)
            tac.log("BO1: %s joins the block: %s" % (u["id"], ", ".join(m["order"])))
    if members is None:
        return list(m["order"])
    want = {x if isinstance(x, str) else x["id"] for x in members}
    return [x for x in m["order"] if x in want]


def sort_units(tac, st, units):
    """The units (dicts) in BO1 order (units not in the order keep their place at the end); None: keep the old order."""
    bo = block_order(tac, st, units)
    if bo is None or len(bo) != len(units):
        return None
    by = {u["id"]: u for u in units}
    return [by[x] for x in bo]


def freeze(tac, st, order, sl):
    """twai_pairfront.update hook at the fixing: (order, lateral places) with the block contiguous in the BO1 order at
    its mean place; the lateral places are handed out again left to right. Off or on an error: unchanged."""
    if not BO1_ON:
        return order, sl
    try:
        bo = block_order(tac, st, order)
        bo = LK._mod("twai_blockswap").freeze_order(tac, st, bo, order, _mem(tac, _now(st)))   # BO2: near, no swap
        if not bo or len(bo) < 2:
            return order, sl
        idx = [k for k, x in enumerate(order) if x in bo]
        others = [x for x in order if x not in bo]
        start = int(round(sum(idx) / float(len(idx)) - (len(bo) - 1) / 2.0))
        start = max(0, min(start, len(others)))
        new = others[:start] + bo + others[start:]
        if new == list(order):
            return order, sl
        vals = sorted(sl.get(x, 0.0) for x in order)
        tac.log("BO1: line order with the block in its order: %s (was %s)" % (", ".join(new), ", ".join(order)))
        return new, dict(sl, **dict(zip(new, vals)))
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "BO1", e)
        return order, sl


def _contact(tac, st, foes, us):
    try:
        if LK._mod("twai_pairfront").contact_pairs(tac) is not None:
            return True
    except Exception:  # noqa
        pass
    return any(LK.melee(u, foes) for u in us if not u.get("routing"))


def slot_lat(tac, st, uid, pkw_mem=None):
    """Lateral place (from the anchor) of uid's slot in the block: BO1 order, PKW1 gaps, the block centre of the last
    march (PKW1 memory "bc"), else the mean lateral place of the block. None when uid is no block unit."""
    us = [u for u in _units(tac, st) if not u.get("routing")]
    by = {u["id"]: u for u in us}
    bo = block_order(tac, st, us)
    if not bo or uid not in bo:
        return None
    PKW = _pkw()
    offs, bw = PKW._block([by[x] for x in bo], PKW.PKW1_GAP_M)
    lo = _lat_of(tac)
    bc = (pkw_mem or {}).get("bc")
    if bc is None:
        bc = sum(lo(by[x]) for x in bo) / float(len(bo))
    return bc - bw / 2.0 + offs[uid]


def drops(tac, st, u, g, foes, pkw_mem=None):
    """twai_pikewall._sort hook: True when BO1 takes the Claude directive or the PT1 task g off block member u (in
    contact its target is not in front of its slot); the Claude directive is popped from tac.directives. Never raises."""
    if not BO1_ON or not g:
        return False
    try:
        return _drops(tac, st, u, g, foes, pkw_mem)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "BO1", e)
        return False


def _drops(tac, st, u, g, foes, pkw_mem):
    cls = LK.owner(g)[1]
    if cls not in ("directive", "task") or not g.get("target"):
        return False
    e = (st.get("by_id") or {}).get(g["target"])
    if e is None or e.get("side") == "A" or not _contact(tac, st, foes, _units(tac, st)):
        return False
    sl = slot_lat(tac, st, u["id"], pkw_mem)
    if sl is None:
        return False
    off = abs(_lat_of(tac)(e) - sl)
    if off <= LK.width(u) / 2.0 + BO1_FRONT_M:
        return False
    what = "the Claude directive" if cls == "directive" else "the %s task" % LK.owner(g)[0]   # critic L2: real owner
    if cls == "directive":
        (getattr(tac, "directives", None) or {}).pop(u["id"], None)
    m = _mem(tac, _now(st))
    LK.say(tac, m["said"], u["id"], (g.get("target"), cls),
           "BO1: %s keeps its front: target %s is not in front of its slot (%d m to the side, drops %s)" % (
               u["id"], g["target"], round(off), what))
    return True
