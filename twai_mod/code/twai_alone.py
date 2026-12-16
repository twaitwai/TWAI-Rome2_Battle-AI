"""twai_alone.py - ALN1 (game test 20261130_151845 battle 2, TWAI defends): no foot unit overextends alone.

Why: A1.7 (Taurini) marched 180 m to an FLD7 overlap spot (z=-154) while line 1 stood at ~-45 (FLD7 placed the overlap
at the Line 1 slot targets = AP1 anchor 45-80 m ahead, not at the real line); it met three foot units and routed.
A1.2 (Chalkaspides): DD1 took the whole block as a holding line against his riders, DD_HOLD_ENGAGE 50 m let A1.3/A1.6
drift 120 m after riders and A1.2 130 m into his foot; "the phalanx block (A1.2) leaves the holding line" (a block of
one); NR1d held it in the melee t=672-784, his riders came, it routed. No rule checked local power or aloneness.
Owner: no unit overextends alone; the power ratio decides every move.

Rules (switch ALN1_ON):
1. `apply` (late pass in twai_general2.Commander.tick right before the NR1 gate, field battles only): a foot unit
   (not ranged, not the general, not in contact) whose move or melee target lies more than ALN1_AHEAD_M ahead of the
   real line front (median depth of the other line 1 foot units' positions) while the local value at that target is
   under ALN1_VALUE is stopped ALN1_AHEAD_M ahead of the front (walk, facing the target). Local value: own land units
   standing or ordered within ALN1_R_M of the target against his known units within ALN1_R_M of it (sum over own of
   1 / sum(1 / twai_gangpower.ratio)). No enemy there: no clamp. Groups of the line itself ("Line 1...", "Line 2...",
   "Pair...") keep their own cohesion rules (PKW1/PKW2, LH1, CO1) and are not clamped.
2. FLD7 (`overlap_depth`, hook in twai_widenline._apply): the overlap depth comes from the line units' positions
   (their median) when the slot targets (the AP1 anchor) lie more than ALN1_SLOT_AHEAD_M ahead of it.
3. DD1 (`dd1_whole`, `dd1_engage`, hooks in twai_detail._split): block members (all own pikes and hoplites,
   twai_pikewall.wall_pikes) join the holding line only as the whole block; when one leaves, all leave. A holding line
   with block members engages within ALN1_LEASH_M; `apply` walks a block member of "DD1 hold" that is more than
   ALN1_LEASH_M from its slot back to it (no drift after riders).
4. A lone block member (no other block member within ALN1_LONE_M) in contact at a local value under ALN1_VALUE is
   released from the NR1d hold (`nr_free`, twai_noretreat.gate and twai_meleekeep skip) and walks back beside the
   nearest block member, latched until it is within ALN1_LONE_M of one or ALN1_BACK_S passed.
   Fix 02.12. (game test 20261202_003728, owner: a foot unit that is not relieved stays in its melee, a phalanx or slow
   heavy foot loses very many men when it turns its back), switch ALN1_STAY_ON: a lone member in contact (NR1 touching)
   is released and runs back only through NR1's own exits: much faster than every enemy it touches
   (twai_noretreat.much_faster) or relieved (twai_noretreat.relievers, no losing reliever); else it stays in its
   melee (no nr_free, NR1d keeps it) and the nearest free block member (not in contact, not lone in contact, not
   latched back, within ALN1_CLOSE_M) closes up to its side (latched until it reaches the melee, the lone one leaves
   contact or ALN1_HELP_S passed). No ping-pong: a run back never goes toward a member that
   is lone in contact, latched back or closing up itself. Out of contact a latched walk back goes on as before.
   ALN1b fix 06.12. (game test 20261206_000910, switch ALN1B_ON): the run back goes only to a block member that is in
   the line 1 formation on the commander board (CMD1), never routed (H1 rally_at) and within ALN1B_MATE_M; none: no
   run back, the hold stays ("ALN1b:" line). Log dedupe per unit and kind (no stay/nohelp ping-pong in the log).
ALN1c (switch ALN1C_ON, owner 07.12., game test 20261207_011840 battle B, village attack): a unit of a VIL1 or FORT1
gap attack group ("VIL1 <gap> <uid> stage|through|attack|fight|to the centre") is measured against its own gap group,
not the line 1 median: lead = target depth minus the front (the most advanced) of the other units of the same gap,
on the axis from their centre to the target (a flank gap is measured along its own way in); team = every unit of that
gap plus the units near the target. A gap group that moves together is not clamped; a unit far ahead of its own gap
group at a bad local value still stops ALN1_AHEAD_M ahead of that group. A gap group of one keeps the line 1
reference. Defence holders ("VIL1 hold ..."), missiles, general and riders: as before. Logs "ALN1c:".
VIL4g (switch twai_village.VIL4G_ALN_ON, owner 07.12., game test 20261207_114542 battle B): the lead of a gap unit is its
own position ahead of that front, not its target's (the target lead clamped a whole group walking together toward a
far target); a unit ahead waits for its laggards at most ALN1C_WAIT_S (_gap_free). Logs "ALN1c: ... (VIL4g)".
Logs "ALN1:" and "ALN1b:". State tac._aln1. Never raises. No import of twai_tactics at module level.
"""
from twai_unitq import log as _ulog   # P2b T17 M1
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import re

ALN1_ON = True            # owner 17.11.: new switches on
ALN1_AHEAD_M = 40.0       # brief: a foot target this far ahead of the real line front is clamped ...
ALN1_VALUE = 1.5          # brief: ... when the local value there is under this
KU_ALN1_ON = True         # KU1 fix 15.12.: the clamp's local value bar comes from twai_judge (goal, kind), a free advance is kept down to T - KU1_HYST; False = ALN1_VALUE
ALN1_R_M = 80.0           # chosen by us: own and enemy units this close to the target count for the local value
ALN1_LEASH_M = 30.0       # brief: DD1 takes block members with this leash
ALN1_LONE_M = 50.0        # chosen by us: no other block member this close: the member is alone (two unit widths)
ALN1_SLOT_AHEAD_M = 20.0  # chosen by us: FLD7 takes the real line depth only when the slots are this far ahead (a
                          # marching line is always a few metres behind its slots: no spot churn, iv3 scene 2)
ALN1_BACK_S = 30          # chosen by us: a lone member walks back at most this long (latched, no flip on the way)
ALN1_GAP_M = 2.0          # a lone member walks back to this gap beside the nearest block member (PKW1_GAP_M)
ALN1_STAY_ON = True       # fix 02.12. (owner rule): a lone member in melee stays unless much faster; a free one closes up
ALN1_CLOSE_M = 150.0      # guessed, owner to tune: a free block member this close closes up to a lone one in melee
ALN1_CLOSE_PACE = "run"   # guessed, owner to tune: the lone one loses men every second ("walk" spares the helper)
ALN1_HELP_S = 40          # guessed, owner to tune: a helper closes up at most this long (latched, no flip at 50 m)
LINE_GROUPS = ("Line 1", "Line 2", "Pair")
DD1_HOLD = "DD1 hold"
NEVER = ("withdraw", "rout", "keep", "release")
ALN1B_ON = True           # ALN1b fix 06.12. (game test 20261206_000910): run back only to a near, current line 1 member
ALN1B_MATE_M = ALN1_CLOSE_M   # ALN1b: a lone member runs back at most this far (as far as a helper closes up)
ALN1C_ON = True           # ALN1c (owner 07.12.): a VIL1/FORT1 gap attack unit is measured against its own gap group
ALN1C_WAIT_S = 45          # VIL4g (switch twai_village.VIL4G_ALN_ON), chosen by us: a gap unit waits for its laggards at most this long
ALN1C_BACK_M = 20.0        # VIL4g, chosen by us: a waiting gap unit goes on once its group is this close (hysteresis)
ALN1_VIL_HOLD_ON = True   # critic round 2 H2(a) fix 07.12. (orchestrator for the owner): ALN1 leaves VIL1 / FORT1 posts
VIL_HOLD = ("VIL1 hold ", "FORT1 hold ")   # alone (gap and square entry holders); a post is not an advance. Reserve
#                                           attacks stay under ALN1 (it helped there in one critic cell)
FORT1F_HOLD_ON = True     # FORT1f (owner 07.12., game test 20261207_114542 battle A): a VIL1 / FORT1 gap or entry
#                           holder is never an ALN1 helper (the East gap holder ran 100 m to the South gap and left its gap)
GAP_RE = re.compile(r"^(VIL1|FORT1) (.+ gap(?: \d+)?) (\S+) (stage|through|attack|fight|to the centre)$")


from twai_unitq import mod_import as _mod


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


from twai_unitq import dot2 as _dot


from twai_unitq import tick_of as _now
from twai_unitq import err_flag as _err_flag   # P2b B err


def _mem(tac, now):
    m = tac.__dict__.get("_aln1")
    if m is None or now < m.get("tick", -1):   # a new battle
        m = tac.__dict__["_aln1"] = {"tick": now, "free": set(), "said": {}, "back": {}, "help": {}}
    m["tick"] = now
    return m


def _say(tac, m, uid, key, text):
    k = (uid, key[0] if isinstance(key, tuple) else key) if ALN1B_ON else uid   # ALN1b: one key per unit and kind
    if m["said"].get(k) == key:
        return
    m["said"][k] = key
    _ulog(tac, text)   # P2b T17 M1


def _err(tac, where, e):
    _err_flag(tac, "_aln1_err", "ALN1 error (%s): %s", e, args=(where, e))


def _grid(p):
    return (round(p[0] / 5.0) * 5.0, round(p[1] / 5.0) * 5.0)


# ---------------------------------------------------------------- helpers

def block(tac, st):
    """All own pikes and hoplites (the PKW1/PHX1 block), empty when PKW1 is off."""
    try:
        PKW = _mod("twai_pikewall")
        return list(PKW.wall_pikes(tac, st, [])) if PKW.PKW1_ON else []
    except Exception:  # noqa: BLE001
        return []


def his(tac, st):
    """His known land units, not routing (VIS1 view)."""
    VI = _mod("twai_enemyview")
    return [e for e in VI.vis_units(tac, st) if e.get("side") == "E" and e.get("kind") != "ship"
            and (e.get("men") or 0) > 0 and not e.get("routing")]


def value(tac, team, enemies):
    """Local value: sum over own of 1 / sum(1 / twai_gangpower.ratio(own, enemy)); no enemy: infinite."""
    if not enemies:
        return float("inf")
    GP = _mod("twai_gangpower")
    s = 0.0
    for a in team:
        load = 0.0
        for f in enemies:
            try:
                r = float(GP.ratio(tac, a, f))
            except Exception:  # noqa: BLE001
                r = max(1, a.get("men") or 0) / float(max(1, f.get("men") or 0))
            load += 1.0 / max(1e-3, r)
        s += 1.0 / max(1e-6, load)
    return s


def _target_point(o, st):
    if o[0] == "move" and len(o) > 2 and o[1] is not None:
        try:
            return float(o[1]), float(o[2])
        except (TypeError, ValueError):
            return None
    if o[0] == "attack" and len(o) > 1:
        t = (st.get("by_id") or {}).get(o[1])
        if t is not None and (len(o) < 3 or o[2] != "fire"):
            return _p(t)
    return None


def _gname(ex, uid):
    try:
        return str(((getattr(ex, "mem", None) or {}).get(uid) or {}).get("group", {}).get("name") or "")
    except Exception:  # noqa: BLE001
        return ""


def _foot(tac, u):
    LK = _mod("twai_linekeep")
    return LK.foot(tac, u) and u.get("kind") not in ("cav", "ranged") and not tac.is_general(u)


# ---------------------------------------------------------------- 1. the late pass (orders)

def apply(tac, ex, st, orders):
    """twai_general2.Commander.tick hook right before the NR1 gate: orders with lone advances clamped, DD1 block leash,
    lone block members back to the block (and freed from NR1d). Never raises."""
    m = _mem(tac, _now(st))
    m["free"] = set()
    if not ALN1_ON or not orders:
        return orders
    try:
        if not _mod("twai_linekeep").gate(tac, st):
            return orders
        return _apply(tac, ex, st, orders, m)
    except Exception as e:  # noqa: BLE001
        _err(tac, "apply", e)
        return orders


def _apply(tac, ex, st, orders, m):
    NR = _mod("twai_noretreat")
    X = _mod("twai_exec")
    LK = _mod("twai_linekeep")
    fwd = LK.axes(tac)[0]
    foes = his(tac, st)
    own = [u for u in tac.own(st)]
    by = st.get("by_id") or {}
    skip = set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "hands_off", None) or ())
    skip |= _mod("twai_attackpos").hill_units(tac)   # HILL1: no lone-advance clamp on the hill race (the group is the hill)
    out = dict(orders)
    blk = block(tac, st)
    bids = {u["id"] for u in blk}
    tgt = {}
    for uid, o in orders.items():
        if o and o[0] in ("move", "attack"):
            q = _target_point(o, st)
            if q is not None:
                tgt[uid] = q
    line = [u for u in own if tac.roles.get(u["id"]) == "line1" and _foot(tac, u)]
    lone_c = {x["id"] for x in blk if NR.touching(x, foes)
              and not any(y["id"] != x["id"] and _d(_p(y), _p(x)) <= ALN1_LONE_M for y in blk)}   # lone in contact
    stays, goals = [], set()
    keys = gap_keys(ex, own) if ALN1C_ON else {}   # ALN1c
    for u in own:
        uid, o = u["id"], orders.get(u["id"])
        if not o or o[0] in NEVER or uid in skip or not _foot(tac, u):
            continue
        near = NR.touching(u, foes)
        if uid in bids and (near or uid in m["back"]):
            h = _lone(tac, st, m, u, blk, near, own, foes, lone_c, stays, goals, orders, skip)
            if h is not None:
                out[uid] = h
                continue
        if near:
            continue   # in contact: NR1 decides
        gn = _gname(ex, uid)
        if uid in bids and gn.startswith(DD1_HOLD) and o[0] == "attack":   # 3. DD1 leash
            home = ((getattr(ex, "mem", None) or {}).get(uid) or {}).get("home")
            if home and _d(_p(u), home) > ALN1_LEASH_M:
                out[uid] = ("move", float(home[0]), float(home[1]), "walk", X.bearing_towards(home, _p(by[o[1]]))
                            if o[1] in by else None)
                _say(tac, m, uid, ("leash", o[1]), "ALN1: %s (block member in the DD1 hold) %d m from its slot: "
                     "back, no chase of %s beyond %d m" % (uid, round(_d(_p(u), home)), o[1], ALN1_LEASH_M))
                continue
        if gn.startswith(LINE_GROUPS) or uid not in tgt:
            continue
        if ALN1_VIL_HOLD_ON and gn.startswith(VIL_HOLD):   # round 2 H2(a): a village or fort post is not an advance
            continue
        ref = gap_ref(u, tgt[uid], own, keys, fwd, orders, skip) if keys else None   # ALN1c: its gap group, not line 1
        h = _clamp(tac, st, m, u, o, tgt, line, own, foes, fwd, ref)
        if h is not None:
            out[uid] = h
    if ALN1_STAY_ON:
        held = {x["id"] for x in blk if _gname(ex, x["id"]).startswith(VIL_HOLD)} if FORT1F_HOLD_ON else ()   # FORT1f
        _close_up(tac, st, m, blk, foes, orders, out, skip, lone_c, stays, goals, held)
    else:
        m["help"] = {}
    return out


def gap_keys(ex, own):
    """ALN1c: {uid: (writer, gap)} of the own units in a VIL1 or FORT1 gap attack group (executor group names)."""
    out = {}
    for x in own:
        mt = GAP_RE.match(_gname(ex, x["id"]))
        if mt and mt.group(3) == x["id"]:
            out[x["id"]] = (mt.group(1), mt.group(2))
    return out


def gap_ref(u, q, own, keys, fwd, orders=None, skip=()):
    """ALN1c: (front, axis, mates) of u's gap group: the axis from the mates' centre to u's target q, the front = the
    most advanced mate on it. Mates: living, not routing, not withdrawn or handed off, no NEVER order (a stale group
    name never counts). None: u is in no gap group or alone in it (the line 1 reference as before)."""
    k = keys.get(u["id"])
    mates = [x for x in own if x["id"] != u["id"] and keys.get(x["id"]) == k and (x.get("men") or 0) > 0
             and not TRIP.rt(x, "T01-003", "twai_alone.gap_ref") and x["id"] not in skip
             and ((orders or {}).get(x["id"]) or ("",))[0] not in NEVER] if k is not None else []
    if not mates:
        return None
    c = (sum(_p(x)[0] for x in mates) / len(mates), sum(_p(x)[1] for x in mates) / len(mates))
    n = _d(q, c)
    ax = ((q[0] - c[0]) / n, (q[1] - c[1]) / n) if n > 1.0 else fwd
    return max(_dot(_p(x), ax) for x in mates), ax, mates


def _ku1(tac, st, u, ens, q, v, go, own):
    """W2.1 KU1: the unit against the enemy nearest to its target with the local value v, ALN1's answer (the advance is
    free) and ALN1_VALUE. Returns the answer to use: shadow or off, go (nothing changes); KU1 fix 15.12.: live (KU_ALN1_ON),
    KU1's own judgment (goal, kind, keep down to T - KU1_HYST). (Block 4, _lone, is a stay-or-fall-back question: not hooked.)"""
    try:
        KU = __import__("twai_judge")
        if KU.KU1_MODE != "off" and ens:
            e = min(ens, key=lambda f: _d(_p(f), q))
            return KU.decide(tac, st, "ALN1", u, e, KU.kind_of(tac, st, u, e, False, own), v, go, ALN1_VALUE,
                             on=KU_ALN1_ON, key=("ALN1", u["id"]))
    except Exception as ex:  # noqa: BLE001
        __import__("twai_diag").swallow(getattr(tac, "log", None), "KU1", ex)
    return go


def _clamp(tac, st, m, u, o, tgt, line, own, foes, fwd, ref=None):
    """1. A target more than ALN1_AHEAD_M ahead of the real line front at a local value under ALN1_VALUE: the move
    stops ALN1_AHEAD_M ahead of the front. ref (ALN1c, gap_ref): the front of its own gap group on its axis instead."""
    uid, q = u["id"], tgt[u["id"]]
    if ref is not None:
        front, fwd, mates = ref
    else:
        mates = []
        others = sorted(_dot(_p(x), fwd) for x in line if x["id"] != uid)
        if len(others) < 2:
            return None
        n = len(others)
        front = others[n // 2] if n % 2 else (others[n // 2 - 1] + others[n // 2]) / 2.0
    lead = _dot(q, fwd) - front
    if lead <= ALN1_AHEAD_M:
        m["said"].pop((uid, "clamp") if ALN1B_ON else uid, None)
        return None
    wl = _dot(_p(u), fwd) - front if ref is not None and _vil4g() else None   # VIL4g: its own lead, not its target's
    if wl is not None and _gap_free(tac, st, m, uid, wl):
        return None
    ens = [e for e in foes if _d(_p(e), q) <= ALN1_R_M]
    if not ens:
        return None
    gap = {x["id"] for x in mates}   # ALN1c: every unit of its gap counts
    team = [x for x in own if x["id"] == uid or x["id"] in gap or _d(_p(x), q) <= ALN1_R_M
            or (x["id"] in tgt and _d(tgt[x["id"]], q) <= ALN1_R_M)]
    if ref is not None and "twai_vilpush" in __import__("sys").modules:   # VIL4g fix 09.12.: VIL1 attack = whole team
        team = _mod("twai_vilpush").team(tac, st, u, own, team, ens)
    v = value(tac, team, ens)
    if _ku1(tac, st, u, ens, q, v, v >= ALN1_VALUE, own):   # W2.1 / KU1 fix 15.12.: the advance is free (KU1's bar live)
        return None
    stop = front + ALN1_AHEAD_M
    here = _p(u)
    du, dq = _dot(here, fwd), _dot(q, fwd)
    if du < stop and dq > du:
        s = (stop - du) / (dq - du)
        p = (here[0] + s * (q[0] - here[0]), here[1] + s * (q[1] - here[1]))
    else:
        p = (here[0] - fwd[0] * (du - stop), here[1] - fwd[1] * (du - stop))
    p = _grid(p)
    if ref is not None and "twai_vilpush" in __import__("sys").modules:   # VIL4a fix 09.12.: no two clamp spots on one
        p = _mod("twai_vilpush").clamp_spot(tac, st, m, u, p, fwd, tgt)   # point in the VIL1 attack
    X = _mod("twai_exec")
    _say(tac, m, uid, ("clamp", round(stop / 10.0)), "%s: %s %s %d m ahead of %s, local value %s "
         "under %.1f (%d own, %s): stops %d m ahead at (%.0f, %.0f)" % (
             "ALN1c" if ref else "ALN1", uid, "target" if wl is None else "(VIL4g: waits at most %d s) is" % ALN1C_WAIT_S,
             round(lead if wl is None else wl), "its gap group" if ref else "the line front", _v(v),
             ALN1_VALUE, len(team), ", ".join(sorted(e["id"] for e in ens)[:5]), round(ALN1_AHEAD_M), p[0], p[1]))
    try:
        tac.notes[uid] = "ALN1: no advance alone (value %.2f)" % v
    except Exception:  # noqa: BLE001
        pass
    return ("move", p[0], p[1], "walk", X.bearing_towards(p, q))


def _vil4g():
    return bool(getattr(__import__("sys").modules.get("twai_village"), "VIL4G_ALN_ON", False))


def _gap_free(tac, st, m, uid, wl):
    """VIL4g: True when a gap attack unit is with its own gap group (its own position at most ALN1_AHEAD_M ahead of
    the most advanced mate, ALN1C_BACK_M once it waits) or has waited ALN1C_WAIT_S for its laggards (then free until it
    is back with them). Before, ALN1c measured its target: a gap group walking together toward a far target was
    clamped all the way (battle B: A1.6 and A1.12 clamped each other for minutes, "target 538 m ahead")."""
    w = m.setdefault("gwait", {})
    now = _now(st)
    if wl <= (ALN1C_BACK_M if uid in w else ALN1_AHEAD_M):
        w.pop(uid, None)
        return True
    t0 = w.setdefault(uid, now)
    if now - t0 < ALN1C_WAIT_S:
        return False
    _say(tac, m, uid, ("gwait", t0), "ALN1c: %s waited %d s for its gap group, goes on (VIL4g)" % (uid, now - t0))
    return True


def _lone(tac, st, m, u, blk, near, own, foes, lone_c=(), stays=None, goals=None, orders=None, skip=()):
    """4. A block member in contact, no other block member within ALN1_LONE_M, local value under ALN1_VALUE: free of
    NR1d, walk back beside the nearest block member. ALN1_STAY_ON: only through NR1's own exits (much faster than every
    enemy it touches, twai_noretreat.much_faster, or relieved, twai_noretreat.relievers); else it stays (appended to stays for _close_up), and the run back never goes toward a member that is lone in
    contact, latched back or closing up."""
    uid, now = u["id"], _now(st)
    mates = [x for x in blk if x["id"] != uid]
    nm = min(mates, key=lambda x: (_d(_p(x), _p(u)), x["id"])) if mates else None
    dn = _d(_p(nm), _p(u)) if nm else 0.0
    t0 = m["back"].get(uid)
    if t0 is not None and (nm is None or dn <= ALN1_LONE_M or now - t0 > ALN1_BACK_S):
        m["back"].pop(uid, None)   # back with the block (or the walk took too long): the latch ends
        return None
    if nm is None or dn <= ALN1_LONE_M:
        return None
    here = _p(u)
    team = [x for x in own if _d(_p(x), here) <= ALN1_R_M]
    ens = [e for e in foes if _d(_p(e), here) <= ALN1_R_M]
    v = value(tac, team, ens)
    if t0 is None and (not near or v >= ALN1_VALUE):
        return None
    ids = ", ".join(sorted(f["id"] for f in near)) or "-"
    if ALN1_STAY_ON and near:
        NR = _mod("twai_noretreat")
        fast, mine, theirs = NR.much_faster(tac, u, near)
        by = None if fast else NR.relievers(NR._mem(tac), own, u, near, now, orders or {}, foes, set(skip), tac)
        if not fast and not by:   # owner 02.12.: not relieved, not faster: it stays in its melee (NR1d / NR1 keep it)
            m["back"].pop(uid, None)
            if stays is not None and v < ALN1_VALUE:
                stays.append((u, near, v))
            _say(tac, m, uid, ("stay", nm["id"]), "ALN1: %s alone in contact with %s (value %.2f, nearest block "
                 "member %s %d m): stays in its melee (not relieved, not faster: %s vs %s m/s)" % (
                     uid, ids, v, nm["id"], round(dn), _f(mine), _f(theirs)))
            try:
                tac.notes[uid] = "ALN1: alone in melee, stays (not relieved, not faster)"
            except Exception:  # noqa: BLE001
                pass
            return None
    if ALN1_STAY_ON:   # no ping-pong: never toward a member that is lone in contact, latched back or closing up
        busy = set(lone_c) | set(m["back"]) | set(m.get("help") or ())
        goal = [x for x in mates if x["id"] not in busy]
        if ALN1B_ON and goal:   # ALN1b: never out of the melee toward a far, rallied or off-line member
            goal = _mates_ok(tac, st, m, u, goal, near)
        if not goal:
            m["back"].pop(uid, None)
            return None
        nm = min(goal, key=lambda x: (_d(_p(x), _p(u)), x["id"]))
        dn = _d(_p(nm), _p(u))
        if goals is not None:
            goals.add(nm["id"])
    if t0 is None:
        m["back"][uid] = now   # latched until it is back beside the block (no attack-back flip on the way)
    LK = _mod("twai_linekeep")
    X = _mod("twai_exec")
    k = (LK.width(u) + LK.width(nm)) / 2.0 + ALN1_GAP_M
    p = (nm["x"] + (u["x"] - nm["x"]) * k / dn, nm["z"] + (u["z"] - nm["z"]) * k / dn)
    if near:
        m["free"].add(uid)
    e = min(near or foes or [nm], key=lambda f: (_d(_p(f), here), f["id"]))
    _say(tac, m, uid, ("lone", nm["id"]), "ALN1: %s alone in contact with %s (value %s under %.1f, nearest block "
         "member %s %d m): NR1d hold released, back beside %s" % (
             uid, ids, _v(v), ALN1_VALUE, nm["id"], round(dn), nm["id"]))
    try:
        tac.notes[uid] = "ALN1: alone, back to the block"
    except Exception:  # noqa: BLE001
        pass
    return ("move", p[0], p[1], "run", X.bearing_towards(p, _p(e)))


def _v(v):
    """ALN1b: the local value with enough digits that "1.50 under 1.5" cannot show (1.496 prints 1.496)."""
    return "%.3f" % v if abs(v - ALN1_VALUE) < 0.01 else "%.2f" % v


def _rallied(tac, x):
    """ALN1b: routing now or rallied from a rout in this battle (H1 rally_at, as HS1 reads it for his units)."""
    if x.get("routing"):
        return True
    mem = getattr(getattr(tac, "h1", None), "mem", None)
    rec = mem.get(x["id"]) if isinstance(mem, dict) else None
    return rec is not None and getattr(rec, "rally_at", None) is not None


def _line1(tac):
    """ALN1b: the line 1 formation members on the commander board (CMD1), None without a board."""
    try:
        f = ((getattr(tac, "board", None) or {}).get("formations") or {}).get("line1")
        return set(f["members"]) if f and f.get("members") is not None else None
    except Exception:  # noqa: BLE001
        return None


def _mates_ok(tac, st, m, u, goal, near):
    """ALN1b: the run-back goals that are a current line 1 formation member on the board, never routed and at most
    ALN1B_MATE_M away. None left: the lone member keeps its melee (NR1d hold and NR1 relief decide)."""
    l1 = _line1(tac)
    ok, bad = [], []
    for x in goal:
        dx = _d(_p(x), _p(u))
        why = ("far %d m" % round(dx) if dx > ALN1B_MATE_M else "rallied" if _rallied(tac, x)
               else "not in line 1" if l1 is not None and x["id"] not in l1 else None)
        (bad if why else ok).append((x, why))
    if not ok and bad and near:
        x, why = min(bad, key=lambda t: (_d(_p(t[0]), _p(u)), t[0]["id"]))
        _say(tac, m, u["id"], ("aln1b", x["id"], why.split()[0]), "ALN1b: %s alone in contact with %s: nearest block "
             "member %s %s, no run back out of the melee (hold kept)" % (
                 u["id"], ", ".join(sorted(f["id"] for f in near)), x["id"], why))
    return [x for x, _w in ok]


def _f(v):
    return "%.1f" % v if v else "?"


def _close_up(tac, st, m, blk, foes, orders, out, skip, lone_c, stays, goals, held=()):
    """ALN1_STAY_ON: the nearest free block member closes up beside a lone member that stays in its melee (one helper
    each). A helper stays latched until it touches an enemy, the lone one leaves contact or ALN1_HELP_S passed."""
    NR = _mod("twai_noretreat")
    LK = _mod("twai_linekeep")
    X = _mod("twai_exec")
    now = _now(st)
    by = {x["id"]: x for x in blk}

    def free(x):
        o = orders.get(x["id"])
        return (x["id"] not in skip and x["id"] not in held and x["id"] not in lone_c and x["id"] not in m["back"] and x["id"] not in goals
                and not (o and o[0] in NEVER) and _foot(tac, x) and not NR.touching(x, foes))

    help_ = {}
    for hid, (sid, t0) in sorted((m.get("help") or {}).items()):   # latched helpers first
        h, s = by.get(hid), by.get(sid)
        if h is None or s is None or now - t0 > ALN1_HELP_S or not free(h) or not NR.touching(s, foes):
            continue
        help_[hid] = (sid, t0)
    for u, near, v in sorted(stays, key=lambda t: t[0]["id"]):
        if u["id"] in {sid for sid, _t in help_.values()}:
            continue
        cand = [x for x in blk if x["id"] != u["id"] and x["id"] not in help_ and free(x)
                and _d(_p(x), _p(u)) <= ALN1_CLOSE_M]
        if not cand:
            _say(tac, m, u["id"], ("nohelp",), "ALN1: %s alone in its melee: no free block member within %d m to "
                 "close up" % (u["id"], ALN1_CLOSE_M))
            continue
        x = min(cand, key=lambda c: (_d(_p(c), _p(u)), c["id"]))
        help_[x["id"]] = (u["id"], now)
    m["help"] = help_
    for hid, (sid, t0) in sorted(help_.items()):
        h, s = by[hid], by[sid]
        dx = max(1e-6, _d(_p(h), _p(s)))
        k = (LK.width(h) + LK.width(s)) / 2.0 + ALN1_GAP_M
        p = (s["x"] + (h["x"] - s["x"]) * k / dx, s["z"] + (h["z"] - s["z"]) * k / dx)
        sn = NR.touching(s, foes)
        e = min(sn, key=lambda f: (_d(_p(f), _p(s)), f["id"]))
        out[hid] = ("move", p[0], p[1], ALN1_CLOSE_PACE, X.bearing_towards(p, _p(e)))
        _say(tac, m, hid, ("help", sid), "ALN1: %s closes up beside lone %s (in melee with %s, %d m): %s to "
             "(%.0f, %.0f)" % (hid, sid, ", ".join(sorted(f["id"] for f in sn)), round(dx), ALN1_CLOSE_PACE,
                               p[0], p[1]))
        try:
            tac.notes[hid] = "ALN1: closes up beside %s (alone in melee)" % sid
        except Exception:  # noqa: BLE001
            pass


def nr_free(tac, st, now):
    """twai_noretreat.gate and twai_meleekeep skip: lone block members freed by this tick's apply."""
    m = tac.__dict__.get("_aln1")
    if not ALN1_ON or not m or m.get("tick") != now:
        return set()
    return set(m.get("free") or ())


# ---------------------------------------------------------------- 2. FLD7 overlap depth

def overlap_depth(k, f_slot):
    """twai_widenline._apply hook: the overlap depth (relative to k.a along k.fwd) from the line units' positions
    (median) when the slot depth f_slot lies more than ALN1_SLOT_AHEAD_M ahead of it, else f_slot."""
    if not ALN1_ON:
        return f_slot
    try:
        line = _mod("twai_widenline")._line(k)
        real = sorted(k.rel((float(k.by[uid]["x"]), float(k.by[uid]["z"])))[1] for uid in line if uid in k.by)
        if not real:
            return f_slot
        n = len(real)
        med = real[n // 2] if n % 2 else (real[n // 2 - 1] + real[n // 2]) / 2.0
        if med >= f_slot - ALN1_SLOT_AHEAD_M:
            return f_slot
        _say(k.tac, _mem(k.tac, _now(k.st)), "_fld7", round(med / 10.0), "ALN1: FLD7 overlap at the real line depth "
             "(%d m behind the slot targets)" % round(f_slot - med))
        return med
    except Exception as e:  # noqa: BLE001
        _err(k.tac, "overlap_depth", e)
        return f_slot


# ---------------------------------------------------------------- 3. DD1 holding line

def dd1_whole(tac, st, s, foes, busy):
    """twai_detail._split hook: block members in s["split"] only as the whole block (all alive pikes and hoplites);
    the rest is added when every one of them is free, else all block members leave the holding line."""
    if not ALN1_ON:
        return
    try:
        bids = {u["id"] for u in block(tac, st)}
        have = [i for i in s.get("split") or [] if i in bids]
        if not have or set(have) == bids:
            return
        DD = _mod("twai_detail")
        free = {u["id"] for u, _r, _c in DD._cands(tac, st, foes, busy)}
        miss = sorted(bids - set(have))
        if all(i in free for i in miss):
            s["split"].extend(miss)
            tac.log("ALN1: DD1 holding line takes the whole phalanx block (%s joins)" % ", ".join(miss))
        else:
            s["split"] = [i for i in s["split"] if i not in bids]
            tac.log("ALN1: the phalanx block leaves the DD1 holding line as a whole (%s; %s not free)" % (
                ", ".join(sorted(have)), ", ".join(i for i in miss if i not in free)))
    except Exception as e:  # noqa: BLE001
        _err(tac, "dd1_whole", e)


def dd1_engage(tac, st, units, engage):
    """twai_detail._split hook: the engage distance of the holding line, ALN1_LEASH_M with block members in it."""
    if not ALN1_ON:
        return engage
    try:
        bids = {u["id"] for u in block(tac, st)}
        return min(engage, ALN1_LEASH_M) if any(i in bids for i in units) else engage
    except Exception as e:  # noqa: BLE001
        _err(tac, "dd1_engage", e)
        return engage
