"""twai_cmdboard.py - CMD3: board messages (requests, offers, gaps, cover), measure only (Plan_CMD.md section 3 and 5).

Called by twai_command.update (CMD1) after the board is built: update(tac, st, board). Writes only board["msgs"] and
its own memory tac._cmd3; never changes groups, roles or claims. Never raises (one "CMD3 error" line).

board["msgs"] = {"requests", "offers", "gaps", "cover"}, rebuilt each tick; every message has "key" and "age" (seconds
since it first appeared without a break).
- request: own unit in contact (centre distance < CONTACT to a living, not routing enemy), not routing, that lost at
  least CMD3_LOSS_MEN men in CMD3_LOSS_S s (own men history) or has two or more enemies in contact. Fields: unit,
  formation, sector, enemies, lost, harm_s (men / loss rate, cap 120, None without loss), answered (another own unit
  has a group target in enemies or is in contact with one of them), pos.
- offer: own formation member not in contact, not routing, not the general, whose owner is a role default
  (twai_arbiter class "role") or whose owner and target did not change for CMD3_STILL_S s. eta: request unit -> s
  (distance / json speed_run; None without a speed).
- gap: neighbouring line1 units (sorted by the lateral coordinate) with lateral centre distance minus half widths
  (width or CMD3_WIDTH) above CMD3_GAP_M, while a living enemy is on the field.
- cover: own missile rider (role missile_cav) with a free enemy rider (board sector free_riders) within CMD3_COVER_M
  and no own melee/shock rider (shock_cav, melee_cav, chariot) within CMD3_COVER_ESCORT_M of it.
Log "CMD3:" on a new message (offers only while a request is open, and all offers again when a new
unanswered request opens), on an answered request, on a solved message
(request, gap, cover gone) and once when a request stays unanswered while an offer with eta under CMD3_IDLE_ETA_S
exists for CMD3_IDLE_S s. Throttle: one line per (message key, event) per CMD3_THROTTLE_S s.

CMD3 fix 15.12. (game test 20261215_083702, switch CMD3S_ON): a request is solved by the unit's state, not by a changed
contact or a rolled loss window (A1.8 lost 12 men in 10 s, "solved" 4 s later, went on dying and routed). A request that
stops matching the trigger stays open in msgs["held"] (same fields plus "held": True; "requests" stays as before, its
readers do not see it) until the unit is calm (under CMD3_CALM_MEN men lost in CMD3_LOSS_S s) for CMD3_LOSS_S s while no
enemy is in contact or every enemy in contact is also in contact with another own unit, else for CMD3_SOLVE_S s. A unit
that routs or dies is "failed" (line "request A1.8 failed: unit routing"), a request held CMD3_HOLD_MAX_S s is "dropped".
twai_gencover answers every unanswered request and every held one it took (CMD3G_ALL_ON).

Tac surface used: db.get, db.role_of, alive, is_general, axes, anchor, log.
"""
import math
import sys
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

CMD3_ON = True
CMD3_LOSS_MEN = 8          # a request: at least this many men lost ...
CMD3_LOSS_S = 10           # ... within this many seconds
CMD3_HARM_CAP = 120        # harm_s cap (seconds)
CMD3_STILL_S = 20          # an offer: no owner / target change for this long (when the owner is not a role default)
CMD3_GAP_M = 20.0          # a gap: lateral edge distance between neighbouring line 1 units above this
CMD3_WIDTH = 30.0          # unit width when the bridge reports none
CMD3_COVER_M = 150.0       # cover: free enemy rider this close to an own missile rider ...
CMD3_COVER_ESCORT_M = 60.0  # ... and no own melee / shock rider this close to it
CMD3_IDLE_S = 10           # idle line: unanswered while a free unit with eta under CMD3_IDLE_ETA_S exists this long
CMD3_IDLE_ETA_S = 20
CMD3_THROTTLE_S = 30       # one line per message key and event per this many seconds
CMD3S_ON = True            # CMD3 fix 15.12.: a request is solved by the unit's state, not by a changed contact
CMD3_CALM_MEN = 2          # calm: under this many men lost in CMD3_LOSS_S s (a quarter of the CMD3_LOSS_MEN bar)
CMD3_SOLVE_S = 20          # solved: calm this long (two loss windows) while an enemy hits the unit alone
CMD3_HOLD_MAX_S = CMD3_HARM_CAP   # a held request is dropped after this long (the longest harm window)

ESCORT_ROLES = ("shock_cav", "melee_cav", "chariot")


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


from twai_unitq import contact_m as _contact   # P2b T07 M1


def _role_owners():
    try:
        import twai_arbiter as ARB
        return {own for _pre, own, cls, *_lv in ARB.OWNERS if cls == "role"}
    except Exception:  # noqa: BLE001
        return set()


def _mem(tac):
    m = tac.__dict__.get("_cmd3")
    if m is None:
        m = {"hist": {}, "first": {}, "own": {}, "said": {}, "answered": {}, "idle": {}, "open": {}, "err": False}
        tac.__dict__["_cmd3"] = m
    return m


def _members(board):
    """uid -> (formation, unit entry) from the CMD1 board."""
    out = {}
    for f, F in (board.get("formations") or {}).items():
        for uid, e in (F.get("units") or {}).items():
            out.setdefault(uid, (f, e))
    return out


def _say(tac, mem, key, event, now, text):
    last = mem["said"].get((key, event))
    if last is not None and now - last < CMD3_THROTTLE_S:
        return False
    mem["said"][(key, event)] = now
    tac.log("CMD3: " + text)
    return True


def _request(u, en, lost, span, foes, own, targets, mb, held=False):
    """One request message of unit u against the enemies en (shared by a fresh and a held request)."""
    harm = None
    if lost > 0 and span > 0:
        harm = min(CMD3_HARM_CAP, round(u["men"] / (lost / float(span))))
    answered = any(v["id"] != u["id"] and (targets.get(v["id"]) in en or any(x in en for x in foes[v["id"]]))
                   for v in own)
    f, e = mb.get(u["id"], (None, {}))
    r = {"key": "req " + u["id"], "unit": u["id"], "formation": f, "sector": e.get("sector"),
         "enemies": list(en), "lost": lost, "harm_s": harm, "answered": answered,
         "pos": [round(_p(u)[0]), round(_p(u)[1])]}
    if held:
        r["held"] = True
    return r


def _held(mem, now, reqs, by, own, foes, targets, mb):
    """CMD3 fix 15.12.: ([held requests], [(key, event, text)]). A request that stops matching the trigger is held open
    (board["msgs"]["held"], not in "requests") until the unit's state shows it is solved: it is calm (under
    CMD3_CALM_MEN men lost in CMD3_LOSS_S s) for CMD3_LOSS_S s when no enemy is in contact or every enemy in contact
    is also in contact with another own unit (bound), else for CMD3_SOLVE_S s. A routing or dead unit is "failed",
    a request held longer than CMD3_HOLD_MAX_S is "dropped". The old rule closed a request when the loss window rolled
    over a burst: the unit went on dying and was never helped."""
    op = mem["open"]
    for r in reqs:
        o = op.setdefault(r["unit"], {"since": now, "enemies": [], "calm": None})
        o["enemies"], o["calm"] = list(r["enemies"]), None
    live = {r["unit"] for r in reqs}
    held, ended = [], []
    own_ids = {u["id"] for u in own}
    for uid in sorted(k for k in op if k not in live):
        o, u, key = op[uid], by.get(uid), "req " + uid
        why = None
        if u is None or (u.get("men") or 0) <= 0:
            why = ("failed", "request %s failed: unit gone" % uid)
        elif u.get("routing"):
            why = ("failed", "request %s failed: unit routing" % uid)
        elif uid not in own_ids:
            why = ("failed", "request %s failed: unit out of the fight" % uid)
        if why is None:
            h = mem["hist"].get(uid) or [(now, u["men"])]
            lost, span = max(0, h[0][1] - h[-1][1]), now - h[0][0]
            en = foes.get(uid) or []
            bound = bool(en) and all(any(v["id"] != uid and e in foes[v["id"]] for v in own) for e in en)
            need = CMD3_LOSS_S if (not en or bound) else CMD3_SOLVE_S
            o["calm"] = (o["calm"] if o["calm"] is not None else now) if lost < CMD3_CALM_MEN else None
            if o["calm"] is not None and now - o["calm"] >= need:
                how = "attacker gone" if not en else "attacker held by own units" if bound else "no longer hit"
                why = ("solved", "request %s solved (%s, calm %d s)" % (uid, how, now - o["calm"]))
            elif now - o["since"] > CMD3_HOLD_MAX_S:
                why = ("dropped", "request %s dropped after %d s" % (uid, now - o["since"]))
        if why is not None:
            op.pop(uid)
            ended.append((key, why[0], why[1]))
            continue
        att = en or [e for e in o["enemies"] if by.get(e) and (by[e].get("men") or 0) > 0 and not by[e].get("routing")]
        r = _request(u, att, lost, span, foes, own, targets, mb, held=True)
        r["answered"] = r["answered"] or not att
        held.append(r)
    return held, ended


def build(tac, st, board, mem):
    now = st["tick"]
    contact = _contact()
    land = [u for u in VI.units(tac, st) if u.get("kind") != "ship"]
    own = [u for u in land if u["side"] == "A" and tac.alive(u)]
    his = [e for e in land if e["side"] == "E" and e["men"] > 0 and not e["routing"]]
    by = {u["id"]: u for u in land}
    mb = _members(board)
    # own men history
    for u in own:
        h = [x for x in mem["hist"].get(u["id"], []) if now - x[0] <= CMD3_LOSS_S] + [(now, u["men"])]
        mem["hist"][u["id"]] = h
    foes = {u["id"]: [e["id"] for e in his if _d(_p(u), _p(e)) < contact] for u in own}
    # owner / target change memory (offers)
    for uid, (f, e) in mb.items():
        sig = (e.get("owner"), e.get("target"))
        old = mem["own"].get(uid)
        if old is None or old[0] != sig:
            mem["own"][uid] = (sig, now)
    targets = {uid: e.get("target") for uid, (f, e) in mb.items()}
    # requests
    reqs = []
    for u in own:
        en = foes[u["id"]]
        if not en or u.get("routing"):
            continue
        h = mem["hist"][u["id"]]
        lost, span = max(0, h[0][1] - h[-1][1]), now - h[0][0]
        if lost < CMD3_LOSS_MEN and len(en) < 2:
            continue
        reqs.append(_request(u, en, lost, span, foes, own, targets, mb))
    held, ended = [], []
    if CMD3S_ON:
        held, ended = _held(mem, now, reqs, by, own, foes, targets, mb)
    # offers
    roles = _role_owners()
    offs = []
    for u in own:
        uid = u["id"]
        if uid not in mb or foes[uid] or u.get("routing") or u.get("general") or tac.is_general(u):
            continue
        f, e = mb[uid]
        still = now - mem["own"][uid][1] >= CMD3_STILL_S
        if not (e.get("owner") in roles or still):
            continue
        sp = (tac.db.get(u["type"]) or {}).get("speed_run") if u.get("type") else None
        eta = {r["unit"]: (round(_d(_p(u), r["pos"]) / sp) if sp else None) for r in reqs if not r["answered"]}
        offs.append({"key": "off " + uid, "unit": uid, "formation": f, "sector": e.get("sector"),
                     "owner": e.get("owner"), "eta_s": eta})
    # gaps (line 1 neighbours, lateral coordinate as CMD1)
    gaps = []
    if his:
        fwd, lat = tac.axes()
        anc = tuple(tac.anchor)
        line = [by[uid] for uid in ((board.get("formations") or {}).get("line1") or {}).get("members", [])
                if uid in by]
        lt = sorted((((_p(u)[0] - anc[0]) * lat[0] + (_p(u)[1] - anc[1]) * lat[1], u) for u in line
                     if not u.get("routing")), key=lambda q: (q[0], q[1]["id"]))   # VIL3 fix: a tie compared dicts
        for (sa, a), (sb, b) in zip(lt, lt[1:]):
            g = (sb - sa) - 0.5 * ((a.get("width") or CMD3_WIDTH) + (b.get("width") or CMD3_WIDTH))
            if g > CMD3_GAP_M:
                gaps.append({"key": "gap %s %s" % (a["id"], b["id"]), "left": a["id"], "right": b["id"],
                             "gap_m": round(g), "sector": mb.get(a["id"], (None, {}))[1].get("sector")})
    # cover
    cov = []
    free = [r["id"] for S in (board.get("sectors") or {}).values() for r in S.get("free_riders") or []]
    for u in own:
        if tac.db.role_of(u) != "missile_cav" or u.get("routing"):
            continue
        for rid in free:
            e = by.get(rid)
            if e is None or _d(_p(u), _p(e)) > CMD3_COVER_M:
                continue
            if any(v["id"] != u["id"] and tac.db.role_of(v) in ESCORT_ROLES and _d(_p(u), _p(v)) <= CMD3_COVER_ESCORT_M
                   for v in own):
                continue
            cov.append({"key": "cov %s %s" % (u["id"], rid), "unit": u["id"], "enemy": rid,
                        "dist": round(_d(_p(u), _p(e)))})
    return {"requests": reqs, "offers": offs, "gaps": gaps, "cover": cov, "held": held, "ended": ended}


def _req_text(r):
    return "request %s (lost %d men/%d s, %s)" % (r["unit"], r["lost"], CMD3_LOSS_S, ",".join(r["enemies"]))


def _log(tac, msgs, mem, now):
    reqs = msgs["requests"]
    open_reqs = [r for r in reqs if not r["answered"]]
    for r in reqs:
        k = r["key"]
        if r["age"] == 0:
            _say(tac, mem, k, "new", now, "%s %s %s, harm %s s%s" % (
                _req_text(r), r["formation"] or "-", r["sector"] or "-",
                r["harm_s"] if r["harm_s"] is not None else "?", ", answered" if r["answered"] else ""))
        elif r["answered"] and not mem["answered"].get(k):
            _say(tac, mem, k, "answered", now, "%s answered" % _req_text(r))
        mem["answered"][k] = r["answered"]
        # idle: unanswered while a free unit is near
        best = None
        if not r["answered"]:
            for o in msgs["offers"]:
                eta = o["eta_s"].get(r["unit"])
                if eta is not None and eta < CMD3_IDLE_ETA_S and (best is None or eta < best[1]):
                    best = (o["unit"], eta)
        if best is None:
            mem["idle"].pop(k, None)
            continue
        since = mem["idle"].setdefault(k, now)
        if now - since >= CMD3_IDLE_S:
            _say(tac, mem, k, "idle", now, "%s unanswered %d s, free %s %d s away" % (
                _req_text(r), now - since, best[0], best[1]))
    if open_reqs:
        fresh = any(r["age"] == 0 for r in open_reqs)
        for o in msgs["offers"]:
            if o["age"] == 0 or fresh:
                _say(tac, mem, o["key"], "new", now, "offer %s %s (%s) %s" % (
                    o["unit"], o["formation"], o["owner"] or "-",
                    ", ".join("%s %s s" % (u, e) for u, e in o["eta_s"].items() if e is not None) or "no eta"))
    for g in msgs["gaps"]:
        if g["age"] == 0:
            _say(tac, mem, g["key"], "new", now, "gap line 1 %s %s-%s %d m" % (
                g["sector"] or "-", g["left"], g["right"], g["gap_m"]))
    for c in msgs["cover"]:
        if c["age"] == 0:
            _say(tac, mem, c["key"], "new", now, "cover %s alone, free enemy rider %s %d m" % (
                c["unit"], c["enemy"], c["dist"]))


def update(tac, st, board):
    """One tick: board["msgs"] and the CMD3 log lines. Never raises."""
    if not CMD3_ON:
        return None
    try:
        mem = _mem(tac)
        now = st["tick"]
        msgs = build(tac, st, board, mem)
        keys = set()
        for kind in ("requests", "offers", "gaps", "cover", "held"):
            for m in msgs[kind]:
                keys.add(m["key"])
                m["age"] = now - mem["first"].setdefault(m["key"], now)
        _log(tac, msgs, mem, now)
        for k in [k for k in mem["first"] if k not in keys]:
            del mem["first"][k]
            mem["idle"].pop(k, None)
            mem["answered"].pop(k, None)
            if not k.startswith("off ") and not (CMD3S_ON and k.startswith("req ")):
                _say(tac, mem, k, "solved", now, "%s solved" % k.replace("req ", "request ", 1))
        for k, ev, text in msgs.pop("ended", ()):   # CMD3 fix 15.12.: solved, failed (routing, dead) or dropped
            _say(tac, mem, k, ev, now, text)
        board["msgs"] = msgs
        return msgs
    except Exception as e:  # noqa: BLE001
        try:
            mem = _mem(tac)
            if not mem["err"]:
                mem["err"] = True
                tac.log("CMD3 error: %s" % e)
        except Exception:  # noqa: BLE001
            pass
        return None
