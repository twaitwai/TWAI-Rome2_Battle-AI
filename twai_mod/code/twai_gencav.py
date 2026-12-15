"""twai_gencav.py - GH4 (owner decision 30.11., option b): his lone general with his riders joining: a won cavalry
fight, only when the flanks our riders leave are covered in time and his foot cannot close a trap.

Why: game test 20261130_151845 battle 1: his general E1.1 stood alone about 400 m from his foot; his riders E1.5 and
E1.6 reach him as fast as our riders, so GH3 refuses the mass (his help comes before the fight is over). Owner: then
take the riders off their line tasks and fight his general and his riders together, but only when the whole move is
clearly sound: the cavalry fight is won, the flanks are covered in time, no trap at the fight spot. Hunting his
general is never a must.

Rule (switch GH4_ON; hooks in twai_genmass._new after a GH3 refusal, twai_genmass._run and _stop, twai_convexline
_apply for the ring request):
1. Case: his general is far from his foot (no foot unit of his within GH4_FOOT_M of him). Riders: GH2's candidates
   (twai_genmass.mass_riders: not routing, not in melee, no VIS1e/VIS1c/SEEK1 job, no directive or PT1 lock, may be
   taken by GH2: line tasks such as hammer, wing, MC1 cover are taken), at least as fast as him, with a way that
   passes no spear front (twai_genmass.approach).
2. The fight: all those riders against his general, his escort within DD2G_ESCORT_M and every free rider of his that
   reaches him before our contact plus the fight (DD2.t_fight, iterated until the group holds). Won: the value
   (twai_detailstrike.value, gangpower, as GH2 and DD2) at least the GH2 need (DD2_FOOT_R, DD2_SPEAR_R with a spear
   in his group). Our general joins only at max(need, CMD4_GEN_R) with him; else the riders alone must win.
3. Trap: a foot unit of his (not in melee) reaches the fight spot (his general) before contact plus fight: no.
4. Flanks: for each end of our line 1 (else our foot) the flank point beside it (GH4_FLANK_M outside). Our riders are
   back there at contact + fight + the ride back (the first rider back). A flank is open when his units outside the
   fight (foot or riders, not in melee with ours) reach the flank point earlier, or his units within GH4_NEAR_M of it
   hold a local value of 1.0 or more against our units there. An open flank is no automatic no (owner): TWAI covers
   it with own foot first:
   a. one flank open: the nearest line 2 or reserve foot unit (no missile foot, not in melee, may be taken by GH2)
      that reaches a refused flank spot (the flank point, facing outward) before his first unit there and holds it
      (local value >= GH4_HOLD_R with our foot near the spot) goes there ("GH2 cover <uid>", class task);
   b. both flanks open (his units on two sides), or no unit for a: the ring of FC3 (twai_convexline, request read by
      its _apply) when it can form (FC3_ON, ring phase, FC3_RING_MIN foot), is in place (estimated from the foot
      unit distances to the ring) before his first unit reaches a flank and holds (our foot against every unit of
      his that reaches a flank in time, value >= GH4_HOLD_R);
   c. else no ("flank open and no foot cover (...)").
5. During the strike (every DD2_CHECK_S): a foot unit of his in melee with a member or reaching the fight within
   GH4_FOOT_S, or a cover unit lost: the riders withdraw at a run to a point GH4_BACK_M behind the nearest own foot
   unit (round a spear front by twai_genmass.approach, else the next foot unit), then they are released to their old
   tasks. After the GH2 hold (GH2_HOLD_S) the strike stops under need - DD2_KEEP_D (keep band). GH2_COOL_S after.
Logs "GH4: ..." (the full reasoning in one line at the commit, "no, <reason> (...)", withdraw). Never raises (on an
error: GH3 behaviour). Values chosen by us (owner: decisions left to us); the owner may change them. No import of
twai_tactics.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

GH4_ON = True          # owner 30.11. (option b): new switch on
GH4_FOOT_M = 150.0     # chosen by us: his general is far from his foot when no foot unit of his is this close to him
GH4_FLANK_M = 30.0     # chosen by us: the flank point lies this far outside the end unit of our line
GH4_NEAR_M = 150.0     # chosen by us: his units this close to a flank point press on that flank
GH4_HOLD_R = 1.0       # owner: a covered flank holds at least this local value
GH4_FOOT_S = 15.0      # owner: his foot this close in time to the fight: the riders withdraw
GH4_BACK_M = 30.0      # chosen by us: the withdraw point lies this far behind the nearest own foot unit
GH4_BACK_S = 30        # chosen by us: a withdraw lasts at most this long, then the riders are released
GH4_BACK_DONE_M = 30.0  # a rider this close to its withdraw point is back
GH4_RING_S = 3         # a ring request is fresh this many seconds (FC3 reads it in the same tick)
COVER_ROLES = ("line2", "reserve")
BACK = "GH2 back %s"   # OWNERS row "GH2 " (class task)
COVER = "GH2 cover %s"


from twai_unitq import mod_get as _mod


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


def _names(ids):
    return ", ".join(sorted(ids, key=lambda i: (len(i), i)))


def _foot(tac, e):
    DS = _mod("twai_detailstrike")
    return not DS._rider(tac, e) and not e.get("routing")


def _mem(tac):
    return tac.__dict__.setdefault("_gh4", {"ring": None})


# ---------------------------------------------------------------- pure checks
def fight_group(tac, g, his, own, team, t_in):
    """(group, value, t_fight): his general, his escort and his free riders that reach him by t_in + the fight."""
    DS, GM = _mod("twai_detailstrike"), _mod("twai_genmass")
    grp = GM.group_of(tac, g, his, own, t_in)
    for _i in range(5):
        t_f = DS.t_fight(DS.value(tac, team, grp))
        nxt = GM.group_of(tac, g, his, own, t_in, t_f)
        if {e["id"] for e in nxt} == {e["id"] for e in grp}:
            break
        grp = nxt
    r = DS.value(tac, team, grp)
    return grp, r, DS.t_fight(r)


def trap(tac, g, his, own, grp, t_end):
    """(foot id, eta) of his first foot unit (not in melee, not in the group) that reaches the fight spot before
    t_end, or None."""
    DS, LK = _mod("twai_detailstrike"), _mod("twai_linekeep")
    ids = {e["id"] for e in grp}
    best = None
    for e in his:
        if e["id"] in ids or not _foot(tac, e) or LK.melee(e, own):
            continue
        t = DS._eta(tac, e, _p(g))
        if t < t_end and (best is None or t < best[1]):
            best = (e["id"], t)
    return best


def _line(tac, own, team_ids):
    DS = _mod("twai_detailstrike")
    roles = getattr(tac, "roles", None) or {}
    foot = [u for u in own if u["id"] not in team_ids and not DS._rider(tac, u) and not TRIP.rt(u, "T01-206", "twai_gencav._line")]
    l1 = [u for u in foot if roles.get(u["id"]) == "line1"]
    return l1 or foot, foot


def flanks(tac, g, his, own, team, grp, t_back0):
    """Both flanks of our line while the riders are away: [{"side", "end", "fp", "s", "t_ret", "first" (eta, id) or
    None, "threats" (units that reach fp before t_ret), "near", "open", "why"}]. t_back0: contact plus fight."""
    DS, LK = _mod("twai_detailstrike"), _mod("twai_linekeep")
    tids = {u["id"] for u in team}
    line, foot = _line(tac, own, tids)
    if not line:
        return []
    _fwd, lat = tac.axes()
    a = tuple(tac.anchor)
    proj = sorted(line, key=lambda u: ((u["x"] - a[0]) * lat[0] + (u["z"] - a[1]) * lat[1], u["id"]))
    gids = {e["id"] for e in grp}
    out = [e for e in his if e["id"] not in gids and not e.get("routing") and not LK.melee(e, own)]
    res = []
    for side, end, s in (("left", proj[0], -1.0), ("right", proj[-1], 1.0)):
        off = 0.5 * float(end.get("width") or 30.0) + GH4_FLANK_M
        fp = (end["x"] + lat[0] * s * off, end["z"] + lat[1] * s * off)
        t_ret = min(t_back0 + _d(_p(g), fp) / max(0.5, DS._speed(tac, u)) for u in team)
        etas = sorted((DS._eta(tac, e, fp), e["id"], e) for e in out)
        thr = [x for x in etas if x[0] < t_ret]
        near = [e for e in out if _d(_p(e), fp) <= GH4_NEAR_M]
        f = {"side": side, "end": end, "fp": fp, "s": s, "t_ret": t_ret, "first": etas[0][:2] if etas else None,
             "threats": [x[2] for x in thr], "near": near, "open": False, "why": ""}
        if thr:
            f["open"], f["why"] = True, "%s flank at %s: %s reaches it in %d s, our riders are back in %d s" % (
                side, end["id"], thr[0][1], round(thr[0][0]), round(t_ret))
        elif near:
            ours = [u for u in foot if _d(_p(u), fp) <= GH4_NEAR_M] or [end]
            v = DS.value(tac, ours, near)
            if v < GH4_HOLD_R:
                f["open"], f["why"] = True, "%s flank at %s: his %s press it, local value %.2f under %.1f" % (
                    side, end["id"], _names(e["id"] for e in near), v, GH4_HOLD_R)
        res.append(f)
    return res


def cover_unit(tac, f, own, tids, used, now):
    """(unit, spot, eta, value) of the line 2 or reserve foot unit that covers flank f in time and holds it, or
    (None, reason)."""
    DS, LK, AC = _mod("twai_detailstrike"), _mod("twai_linekeep"), _mod("twai_arbclaim")
    roles = getattr(tac, "roles", None) or {}
    fwd, lat = tac.axes()
    spot = f["fp"]
    first = f["first"][0] if f["first"] else float("inf")
    his_here = list({e["id"]: e for e in f["threats"] + f["near"]}.values())
    _l, foot = _line(tac, own, tids)
    best, why = None, "no line 2 or reserve foot unit free"
    for u in sorted(foot, key=lambda x: (_d(_p(x), spot), x["id"])):
        if roles.get(u["id"]) not in COVER_ROLES or u["id"] in used or DS._missile(tac, u):
            continue
        if LK.melee(u, his_here) or not AC.may_take(tac, u["id"], "GH2", now):
            continue
        t = DS._eta(tac, u, spot)
        if t >= first:
            why = why if best else "%s too late (%d s, his %s in %d s)" % (u["id"], round(t), f["first"][1],
                                                                           round(first))
            continue
        ours = [u] + [x for x in foot if x["id"] != u["id"] and _d(_p(x), spot) <= GH4_NEAR_M]
        v = DS.value(tac, ours, his_here) if his_here else float("inf")
        if v < GH4_HOLD_R:
            why = "%s does not hold (value %.2f)" % (u["id"], v)
            continue
        best = (u, spot, t, v)
        break
    return best if best else (None, why)


def ring_plan(tac, st, own, tids, fl):
    """(t_ring, value) when the FC3 ring can form in time and holds against every unit of his that reaches a flank in
    time, else (None, reason)."""
    DS = _mod("twai_detailstrike")
    FC3 = _mod("twai_convexline")
    if not FC3.FC3_ON or getattr(tac, "phase", None) not in FC3.RING_PHASES:
        return None, "no ring (FC3 off or phase)"
    _l, foot = _line(tac, own, tids)
    foot = [u for u in foot if not DS._missile(tac, u)]
    if len(foot) < FC3.FC3_RING_MIN:
        return None, "no ring (%d foot units, needs %d)" % (len(foot), FC3.FC3_RING_MIN)
    c = (sum(u["x"] for u in foot) / len(foot), sum(u["z"] for u in foot) / len(foot))
    R = max(FC3.FC3_RING_MIN_R, sum(FC3._width(u) + FC3.FC3_RING_GAP_M for u in foot) / (2 * math.pi))
    t_ring = max(abs(_d(_p(u), c) - R) / max(0.5, DS._speed(tac, u)) for u in foot)
    open_ = [f for f in fl if f["open"]]
    first = min((f["first"][0] for f in open_ if f["first"]), default=float("inf"))
    if t_ring >= first:
        return None, "ring too late (%d s, his first in %d s)" % (round(t_ring), round(first))
    his_all = list({e["id"]: e for f in open_ for e in f["threats"] + f["near"]}.values())
    v = DS.value(tac, foot, his_all) if his_all else float("inf")
    if v < GH4_HOLD_R:
        return None, "ring does not hold (value %.2f)" % v
    return (t_ring, v), None


def plan(tac, st, g, cands, his, own, now=0):
    """(team, ways, why, cover) of a GH4 cavalry fight on his general g, or (None, None, reason, None). cover:
    {"units": {uid: [spot, face]}, "ring": bool, "text": str}. Pure check, no orders."""
    DS, GM = _mod("twai_detailstrike"), _mod("twai_genmass")
    gp, vg = _p(g), DS._speed(tac, g)
    foot = min(((_d(_p(e), gp), e["id"]) for e in his if e["id"] != g["id"] and _foot(tac, e)), default=None)
    if foot is not None and foot[0] < GH4_FOOT_M:
        return None, None, "his foot near him (%s %d m)" % (foot[1], round(foot[0])), None
    ways, eta = {}, {}
    for u in cands:
        if DS._speed(tac, u) < vg:
            continue
        a = GM.approach(tac, u, g, his)
        if a is None:
            continue
        ways[u["id"]], eta[u["id"]] = a[0], GM._eta_len(tac, u, a[1])
    riders = [u for u in cands if u["id"] in eta and not DS._gen(tac, u)]
    gens = [u for u in cands if u["id"] in eta and DS._gen(tac, u)]
    if not riders:
        return None, None, "no rider reaches %s" % g["id"], None
    best, note = None, None
    for team, gen in ([(riders + [x], True) for x in gens[:1]] + [(riders, False)]):
        t_in = max(eta[u["id"]] for u in team)
        grp, r, t_f = fight_group(tac, g, his, own, team, t_in)
        need = DS._need(tac, grp, True)
        need_t = max(need, GM._gen_r()) if gen else need
        if r >= need_t:
            best = (team, grp, r, need_t, t_in, t_f)
            break
        note = note or "value %.2f of %s under %.1f against %s" % (r, _names(u["id"] for u in team), need_t,
                                                                   _names(e["id"] for e in grp))
    if best is None:
        return None, None, "fight not won (%s)" % note, None
    team, grp, r, need, t_in, t_f = best
    tr = trap(tac, g, his, own, grp, t_in + t_f)
    if tr is not None:
        return None, None, "trap (%s reaches the fight in %d s, before contact %d s + fight %d s)" % (
            tr[0], round(tr[1]), round(t_in), round(t_f)), None
    tids = {u["id"] for u in team}
    fl = flanks(tac, g, his, own, team, grp, t_in + t_f)
    if not fl and not GM._army_ok(tac, own, his, team, grp):   # no foot line: GH2's army rule (riders are the army)
        return None, None, "the army needs the riders (no foot line; the rest under its ratio without %s)" % _names(
            u["id"] for u in team), None
    cover = {"units": {}, "ring": False, "text": "flanks safe"}
    open_ = [f for f in fl if f["open"]]
    if open_:
        texts, used, miss = [], set(), []
        if len(open_) == 1:
            for f in open_:
                c = cover_unit(tac, f, own, tids, used, now)
                if c[0] is None:
                    miss.append("%s; %s" % (f["why"], c[1]))
                    continue
                u, spot, t, _v = c
                used.add(u["id"])
                face = (spot[0] + f["s"] * 100.0 * tac.axes()[1][0], spot[1] + f["s"] * 100.0 * tac.axes()[1][1])
                cover["units"][u["id"]] = [spot, face]
                texts.append("%s flank covered by %s (in %d s, his nearest %d s)" % (
                    f["side"], u["id"], round(t), round(f["first"][0]) if f["first"] else -1))
        if len(open_) == 2 or miss:
            rp, rwhy = ring_plan(tac, st, own, tids, fl)
            if rp is None:
                return None, None, "flank open and no foot cover (%s; %s)" % (
                    "; ".join(miss) or "; ".join(f["why"] for f in open_), rwhy), None
            cover = {"units": {}, "ring": True, "text": "FC3 ring (in %d s, his nearest %d s, value %.2f)" % (
                round(rp[0]), round(min(f["first"][0] for f in open_ if f["first"])), rp[1])}
        else:
            cover["text"] = "; ".join(texts)
    why = "cover: %s; value %.2f needs %.1f; his fight group %s; contact in %d s, fight %d s; no trap" % (
        cover["text"], r, need, _names(e["id"] for e in grp), round(t_in), round(t_f))
    return team, {u["id"]: ways.get(u["id"]) for u in team}, why, cover


# ---------------------------------------------------------------- hooks
def try_new(tac, m, g, cands, his, own, now):
    """twai_genmass._new hook after a GH3 refusal: (team, ways, why, cover) or (None, None, None, None)."""
    if not GH4_ON or not cands:
        return None, None, None, None
    try:
        team, ways, why, cover = plan(tac, None, g, cands, his, own, now)
        if team is None:
            _mod("twai_genmass")._say(tac, m, ("gh4", g["id"], why.split(" (")[0]), now, "GH4: no, %s" % why)
            return None, None, None, None
        tac.log("GH4: mass on %s with %s; %s" % (g["id"], _names(u["id"] for u in team), why))
        return team, ways, "GH4 cavalry fight", cover
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None, None, None, None


def _err(tac, e):
    if not tac.__dict__.get("_gh4_err"):
        tac.__dict__["_gh4_err"] = True
        tac.log("GH4 error: %s: %s" % (type(e).__name__, e))


def ring_req(tac, now):
    """twai_convexline hook: True while a GH4 strike asks for the FC3 ring."""
    if not GH4_ON:
        return False
    r = (tac.__dict__.get("_gh4") or {}).get("ring")
    return r is not None and 0 <= now - r <= GH4_RING_S


def stop(tac, job):
    """twai_genmass._stop hook: releases the GH4 cover units and the ring request."""
    if not job or not job.get("gh4"):
        return
    AC = _mod("twai_arbclaim")
    for uid in (job.get("cover") or {}).get("units") or {}:
        try:
            c = AC.claim_of(tac, uid)
            if c and c.get("src") == "GH2":
                AC.release(tac, uid)
        except Exception:  # noqa: BLE001
            pass
    _mem(tac)["ring"] = None


def _home(tac, u, his, own, tids):
    """[way point, home] of a withdraw: behind the nearest own foot unit, round a spear front; None: no safe way."""
    GM = _mod("twai_genmass")
    fwd, _lat = tac.axes()
    _l1, foot = _line(tac, own, tids)
    for f in sorted(foot, key=lambda x: (_d(_p(x), _p(u)), x["id"])):
        h = (f["x"] - fwd[0] * GH4_BACK_M, f["z"] - fwd[1] * GH4_BACK_M)
        a = GM.approach(tac, u, {"id": "_home", "x": h[0], "z": h[1]}, his)
        if a is not None:
            return [a[0], h] if a[0] is not None else [h]
    return None


def run(tac, st, groups, foes, m, job, team, g, his, own, now):
    """twai_genmass._run hook for a GH4 job (team: its riders still in it). True when GH4 handled the tick."""
    if not GH4_ON or not job.get("gh4"):
        return False
    try:
        _run(tac, st, groups, foes, m, job, team, g, his, own, now)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        _mod("twai_genmass")._stop(tac, m, "GH4 error", now)
    return True


def cover_orders(tac, groups, job, own, now):
    """The cover units' refused flank orders and the ring request; the lost cover units' ids."""
    AC = _mod("twai_arbclaim")
    cov = job.get("cover") or {}
    if cov.get("ring"):
        _mem(tac)["ring"] = now
    by = {u["id"]: u for u in own}
    lost = []
    for uid, (spot, face) in (cov.get("units") or {}).items():
        if uid not in by or not AC.may_take(tac, uid, "GH2", now):
            lost.append(uid)
            continue
        gr = {"name": COVER % uid, "units": [], "task": "move", "to": [spot[0], spot[1]], "shape": "free",
              "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}], "face": [face[0], face[1]], "run": True}
        AC.take(tac, groups, uid, gr, "GH2", "GH4 covers the flank our riders left", now)
        tac.notes[uid] = "GH4: covers the flank while the riders strike his general"
    return lost


def _run(tac, st, groups, foes, m, job, team, g, his, own, now):
    DS, GM, LK = _mod("twai_detailstrike"), _mod("twai_genmass"), _mod("twai_linekeep")
    lost = cover_orders(tac, groups, job, own, now)
    if job.get("back"):
        _back_orders(tac, groups, m, job, team, now)
        return
    tids = {u["id"] for u in team}
    gp = _p(g)
    if now - job["check"] >= DS.DD2_CHECK_S or lost:
        job["check"] = now
        why = "cover %s lost" % _names(lost) if lost else None
        for e in his:
            if why or not _foot(tac, e):
                continue
            if any(LK.melee(u, [e]) for u in team):
                why = "%s fights a rider of ours" % e["id"]
                break
            t = DS._eta(tac, e, gp)
            if t <= GH4_FOOT_S:
                why = "%s reaches the fight in %d s" % (e["id"], round(t))
                break
        if why:
            job["back"] = {"t0": now, "pts": {}}
            for u in team:
                job["back"]["pts"][u["id"]] = _home(tac, u, his, own, tids) or [tuple(tac.anchor)]
            tac.log("GH4: withdraw (%s): %s ride back to our line" % (why, _names(tids)))
            _back_orders(tac, groups, m, job, team, now)
            return
        if now - job["t0"] >= GM.GH2_HOLD_S:
            t_in = min(DS._eta(tac, u, gp) for u in team)
            grp, r, _t = fight_group(tac, g, his, own, team, t_in)
            need = DS._need(tac, grp, True)
            if r < need - DS.DD2_KEEP_D:
                GM._stop(tac, m, "GH4 fight value %.2f under %.1f" % (r, need - DS.DD2_KEEP_D), now)
                return
    GM._orders(tac, groups, job, [u for u in team if not LK.melee(u, foes)], g, his, now)


def _back_orders(tac, groups, m, job, team, now):
    GM, AC = _mod("twai_genmass"), _mod("twai_arbclaim")
    b = job["back"]
    left = []
    for u in team:
        pts = b["pts"].get(u["id"]) or []
        while len(pts) > 1 and _d(_p(u), pts[0]) <= GM.GH2_WP_M:
            pts.pop(0)
        if not pts or (len(pts) == 1 and _d(_p(u), pts[0]) <= GH4_BACK_DONE_M):
            continue
        left.append(u["id"])
        w = pts[0]
        gr = {"name": BACK % u["id"], "units": [], "task": "move", "to": [w[0], w[1]], "shape": "free",
              "positions": [{"unit": u["id"], "x": w[0], "z": w[1]}], "run": True}
        AC.take(tac, groups, u["id"], gr, GM.SRC, "GH4 withdraw to our line", now)
        tac.notes[u["id"]] = "GH4: withdraws to our line"
    if not left or now - b["t0"] >= GH4_BACK_S:
        GM._stop(tac, m, "GH4 riders back at our line", now)
