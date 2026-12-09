"""twai_linebook.py - CMD6d (fix 06.12.2026, game test 20261206_000910 battle 1): the line 1 leader's book binds.

Why: 00:18:24 to 00:18:50 five rules changed the target of the block flank A1.6: BA2 (slot target E1.5, later the
rider E1.1), BA2c, PR1 (by distance E1.7 and E1.5 in turn every 1 to 3 s), a WS1b brace on E1.1 at 56 m and LH1
(E1.7 -> E1.5). A1.6 walked about 33 m off its slot and fought E1.5 and E1.7 alone, 54 to 64 m from A1.2.
CMD6b (twai_cmdlead) claims one target owner per line 1 unit, but its commit booked whatever live foot target the
last line writer group ("Line 1 ...", "Pair ...") named, so the book followed the writers ("CMD6b: A1.6 book E1.7 ->
E1.5 (Line 1 LH1 A1.6)"). The writers that bypass it: PR1's pairing (writes tac.assign by distance), BA2 in the PKW1
wall pass, LH1's lane pick, and BA2c, which lets a pair that walks off pass while WS1b holds a brace latch
(twai_blocktarget._no_walk). CMD8a (twai_cmdroute) never holds the book against the leader's own writers.

Rule (switch CMD6D_ON, hook in twai_cmdlead._commit, attack branch, after every group writer of the tick): a line
writer's attack on another live foot enemy than the booked one is a request to the leader. The leader keeps the book
(the unit's group attacks the booked enemy again, tac.assign keeps the booked target and its time) unless:
  1. the unit touches the booked enemy (CONTACT): the book stays (its melee);
  2. the unit touches the new enemy: the new enemy (a melee is never refused);
  3. the booked enemy is dead, routing, mounted, blocked (tac.blocked) or LH1's dropped bait: the new enemy;
  4. the booked enemy fails and the new one passes: it would walk the block member off the block's front (BA2c,
     twai_blocktarget.walks_off) or lies beside the unit's lane (LH1 lane, twai_lineintact.allowed; the booked enemy
     gets LH1's kept-target tolerance): the new enemy;
  5. both pass and the new enemy is more than PR1_SWITCH_M (15 m) nearer: the new enemy (the owner's PR1 switch
     rule of 21.11.);
  6. the booked enemy is more than CMD6D_FAR_M farther than the new one: the new enemy (no long walk for a book);
  7. keeping the book would cross the pair of another line 1 unit (PR1's crossing test, twai_pairfront._crosses):
     the new enemy (paths never cross after 100 m, owner 22.11.).
Not covered (named in the Nachtrag): attacks on riders (CMD6b books foot only; A2b, the brace against riders wins),
the WS1b freeze in twai_general2.Commander.tick (order level, after the tactician), groups of other writers (CMD6b
rule 1). Logs "CMD6d: A1.6 keeps E1.5 (book), Pair A1.6 wanted E1.7 (it would walk ...)" and "CMD6d: A1.6 book E1.5
-> E1.7 (E1.5 31 m beside its lane)", once per key per CMD6D_SAY_S. State tac._cmd6d. Never raises (an error gives
the old CMD6b commit). No import of twai_tactics.
"""
import sys

CMD6D_ON = True            # fix 06.12. (owner decision): new switches on; False = CMD6b books the last writer as before
CMD6D_SAY_S = 30           # one log line per key per this many seconds (CMD6B_SAY_S)
CMD6D_FAR_M = 40.0         # guessed: a booked enemy this much farther than the writer's one is not kept (game case 19
#                            to 27 m; 20 seeds of test_twai_tactics: 30 m and 40 m alike, 60 m costs own units)
NAME = "Line 1 CMD6b %s"   # a unit split out of a group of several takes CMD6b's own group name
INF = float("inf")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _lk():
    return _mod("twai_linekeep")


def _mem(tac, now):
    m = tac.__dict__.get("_cmd6d")
    if not isinstance(m, dict) or (m.get("tick") is not None and now < m["tick"]):
        m = tac.__dict__["_cmd6d"] = {"tick": None, "said": {}, "kept": 0, "err": False}
    m["tick"] = now
    return m


def _say(tac, m, key, now, text):
    if now - m["said"].get(key, -INF) >= CMD6D_SAY_S:
        m["said"][key] = now
        tac.log("CMD6d: " + text)


def _live(tac, e):
    return (e is not None and e.get("side") == "E" and (e.get("men") or 0) > 0 and not e.get("routing")
            and not _lk().mounted(tac, e))


def _ctx(tac):
    """The LH1 lane frame: anchor, lateral axis, PR1 slot places (no drops: the book checks them itself)."""
    LK = _lk()
    _fwd, lat = LK.axes(tac)
    return {"a": tuple(getattr(tac, "anchor", None) or (0.0, 0.0)), "lat": lat, "drop": {}, "away": {},
            "place": (tac.__dict__.get("_pr1") or {}).get("place") or {}}


def fails(tac, st, u, e, kept=False, ctx=None):
    """Why u should not attack the foot enemy e ("" when it may): BA2c walk off for block members, else the LH1 lane
    (kept: LH1's tolerance for the kept target). Touching e is never a failure."""
    LK = _lk()
    if LK.d_(LK.p_(u), LK.p_(e)) <= LK.T().CONTACT:
        return ""
    why = _mod("twai_blocktarget").walks_off(tac, st, u["id"], e)
    if why:
        return "it would walk %s" % why
    return _mod("twai_lineintact").allowed(tac, ctx or _ctx(tac), u, e, kept) or ""


def _premise(tac, uid, r, row, now):
    """Rule 3: why the booked enemy r no longer holds the book, else ""."""
    if not _live(tac, r):
        return "%s gone" % row["target"]
    if callable(getattr(tac, "blocked", None)) and tac.blocked(uid, row["target"], now):
        return "%s blocked" % row["target"]
    drop = ((tac.__dict__.get("_lh1") or {}).get("drop") or {}).get(uid)
    if drop and drop[0] == row["target"]:
        return "%s dropped as bait" % row["target"]
    return ""


def _retarget(groups, g, uid, rid):
    """The unit's attack goes back to the booked enemy rid (a group of several: the unit alone, CMD6b's name)."""
    if list(g.get("units") or []) == [uid]:
        g["target"] = rid
        return
    LK = _lk()
    at = next((i for i, x in enumerate(groups) if x is g), len(groups))
    new = {k: v for k, v in g.items() if k not in ("units", "positions")}
    new.update(name=NAME % uid, units=[], target=rid)
    LK.put(groups, uid, new, at=at + 1)


def _crosses(tac, st, uid, rid, line):
    """Rule 7: True when uid on rid would cross the current pair (tac.assign) of another line 1 unit."""
    PRF, by = _mod("twai_pairfront"), st.get("by_id") or {}
    for o in sorted(line or ()):
        a = tac.assign.get(o) if o != uid else None
        if a and PRF._crosses(tac, by, uid, rid, o, a[0]):
            return True
    return False


def ask(tac, st, groups, g, u, row, t, now, line=()):
    """Hook twai_cmdlead._commit (attack branch, t the writer's live foot target, row the book row or None, line the
    line 1 ids): the enemy the line 1 leader keeps for u. Keeping the book rewrites the group's target and
    tac.assign. Off, no row, the same target or an error: t. Never raises."""
    if not CMD6D_ON or not row or t is None or row.get("target") == t["id"]:
        return t
    try:
        m = _mem(tac, now)
        LK = _lk()
        uid = u["id"]
        r = (st.get("by_id") or {}).get(row["target"])
        c = LK.T().CONTACT
        if r is not None and LK.d_(LK.p_(u), LK.p_(r)) <= c and _live(tac, r):
            why_t = "its melee"                                                 # rule 1
        elif LK.d_(LK.p_(u), LK.p_(t)) <= c or _premise(tac, uid, r, row, now):
            return t                                                            # rules 2 and 3
        else:
            ctx = _ctx(tac)
            bad_r, bad_t = fails(tac, st, u, r, True, ctx), fails(tac, st, u, t, False, ctx)
            if bad_r and not bad_t:                                             # rule 4
                _say(tac, m, ("take", uid, row["target"], t["id"]), now, "%s book %s -> %s (%s)" % (
                    uid, row["target"], t["id"], bad_r))
                return t
            near = LK.d_(LK.p_(u), LK.p_(r)) - LK.d_(LK.p_(u), LK.p_(t))
            if not bad_t and near > _mod("twai_pairfront").PR1_SWITCH_M:     # rule 5
                return t
            if near > CMD6D_FAR_M:                                              # rule 6
                return t
            if _crosses(tac, st, uid, r["id"], line):                           # rule 7
                return t
            why_t = bad_t or ("%d m nearer only" % round(near) if near > 0 else "not nearer")
        _retarget(groups, g, uid, r["id"])
        tac.assign[uid] = (r["id"], row.get("since", now))
        m["kept"] += 1
        _say(tac, m, ("keep", uid, r["id"], t["id"]), now, "%s keeps %s (book), %s wanted %s (%s)" % (
            uid, r["id"], g.get("name") or "a line writer", t["id"], why_t))
        return r
    except Exception as e:  # noqa: BLE001
        try:
            m = tac.__dict__.get("_cmd6d")
            if isinstance(m, dict) and not m.get("err"):
                m["err"] = True
                tac.log("CMD6d error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass
        return t
