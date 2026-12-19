"""twai_cmdhelp.py - CMD5a: loan book and lender rules (Plan_CMD5.md sections 1 to 5, owner delegated 24.11.).

Help writers (SU1, H4, MC1, PR2, CS1, CMD4) ask the commander before they take a unit. CMD5a writes no orders.

Book (CMD1 extension point update(tac, st, board), twai_command.EXTENSIONS, runs only under CMD1_ON):
  built each tick from the writers' own stores, in this order (a helper in two stores keeps the first):
  SU1 tac.su1.jobs {helper: {spot, foe, t0}}, H4 tac._h4["jobs"] {loser: {rel, foe, t0, cav}},
  MC1 tac._mc1["cov"] {rider: {cov, e, t0}}, PR2 tac._pr2["job"] {uid: {t, w, t0}}.
  board["loans"] = tac._cmd5["loans"] = {helper: {unit, from, task, to, threat, src, since, until, end, v}}
  (twai_command.held_by shows "CMD5" for a uid in tac._cmd5["loans"]). since = the writer's job start, until = since
  plus CMD5_CAP_FOOT_S (foot) or CMD5_CAP_CAV_S (riders, H4 R2_CAV_JOB_S). v = stake x min(fit, 2) / max(h, 3).
  Ends: the threat routs, dies or is out of sight; the request unit routs or dies or is CMD5_LOST_S out of contact
  (SU1, H4, PR2); the helper routs, dies or wavers (H1 level SU1_ABORT_LEVEL); a non help writer owns it on the board
  (exit, Claude, PT1, GE1 to GE3, guard box, evades, ESC1, CH1: the log names the taker); the writer drops the job; the
  cap (only the protection ends, the job runs on). Then the unit rests CMD5_REST_S, unless a request is urgent
  (SU1 t_left or CMD3 harm_s at most CMD5_URGENT_S). An ended job stays out of the book until its writer drops it.
Gate (read live, the writers' stores change inside the tick):
  lent(tac, uid, writer): uid is the helper of a live loan of another writer (CMD4, MC1, PR2 hooks).
  refuse(tac, st, u, writer): lent, a protected cover (live MC1 cover, kept CMD5_COVER_KEEP_S after MC1 ends while a
  free enemy rider is within CMD5_COVER_M of its rider), a threatened missile rider (free enemy rider within
  CMD5_COVER_M and no own shock or melee rider within CMD5_ESCORT_M at any tick of the last CMD5_ESCORT_S), a core
  (CMD4 core and members while screen, charge or fall; BF1 binder and flankers; a PU2 chase; riders while the CMD2
  goal is "pursue" for SU1 and H4), or resting (SU1, H4, CS1 hooks). One "CMD5:" line per (writer, unit) per
  CMD5_REFUSE_GAP_S.
Unanswered request (CMD3 board["msgs"]): open CMD5_IDLE_S with an offer eta under CMD5_IDLE_ETA_S: the log names the
  best lender by c = eta + cost - 10 x (min(fit, 2) - 1), fit >= CMD5_FIT_MIN (cost 0, reserve 15 s, CMD4 hold 10 s,
  PT1 spare; never the general, line 1 with an enemy within 60 m in front, pikes, the reserve at its minimum,
  elephants, chariots). One line per request per CMD5_LOG_GAP_S.
Switch CMD5A_ON False: refuse and lent False, no board key, tac._cmd5 removed. Never raises ("CMD5 error" once).
"""
import math
import sys
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_reliefhold as RH   # H4c: Claude's attack on the relief's enemy is no take of an H4 loan (RH.H4C_ON)

CMD5A_ON = True
CMD5_GATEC_ON = True        # fix 17.12. (game test 20261217_134551): no loan of a rider against a target SN5a gate C blocks
CMD5_FIT_MIN = 0.8          # SU1_GANG_MIN (owner 7a: one unit score)
CMD5_CAP_FOOT_S = 60        # guessed: loan protection of a foot helper
CMD5_CAP_CAV_S = 45         # H4 R2_CAV_JOB_S
CMD5_REST_S = 10            # rest after a loan ends
CMD5_URGENT_S = 10          # Plan_CMD 5 "small and urgent": a request with harm at most this may take a resting unit
CMD5_LOST_S = 10            # the request unit out of contact this long ends the loan
CMD5_COVER_KEEP_S = 10      # MC1_FREE_S
CMD5_COVER_M = 150.0        # CMD3_COVER_M
CMD5_ESCORT_M = 60.0        # CMD3_COVER_ESCORT_M
CMD5_ESCORT_S = 10          # escort look back
CMD5_ABORT_LEVEL = 4        # SU1_ABORT_LEVEL (H1 wavering)
CMD5_RESERVE_COST_S = 15.0  # SU1_RESERVE_S
CMD5_HOLD_COST_S = 10.0     # a rider of a CMD4 group in state hold
CMD5_FRONT_M = 60.0         # SU1_FRONT_FREE_M: line 1 with an enemy this close in front is no lender
CMD5_FRONT_DEG = 60.0       # SU1_FRONT_DEG
CMD5_MATE_M = 35.0          # SU1_MATE_M
CMD5_HARM_S = 30.0          # unknown harm with two enemies in contact
CMD5_STAKE = 1.5            # line 1 or the CMD2 main sector
CMD5_IDLE_S = 10            # CMD3_IDLE_S
CMD5_IDLE_ETA_S = 20        # CMD3_IDLE_ETA_S
CMD5_LOG_GAP_S = 30
CMD5_REFUSE_GAP_S = 10

SOURCES = ("SU1", "H4", "MC1", "PR2")
CONTACT_SRC = ("SU1", "H4", "PR2")          # loans whose request unit must stay in contact
POOL_GOAL = ("SU1", "H4")                   # writers that lend riders: none while the goal is "pursue"
TAKERS = ("WF1", "RW1", "GU1", "R2", "DG1", "Claude", "PT1", "GE1", "GE2", "GE3", "guard", "escape", "SV1", "SV2",
          "ESC1", "CH1", "NR1")
RIDER_ROLES = ("shock_cav", "melee_cav", "missile_cav", "chariot")
ESCORT_ROLES = ("shock_cav", "melee_cav")
NO_LEND_ROLES = ("elephant", "chariot")
INF = float("inf")


from twai_unitq import mod_or_none as _mod


from twai_unitq import xz_float as _p


from twai_unitq import dist_xz as _d


from twai_unitq import alive as _alive


from twai_unitq import role as _role


def _rider(tac, u):
    return u.get("kind") == "cav" or _role(tac, u) in RIDER_ROLES


def _level(tac, uid):
    try:
        return tac.h1.level(uid)
    except Exception:  # noqa: BLE001
        return None


from twai_unitq import contact_m as _contact   # P2b T07 M1
from twai_unitq import err_mem as _err_mem   # P2b B err


def _mem(tac, now):
    m = tac.__dict__.get("_cmd5")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # new battle: time went backwards
        m = tac.__dict__["_cmd5"] = {"tick": None, "loans": {}, "rest": {}, "ended": {}, "said": {}, "esc": {},
                                     "keep": {}, "touch": {}, "err": False}
    return m


def _err(tac, m, e):
    _err_mem(tac, m, "CMD5 error: %s: %s", e)


def _say(tac, m, key, gap, now, text):
    if now - m["said"].get(key, -INF) >= gap:
        m["said"][key] = now
        tac.log("CMD5: " + text)


def _now(tac, st=None):
    t = (st or {}).get("tick") if isinstance(st, dict) else None
    if t is None:
        t = (tac.__dict__.get("_cmd5") or {}).get("tick")
    return t if t is not None else 0


# ---------------------------------------------------------------- stores
def _jobs(tac):
    """[(helper, src, to, threat, t0)] of the writers' live stores, SOURCES order."""
    out = []
    su = tac.__dict__.get("su1")
    for hid, j in sorted((getattr(su, "jobs", None) or {}).items()):
        out.append((hid, "SU1", j.get("spot"), j.get("foe"), j.get("t0")))
    for loser, j in sorted(((tac.__dict__.get("_h4") or {}).get("jobs") or {}).items()):
        out.append((j.get("rel"), "H4", loser, j.get("foe"), j.get("t0")))
    for rid, r in sorted(((tac.__dict__.get("_mc1") or {}).get("cov") or {}).items()):
        out.append((r.get("cov"), "MC1", rid, r.get("e"), r.get("t0")))
    for uid, j in sorted(((tac.__dict__.get("_pr2") or {}).get("job") or {}).items()):
        out.append((uid, "PR2", j.get("w"), j.get("t"), j.get("t0")))
    return out


def _live(tac, m):
    """{helper: (src, to, threat, t0)}: live jobs not ended by CMD5 (first store wins)."""
    out = {}
    for hid, src, to, thr, t0 in _jobs(tac):
        if hid is not None and hid not in out and (hid, src, t0) not in m["ended"]:
            out[hid] = (src, to, thr, t0)
    return out


def _free_riders(tac, st):
    us = [u for u in VI.units(tac, st) if u.get("kind") != "ship"]
    own = [u for u in us if u.get("side") == "A" and _alive(u)]
    c = _contact()
    return [e for e in us if e.get("side") != "A" and _alive(e) and _rider(tac, e)
            and not any(_d(e, o) <= c for o in own)]


def _threatened(tac, st, m, u, now, free=None):
    """A missile rider with a free enemy rider within CMD5_COVER_M and no escort in the last CMD5_ESCORT_S."""
    if _role(tac, u) != "missile_cav":
        return False
    free = _free_riders(tac, st) if free is None else free
    if not any(_d(u, e) <= CMD5_COVER_M for e in free):
        return False
    if any(_escort(tac, u, o) for o in (st or {}).get("units") or ()):
        return False
    return now - m["esc"].get(u["id"], -INF) > CMD5_ESCORT_S


def _escort(tac, u, o):
    return (o.get("side") == "A" and o["id"] != u["id"] and _alive(o) and _role(tac, o) in ESCORT_ROLES
            and _d(u, o) <= CMD5_ESCORT_M)


def _core(tac, uid, writer, now):
    """Why uid is a core (CMD4 group, BF1 binder or flanker, PU2 chase), or None."""
    C4 = _mod("twai_cmdcav")
    m4 = tac.__dict__.get("_cmd4")
    if writer != "CMD4" and C4 is not None and getattr(C4, "CMD4_ON", False) and m4 and C4._fresh(m4, now) \
            and m4.get("state") in ("screen", "charge", "fall") and (uid in (m4.get("ids") or ()) or uid == m4.get("core")):
        return "CMD4 group %s" % m4["state"]
    BF = _mod("twai_bindfirst")
    if BF is not None and getattr(BF, "BF1_ON", False):
        for c in ((tac.__dict__.get("_bf1") or {}).get("cases") or {}).values():
            if uid == c.get("b") or uid in (c.get("f") or ()):
                return "BF1 core on %s" % c.get("e")
        for t in (getattr(tac, "board", None) or {}).get("tasks") or ():
            if t.get("state") != "done" and (uid == t.get("binder") or uid in (t.get("flankers") or ())):
                return "%s core on %s" % (t.get("by"), t.get("enemy"))
    PU = _mod("twai_pursuit2")
    if writer != "CMD4" and PU is not None and getattr(PU, "PU2_ON", False):
        e = ((tac.__dict__.get("_pu2") or {}).get("job") or {}).get(uid)
        if e:
            return "PU2 chase of %s" % e
    return None


def _urgent(tac, now):
    su = tac.__dict__.get("su1")
    if su is not None and getattr(su, "tick", None) == now and any(
            t is not None and t <= CMD5_URGENT_S for t in (getattr(su, "tleft", None) or {}).values()):
        return True
    reqs = (((getattr(tac, "board", None) or {}).get("msgs") or {}).get("requests")) or ()
    return any(not r.get("answered") and r.get("harm_s") is not None and r["harm_s"] <= CMD5_URGENT_S for r in reqs)


def _why(tac, st, u, writer, m, now):
    """Why writer may not take own unit u (the gate), or None."""
    uid = u["id"]
    live = _live(tac, m)
    if uid in live and live[uid][0] != writer and not (writer == "H4" and live[uid][0] == "PR2" and not live[uid][1]):
        # fix 24.11. (orchestrator for the owner): a PR2 side job serves no request, H4 relief of a losing unit wins
        src, to, thr, _t0 = live[uid]
        return "on loan %s to %s against %s" % (src, to or "a side", thr) if src != "MC1" else "cover MC1 of %s" % to
    k = m["keep"].get(uid)
    if k and writer != "MC1" and now - k[1] <= CMD5_COVER_KEEP_S:
        by = {x["id"]: x for x in (st or {}).get("units") or ()}
        r = by.get(k[0])
        if _alive(r) and any(_d(r, e) <= CMD5_COVER_M for e in _free_riders(tac, st)):
            return "cover MC1 of %s kept" % k[0]
    if _threatened(tac, st, m, u, now):
        return "missile rider without cover"
    open_ = _mod("twai_reply").leaves_open(tac, st, u, now) if writer != "MC1" else None   # REPLY1b: the place it leaves
    if open_:
        return open_
    core = _core(tac, uid, writer, now)
    if core:
        return core
    goal = (((getattr(tac, "board", None) or {}).get("goal") or {}).get("army"))
    if writer in POOL_GOAL and goal == "pursue" and _rider(tac, u):
        return "goal pursue, CMD4 has the riders"
    if m["rest"].get(uid, -INF) > now and not _urgent(tac, now) \
            and not __import__("twai_cmdassign").rr_pass(tac, uid, writer):   # CMD5b: a re-routed helper passes
        return "rests until %d" % m["rest"][uid]
    return None


def lent(tac, uid, writer):
    """Hook (CMD4, MC1, PR2): True when uid is the helper of a live loan of another writer."""
    if not CMD5A_ON:
        return False
    m = tac.__dict__.get("_cmd5")
    if not m:
        return False
    try:
        rec = _live(tac, m).get(uid)
        if rec is None or rec[0] == writer:
            return False
        _say(tac, m, ("ref", writer, uid), CMD5_REFUSE_GAP_S, _now(tac),
             "%s may not take %s (on loan %s to %s)" % (writer, uid, rec[0], rec[1] or "a side"))
        return True
    except Exception as e:  # noqa: BLE001
        _err(tac, m, e)
        return False


def gatec(tac, st, u, e):
    """Fix 17.12.: why SN5a's gate C (twai_cavdefence.gate_why) blocks rider u against enemy e, or None. SU1's helper pool
    and best_offer skip such a rider, SU1 ends a job it runs on one: one owner for the rider (A1.13 was lent at 13:49:34
    and the gate turned the attack into a lurk every tick, ARB0b 4 to 5 orders in 10 s, CMD4 shut out for 45 s)."""
    if not CMD5_GATEC_ON:
        return None
    try:
        why = (_mod("twai_cavdefence") or sys.modules["twai_cavdefence"]).gate_why(tac, st, u, e)
        m = tac.__dict__.get("_cmd5")
        if why and m:
            _say(tac, m, ("gatec", u["id"], e["id"]), CMD5_LOG_GAP_S, _now(tac, st),
                 "%s is no helper against %s (SN5a gate C: %s)" % (u["id"], e["id"], why))
        return why
    except Exception:  # noqa: BLE001
        return None


def refuse(tac, st, u, writer):
    """Hook (SU1 pool, H4 free units, CS1 hunters): True when writer may not take own unit u."""
    if not CMD5A_ON:
        return False
    m = tac.__dict__.get("_cmd5")
    if not m:
        return False
    try:
        now = _now(tac, st)
        why = _why(tac, st, u, writer, m, now)
        if why:
            _say(tac, m, ("ref", writer, u["id"]), CMD5_REFUSE_GAP_S, now, "%s may not take %s (%s)" % (
                writer, u["id"], why))
        return bool(why)
    except Exception as e:  # noqa: BLE001
        _err(tac, m, e)
        return False


# ---------------------------------------------------------------- book
def _members(board):
    out = {}
    for f, F in ((board or {}).get("formations") or {}).items():
        for uid, e in (F.get("units") or {}).items():
            out.setdefault(uid, (f, e))
    return out


def _fit(tac, st, v, e):
    """SU1 gang formula: helper plus own mates within CMD5_MATE_M of e, times the flank factor."""
    GP = _mod("twai_gangpower")
    own = [x for x in (st or {}).get("units") or () if x.get("side") == "A" and _alive(x)]
    team = [v] + [x for x in own if x["id"] != v["id"] and _d(x, e) <= CMD5_MATE_M]
    if GP is None:
        return sum(max(1, x["men"]) for x in team) / float(max(1, e.get("men") or 0))
    s = sum(GP.ratio(tac, x, e) for x in team)
    try:
        return s * GP.flank_u(tac, team, [e])
    except Exception:  # noqa: BLE001
        return s


def _harm(tac, board, to, by):
    su = tac.__dict__.get("su1")
    tl = (getattr(su, "tleft", None) or {}).get(to)
    if tl is not None:
        return tl
    for r in (((board or {}).get("msgs") or {}).get("requests")) or ():
        if r.get("unit") == to:
            return r["harm_s"] if r.get("harm_s") is not None else CMD5_HARM_S
    return CMD5_HARM_S


def _value(tac, st, board, mem, v, to, thr, by):
    if not _alive(v) or not _alive(by.get(thr)):
        return None
    try:
        fit = _fit(tac, st, v, by[thr])
    except Exception:  # noqa: BLE001
        return None
    f, e = mem.get(to, (None, {}))
    main = ((board or {}).get("goal") or {}).get("main")
    stake = CMD5_STAKE if f == "line1" or (main and (e or {}).get("sector") == main) else 1.0
    return round(stake * min(fit, 2.0) / max(_harm(tac, board, to, by), 3.0), 3)


def _in_contact(u, by):
    c = _contact()
    return any(x.get("side") != "A" and _alive(x) and _d(u, x) <= c for x in by.values())


def _end_why(tac, m, rec, by, mem, now):
    v, thr, to = by.get(rec["unit"]), rec["threat"], rec["to"]
    if thr is not None:
        e = by.get(thr)
        if e is None:
            return "%s out of sight" % thr
        if (e.get("men") or 0) <= 0:
            return "%s destroyed" % thr
        if e.get("routing"):
            return "%s routs" % thr
    if to is not None:
        t = by.get(to)
        if t is None or (t.get("men") or 0) <= 0:
            return "%s is gone" % to
        if t.get("routing"):
            return "%s routs" % to
        if rec["src"] in CONTACT_SRC:
            if _in_contact(t, by):
                m["touch"][to] = now
            elif now - m["touch"].get(to, rec["since"]) >= CMD5_LOST_S:
                return "%s out of contact %d s" % (to, CMD5_LOST_S)
    if v is None or (v.get("men") or 0) <= 0 or v.get("routing"):
        return "the helper is gone or routs"
    if (_level(tac, rec["unit"]) or 0) >= CMD5_ABORT_LEVEL:
        return "the helper wavers"
    ent = mem.get(rec["unit"], (None, {}))[1] or {}
    owner = ent.get("owner")
    if owner in TAKERS and not RH.same_take(tac, rec, ent, by):   # H4c: Claude's attack on the relief's enemy: no take
        return "taken by %s" % owner
    if now >= rec["until"]:
        return "cap %d s (the job runs on unprotected)" % (rec["until"] - rec["since"])
    return None


def _end(tac, m, rec, why, now):
    m["ended"][(rec["unit"], rec["src"], rec["since"])] = now
    m["rest"][rec["unit"]] = now + CMD5_REST_S
    rec["end"] = now
    tac.log("CMD5: loan %s (%s to %s against %s) ends: %s; rests %d s" % (
        rec["unit"], rec["src"], rec["to"] or "a side", rec["threat"], why, CMD5_REST_S))


def _escorts(tac, st, m, now):
    us = (st or {}).get("units") or ()
    for u in us:
        if u.get("side") == "A" and _alive(u) and _role(tac, u) == "missile_cav" and any(_escort(tac, u, o) for o in us):
            m["esc"][u["id"]] = now


def _covers(tac, m, now):
    live = {r.get("cov"): rid for rid, r in ((tac.__dict__.get("_mc1") or {}).get("cov") or {}).items()}
    for cid, rid in live.items():
        m["keep"][cid] = (rid, now)
    for cid in [c for c, k in m["keep"].items() if c not in live and now - k[1] > CMD5_COVER_KEEP_S]:
        m["keep"].pop(cid, None)


def _book(tac, st, board, m, now):
    by = {u["id"]: u for u in (st or {}).get("units") or ()}
    mem = _members(board)
    tasks = ((board or {}).get("goal") or {}).get("formations") or {}
    keys = {(h, s, t0) for h, s, _to, _th, t0 in _jobs(tac)}
    m["ended"] = {k: t for k, t in m["ended"].items() if k in keys}
    old, new = m["loans"], {}
    for hid, (src, to, thr, t0) in sorted(_live(tac, m).items()):
        rec = old.get(hid)
        if rec is None or (rec["src"], rec["since"]) != (src, t0):
            if rec is not None:
                _end(tac, m, rec, "%s dropped the job" % rec["src"], now)
            v = by.get(hid)
            f = mem.get(hid, (None, None))[0]
            cav = v is not None and _rider(tac, v)
            since = t0 if t0 is not None else now
            rec = {"unit": hid, "from": f, "task": tasks.get(f), "to": to, "threat": thr, "src": src,
                   "since": since, "until": since + (CMD5_CAP_CAV_S if cav else CMD5_CAP_FOOT_S), "end": None,
                   "v": _value(tac, st, board, mem, v, to, thr, by)}
            if to is not None:
                m["touch"].setdefault(to, now)
            tac.log("CMD5: loan %s (%s, task %s) %s to %s against %s, until %d" % (
                hid, f, rec["task"], src, to or "a side", thr, rec["until"]))
        rec["to"], rec["threat"] = to, thr
        why = _end_why(tac, m, rec, by, mem, now)
        if why:
            _end(tac, m, rec, why, now)
            continue
        new[hid] = rec
    for hid, rec in old.items():
        if hid not in new and rec.get("end") is None and (hid, rec["src"], rec["since"]) not in m["ended"]:
            _end(tac, m, rec, "%s dropped the job" % rec["src"], now)
    m["loans"] = new
    m["touch"] = {k: t for k, t in m["touch"].items() if any(r["to"] == k for r in new.values())}
    m["rest"] = {k: t for k, t in m["rest"].items() if t > now}
    board["loans"] = new


# ---------------------------------------------------------------- unanswered requests
def _front_busy(tac, st, u):
    FFL = _mod("twai_faceflank")
    for e in VI.units(tac, st):
        if e.get("side") != "A" and _alive(e) and _d(u, e) <= CMD5_FRONT_M:
            if FFL is None or u.get("bearing") is None:
                return True
            if FFL.off(u.get("bearing"), FFL.bearing(_p(u), _p(e))) < CMD5_FRONT_DEG:
                return True
    return False


def lendable(tac, st, u, board, m, now):
    """Why CMD5 would not lend u (lender rules 2.2 plus the gate), or None."""
    uid = u["id"]
    if tac.is_general(u):
        return "the general"
    if _role(tac, u) in NO_LEND_ROLES:
        return "elephant or chariot"
    FL = _mod("twai_flankrule")
    if FL is not None and FL.no_round(tac, u):
        return "pike, phalanx or hoplite"
    mem = _members(board)
    f = mem.get(uid, (None, None))[0]
    if f == "line1" and _front_busy(tac, st, u):
        return "line 1 with an enemy in front"
    if f == "reserve":
        RS = _mod("twai_reserve")
        level = getattr(getattr(tac, "verdict", None), "level", "even")
        keep = max(0, int((getattr(tac, "plan", None) or {}).get("min_reserve", 1) or 0))
        free = [x for x, (g, e) in mem.items() if g == "reserve" and not (e or {}).get("contact") and x not in m["loans"]]
        if level not in getattr(RS, "ALL_IN_LEVELS", ()) and len(free) <= keep:
            return "reserve at its minimum"
    return _why(tac, st, u, "CMD5", m, now)


def _cost(tac, st, u, board):
    f = _members(board).get(u["id"], (None, None))[0]
    c = CMD5_RESERVE_COST_S if f == "reserve" else 0.0
    m4 = tac.__dict__.get("_cmd4") or {}
    if f == "cavalry" and m4.get("state") == "hold" and u["id"] in (m4.get("ids") or ()):
        c += CMD5_HOLD_COST_S
    PTX = _mod("twai_plantask")
    try:
        c += PTX.spare_cost(tac, st, u["id"]) if PTX is not None else 0.0
    except Exception:  # noqa: BLE001
        pass
    return c


def best_offer(tac, st, board, m, r, now):
    """(c, uid, eta, fit) of the best lender for request r, or None."""
    by = {u["id"]: u for u in (st or {}).get("units") or ()}
    foes = [by[e] for e in r.get("enemies") or () if _alive(by.get(e))]
    if not foes:
        return None
    e = max(foes, key=lambda x: (x["men"], x["id"]))
    best = None
    for o in ((board or {}).get("msgs") or {}).get("offers") or ():
        u, eta = by.get(o["unit"]), (o.get("eta_s") or {}).get(r["unit"])
        if not _alive(u) or eta is None or eta >= CMD5_IDLE_ETA_S or lendable(tac, st, u, board, m, now):
            continue
        if _rider(tac, u) and gatec(tac, st, u, e):   # fix 17.12.: gate C would turn its attack into a lurk
            continue
        fit = _fit(tac, st, u, e)
        if fit < CMD5_FIT_MIN:
            continue
        c = eta + _cost(tac, st, u, board) - 10.0 * (min(fit, 2.0) - 1.0)
        if best is None or (c, u["id"]) < (best[0], best[1]):
            best = (c, u["id"], eta, fit)
    return best


def _unanswered(tac, st, board, m, now):
    for r in ((board or {}).get("msgs") or {}).get("requests") or ():
        if r.get("answered") or (r.get("age") or 0) < CMD5_IDLE_S:
            continue
        b = best_offer(tac, st, board, m, r, now)
        if b is not None:
            _say(tac, m, ("req", r["unit"]), CMD5_LOG_GAP_S, now,
                 "request %s unanswered %d s, best offer %s (c %.0f s, eta %.0f s, fit %.2f)" % (
                     r["unit"], r.get("age") or 0, b[1], b[0], b[2], b[3]))


def update(tac, st, board):
    """twai_command.update extension: the loan book, ends, the unanswered log. Never raises."""
    if not CMD5A_ON:
        tac.__dict__.pop("_cmd5", None)
        return None
    m = None
    try:
        now = st.get("tick") or 0
        m = _mem(tac, now)
        m["tick"] = now
        _escorts(tac, st, m, now)
        _covers(tac, m, now)
        _book(tac, st, board, m, now)
        _unanswered(tac, st, board, m, now)
        return m["loans"]
    except Exception as e:  # noqa: BLE001
        _err(tac, m, e)
        return None
