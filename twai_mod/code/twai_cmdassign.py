"""twai_cmdassign.py - CMD5b: the commander assigns help (Plan_CMD5b.md sections 2 and 4, owner delegated 24.11.).

SU1 and H4 keep their maths and become proposers. The commander adds one cost to each candidate helper, which confirms,
swaps or denies it, serves requests by stake and urgency, and may re-route a live loan to a far more valuable request.
CMD5b writes no orders and no groups; it needs the CMD5a loan book (twai_cmdhelp, tac._cmd5).

Value of a request (order, order_units): V = stake / max(h, 3), stake CMD5_STAKE for line 1 or the CMD2 main sector,
  else 1.0; h = SU1 t_left or the first flanker's hit time, CMD3 harm_s, else CMD5_HARM_S. Stable sort (ties keep
  the writer's order).
Commander cost lend_cost(tac, st, v, u, writer, base) in seconds, added to the writer's cost for helper v and request u:
  CMD5a lender cost (reserve CMD5_RESERVE_COST_S while RS1 keeps its minimum, a CMD4 hold rider CMD5_HOLD_COST_S; the
  PT1 spare cost is already in SU1's cost and PT1 locked units are out of H4's pool, so it is not added twice);
  + CMD5B_MAIN_S when v leaves the effective main sector (CMD6a main, else the CMD2 main) with task break while it is
  within CMD5B_MAIN_M of contact; + CMD5B_L2_S when line 2 leaves the CMD6a line 2 focus sector; INF (deny) when the
  sector v leaves has contact and would drop below CMD5B_LENDER_R without v, or when a pending re-route reserves v for
  another request; CMD5B_PULL for the request the pending re-route of v points to. Same sector: no move, no term.
  CMD5c (twai_cmdbig.loan_cost): INF for a new loan into a refused sector unless urgent, -10 s for lent line 2.
Re-route (update, CMD1 extension after twai_cmdhelp): for a request no writer served this tick (SU1 "no helper in
  time", H4 "no reliever free"), a live SU1 or H4 loan helper qualifies when V_new >= CMD5B_REROUTE x V_old (CMD5a v
  formula with the helper's fit), it touches no enemy, the loan is CMD5B_AGE_S old, it is no core, cover or threatened
  missile rider, its eta fits the writer's window and it passes the writer's pool rules; a rider goes only to an H4
  rear charge (R2 rear_point). At most one per tick, one per helper per CMD5B_RR_GAP_S. Record
  tac._cmd5["reroute"][h] = {to, threat, writer, old, t0, since, until, v_new, v_old}; the loan gets "rr" and "v_new".
  Next tick SU1 _end_why and H4 _run_jobs end the old job (rerouted), the rests let h pass for the new writer (rr_pass)
  and lend_cost pulls it to the new request.
Logs: "CMD5b: A1.7 swaps in for A1.5 to help A1.2 (A1.5 wins the main, +20 s)", "CMD5b: A1.4 re-routed from A1.6 to
  A1.2 (V 0.50 vs 0.12)", "CMD5b: Free flank may not take A1.6 (...)"; one line per key per CMD5B_SAY_S; one
  "CMD5b error" line ever.
Switch CMD5B_ON False (or CMD5A_ON False): every hook returns its input or 0.0/False, no reroute key."""
import math
import sys
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

CMD5B_ON = True
CMD5B_LENDER_R = 0.9       # guessed: a lender's sector must keep this ratio while it has contact
CMD5B_MAIN_S = 20.0        # guessed: a winner in the main sector costs this much to take away
CMD5B_MAIN_M = 30.0        # ... when it is in or within this of contact
CMD5B_L2_S = 10.0          # line 2 leaving its focus sector
CMD5B_REROUTE = 2.0        # guessed: re-route only for this many times the value
CMD5B_AGE_S = 5            # guessed: a loan at least this old
CMD5B_RR_GAP_S = 20        # guessed: one re-route per helper per this many seconds
CMD5B_RR_HOLD_S = 5        # a re-route record is valid this long (the writers execute it next tick)
CMD5B_PULL = -1000.0       # the request a pending re-route points to
CMD5B_SAY_S = 30
INF = float("inf")
WRITERS = ("SU1", "H4")    # writers whose jobs end by a re-route (their hooks)


def _mod(name):
    try:
        return sys.modules.get(name) or __import__(name)
    except ImportError:
        return None


def _H():
    return _mod("twai_cmdhelp")


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")


def _now(tac, st=None):
    t = st.get("tick") if isinstance(st, dict) else None
    if t is None:
        t = getattr(tac, "tick", None)
    if t is None:
        t = (tac.__dict__.get("_cmd5") or {}).get("tick")
    return t if t is not None else 0


def _book(tac):
    """CMD5a memory when CMD5a and CMD5b are on, else None."""
    H = _H()
    if not CMD5B_ON or H is None or not getattr(H, "CMD5A_ON", False):
        return None
    m5 = tac.__dict__.get("_cmd5")
    return m5 if isinstance(m5, dict) else None


def _mem(tac, now):
    m = tac.__dict__.get("_cmd5b")
    if not isinstance(m, dict) or (m.get("tick") is not None and now < m["tick"]):
        m = tac.__dict__["_cmd5b"] = {"tick": None, "said": {}, "gap": {}, "cand": {}, "ctick": None, "err": False}
    return m


def _err(tac, m, e):
    m = m if m is not None else tac.__dict__.get("_cmd5b")
    if isinstance(m, dict):
        if m.get("err"):
            return
        m["err"] = True
    try:
        tac.log("CMD5b error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _say(tac, m, key, now, text):
    if now - m["said"].get(key, -INF) >= CMD5B_SAY_S:
        m["said"][key] = now
        tac.log("CMD5b: " + text)


def _rr(m5, uid, now):
    r = (m5.get("reroute") or {}).get(uid) if m5 else None
    return r if r and r["since"] <= now <= r["until"] else None


# ---------------------------------------------------------------- board reads
def _board(tac):
    b = getattr(tac, "board", None)
    return b if isinstance(b, dict) else {}


def _sector(board, uid):
    for s, S in (board.get("sectors") or {}).items():
        if uid in (S.get("own") or ()):
            return s
    return None


def _form(board, uid):
    for f, F in (board.get("formations") or {}).items():
        if uid in (F.get("units") or {}):
            return f, F["units"][uid]
    return None, None


def _main(board):
    if isinstance(board.get("lines"), dict):
        return board["lines"].get("main")
    return (board.get("goal") or {}).get("main")


def _stake(tac, board, uid):
    H = _H()
    f, e = _form(board, uid)
    if f is None:
        f = (getattr(tac, "roles", None) or {}).get(uid)
    main = (board.get("goal") or {}).get("main")
    sec = (e or {}).get("sector") or _sector(board, uid)
    return H.CMD5_STAKE if f == "line1" or (main and sec == main) else 1.0


def _contact():
    return getattr(_mod("twai_tactics"), "CONTACT", 25.0)


# ---------------------------------------------------------------- order of requests
def _v(tac, board, uid, h):
    return _stake(tac, board, uid) / max(h if h is not None else _H().CMD5_HARM_S, 3.0)


def order(tac, st, spots, writer):
    """Hook SU1 groups: the spots sorted by V = stake / max(h, 3) (h: first flanker hit, else t_left). Stable."""
    if _book(tac) is None or not spots:
        return spots
    try:
        b = _board(tac)
        return sorted(spots, key=lambda s: -_v(tac, b, s["u"]["id"], s["fl"][0][0] if s.get("fl") else s.get("t_left")))
    except Exception as e:  # noqa: BLE001
        _err(tac, None, e)
        return spots


def order_units(tac, st, units, writer):
    """Hook H4 _groups: own units sorted by V (h: SU1 t_left, CMD3 harm_s, else CMD5_HARM_S). Stable."""
    if _book(tac) is None:
        return units
    try:
        b, H = _board(tac), _H()
        by = VI.by_id(tac, st)
        return sorted(units, key=lambda u: -_v(tac, b, u["id"], H._harm(tac, b, u["id"], by)))
    except Exception as e:  # noqa: BLE001
        _err(tac, None, e)
        return units


# ---------------------------------------------------------------- commander cost
def _base(tac, board, v):
    H = _H()
    f, _e = _form(board, v["id"])
    c = 0.0
    if f == "reserve":
        RS = _mod("twai_reserve")
        level = getattr(getattr(tac, "verdict", None), "level", "even")
        if level not in getattr(RS, "ALL_IN_LEVELS", ()):
            c += H.CMD5_RESERVE_COST_S
    m4 = tac.__dict__.get("_cmd4") or {}
    if f == "cavalry" and m4.get("state") == "hold" and v["id"] in (m4.get("ids") or ()):
        c += H.CMD5_HOLD_COST_S
    return c


def _near_contact(st, v, reach):
    return any(e.get("side") != "A" and e.get("kind") != "ship" and _alive(e) and _d(v, e) <= reach
               for e in VI.units(None, st))


def _extra(tac, st, m5, v, u, writer, now):
    """(seconds, why or None) of the commander for helper v on request u."""
    r = _rr(m5, v["id"], now)
    if r is not None:
        if r["to"] == u["id"] and r["writer"] == writer:
            return CMD5B_PULL, None
        return INF, "re-routed to %s" % r["to"]
    board = _board(tac)
    c, why = _base(tac, board, v), None
    CB = _mod("twai_cmdbig")   # CMD5c: a refused sector takes no new loans unless urgent; lent line 2 is cheaper
    if CB is not None:
        x, w = CB.loan_cost(tac, st, v, u, _H()._harm(tac, board, u["id"], VI.by_id(tac, st)))
        if x == INF:
            return INF, w
        c += x
    sv, su = _sector(board, v["id"]), _sector(board, u["id"])
    if sv is not None and sv != su:
        S = (board.get("sectors") or {}).get(sv) or {}
        hp = S.get("enemy_power") or 0
        if S.get("contact") and hp > 0:
            r_after = ((S.get("own_power") or 0) - tac.power(v)) / float(hp)
            if r_after < CMD5B_LENDER_R:
                return INF, "%s would drop to %.2f" % (sv, r_after)
        main = _main(board)
        if sv == main and ((board.get("goal") or {}).get("sectors") or {}).get(main) == "break" \
                and _near_contact(st, v, _contact() + CMD5B_MAIN_M):
            c, why = c + CMD5B_MAIN_S, "%s wins the main, +%d s" % (v["id"], CMD5B_MAIN_S)
        f, _e = _form(board, v["id"])
        if f == "line2" and ((board.get("lines") or {}).get("focus") or {}).get("line2") == sv:
            c, why = c + CMD5B_L2_S, "%s keeps line 2 in %s, +%d s" % (v["id"], sv, CMD5B_L2_S)
    return c, why


def lend_cost(tac, st, v, u, writer, base=None):
    """Hook SU1 groups, H4 choose_foot and choose_cav: the commander's seconds for helper v on request u (0.0 off).
    base = the writer's own cost of v (recorded for the swap log)."""
    m5 = _book(tac)
    if m5 is None:
        return 0.0
    m = None
    try:
        now = _now(tac, st)
        m = _mem(tac, now)
        c, why = _extra(tac, st, m5, v, u, writer, now)
        if base is not None:
            if m["ctick"] != now:
                m["ctick"], m["cand"] = now, {}
            m["cand"].setdefault((writer, u["id"]), {})[v["id"]] = (base, c, why)
        return c
    except Exception as e:  # noqa: BLE001
        _err(tac, m, e)
        return 0.0


# ---------------------------------------------------------------- re-route gates for the writers
def rerouted(tac, hid, writer, t0=None):
    """Hook SU1 _end_why, H4 _run_jobs: True when the commander re-routed the job of helper hid of writer (t0 = its
    start, the loan's since)."""
    m5 = _book(tac)
    if m5 is None:
        return False
    try:
        r = _rr(m5, hid, _now(tac))
        return bool(r and r["old"] == writer and (t0 is None or t0 == r["t0"]))
    except Exception as e:  # noqa: BLE001
        _err(tac, None, e)
        return False


def rr_pass(tac, uid, writer):
    """Hook twai_cmdhelp._why rest and twai_relief2._resting: a re-routed helper passes the rest after its old job for
    the new writer (writer None: any writer, the H4 rest store is shared with SU1)."""
    m5 = _book(tac)
    if m5 is None:
        return False
    try:
        r = _rr(m5, uid, _now(tac))
        return bool(r and (writer is None or writer == r["writer"]))
    except Exception as e:  # noqa: BLE001
        _err(tac, None, e)
        return False


def flank_refuse(tac, st, u):
    """Hook twai_cmdline.flank_pool: True when the Free flank actor may not take u (the CMD5a gate: on loan, cover,
    threatened missile rider, core, resting). Logs once per unit per CMD5B_SAY_S."""
    m5 = _book(tac)
    if m5 is None:
        return False
    m = None
    try:
        now = _now(tac, st)
        m = _mem(tac, now)
        why = _H()._why(tac, st, u, "Free flank", m5, now)
        if why:
            _say(tac, m, ("ff", u["id"]), now, "Free flank may not take %s (%s)" % (u["id"], why))
        return bool(why)
    except Exception as e:  # noqa: BLE001
        _err(tac, m, e)
        return False


# ---------------------------------------------------------------- re-route decision (CMD1 extension)
def _requests(tac, st, board, now):
    """[(uid, writer, foe id, window s, harm s)] of requests no writer served this tick."""
    out, by = [], VI.by_id(tac, st)
    su = tac.__dict__.get("su1")
    if su is not None and getattr(su, "tick", None) == now:
        for uid, s in sorted((getattr(su, "late", None) or {}).items()):
            fl = s.get("fl")
            h = fl[0][0] if fl else s.get("t_left")
            win = (fl[0][0] + _mod("twai_support").SU1_FLANK_SLACK) if fl else s["t_left"] - \
                _mod("twai_support").SU1_RELIEF_SLACK
            out.append((uid, "SU1", s["foe"]["id"], win, h))
    h4 = tac.__dict__.get("_h4") or {}
    NR = _mod("twai_noretreat")
    foes = [e for e in VI.units(tac, st) if e.get("side") != "A" and e.get("kind") != "ship" and _alive(e)]
    for key in sorted(k for k in h4.get("said") or () if isinstance(k, tuple) and len(k) == 2 and k[1] == "none"):
        uid = key[0]
        u = by.get(uid)
        if not _alive(u) or uid in (h4.get("jobs") or {}) or any(j.get("rel") == uid for j in (h4.get("jobs") or {}).values()):
            continue
        near = NR.touching(u, foes) if NR is not None else []
        if not near:
            continue
        cur = ((getattr(tac, "assign", None) or {}).get(uid) or (None,))[0]
        e = next((x for x in near if x["id"] == cur), None) or max(near, key=lambda x: x["men"])
        out.append((uid, "H4", e["id"], None, _H()._harm(tac, board, uid, by)))
    return out


def _fit_su1(tac, st, v, e, win, now):
    """SU1 pool rules for a re-routed helper v and its window (eta <= win)."""
    SU, R2, FL, FFL = (_mod(n) for n in ("twai_support", "twai_relief2", "twai_flankrule", "twai_faceflank"))
    if SU._cav(tac, v):
        return None                                  # owner: a rider never goes frontal (only H4 rear_point)
    if R2._role(tac, v) not in SU.HELPER_ROLES or FL.no_round(tac, v) or tac.roles.get(v["id"]) == "line1":
        return None
    if R2._fat(tac, v["id"]) > SU.SU1_FAT_MAX or v["men"] < SU.SU1_MEN_MIN * (tac.init_men.get(v["id"], v["men"]) or 1):
        return None
    lv = getattr(getattr(tac, "h1", None), "level", lambda _: None)(v["id"])
    if (lv or 0) > SU.SU1_LEVEL_MAX:
        return None
    for x in tac.foes(st):
        if _d(v, x) <= SU.SU1_FRONT_FREE_M and FFL.off(v.get("bearing"), FFL.bearing((v["x"], v["z"]), (x["x"], x["z"]))) \
                < SU.SU1_FRONT_DEG:
            return None
    eta = tac.su1._eta(tac, v, e)
    return eta if eta is not None and eta <= win else None


def _fit_h4(tac, st, v, u, e, now):
    """H4 rules: a foot reliever (choose_foot) or a rider to the open rear (choose_cav, rear_point)."""
    R2, GA, NR = _mod("twai_relief2"), _mod("twai_genabil"), _mod("twai_noretreat")
    if R2._fat(tac, v["id"]) > R2.R2_FRESH_MAX or v["men"] < GA.WAVER_SHARE * (tac.init_men.get(v["id"], v["men"]) or 1):
        return None
    sp = NR.speed(tac, v)
    if not sp:
        return None
    role, kind = tac.roles.get(v["id"]), R2._role(tac, v)
    if role in R2.FOOT_FROM and kind in R2.FOOT_ROLES:
        eta = _d(v, e) / sp
        return eta if R2.strong(tac, v, u) and eta <= R2.R2_REACH_S else None
    if role in R2.CAV_FROM and kind in R2.CAV_ROLES:
        foes = tac.foes(st)
        if R2.losing(tac, u, NR.touching(u, foes), now)[2].get("flank"):
            return None                               # H4 sends no rider to a flanked unit
        rp = R2.rear_point(u, e)
        if any(f["id"] != e["id"] and math.hypot(f["x"] - rp[0], f["z"] - rp[1]) < R2.R2_CAV_CLEAR_M for f in foes):
            return None
        eta = math.hypot(v["x"] - rp[0], v["z"] - rp[1]) / sp
        return eta if eta <= R2.R2_CAV_REACH_S else None
    return None


def _reroute(tac, st, board, m5, m, now):
    H = _H()
    by = VI.by_id(tac, st)
    mem = H._members(board)
    reqs = _requests(tac, st, board, now)
    if not reqs:
        return None
    reqs.sort(key=lambda r: -_v(tac, board, r[0], r[4]))
    for uid, writer, eid, win, _h in reqs:
        u, e = by.get(uid), by.get(eid)
        if not _alive(u) or not _alive(e):
            continue
        best = None
        for hid, rec in sorted((m5.get("loans") or {}).items()):
            v = by.get(hid)
            if rec["src"] not in WRITERS or rec.get("end") is not None or hid == uid or rec["to"] == uid \
                    or not _alive(v) or now - rec["since"] < CMD5B_AGE_S or now - m["gap"].get(hid, -INF) < CMD5B_RR_GAP_S:
                continue
            if H._in_contact(v, by) or H._core(tac, hid, "CMD5", now) or hid in (m5.get("keep") or {}) \
                    or H._threatened(tac, st, m5, v, now):
                continue
            v_old = H._value(tac, st, board, mem, v, rec["to"], rec["threat"], by)
            v_new = H._value(tac, st, board, mem, v, uid, eid, by)
            if v_old is None or v_new is None or v_new < CMD5B_REROUTE * v_old or H._fit(tac, st, v, e) < H.CMD5_FIT_MIN:
                continue
            eta = _fit_su1(tac, st, v, e, win, now) if writer == "SU1" else _fit_h4(tac, st, v, u, e, now)
            if eta is None:
                continue
            if best is None or (eta, hid) < (best[0], best[1]):
                best = (eta, hid, rec, v_new, v_old)
        if best is None:
            continue
        _eta, hid, rec, v_new, v_old = best
        m5.setdefault("reroute", {})[hid] = {"to": uid, "threat": eid, "writer": writer, "old": rec["src"],
                                             "t0": rec["since"], "from": rec["to"], "since": now,
                                             "until": now + CMD5B_RR_HOLD_S, "v_new": v_new, "v_old": v_old}
        rec["rr"], rec["v_new"] = uid, v_new
        m["gap"][hid] = now
        tac.log("CMD5b: %s re-routed from %s to %s (V %.2f vs %.2f)" % (hid, rec["to"] or "a side", uid, v_new, v_old))
        return hid
    return None


def _swaps(tac, m5, m, now):
    """Log a swap: the writer took w for request u while a candidate p with a lower own cost got a commander term."""
    if m["ctick"] != now:
        return
    for hid, rec in (m5.get("loans") or {}).items():
        if rec.get("since") != now or rec["src"] not in WRITERS:
            continue
        cands = m["cand"].get((rec["src"], rec["to"])) or {}
        mine = cands.get(hid)
        if mine is None:
            continue
        beat = [(b, p, why) for p, (b, c, why) in cands.items() if p != hid and why and b < mine[0]]
        if beat:
            _b, p, why = min(beat)
            _say(tac, m, ("swap", rec["to"], hid), now, "%s swaps in for %s to help %s (%s)" % (hid, p, rec["to"], why))


def update(tac, st, board):
    """twai_command.update extension (after twai_cmdhelp): swap log, re-route decisions, expired records. Never raises."""
    m5 = _book(tac)
    if m5 is None:
        tac.__dict__.pop("_cmd5b", None)
        if isinstance(tac.__dict__.get("_cmd5"), dict):
            tac.__dict__["_cmd5"].pop("reroute", None)
        return None
    m = None
    try:
        now = (st or {}).get("tick") or 0
        m = _mem(tac, now)
        m["tick"] = now
        rr = m5.setdefault("reroute", {})
        for hid in [h for h, r in rr.items() if now > r["until"] or now < r["since"]]:
            rr.pop(hid, None)
        for hid in [h for h, r in rr.items() if ((m5.get("loans") or {}).get(h) or {}).get("to") == r["to"]
                    and (m5["loans"][h].get("since") or 0) >= r["since"]]:
            rr.pop(hid, None)                         # executed: the helper is on its new loan
        m["gap"] = {h: t for h, t in m["gap"].items() if now - t < CMD5B_RR_GAP_S}
        _swaps(tac, m5, m, now)
        if board is not None and board.get("sectors") is not None and getattr(tac, "phase", None) == "engage":
            _reroute(tac, st, board, m5, m, now)
        return rr
    except Exception as e:  # noqa: BLE001
        _err(tac, m, e)
        return None
