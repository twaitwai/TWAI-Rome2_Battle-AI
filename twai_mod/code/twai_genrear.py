"""twai_genrear.py - GEN3 (owner 25.11., game test 20261125_203230): the mounted general strikes the flank or rear of
enemy foot that is bound in melee with own units, when his free riders cannot catch him. Switch GEN3_ON.

Owner: "the general could very often have flanked and fallen into the rear of the pikes but never did". The old rules
let him strike only routers and lone skirmishers (GENERAL_ONLY_ROUTING), H5 only targets at H1 break 50+ with no free
enemy rider within 150 m, GN1 only pinned pikes once and after the ratio forecast (1.2, alone 2.0).
Rules (field battles, phase engage or pursuit, not hopeless, not in the endgame):
(c) The general: mounted, men share >= GEN3_MEN_MIN, H1 level below the wavering level (twai_spearring), not worn
    (GE1), no GE1 escape job, not in melee, no guard box job ("Guard general", the GE4 slot aside), not held by his
    leader (twai_cmdroute.yields as writer "GEN3": GE1/GE2/GE3 claims, CMD4 screen/charge/fall, CS1, books).
(b) The target: enemy foot (no rider, elephant, ship), alive, seen, in melee with an own unit other than him, and
    worth it: a pike block (role pike_inf, pikes and hoplites, HOP1), or H1 break >= GEN3_BREAK, or wavering. Within
    GEN3_RADIUS_M of his place (twai_genradius.home: GN2 100 m + 50 m for this rear strike, as H5's 150 m). Not within
    GENERAL_ESC_KEEP_M of the enemy he ran clear from in the last GENERAL_ESC_KEEP_S (owner rule, 80 m, 30 s). No free
    (not bound) enemy spear or pike within GEN3_CLEAR_M of it. A free rear or flank side (twai_strikelane.evaluate,
    sides at 105 deg and the rear, never the front; called even with GS1 off), not surrounded.
(a) Time: ride in (the shortest free side route / his speed_run) + GEN3_STRIKE_S + his turn and start loss, then the
    run back from the target to his place: ESC1's forecast (twai_escape.forecast, own spears and cover riders count as
    safety) against every free enemy rider (alive, not routing, not in melee with own units) at the json speeds. Any
    rider that catches him first: no strike. Bound, dead or routed riders do not count; far ones never catch him.
Running (re-checked every tick): ends when the target routs or is gone, is no longer bound, GEN3_STRIKE_S after the
impact, GEN3_RIDE_MAX_S without impact, the general worn, a GE1 job, an enemy rider on him, his leader holds him,
beyond GEN3_RADIUS_M + GN2_SLACK_M from his place (not in melee), no free side, or a rider now catches him on the
remaining strike plus the way back (GEN3c fix 05.12.: after the impact only a rider within the strike time left plus
GEN3C_MARGIN_S of the target ends it; the rider eta is to the target, not to the general). Then he rides back (the
old spot rules, esc_keep) up to GEN3_BACK_MAX_S.
CYC1 (twai_strikecycle, owner 25.11.): after an impact he rides out the way he came (reversed last 3 s of the run in,
move resent every 2 s), pauses GEN3_REST_S at the out point, then may strike again; an end caused by an enemy rider,
no approach line or CYC1 off: the old back phase (rest counted from the end of the strike). Hook out_move after GE4.
A free own shock or melee rider (last group "others" or none, not the start plan escort, not held) within GEN3_MATE_M
of the target strikes with him from a free side (mate_groups); a target with such a mate is preferred.
Hooks in twai_tactics: general_strike_target (target after H5, PASS = old rules), the strike group (group), the
general's escape and guard threats (drop: the target is no reason to run), after general_groups (mate_groups).
Logs: "GEN3: A1.1 strikes the rear of E1.2 (bound by A1.2, his riders E1.1 34 s away, back in 32 s)" (back in = time
until he is back: ride in, strike, run back); "GEN3: no rear strike on E1.2 (E1.1 free 14 s away, way back 18 s)".
Memory tac.gen3. Never raises: on an error PASS (old rules), one error line per battle."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import twai_recharge as RCH   # RCH1: Attila riders wait for the charge recharge before the next charge (RCH.RCH1_ON)
import math
import sys
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

GEN3_ON = True            # owner 25.11. (new switches on); False = the general's strikes exactly as before
GEN3_STRIKE_S = 10        # owner 25.11. (CYC1): 10 s fight after the impact (forecast and running cap)
GEN3_RIDE_MAX_S = 30      # as H5_RIDE_MAX_S: no impact this long after the start, the strike ends
GEN3_MEN_MIN = 0.6        # owner: the general goes with at least this share of his men
GEN3_BREAK = 40           # guessed: H1 break band "shaken" (twai_combatstate.BANDS) counts as losing
GEN3_RADIUS_M = 150.0     # GN2_RADIUS_M (100) + 50 for this rear strike (H5_RADIUS_M), from his place
GEN3_CLEAR_M = 40.0       # as target_safe: a free enemy spear or pike this close to the target blocks
GEN3_MATE_M = 150.0       # guessed (H5 radius): a free own rider this close to the target strikes with him
GEN3_BACK_M = 40.0        # back phase over this close to his place ...
GEN3_BACK_MAX_S = 30      # ... or after this long (H5_BACK_MAX_S)
GEN3_REST_S = 10          # owner 25.11. (CYC1): 10 s pause (at the out point) before the next GEN3 strike
GEN3_SAY_S = 10           # the same no-strike line at most this often
MATE_ROLES = ("shock_cav", "melee_cav")
PASS = object()           # target(): no GEN3 decision, the old rules decide
GEN3R_ON = True           # fix 01.12. (owner, game test 20261201_182202): relief first: enemy foot in the flank or rear
                          # of an outnumbered own unit (or own phalanx) is the first target, the CS1 sweep does not hold
                          # him then (CMD8); False = GEN3 as before
GEN3C_ON = True           # fix 05.12. (owner, game test 20261205_live2139): a strike that has hit is not ended for a
                          # free rider whose eta to the target exceeds the strike time left + GEN3C_MARGIN_S; False = today
GEN3C_MARGIN_S = 3.0      # guessed: a short margin for the turn after the strike

_d = lambda a, b: math.hypot(a["x"] - b["x"], a["z"] - b["z"])   # noqa: E731
_dp = lambda a, p: math.hypot(a["x"] - p[0], a["z"] - p[1])       # noqa: E731


def _T(tac):
    return sys.modules.get(type(tac).__module__) or __import__("twai_tactics")


from twai_unitq import mod_get as _m


from twai_unitq import alive_visible as _alive


def _val(mod, name, default):
    try:
        return getattr(_m(mod), name, default)
    except Exception:  # noqa
        return default


def _mem(tac, now):
    m = tac.__dict__.get("gen3")
    if m is None or (m.get("last") is not None and now < m["last"]):
        m = tac.__dict__["gen3"] = {"job": None, "back": None, "rest": None, "said": {}, "err": False, "last": now,
                                    "ctx": None}
    m["last"] = now
    return m


def _say(tac, m, key, text, now):
    if now - m["said"].get(key, -1e9) >= GEN3_SAY_S:
        m["said"][key] = now
        tac.log("GEN3: " + text)


def _h1(tac, what, uid):
    try:
        return getattr(getattr(tac, "h1", None), what, lambda _: None)(uid)
    except Exception:  # noqa
        return None


def _cav(tac, u):
    return u.get("kind") == "cav" or _T(tac).is_cav(tac.db.role_of(u))


def job(tac):
    """The running GEN3 strike job, or None."""
    m = tac.__dict__.get("gen3")
    return m and m.get("job")


def striking(tac):
    j = job(tac)
    return j["tid"] if j else None


# ---------------------------------------------------------------- the time forecast
def timing(tac, st, g, x, foes, own, t_left, ev=None):
    """(ok, rider, rider eta, need): the ride in, t_left s of strike and the run back to his place against every free
    enemy rider (ESC1 forecast). rider = the nearest free rider (by eta to x) or the one that catches him."""
    NR, ESC, FC, SL, GR = (_m("twai_noretreat"), _m("twai_escape"), _m("twai_forecast"), _m("twai_strikelane"),
                           _m("twai_genradius"))
    vg = NR.speed(tac, g)
    if not vg:
        return False, None, None, None
    if NR.touching(g, [x]):
        t_go = 0.0
    else:
        ev = ev or SL.evaluate(tac, g, x, own)
        lens = [s["len"] + SL.GS1_RUNUP_M for s in ev["sides"].values() if s["free"]]
        t_go = (min(lens) if lens else _d(g, x)) / vg
    turn = _val("twai_genguard", "GE3_TURN_S", 1.5) + _val("twai_genguard", "GE3_START_S", 1.0)
    t0 = t_go + max(0.0, t_left) + turn
    h = GR.home(tac, st, g)
    need = t0 + _dp(x, h) / vg
    safe = [(q, sid) for q, sid in ESC.safety(tac, st, g, foes, own)   # on the way back only, not beside the target
            if math.hypot(q[0] - x["x"], q[1] - x["z"]) > ESC.ESC1_SAFE_M]
    run = {"id": g["id"], "x": x["x"], "z": x["z"]}
    near, bad = None, None
    for e in foes:
        RP = _m("twai_reply")   # REPLY1 (a): a rider in melee is bound only while his fight lasts
        if e is x or not _alive(e) or not _cav(tac, e) or not (
                RP.free_cav(tac, st, e, own, need) if RP.REPLY1_ON else tac.is_free_cav(e, own)):
            continue
        eta = FC.eta(tac, e, x, own)
        if RP.REPLY1_ON and eta is not None:   # REPLY1: he rides from the end of his fight
            eta = max(eta, RP.free_at(tac, st, e, own))
        ve = NR.speed(tac, e)
        caught = 0.0
        if ve:
            caught, sf, _arr = ESC.forecast(run, h, e, vg, ve, t0, safe)
            if caught is not None and sf is not None and sf[0] + ESC.ESC1_SAFE_S <= caught:
                caught = None
        rec = (e, eta if eta is not None else 0.0)
        if caught is not None and (bad is None or rec[1] < bad[1]):
            bad = rec
        if near is None or rec[1] < near[1]:
            near = rec
    got = bad or near
    return bad is None, got and got[0], got and got[1], need


# ---------------------------------------------------------------- gates
def _gen_why(tac, st, g, foes, own, now, relief=None):
    """Why the general starts no GEN3 strike (text or "" for a silent no), or None."""
    GS, GE, NR = _m("twai_genstrike"), _m("twai_genescape"), _m("twai_noretreat")
    if tac.phase not in ("engage", "pursuit") or getattr(tac, "hopeless", False) or tac.endgame:
        return ""
    if not GS.mounted(tac, g) or tac.gen_strike or GS.striking(tac):
        return ""
    if getattr(tac.__dict__.get("su1"), "gen", None) or GE.job(tac, now) is not None or NR.touching(g, foes):
        return ""
    if GS.men_share(tac, g) < GEN3_MEN_MIN:
        return "the general has %.0f %% men (needs %.0f %%)" % (100 * GS.men_share(tac, g), 100 * GEN3_MEN_MIN)
    if (_h1(tac, "level", g["id"]) or 0) >= _val("twai_spearring", "SR1_WAVER_LEVEL", 4) or GE.worn(tac, g):
        return "the general is wavering or worn"
    for grp in getattr(tac, "last_groups", None) or []:
        n = str(grp.get("name") or "")
        if n.startswith("Guard general") and not n.startswith("Guard general GE4"):
            return "his guard box is busy (%s)" % n
    lead = _lead(tac, g, now, relief)   # fix 01.12.: an open relief is not held by the CS1 sweep
    if lead:
        return "his leader %s holds him" % lead
    prey = _easy(tac, st, g, foes, own, now)
    if prey is not None:
        return "easy prey %s first (old strike rules)" % prey["id"]
    u = _rally(tac, st, g, foes, now)
    if u is not None:
        return "he steps up to rally %s first" % u["id"]
    return None


def _easy(tac, st, g, foes, own, now):
    """The prey the old strike rules take (Z13z6 routers, Z13z11 lone skirmishers; soft_for_general with
    GENERAL_ONLY_ROUTING off), else None: that short strike goes first. Routers are not in foes (alive), so with
    GENERAL_ONLY_ROUTING the candidates come from all enemy units, as in general_strike_target."""
    T = _T(tac)
    if now < tac.gen_cool or g["men"] < 0.7 * tac.init_men.get(g["id"], g["men"]):   # the old rule's gates
        return None
    radius = 110.0 + 15.0 * tac.aggression()   # as general_strike_target
    only = getattr(T, "GENERAL_ONLY_ROUTING", False)
    sk, nsp = getattr(T, "GENERAL_SKIRM_STRIKE", False), getattr(T, "GENERAL_NO_SPEAR_STRIKE", False)
    pool = ([e for e in VI.vis_units(tac, st) if e["side"] == "E" and e["kind"] != "ship"] if only else foes)
    for e in pool:
        prey = (((e.get("routing") and _m("twai_pursuit2").chase_ok(tac, st))   # PU2 fix 14.12.: no router before the player is hopeless
                 or (sk and tac.skirm_prey(e) and tac.skirm_alone(e, foes))) if only
                else tac.soft_for_general(e, own))
        if (prey and (e.get("men") or 0) > 0 and e.get("visible") is not False and _d(e, g) < radius and not _cav(tac, e)
                and tac.target_safe(e, own, foes)
                and not (nsp and T.is_spear(tac.db.get(e["type"]) or {}, tac.db.role_of(e)))):
            return e
    return None


def _rally(tac, st, g, foes, now):
    """The own wavering unit the general would step up to (twai_genabil.step_spot, owner rule general.6), or None."""
    GA, GAM = getattr(tac, "gabil", None), _m("twai_genabil")
    if GA is None or GA.pick("rally", now) is None or now - GA.step_cool < GAM.STEP_COOL_S:
        return None
    R, b2b = GA.reach("com_rally"), getattr(tac, "b2b", None)
    for u in tac.own(st):
        if u["id"] != g["id"] and R < _d(u, g) <= GAM.STEP_MAX_M and (
                b2b.rally_ok(tac, u, GA.wavering(tac, u, foes, now)) if b2b else GA.wavering(tac, u, foes, now)):
            return u
    return None


def relief(tac, st, g, foes, own):
    """Fix 01.12. (GEN3R_ON): {enemy id: own unit} of enemy foot that touches an outnumbered own unit (two or more
    enemies in contact, CMD3's "Outnumbered") or an own phalanx (NR1d) outside its front cone (flank or rear,
    twai_front2b._facing). Empty with the switch off."""
    if not GEN3R_ON:
        return {}
    F2B, NR = _m("twai_front2b"), _m("twai_noretreat")
    out = {}
    for a in own:
        if a["id"] == g["id"] or not _alive(a) or TRIP.rt(a, "T01-243", "twai_genrear.relief") or a.get("bearing") is None:
            continue
        c = tac.contacts(a, foes)
        if not c or (len(c) < 2 and not NR.phalanx(tac, a)):
            continue
        for x in c:
            if x["id"] not in out and _alive(x) and x.get("kind") not in ("cav", "ship") and not _cav(tac, x)                     and not F2B._facing(a, x):
                out[x["id"]] = a
    return out


def _lead(tac, g, now, rel):
    """twai_cmdroute.yields for GEN3; with an open relief a hold by the CS1 sweep alone does not count (claims of
    GE1/GE2 and the other holders come first in holder() and still hold him)."""
    CR = _m("twai_cmdroute")
    if rel and GEN3R_ON:
        try:
            h = CR.holder(tac, g["id"], "GEN3", now) if CR.CMD8A_ON and _m("twai_arbclaim").field(tac) else None
        except Exception:  # noqa: BLE001
            h = None
        if h and h[1] == "CS1 sweep":
            return None
    return CR.yields(tac, g["id"], "GEN3", now)


def _worth(tac, x, own, g):
    """(binder, pike) when x is bound enemy foot worth a rear strike, else None."""
    if not _alive(x) or x.get("kind") in ("cav", "ship") or _cav(tac, x) or tac.db.role_of(x) in ("elephant",
                                                                                                    "artillery"):
        return None
    by = tac.contacts(x, [a for a in own if a["id"] != g["id"] and _alive(a)])
    if not by:
        return None
    pike = tac.db.role_of(x) == "pike_inf"
    sc, lv = _h1(tac, "score", x["id"]), _h1(tac, "level", x["id"])
    if not (pike or (sc is not None and sc >= GEN3_BREAK) or (lv or 0) >= _val("twai_spearring", "SR1_WAVER_LEVEL", 4)):
        return None
    return min(by, key=lambda a: _d(a, x)), pike


def _cand_why(tac, st, g, x, foes, own, now, home):
    """Why x is no target (text), or (ev, side)."""
    T, SL = _T(tac), _m("twai_strikelane")
    d = _dp(x, home)
    if d > GEN3_RADIUS_M:
        return "%.0f m from his place (limit %.0f m)" % (d, GEN3_RADIUS_M)
    k = getattr(tac, "gen_esc_last", None)
    if k and now - k[1] <= _val(T.__name__, "GENERAL_ESC_KEEP_S", 30):
        e = st["by_id"].get(k[0])
        if _alive(e) and _d(e, x) < _val(T.__name__, "GENERAL_ESC_KEEP_M", 80.0):
            return "keeps %.0f m from %s after running clear" % (_val(T.__name__, "GENERAL_ESC_KEEP_M", 80.0), e["id"])
    for f in foes:
        if (f is not x and _alive(f) and not _cav(tac, f) and _d(f, x) < GEN3_CLEAR_M and not tac.contacts(f, own)
                and T.is_spear(tac.db.get(f["type"]) or {}, tac.db.role_of(f))):
            return "free spears %s beside it" % f["id"]
    ev = SL.evaluate(tac, g, x, own)
    why = SL._refuse(ev)
    if why:
        return why
    side = min((s["len"], n) for n, s in ev["sides"].items() if s["free"])[1]
    return ev, side


def _mate(tac, st, g, x, foes, own, now):
    """A free own shock or melee rider near x (never the start plan escort), or None."""
    NR, CR = _m("twai_noretreat"), _m("twai_cmdroute")
    last = {u: grp for grp in (getattr(tac, "last_groups", None) or []) for u in (grp.get("units") or ())}
    esc = (getattr(tac, "sp", None) or {}).get("escort")
    off = set(getattr(tac, "withdrawn", ()) or ()) | set(getattr(tac, "retreating", {}) or {})
    best = None
    for a in own:
        grp = last.get(a["id"])
        if (a["id"] == g["id"] or a["id"] == esc or a["id"] in off or not _alive(a) or tac.is_general(a)
                or tac.db.role_of(a) not in MATE_ROLES or NR.touching(a, foes) or _d(a, x) > GEN3_MATE_M
                or (grp is not None and grp.get("name") != "others")):
            continue
        if CR.yields(tac, a["id"], "GEN3", now) or _m("twai_grpcheck").leaves(tac, st, a, now):   # GRP1: what it leaves
            continue
        if best is None or _d(a, x) < _d(best, x):
            best = a
    return best


# ---------------------------------------------------------------- running job
def _keep_why(tac, st, g, x, j, foes, own, now):
    GS, GE, NR, SL, GR = (_m("twai_genstrike"), _m("twai_genescape"), _m("twai_noretreat"), _m("twai_strikelane"),
                          _m("twai_genradius"))
    if not _alive(x):
        return "%s routs or is gone" % j["tid"]
    if not tac.contacts(x, [a for a in own if a["id"] != g["id"] and _alive(a)]):
        return "%s is no longer bound" % j["tid"]
    if GS.men_share(tac, g) < GEN3_MEN_MIN or (_h1(tac, "level", g["id"]) or 0) >= _val(
            "twai_spearring", "SR1_WAVER_LEVEL", 4):
        return "the general is worn"
    if GE.job(tac, now) is not None:
        return "GE1 escape"
    on = [e for e in NR.touching(g, foes) if e["id"] != x["id"] and _cav(tac, e)]
    if on:
        return "%s is on him" % on[0]["id"]
    lead = _lead(tac, g, now, j.get("relief"))   # fix 01.12.: a relief strike is not held by the CS1 sweep
    if lead:
        return "his leader %s holds him" % lead
    touch = bool(NR.touching(g, [x]))
    if j["hit"] is None and touch:
        j["hit"] = now
        _m("twai_strikecycle").mark(tac, g, now)   # CYC1: the approach of this strike
    if j["hit"] is not None and now - j["hit"] >= GEN3_STRIKE_S:
        return "%d s strike over" % GEN3_STRIKE_S
    if j["hit"] is None and now - j["t0"] > GEN3_RIDE_MAX_S:
        return "no impact in %d s" % GEN3_RIDE_MAX_S
    u = _rally(tac, st, g, foes, now) if j["hit"] is None else None
    if u is not None:
        return "he steps up to rally %s first" % u["id"]
    if not touch and _dp(g, GR.home(tac, st, g)) > GEN3_RADIUS_M + GR.GN2_SLACK_M:
        return "too far from his place"
    ev = None
    if not touch:
        ev = SL.evaluate(tac, g, x, own)
        why = SL._refuse(ev)
        if why:
            return why
    left = GEN3_STRIKE_S if j["hit"] is None else j["hit"] + GEN3_STRIKE_S - now
    ok, e, eta, need = timing(tac, st, g, x, foes, own, left, ev)
    if not ok and _hit_keep(tac, g, x, j, e, eta, left, now):
        return None
    if not ok:
        return "%s free %.0f s away, way back %.0f s" % (e["id"], eta, need) if e is not None else "speed unknown"
    return None


def _hit_keep(tac, g, x, j, e, eta, left, now):
    """GEN3c (fix 05.12.): a strike that has hit stays while the catching rider needs longer than the strike time left
    plus GEN3C_MARGIN_S to reach the target. No hit yet, no rider or no eta: today's end (False)."""
    if not GEN3C_ON or j.get("hit") is None or e is None or eta is None or eta <= max(0.0, left) + GEN3C_MARGIN_S:
        return False
    m = tac.__dict__.get("gen3")
    key = ("gen3c", j["tid"], e["id"])
    if m is None or now - m["said"].get(key, -1e9) >= GEN3_SAY_S:
        if m is not None:
            m["said"][key] = now
        tac.log("GEN3c: %s stays on %s after the impact (%s %.0f s away, %.0f s strike left)" % (
            g["id"], x["id"], e["id"], eta, max(0.0, left)))
    return True


def _end(tac, m, g, now, why):
    j = m["job"]
    m["job"], m["back"], m["rest"] = None, now, now
    m["left"] = now if j.get("hit") is not None else None   # RCH1: he left a melee now (a strike that never hit: no wait)
    CY, m["out"] = _m("twai_strikecycle"), None
    hp = CY._mem(tac)["a"].get(g["id"])
    ctx = m.get("ctx")
    foes = tac.foes(ctx[1]) if ctx else None
    ok = hp and hp[2] >= j["t0"] and not _rider_end(why)
    to = CY.out_point(tac, g["id"], None, (g["x"], g["z"]), foes, [j["tid"]]) if ok else None
    if ok:   # RX1: the way in blocked (enemy, own fighters, a pike front): a free way out, never back through them
        to = _m("twai_riderexit").gen3_exit(tac, ctx[1] if ctx else None, g, foes, j["tid"], to)
    CY.forget(tac, g["id"])
    if to is not None:   # CYC1: out the way he came, the pause starts at the out point
        m["out"], m["rest"] = {"gid": g["id"], "to": to, "face": hp[0], "t0": now, "k": now}, None
    if tac.gen_strike and tac.gen_strike[0] == j["tid"]:
        tac.gen_strike, tac.gen_hold = None, None
    tac.log("GEN3: %s ends the rear strike on %s (%s), %s" % (g["id"], j["tid"], why, "back to his place" if to is None
            else "out the way he came to (%.0f, %.0f)" % to))


def _rider_end(why):
    """CYC1 exception: an end caused by an enemy rider (on him, or one that now catches him) keeps the old back."""
    return " is on him" in why or " free " in why


# ---------------------------------------------------------------- hooks
def target(tac, st, g, foes, own):
    """Hook in Tactician.general_strike_target after H5: the GEN3 target, None while he rides back, or PASS."""
    if not GEN3_ON:
        return PASS
    m = None
    try:
        now = st["tick"]
        m = _mem(tac, now)
        if not _m("twai_genescape").field(tac):
            return PASS
        return _target(tac, st, g, foes, own, now, m)
    except Exception as ex:  # noqa: BLE001 (a running battle must not stop because of one rule)
        if m is not None:
            if m.get("job") and tac.gen_strike and tac.gen_strike[0] == m["job"]["tid"]:
                tac.gen_strike = None
            m["job"] = None
            if not m["err"]:
                m["err"] = True
                tac.log("GEN3: error (%s: %s), old rules" % (type(ex).__name__, ex))
        return PASS


def _target(tac, st, g, foes, own, now, m):
    GR, SPD = _m("twai_genradius"), _m("twai_gamespeed")
    m["ctx"] = (now, st, g, own)
    j = m["job"]
    if j is not None:
        x = st["by_id"].get(j["tid"])
        if now - j["seen"] > SPD.window(tac, 2) or not tac.gen_strike or tac.gen_strike[0] != j["tid"]:
            _end(tac, m, g, now, "interrupted")
            return None
        why = _keep_why(tac, st, g, x, j, foes, own, now)
        if why is None:
            j["seen"] = now
            return x
        _end(tac, m, g, now, why)
        return None
    o = m.get("out")
    if m["back"] is not None:
        if o is not None:   # CYC1: out point reached (or the back time over): the pause starts there
            if _dp(g, o["to"]) <= _m("twai_strikecycle").CYC1_REACHED_M or now - m["back"] >= GEN3_BACK_MAX_S:
                m["back"], m["rest"] = None, now
            else:
                return None
        elif _dp(g, GR.home(tac, st, g)) <= GEN3_BACK_M or now - m["back"] >= GEN3_BACK_MAX_S:
            m["back"] = None
        else:
            return None
    if m["rest"] is not None and now - m["rest"] < GEN3_REST_S:
        return PASS
    if m["rest"] is not None and not RCH.ready(m.get("left"), now):   # RCH1: the pause goes on until the charge bonus is back
        if m["said"].get(("rch1", m.get("left"))) is None:
            m["said"][("rch1", m.get("left"))] = now
            tac.log(RCH.line(g["id"], m.get("left"), now, "(GEN3 pause)"))
        return PASS
    m["out"] = None
    rel = relief(tac, st, g, foes, own)   # fix 01.12.: relief of an outnumbered or encircled own unit first
    why = _gen_why(tac, st, g, foes, own, now, rel)
    if why is not None:
        if why:
            _say(tac, m, ("gen", why[:12]), "%s rides no rear strike: %s" % (g["id"], why), now)
        return PASS
    home = GR.home(tac, st, g)
    best = None
    for x in foes:
        w = _worth(tac, x, own, g)
        if w is None and x["id"] in rel:   # fix 01.12.: the enemy in the flank or rear of an outnumbered unit
            w = (rel[x["id"]], False)
        if w is None:
            continue
        got = _cand_why(tac, st, g, x, foes, own, now, home)
        if isinstance(got, str):
            _say(tac, m, (x["id"], got[:8]), "no rear strike on %s (%s)" % (x["id"], got), now)
            continue
        ev, side = got
        ok, e, eta, need = timing(tac, st, g, x, foes, own, GEN3_STRIKE_S, ev)
        if not ok:
            txt = ("%s free %.0f s away, way back %.0f s" % (e["id"], eta, need)) if e is not None \
                else "speed unknown"
            _say(tac, m, (x["id"], "t"), "no rear strike on %s (%s)" % (x["id"], txt), now)
            continue
        mate = _mate(tac, st, g, x, foes, own, now)
        sc = _h1(tac, "score", x["id"]) or 0
        key = (x["id"] in rel, mate is not None, w[1], sc, -_d(g, x))   # fix 01.12.: relief first
        if best is None or key > best[0]:
            best = (key, x, w[0], w[1], side, mate, e, eta, need)
    if best is None:
        return PASS
    _k, x, by, pike, side, mate, e, eta, need = best
    rl = rel.get(x["id"])
    m["job"] = {"tid": x["id"], "t0": now, "seen": now, "hit": None, "mate": mate and mate["id"],
                "relief": rl and rl["id"]}
    tac.gen_strike, tac.gen_hold = (x["id"], now), None
    where = "the rear of" if side == "rear" else "the %s flank of" % side
    riders = ("his riders %s %.0f s away" % (e["id"], eta)) if e is not None else "no free enemy riders"
    tac.log("GEN3: %s strikes %s %s (bound by %s, %s, back in %.0f s%s%s)" % (
        g["id"], where, x["id"], by["id"], riders, need, ", with %s" % mate["id"] if mate is not None else "",
        ", relief of the outnumbered %s" % rl["id"] if rl else ""))
    return x


def group(tac, grp):
    """Hook after the "General strike" group is built: a GEN3 strike comes from a free flank or the rear (GS1
    shape, also with GS1 off), never through the front of pikes, spears or hoplites."""
    if not GEN3_ON:
        return grp
    try:
        m = tac.__dict__.get("gen3") or {}
        j, ctx = m.get("job"), m.get("ctx")
        if not j or grp.get("target") != j["tid"] or not ctx:
            return grp
        now, st, g, own = ctx
        x = st["by_id"].get(j["tid"])
        grp.update(name="General GEN3 rear strike", attack_from="rear", cycle=False, run=True)
        grp.pop("pursue", None)
        tac.notes[g["id"]] = "General: GEN3 strike on %s from a free side" % j["tid"]
        new = _m("twai_strikelane").shape(tac, st, g, x, own, grp)
        if new is None:
            new = {"name": "General GEN3 rear strike", "units": [g["id"]], "task": "move", "to": [g["x"], g["z"]],
                   "shape": "free", "positions": [{"unit": g["id"], "x": g["x"], "z": g["z"]}], "run": True}
            _end(tac, m, g, now, "no free side")
        if new is not grp:
            grp.clear()
            grp.update(new)
            grp["name"] = "General GEN3 rear strike"
        return grp
    except Exception as ex:  # noqa: BLE001
        tac.log("GEN3: group error (%s: %s)" % (type(ex).__name__, ex))
        return grp


def out_move(tac, st, groups):
    """CYC1 hook after GE4 in Tactician.step: while he rides out and pauses, his plain "General" move (slot, shadow,
    rally) goes to the out point; the ride out is resent every 2 s. Evade, escape and strike groups stay."""
    if not GEN3_ON:
        return None
    try:
        m = tac.__dict__.get("gen3") or {}
        o, ctx, now = m.get("out"), m.get("ctx"), st["tick"]
        if not o or not ctx or ctx[0] != now or m.get("job"):
            return None
        if m.get("back") is None and (m.get("rest") is None or (now - m["rest"] >= GEN3_REST_S
                                                                 and RCH.ready(m.get("left"), now))):   # RCH1
            return None
        for grp in groups:
            if grp.get("units") == [o["gid"]] and grp.get("name") == "General" and grp.get("task") == "move"                     and not grp.get("ge1"):
                to = o["to"]
                grp.update(name="General GEN3 out", to=[to[0], to[1]], shape="free", run=True,
                           positions=[{"unit": o["gid"], "x": to[0], "z": to[1]}], face=[o["face"][0], o["face"][1]])
                if m.get("back") is not None:
                    tac.notes[o["gid"]] = "General: GEN3 rides out the way he came"
                    _m("twai_strikecycle").kick(tac, o["gid"], o, now)
                else:
                    tac.notes[o["gid"]] = "General: GEN3 pause at the out point"
                return grp
        return None
    except Exception as ex:  # noqa: BLE001
        tac.log("GEN3: out error (%s: %s)" % (type(ex).__name__, ex))
        return None


def drop(tac, units):
    """general_escape (enemies on him) and the guard box threats: the GEN3 target is no reason to run and no job for
    the guards while the strike runs. Every other enemy stays (GE1 escape and the box win)."""
    tid = striking(tac) if GEN3_ON else None
    return [u for u in units if u["id"] != tid] if tid else units


def mate_groups(tac, st, foes, used):
    """Hook after general_groups: the free own rider strikes with him from a free side (rear or flank, never a pike
    front). Its id joins used. [] without a job or mate."""
    if not GEN3_ON:
        return []
    try:
        m = tac.__dict__.get("gen3") or {}
        j = m.get("job")
        if not j or not j.get("mate") or j["seen"] != st["tick"]:
            return []
        a, x = st["by_id"].get(j["mate"]), st["by_id"].get(j["tid"])
        if (not _alive(a) or not _alive(x) or a["id"] in used
                or _m("twai_cmdroute").yields(tac, a["id"], "GEN3", st["tick"])):
            j["mate"] = None
            return []
        SL, NR = _m("twai_strikelane"), _m("twai_noretreat")
        own = tac.own(st)
        name = "GEN3 mate %s" % x["id"]
        grp = {"name": name, "units": [a["id"]], "task": "attack", "target": x["id"], "attack_from": "rear",
               "run": True, "on_target_lost": "halt"}
        if not NR.touching(a, [x]):
            ev = SL.evaluate(tac, a, x, own)
            free = sorted((s["len"], n) for n, s in ev["sides"].items() if s["free"])
            if not free:
                j["mate"] = None
                return []
            s = ev["sides"][free[0][1]]
            p = s["way"] or s["run"]
            if _dp(a, s["run"]) > SL.GS1_REACHED_M and _dp(a, p) > SL.GS1_REACHED_M:
                grp = {"name": name, "units": [a["id"]], "task": "move", "to": [p[0], p[1]], "shape": "free",
                       "positions": [{"unit": a["id"], "x": p[0], "z": p[1]}], "run": True, "face": [x["x"], x["z"]]}
        used.add(a["id"])
        tac.notes[a["id"]] = "GEN3: strikes %s with the general" % x["id"]
        return [grp]
    except Exception as ex:  # noqa: BLE001
        tac.log("GEN3: mate error (%s: %s)" % (type(ex).__name__, ex))
        return []
