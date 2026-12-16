"""twai_genmass.py - GH2 (owner 30.11.): all free riders mass on his far general; the general joins at CMD4_GEN_R.

Why: game test 20261130_000308 battle 1: his general E1.1 stood far away with at most one escort and was never
attacked. JG1 sent one javelin rider and dropped the hunt every few seconds, DD2 took idle melee riders one by one
and found "ratio 0.52 under 1.5". Owner: all riders together, our general included, had a massive cavalry superiority.

Rule (plain field battle only: twai_detailstrike.plain, as DD2 and TWO1; phases hold, advance, engage; late pass
after DD2, before WR1 and ESC1; switch GH2_ON):
- His group: his general (visible, alive, not routing), his units within DD2G_ESCORT_M of him (the escort, no count
  limit: the ratio decides) and his free riders (not in melee) that reach his spot before our riders do, and then
  also those that reach it before the fight is over (DD2.t_fight).
- Our mass: every own rider (melee, shock, missile riders, chariots: twai_detailstrike._rider) that is not routing,
  has DD2_MEN_SHARE of its start men, is not in melee, has no VIS1e, VIS1c or SEEK1 job (DD2.busy_riders), no
  directive, no retreat or withdraw, no PT1 lock, may be taken by GH2 (twai_arbclaim.may_take: class task, over JG1,
  CMD4 and the role defaults, not over emergencies, directives, plan tasks or a running DD2 detail strike), is at
  least as fast as him and has a way that passes no spear, hoplite or pike front (DD2.spear_front): else a way round
  beside and behind that unit (GH2_ROUND_PAD_M, GH2_BEHIND_M), else it stays. Riders of a DD2 strike on the same
  general join (DD2's strike stops). Riders are added nearest first while the rest of our army still holds
  min(1.0, our ratio now) against the rest of his (DD2's "army needs them"). Our general joins only when the ratio
  with him reaches max(need, twai_cmdcav.CMD4_GEN_R): the general's own ratio rule (CMD4, JG1).
- Commit: ratio (twai_detailstrike.value) at least DD2_FOOT_R, DD2_SPEAR_R with a spear, hoplite or pike in his group;
  he is far: not in melee and no unit of his within GH2_FIGHT_M of him in melee with ours; his help (any other unit)
  comes after our contact plus the fight (DD2.plan help_t: the riders that arrive too late are dropped, farthest
  first). No flat reach cap.
- Keep: at least GH2_HOLD_S; after that every DD2_CHECK_S it stops when the ratio of the riders still in it drops
  under need - DD2_KEEP_D, real help comes or every rider is slower than him. It stops at once when he dies, routs or
  is out of sight, or the battle is no plain field step any more. After a stop GH2_COOL_S before a new commit on him.
- Orders: group "GH2 mass on <gen>" attack at a run (class task through twai_arbclaim.take; twai_arbiter OWNERS row
  "GH2 "); a rider whose straight ride passes a spear front first rides "GH2 round <id> <gen>" to its way point.
  A rider in melee keeps fighting (no new order) and stays in the mass.
Log "GH2: ..." (commit, keep every GH2_SAY_S, stop, "not committed (reason)" every GH2_SAY_S per reason).
GH3 (game test 20261130_151845 battle 1, switch GH3_ON): his group is his general, his escort within DD2G_ESCORT_M
and only his free riders that reach him by our contact (t_in). Riders that come later are help only (no fight-time
member: low ratio -> long fight -> more members was a loop). The help test is measured at his position (not at the
group centre, which his far riders pulled toward his army). Each rider dropped by the help test is logged with its
reason ("GH3: ... drops A1.4 ...").
Never raises. No import of twai_tactics. Values chosen by us (owner: decisions left to us); the owner may change them.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

GH2_ON = True            # owner 30.11.: new switch on (he turns it off if his game test shows a problem)
GH3_ON = True            # GH3 (game test 151845 B1): group only by contact, later riders are help, help at his spot
GH2_HOLD_S = 15          # chosen by us (brief): a committed mass holds at least this long (no flip-flop)
GH2_COOL_S = 15          # chosen by us: after a stop no new commit on the same general for this long
GH2_FIGHT_M = 150.0      # chosen by us: his general is "far" when no unit of his this close to him is in melee
GH2_ROUND_PAD_M = 20.0   # chosen by us: a way round passes a spear unit this much wider than DD2_LANE_M + half width
GH2_BEHIND_M = 40.0      # chosen by us: ... and this far behind its front
GH2_WP_M = 30.0          # a rider this close to its way point attacks straight
GH2_SAY_S = 30           # a repeated line at most this often (per reason)
SRC = "GH2"
NAME = "GH2 mass on %s"
ROUND = "GH2 round %s %s"


from twai_unitq import mod_get as _mod


def _DS():
    return _mod("twai_detailstrike")


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


from twai_unitq import ids_sorted as _names
from twai_unitq import say_every as _say_every   # P2b B say
from twai_unitq import mem_tick as _mem_tick   # P2b B mem


def _mem(tac, now):
    return _mem_tick(tac, "_gh2", now, lambda: {"tick": None, "job": None, "said": {}, "cool": {}})


def _say(tac, m, key, now, text):
    _say_every(tac, m, key, now, text, GH2_SAY_S)


def _gen_r():
    try:
        return float(_mod("twai_cmdcav").CMD4_GEN_R)
    except Exception:  # noqa: BLE001
        return 2.0


# ---------------------------------------------------------------- pure-ish helpers
def approach(tac, u, g, his):
    """(way point or None, path length) of rider u to his general g, or None when every way passes a spear, hoplite or
    pike front. Straight when DD2.spear_front finds none; else beside and behind that unit, the rider's side first."""
    DS = _DS()
    s = DS.spear_front(tac, u, g, his)
    if s is None:
        return None, _d(_p(u), _p(g))
    f = None
    try:
        f = _mod("twai_faceguard")._vec(s.get("bearing")) if s.get("bearing") is not None else None
    except Exception:  # noqa: BLE001
        f = None
    if f is None:
        f = DS._unit(u["x"] - s["x"], u["z"] - s["z"]) or (0.0, 1.0)
    lat = (-f[1], f[0])
    off = DS.DD2_LANE_M + 0.5 * float(s.get("width") or 30.0) + GH2_ROUND_PAD_M
    side0 = 1 if (u["x"] - s["x"]) * lat[0] + (u["z"] - s["z"]) * lat[1] >= 0 else -1
    for side in (side0, -side0):
        w = (s["x"] + lat[0] * side * off - f[0] * GH2_BEHIND_M, s["z"] + lat[1] * side * off - f[1] * GH2_BEHIND_M)
        wu = {"id": u["id"], "x": w[0], "z": w[1]}
        if DS.spear_front(tac, u, {"id": "_wp", "x": w[0], "z": w[1]}, his) is None \
                and DS.spear_front(tac, wu, g, his) is None:
            return w, _d(_p(u), w) + _d(w, _p(g))
    return None


def _eta_len(tac, u, length):
    DS = _DS()
    return max(0.0, length - DS.DD2_CONTACT_M) / max(0.5, DS._speed(tac, u))


def his_general(tac, his):
    """His generals (alive, not routing, not hidden), the x1.1 unit first."""
    DS = _DS()
    gs = [e for e in his if DS._gen(tac, e) and e.get("visible") is not False and not e.get("ghost")]
    return sorted(gs, key=lambda e: (not e["id"].endswith("1.1"), e["id"]))


def group_of(tac, g, his, own, t_in, t_f=0.0):
    """His group around g: g, his units within DD2G_ESCORT_M of him, his free riders that reach him by t_in + t_f."""
    DS, LK = _DS(), _mod("twai_linekeep")
    gp = _p(g)
    out = [g] + [e for e in his if e["id"] != g["id"] and _d(_p(e), gp) <= DS.DD2G_ESCORT_M]
    ids = {e["id"] for e in out}
    for e in his:
        if e["id"] in ids or not DS._rider(tac, e) or LK.melee(e, own):
            continue
        if DS._eta(tac, e, gp) <= t_in + t_f:
            out.append(e)
    return out


def far(tac, g, his, own):
    """None when his general is far from the fight, else the reason."""
    LK = _mod("twai_linekeep")
    if LK.melee(g, own):
        return "he is in melee"
    for e in his:
        if e["id"] != g["id"] and _d(_p(e), _p(g)) <= GH2_FIGHT_M and LK.melee(e, own):
            return "near his fighting line (%s in melee %d m from him)" % (e["id"], round(_d(_p(e), _p(g))))
    return None


def mass_riders(tac, st, foes, now, allow=()):
    """Own riders GH2 may take (see the module text; allow: ids of a DD2 strike on the same general)."""
    DS, LK, AC = _DS(), _mod("twai_linekeep"), _mod("twai_arbclaim")
    off = set(getattr(tac, "directives", None) or {}) | set(getattr(tac, "retreating", None) or {}) \
        | set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "hands_off", None) or ()) \
        | DS.busy_riders(tac)
    out = []
    for u in tac.own(st):
        uid = u["id"]
        if uid in off or TRIP.rt(u, "T01-221", "twai_genmass.mass_riders") or not DS._rider(tac, u):
            continue
        if (u.get("men") or 0) < DS.DD2_MEN_SHARE * max(1, (tac.init_men or {}).get(uid) or u.get("men") or 1):
            continue
        if LK.melee(u, foes):
            continue
        try:
            if AC.pt1_locked(tac, uid, st):
                continue
            if uid not in allow and not AC.may_take(tac, uid, SRC, now):
                continue
        except Exception:  # noqa: BLE001
            continue
        out.append(u)
    return out


def _army_ok(tac, own, his, team, grp):
    DS = _DS()
    O = sum(DS._pw(tac, u) for u in own)
    P = _mod("twai_fullarmy").total(tac, his, lambda e: DS._pw(tac, e))   # ARMY1: his full army (snapshot of plan)
    ps, pg = sum(DS._pw(tac, u) for u in team), sum(DS._pw(tac, e) for e in grp)
    if P - pg <= 0 or O <= 0:
        return True
    return (O - ps) / (P - pg) >= min(1.0, O / P) - 1e-9


def plan(tac, st, g, cands, his, own, drops=None):
    """(team, ways, why) of a mass strike on his general g, or (None, None, reason). Pure check, no orders.
    drops (GH3): a list that gets (rider id, reason) of the riders the help test dropped."""
    DS = _DS()
    his = his + _mod("twai_fullarmy").hidden_riders(tac, st, _p(g), lambda e: DS._rider(tac, e), his)   # ARMY1
    gp, vg = _p(g), DS._speed(tac, g)
    ways, eta, why_not = {}, {}, None
    for u in cands:
        if DS._speed(tac, u) < vg:
            why_not = why_not or "%s slower than %s" % (u["id"], g["id"])
            continue
        a = approach(tac, u, g, his)
        if a is None:
            why_not = why_not or "every way of %s passes a spear or pike front" % u["id"]
            continue
        ways[u["id"]], eta[u["id"]] = a[0], _eta_len(tac, u, a[1])
    riders = sorted((u for u in cands if u["id"] in eta and not DS._gen(tac, u)), key=lambda x: (eta[x["id"]], x["id"]))
    gens = [u for u in cands if u["id"] in eta and DS._gen(tac, u)]
    team = []
    for u in riders:   # nearest first while the army keeps enough (DD2 "the army needs them")
        grp0 = group_of(tac, g, his, own, max(eta[x["id"]] for x in team + [u]))
        if _army_ok(tac, own, his, team + [u], grp0):
            team.append(u)
        else:
            why_not = why_not or "the army needs %s" % u["id"]
    d_team = []
    res = _fit(tac, g, team, eta, his, own, d_team)
    need_gen, gen_note = _gen_r(), None
    for gu in gens:   # our general: only at max(need, CMD4_GEN_R) with him
        d_gen = []
        res_g = _fit(tac, g, team + [gu], eta, his, own, d_gen)
        if res_g is None or gu not in res_g[0]:
            continue
        if res_g[1] >= max(res_g[2], need_gen) and _ok(res_g) and _army_ok(tac, own, his, res_g[0], res_g[3]):
            res, d_team = res_g, d_gen
        else:
            gen_note = "our general %s stays (ratio with him %.2f, needs %.1f)" % (
                gu["id"], res_g[1], max(res_g[2], need_gen))
    if drops is not None and GH3_ON:
        drops.extend(d_team)
    if res is None:
        return None, None, gen_note or why_not or "no rider reaches %s" % g["id"]
    team, r, need, grp, t_in, t_f, help_t, helper = res
    tail = "; ".join(x for x in (gen_note, why_not) if x)
    if r < need:
        return None, None, "ratio %.2f under %.1f (%d riders)%s" % (r, need, len(team), "; " + tail if tail else "")
    if not _ok(res):
        return None, None, "his help %sin %d s before the strike is over (contact %d s + fight %d s)%s" % (
            helper + " " if GH3_ON else "", round(help_t), round(t_in), round(t_f), "; " + tail if tail else "")
    rnd = [u["id"] for u in team if ways.get(u["id"]) is not None]
    why = "ratio %.2f, needs %.1f; his group %s; contact in %d s, fight %d s; his help %s%s" % (
        r, need, _names(grp), round(t_in), round(t_f),
        "none" if help_t is None else "in %d s" % round(help_t),
        "" if not rnd else "; round a spear front: " + ", ".join(rnd))
    return team, {u["id"]: ways.get(u["id"]) for u in team}, why


def _ok(res):
    """True when his help comes after our contact plus the fight (res of _fit)."""
    return res[6] is None or res[6] >= res[4] + res[5]


def _fit(tac, g, team, eta, his, own, drops=None):
    """(team, ratio, need, group, t_in, t_fight, help_t, helper id) after dropping the riders that arrive too late for
    the help test (farthest first), or None without a rider. drops (GH3): gets (rider id, reason) of each drop."""
    DS = _DS()
    team = sorted(team, key=lambda x: (eta[x["id"]], x["id"]))
    while team:
        t_in = max(eta[u["id"]] for u in team)
        grp = group_of(tac, g, his, own, t_in)
        if not GH3_ON:   # GH2: riders that reach him before the fight is over are members too
            grp = group_of(tac, g, his, own, t_in, DS.t_fight(DS.value(tac, team, grp)))
        r = DS.value(tac, team, grp)
        t_f = DS.t_fight(r)
        need = DS._need(tac, grp, True)
        ids = {e["id"] for e in grp}
        others = [e for e in his if e["id"] not in ids]
        hp = _p(g) if GH3_ON else DS._centre(grp)   # GH3: his help is measured at his position
        help_t, helper = min(((DS._eta(tac, o, hp), o["id"]) for o in others), default=(None, None))
        if help_t is None or help_t >= t_in + t_f or len(team) == 1:
            return team, r, need, grp, t_in, t_f, help_t, helper   # one rider left: plan reports the help
        if drops is not None:
            drops.append((team[-1]["id"], "contact in %d s; his help %s in %d s before contact plus fight %d s "
                          "(ratio %.2f)" % (round(eta[team[-1]["id"]]), helper, round(help_t), round(t_in + t_f), r)))
        team = team[:-1]
    return None


# ---------------------------------------------------------------- hook
def apply(tac, st, groups, foes):
    """Tactician.step late pass hook (after DD2, before WR1 and ESC1). Changes groups in place. Never raises."""
    if not GH2_ON:
        return
    try:
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        try:
            if not tac.__dict__.get("_gh2_err"):
                tac.__dict__["_gh2_err"] = True
                tac.log("GH2 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass


def _stop(tac, m, why, now):
    job = m["job"]
    if not job:
        return
    AC = _mod("twai_arbclaim")
    for uid in job["ids"]:
        try:
            c = AC.claim_of(tac, uid)
            if c and c.get("src") == SRC:
                AC.release(tac, uid)
        except Exception:  # noqa: BLE001
            pass
    _mod("twai_gencav").stop(tac, job)   # GH4: cover units and the ring request are released too
    tac.log("GH2: the mass on %s stops (%s): %s back to the engine" % (job["gid"], why, ", ".join(job["ids"]) or "-"))
    m["cool"][job["gid"]] = now
    m["job"] = None


def _apply(tac, st, groups, foes):
    DS = _DS()
    now = int(st.get("tick") or 0)
    m = _mem(tac, now)
    if not DS.plain(tac, st) or getattr(tac, "phase", None) not in DS.PHASES:
        _stop(tac, m, "no plain field step", now)
        return
    foes = tac.foes(st) if foes is None else foes
    his = [e for e in foes or () if e.get("side") == "E" and (e.get("men") or 0) > 0 and not TRIP.rt(e, "T01-222", "twai_genmass._apply")
           and e.get("kind") != "ship"]
    own = [u for u in tac.own(st) if not TRIP.rt(u, "T01-223", "twai_genmass._apply")]
    if not his or not own:
        _stop(tac, m, "no enemy seen", now)
        return
    if m["job"]:
        _run(tac, st, groups, foes, m, his, own, now)
        if m["job"]:
            return
    if _mod("twai_cavjob").chess_owns(tac):   # CMD4 fix 15.12.: the cavalry job book hunts the general (CMD4_CHESS_ON)
        return
    _new(tac, st, groups, foes, m, his, own, now)


def _dd2_job(tac, gid):
    j = (tac.__dict__.get("_dd2") or {}).get("job")
    return j if j and j.get("gen") and j.get("tgt") == gid else None


def _new(tac, st, groups, foes, m, his, own, now):
    for g in his_general(tac, his):
        gid = g["id"]
        if 0 <= now - m["cool"].get(gid, -10 ** 9) < GH2_COOL_S:
            continue
        why = far(tac, g, his, own)
        if why is None:
            dj = _dd2_job(tac, gid)
            cands = mass_riders(tac, st, foes, now, allow=set(dj["ids"]) if dj else ())
            if not cands:
                why = "no free rider"
            else:
                drops = []
                team, ways, why = plan(tac, st, g, cands, his, own, drops)
                for uid, dwhy in drops:   # GH3: each rider the help test dropped, with its reason
                    _say(tac, m, ("drop", gid, uid), now, "GH3: the mass on %s drops %s (%s)" % (gid, uid, dwhy))
                gh4 = None
                if team is None:   # GH4: his riders join: a won fight, flanks covered in time, no trap (twai_gencav)
                    t4, w4, why4, gh4 = _mod("twai_gencav").try_new(tac, m, g, cands, his, own, now)
                    if t4 is not None:
                        team, ways, why = t4, w4, why4
                if team is not None:
                    if dj:
                        DS = _DS()
                        DS._stop(tac, tac.__dict__["_dd2"], "GH2 masses all riders on him")
                    m["job"] = {"gid": gid, "ids": [u["id"] for u in team], "ways": ways, "t0": now, "check": now,
                                "gh4": gh4 is not None, "cover": gh4}
                    tac.log("GH2: mass on his general %s with %s (%s)" % (gid, _names(team), why))
                    _orders(tac, groups, m["job"], [u for u in team], g, his, now)
                    if gh4 is not None:   # GH4: the flank cover goes at once with the riders
                        _mod("twai_gencav").cover_orders(tac, groups, m["job"], own, now)
                    return
        _say(tac, m, ("no", gid, why.split(" (")[0].split(" ")[0]), now,
             "GH2: his general %s not committed (%s)" % (gid, why))


def _run(tac, st, groups, foes, m, his, own, now):
    DS, LK, AC = _DS(), _mod("twai_linekeep"), _mod("twai_arbclaim")
    job = m["job"]
    g = next((e for e in his_general(tac, his) if e["id"] == job["gid"]), None)
    if g is None:
        _stop(tac, m, "%s dead, routing or out of sight" % job["gid"], now)
        return
    off = DS.busy_riders(tac) | set(getattr(tac, "directives", None) or {}) \
        | set(getattr(tac, "retreating", None) or {}) | set(getattr(tac, "withdrawn", None) or ())
    by = {u["id"]: u for u in own}
    team, lost = [], []
    for uid in job["ids"]:
        u = by.get(uid)
        if u is None or uid in off or not AC.may_take(tac, uid, SRC, now):
            lost.append(uid)
            continue
        team.append(u)
    if lost:
        tac.log("GH2: %s leave the mass on %s (gone or taken by a higher rule)" % (", ".join(lost), job["gid"]))
        job["ids"] = [u["id"] for u in team]
    if not team:
        _stop(tac, m, "no rider left", now)
        return
    if _mod("twai_gencav").run(tac, st, groups, foes, m, job, team, g, his, own, now):
        return   # GH4: a cavalry fight job has its own checks (his foot comes: withdraw)
    if now - job["check"] >= DS.DD2_CHECK_S:
        job["check"] = now
        eta = {u["id"]: DS._eta(tac, u, _p(g)) for u in team}
        t_in = min(eta.values())
        grp = group_of(tac, g, his, own, t_in)
        if not GH3_ON:   # GH3: only riders that reach him by our contact are members, later ones are help
            grp = group_of(tac, g, his, own, t_in, DS.t_fight(DS.value(tac, team, grp)))
        r, need = DS.value(tac, team, grp), DS._need(tac, grp, True)
        why = None
        if now - job["t0"] >= GH2_HOLD_S:
            ids = {e["id"] for e in grp}
            others = [e for e in his if e["id"] not in ids]
            hp = _p(g) if GH3_ON else DS._centre(grp)   # GH3: help measured at his position
            help_t = min((DS._eta(tac, o, hp) for o in others), default=None)
            if r < need - DS.DD2_KEEP_D:
                why = "ratio %.2f under %.1f" % (r, need - DS.DD2_KEEP_D)
            elif help_t is not None and help_t < t_in + DS.t_fight(r):
                why = "his help in %d s" % round(help_t)
            elif not any(LK.melee(u, foes) for u in team) and all(DS._speed(tac, u) < DS._speed(tac, g) for u in team):
                why = "%s is faster" % g["id"]
        if why:
            _stop(tac, m, why, now)
            return
        _say(tac, m, ("keep", job["gid"]), now, "GH2: keep the mass on %s (ratio %.2f, needs %.1f, keeps to %.1f; "
             "%s; %d s)" % (job["gid"], r, need, need - DS.DD2_KEEP_D, _names(team), now - job["t0"]))
    _orders(tac, groups, job, [u for u in team if not LK.melee(u, foes)], g, his, now)


def _orders(tac, groups, job, team, g, his, now):
    DS, AC = _DS(), _mod("twai_arbclaim")
    gid = g["id"]
    main = {"name": NAME % gid, "units": [], "task": "attack", "target": gid, "run": True}
    ways = job.setdefault("ways", {})
    for u in team:
        uid, w = u["id"], ways.get(u["id"])
        if w is not None and (_d(_p(u), w) <= GH2_WP_M or DS.spear_front(tac, u, g, his) is None):
            ways[uid] = w = None   # at the way point or the front is passed: straight on
        if w is None:
            AC.take(tac, groups, uid, main, SRC, "GH2 mass on %s" % gid, now)
        else:
            rg = {"name": ROUND % (uid, gid), "units": [], "task": "move", "to": [w[0], w[1]], "shape": "free",
                  "positions": [{"unit": uid, "x": w[0], "z": w[1]}], "face": [g["x"], g["z"]], "run": True}
            AC.take(tac, groups, uid, rg, SRC, "GH2 round a spear front to %s" % gid, now)
        tac.notes[uid] = "GH2: masses on his general %s" % gid
    if not main["units"]:
        groups[:] = [x for x in groups if x is not main]
