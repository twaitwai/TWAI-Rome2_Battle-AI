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
LH1f (fix 05.12., owner rule, game test 20261205_130221: LR1 sent A1.8 to relieve the outnumbered pike A1.2, LH1b
refused it, CO1 then held it in its LH1 slot group): a relief is kept. Relief = a "Claude:" or "Plan:" attack on an
enemy in contact (tac.contacts) with another own unit that fights two or more enemies (the engine's "Outnumbered").
Start: the unit is not in melee and its sector is quiet: no free enemy of LH1 (bound, routing, far and artillery
enemies do not count) within LH1F_QUIET_M of the unit or of its slot, and no LH1c return latch. While it runs, the
directive stays (CO1 does not touch directive groups, so no "waits for the line"); line 2 closes the gap as before.
End (ARB7b premise rule): the friend routs, dies or is no longer outnumbered, or a free enemy comes within
LH1F_QUIET_M of its stored slot. Then LH1b refuses as before: the unit walks back (LH1c latch). The same unit and
target start again at the earliest LH1F_AGAIN_S later. Logs "LH1f: A1.8 leaves its slot to relieve A1.2 (...)" and
"LH1f: A1.8 relief of A1.2 ends (...)". State tac._lh1b["relief"], ["rdone"]. Switch LH1F_ON (off: LH1b as before).
H4 and SU1 relief groups are never touched by LH1 (safety, emergency), so they need no change here.
"""
import twai_advtell as ADV  # ADV3: the refusal goes into Claude's next briefing
import twai_linekeep as LK

LH1B_ON = True             # owner 23.11.: the line stays intact, also against Claude's directives and PT1 tasks
LH1B_LOG_S = 20            # refusal log line at most this often per unit
LH1B_STATUS = "suspended (line closed, LH1b)"
CLAUDE = ("Claude:", "Plan:")
LH1F_ON = True             # owner 05.12.: a line 1 unit in a quiet sector may leave its slot for a relief
LH1F_QUIET_M = 100.0       # owner 05.12. ("about 100 m"): no free enemy this close to the unit or its slot
LH1F_AGAIN_S = 20          # guessed: an ended relief of the same unit on the same target starts again at most this often


def _LH():
    return LK._mod("twai_lineintact")


def _mem(tac, now):
    m = tac.__dict__.get("_lh1b")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_lh1b"] = {"tick": None, "said": {}, "ok": {}, "prev_ok": {}}
    m["tick"] = now
    m.setdefault("relief", {})
    m.setdefault("rdone", {})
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
    seen = set()
    for u in sorted(line, key=lambda x: x["id"]):
        g = gof.get(u["id"])
        if g is None or not str(g.get("name") or "").startswith(CLAUDE):
            continue
        if LH1F_ON and _relief(tac, st, foes, ctx, lm, m, u, g, free):   # LH1f: a quiet line unit may relieve
            seen.add(u["id"])
            continue
        res = _check(tac, ctx, lm, m, u, g)
        if res is not None:
            _refuse(tac, st, groups, foes, lm, ctx, m, u, g, res, free)
    for uid in [x for x in m["relief"] if x not in seen]:
        m["relief"].pop(uid)   # LH1f: the relief directive is gone (ended, replaced, unit left the line)


def _contacts(tac, u, foes):
    try:
        return tac.contacts(u, foes)
    except Exception:  # noqa
        return [e for e in foes if LK.d_(LK.p_(u), LK.p_(e)) < LK.T().CONTACT * 1.4]


def _near_free(free, p, skip=()):
    """The nearest free enemy (LH1's list) within LH1F_QUIET_M of point p: (enemy, distance) or None."""
    c = [(LK.d_(p, LK.p_(e)), e["id"], e) for e, _d in free if e["id"] not in skip]
    c = [x for x in c if x[0] <= LH1F_QUIET_M]
    return (min(c)[2], min(c)[0]) if c else None


def _relief(tac, st, foes, ctx, lm, m, u, g, free):
    """LH1f: True when u's Claude/PT1 attack is a relief that may run (its sector is quiet). Never refuses itself."""
    uid, now = u["id"], ctx["now"]
    t = ctx["by"].get(g.get("target") or "") if g.get("task") == "attack" else None
    if t is None or t.get("side") != "E" or (t.get("men") or 0) <= 0 or t.get("routing"):
        return False
    rec = m["relief"].get(uid)
    if rec is not None and rec["target"] == t["id"]:
        why = _ends(tac, foes, ctx, rec, free)
        if why is None:
            return True
        m["relief"].pop(uid)
        m["rdone"][(uid, t["id"])] = now
        tac.log("LH1f: %s relief of %s ends (%s): back to its slot" % (uid, rec["friend"], why))
        return False
    if now - m["rdone"].get((uid, t["id"]), -10 ** 9) < LH1F_AGAIN_S:
        return False
    if uid in (ctx.get("back") or ()) or LK.melee(u, foes):
        return False
    by, side = ctx["by"], u.get("side")
    friends = [f for f in by.values() if f.get("side") == side and f["id"] != uid and (f.get("men") or 0) > 0
               and not f.get("routing")]
    cand = []
    for f in friends:
        c = _contacts(tac, f, foes)
        if len(c) >= 2 and any(e["id"] == t["id"] for e in c):
            cand.append((-len(c), LK.d_(LK.p_(f), LK.p_(t)), f["id"]))
    if not cand:
        return False
    slot = _slot_pt(ctx, lm, u)
    for p in (LK.p_(u), slot):
        if _near_free(free, p) is not None:
            return False
    fid = min(cand)[2]
    m["relief"][uid] = {"target": t["id"], "friend": fid, "slot": slot, "t0": now}
    LK.note(tac, uid, "LH1f: relieves %s (attacks %s, quiet sector)" % (fid, t["id"]))
    tac.log("LH1f: %s leaves its slot to relieve %s (attack %s; no free enemy within %d m, not in melee)" % (
        uid, fid, t["id"], round(LH1F_QUIET_M)))
    return True


def _slot_pt(ctx, lm, u):
    p = _LH()._slot(ctx, u, lm["depth"][u["id"]])["to"]
    return (float(p[0]), float(p[1]))


def _ends(tac, foes, ctx, rec, free):
    """The reason a running relief ends, or None (ARB7b premise rule)."""
    f = ctx["by"].get(rec["friend"])
    if f is None or (f.get("men") or 0) <= 0:
        return "%s is gone" % rec["friend"]
    if f.get("routing"):
        return "%s routs" % rec["friend"]
    if len(_contacts(tac, f, foes)) < 2:
        return "%s no longer outnumbered" % rec["friend"]
    n = _near_free(free, rec["slot"])
    if n is not None:
        return "free enemy %s %d m from its slot" % (n[0]["id"], round(n[1]))
    return None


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
