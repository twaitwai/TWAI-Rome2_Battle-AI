"""twai_genrider.py - SU1g: the general covers a losing own rider (owner 07.12., game test 20261207_114542 battle C).

Finding 12:29:37: SU1 logged "no helper in time for A1.10 (18 s left): general covers" (twai_support.groups logs it
for every late spot), but its general pick (Support._gen_pick) refused without a log line: the general (speed_run 6)
stood 191 m away, eta 40 s at SU1_RUN_K over SU1_GEN_REACH_S 32 s. One second later GEN3 sent him on a rear strike
in the centre, and CPP1 then blocked every SU1 general strike while GEN3 ran.

Owner rule: the general stays with a losing own rider when together they win and he does not lose men too fast or
too many himself.
- Start (hook in Support.general when SU1's own pick found nothing; a running GEN3 strike does not block, it ends;
  SU1's late-spot gang rule skips rider fights, they are judged here only): a late SU1 spot (no helper in time) whose unit is an own rider in melee with an enemy rider; the general
  with men share >= H5_MEN_MIN, no H5 strike, SU1's rest over, in melee with no other enemy; he reaches the enemy
  rider within SU1_GEN_REACH_S and by t_left + SU1_GEN_SLACK_S (SU1's own reach); the forecast (twai_forecast.decide,
  the general with the rider as mate against the enemy rider, its helpers and who comes) gives a ratio of at least
  twai_cmdcav.CMD4_GEN_R (2.0); no free enemy rider cuts off his way back (GN2's cutter). GN2's 100 m radius does not
  apply: reach in time replaces it.
- The job is SU1's general job (group "General SU1 rear strike": ARB class emergency, above GEN3's shape) with SU1's
  end rules except the GN2 radius, plus three leave rules: his men lost in 10 s over SU1G_LOSS_10S of his start men,
  his men share under H5_MEN_MIN, the forecast under CMD4_GEN_R.
- A refused late rider spot is logged once per reason and SU1G_SAY_S ("SU1g: general A1.1 cannot cover ...").
Never raises (an error: SU1 as before). Switch SU1G_ON off: SU1 exactly as before."""
import sys

SU1G_ON = True
SU1G_LOSS_10S = 0.10      # guessed: he leaves when he lost more than this share of his start men within 10 s
SU1G_SAY_S = 10           # the same refusal line at most this often
SU1G_REACH_S = 45.0       # owner 07.12. ("raise to 45 s"): his ride to a losing rider may take this long
SU1G_SLACK_S = 30.0       # owner 07.12. (with the 45 s): he may arrive this long after the rider's time left


def _m(name):
    return sys.modules.get(name) or __import__(name)


def _mem(tac, now):
    m = tac.__dict__.get("_su1g")
    if m is None or now < m.get("last", now):   # a new battle (the tick runs back)
        m = tac.__dict__["_su1g"] = {"said": {}, "err": False, "last": now}
    m["last"] = now
    return m


def _say(tac, m, key, text, now):
    if now - m["said"].get(key, -1e9) >= SU1G_SAY_S:
        if len(m["said"]) > 60:
            m["said"].clear()
        m["said"][key] = now
        tac.log("SU1g: " + text)


def _err(tac, ex):
    m = tac.__dict__.setdefault("_su1g", {"said": {}, "err": False, "last": 0})
    if not m.get("err"):
        m["err"] = True
        tac.log("SU1g: error (%s: %s), SU1 as before" % (type(ex).__name__, ex))


def _rider(tac, u):
    SU = _m("twai_support")
    return SU._cav(tac, u) and _m("twai_relief2")._role(tac, u) != "elephant"


def ratio(tac, st, g, x, c, foes):
    """Forecast ratio of the general with the own rider c against the enemy rider x (twai_forecast.decide)."""
    span = _m("twai_reply").help_span(tac, st, g, x, foes)   # REPLY1b: way there, fight and way back
    return _m("twai_forecast").decide(tac, st, g, x, foes, tac.own(st), mates=(c["id"],), who="SU1g", span=span)[1]


def _why_not(tac, st, g, x, c, s, foes, sup, now):
    SU, GS, NR = _m("twai_support"), _m("twai_genstrike"), _m("twai_noretreat")
    share = GS.men_share(tac, g)
    if share < GS.H5_MEN_MIN:
        return "men share %.2f under %.2f" % (share, GS.H5_MEN_MIN), None
    if GS.striking(tac):
        return "H5 strike", None
    if now - sup.rest < SU.SU1_GEN_REST_S:
        return "rest after his last strike", None
    if any(e["id"] != x["id"] for e in NR.touching(g, foes)):
        return "in melee with another enemy", None
    eta = sup._eta(tac, g, x)
    lim = min(SU1G_REACH_S, s.get("t_left", 0.0) + SU1G_SLACK_S)   # owner 07.12.: 45 s (SU1: 32 s, +20 s)
    if eta is None or eta > lim:
        return "eta %s s over %.0f s" % ("?" if eta is None else "%.0f" % eta, lim), None
    GR = _m("twai_genradius")
    if GR.GN2_ON and GR._field(tac):
        e = GR._cutter(tac, st, g, (x["x"], x["z"]), GR.home(tac, st), foes, x["id"], True)
        if e is not None:
            return "%s cuts off the way back" % e["id"], None
    r = ratio(tac, st, g, x, c, foes)
    need = _m("twai_cmdcav").CMD4_GEN_R
    if r < need:
        return "forecast %.1f under %.1f" % (r, need), r
    return None, r


def _fight(tac, c, x):
    """True: own rider c in melee with the enemy rider x (a rider fight)."""
    return (not tac.is_general(c) and _rider(tac, c) and x is not None and _m("twai_support")._alive(x)
            and _rider(tac, x) and bool(_m("twai_noretreat").touching(c, [x])))


def owns(tac, s):
    """Hook in Support._gen_pick (late spots): True when SU1g judges this spot (a rider fight), not SU1's gang rule."""
    try:
        return SU1G_ON and _fight(tac, s["u"], s["foe"])
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return False


def pick(tac, st, g, foes, sup, now):
    """Hook in Support.general (no SU1 pick): (enemy rider, losing own rider, why) or None."""
    if not SU1G_ON:
        return None
    try:
        if sup.tick != now or not sup.late or not _m("twai_genstrike").mounted(tac, g):
            return None
        m, best = _mem(tac, now), None
        for s in sup.late.values():
            c, x = s["u"], s["foe"]
            if c["id"] == g["id"] or not _fight(tac, c, x):
                continue   # a rider fight only: the own rider in melee with the enemy rider
            why, r = _why_not(tac, st, g, x, c, s, foes, sup, now)
            if why:
                _say(tac, m, (c["id"], why.split(" ")[0]), "general %s cannot cover %s against %s: %s"
                     % (g["id"], c["id"], x["id"], why), now)
            elif best is None or r > best[0]:
                best = (r, x, c)
        if best is None:
            return None
        return best[1], best[2], "SU1g: stays with the losing rider %s, forecast %.1f" % (best[2]["id"], best[0])
    except Exception as ex:  # noqa: BLE001 (a running battle must not stop because of one rule)
        _err(tac, ex)
        return None


def started(tac, st, g, j, now):
    """Hook in Support.general after an SU1g start: marks the job and ends a running GEN3 strike of the general."""
    try:
        j["su1g"] = True
        gm = tac.__dict__.get("gen3")
        if gm and gm.get("job"):
            tid = gm["job"]["tid"]
            gm["job"], gm["out"], gm["back"], gm["rest"] = None, None, None, now
            if tac.gen_strike and tac.gen_strike[0] == tid:
                tac.gen_strike, tac.gen_hold = None, None
            _m("twai_strikecycle").forget(tac, g["id"])
            tac.log("SU1g: general %s leaves his GEN3 strike on %s to cover %s" % (g["id"], tid, j["for"]))
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)


def leave(tac, st, g, j, foes, now):
    """Hook in Support.general's end loop: why the general leaves an SU1g cover, or None."""
    if not SU1G_ON or not j.get("su1g"):
        return None
    try:
        GS = _m("twai_genstrike")
        share = GS.men_share(tac, g)
        if share < GS.H5_MEN_MIN:
            return "his men share %.2f under %.2f" % (share, GS.H5_MEN_MIN)
        lost = tac.losses(g["id"], now, 10)
        start = float(tac.init_men.get(g["id"]) or g["men"] or 1)
        if lost > SU1G_LOSS_10S * start:
            return "he lost %d men in 10 s (limit %.0f)" % (lost, SU1G_LOSS_10S * start)
        x, c = st["by_id"].get(j["foe"]), st["by_id"].get(j["for"])
        if x is not None and c is not None and _m("twai_support")._alive(c):
            r, need = ratio(tac, st, g, x, c, foes), _m("twai_cmdcav").CMD4_GEN_R
            if r < need:
                return "forecast %.1f under %.1f" % (r, need)
        return None
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return None
