"""twai_lineintact.py - LH1 (owner 23.11., game test 20261123_014110): the line stays intact.

Owner: "The phalanx units generally left the line shortly before the melee started and went to the side. Don't do that
any more. The line must always stay intact. 'Each unit is assigned the nearest enemy' does not mean the line breaks
while the enemy still has a second line or reserve that is free. Only when all player units are engaged may the line
dissolve." And: "the pikes were baited forward by me, then hit in the flank and killed." The danger is sideways walks
and running ahead after a bait; a line that closes in on a standing enemy line as a line is wanted.

Line: PR1's line (twai_pairfront.line_units: role line1 foot, no missile foot, not retreating, plus the PKW1/PHX1 block
members), only while PR1 owns the pairing (line order fixed) and the line has at least 2 members. Field only
(twai_linekeep.gate).
Closed: some enemy land unit is free. Counted: every living, not routing, visible enemy unit (foot, cavalry, elephants,
generals), not artillery (LH_SKIP_ROLES, my choice: a gun never gets engaged) and not one farther than LH_FAR_M from
every own unit. Bound: an own living unit within T.CONTACT of it, or an own unit within T.CONTACT + LH_LOSS_MARGIN_M
that lost men in the last NR1 loss span (twai_noretreat.NR_LOSS_S). Latch: the line dissolves when no enemy is free;
it stays dissolved at least LH_LATCH_S, and closes again only when an enemy has been free for LH_LATCH_S. Logs: every
LH_LOG_S while closed "LH1: line closed, free enemy E1.3 (64 m)"; on each change "LH1: line dissolves (every enemy
land unit is bound)" / "LH1: line closes again (E1.7 free for 20 s)".
While closed, per line member u (D = its line depth: the median depth along fwd of the other line members, at least
the anchor; its lane: lateral offset of the enemy from u's fixed PR1 place at most (own + enemy width) / 2):
1. An attack (Pair, "Line 1 pike wall <uid>", H2/H2b attack, others) is kept only on an enemy that touches u (within
   T.CONTACT) or stands in u's lane, at any distance (a target LH1 kept last tick: lane widened by LH_LANE_KEEP_M).
   CO1 keeps the advancing line aligned (block members ahead of D may be held, rule 6). A kept attack gets
   on_target_lost "halt" and no attack_from (no walk round, no executor pick of a far nearest enemy).
   Leash (bait guard): a kept target that backed off more than LH_BACK_M (along fwd, since LH1 first kept it) while u
   is more than LH_LEASH_M ahead of D is dropped; u walks back to its slot and does not take that enemy again for
   LH_DROP_S and until it is back within LH_RETURN_M of D.
   LH1c (switch LH1C_ON, scene runner IV3 23.11.): a member never runs more than LH_LEASH_M ahead of the line on an
   enemy that does not touch it, whatever the target (rule 1, rule 3, LH1b directives). Lead = its depth minus the
   plain median of the other members (no anchor floor: the real line). A lead over LH_LEASH_M, and a bait drop, set a
   return latch (m["back"]); while latched it takes no enemy that does not touch it and walks back to its slot at that
   median (the bait guard uses the same lead), until its lead is at most LH_RETURN_M. Touching enemies stay allowed.
   nr_free: a phalanx LH1 sends back (latched or dropped, an enemy still touching, no own losses for LH1C_CALM_S)
   leaves NR1d's hold, so the walk back goes out (twai_noretreat.gate skip).
2. Side jobs are refused for move and attack tasks: PR2 side, free flank, EL3 backup, EL2 help, MS1 escort, F3, pursuit,
   and the H2/H2b moves (side walks, side points). Halts are kept (they hold where they stand).
3. A refused unit attacks an allowed enemy (touching first, then the nearest foot in its lane) in "Line 1 LH1 <uid>",
   else (and after a leash drop) it walks back to / holds its slot in "Line 1 LH1 <uid>" (its PR1 place at depth D,
   facing fwd, walking). LK.held keeps its pairing clocks from marking the pair unreachable.
   Log once per change: "LH1: A1.2 stays in the line (E1.3 43 m beside its lane, 3 free enemy units)".
4. Move and halt groups that hold only line members lose engage_within_m (the executor's slot reflex would chase an
   enemy up to 60 m from the slot, sideways too): LH1 gives the allowed attacks itself.
5. st["lh1_line"] (the member ids) for twai_patharound._route: a line member never walks round another line member.
6. block_exempt: twai_formation.co2_free's "block member" exemption does not hold for a member ahead of its line depth,
   so CO1 may hold it.
Never touched: exit, Claude directive and PT1 task (LH1b, twai_lhdirect, limits those), emergency (GE*, guards, SU1), safety (H4 relief, SP3, GE4, SW1, CH1,
CS1, MS1 cover), skirmish, cycle groups, PK1. NR1 (after the executor) wins in real melee: a slot return of a unit with
losses or an enemy within 8 m becomes its attack on the enemy in contact. TP1 and RP1 act on enemies in contact.
Dissolved (no free enemy) or switch off: nothing is changed, groups and state are as before.
Hook: one late pass in Tactician.step, between PKW1 and CO1 (twai_tactics late tuple). Never raises. Switch LH1_ON.
"""
import twai_linekeep as LK
from twai_arbiter import tag_same as _tag_same   # ARB0 fix b: FX3 "by" tag, same owner as the name prefix
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_skirmbind as SKB  # SKB1: a free skirmisher that alone keeps the line closed gets one binder (SKB.SKB1_ON)

LH1_ON = True              # owner 23.11.: the line stays intact until every enemy land unit is engaged
LH1C_ON = True             # LH1c 23.11.: hard leash for every lane attack, back to the slot after a drop, NR1d release
LH1C_CALM_S = 3            # guessed: nr_free only when the phalanx lost no men for this long
LH1D_ON = True             # LH1d 23.11.: a dropped bait stays dropped while it runs off or stays beyond the leash
LH1D_WIN_S = 3             # guessed: "runs off" = its gap to the line grew over this many seconds ...
LH1D_EPS_M = 1.0           # guessed: ... by more than this
LH_LEASH_M = 15.0          # guessed: bait guard only when the unit is more than this ahead of its line depth ...
LH_BACK_M = 5.0            # guessed: ... and its target backed off more than this since LH1 first kept the attack
LH_DROP_S = 10             # guessed: a dropped bait target is not taken again for this long ...
LH_RETURN_M = 5.0          # guessed: ... and until the unit is back within this of its line depth
LH1E_ON = True             # LH1e 29.11.: two equally near targets: stay with the current one (no A/B alternating)
LH1E_KEEP_M = 5.0          # guessed (owner rule 29.11., to confirm): a new pick must be nearer than the kept one by more
LH_LANE_KEEP_M = 5.0       # guessed: a kept target may drift this much out of the lane (no edge flicker)
LH_FAR_M = 400.0           # guessed (orchestrator): an enemy farther than this from every own unit is not counted
LH_LOSS_MARGIN_M = 5.0     # guessed (report): bound by losses only within CONTACT + this
LH_LATCH_S = 20            # guessed (orchestrator): dissolved at least this long; closing again needs this long free
LH_LOG_S = 20              # "line closed" log line at most this often
LH_SKIP_ROLES = ("artillery",)   # my choice: enemy roles that never count as free
LH_AHEAD_EPS_M = 2.0       # block_exempt: "ahead of its line depth" from this far (as CO1_FWD_EPS)
NAME = "Line 1 LH1 %s"
BACK_TAG = "back to its line slot first"   # LH1c refusal text (allowed)
SIDE = ("PR2 side", "Flank", "EL3 backup", "EL2 help", "Escort of", "F3", "Pursuit")   # always refused (move, attack)
H2 = ("H2 ", "H2b ")       # H2/H2b: moves refused, attacks by rule 1, halts kept
ACT_CLS = ("role", "shape", "other")
KEEP_OWN = ("PK1",)


from twai_unitq import tick_or0 as _now


def _mem(tac, now):
    m = tac.__dict__.get("_lh1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_lh1"] = {"tick": None, "closed": False, "members": set(), "depth": {}, "said": {},
                                    "logt": None, "open": False, "open_at": None, "free_since": {}, "ok": {},
                                    "drop": {}}
    return m


def _median(v):
    v = sorted(v)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.0


def free_enemies(tac, st, foes):
    """[(enemy, distance to the nearest own unit)] of the free enemy land units (rules in the docstring)."""
    T = LK.T()
    c = T.CONTACT
    own = tac.own(st)
    now = _now(st)
    try:
        span = LK._mod("twai_noretreat").NR_LOSS_S
    except Exception:  # noqa
        span = 10
    lost = {u["id"] for u in own if _lost(tac, u["id"], now, span)}
    out = []
    for e in foes:
        if (e.get("men") or 0) <= 0 or e.get("routing") or e.get("kind") == "ship":
            continue
        try:
            if tac.db.role_of(e) in LH_SKIP_ROLES:
                continue
        except Exception:  # noqa
            pass
        pe = LK.p_(e)
        ds = [(LK.d_(LK.p_(u), pe), u["id"]) for u in own]
        if not ds or min(ds)[0] > LH_FAR_M:
            continue
        if any(d <= c or (uid in lost and d <= c + LH_LOSS_MARGIN_M) for d, uid in ds):
            continue
        out.append((e, min(ds)[0]))
    return out


def _lost(tac, uid, now, span):
    try:
        return tac.losses(uid, now, span) > 0
    except Exception:  # noqa
        return False


def apply(tac, st, groups, foes):
    """Late pass on the final field groups (after PKW1, before CO1). Never raises."""
    if not LH1_ON:
        return
    try:
        m = _mem(tac, _now(st))
        m["tick"] = _now(st)
        m["closed"], m["members"], m["depth"] = False, set(), {}
        m["prev_ok"], m["ok"] = m.get("ok") or {}, {}   # leash: the targets kept last tick (eid, depth when first kept)
        if LH1C_ON:
            m["slot"] = set()   # LH1c: members LH1 sends to their slot this tick (nr_free)
        st.pop("lh1_line", None)
        if not LK.gate(tac, st):
            return
        _apply(tac, st, groups, foes, m)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "LH1", e)


def _closed(tac, m, free, now):
    """The latch: True while the line is closed (logs each change)."""
    fs = m["free_since"]
    ids = {e["id"] for e, _d in free}
    for x in [x for x in fs if x not in ids]:
        fs.pop(x)
    for x in ids:
        fs.setdefault(x, now)
    if not m["open"]:
        if not ids:
            m["open"], m["open_at"] = True, now
            tac.log("LH1: line dissolves (every enemy land unit is bound)")
        return not m["open"]
    long = sorted(x for x in ids if now - fs[x] >= LH_LATCH_S)
    if long and now - m["open_at"] >= LH_LATCH_S:
        m["open"] = False
        m["logt"] = None
        tac.log("LH1: line closes again (%s free for %d s)" % (long[0], now - fs[long[0]]))
    return not m["open"]


def _apply(tac, st, groups, foes, m):
    PRF = LK._mod("twai_pairfront")
    if not PRF.owns(tac):
        return
    line = [u for u in PRF.line_units(tac, st) if not u.get("routing")]
    if len(line) < 2:
        return
    now = _now(st)
    free = free_enemies(tac, st, foes)
    closed = _closed(tac, m, free, now)
    if SKB.SKB1_ON:   # SKB1: one unit binds a free skirmisher that alone keeps the line closed (leaves the line)
        line = SKB.apply(tac, st, groups, foes, line, free, closed)
    if not closed:
        if LH1C_ON:
            m["back"] = set()   # LH1c: no return latch survives a dissolved line
        return
    ids = {u["id"] for u in line}
    m["closed"], m["members"] = True, set(ids)
    st["lh1_line"] = sorted(ids)
    if free and (m["logt"] is None or now - m["logt"] >= LH_LOG_S):
        m["logt"] = now
        e = min((x[0] for x in free), key=lambda x: (min(LK.d_(LK.p_(x), LK.p_(u)) for u in line), x["id"]))
        tac.log("LH1: line closed, free enemy %s (%d m)" % (e["id"], round(min(LK.d_(LK.p_(e), LK.p_(u))
                                                                                for u in line))))
    fwd, lat = LK.axes(tac)
    a = tuple(getattr(tac, "anchor", None) or (0.0, 0.0))
    a0 = LK.dot(a, fwd)
    place = (tac.__dict__.get("_pr1") or {}).get("place") or {}
    prog = {u["id"]: LK.dot(LK.p_(u), fwd) for u in line}
    for u in line:
        m["depth"][u["id"]] = max(a0, _median([prog[x] for x in ids if x != u["id"]]))
    ctx = {"fwd": fwd, "lat": lat, "a": a, "place": place, "nfree": len(free), "by": st.get("by_id") or {},
           "now": now, "prog": prog, "drop": m["drop"], "tac": tac}   # tac: CMD6b leash_m in _leash
    away = ctx["away"] = _bait_away(m, ctx, ids) if LH1D_ON else {}   # LH1d: bait running off or beyond the leash
    for uid in [x for x, (eid, t0) in m["drop"].items() if now - t0 >= LH_DROP_S and x in prog
                and prog[x] - m["depth"][x] <= LH_RETURN_M and not away.get(x, (0, 0))[1]]:
        m["drop"].pop(uid)
        if LH1D_ON:
            m["dgap"].pop(uid, None)
    if LH1C_ON:   # LH1c: lead before the real line (no anchor floor), return latch beyond the leash
        back = m.setdefault("back", set())
        ctx["med"] = {x: _median([prog[y] for y in ids if y != x]) for x in prog}
        ctx["back"] = back
        for x in sorted(prog):
            lead = prog[x] - ctx["med"][x]
            if lead > LH_LEASH_M:
                back.add(x)
            elif lead <= LH_RETURN_M:
                back.discard(x)
    LK._mod("twai_lhdirect").apply(tac, st, groups, foes, m, ctx, line, free)   # LH1b: Claude/PT1 keep the line
    for u in sorted(line, key=lambda x: x["id"]):
        _unit(tac, st, groups, foes, m, ctx, u)
    for g in groups:   # rule 4: no slot reflex on groups of line members only
        if g.get("engage_within_m") and g.get("task") in ("move", "halt") and g.get("units") \
                and all(x in ids for x in g["units"]) and LK.owner(g)[1] in ACT_CLS:
            g.pop("engage_within_m", None)


def _bait_away(m, ctx, ids):
    """LH1d: uid -> (runs, away) for its dropped bait. runs: the bait's gap to the median depth of the other line
    members grew by more than LH1D_EPS_M over LH1D_WIN_S (or less history than that). away: runs, or it stands more
    than LH_LEASH_M ahead of that depth. A gone, routing or unseen bait is missing (the old LH1 rule decides)."""
    hist, now, prog, out = m.setdefault("dgap", {}), ctx["now"], ctx["prog"], {}
    for uid in sorted(m["drop"]):
        eid = m["drop"][uid][0]
        e = ctx["by"].get(eid)
        if uid not in prog or e is None or (e.get("men") or 0) <= 0 or e.get("routing"):
            hist.pop(uid, None)
            continue
        gap = LK.dot(LK.p_(e), ctx["fwd"]) - _median([prog[y] for y in ids if y != uid])
        h = hist.get(uid)
        if not h or h[0] != eid:
            h = hist[uid] = (eid, [])
        h[1].append((now, gap))
        while len(h[1]) > 1 and h[1][1][0] <= now - LH1D_WIN_S:
            h[1].pop(0)
        t0, g0 = h[1][0]
        run = now - t0 < LH1D_WIN_S or gap - g0 > LH1D_EPS_M
        out[uid] = (run, run or gap > LH_LEASH_M)
    return out


def _lat_of(ctx, p):
    a, lat = ctx["a"], ctx["lat"]
    return LK.dot((p[0] - a[0], p[1] - a[1]), lat)


def _slot_lat(ctx, u):
    p = ctx["place"].get(u["id"])
    return _lat_of(ctx, p) if p else _lat_of(ctx, LK.p_(u))


def allowed(tac, ctx, u, e, keep):
    """None when u may attack e (touching it or in its lane, not a dropped bait target), else the reason text."""
    dr = (ctx.get("drop") or {}).get(u["id"])
    touch = (LH1D_ON and LK.d_(LK.p_(u), LK.p_(e)) <= LK.T().CONTACT   # LH1d: a touching bait that does not run off
             and not (ctx.get("away") or {}).get(u["id"], (0, 0))[0])
    if dr and dr[0] == e["id"] and not touch:
        return "%s dropped as bait" % e["id"]
    if touch or LK.d_(LK.p_(u), LK.p_(e)) <= LK.T().CONTACT:
        return None
    if LH1C_ON and u["id"] in ctx.get("back", ()):   # LH1c: latched: back to the slot first, touching enemies only
        return "%s: %s" % (e["id"], BACK_TAG)
    off = abs(_lat_of(ctx, LK.p_(e)) - _slot_lat(ctx, u))
    if off <= (LK.width(u) + LK.width(e)) / 2.0 + (LH_LANE_KEEP_M if keep else 0.0):
        return None
    return "%s %d m beside its lane" % (e["id"], round(off))


def _pick(tac, ctx, u, foes, prev=None):
    """The enemy u may attack: the nearest touching one, else the nearest foot in its lane. Or None.
    LH1e: prev (last tick's pick) stays while still in the same candidate list and no other is nearer by LH1E_KEEP_M."""
    c = LK.T().CONTACT
    pu = LK.p_(u)
    touch = [e for e in foes if LK.d_(pu, LK.p_(e)) <= c and allowed(tac, ctx, u, e, False) is None]
    if touch:
        cand = touch
    else:
        cand = [e for e in foes if not LK.mounted(tac, e) and allowed(tac, ctx, u, e, False) is None
                and LK._mod("twai_cmdlead").lane_ok(tac, u, e)]   # CMD6b: no lane enemy beyond 30 m in a hold sector
    if not cand:
        return None
    best = min(cand, key=lambda e: (LK.d_(pu, LK.p_(e)), e["id"]))
    if LH1E_ON and prev:
        old = next((e for e in cand if e["id"] == prev), None)
        if old is not None and LK.d_(pu, LK.p_(old)) - LK.d_(pu, LK.p_(best)) <= LH1E_KEEP_M:
            return old
    return best


def _leash(m, ctx, u, t, depth):
    """The bait guard: the reason text when the kept target t backed off while u ran ahead of its line depth."""
    rec = m["prev_ok"].get(u["id"])
    if not rec or rec[0] != t["id"]:
        return None
    back = LK.dot(LK.p_(t), ctx["fwd"]) - rec[1]
    ahead = ctx["prog"][u["id"]] - depth
    lim = LK._mod("twai_cmdlead").leash_m(ctx.get("tac"), u, LH_LEASH_M)   # CMD6b: 8 m in a hold sector
    if ahead > lim and back > LH_BACK_M:
        return "%s backs off %d m, %d m ahead of the line" % (t["id"], round(back), round(ahead))
    return None


def _unit(tac, st, groups, foes, m, ctx, u):
    uid = u["id"]
    g = LK.group_of(groups).get(uid)
    if g is None or LK._mod("twai_elesupport").keeps(tac, st, u, g):   # EL5 (own switch): the elephant's backup
        return
    name = str(g.get("name") or "")
    own, cls = LK.owner(g)
    task = g.get("task")
    side = name.startswith(SIDE)
    if not side and (cls not in ACT_CLS or own in KEEP_OWN):
        return
    if task == "halt" or task not in ("attack", "move"):
        m["said"].pop(uid, None)
        return
    if task == "move" and not side and not name.startswith(H2):
        m["said"].pop(uid, None)
        return   # the line's own moves (PR1 Line 1, PKW1 wall, LF1, BO2, LC1, CO1): kept (rule 4 only)
    depth = m["depth"][uid]
    ld = ctx["med"][uid] if LH1C_ON else depth   # LH1c: the bait guard and the walk back measure the real line
    why, bait = None, False
    if task == "attack" and not side:
        t = ctx["by"].get(g.get("target") or "")
        if t is not None and t.get("side") == "E" and (t.get("men") or 0) > 0 and not t.get("routing"):
            rec = m["prev_ok"].get(uid)
            kept = bool(rec and rec[0] == t["id"])
            why = allowed(tac, ctx, u, t, kept)
            if why is None or (LH1C_ON and why.endswith(BACK_TAG)):   # LH1c: a latched bait chase is still a bait
                b = _leash(m, ctx, u, t, ld)
                if b is not None or why is None:
                    why, bait = b, b is not None
            if why is None:
                m["said"].pop(uid, None)
                m["ok"][uid] = rec if kept else (t["id"], LK.dot(LK.p_(t), ctx["fwd"]))
                if g.get("on_target_lost") != "halt" or g.get("attack_from"):
                    if g.get("units") == [uid]:
                        g["on_target_lost"] = "halt"
                        g.pop("attack_from", None)
                    else:
                        LK.put(groups, uid, LK._mod("twai_shieldwait").fix(tac, st, u, _attack(uid, t, g)), at=_at(groups, g))   # UF2c
                return
            if bait:
                m["drop"][uid] = (t["id"], ctx["now"])
                if LH1C_ON:
                    ctx["back"].add(uid)
        else:
            why = "target gone"
    else:
        why = "refuses %s" % (name.rsplit(" ", 1)[0] if name.endswith(uid) else name)
    e = None if bait else _pick(tac, ctx, u, foes, (m["prev_ok"].get(uid) or (None,))[0])
    if e is not None:
        m["ok"][uid] = (e["id"], LK.dot(LK.p_(e), ctx["fwd"]))
        LK.put(groups, uid, LK._mod("twai_shieldwait").fix(tac, st, u, _attack(uid, e, g)), at=_at(groups, g))   # UF2c
        LK.note(tac, uid, "LH1: fights %s from its place in the line" % e["id"])
    else:
        LK.put(groups, uid, _slot(ctx, u, ld if LH1C_ON and uid in ctx["back"] else depth), at=_at(groups, g))
        LK.note(tac, uid, "LH1: holds its slot in the line")
        LK.held(tac, st, uid)
        if LH1C_ON:
            m["slot"].add(uid)
    LK.say(tac, m["said"], uid, (why.split(" ")[0], e["id"] if e else None),
           "LH1: %s stays in the line (%s, %d free enemy units)%s" % (
               uid, why, ctx["nfree"], (", fights %s" % e["id"]) if e else ""))


def _at(groups, g):
    return next((i for i, x in enumerate(groups) if x is g), len(groups))


def _attack(uid, e, g):
    out = {"name": NAME % uid, "units": [uid], "task": "attack", "target": e["id"], "run": True,
           "on_target_lost": "halt"}
    if g.get("melee"):
        out["melee"] = g["melee"]
    return out


def _slot(ctx, u, depth):
    fwd, lat, a = ctx["fwd"], ctx["lat"], ctx["a"]
    lo = _slot_lat(ctx, u)
    t0 = LK.dot(a, fwd)
    x, z = a[0] + lat[0] * lo + fwd[0] * (depth - t0), a[1] + lat[1] * lo + fwd[1] * (depth - t0)
    return _tag_same({"name": NAME % u["id"], "units": [u["id"]], "task": "move", "shape": "free", "to": [x, z],
            "positions": [{"unit": u["id"], "x": x, "z": z}], "face": [x + fwd[0] * 300.0, z + fwd[1] * 300.0],
            "run": False})


def block_exempt(tac, st, u, g=None):
    """twai_formation.co2_free: False when the "block member" exemption must not hold for u (the line is closed this
    tick and u stands ahead of its line depth: CO1 may hold it). True otherwise (switch off: always True)."""
    if not LH1_ON:
        return True
    try:
        m = tac.__dict__.get("_lh1")
        if not m or m.get("tick") != _now(st) or not m.get("closed") or u["id"] not in m.get("members", ()):
            return True
        fwd = LK.axes(tac)[0]
        return LK.dot(LK.p_(u), fwd) <= m["depth"].get(u["id"], float("inf")) + LH_AHEAD_EPS_M
    except Exception:  # noqa
        return True


def nr_free(tac, st, now):
    """LH1c: ids of phalanx line members that leave NR1d's melee hold this tick (twai_noretreat.gate skip): LH1 sent
    the unit to its slot (a return latch or a bait drop: it is beyond the leash or its target backed off), an enemy
    still touches it and it lost no men for LH1C_CALM_S. Empty when a switch is off. Never raises."""
    if not (LH1_ON and LH1C_ON):
        return set()
    try:
        m = tac.__dict__.get("_lh1")
        if not m or m.get("tick") != now or not m.get("closed") or not m.get("slot"):
            return set()
        NR = LK._mod("twai_noretreat")
        by = st.get("by_id") or {u["id"]: u for u in st.get("units") or []}
        foes = [e for e in VI.units(tac, st) if e.get("side") == "E" and e.get("kind") != "ship"
                and (e.get("men") or 0) > 0]
        out = set()
        for uid in sorted(m["slot"] & (set(m.get("drop") or {}) | set(m.get("back") or ()))):
            u = by.get(uid)
            if u is not None and NR.touching(u, foes) and not _lost(tac, uid, now, LH1C_CALM_S) \
                    and NR.phalanx(tac, u):
                out.add(uid)
        return out
    except Exception:  # noqa
        return set()
