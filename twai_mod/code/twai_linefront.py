"""twai_linefront.py - LF1 (owner 23.11.): the phalanx units are line 1. Before the block attack or contact no other
line 1 unit stands in front of the phalanx block.

Why: game test G-FX23 (20261122_231325). Claude put the axemen A1.7 into line 1 (GL64, GL580); A1.7 walks 1.5 m/s
against the block's 1.25 and stood 17 to 28 m ahead of the block in battle 1 (t=183) and 30 to 45 m ahead in battle 2
(t=355 to 608). CO1 (twai_formation) only halts such a unit, it never pulls it back, so it stayed in front of the pikes.
Owner 23.11.: "phalanx units are line 1" (they stood behind axemen and spears on the march and in the standoff).

Rule (field only, twai_linekeep.gate; switch LF1_ON; late pass at the end of twai_pikewall._apply, before CO1):
- Block front: the most advanced member of the PKW1/PHX1 block on the wall this tick (along the line's fwd).
- Active while the block exists and there is no contact yet: no PR1 contact latch, no block attack (BA1 running), no
  block member and no line 1 unit in melee.
- A line 1 foot unit that is no block member (no missile foot, no cavalry, not routing or retreating, not in melee, not
  in an exit group, a Claude directive or a general guard) whose centre is more than LF1_AHEAD_M ahead of the block
  front gets a move back to a slot flush with the block: its own slot lateral (the PKW1 side slots beside the block,
  else where it stands), pushed out of the block's frontage to the side it belongs to (PR1 fixed order, else its
  lateral place), at the block front's depth. It walks back (no halt) and rejoins its group when it is no more than
  LF1_RESUME_M ahead. Group "Line 1 LF1 back <uid>" (role class, so CO1 leaves it). Logs "LF1: A1.7 back level with
  the phalanx block (17 m ahead of the block front)", "LF1: A1.7 level with the phalanx block again".
LF1b (fix 23.11., session 20261123_014110): a unit sent back is released by its line SLOT, not by its position. The
Line 1 slot follows the AP1 anchor 43 to 57 m ahead, so a release at the position (0 m) sent A1.8 forward again: 17
reversals per battle. It stays in "Line 1 LF1 back" until contact or until its own move slot is no more than
LF1_AHEAD_M - LF1B_HYST_M ahead of the block front (it is taken back only above LF1_AHEAD_M: a band, no flip every
tick) and it stands flush (the old LF1_RESUME_M rule). Without a move slot the old position rule. Switch LF1B_ON (off: the old position release).
LF1c (fix 23.11., game test 20261123_151227): "LF1: A1.7 back level" 34 times in battle 1 (15:16:49 to 15:20:36) and
16 lines in battle 2. A1.7 was never in melee there (225 men and 225 javelins the whole time): "fights E1.3" was the
Tactician's engage pair attack (Pair A1.7). LF1 pulled it back, released it by position when flush (an attack has no
slot), the pair sent it forward again: a 4 to 8 s loop. Now (switch LF1C_ON): a unit taken back again within
LF1C_LOOP_S of its release while its own group is an attack stays held until the fight starts (contact above), no
position release (the first release is as before). And a unit in melee (NR1 touching) or whose attack target is within
striking reach (Tactician.CONTACT x 1.4) is never taken (it is in the fight). Log "LF1c: A1.7 taken back again 4 s
after its release: held until contact (its attack would loop)".
Never raises ("LF1 error: ..."); switch off: nothing changes.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import twai_linekeep as LK
from twai_arbiter import tag_same as _tag_same   # ARB0 fix b: FX3 "by" tag, same owner as the name prefix

LF1_ON = True            # owner 23.11.: new switches on
LF1_AHEAD_M = 5.0        # owner value: no other line 1 unit more than this ahead of the block front
LF1_RESUME_M = 0.0       # a unit sent back rejoins its group when it is no more than this ahead of the block front
LF1B_ON = True           # fix 23.11.: release by the line slot (owner: new switches on); False = the old position rule
LF1B_HYST_M = 2.0        # guessed: a held unit is released when its slot is at most LF1_AHEAD_M - this ahead
LF1_GAP_M = 2.0          # a slot pushed out of the block's frontage keeps this gap to the block edge (PKW1_GAP_M)
LF1_NAME = "Line 1 LF1 back %s"
SKIP_NAMES = ("Guard general", "Claude:", "Plan:")
LF1C_ON = True           # fix 23.11.: no pull out of a fight, an attacking unit taken back again stays held (no loop)
LF1C_LOOP_S = 20         # guessed: a take this soon after the release of the same unit is a loop (session: 2 to 6 s)


from twai_unitq import tick_or0 as _now
from twai_unitq import mem_tick as _mem_tick   # P2b B mem


def _mem(tac, now):
    return _mem_tick(tac, "_lf1", now, lambda: {"tick": None, "back": set(), "said": {}})


def apply(tac, st, groups, foes, pkw_mem):
    """Hook at the end of twai_pikewall._apply (after the wall groups, before CO1). Never raises."""
    if not LF1_ON:
        return
    try:
        if not LK.gate(tac, st):
            return
        _apply(tac, st, groups, foes, pkw_mem or {})
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "LF1", e)


from twai_linekeep import is_missile_unit as _missile   # P2b T05 M1


def contact(tac, st, foes, blk, line):
    """True once the fight started: PR1 contact latch, a block attack (BA1), a block or line 1 unit in melee."""
    try:
        if LK._mod("twai_pairfront").contact_pairs(tac) is not None:
            return True
    except Exception:  # noqa
        pass
    try:
        if LK._mod("twai_blockattack").running(tac, st):
            return True
    except Exception:  # noqa
        pass
    return any(LK.melee(u, foes) for u in list(blk) + list(line) if not u.get("routing"))


def _bf1(tac, uid, name):
    try:
        BF = __import__("twai_bindfirst")
        return BF.BF1_ON and (BF.owned(tac, uid) or name.startswith("PK1 "))
    except Exception:  # noqa
        return False


def candidates(tac, st, groups, foes, phal):
    """Line 1 foot units that are no block members and that LF1 may send back."""
    ret = getattr(tac, "retreating", None) or {}
    gof = LK.group_of(groups)
    out = []
    for u in tac.with_role(st, "line1"):
        uid = u["id"]
        if uid in phal or uid in ret or TRIP.rt(u, "T01-305", "twai_linefront.candidates") or not tac.alive(u) or not LK.foot(tac, u) \
                or _missile(tac, u):
            continue
        g = gof.get(uid)
        name = str((g or {}).get("name") or "")
        if g is not None and (LK.owner(g)[1] in ("exit", "directive") or name.startswith(SKIP_NAMES)):
            continue
        if g is not None and LK._mod("twai_village").lf1_skips(g):
            continue   # VIL4f fix 15.12. (own switch VIL4F_LF1_ON): the village or fort plan owns this unit (battle 2: 12 of 28 held 400 to 700 m from their gaps)
        if _bf1(tac, uid, name):
            continue   # BF1: a binder, flanker or PK1 holder is not pulled back level with the block
        if LF1C_ON and fighting(tac, st, u, g, foes):
            continue   # LF1c: never out of a melee or a strike that is about to land
        out.append(u)
    return out


def fighting(tac, st, u, g, foes):
    """LF1c: u is in melee (NR1 touching) or its attack target is within striking reach."""
    if LK.melee(u, foes):
        return True
    if (g or {}).get("task") != "attack":
        return False
    x = (st.get("by_id") or {}).get(g.get("target"))
    return x is not None and LK.d_(LK.p_(u), LK.p_(x)) <= LK.T().CONTACT * 1.4


def _apply(tac, st, groups, foes, pkw_mem):
    now = _now(st)
    m = _mem(tac, now)
    by = st.get("by_id") or {}
    blk = [by[x] for x in (pkw_mem.get("members") or ()) if x in by and tac.alive(by[x])]
    phal = set(pkw_mem.get("phal") or ()) | {u["id"] for u in blk}
    line = [u for u in tac.with_role(st, "line1") if tac.alive(u) and LK.foot(tac, u)]
    if not blk or contact(tac, st, foes, [by[x] for x in phal if x in by], line):
        for uid in sorted(m["back"]):
            LK.say(tac, m["said"], uid, ("free", now), "LF1: %s free again (%s)" % (
                uid, "contact" if blk else "no phalanx block"))
        m["back"] = set()
        m["loop"], m["rel"] = set(), {}   # LF1c: a new approach starts without loop memory
        return
    loop, rel = m.setdefault("loop", set()), m.setdefault("rel", {})
    a = tuple(getattr(tac, "anchor", None) or (0.0, 0.0))
    fwd, lat = LK.axes(tac)
    prog = lambda u: LK.dot(LK.p_(u), fwd)   # noqa: E731
    lat_of = lambda p: LK.dot((p[0] - a[0], p[1] - a[1]), lat)   # noqa: E731
    front = max(prog(u) for u in blk)
    lo = min(lat_of(LK.p_(u)) - LK.width(u) / 2.0 for u in blk)
    hi = max(lat_of(LK.p_(u)) + LK.width(u) / 2.0 for u in blk)
    fo = None
    try:
        fo = LK._mod("twai_pairfront").frozen_order(tac)
    except Exception:  # noqa
        pass
    fi = {x: k for k, x in enumerate(fo or [])}
    bi = [fi[u["id"]] for u in blk if u["id"] in fi]
    gof = LK.group_of(groups)
    back = set()
    for u in candidates(tac, st, groups, foes, phal):
        uid = u["id"]
        lead = prog(u) - front
        g = gof.get(uid)
        sl = LK.slots(g, st).get(uid) if g is not None and g.get("task") == "move" else None
        if LF1B_ON and uid in m["back"] and sl is not None:   # LF1b: a held unit is released by its slot too
            if LK.dot(sl, fwd) - front <= LF1_AHEAD_M - LF1B_HYST_M and lead <= LF1_RESUME_M:
                continue
        elif not (lead > LF1_AHEAD_M or (uid in m["back"] and lead > LF1_RESUME_M)) and not (
                LF1C_ON and uid in loop and uid in m["back"] and (g or {}).get("task") == "attack"):   # LF1c: held
            continue
        lu = lat_of(sl if sl is not None else LK.p_(u))
        w = LK.width(u)
        if lo - w / 2.0 - LF1_GAP_M < lu < hi + w / 2.0 + LF1_GAP_M:   # inside the block's frontage: to its side
            left = (fi[uid] < min(bi)) if (uid in fi and bi) else (lu < (lo + hi) / 2.0)
            lu = lo - LF1_GAP_M - w / 2.0 if left else hi + LF1_GAP_M + w / 2.0
        t = front - LK.dot(a, fwd)
        p = (a[0] + lat[0] * lu + fwd[0] * t, a[1] + lat[1] * lu + fwd[1] * t)
        LK.take_out(groups, uid)
        groups.append(_tag_same({"name": LF1_NAME % uid, "units": [uid], "task": "move", "shape": "free",
                       "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "to": [p[0], p[1]],
                       "face": [p[0] + fwd[0] * 2000.0, p[1] + fwd[1] * 2000.0], "run": False}))
        back.add(uid)
        LK.held(tac, st, uid)
        LK.note(tac, uid, "LF1: back level with the phalanx block")
        if uid not in m["back"]:
            LK.say(tac, m["said"], uid, ("back", now), "LF1: %s back level with the phalanx block (%d m ahead of "
                                                     "the block front)" % (uid, round(lead)))
            if LF1C_ON and (g or {}).get("task") == "attack" and now - rel.get(uid, -9999) <= LF1C_LOOP_S:
                loop.add(uid)   # LF1c: taken again soon after its release with an attack: the pair loop
                LK.say(tac, m["said"], uid, ("loop", now), "LF1c: %s taken back again %d s after its release: held "
                                                         "until contact (its attack would loop)" % (uid, now - rel[uid]))
    for uid in sorted(m["back"] - back):
        LK.say(tac, m["said"], uid, ("level", now), "LF1: %s level with the phalanx block again" % uid)
        rel[uid] = now   # LF1c
        loop.discard(uid)
    m["back"] = back
