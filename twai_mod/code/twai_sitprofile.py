"""twai_sitprofile.py - LV5 (owner 25.11.): a situation profile on scales for the local planner (level easy).

Why: LV1 (twai_localplan.decide) and LV2 (twai_localreview.review) decided by fixed rules per case. The owner wants
the local commander to judge unusual situations by dimensions and to keep the whole battle in view, not single units.
profile(sit) reads the LV1/LV2 situation dict (live from twai_localplan.situation / twai_localreview.situation, or
from the LV3 corpus through twai_dev/tools/lv3_adapter.py) and returns scales with the raw value and a normalised one.
The planner weighs only inside the owner rules (twai_dev/docs/karte): the posture stays PS1 (field.3), JG1 safety,
spear fronts, the block on pikes and every other hard limit stay in decide and review.

  profile(sit) -> dict (schema below), pure, never raises on missing keys (scales without data are None)
  text(p)      -> "profile: power 1.7 strong, cavalry 0.7 weak, missiles 0 none, quality high, speed slow, pikes 0.25"
Switch LV5_ON. With LV5_ON False decide and review call nothing here and decide as before LV5.

Scales (ratio scales: raw = own / his, norm = log2(raw) clipped to -1..1, so 0.5 is -1, 1 is 0, 2 is 1; share
scales: raw = norm = 0..1 of the own army; word = the bucket the planner reads):
  power      total power (recruitment cost times share of men left, tac.power; men when a unit has no power)
  cavalry    share (own riders incl. a mounted general, of own power) and superiority (own riders / his riders)
  shock      his shock riders (shock and melee cav, chariots, a mounted general) against our cover (own melee riders
             plus plain spear foot, power); logged only: the escort stays whenever he has shock riders (spears.13)
  missiles   share and superiority (missile foot, javelin riders, artillery)
  quality    cost per man ratio (power / men) and the men count ratio (mass)
  speed      mean speed_run own and his, the slowest own line unit, "outruns" (own slowest faster than his fastest)
  pikes      share of own and his men in pike units (and in blocks: pike or hoplite phalanx)
  elephants, chariots  count and power share per side
  general    his general: "exposed" (no unit of his within GUARD_M or ahead of his line), "guarded", None (no data)
  posture    side (attack/defend), posture (PS1), tick, timer None (no battle clock in the state, common.4)
  battle     reviews: balance [own, his], lost_per_minute [own, his], trend (balance points over the rate window)
  terrain    {"high_ground", "forest", "river"}: None until TR1 fills them
"""
import math

LV5_ON = True               # LV5 (owner wish: every new switch on)

# Thresholds (guessed, calibrated on the LV3 corpus: twai_dev/tools/lv3_compare.py, profile column)
STRONG = 1.1                # ratio over this: "strong" (power, cavalry, missiles)
VERY = 2.0                  # ratio at or over this: "very strong"; at or under 1 / VERY: "very weak"
WEAK = 0.9                  # ratio under this: "weak"
QUAL_HIGH = 1.25            # cost per man ratio at or over this: quality "high"; at or under 1 / QUAL_HIGH: "low"
SPEED_EDGE = 0.1            # mean speed ratio more than this off 1.0: "fast" or "slow"
GUARD_M = 80.0              # his general with no unit of his this close is "exposed"
AHEAD_M = 30.0              # ... or this far ahead of his line centre towards us
CAP = 9.9                   # a ratio against nothing (he has no riders) is shown as this

# Where the planner weighs (guessed, inside the owner rules; calibrated on the LV3 corpus, see Nachtrag_LV5)
CAV_HOLD = 1.0 / 1.3        # cavalry superiority under this (his riders 1.3 times ours, the CH1 figure of cavalry.14
                            # turned round): no rider start task deep on his missiles, the hammer avoids his riders
RESERVE_POWER = WEAK        # start power ratio under this: keep RESERVE_N units back (hold back when weaker) ...
RESERVE_N = 1
RESERVE_MIN_UNITS = 6       # ... only with at least this many own foot units (a line 2 unit becomes the reserve)
LOSE_BALANCE = 45           # review, losing when two of three signs hold: balance under this, own losses per minute
LOSE_RATE_X = 2.0           # over LOSE_RATE_X times his (own at least LOSE_RATE_MIN, twai_verdict RATE_MIN), power
LOSE_RATE_MIN = 2.0         # ratio now under WEAK; or balance under LOSE_BALANCE_HARD alone. Then the foot holds the
LOSE_BALANCE_HARD = 40      # line and only riders finish a shaken enemy (rule 6)

RIDER_CLS = ("shock_cav", "melee_cav", "missile_cav", "general")
SHOCK_CLS = ("shock_cav", "melee_cav", "chariot")
MISSILE_CLS = ("missile_inf", "missile_cav", "javelin_inf", "artillery")
PLAIN_SPEAR_CLS = ("spear_inf",)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _mounted(u):
    if u.get("mounted") is not None:
        return bool(u["mounted"])
    return u.get("class") in RIDER_CLS + ("chariot",) or u.get("arm") == "cavalry"


def rider(u):
    """A cavalry unit (riders, a mounted general), no chariot and no elephant."""
    return _mounted(u) and u.get("class") not in ("chariot", "elephant")


def _shock(u):
    return u.get("class") in SHOCK_CLS or (u.get("general") and rider(u) and u.get("class") != "missile_cav")


def _missile(u):
    return bool(u.get("missile")) or u.get("class") in MISSILE_CLS


def _speed(u):
    """speed_run: a number (live, twai_localplan.situation) or [walk, run] (LV3 corpus briefing)."""
    v = u.get("speed")
    if isinstance(v, (list, tuple)):
        v = v[-1] if v else None
    return _num(v)


def _ratio(a, b):
    if a is None or b is None:
        return None
    if b <= 0:
        return None if a <= 0 else CAP
    return round(min(CAP, a / b), 2)


def _norm(r):
    if r is None:
        return None
    if r <= 0:
        return -1.0
    return round(max(-1.0, min(1.0, math.log(r, 2))), 2)


def _word(r, zero="none"):
    if r is None:
        return None
    if r <= 0:
        return zero
    if r >= VERY:
        return "very strong"
    if r > STRONG:
        return "strong"
    if r <= 1.0 / VERY:
        return "very weak"
    if r < WEAK:
        return "weak"
    return "even"


def _pos(u):
    p = u.get("pos")
    return (float(p[0]), float(p[1])) if p and len(p) >= 2 and p[0] is not None and p[1] is not None else None


def _cent(units):
    ps = [p for p in (_pos(u) for u in units) if p is not None]
    if not ps:
        return None
    return (sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps))


def profile(sit):
    """The situation profile (schema in the module docstring). Pure: same situation, same profile."""
    own = [u for u in sit.get("own") or [] if (u.get("men") or 0) > 0]
    his = [e for e in sit.get("his") or [] if (e.get("men") or 0) > 0]
    every = own + his
    basis = "power" if every and all(u.get("power") is not None for u in every) else "men"

    def pw(units):
        return float(sum((_num(u.get("power")) or 0.0) if basis == "power" else float(u.get("men") or 0)
                         for u in units))

    def men(units):
        return float(sum(int(u.get("men") or 0) for u in units))
    po, ph = pw(own), pw(his)
    p = {"basis": basis, "known": bool(own) and bool(his) and ph > 0}
    r = _ratio(po, ph) if p["known"] else None     # his army not seen (no units): unknown, never "very strong"
    p["power"] = {"raw": r, "norm": _norm(r), "word": _word(r) or "unknown", "own": round(po), "his": round(ph)}

    # cavalry (riders incl. a mounted general)
    co, ch = pw([u for u in own if rider(u)]), pw([e for e in his if rider(e)])
    r = _ratio(co, ch)
    p["cavalry"] = {"raw": r, "norm": _norm(r), "word": _word(r) if (co or ch) else "none",
                    "share": round(co / po, 2) if po else 0.0, "his_share": round(ch / ph, 2) if ph else 0.0}

    # his shock riders against our cover (own melee riders and plain spear foot)
    so = pw([e for e in his if _shock(e)])
    cover = pw([u for u in own if (rider(u) and not _missile(u)) or (u.get("class") in PLAIN_SPEAR_CLS)])
    r = _ratio(cover, so)
    p["shock"] = {"raw": r, "norm": _norm(r), "word": _word(r) if (so or cover) else "none", "his": round(so),
                  "cover": round(cover)}

    # missiles
    mo, mh = pw([u for u in own if _missile(u)]), pw([e for e in his if _missile(e)])
    r = _ratio(mo, mh)
    p["missiles"] = {"raw": r if (mo or mh) else 0.0, "norm": _norm(r), "word": _word(r) if (mo or mh) else "none",
                     "share": round(mo / po, 2) if po else 0.0, "his_share": round(mh / ph, 2) if ph else 0.0}

    # quality against mass
    mno, mnh = men(own), men(his)
    cpm_o = po / mno if mno and basis == "power" else None
    cpm_h = ph / mnh if mnh and basis == "power" else None
    q = _ratio(cpm_o, cpm_h)
    mass = _ratio(mno, mnh)
    qw = None if q is None else "high" if q >= QUAL_HIGH else "low" if q <= 1.0 / QUAL_HIGH else "even"
    p["quality"] = {"raw": q, "norm": _norm(q), "word": qw, "cost_per_man": [round(cpm_o, 1) if cpm_o else None,
                                                                            round(cpm_h, 1) if cpm_h else None],
                    "mass": mass, "mass_norm": _norm(mass), "men": [int(mno), int(mnh)]}
    if not p["known"]:      # nothing of his seen: no ratio says anything (the planner then changes nothing)
        for k in ("cavalry", "shock", "missiles", "quality"):
            p[k].update({"raw": None, "norm": None, "word": "unknown"})
        p["quality"].update({"mass": None, "mass_norm": None})

    # army speed
    def speeds(units):
        return [s for s in (_speed(u) for u in units) if s]
    so_, sh_ = speeds(own), speeds(his)
    roles = (sit.get("default_plan") or {}).get("roles") or {}
    line = speeds([u for u in own if roles.get(u["id"]) in ("line1", "line2") and not u.get("general")])
    if so_ and sh_:
        mo_, mh_ = sum(so_) / len(so_), sum(sh_) / len(sh_)
        r = round(mo_ / mh_, 2)
        sw = "fast" if r > 1.0 + SPEED_EDGE else "slow" if r < 1.0 - SPEED_EDGE else "even"
        p["speed"] = {"raw": r, "norm": _norm(r), "word": sw, "mean": [round(mo_, 1), round(mh_, 1)],
                      "slowest_line": round(min(line), 1) if line else None, "outruns": min(so_) > max(sh_)}
    else:
        p["speed"] = {"raw": None, "norm": None, "word": None, "mean": None, "slowest_line": None, "outruns": None}

    # pikes and blocks
    p["pikes"] = {"raw": round(men([u for u in own if u.get("pike")]) / mno, 2) if mno else 0.0,
                  "his": round(men([e for e in his if e.get("pike")]) / mnh, 2) if mnh else 0.0,
                  "block": round(men([u for u in own if u.get("block")]) / mno, 2) if mno else 0.0,
                  "his_block": round(men([e for e in his if e.get("block")]) / mnh, 2) if mnh else 0.0}
    p["pikes"]["norm"] = p["pikes"]["raw"]

    # elephants and chariots
    for k in ("elephant", "chariot"):
        uo, uh = [u for u in own if u.get("class") == k], [e for e in his if e.get("class") == k]
        p[k + "s"] = {"own": len(uo), "his": len(uh), "raw": round(pw(uo) / po, 2) if po else 0.0,
                      "his_share": round(pw(uh) / ph, 2) if ph else 0.0}
        p[k + "s"]["norm"] = p[k + "s"]["raw"]

    # his general exposed or guarded
    eg = (sit.get("enemy_general") or {}).get("unit")
    gen = next((e for e in his if e["id"] == eg), None) or next((e for e in his if e.get("general")), None)
    gw, gd, ga = None, None, None
    if gen is not None and _pos(gen):
        rest = [e for e in his if e["id"] != gen["id"] and _pos(e)]
        if rest:
            gd = min(math.hypot(_pos(e)[0] - _pos(gen)[0], _pos(e)[1] - _pos(gen)[1]) for e in rest)
            oc, hc = _cent(own), _cent(rest)
            if oc and hc:
                dx, dz = oc[0] - hc[0], oc[1] - hc[1]
                n = math.hypot(dx, dz) or 1.0
                ga = ((_pos(gen)[0] - hc[0]) * dx + (_pos(gen)[1] - hc[1]) * dz) / n
            gw = "exposed" if gd > GUARD_M or (ga is not None and ga > AHEAD_M) else "guarded"
        else:
            gw = "exposed"
    p["general"] = {"word": gw, "raw": round(gd) if gd is not None else None,
                    "ahead": round(ga) if ga is not None else None, "norm": 1.0 if gw == "exposed" else 0.0
                    if gw == "guarded" else None}

    # posture and timer, battle picture (reviews), terrain (TR1)
    dp = sit.get("default_plan") or {}
    p["posture"] = {"side": sit.get("side"), "word": dp.get("posture"), "tick": sit.get("tick"), "timer": None}
    bs = sit.get("battle_state") or {}
    bal = bs.get("balance")
    p["battle"] = {"label": bs.get("label"), "balance": list(bal) if bal else None,
                   "lost_per_minute": list(bs["lost_per_minute"]) if bs.get("lost_per_minute") else None,
                   "trend": bs.get("trend"),
                   "norm": round((float(bal[0]) - 50.0) / 50.0, 2) if bal else None}
    p["terrain"] = {"high_ground": None, "forest": None, "river": None}
    p["terrain"].update({k: v for k, v in (sit.get("terrain") or {}).items() if k in p["terrain"]})   # TR1 facts
    return p


# ---------------------------------------------------------------- weighing helpers (pure, read by LV1 and LV2)

def _raw(p, k):
    return ((p or {}).get(k) or {}).get("raw")


def riders_held(p):
    """LV1: his riders clearly outclass ours (cavalry superiority under CAV_HOLD): no rider start task behind his line
    (CH1 would hold them anyway, cavalry.14; the hammer and CH1 lead). False without data."""
    r = _raw(p, "cavalry")
    return r is not None and r < CAV_HOLD


def reserve(p, n_units, base):
    """LV1: min_reserve (units of role reserve kept back until the decisive moment). Weaker at the start (power under
    RESERVE_POWER) with at least RESERVE_MIN_UNITS own foot units: hold RESERVE_N back. Else the default plan's value."""
    r = _raw(p, "power")
    if r is not None and r < RESERVE_POWER and n_units >= RESERVE_MIN_UNITS:
        return max(int(base or 0), RESERVE_N)
    return int(base or 0)


def hammer_side(p, side, his_rider_offsets):
    """LV1: with his riders clearly stronger (riders_held) and all of them on one wing (offsets, - left, + right of
    our centre), the hammer goes to the other wing. Else side unchanged."""
    offs = [o for o in his_rider_offsets if o is not None]
    if not riders_held(p) or not offs:
        return side
    if all(o < 0 for o in offs):
        return "right"
    if all(o > 0 for o in offs):
        return "left"
    return side


def losing(p):
    """The whole picture says the battle goes against us: two of the signs balance under LOSE_BALANCE, own losses per
    minute over LOSE_RATE_X times his (own at least LOSE_RATE_MIN, as the LOST1 sign), power ratio now under WEAK;
    or the balance under LOSE_BALANCE_HARD alone. None without balance or loss data."""
    b = p.get("battle") or {}
    bal, lpm = b.get("balance"), b.get("lost_per_minute")
    pr = (p.get("power") or {}).get("raw")
    if not bal and not lpm:
        return None
    sig = 0
    if bal:
        if float(bal[0]) < LOSE_BALANCE_HARD:
            return True
        sig += float(bal[0]) < LOSE_BALANCE
    if lpm and len(lpm) == 2 and lpm[0] is not None and lpm[1] is not None:
        sig += float(lpm[0]) >= LOSE_RATE_MIN and float(lpm[0]) > LOSE_RATE_X * float(lpm[1])
    if pr is not None:
        sig += pr < WEAK
    return sig >= 2


def hold_line(p):
    """LV2: no foot unit leaves the line to finish a shaken enemy (rule 6; riders still may) while losing() says the
    battle goes against us. The helpers of rule 5 stay (common.11: every free side of a bound attacker)."""
    return losing(p) is True


def effects(p, kind):
    """Short list of what the profile changes in this answer, for the LV5 log line."""
    out = []
    if kind == "start":
        if riders_held(p):
            out.append("riders held back (cavalry %s under %.2f)" % (_raw(p, "cavalry"), CAV_HOLD))
        r = _raw(p, "power")
        if r is not None and r < RESERVE_POWER:
            out.append("reserve kept when %d+ units (power %s)" % (RESERVE_MIN_UNITS, r))
    else:
        if hold_line(p):
            out.append("foot holds the line, only riders finish")
    return out


def text(p):
    """One short line for the log."""
    def f(v, nd=1):
        return "?" if v is None else ("%d" % v if float(v) == int(v) else ("%." + str(nd) + "f") % v)
    pw, cv, ms = p.get("power") or {}, p.get("cavalry") or {}, p.get("missiles") or {}
    q, sp, pk = p.get("quality") or {}, p.get("speed") or {}, p.get("pikes") or {}
    parts = ["power %s %s" % (f(pw.get("raw")), pw.get("word") or "unknown"),
             "cavalry %s %s" % (f(cv.get("raw")), cv.get("word") or "unknown"),
             "missiles %s %s" % (f(ms.get("raw")), ms.get("word") or "unknown"),
             "quality %s" % (q.get("word") or "unknown"),
             "mass %s" % f(q.get("mass")),
             "speed %s" % (sp.get("word") or "unknown"),
             "pikes %s" % f(pk.get("raw"), 2)]
    sh = p.get("shock") or {}
    if sh.get("his"):
        parts.append("cover %s %s" % (f(sh.get("raw")), sh.get("word")))
    for k in ("elephants", "chariots"):
        e = p.get(k) or {}
        if e.get("own") or e.get("his"):
            parts.append("%s %d/%d" % (k, e.get("own") or 0, e.get("his") or 0))
    g = (p.get("general") or {}).get("word")
    if g:
        parts.append("his general %s" % g)
    b = p.get("battle") or {}
    if b.get("balance"):
        parts.append("balance %s" % b["balance"][0])
    if p.get("basis") == "men":
        parts.append("(by men)")
    return "profile: " + ", ".join(parts)


def log_line(sit, kind):
    """("LV5: profile ...; weighs: ...", profile) for the start plan (kind "start") or a review, (None, None) with
    LV5_ON off. The raw values go into the plans log record (key "profile")."""
    if not LV5_ON:
        return None, None
    try:
        p = profile(sit)
        eff = effects(p, kind)
        return "LV5: " + text(p) + ("; weighs: " + ", ".join(eff) if eff else ""), p
    except Exception as ex:  # noqa: BLE001 (the log line never stops a plan)
        return "LV5 error: %s: %s" % (type(ex).__name__, ex), None
