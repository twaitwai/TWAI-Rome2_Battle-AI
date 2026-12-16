"""twai_cmdbig.py - CMD5c: large help and lost battle (Plan_CMD5b.md section 3, owner delegated 24.11.; lost battle by the
owner's rule of 24.11.: lines or wings break and the balance is against us, the army withdraws).

Decision (CMD1 extension update(tac, st, board), twai_command.EXTENSIONS right before "twai_cmdline", field battles only,
phase engage, a CMD2 goal that is not "save the army" or "pursue"):
  Trigger per sector: a CMD6a ask (board["lines"]["asks"] of the last tick, tac._cmd6 snapshot, at most CMD5C_FRESH_S
  old; CMD6a runs after this module) or own line 1 or line 2 in contact with the sector ratio under CMD5C_WEAK_R held
  CMD5C_TRIG_S. One decision per sector, re-decided every CMD5C_DECIDE_S; a new answer replaces the old one only when
  that one is CMD5C_KEEP_S old; the answer ends when the sector recovers (ratio >= CMD5C_RECOVER_R for CMD5C_RECOVER_S),
  when it is CMD5C_KEEP_S old without a trigger, or when the goal leaves the active set. A "refuse" does not end by a
  lost trigger (its step back cuts the losses that asked): it ends on recovery, at once when the sector becomes
  protected, or when it is CMD5C_KEEP_S old and the sector task left hold and delay.
  Need = enemy power x CMD5C_SAVE_R minus own power there (CMD1 tac.power sums); offers already standing in the sector
  count as help, not as own power. Reserve offer: free reserve foot (RS1 candidates: reserve role, no SKIP_ROLES, not on a
  loan, not in contact) with eta <= CMD5C_REACH_S. Line 2 offer: line 2 not on a loan, not in contact, eta <= CMD5C_REACH_S,
  from a sector without contact or with ratio >= CMD5C_L2_OK_R, never out of the main sector while its task is break.
  Answer: "commit reserve" | "commit reserve, lend line 2" | "lend line 2" | "refuse" (hold or delay sector) | "hold"
  (main sector, the general's sector, the phalanx block's sector, any other task, or need <= 0 without offers). The
  block's sector: any sector a twai_flankrule.block member overlapped with its frontage (twai_patharound.half_width) in
  the last CMD5C_PLACE_S (a block on the edge holds the next sector too).
  board["big"] = {"sectors": {s: {"answer", "since", "why"}}, "lost": why or None} (CMD6b reads the refuse stance).
Execution through the existing writers (hooks, each returns its input when the switch is off or the answer is stale):
  committed / fight_keep  twai_reserve._reinforce: keep 0 for fights in the committed sector, min_reserve elsewhere, the
                          reserve is kept back (INF) from a refused sector.
  commit / line2          twai_cmdline._decide: the CMD6a reserve focus and line 2 focus.
  l2_cap                  twai_cmdline._point: line 2 shift cap CMD5C_L2_SHIFT_M while line 2 is lent to its focus.
  loan_cost               twai_cmdassign._extra: CMD5C_L2_COST_S for line 2 on a request in the lent sector; INF for
                          new loans into a refused sector unless the harm is at most CMD5_URGENT_S.
Battle lost (field only; never in a hold profile, at sea or in a siege; only while HOPELESS_ON): lines broken = two or
  more sectors broken or line 1 broken, held CMD5C_HOLD_S. Sector broken: of the own land units CMD1 placed there in the
  last CMD5C_PLACE_S, at least half are routing, dead or gone and the enemy still has non-routing units there. Line 1
  broken: at least half of the line 1 members since engage and at least HOPELESS_LINE_LOST of them are gone, or a
  non-routing enemy foot unit stands CMD5C_PASS_M or more behind the line 1 depth (median) inside its span. Gate (HL1 and
  GU1 numbers): verdict balance <= LOST_BAL_MAX, own free power <= LOST_FREE_MAX, own losses (GU1 own_losses) >= the
  profile's loss_min. Then tac.hopeless = True (sticky), Claude is asked once, and the existing hopeless_groups withdraws
  every unit except the encircled ones (tac.surrounded), which make the last stand.
CMD5c fix 15.12. (CMD5C_REACH_ON): need counts the sector's own power as board reach_power (twai_cmdreach), not the plain
  own_power: units that cannot arrive in time are no help to the sector. The ratio tests (CMD5C_WEAK_R and the others) read
  board ratio, which CMD1 already takes from reach_power.
Logs: "CMD5c: left loses (ratio 0.52, lost 31 men/30 s): reserve A1.9 committed (need 820, help 900)", "CMD5c: right
  refused (need 1400, free 300)", "CMD5c: battle lost (left and centre broken, balance 31, losses 38 %): withdraw all but
  A1.3 (encircled)"; one line per key per CMD5C_SAY_S, one "CMD5c error" line ever. Switch CMD5C_ON."""
import math
import sys
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

CMD5C_ON = True
CMD5C_REACH_ON = True      # CMD5c fix 15.12.: "is this sector strong enough now" counts own units by reach (twai_cmdreach)
CMD5C_WEAK_R = 0.7         # a line 1 or line 2 sector in contact under this ratio ...
CMD5C_TRIG_S = 10          # ... for this long asks for large help (as CMD6a's ask hold)
CMD5C_DECIDE_S = 15        # guessed: re-decide a sector this often
CMD5C_KEEP_S = 30          # guessed: an answer is kept at least this long
CMD5C_RECOVER_R = 1.0      # the sector recovered: ratio at or above this ...
CMD5C_RECOVER_S = 10       # ... for this long
CMD5C_SAVE_R = 0.9         # guessed: need = enemy power x this minus own power
CMD5C_REACH_S = 40         # guessed: an offer arrives within this many seconds
CMD5C_L2_OK_R = 1.2        # line 2 lends only from a sector without contact or at least this strong
CMD5C_L2_SHIFT_M = 120.0   # guessed: line 2 slot shift cap while line 2 is lent (CMD6a 60 m)
CMD5C_L2_COST_S = -10.0    # commander cost for line 2 on a request in the lent sector
CMD5C_PLACE_S = 60         # sector broken: units placed there in the last this many seconds
CMD5C_PASS_M = 30.0        # line 1 broken: enemy foot this far behind the line 1 depth (guessed, plan 6)
CMD5C_HOLD_S = 15          # twai_verdict.HOLD_S
CMD5C_FRESH_S = 2          # the CMD6a snapshot and this module's answers may be this old (SPD1 window)
CMD5C_SAY_S = 30
SECTORS = ("left", "centre", "right")
OFF_GOALS = ("save the army", "pursue")
WEAK_TASKS = ("hold", "delay")
INF = float("inf")


from twai_unitq import mod_or_none as _mod


from twai_unitq import dist_xz as _d


from twai_unitq import alive as _alive
from twai_unitq import say_every as _say_every   # P2b B say


def _mem(tac, now):
    m = tac.__dict__.get("_cmd5c")
    if not isinstance(m, dict) or (m.get("tick") is not None and now < m["tick"]):
        m = tac.__dict__["_cmd5c"] = {"tick": None, "ans": {}, "low": {}, "rec": {}, "seen": {}, "l1": set(),
                                      "lt0": None, "lost": None, "said": {}, "bsec": {}, "err": False}
    return m


def _err(tac, e):
    m = tac.__dict__.get("_cmd5c")
    if isinstance(m, dict):
        if m.get("err"):
            return
        m["err"] = True
    try:
        tac.log("CMD5c error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _say(tac, m, key, now, text):
    _say_every(tac, m, key, now, "CMD5c: " + text, CMD5C_SAY_S)


def _fresh_n(tac, now):
    try:
        return _mod("twai_gamespeed").window(tac, CMD5C_FRESH_S, now)
    except Exception:  # noqa: BLE001
        return CMD5C_FRESH_S


def _ans(tac):
    """{sector: answer record} of the last decision when fresh, else {}."""
    if not CMD5C_ON:
        return {}
    m = tac.__dict__.get("_cmd5c")
    if not isinstance(m, dict) or m.get("tick") is None:
        return {}
    now = getattr(tac, "tick", None)
    now = m["tick"] if now is None else now
    if not 0 <= now - m["tick"] <= _fresh_n(tac, now):
        return {}
    return m["ans"]


def _sector(board, uid):
    for s, S in ((board or {}).get("sectors") or {}).items():
        if uid in (S.get("own") or ()):
            return s
    return None


# ---------------------------------------------------------------- hooks
def committed(tac):
    """Hook twai_reserve._reinforce: True while a sector has "commit reserve" (the early keep return passes)."""
    try:
        return any(a["answer"].startswith("commit reserve") for a in _ans(tac).values())
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False


def fight_keep(tac, st, a, keep):
    """Hook twai_reserve._reinforce fight loop: reserve units kept back for the fight of own unit a."""
    try:
        ans = _ans(tac)
        if not ans:
            return keep
        r = ans.get(_sector(getattr(tac, "board", None), a["id"]))
        if r is None:
            return keep
        if r["answer"].startswith("commit reserve"):
            return 0
        return INF if r["answer"] == "refuse" else keep
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return keep


def commit(tac):
    """Hook twai_cmdline._decide: the sector the reserve is committed to (CMD6a reserve focus), or None."""
    try:
        return next((s for s in SECTORS if s in _ans(tac) and _ans(tac)[s]["answer"].startswith("commit reserve")), None)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def line2(tac):
    """Hook twai_cmdline._decide: the sector line 2 is lent to (CMD6a line 2 focus), or None."""
    try:
        return next((s for s in SECTORS if s in _ans(tac) and "lend line 2" in _ans(tac)[s]["answer"]), None)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def l2_cap(tac, focus, cap):
    """Hook twai_cmdline._point (line 2): the shift cap CMD5C_L2_SHIFT_M while line 2 is lent to the focus sector."""
    try:
        return max(cap, CMD5C_L2_SHIFT_M) if focus and focus == line2(tac) else cap
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return cap


def loan_cost(tac, st, v, u, h):
    """Hook twai_cmdassign._extra: (seconds, why) for helper v on request u with harm h."""
    try:
        ans = _ans(tac)
        if not ans:
            return 0.0, None
        board = getattr(tac, "board", None) or {}
        s = _sector(board, u["id"])
        r = ans.get(s)
        if r is None:
            return 0.0, None
        if r["answer"] == "refuse" and _sector(board, v["id"]) != s:
            urgent = getattr(_mod("twai_cmdhelp"), "CMD5_URGENT_S", 10)
            return (0.0, None) if h is not None and h <= urgent else (INF, "CMD5c refuses %s" % s)
        if "lend line 2" in r["answer"] and v["id"] in (((board.get("formations") or {}).get("line2") or {})
                                                        .get("units") or {}):
            return CMD5C_L2_COST_S, None
        return 0.0, None
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return 0.0, None


# ---------------------------------------------------------------- large help
def _asks(tac, now):
    m6 = tac.__dict__.get("_cmd6")
    snap = m6.get("snap") if isinstance(m6, dict) else None
    if not snap or not 0 <= now - snap.get("tick", -INF) <= _fresh_n(tac, now):
        return set()
    return {a.get("sector") for a in (snap.get("lines") or {}).get("asks") or ()}


def _eta(tac, u, foes):
    sp = _mod("twai_noretreat").speed(tac, u)
    if not sp or not foes:
        return None
    return min(_d(u, e) for e in foes) / sp


def _offers(tac, st, board, s, foes, loans):
    """([(uid, power, in sector)] reserve, [...] line 2) for sector s."""
    secs, forms = board["sectors"], board.get("formations") or {}
    by = VI.by_id(tac, st)
    RS = _mod("twai_reserve")
    goal = board.get("goal") or {}
    main = goal.get("main")
    res, l2 = [], []
    for uid, e in sorted(((forms.get("reserve") or {}).get("units") or {}).items()):
        u = by.get(uid)
        if not _alive(u) or uid in loans or (e or {}).get("contact") or tac.roles.get(uid) != "reserve" \
                or tac.db.role_of(u) in getattr(RS, "SKIP_ROLES", ()):
            continue
        eta = _eta(tac, u, foes)
        if eta is not None and eta <= CMD5C_REACH_S:
            res.append((uid, tac.power(u), (e or {}).get("sector") == s))
    for uid, e in sorted(((forms.get("line2") or {}).get("units") or {}).items()):
        u, s2 = by.get(uid), (e or {}).get("sector")
        if not _alive(u) or uid in loans or (e or {}).get("contact"):
            continue
        S2 = secs.get(s2) or {}
        if s2 != s:
            if S2.get("contact") and (S2.get("ratio") is None or S2["ratio"] < CMD5C_L2_OK_R):
                continue
            if s2 == main and (goal.get("sectors") or {}).get(s2) == "break":
                continue                              # never out of the main sector while it breaks
        eta = _eta(tac, u, foes)
        if eta is not None and eta <= CMD5C_REACH_S:
            l2.append((uid, tac.power(u), s2 == s))
    return res, l2


def _protected(tac, st, board, s):
    goal = board.get("goal") or {}
    if s == goal.get("main") or s == ((board.get("lines") or {}).get("main")):
        return "main"
    gen = ((board.get("formations") or {}).get("general") or {}).get("units") or {}
    if any((e or {}).get("sector") == s for e in gen.values()):
        return "general"
    m = tac.__dict__.get("_cmd5c") or {}
    if _now_of(m) - (m.get("bsec") or {}).get(s, -INF) <= CMD5C_PLACE_S:
        return "block"
    return None


def _now_of(m):
    return m.get("tick") if m.get("tick") is not None else 0


def _blocks(tac, st, board, m, now):
    """Remember the sectors the phalanx block (twai_flankrule.block) overlapped with its frontage (twai_patharound
    half_width) during the last CMD5C_PLACE_S: a block on the edge of a sector holds that sector too."""
    FL = _mod("twai_flankrule")
    try:
        blk = FL.block(tac, st) if FL is not None else set()
    except Exception:  # noqa: BLE001
        blk = set()
    by, band = VI.by_id(tac, st), board.get("band")
    if not blk or not band:
        return
    fwd, lat = tac.axes()
    ax = tuple(tac.anchor)
    PA = _mod("twai_patharound")
    for uid in blk:
        u = by.get(uid)
        if not _alive(u):
            continue
        q, hw = (u["x"] - ax[0]) * lat[0] + (u["z"] - ax[1]) * lat[1], PA.half_width(u)   # its frontage (PA1 rule)
        for s, lo, hi in (("left", -INF, band[0]), ("centre", band[0], band[1]), ("right", band[1], INF)):
            if q - hw <= hi and q + hw >= lo:
                m["bsec"][s] = now


def _choose(tac, st, board, s):
    """(answer, why, offer ids) for sector s."""
    S = board["sectors"][s]
    by = VI.by_id(tac, st)
    foes = [by[e] for e in S.get("enemy") or () if _alive(by.get(e))]
    loans = (tac.__dict__.get("_cmd5") or {}).get("loans") or {}
    res, l2 = _offers(tac, st, board, s, foes, loans)
    here = sum(p for _u, p, h in res + l2 if h)
    own = S.get("own_power") or 0
    if CMD5C_REACH_ON and S.get("reach_power") is not None:
        # CMD5c fix 15.12. (game test 20261215_083702): the sector sum counted columns 300 to 450 m away as "strong".
        # Own power is the reach power (twai_cmdreach: 1 up to 30 s, 0 from 120 s ride time); the standing offers leave
        # it with the same weight they were counted with (own_power stays the plain army share for twai_cmdassign).
        w = {f[0]: f[2] for f in S.get("far") or ()}
        own = S["reach_power"]
        here = sum(p * w.get(u, 1.0) for u, p, h in res + l2 if h)
    need = (S.get("enemy_power") or 0) * CMD5C_SAVE_R - (own - here)
    R, L = sum(p for _u, p, _h in res), sum(p for _u, p, _h in l2)
    if res and R >= need:
        return "commit reserve", "need %d, help %d" % (need, R), [u for u, _p, _h in res]
    if res and l2 and R + L >= need:
        return "commit reserve, lend line 2", "need %d, help %d" % (need, R + L), [u for u, _p, _h in res + l2]
    if l2 and L >= need:
        return "lend line 2", "need %d, help %d" % (need, L), [u for u, _p, _h in l2]
    prot = _protected(tac, st, board, s)
    task = ((board.get("goal") or {}).get("sectors") or {}).get(s)
    if prot or need <= 0 or task not in WEAK_TASKS:
        return "hold", "need %d, free %d, %s" % (need, R + L, prot or task or "no task"), []
    return "refuse", "need %d, free %d" % (need, R + L), []


def _triggers(tac, board, m, now):
    asks = _asks(tac, now)
    forms = board.get("formations") or {}
    out = set()
    for s in SECTORS:
        S = board["sectors"].get(s) or {}
        lines = any((e or {}).get("sector") == s and (e or {}).get("contact")
                    for f in ("line1", "line2") for e in ((forms.get(f) or {}).get("units") or {}).values())
        if lines and S.get("ratio") is not None and S["ratio"] < CMD5C_WEAK_R:
            t0 = m["low"].setdefault(s, now)
        else:
            m["low"].pop(s, None)
            t0 = None
        if s in asks or (t0 is not None and now - t0 >= CMD5C_TRIG_S):
            out.add(s)
    return out


def _decide(tac, st, board, m, now):
    goal = board.get("goal")
    if not isinstance(goal, dict) or getattr(tac, "phase", None) != "engage" or goal.get("army") in OFF_GOALS:
        m["ans"], m["low"], m["rec"] = {}, {}, {}
        return
    trig = _triggers(tac, board, m, now)
    for s in SECTORS:
        S = board["sectors"].get(s) or {}
        if S.get("ratio") is not None and S["ratio"] >= CMD5C_RECOVER_R:
            m["rec"].setdefault(s, now)
        else:
            m["rec"].pop(s, None)
        a = m["ans"].get(s)
        old = now - a["since"] >= CMD5C_KEEP_S if a is not None else False
        refused = a is not None and a["answer"] == "refuse"
        if a is not None and ((s in m["rec"] and now - m["rec"][s] >= CMD5C_RECOVER_S)
                              or (refused and _protected(tac, st, board, s))
                              or (refused and old and (goal.get("sectors") or {}).get(s) not in WEAK_TASKS)
                              or (not refused and old and s not in trig)):
            m["ans"].pop(s, None)
            _say(tac, m, ("end", s), now, "%s: %s ends (%s)" % (s, a["answer"], "recovered" if s in m["rec"] else
                 ("%s sector" % _protected(tac, st, board, s)) if refused and _protected(tac, st, board, s) else
                 "task %s" % (goal.get("sectors") or {}).get(s) if refused else "no more asks"))
            continue
        if s not in trig or (a is not None and now - a["t"] < CMD5C_DECIDE_S):
            continue
        ans, why, ids = _choose(tac, st, board, s)
        ans, why, ids = _mod("twai_grpcheck").big(tac, st, board, s, ans, why, ids)   # GRP1: where it goes, what it leaves
        if a is not None:
            a["t"] = now
            if ans == a["answer"] or now - a["since"] < CMD5C_KEEP_S:
                continue
        m["ans"][s] = {"answer": ans, "since": now, "why": why, "t": now, "units": ids}
        head = "%s loses (ratio %s, lost %d men/30 s)" % (
            s, "%.2f" % S["ratio"] if S.get("ratio") is not None else "-", S.get("lost") or 0)
        if ans == "refuse":
            text = "%s refused (%s)" % (s, why)
        elif ans == "hold":
            text = "%s: %s holds (%s)" % (head, s, why)
        else:
            text = "%s: %s %s (%s)" % (head, ans.replace("commit reserve", "reserve committed").replace(
                "lend line 2", "line 2 lent"), ", ".join(ids), why)
        _say(tac, m, (s, ans), now, text)


# ---------------------------------------------------------------- battle lost
def _lines_broken(tac, st, board, m, now):
    """(why or None) of broken lines this tick, after updating the placement memory."""
    land = [u for u in VI.units(tac, st) if u.get("kind") != "ship"]
    alive = {u["id"] for u in land if u.get("side") == "A" and _alive(u)}
    for s in SECTORS:
        for uid in (board["sectors"].get(s) or {}).get("own") or ():
            m["seen"][uid] = (s, now)
    m["seen"] = {k: v for k, v in m["seen"].items() if now - v[1] <= CMD5C_PLACE_S}
    m["l1"] |= set(((board.get("formations") or {}).get("line1") or {}).get("members") or ())
    broken = []
    for s in SECTORS:
        placed = [uid for uid, (ss, _t) in m["seen"].items() if ss == s]
        gone = [uid for uid in placed if uid not in alive]
        if gone and 2 * len(gone) >= len(placed) and (board["sectors"].get(s) or {}).get("enemy"):
            broken.append(s)
    why = []
    if len(broken) >= 2:
        why.append("%s broken" % " and ".join(broken))
    T = _mod("twai_tactics")
    l1 = m["l1"]
    l1_gone = sorted(uid for uid in l1 if uid not in alive)
    if l1 and len(l1_gone) >= getattr(T, "HOPELESS_LINE_LOST", 2) and 2 * len(l1_gone) >= len(l1):
        why.append("line 1 broken (%s gone)" % ", ".join(l1_gone))
    by = VI.by_id(tac, st)
    l1u = [by[uid] for uid in l1 if uid in alive and uid in by]
    if len(l1u) >= 2:
        fwd, lat = tac.axes()
        ax = tuple(tac.anchor)
        f = lambda u: (u["x"] - ax[0]) * fwd[0] + (u["z"] - ax[1]) * fwd[1]   # noqa: E731
        q = lambda u: (u["x"] - ax[0]) * lat[0] + (u["z"] - ax[1]) * lat[1]   # noqa: E731
        fs = sorted(f(u) for u in l1u)
        depth = fs[len(fs) // 2] if len(fs) % 2 else (fs[len(fs) // 2 - 1] + fs[len(fs) // 2]) / 2.0
        lo, hi = min(q(u) for u in l1u), max(q(u) for u in l1u)
        for e in land:
            if e.get("side") != "A" and _alive(e) and e.get("kind") != "cav" and lo <= q(e) <= hi \
                    and f(e) <= depth - CMD5C_PASS_M:
                why.append("%s passed line 1" % e["id"])
                break
    return "; ".join(why) or None


def _gate(tac, st):
    """(ok, balance, losses) of the HL1 and GU1 numbers."""
    VD, GU = _mod("twai_verdict"), _mod("twai_giveup")
    v = tac.verdict
    ind = v.ind or v.measure(tac, st)
    bal, loss, free = ind["balance"], GU.own_losses(ind), ind["own"]["free"]
    ok = bal <= VD.LOST_BAL_MAX and free <= VD.LOST_FREE_MAX and loss >= GU.profile(tac)["loss_min"]
    return ok, bal, loss


def _lost(tac, st, board, m, now):
    T, GU, CMD = _mod("twai_tactics"), _mod("twai_giveup"), _mod("twai_command")
    if getattr(tac, "hopeless", False) or not getattr(T, "HOPELESS_ON", False) or not CMD.field(tac) \
            or GU.hold_profile(tac) or getattr(tac, "phase", None) not in ("engage", "pursuit") \
            or not GU.contact_ok(tac, st):   # GU2 (owner 13.12.): not before the first contact + 120 s
        m["lt0"] = None
        return
    why = _lines_broken(tac, st, board, m, now)
    LC = _mod("twai_lostcheck")
    on = bool(getattr(LC, "LOST1_ON", False))   # LOST1: lost by signs (twai_lostcheck.py), not by the gate below
    if on:
        why, bal, loss = LC.check(tac, st, board, m, now, why)
    if not why:
        m["lt0"] = None
        return
    m["lt0"] = now if m["lt0"] is None else m["lt0"]
    if not on and now - m["lt0"] < CMD5C_HOLD_S:
        return
    ok, bal, loss = (True, bal, loss) if on else _gate(tac, st)
    if not ok:
        _say(tac, m, "notlost", now, "lines broken (%s), not lost: balance %.0f, losses %.0f %%" % (why, bal, loss))
        return
    foes = tac.foes(st)
    enc = [u["id"] for u in tac.own(st) if tac.contacts(u, foes) and tac.surrounded(u, tac.contacts(u, foes))]
    tac.hopeless = True
    m["lost"] = "%s, balance %.0f, losses %.0f %%" % (why, bal, loss)
    tac.log("CMD5c: battle lost (%s): withdraw all%s" % (
        m["lost"], " but %s (encircled)" % ", ".join(enc) if enc else ""))
    tac.ask("Battle lost (CMD5c: %s); the army withdraws, encircled units make a last stand" % m["lost"])


def update(tac, st, board):
    """twai_command.update extension: large help answers and the lost trigger; board["big"]. Never raises."""
    if not CMD5C_ON or not isinstance(board, dict):
        tac.__dict__.pop("_cmd5c", None)
        return None
    try:
        now = board["tick"]
        m = _mem(tac, now)
        m["tick"] = now
        _blocks(tac, st, board, m, now)
        _decide(tac, st, board, m, now)
        _lost(tac, st, board, m, now)
        board["big"] = {"sectors": {s: {"answer": a["answer"], "since": a["since"], "why": a["why"]}
                                    for s, a in m["ans"].items()}, "lost": m["lost"]}
        return board["big"]
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None
