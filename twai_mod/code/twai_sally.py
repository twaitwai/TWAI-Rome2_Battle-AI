"""twai_sally.py - SN5b: cavalry sortie out of the city in the siege and settlement defence (TWAI defends), 2026-11-16.
Owner: the defending cavalry rides out to destroy isolated enemies outside (the enemy general first, then missiles and
skirmishers, then small units) when it can win there and the street work inside (SN3a/SN5a) is not worth more right now.
Win estimate est(): riders (men x per-man value x fatigue) against the target, outside enemies that reach the fight in
time and free enemy cavalry within SL_CAV_M. Way out by the nearest gate free of enemy foot; abort on cavalry, spears,
losses, a low estimate or a collapse; back to CD.safe_knot. Riders stand in tac.sally while out (SN3a and the SN5a gate
skip them); siege_step prunes tac.sally and siege_filter rejects outside orders without a directive: groups() re-adds
the ids before SN3a, after() appends the sortie orders past the filter. Switch SL_ON."""
import math
import sys

import twai_cavapproach as CA
import twai_cavdefence as CD
import twai_route as RT
import twai_streets as STR

SL_ON = True               # switch SN5b (on 16.11. for the owner's game test G-SN5b)
SL_WIN_RATIO = 1.8         # own strength at least this many times the enemy's (target and who joins)
SL_WIN_GEN = 1.5           # ... against the enemy general (killing him breaks the enemy morale)
SL_ABORT_RATIO = 1.2       # out there: below this the riders ride back
KU_SL_ON = True            # KU1 fix 15.12.: the sortie's start bars (SL_WIN_*) and its abort bar (SL_ABORT_RATIO) come from twai_judge (goal, kind), abort = T - KU1_HYST; False = the constants
SL_ISO_M = 120.0           # isolated: no other enemy (foot missiles excepted) this near the target
SL_CAV_M = 250.0           # free enemy cavalry this near the target counts into the estimate
SL_ABORT_CAV_M = 100.0     # free enemy cavalry this near a rider: back
SL_ABORT_SPEAR_M = 50.0    # free enemy spear this near a rider (not the target): back
SL_LOSS_MAX = 0.3          # share of the men lost on the sortie: back
SL_TIME_S = 180.0          # ride out + kill + ride back must fit in this
SL_KILL_S = 15.0           # melee time: SL_KILL_S + 30 / ratio seconds
SL_SMALL_MEN = 80          # "small unit": at most this many men
SL_GATE_BLOCK_M = 40.0     # enemy foot this near a gate or its outside point blocks it
SL_GATE_IN_M = 30.0        # the inner spot of a gate is this far inside
SL_GAP_M = 25.0            # knots closer than this to the next are dropped (twai_exec.RESEND_MOVE would not resend)
SL_BACK_S = 90             # the way back ends after this long (stuck at a gate or in a crowd): old orders, SN3a
SL_MAX_RIDERS = 3
SL_PLAN_S = 3              # a new sortie is looked for this often
SL_RETRY_S = 30            # a rider back from a sortie stays inside this long
SL_LOG_S = 20              # the same "no sortie" reason is logged at most this often
SL_SQUARE_M = 150.0        # own foot this near the square ...
SL_COLLAPSE = 0.4          # ... routing at least this share: the city fight collapses
SL_MELEE_M = 35.0          # a rider this near an enemy is in melee (no sortie)
CAV_K = 2.0                # per-man value factor of cavalry (horse mass and charge)
SPEAR_K = 2.0              # spear or pike foot against cavalry
TIRED_K = 0.1              # strength lost per fatigue level (old formula, SALLY_STR1_ON off)
SALLY_STR1_ON = True       # B-T06-2 fix 12.12.: the sally strength is the STR1 strength (tac.power), not an own formula
MISSILE_FOOT, MISSILES = ("missile_inf", "javelin_inf"), ("missile_inf", "javelin_inf", "missile_cav")
LBL = "Sally: "
dist, pos = STR.dist, STR.pos


_sc = CD._sc


def _mem(tac):
    if getattr(tac, "_sally", None) is None:   # rec: uid -> ride; grp: tid -> sortie; bad: uid -> no sortie before
        tac._sally = {"rec": {}, "grp": {}, "bad": {}, "said": {}, "next": -1, "g": {}}
    return tac._sally


from twai_unitq import alive_get0 as _alive


speed = STR.Spread.speed
is_cav = lambda tac, u: _sc().is_foe_cav(tac, u)   # noqa: E731


def str1_on(tac):
    """B-T06-2 fix 12.12. (owner rule STR1 07.12.: every ratio from men, fatigue, morale and stats): True when the
    strength comes from tac.power (twai_strength.unit_value). Off, no power or a stub without it: the old formula."""
    try:
        SM = __import__("twai_strength")
        return bool(SALLY_STR1_ON and SM.STR1_ON and SM.STR1_GLOBAL_ON and callable(getattr(tac, "power", None)))
    except Exception:  # noqa
        return False


def value(tac, u, own=False):
    """Combat strength: STR1 (tac.power: stats, men, DeI fatigue table, morale, rider share) with SALLY_STR1_ON; else
    men x (melee attack + defence + charge / 2) x hp / 70 x (1 + armour / 100), cavalry x CAV_K, own x (1 - TIRED_K x
    fatigue level). An enemy spear or pike (against cavalry) x SPEAR_K in both."""
    if str1_on(tac):
        return float(tac.power(u)) * (1.0 if own else (SPEAR_K if CA.is_spear(tac, u) else 1.0))
    d, fat = tac.db.get(u["type"]) or {}, getattr(tac, "fatigue", None)
    v = (d.get("melee_attack") or 8) + (d.get("melee_defence") or 8) + 0.5 * (d.get("charge") or 15)
    v *= u["men"] * (d.get("hp") or 70) / 70.0 * (1.0 + (d.get("armour") or 20) / 100.0) * (CAV_K if is_cav(tac, u) else 1.0)
    if own:
        return v * max(0.3, 1.0 - TIRED_K * (((fat.level(u["id"]) if fat is not None else None) or 0.0)))
    return v * (SPEAR_K if CA.is_spear(tac, u) else 1.0)


def outside(tac, st, sure=True):
    """Enemies outside the walls on the ground that fight (sure: on a walkable cell, else all not inside: threats)."""
    return [e for e in st["units"] if e["side"] == "E" and _alive(e) and e.get("visible") is not False
            and e.get("kind") != "ship" and tac.elevated(e) is not True
            and (tac.outside_sure(e["x"], e["z"]) if sure else tac.city.is_inside(e["x"], e["z"]) is not True)]


def kind_of(tac, e):
    """(priority, words) of a sortie target or None."""
    k = 0 if tac.is_general(e) else (1 if tac.foe_role(e) in MISSILES else (2 if e["men"] <= SL_SMALL_MEN else None))
    return None if k is None else (k, ("the enemy general", "skirmishers", "a small unit")[k])


def est(tac, st, riders, t, t_fight, own):
    """(ratio, joiners): own riders against t plus outside enemies there before the fight ends (free cavalry within
    SL_CAV_M always)."""
    join = []
    for e in outside(tac, st, False):
        d = dist(pos(e), pos(t))
        if e["id"] == t["id"] or _sc().pinners(tac, own, e):
            continue
        if (is_cav(tac, e) and d <= SL_CAV_M and tac.is_free_cav(e, own)) or d / max(0.5, speed(tac, e)) <= t_fight:
            join.append(e)
    foe = value(tac, t) + sum(value(tac, e) for e in join)
    mine = sum(value(tac, u, True) for u in riders)
    return (mine / foe if foe > 0 else 99.0), join


def collapse(tac, st):
    """The city fight is on the verge of collapse: hopeless, or the square is the front and own foot there routs."""
    if getattr(tac, "hopeless", False):
        return "the battle is hopeless"
    fr, c = CD.front(tac), tac.city
    if fr is None or not fr[2]:
        return None
    ft = [u for u in st["units"] if u["side"] == "A" and u.get("men", 0) > 0 and u.get("kind") != "ship"
          and not is_cav(tac, u) and dist(pos(u), tuple(c.plaza)) <= SL_SQUARE_M]
    if ft and sum(1 for u in ft if u.get("routing")) >= SL_COLLAPSE * len(ft):
        return "own foot at the square routs"
    return None


def inside_work(tac, st, own, riders):
    """(rider id, target id) of street work inside worth more than a sortie to a non-general, or None."""
    sc = getattr(tac, "_streetcav", None) or {}
    for uid, r in sorted((sc.get("rec") or {}).items()):
        if r.get("ph") in ("ride", "fight", "out") and r.get("tid"):
            return uid, r["tid"]
    mod = sys.modules.get(type(tac).__module__)
    if not riders or not getattr(mod, "STREETCAV_ON", True):
        return None
    fr, pins, now = CD.front(tac), (getattr(tac, "_cavdef", None) or {}).get("pin", {}), st["tick"]
    for e, _p in _sc().targets(tac, st, own):
        if CD.CD_ON and fr is not None and dist(pos(e), fr[0]) > CD.CD_FRONT_M:
            continue
        if CD.CD_ON and CA.is_spear(tac, e) and (e["id"] not in pins or now - pins[e["id"]][0] < CA.CA_PIN_S):
            continue
        return min(riders, key=lambda u: dist(pos(u), pos(e)))["id"], e["id"]
    return None


def free_riders(tac, st, m, general):
    """Own riders fit for a sortie (SN3a rider rules: men, fatigue, inside, no sally or directive), not in melee."""
    SC, now = _sc(), st["tick"]
    busy = {uid for uid, r in ((getattr(tac, "_streetcav", None) or {}).get("rec") or {}).items()
            if r.get("ph") in ("ride", "fight", "out")}
    en = [e for e in st["units"] if e["side"] == "E" and _alive(e)]
    return [u for u in tac.own(st) if SC.rider_ok(tac, st, u) and u["id"] not in m["rec"]
            and m["bad"].get(u["id"], -1) <= now and u["id"] not in (getattr(tac, "hands_off", None) or ())
            and (general or u["id"] not in busy) and not any(dist(pos(u), pos(e)) <= SL_MELEE_M for e in en)]


def gate_blocked(tac, st, g):
    pts = [tuple(g["pos"])] + ([tuple(g["outside"])] if g.get("outside") else [])
    for e in st["units"]:
        if e["side"] == "E" and _alive(e) and e.get("kind") != "ship" and not is_cav(tac, e) \
                and any(dist(pos(e), p) <= SL_GATE_BLOCK_M for p in pts):
            return e["id"]
    return None


def way_out(tac, u, g):
    """Knots from u through gate g to its outside point: street knots to the inner spot, inner spot, gate, outside."""
    c = tac.city
    inner = tuple(tac.inner_spot(g, SL_GATE_IN_M))
    K = []
    try:
        _k, src = _sc()._src(c, pos(u))
        n = c.node_at(inner[0], inner[1], near_m=120.0)
        res = STR.path(c, src, n) if src and n is not None else None
        if res and res[1]:
            K = [tuple(p) for p in RT.knots(c, res[1], None)]
    except Exception:  # noqa  (no street net: straight to the gate)
        K = []
    K += [inner, tuple(g["pos"]), tuple(g["outside"] or g["pos"])]
    return [p for i, p in enumerate(K) if i == len(K) - 1 or dist(p, K[i + 1]) >= SL_GAP_M]


def _say(tac, m, now, key, text):
    if now - m["said"].get(key, -999) >= SL_LOG_S:
        m["said"][key] = now
        tac.log(LBL + text)


def plan(tac, st, m):
    """Look for one new sortie: the best target, the gate, the riders. Logs why not (rate limited)."""
    now, own = st["tick"], tac.own(st)
    cands = sorted([(kind_of(tac, e), e) for e in outside(tac, st) if kind_of(tac, e)],
                   key=lambda x: (x[0][0], dist(pos(x[1]), tuple(tac.city.plaza))))
    col = collapse(tac, st)
    for (prio, words), t in cands:
        nm = "%s (%s)" % (t["id"], words)
        if col:
            _say(tac, m, now, t["id"], "no sortie to %s: %s, all stay inside" % (nm, col))
            return
        riders = free_riders(tac, st, m, prio == 0)
        if not riders:
            return
        sd = getattr(sys.modules.get("twai_stayin"), "gate", lambda _t: None)(tac)   # SD1: owner rule W1a decides
        esc = [e for e in outside(tac, st, False) if e["id"] != t["id"] and tac.foe_role(e) not in MISSILE_FOOT
               and dist(pos(e), pos(t)) <= SL_ISO_M]
        if esc and not (sd and prio == 0):   # SD1 on: W1a replaces "the general alone" (sortie_veto below)
            e = min(esc, key=lambda x: dist(pos(x), pos(t)))
            _say(tac, m, now, t["id"], "no sortie to %s: not alone (%s within %.0f m)" % (nm, e["id"], dist(pos(e), pos(t))))
            continue
        if prio > 0:
            w = inside_work(tac, st, own, riders)
            if w:
                _say(tac, m, now, t["id"], "no sortie to %s: inside %s has a rear target %s" % (nm, w[0], w[1]))
                continue
        free_g = [g for g in tac.city.gates if g.get("outside") and not gate_blocked(tac, st, g)]
        if not free_g:
            _say(tac, m, now, t["id"], "no sortie to %s: every gate is blocked by enemy foot" % nm)
            continue
        ways = []
        for u in riders:
            for g in free_g:
                K = way_out(tac, u, g)
                L = dist(pos(u), K[0]) + sum(dist(K[i], K[i + 1]) for i in range(len(K) - 1)) + dist(K[-1], pos(t))
                ways.append((L, u["id"], g["name"], u, g, K))
        ways.sort(key=lambda w: w[:3])
        gate = ways[0][4]
        team, need = [], SL_WIN_GEN if prio == 0 else SL_WIN_RATIO
        need_old = need
        need = _bar(tac, st, ways[0][3], t, own, need_old)   # KU1 fix 15.12.: KU1's bar (live) for the lead rider, else the constant
        ratio, join, total, L = 0.0, [], 0.0, 0.0
        for w in [w for w in ways if w[4] is gate][:SL_MAX_RIDERS]:
            team.append(w)
            L = max(x[0] for x in team)
            spd = min(speed(tac, x[3]) for x in team)
            t_out = L / max(1.0, spd)
            ratio, join = est(tac, st, [x[3] for x in team], t, t_out + SL_KILL_S + 30.0 / need, own)
            total = 2.0 * t_out + SL_KILL_S + 30.0 / max(ratio, 0.1)
            if ratio >= need and not (sd and prio == 0 and sd.sortie_veto(tac, st, t, [x[3] for x in team], False)):
                break
        _ku1(tac, st, team[0][3], t, ratio, ratio >= need, need_old, own, ratio >= need_old)   # W2.1 / KU1 fix: used, old
        if ratio < need:
            _say(tac, m, now, t["id"], "no sortie to %s: ratio %.1f (%.1f needed) with %s%s" % (
                nm, ratio, need, ", ".join(x[1] for x in team),
                (", %s joins" % ", ".join(e["id"] for e in join)) if join else ""))
            continue
        if total > SL_TIME_S:
            _say(tac, m, now, t["id"], "no sortie to %s: too far (%.0f s, %.0f s allowed)" % (nm, total, SL_TIME_S))
            continue
        if sd and sd.sortie_veto(tac, st, t, [x[3] for x in team]):
            continue   # SD1 (owner 19.11. W1): out only on the W1a general hunt, measured with the real team
        launch(tac, st, m, t, words, gate, team, ratio, join, L)
        return


def _bar(tac, st, u, t, own, old, keep=False):
    """The ratio bar of a sortie: the constant old, or (KU1 fix 15.12., KU_SL_ON, twai_judge live) T of the goal for the
    kind of u against t (keep: T - KU1_HYST, the running sortie)."""
    KU = __import__("twai_judge")
    if not KU.is_live(KU_SL_ON):
        return old
    return KU.bar(tac, KU.kind_of(tac, st, u, t, False, own), keep=keep, old=old, on=KU_SL_ON)


def _ku1(tac, st, u, t, ratio, go, need, own, old_go=None):
    """W2.1 KU1 shadow: the lead rider of the sortie team against its target with SL's own ratio, its ratio gate (the
    SD1 veto and the time limit stay SL's) and its threshold. Shadow: changes nothing. KU1 fix 15.12.: live, it counts
    the answer used (KU1's bar) beside the old one (old_go: the constant's)."""
    try:
        KU = __import__("twai_judge")
        KU.record(tac, st, "SL", u, t, KU.kind_of(tac, st, u, t, False, own), ratio, go,
                  go if old_go is None or not KU.is_live(KU_SL_ON) else old_go, need, on=KU_SL_ON)
    except Exception as e:  # noqa: BLE001
        __import__("twai_diag").swallow(getattr(tac, "log", None), "KU1", e)


def launch(tac, st, m, t, words, gate, team, ratio, join, L):
    now = st["tick"]
    ids = [x[1] for x in team]
    m["grp"][t["id"]] = {"uids": ids, "men0": sum(x[3]["men"] for x in team), "t0": now, "gate": gate["name"],
                         "need": ratio}
    for x in team:
        m["rec"][x[1]] = {"tid": t["id"], "knots": x[5], "k": 0, "ph": "out"}
        tac.sally.add(x[1])
    tac.log(LBL + "%s ride out by %s to %s %s (%s, %.0f m, ratio %.1f)" % (
        ", ".join(ids), gate["name"], words, t["id"],
        ("alone" if not join else "%s may join" % ", ".join(e["id"] for e in join)), L, ratio))


def _move(uid, p):
    return {"name": "Sally %s" % uid, "units": [uid], "task": "move", "to": [p[0], p[1]], "shape": "free",
            "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "run": True, "free_form": True}


def _attack(uid, tid):
    return {"name": "Sally %s" % uid, "units": [uid], "task": "attack", "target": tid, "run": True,
            "on_target_lost": "halt"}


def _end(tac, m, uid, now):
    m["rec"].pop(uid, None)
    m["bad"][uid] = now + SL_RETRY_S
    if uid in getattr(tac, "sally", ()) and uid not in getattr(tac, "directives", {}):
        tac.sally.discard(uid)
    for tid, g in list(m["grp"].items()):
        g["uids"] = [x for x in g["uids"] if x != uid]
        if not g["uids"]:
            m["grp"].pop(tid, None)


def back(tac, st, m, tid, text):
    """All riders of the sortie on tid ride back: the passed knots in reverse, then the safe knot (or the square)."""
    g = m["grp"].get(tid)
    if g is None or g.get("back"):
        return
    g["back"] = True
    by, en, kn = st["by_id"], CD.enemies(st), None
    for uid in g["uids"]:
        r, u = m["rec"].get(uid), by.get(uid)
        if r is None or u is None:
            continue
        p, kn = CD.safe_knot(tac, st, u, [e for e in en if tac.city.is_inside(e["x"], e["z"]) is True])
        p = tuple(p) if p is not None else tuple(tac.city.plaza)
        r.update(ph="back", knots=list(reversed(r["knots"][:max(1, r["k"])])) + [p], k=0, home=kn, tb=st["tick"])
    where = ("knot %d" % kn) if kn is not None else "the square"
    tac.log(LBL + text.replace("{who}", ", ".join(g["uids"])).replace("{where}", where))


def check(tac, st, m, tid, g, own):
    """Abort and success checks of one sortie out there."""
    by = st["by_id"]
    us = [by[x] for x in g["uids"] if _alive(by.get(x))]
    t = by.get(tid)
    if not _alive(t):
        return back(tac, st, m, tid, "%s killed/routed, {who} back to {where}" % tid)
    col = collapse(tac, st)
    if col:
        return back(tac, st, m, tid, "{who} aborts: %s, back to {where}" % col)
    men = sum(u["men"] for u in us)
    if men < (1.0 - SL_LOSS_MAX) * g["men0"]:
        return back(tac, st, m, tid, "{who} aborts: losses %.0f %%, back to {where}" % (100.0 * (1 - men / float(g["men0"]))))
    for u in us:
        for e in outside(tac, st, False):
            if e["id"] == tid:
                continue
            d = dist(pos(u), pos(e))
            if is_cav(tac, e) and d <= SL_ABORT_CAV_M and tac.is_free_cav(e, own):
                return back(tac, st, m, tid, "{who} aborts: enemy cavalry %s closes (%.0f m), back to {where}" % (e["id"], d))
            if CA.is_spear(tac, e) and d <= SL_ABORT_SPEAR_M and not _sc().pinners(tac, own, e):
                return back(tac, st, m, tid, "{who} aborts: enemy spear %s closes (%.0f m), back to {where}" % (e["id"], d))
    ratio, _j = est(tac, st, us, t, 0.0, own) if us else (0.0, [])
    if ratio < (_bar(tac, st, us[0], t, own, SL_ABORT_RATIO, True) if us else SL_ABORT_RATIO):   # KU1 fix 15.12.: T - KU1_HYST live
        return back(tac, st, m, tid, "{who} aborts: win estimate %.1f against %s, back to {where}" % (ratio, tid))
    if st["tick"] - g["t0"] > 1.5 * SL_TIME_S:
        return back(tac, st, m, tid, "{who} aborts: the sortie takes too long, back to {where}")


def order(tac, st, m, uid, r):
    """The order of one rider: next knot, the attack (a spear from its side or rear, SN4b points), the way back."""
    u, t, now = st["by_id"][uid], st["by_id"].get(r["tid"]), st["tick"]
    K = r["knots"]
    while r["k"] < len(K) and dist(pos(u), K[r["k"]]) <= RT.Walker.arrive_m(speed(tac, u)):
        r["k"] += 1
    if r["ph"] == "back":
        if r["k"] < len(K) and now - r["tb"] <= SL_BACK_S:
            return _move(uid, K[r["k"]])
        where = ("knot %d" % r["home"]) if r.get("home") is not None else "the square"
        tac.log(LBL + ("%s is back inside at %s" % (uid, where) if r["k"] >= len(K) else
                       "%s ends its way back after %d s (stuck), old orders" % (uid, SL_BACK_S)))
        _end(tac, m, uid, now)
        return None
    if r["ph"] == "out" and r["k"] < len(K):
        return _move(uid, K[r["k"]])
    r["ph"] = "fight"
    if t is not None and CA.is_spear(tac, t) and dist(pos(u), pos(t)) > _sc().SC_HIT_M:
        b = math.degrees(math.atan2(u["x"] - t["x"], u["z"] - t["z"]))
        off = abs((b - t.get("bearing", 0.0) + 180.0) % 360.0 - 180.0)   # 0: straight in front of the spear
        if off < CA.CA_SIDE_DEG:   # SN4b points: round by its side, then from its rear
            return _move(uid, CA.side_pt(t, pos(u)) if off < 45.0 else CA.rear_pt(t))
    return _attack(uid, r["tid"])


def _step(tac, st):
    m, now = _mem(tac), st["tick"]
    own, by = tac.own(st), st["by_id"]
    dirs = getattr(tac, "directives", {}) or {}
    for uid in list(m["rec"]):
        u, d = by.get(uid), dirs.get(uid)
        if not _alive(u):
            tac.log(LBL + "%s is lost on the sortie" % uid)
            _end(tac, m, uid, now)
        elif d and len(d) > 1 and d[1] is not None and d[1] >= now:
            tac.log(LBL + "%s follows Claude's directive, sortie ended" % uid)
            _end(tac, m, uid, now)
    for tid, g in list(m["grp"].items()):
        if not g.get("back"):
            check(tac, st, m, tid, g, own)
    if not m["grp"] and now >= m["next"]:
        m["next"] = now + SL_PLAN_S
        plan(tac, st, m)
    out = {}
    for uid, r in list(m["rec"].items()):
        o = order(tac, st, m, uid, r)
        if o is not None:
            out[uid] = o
    for uid in m["rec"]:
        tac.sally.add(uid)
    return out


def groups(tac, st, foes, groups, used):
    """Hook 1 (twai_tactics.siege_finish, before SN3a): the sortie orders of this tick; the riders go back into tac.sally
    and into used, their old orders are dropped. The orders themselves are appended by after() (past the filter)."""
    m = _mem(tac)
    try:
        m["g"] = _step(tac, st)
    except Exception as ex:                    # never break the siege defence
        tac.log(LBL + "error %r, old orders" % (ex,))
        m["g"] = {}
        return groups
    if not m["g"]:
        return groups
    used |= set(m["g"])
    out = [dict(g, units=[x for x in g["units"] if x not in m["g"]]) for g in groups]
    return [g for g in out if g["units"]]


def after(tac, groups):
    """Hook 2 (twai_tactics.siege_finish, after siege_filter): the sortie orders replace whatever holds the riders."""
    mine = _mem(tac).get("g") or {}
    if not mine:
        return groups
    out = [dict(g, units=[x for x in g["units"] if x not in mine]) for g in groups]
    return [g for g in out if g["units"]] + list(mine.values())
