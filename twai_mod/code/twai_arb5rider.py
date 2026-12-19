"""twai_arb5rider.py - rider job weighing in the job resolver of twai_propose (owner 14.12.2026).

Package: ARB5 fix 14.12. (no own ID).

Why: owner game test 20261214_005304 battle 4: rider A1.10 got 10 orders in 10 s, ARB0 logged 3 owners in 10 s six
times (CS1 hunt, CH1 "cavalry outnumbered: holds", GH2 mass, F5, the hammer role). Today the last module that touches
a group decides: CH1 vetoes the charge it finds (the hammer, an F5 recharge, F3) with its own thresholds and
the KU1 judge (twai_judge) only logs in shadow that it would have charged ("KU1 shadow: CH1 A1.10 -> E1.10 ratio 1.34:
caller no (T 1.50), KU1 go (T 1.30)"). Owner 14.12.: bring the rider families into the resolver so the best order
wins, not the last.
Rules (switch twai_propose.ARB5_RIDER_LIVE_ON; field only, inside ARB5's resolver slot):
1. CH1 offers both sides of its veto (`offer_ch1`, one hook in twai_cavhold._apply after its wait is put, the ratio
   noted in twai_cavhold._wait by `note_ch1`): its wait ("hold", src CH1) and the charge it replaced ("charge", the
   src that wrote it: hammer, F5, F3, MC1 ...; the writer's own group, deep copied, one unit). Only a charge (an
   attack group on an enemy CH1 judged) is offered, never a move ahead, never a CH1 break off (R3 melee safety).
2. Family rule `rule` (twai_propose.register): only a fresh pair of this tick and only while today's final group is
   still CH1's wait (a later writer, ESC1, WR1, GH2 ..., keeps the unit as today). Else the rider records leave the
   list and today's group decides.
3. KU1 decides the hold: twai_caution.weigh (KU1 threshold T_GOAL + KIND_OFF, risk 0 as the KU1 shadow line, both
   hysteresis ways KU1_HYST, CAU1's memory under src "CH1"; no second weighing is built) with CH1's own ratio of
   that clash (max of army and local, the ratio KU1's shadow line uses). Attack: the charge wins and CH1's wait and
   hold record leave the list; caution: the hold wins and the charge record leaves.
4. Commitment: the side that won keeps the unit for twai_commit.hold_for("F") (ARB7b's 10 s) on the same target
   without a new weighing; a charge CH1 had let go before its veto (CH1 go on the same key) counts from that start.
   It ends at once when the pair is missing for a tick (the writer's own stop, a later writer), the target changes
   or the premise breaks (twai_propose._premise: target dead or routing). A charge that won (and is the only
   candidate left) is written back to CH1's memory as its go on that target (`_go`): CH1's own keep rule then runs it (army or local at least
   CH1_KEEP_R) instead of its minimum hold flipping it back every other tick (seen in test_twai_golive1 scene 1).
   Live only (ARB5_MODE "live"): in "shadow" and "off" CH1 offers nothing (shadow equals off, test_twai_arb5 C2).
5. GH2 and CS1 need no own hook: a GH2 mass is the later writer at class task 70 (its own ratio commit, 15 s keep and
   stop) and stays today's winner, a resolver never peels one rider off it (GH2 counts that rider in its ratio). CS1's
   own jobs are exempt from CH1 (twai_cavhold.EXEMPT "CS1 ": the sweep has its own superiority gate), so a CS1 hunt
   and a CH1 hold never meet in one tick: the CS1 hunt is today's final group. CMD4 members are exempt from CH1
   (twai_cavhold._apply) and are not touched.
6. ARB5 fix 15.12. (cavalry leader design step 3, switch twai_propose.ARB5_RIDER_ALL_ON): one rider owner, the BEST job
   wins. F3 (gang), CS1 (hunt), FE1 (hunt), the HS1 rear job and CMD4 (charge) offer their rider group (`offer`, one
   line in each writer); CH1's hold and the charge it replaced stay offers as above. Per rider with a fresh offer
   (`_rule_all`): a final group of a safety writer (ESC1, WR1, SV1, SPV1, F5 and SP2 out rides, GE, CMD4 fall back ...)
   is final, nothing changes; each attack offer is weighed once by KU1 (twai_caution.weigh, risk 0: the risk is in the
   value) and a failed one drops; every offer left gets twai_jobvalue.value (gain x chance - risk, STR1 power); the
   highest value wins (no fixed rank, a tie keeps today's group); a running job is kept hold_for("F") 10 s, then replaced
   only by an offer worth ARB5R_SWITCH_X (1.2) times its value; a rider committed to a rider melee by CS1
   (twai_cs1commit.holds) keeps its CS1 job until the commitment ends; a winner that turns the rider's back to a free
   enemy (a wait, pack or ride point) must pass twai_escape.can_escape or today's group stays. Without a fresh offer of
   the new kind the CH1 pair runs the KU1 rule of 1 to 5 as before. Log "ARB5 rider: <uid> <src> <tid> v <v> (G g P p R r)
   wins over <src> v <v> (why)".
7. ARB5 fix 15.12.b (session 20261215_083702, village battle: 78 decisions, all "CH1 wait v 0.00 wins over VIL1 v 0.00"):
   a. Offers from where the groups are written. CMD2 (twai_cmdgoal) only measures, GRP1 is a check, HC1 marks attack groups
      (it writes none) and a VIL3 go is a VIL1 attack group (twai_vilrider.offer_last offers it): the real cavalry groups
      are the role groups ("Hammer <id>" attack legs), Claude and plan groups, and the formation moves, and they all pass
      CH1. `offer_ch1` therefore also offers the attack group CH1 replaced when the CH1 pair is not made (no fresh ratio:
      CH1's hold time continuation, ticks 2 to 10 of every hold, where nothing was offered before) as a generalized
      offer (`_harvest`, src = the group's owner, ARB5R_HARVEST_ON). On the pair path (CH1 judged a clash this tick) the
      KU1 pair decides as before (rules 1 to 5, test arb5_rider). JOB_SRCS lists the commander writers GRP1, CMD2, HC1,
      VIL3 too (their groups, if any, are jobs).
   b. CH1 is a veto with a value (ARB5R_HOLDVAL_ON, twai_jobvalue.hold_value): the wait's value is the protected power
      plus the risk of the best job it blocks (the same R the job pays: (1 - P) x the rider's power at arrival). So a
      job beats the wait only when G x P - R is above R (a good job); a marginal one does not. Taken literally from the
      owner's text: the wait "carries the risk it avoids". Only CH1's wait is a veto; its break off and BK1 groups are
      safety (today's group decides, they were never jobs).
   c. A running charge is kept (ARB5R_KEEP_ON): a rider whose last final group was an attack on a live, not routing enemy
      and who is within ARB5R_KEEP_M (30 m) of it keeps that charge against a writer of lower value: its group is
      re-offered every tick from `finish` (a one-line hook at the end of twai_propose._resolve), the later writer must
      be worth ARB5R_SWITCH_X times the charge and above 0 to cut it. Safety writers named in ZONE_VETO and the exit
      and emergency classes, a refused spear (the weigh and the pin gate) and a general still win. A writer outside the
      job table (SPG1f, "?") is beaten in the zone like the others.
Logs "ARB5 rider: <unit> <target> ratio r T t goal g -> charge|hold (<srcs>)" (per unit when the side changes, else
at most once per ARB5R_SAY_S). State tac._arb5r. Never raises. No import of twai_tactics.
"""
import copy

ARB5R_SAY_S = 10          # a repeated line per unit at most this often
HOLD_SRC = "CH1"
ARB5R_SWITCH_X = 1.2      # owner 15.12.: after its hold time a running job is replaced only by 1.2 x its value
# final groups of these writers are rider JOBS the owner weighs (a final of any other writer is a safety reflex or
# another job family: today's group decides). CMD4 counts only with an attack group (its screen and fall back stay).
JOB_SRCS = ("CH1", "F3", "CS1", "FE1", "hammer", "HS1", "ADV45", "Claude", "CMD4", "CMD3",
            "GRP1", "CMD2", "HC1", "VIL3")   # 15.12.b: the commander's cavalry writers (see rule 7 a)
# "flank" (CMD4 fix 15.12.): the tactician's idle rider rear job "Flank <uid>" (Tactician.free_group) is a rider job too, only while
# the cavalry job book is on (twai_cavjob.CMD4_JOB_ON): job_src()


def job_src(src):
    """True when a final group of this src is a rider job the owner weighs (JOB_SRCS, and "flank" with the job book on)."""
    if src in JOB_SRCS:
        return True
    try:
        return src == "flank" and bool(_mod("twai_cavjob").CMD4_JOB_ON)
    except Exception:  # noqa: BLE001
        return False
ARB5R_HARVEST_ON = True   # 15.12.b: CH1 offers the attack group it replaced as a generalized offer (rule 7 a)
ARB5R_HOLDVAL_ON = True   # 15.12.b: CH1's wait carries the risk of the job it blocks (rule 7 b)
ARB5R_KEEP_ON = True      # 15.12.b: a running charge within ARB5R_KEEP_M of its target is kept (rule 7 c)
ARB5R_KEEP_M = 30.0       # owner 15.12.: the charge is kept inside this distance to its target
# owner names whose final group in the zone is still final: the escape, the spear and the pike safety rules (the brief:
# the spear gate, SP2, ESC1 and the SCV1 spear-out). Exit and emergency classes (withdraw, general rules) are final too.
ZONE_VETO = ("ESC1", "SP2", "SCV1", "SV1", "SV2", "SW1", "PIKE1", "FA1")
ZONE_CLASSES = ("exit", "emergency", "cycle")   # cycle: F5 charge and out ride, SP2, EL2, E1, H5 (the designed pull out)


def _mod(name):
    from twai_unitq import mod_get
    return mod_get(name)


def on():
    """The switch (twai_propose.ARB5_RIDER_LIVE_ON) and ARB5 live (shadow and off: CH1 as today, no record)."""
    try:
        PRO = _mod("twai_propose")
        return bool(getattr(PRO, "ARB5_RIDER_LIVE_ON", False)) and PRO.ARB5_MODE == "live"
    except Exception:  # noqa: BLE001
        return False


def on_all():
    """The generalized owner (twai_propose.ARB5_RIDER_ALL_ON) on top of on()."""
    try:
        return on() and bool(getattr(_mod("twai_propose"), "ARB5_RIDER_ALL_ON", False))
    except Exception:  # noqa: BLE001
        return False


def _swallow(tac, exc, default=None):
    return _mod("twai_diag").swallow(getattr(tac, "log", None), "ARB5 rider", exc, default)


def _mem(tac, now):
    m = tac.__dict__.get("_arb5r")
    if not isinstance(m, dict) or (now is not None and now < (m.get("t") if m.get("t") is not None else -1)):   # a new battle
        m = tac.__dict__["_arb5r"] = {"t": now, "c": {}, "said": {}, "st": None,
                                      "n": {"charge": 0, "hold": 0, "commit": 0, "offer": 0}}
    if now is not None:
        m["t"] = now
    return m


# ---------------------------------------------------------------- 1. the CH1 offer (hooks in twai_cavhold)

def note_ch1(rec, rs, key, now):
    """twai_cavhold._wait, before the hold state is set: CH1's ratio of the judged clash and the start of a running
    go on the same key (a started charge). Switch off or no ratio: nothing. Never raises."""
    if rs is None or not on():
        return
    try:
        go_t0 = rec.get("t0") if rec.get("st") == "go" and rec.get("key") == key else None
        rec["arb5r"] = (max(float(rs[0] or 0.0), float(rs[1] or 0.0)), go_t0, now)
    except Exception:  # noqa: BLE001
        rec.pop("arb5r", None)


def offer_ch1(tac, st, u, was, new, rec, now):
    """twai_cavhold._apply after CH1 put its group `new` over `was`: when `new` is the wait and `was` a charge on the
    judged enemy, both are native proposals of this tick (records tagged "rdr"); the writer's attack group is also a
    generalized offer (harvest, 15.12.b). Never raises."""
    if not on():
        return
    try:
        uid = u["id"]
        CH = _mod("twai_cavhold")
        if str((new or {}).get("name") or "") != CH.WAIT % uid or (was or {}).get("task") != "attack" \
                or not was.get("target"):
            return
        tid = was["target"]
        t = (st.get("by_id") or {}).get(tid)
        src = _mod("twai_arbiter").group_owner(was)[0] or "other"
        if t is None or src == HOLD_SRC:
            return
        info = rec.get("arb5r")
        if info and info[2] == now:
            _pair(tac, st, u, was, new, rec, now, info, t, src)   # CH1 judged a clash this tick: the KU1 pair as before
        else:
            _harvest(tac, st, uid, was, src, now)   # a hold CH1 continues on its minimum time: the valued offer
    except Exception as e:  # noqa: BLE001
        _swallow(tac, e)


def _pair(tac, st, u, was, new, rec, now, info, t, src):
    """CH1's hold and the charge it replaced as the two records of the KU1 pair (rule 1)."""
    uid, tid, CH = u["id"], was["target"], _mod("twai_cavhold")
    KU, PRO = _mod("twai_judge"), _mod("twai_propose")
    kind = "rider_rider" if CH.rider(tac, t) else KU.kind_of(tac, st, u, t, False)
    hs = _mod("twai_commit").hold_for("F")
    base = {"tid": tid, "ratio": info[0], "kind": kind, "go_t0": info[1]}
    to = new.get("to") or [u["x"], u["z"]]
    h = PRO.propose(tac, uid, "job", ("move", float(to[0]), float(to[1])), HOLD_SRC, level="F",
                    why="cavalry outnumbered", hold_s=hs, effects=("tac.notes",), group=new,
                    label=str(new.get("name")), now=now)
    g = copy.deepcopy(was)
    g["units"] = [uid]
    if g.get("positions"):
        g["positions"] = [p for p in g["positions"] if p.get("unit") == uid]
    a = PRO.propose(tac, uid, "job", ("attack", tid), src, level="F", why="charge CH1 holds", hold_s=hs,
                    group=g, label=str(was.get("name")), now=now)
    if h is None or a is None:
        return
    h["rdr"] = dict(base, side="hold")
    a["rdr"] = dict(base, side="charge")
    m = _mem(tac, now)
    m["st"] = st
    m["n"]["offer"] += 1


def _harvest(tac, st, uid, was, src, now):
    """15.12.b rule 7 a: the attack group CH1 replaced is offered to the resolver as a valued job (kind "hunt") unless its
    writer offered it this tick itself (its record has the mates). Only with the generalized owner on."""
    if not (ARB5R_HARVEST_ON and on_all()):
        return
    reg = (_mod("twai_propose").registry(tac).get(uid) or {}).get("job") or {}
    mine = reg.get(src)
    if mine is not None and mine.get("t") == now and (mine.get("rdr") or {}).get("gen"):
        return
    offer(tac, uid, src, was, "hunt", was["target"], now)


# ---------------------------------------------------------------- 2. to 4. the family rule

def _say(tac, m, uid, side, now, text):
    last = m["said"].get(uid)
    if last is None or last[0] != side or now - last[1] >= ARB5R_SAY_S:
        m["said"][uid] = (side, now)
        _mod("twai_unitq").log(tac, text)


def rule(tac, uid, dim, cands, now):
    """Resolver family rule (twai_propose.register): CH1's hold against the charge it vetoed, by KU1 and the
    commitment. Returns the pruned list; switch off: the rider records leave, nothing else changes. Never raises."""
    if dim != "job":
        return cands
    try:
        rd = [c for c in cands or () if c.get("rdr") is not None]
        if not rd:
            return cands
        base = [c for c in cands if c.get("rdr") is None]
        if not on():
            return base
        if on_all() and any(c.get("t") == now and (c["rdr"] or {}).get("gen") for c in rd):
            return _rule_all(tac, uid, cands, rd, base, now)
        fresh = [c for c in rd if c.get("t") == now]
        hold = next((c for c in fresh if c["rdr"].get("side") == "hold"), None)
        charge = next((c for c in fresh if c["rdr"].get("side") == "charge"), None)
        fin = next((c for c in cands if c.get("kind") == "final"), None)
        m = _mem(tac, now)
        if hold is None or charge is None or fin is None or fin.get("src") != HOLD_SRC:
            m["c"].pop(uid, None)
            return base   # no fresh pair, or a later writer took the unit: today's group decides
        r = charge["rdr"]
        tid, ratio = r["tid"], float(r.get("ratio") or 0.0)
        c = m["c"].get(uid)
        if c is not None and (c.get("tid") != tid or c.get("seen", -10 ** 9) < now - 1):
            c = None   # another target or a gap: no commitment
        if c is None and r.get("go_t0") is not None:
            c = {"side": "charge", "tid": tid, "t0": r["go_t0"]}   # a charge CH1 had let go: started then
        hs = charge.get("hold_s") or _mod("twai_commit").hold_for("F")
        atk, t_, gl = _mod("twai_caution").weigh(tac, uid, {"against": tid, "ratio": ratio, "risk": 0.0,
                                                           "kind": r.get("kind") or "rider_rider",
                                                           "src": HOLD_SRC}, now)
        side = "charge" if atk else "hold"
        why = "KU1"
        if c is not None and now - c["t0"] < hs:
            side, why = c["side"], "commitment %d of %d s" % (now - c["t0"], hs)
            m["n"]["commit"] += 1
        elif c is None or c["side"] != side:
            c = {"side": side, "tid": tid, "t0": now}
        c["seen"] = now
        m["c"][uid] = c
        m["n"][side] += 1
        win = charge if side == "charge" else hold
        _say(tac, m, uid, side, now, "ARB5 rider: %s %s ratio %.2f T %.2f goal %s -> %s (%s %s; %s)" % (
            uid, tid, ratio, t_, gl, side, win.get("src"), win.get("label"), why))
        if side == "charge":
            out = [x for x in base if x is not fin] + [charge]
            if len(out) == 1:   # no other candidate (a claim of task 70 or more, LURE1, ARB5b) may still outrank it
                _go(tac, m, uid, tid, c["t0"])
        else:
            out = base + [hold]
        return out or base
    except Exception as e:  # noqa: BLE001
        return _swallow(tac, e, [c for c in cands or () if c.get("rdr") is None])


# ---------------------------------------------------------------- 6. one owner, the best job wins (ARB5 fix 15.12.)

def begin(tac, st, foes):
    """twai_propose._resolve, first line: this tick's state for the family rule (it gets no st). Never raises."""
    if not on_all():
        return
    try:
        now = st.get("tick")
        m = _mem(tac, now)
        m["st"], m["foes"] = st, foes
        r = m.setdefault("r", {})
        for k in [k for k, v in r.items() if v.get("seen", -10 ** 9) < (now or 0) - 60]:
            r.pop(k, None)
        _zone(tac, st, m, now)
    except Exception as e:  # noqa: BLE001
        _swallow(tac, e)


def _is_rider(tac, u):
    try:
        return bool(_mod("twai_unitq").is_cav(tac, u)) and not tac.is_general(u)
    except Exception:  # noqa: BLE001
        return False


def _zone(tac, st, m, now):
    """15.12.b rule 7 c: the riders that are charging (their last final group was an attack, seen at most the window
    ago) and are within ARB5R_KEEP_M of a live, not routing target: m["zone"][uid] = (src, tid), and the charge's group is
    offered again under its src (the resolver gets it even when its writer is cut off this tick)."""
    m["zone"] = {}
    if not ARB5R_KEEP_ON:
        return
    by = st.get("by_id") or {}
    win = _mod("twai_gamespeed").window(tac, 2)
    for uid, f in list((m.get("fin") or {}).items()):
        u, t = by.get(uid), by.get(f["tid"])
        if now is None or now - f["seen"] > win or u is None or (u.get("men") or 0) <= 0 or u.get("routing") \
                or t is None or (t.get("men") or 0) <= 0 or t.get("routing"):
            continue
        if ((u["x"] - t["x"]) ** 2 + (u["z"] - t["z"]) ** 2) ** 0.5 > ARB5R_KEEP_M:
            continue
        if _mod("twai_vrider").released(tac, uid, f["tid"], now):   # VRIDER: the melee time is over, the designed pull out
            continue
        m["zone"][uid] = (f["src"], f["tid"])
        mine = ((_mod("twai_propose").registry(tac).get(uid) or {}).get("job") or {}).get(f["src"])
        if mine is None or mine.get("t") != now:   # the writer's own offer of this tick stands
            offer(tac, uid, f["src"], f["grp"], "charge", f["tid"], now, f.get("mates") or ())


def finish(tac, st, groups):
    """twai_propose._resolve, last line: the final attack groups of the riders are remembered for the next tick's zone
    (rule 7 c). A rider whose final group is no attack is forgotten. Never raises."""
    try:
        _mod("twai_cavjob").finish(tac, st, groups)   # CMD4 fix 15.12.: tac.assign follows the rear job that won
    except Exception as e:  # noqa: BLE001
        _swallow(tac, e)
    if not (on_all() and ARB5R_KEEP_ON):
        return
    try:
        now = st.get("tick")
        m = _mem(tac, now)
        fin = m.setdefault("fin", {})
        by = st.get("by_id") or {}
        seen = set()
        for g in groups or ():
            for uid in g.get("units") or ():
                if uid in seen:
                    continue
                seen.add(uid)
                u = by.get(uid)
                if u is None or not _is_rider(tac, u):
                    continue
                if g.get("task") == "attack" and g.get("target"):
                    one = copy.deepcopy(g)
                    one["units"] = [uid]
                    if one.get("positions"):
                        one["positions"] = [q for q in one["positions"] if q.get("unit") == uid]
                    fin[uid] = {"src": _mod("twai_arbiter").group_owner(g)[0] or "other", "tid": g["target"],
                                "seen": now, "grp": one, "mates": tuple(x for x in g["units"] if x != uid)}
                else:
                    fin.pop(uid, None)
        for uid in [k for k in fin if k not in seen]:
            fin.pop(uid, None)
    except Exception as e:  # noqa: BLE001
        _swallow(tac, e)


def offer(tac, uid, src, group, kind, tid, now, mates=(), gain=None, risk=None, pack=None):
    """A rider writer offers its group for uid (one unit copy) as a native job record tagged "rdr" gen: kind is how
    ("gang", "hunt", "rear", "charge"), tid the target (None: a move job). gain and risk (CMD4 fix 15.12.): the job
    book's own numbers of a move job (pack, ride), read by twai_jobvalue.value. Switch off: nothing. Never raises."""
    if not on_all() or not isinstance(group, dict) or group.get("task") not in ("attack", "move"):
        return
    try:
        PRO = _mod("twai_propose")
        now = getattr(tac, "tick", None) if now is None else now
        g = copy.deepcopy(group)
        g["units"] = [uid]
        if g.get("positions"):
            g["positions"] = [p for p in g["positions"] if p.get("unit") == uid]
        if tid is not None:
            val = ("attack", tid)
        elif g.get("to"):
            val = ("move", float(g["to"][0]), float(g["to"][1]))
        else:
            return
        rec = PRO.propose(tac, uid, "job", val, src, level="F", why="rider offer " + str(kind),
                          hold_s=_mod("twai_commit").hold_for("F"), group=g, label=str(group.get("name")), now=now)
        if rec is None:
            return
        rec["rdr"] = {"gen": True, "job": "attack" if tid is not None else "wait", "how": kind, "tid": tid,
                      "mates": tuple(x for x in (mates or ()) if x != uid), "gain": gain, "risk": risk, "pack": pack}
        _mem(tac, now)["n"]["offer"] += 1
    except Exception as e:  # noqa: BLE001
        _swallow(tac, e)


def _descr(c, uid):
    """The job (src, job, tid, mates, record) of a native rider record."""
    r = c.get("rdr") or {}
    if r.get("gen"):
        return {"src": c["src"], "job": r["job"], "tid": r.get("tid"), "mates": r.get("mates") or (), "rec": c,
                "gain": r.get("gain"), "risk": r.get("risk"), "pack": r.get("pack")}   # CS1 fix 15.12.: the sweep's pack ratio; CMD4 fix 15.12.: the book's own gain and risk of a move job
    if r.get("side") == "hold":
        return {"src": c["src"], "job": "wait", "tid": None, "mates": (), "rec": c}
    return {"src": c["src"], "job": "attack", "tid": r.get("tid"), "mates": (), "ratio": r.get("ratio"), "rec": c}


def _fin_descr(fin, uid):
    g = fin.get("group") or {}
    atk = g.get("task") == "attack" and g.get("target")
    return {"src": fin["src"], "job": "attack" if atk else "wait", "tid": g.get("target") if atk else None,
            "mates": tuple(x for x in g.get("units") or () if x != uid), "rec": fin}


def _zone_veto(fin):
    """15.12.b rule 7 c: today's final group is a safety rule the charge in the zone must not beat (ESC1, SP2, SCV1 ..., the
    exit and emergency classes, a group whose owner is named in ZONE_VETO)."""
    own, cls = _mod("twai_arbiter").group_owner(fin.get("group") or {})
    return own in ZONE_VETO or cls in ZONE_CLASSES or fin.get("src") in ZONE_VETO


def _r_of(p):
    return float("inf") if p >= 1.0 else p / max(1e-9, 1.0 - p)


def _rule_all(tac, uid, cands, rd, base, now):
    """The family rule of 6: returns the pruned list (the winner's record, or today's group alone). Never raises."""
    m = _mem(tac, now)
    st = m.get("st")
    fin = next((c for c in cands if c.get("kind") == "final"), None)
    run = m.setdefault("r", {})
    m["n"]["calls"] = m["n"].get("calls", 0) + 1
    try:
        if st is None or st.get("tick") != now or fin is None:
            return base
        g0 = fin.get("group") or {}
        VRL = _mod("twai_vilrider")   # VIL4d fix 15.12.: in a village attack a VIL1 rider group is a job, a spear must be pinned
        zk = (m.get("zone") or {}).get(uid)   # 15.12.b rule 7 c: (src, tid) of a running charge within ARB5R_KEEP_M
        if zk is not None and _zone_veto(fin):
            zk = None
        CH = _mod("twai_cavhold")
        veto = fin["src"] == HOLD_SRC and ARB5R_HOLDVAL_ON and str(g0.get("name") or "") == CH.WAIT % uid
        if (fin["src"] == HOLD_SRC and ARB5R_HOLDVAL_ON and not veto) or (
                zk is None and not job_src(fin["src"]) and not VRL.job_src(fin["src"], st, g0)) or (
                fin["src"] == "CMD4" and g0.get("task") != "attack"):
            run.pop(uid, None)
            return base   # a safety writer (a CH1 break off too), or another job family, is final; in the zone a charge stays
        u = (st.get("by_id") or {}).get(uid)
        if u is None:
            return base
        VAL, CAU, KU = _mod("twai_jobvalue"), _mod("twai_caution"), _mod("twai_judge")
        fd = _fin_descr(fin, uid)
        ds = [fd]
        for c in rd:
            d = _descr(c, uid)
            if c.get("t") == now and d["src"] != fin["src"] and all(d["src"] != x["src"] for x in ds):
                ds.append(d)
        if len(ds) < 2:
            run.pop(uid, None)
            return base
        for d in ds:
            d["v"], d["g"], d["p"], d["r"] = VAL.value(tac, st, uid, d)
            d["fail"] = d["pin"] = False
            t = (st.get("by_id") or {}).get(d["tid"]) if d["job"] == "attack" else None
            if t is not None and not t.get("routing") and (t.get("men") or 0) > 0:
                kind = KU.kind_of(tac, st, u, t, False)
                atk, _t, _gl = CAU.weigh(tac, uid, {"against": d["tid"], "ratio": _r_of(d["p"]), "risk": 0.0,
                                                    "kind": kind, "src": d["src"]}, now)
                d["pin"] = bool(VRL.pin_fail(tac, st, t))
                d["fail"] = not atk or d["pin"]
        key = lambda d: (d["src"], d["tid"])   # noqa: E731
        if veto:   # 15.12.b rule 7 b: CH1's wait carries the risk of the best job it blocks (not a charge in the zone)
            blocked = [d for d in ds if d is not fd and d["job"] == "attack" and not d["fail"] and key(d) != zk]
            if blocked:
                fd["v"], fd["g"], fd["p"], fd["r"] = VAL.hold_value((fd["v"], fd["g"], fd["p"], fd["r"]),
                                                                    (lambda b: (b["v"], b["g"], b["p"], b["r"]))(
                                                                        max(blocked, key=lambda d: d["v"])))
        ok = [d for d in ds if not d["fail"]] or [fd]
        best = max(ok, key=lambda d: (d["v"], d is fd, d["src"] != "CMD4" or not _mod("twai_cavjob").CMD4_JOB_ON))   # a tie: today's group, then any writer before the job book
        win, why = best, "best value"
        hs = _mod("twai_commit").hold_for("F")
        cur = run.get(uid)
        cs1 = next((d for d in ds if d["src"] == "CS1"), None)
        # a charge in the zone is only vetoed by the refused spear (the pin gate), not by the KU1 threshold of the ride
        zd = next((d for d in ds if zk is not None and key(d) == zk and d is not fd and not d["pin"]), None)
        kept = None
        if cur is not None and cur.get("seen", -10 ** 9) >= now - 1:
            kept = next((d for d in ok if key(d) == (cur["src"], cur["tid"])), None)
            t = (st.get("by_id") or {}).get(cur["tid"]) if cur["tid"] else None
            if cur["tid"] and (t is None or (t.get("men") or 0) <= 0 or t.get("routing")):
                kept = None   # the premise broke: the target is dead or routing
        zone_hold = zd is not None and (best is zd or not (best["v"] > 0 and best["v"] >= max(zd["v"], 0.0)
                                                            * ARB5R_SWITCH_X))
        if cs1 is not None and _mod("twai_cs1commit").holds(tac, uid, now):
            win, why = cs1, "CS1 commitment"
        elif zone_hold:
            win, why = zd, "charge kept within %.0f m" % ARB5R_KEEP_M
        elif kept is not None:
            if now - cur["t0"] < hs:
                win, why = kept, "running %d of %d s" % (now - cur["t0"], hs)
            else:
                rv = kept["v"]
                go = best["v"] >= rv * ARB5R_SWITCH_X if rv > 0 else best["v"] > rv
                if best is not kept and go:
                    why = "%.2f x the running value" % (best["v"] / rv if rv > 0 else 9.99)
                else:
                    win, why = kept, "running, no %.1f x" % ARB5R_SWITCH_X
        if win is not fd and win["job"] != "attack":   # no back turned (owner cavalry.18)
            to = (win["rec"].get("group") or {}).get("to")
            if to:
                ce = _mod("twai_escape").can_escape(tac, st, u, (float(to[0]), float(to[1])), m.get("foes") or [])
                if ce is not None and not ce[0]:
                    win, why = fd, "no back turned (%s)" % getattr(ce[1], "get", lambda k, d=None: d)("id", "?")
        t0 = now - hs if why == "CS1 commitment" else now   # the commitment is its own hold: the 10 s are used up
        if cur is None or (cur["src"], cur["tid"]) != key(win):
            run[uid] = {"src": win["src"], "tid": win["tid"], "t0": t0, "seen": now}
        else:
            cur["seen"], cur["t0"] = now, min(cur["t0"], t0)
        m["n"]["gen"] = m["n"].get("gen", 0) + 1
        sig = key(win)
        last = m["said"].get(uid)
        if last is None or last[0] != sig or now - last[1] >= ARB5R_SAY_S:
            m["said"][uid] = (sig, now)
            _mod("twai_unitq").log(tac, "ARB5 rider: %s %s %s v %.2f (G %.2f P %.2f R %.2f) wins over %s (%s)" % (
                uid, win["src"], win["tid"] or win["job"], win["v"], win["g"], win["p"], win["r"],
                ", ".join("%s v %.2f%s" % (d["src"], d["v"], " weigh no" if d["fail"] else "")
                          for d in ds if d is not win) or "none", why))
        if win is fd:
            return base
        out = [x for x in base if x is not fin] + [win["rec"]]
        if (win["rec"].get("rdr") or {}).get("side") == "charge" and len(out) == 1:
            _go(tac, m, uid, win["tid"], run[uid]["t0"])
        return out
    except Exception as e:  # noqa: BLE001
        return _swallow(tac, e, base)


def _go(tac, m, uid, tid, t0):
    """The charge won: CH1's memory of uid says go on that target since t0 (CH1's own keep rule: the go runs while
    army or local stays at least CH1_KEEP_R), so CH1 does not hold it again next tick on its minimum hold alone.
    Only when the target is alive and not routing (else the resolver's premise keeps CH1's wait)."""
    st = m.get("st") or {}
    t = (st.get("by_id") or {}).get(tid)
    if t is None or t.get("routing") or (t.get("men") or 0) <= 0:
        return
    rec = (((tac.__dict__.get("_ch1") or {}).get("u") or {}).get(uid))
    if isinstance(rec, dict):
        rec.update(st="go", key=("t", tid), t0=t0)


def summary(tac):
    """The counters {charge, hold, commit, offer} of the battle (tools and tests)."""
    return dict((tac.__dict__.get("_arb5r") or {}).get("n") or {})


def committed(tac, uid):
    """The commitment memory of uid ({side, tid, t0, seen}) or None (tests)."""
    return ((tac.__dict__.get("_arb5r") or {}).get("c") or {}).get(uid)


try:   # register the rule in ARB5's resolver (twai_propose has no import of this module at load)
    _mod("twai_propose").register("ARB5 rider", rule)
except Exception:  # noqa: BLE001
    pass
