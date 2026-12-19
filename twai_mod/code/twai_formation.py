"""twai_formation.py - CO1 (owner foot.13 / common.8, Plan_IV.md invariant I9): the army advances closed.

Why: game test 20261121_142115, the line spread grew to 145 to 153 m, units ran ahead of the main army. Owner rule: no
unit runs far ahead of the main army; "far" is more than 10 s of march of the main army (its walking speed times 10 s).

Late pass (twai_tactics hook after SV1, the last of LC1, PKW1, CO1). Reference: the line 1 foot units (role line1, no
cavalry, no missile foot, not in an exit group). Their progress along fwd: the rearmost of them (in contact: the
rearmost of those in melee, the front of the fight). A unit that gained less than CO1_STUCK_M in CO1_STUCK_S while its
target lies ahead (stuck, or walking sideways to its pair) does not hold the line, the next rearmost does: "CO1: A1.3
does not hold the line (stuck or sideways for 15 s)" (fix 21.11.). Main army walking speed: the slowest json
speed_walk among them. PHX1 (fix 21.11.): with a phalanx block and no line 1 unit in melee the block is the anchor
(twai_pikewall.block_line: its wall line, the slowest member's walk), so a unit on its slot never holds the line. While
PR1 owns the pairing (twai_pairfront.owns) keep_pairs is skipped: PR1 holds its pairs itself.
A line 1 or line 2 foot unit that is CO1_AHEAD_S of march (that speed) or more ahead of the reference progress and whose
target (attack target or move slot) lies further ahead waits where it stands: pure halt "Line 1 CO1 waits <uid>", the
bridge stops it where it is. The order type changes, so the executor sends it at once (a pulled-back point would be
swallowed by its 25 m resend filter); a pure halt also follows the pure halt of "Waits for the start plan" without a
resend (the executor's halt compare needs that). A held unit keeps its pair target (fix 21.11., coordinator review: the
pairing re-assigns only on its own rules, a target that routs or is gone or a hold that ran out): its idle clock and
its no-progress clock restart, so neither blocks the pairing. It walks on once it is no more than CO1_RESUME of that
lead ahead. Log once per wait: "CO1: A1.7 waits for the line (would
be 14 s ahead)" (the seconds of its target ahead of the reference). Gaps: CO1 never moves a unit sideways, so line 1
keeps the executor's slot spacing (6 m by design, at most CO1_GAP_M; PKW1 places its side parts within it).
Touched: role groups only (line, pair, flank, spear, join and the LC1/PKW1 line groups), move and attack tasks. Not
touched: cavalry (hammers too), missile foot before contact, units in melee, exit, directive, plan, emergency, safety,
shape and cycle groups, the pursuit phase. Field only (twai_pikepin.field), not in the deployment, not when hopeless.
Never raises. Switch CO1_ON.
"""
import twai_linekeep as LK

CO1_ON = True            # owner 21.11.: new switches on
CO1_AHEAD_S = 10.0       # no line unit more than this many seconds of march ahead of the main army (owner common.8)
CO1_RESUME = 0.5         # a waiting unit walks on when its lead is at most this share of the CO1_AHEAD_S lead
CO1_GAP_M = 10.0         # line 1 neighbours at most this far apart (or the slot spacing by design when larger)
CO1_FWD_EPS = 2.0        # a target this far ahead of the unit means it wants to go forward
CO1_STUCK_M = 5.0        # fix 21.11. (coordinator review): a reference unit that gained less than this along fwd ...
CO1_STUCK_S = 15         # ... in this many seconds while its target lies ahead (stuck, or sideways to its pair) and not
                         # in melee does not hold the line: the next rearmost line 1 unit does
CO2_ON = True            # CO2 (22.11.): CO1 never holds a PHX1 block member nor an engaging unit whose target is close ahead
CO2_LANE_M = 60.0        # engage phase: a line unit whose attack target is at most this far in front of it is not held
LINE_ROLES = ("line1", "line2")


def apply(tac, st, groups, foes):
    """One call per tick on the final field groups (late pass, after LC1 and PKW1). Never raises."""
    if not CO1_ON:
        return
    try:
        if not LK.gate(tac, st) or getattr(tac, "phase", None) == "pursuit":
            return
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "CO1", e)


from twai_linekeep import is_missile_unit as _missile   # P2b T05 M1


def _walk(tac, u):
    try:
        v = float((tac.db.get(u["type"]) or {}).get("speed_walk") or 0.0)
    except (TypeError, ValueError):
        v = 0.0
    return v * LK._mod("twai_underfire").speed_k(tac, u) if v > 0 else None   # UF2b: a mobile shield formation is slower


def gain(tac, uid, now, fwd):
    """Metres gained along fwd in the last CO1_STUCK_S seconds (tactician position history), None without that history."""
    ph = (getattr(tac, "poshist", None) or {}).get(uid) or []
    old = [q for q in ph if now - q[0] >= CO1_STUCK_S]
    if not old:
        return None
    o, c = old[-1], ph[-1]
    return LK.dot((c[1] - o[1], c[2] - o[2]), fwd)


def reference(tac, st, groups, foes, m=None, cache=None):
    """(progress, walking speed, in contact) of the main army, or (None, None, False). See the module text. A stuck
    reference unit (CO1_STUCK_M in CO1_STUCK_S with its target ahead, not in melee) is left out (m: log memory)."""
    fwd = LK.axes(tac)[0]
    now = st.get("tick") or 0
    gof = LK.group_of(groups)
    ref = [u for u in tac.with_role(st, "line1") if LK.foot(tac, u) and not _missile(tac, u)
           and LK.owner(gof.get(u["id"]))[1] != "exit"]
    apart = LK._mod("twai_gather").apart(tac, st)   # GT-ATT-1812b (GATHER1b switch): a late part far away is no reference
    ref = [u for u in ref if u["id"] not in apart] or ref
    if not ref:
        return None, None, False
    engaged = getattr(tac, "phase", None) in ("engage", "pursuit")
    fight = [u for u in ref if LK.melee(u, foes)] if engaged else []
    base = fight
    blk = None if fight else LK._mod("twai_pikewall").block_line(tac, st)
    if blk is not None and blk[1]:   # PHX1 (fix 21.11.): the phalanx block is the anchor of the line
        if m is not None:
            m["stuck"] = set()
        return blk[0], blk[1], False
    if not fight:
        cache = {} if cache is None else cache
        stuck = set()
        held = set((m or {}).get("wait") or ())   # a unit CO1 itself holds stands on purpose: it is not stuck
        freed = (m or {}).get("freed") or {}      # ... nor in the first CO1_STUCK_S after its wait ended
        for u in ref:
            if u["id"] in held or now - freed.get(u["id"], -10 ** 9) < CO1_STUCK_S:
                continue
            g, prog = gof.get(u["id"]), LK.dot(LK.p_(u), fwd)
            td = _target_depth(g, u["id"], st, fwd, cache) if g else None
            gn = gain(tac, u["id"], now, fwd)
            if td is not None and td > prog + CO1_FWD_EPS and gn is not None and gn < CO1_STUCK_M:
                stuck.add(u["id"])
        base = [u for u in ref if u["id"] not in stuck] or ref
        if m is not None:
            old = m.setdefault("stuck", set())
            for uid in sorted(stuck - old):
                if any(u["id"] == uid for u in base):
                    continue   # everybody is stuck: nobody is left out
                tac.log("CO1: %s does not hold the line (stuck or sideways for %d s)" % (uid, CO1_STUCK_S))
            m["stuck"] = {x for x in stuck if not any(u["id"] == x for u in base)}
    s = min(LK.dot(LK.p_(u), fwd) for u in base)
    vs = [v for v in (_walk(tac, u) for u in base) if v]
    return s, (min(vs) if vs else None), bool(fight)


def _shield_pace(tac, st, u):
    """UF2b (GT-ATT-1812b, owner 18.12.: the line stays coherent like a phalanx line): True while another line 1 foot unit
    walks in a mobile shield formation and u does not: CMD6b's whole line advance then keeps CO1's lead rule for u (the
    line walks at the pace of its slowest unit; a target within CO2_LANE_M still frees it for the charge)."""
    UF = LK._mod("twai_underfire")
    if not getattr(UF, "UF2B_ON", False):
        return False
    on = getattr(tac, "ability_on", None) or {}
    if on.get(u["id"]) in UF.UF2_MOBILE:
        return False
    return any(on.get(x["id"]) in UF.UF2_MOBILE for x in tac.with_role(st, "line1") if x["id"] != u["id"]
               and tac.alive(x) and LK.foot(tac, x))


def co2_free(tac, st, u, g, fwd, block, engaged):
    """CO2: why CO1 must not hold this unit ("block member" / "target E1.4 47 m in front"), else None. Never raises."""
    try:
        if not CO2_ON:
            return None
        if LK._mod("twai_cmdlead").advancing(tac, u["id"]) and not _shield_pace(tac, st, u):
            return "line 1 advances (CMD6b)"   # SO1 fix 15.12.: CMD6b advances the whole line 1: no wait
        if u["id"] in block and LK._mod("twai_lineintact").block_exempt(tac, st, u, g):   # LH1: not ahead of the line
            return "block member"
        if not engaged or g.get("task") != "attack":
            return None
        t = (st.get("by_id") or {}).get(g.get("target") or "")
        if not t:
            return None
        d = (t["x"] - u["x"], t["z"] - u["z"])
        ahead, side = LK.dot(d, fwd), LK.dot(d, (-fwd[1], fwd[0]))
        if 0.0 < ahead <= CO2_LANE_M and abs(side) <= LK.width(u):
            return "target %s %d m in front" % (t["id"], round(ahead))
    except Exception:  # noqa
        pass
    return None


def _target_depth(g, uid, st, fwd, cache):
    by = st.get("by_id") or {}
    if g.get("task") == "attack":
        t = by.get(g.get("target") or "")
        return LK.dot(LK.p_(t), fwd) if t else None
    if g.get("task") != "move":
        return None
    if g.get("shape") == "free":
        q = next((q for q in g.get("positions") or [] if q.get("unit") == uid), None)
        return LK.dot((float(q["x"]), float(q["z"])), fwd) if q else None
    key = id(g)
    if key not in cache:
        cache[key] = LK.slots(g, st)
    sl = cache[key].get(uid)
    return LK.dot(sl, fwd) if sl else None


def keep_pairs(tac, st, groups, foes, m):
    """Fix 21.11. (coordinator review): a unit CO1 held last tick keeps the pair target it had when the wait began.
    While the pairing pairs it with that target ("Pair <uid>"), its pairing time is set to now, so the pairing's own
    hold rule (HOLD_S, SWITCH_GAIN) keeps the pair through the wait and HOLD_S after it; the held unit's falling value
    (it does not close in) does not make the pairing pick another enemy. The pairing itself still decides: its order
    rule (no crossing), a target that routs or is gone, melee contact. Never raises."""
    try:
        if LK._mod("twai_pairfront").owns(tac):   # PR1 (fix 21.11.): the frontal pairing holds its pairs itself
            m.get("pair", {}).clear()
            return
        live = {e["id"] for e in foes}
        by = st.get("by_id") or {}
        now = st.get("tick") or 0
        gof = LK.group_of(groups)
        for uid, eid in list((m.get("pair") or {}).items()):
            u, g = by.get(uid), gof.get(uid)
            if uid not in m.get("wait", ()) or u is None or not tac.alive(u) or eid not in live:
                m["pair"].pop(uid, None)
                continue
            cur = (getattr(tac, "assign", None) or {}).get(uid)
            paired = g is not None and str(g.get("name") or "").startswith("Pair") and g.get("target") == eid
            if paired and cur and cur[0] == eid:
                tac.assign[uid] = (eid, now)
    except Exception:  # noqa
        pass


def _apply(tac, st, groups, foes):
    now = st.get("tick") or 0
    m = LK.memory(tac, "_co1")
    if m.get("tick") is not None and now < m["tick"]:   # a new battle
        m.clear()
    m["tick"] = now
    wait = m.setdefault("wait", set())
    said = m.setdefault("said", {})
    keep_pairs(tac, st, groups, foes, m)
    s_ref, v, contact = reference(tac, st, groups, foes, m)
    if s_ref is None or not v:
        wait.clear()
        return
    lead_m = CO1_AHEAD_S * v
    fwd = LK.axes(tac)[0]
    engaged = getattr(tac, "phase", None) in ("engage", "pursuit")
    gof = LK.group_of(groups)
    cache = {}
    now_wait = {}
    try:
        block = set(LK._mod("twai_pikewall").block_ids(tac, st)) if CO2_ON else set()
    except Exception:  # noqa
        block = set()
    co2 = m.setdefault("co2said", {})
    for u in tac.with_role(st, *LINE_ROLES):
        uid, g = u["id"], gof.get(u["id"])
        if g is None or not LK.foot(tac, u) or (_missile(tac, u) and not engaged) or LK.melee(u, foes):
            continue
        if LK.owner(g)[1] != "role" or g.get("task") not in ("move", "attack"):
            continue
        td = _target_depth(g, uid, st, fwd, cache)
        prog = LK.dot(LK.p_(u), fwd)
        if td is None or td <= prog + CO1_FWD_EPS:
            continue
        lead = prog - s_ref
        if lead >= lead_m or (uid in wait and lead > CO1_RESUME * lead_m):
            why = co2_free(tac, st, u, g, fwd, block, engaged)
            if why:
                if now - co2.get(uid, -10 ** 9) >= 10:
                    co2[uid] = now
                    tac.log("CO2: %s not held (%s)" % (uid, why))
                continue
            now_wait[uid] = (g, td)
    for uid in [x for x in wait if x not in now_wait]:
        wait.discard(uid)
        said.pop(uid, None)
        m.setdefault("freed", {})[uid] = now   # the stuck rule looks at its gain only from now on
    for uid, (g, td) in sorted(now_wait.items()):
        u = st["by_id"][uid]
        if uid not in wait:
            LK.say(tac, said, uid, ("wait", now), "CO1: %s waits for the line (would be %d s ahead)" % (
                uid, round((td - s_ref) / v)))
        wait.add(uid)
        at = next((i for i, x in enumerate(groups) if x is g), len(groups))
        line = "Line 2" if (tac.roles or {}).get(uid) == "line2" else "Line 1"
        ng = {"name": "%s CO1 waits %s" % (line, uid), "units": [], "task": "halt", "pure": True,
              "face": [u["x"] + fwd[0] * 300.0, u["z"] + fwd[1] * 300.0]}
        if g.get("engage_within_m"):
            ng["engage_within_m"] = g["engage_within_m"]
        LK.put(groups, uid, ng, at=at)
        LK.note(tac, uid, "CO1: waits for the line")
        LK.held(tac, st, uid)   # waits on purpose: not idle, its pairing not unreachable
        if str(g.get("name") or "").startswith("Pair") and g.get("target"):
            m.setdefault("pair", {})[uid] = g["target"]   # the pair it keeps through the wait (keep_pairs)
    for uid in [x for x in m.get("pair", {}) if x not in wait]:
        m["pair"].pop(uid, None)
