"""twai_lhdirect.py - LH1b: Claude directives and PT1 plan tasks keep the closed line intact (owner rule 23.11.).

LH1 (twai_lineintact) holds the line for the engine's producers but never touches a "Claude:" directive or a "Plan:"
task. So Claude could still pull a closed line member sideways. LH1b closes that gap.
While LH1's line is closed, for each line member whose final group is a "Claude:" or "Plan:" group:
- attack: refused when the target is outside the unit's lane and does not touch it (LH1's lane test,
  twai_lineintact.allowed). A target accepted last tick gets LH1's lane widening (no edge flicker).
- move: refused when the goal lies more than LH_LEASH_M sideways of the unit's slot, unless the goal lies more than
  LH_LEASH_M behind the line depth (a fall back move is kept).
A refused unit keeps LH1's job: the nearest touching or in-lane foot enemy (twai_lineintact._pick), else its slot.
Log "LH1b: <unit> directive <what> refused (line closed, free enemy <E>)" at most once per LH1B_LOG_S per unit.
A refused PT1 task gets the status "suspended (line closed, LH1b)", as PT1 marks an emergency hold; the task stays
and runs again once the line dissolves. Claude's directive stays in tac.directives for the same reason.
Kept: units that are not line members (cavalry, skirmishers, reserve), attacks inside the lane or on a touching
enemy, withdraw, rout and exit groups (other names or tasks), every group after the line dissolved.
Hook: twai_lineintact._apply, right before its per-unit loop (after Claude's and PT1's groups were built in
Tactician.step and before CO1). Never raises. Switch LH1B_ON.
"""
import twai_advtell as ADV  # ADV3: the refusal goes into Claude's next briefing
import twai_linekeep as LK

LH1B_ON = True             # owner 23.11.: the line stays intact, also against Claude's directives and PT1 tasks
LH1B_LOG_S = 20            # refusal log line at most this often per unit
LH1B_STATUS = "suspended (line closed, LH1b)"
CLAUDE = ("Claude:", "Plan:")


def _LH():
    return LK._mod("twai_lineintact")


def _mem(tac, now):
    m = tac.__dict__.get("_lh1b")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_lh1b"] = {"tick": None, "said": {}, "ok": {}, "prev_ok": {}}
    m["tick"] = now
    return m


def apply(tac, st, groups, foes, lm, ctx, line, free):
    """Called by LH1 while its line is closed (lm: LH1 memory, ctx: LH1 geometry). Never raises."""
    if not LH1B_ON:
        return
    try:
        _apply(tac, st, groups, foes, lm, ctx, line, free)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "LH1b", e)


def _apply(tac, st, groups, foes, lm, ctx, line, free):
    m = _mem(tac, ctx["now"])
    m["prev_ok"], m["ok"] = m["ok"], {}
    gof = LK.group_of(groups)
    for u in sorted(line, key=lambda x: x["id"]):
        g = gof.get(u["id"])
        if g is None or not str(g.get("name") or "").startswith(CLAUDE):
            continue
        res = _check(tac, ctx, lm, m, u, g)
        if res is not None:
            _refuse(tac, st, groups, foes, lm, ctx, m, u, g, res, free)


def _check(tac, ctx, lm, m, u, g):
    """None when the group is kept, else (what, its target or None)."""
    LH, uid = _LH(), u["id"]
    if g.get("task") == "attack":
        t = ctx["by"].get(g.get("target") or "")
        if t is None or t.get("side") != "E" or (t.get("men") or 0) <= 0 or t.get("routing"):
            return None
        if LH.allowed(tac, ctx, u, t, m["prev_ok"].get(uid) == t["id"]) is None:
            m["ok"][uid] = t["id"]
            return None
        return "attack %s" % t["id"], t
    if g.get("task") == "move":
        to = g.get("to") or next(([q["x"], q["z"]] for q in g.get("positions") or [] if q.get("unit") == uid), None)
        if not to:
            return None
        side = abs(LH._lat_of(ctx, to) - LH._slot_lat(ctx, u))
        if side <= LH.LH_LEASH_M or LK.dot(to, ctx["fwd"]) < lm["depth"][uid] - LH.LH_LEASH_M:
            return None
        return "move %d m sideways" % round(side), None
    return None


def _refuse(tac, st, groups, foes, lm, ctx, m, u, g, res, free):
    LH, uid = _LH(), u["id"]
    what, t = res
    name = str(g.get("name") or "")
    ids = {e["id"] for e, _d in free}
    if t is not None and t["id"] in ids:
        fe = t["id"]
    elif free:
        fe = min((e for e, _d in free), key=lambda e: (LK.d_(LK.p_(u), LK.p_(e)), e["id"]))["id"]
    else:
        fe = "none"
    e = LH._pick(tac, ctx, u, foes)
    at = LH._at(groups, g)
    if e is not None:
        LK.put(groups, uid, LH._attack(uid, e, g), at=at)
        LK.note(tac, uid, "LH1b: fights %s from its place in the line (directive refused)" % e["id"])
    else:
        back = LH.LH1C_ON and uid in ctx.get("back", ())   # LH1c: a latched unit walks back to the real line
        LK.put(groups, uid, LH._slot(ctx, u, ctx["med"][uid] if back else lm["depth"][uid]), at=at)
        LK.note(tac, uid, "LH1b: holds its slot in the line (directive refused)")
        LK.held(tac, st, uid)
    if name.startswith("Plan:"):
        try:
            task = LK._mod("twai_plantask").state(tac)["tasks"].get(uid)
            if task is not None and task.get("status") != "done":
                task["status"] = LH1B_STATUS
        except Exception:  # noqa
            pass
    ADV.note(tac, uid, what.split(" ")[0], t["id"] if t is not None else None, "%s %s (line closed: LH1 keeps the "
             "line, free enemy %s)" % (uid, what + (" (plan task)" if name.startswith("Plan:") else ""), fe))   # ADV3
    now, last = ctx["now"], m["said"].get(uid)
    if last is None or now - last >= LH1B_LOG_S:
        m["said"][uid] = now
        tac.log("LH1b: %s directive %s refused (line closed, free enemy %s)" % (
            uid, what + (" (PT1)" if name.startswith("Plan:") else ""), fe))
