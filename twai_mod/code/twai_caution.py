"""twai_caution.py - CAU1: attack against caution in the ARB5 resolver (13.12.2026, plan TWAI_Schiedsrichter_Umbau 5.1 and 5.2).

Why: the caution rules (SP2 no recharge, SCV1 general out, VIL5 way check, FX1 hold, village knot ...) are hard
vetoes inside their own modules; none reads the commander's goal. CAU1 makes the weighing one place: a caution rule
OFFERS its alternative (a hold, a stay, a wait) as a proposal (`offer`), and the resolver rule `rule` weighs it against
the attack that today's group (or another candidate) gives the unit:

    T = twai_judge.threshold(tac, kind, risk)        (T_GOAL[goal] + KIND_OFF[kind] + K_RISK * risk)
    attack wins at ratio >= T, a unit that was on caution needs T + KU1_HYST
    caution wins at ratio < T, a unit that was on attack falls to caution only below T - KU1_HYST
    goal "save the army": caution always (T is infinite)

The loser leaves the candidate list (pattern twai_arb5b.rule), the list never gets empty. A caution proposal whose
attack target (or way point) is not what a candidate gives the unit drops out. Melee, emergency and exit candidates
are never the loser (ARB3 and the rescues stay as they are).
The ratio comes from existing functions only: `ratio_of` (rider or general: twai_gangpower.strength plus the own
units bound to the target, as twai_elstrength.gang; elephant: twai_elstrength.gang) and `ratio_way` (twai_grpcheck.mover,
out["r"], VIL5). No new strength measure.
Wiring (all behind CAU1_ON, default OFF until the owner has read the KU1 shadow table): twai_propose.register("CAU1",
rule) at the end of this file, twai_propose.fam (family "caution", live only with CAU1_ON), twai_arb5b.tier / score /
active (tier caution 300, GOAL_SHIFT columns below), twai_arbiter.OWNERS row "CAU1 ", twai_commit.ADAPTERS "CAU1".
Switched off nothing runs but the one switch check. No caution rule offers yet: the sources (SP2, SCV1, VIL5, FX1,
GE1 fire stage 3, village knot) are hard vetoes inside their own modules and are switched over one by one later
(<ID>_SOFT_ON, plan step 4); `offer` is their entry point.
Log "CAU1: <unit> <target> ratio r T t goal g -> attack|caution (<rule>)" (one per unit per CAU1_SAY_S), "CAU1 error".
State tac._cau1. Never raises."""
import math

CAU1_ON = False           # owner 13.12.: stays OFF until he has seen the KU1 shadow table
CAU1_SAY_S = 10           # one log line per unit per this many seconds
CAU1_MEM_S = 20           # a hysteresis memory older than this is forgotten
ALN1_R_M_DEFAULT = 80.0   # helpers of the target count within this (twai_alone.ALN1_R_M is read when present)
SAME_M = 12.0             # a way point this close to the offered one is the same way (twai_propose.ARB5_SAME_M)

# risk per caution rule (plan section 8); GE1 fire stage 3 has no value yet (owner), so it is not a source
RISK = {"SP2": 0.8, "SCV1": 1.0, "FX1": 0.6, "VIL5": 0.3, "VIL4d": 0.4}
SOURCES = tuple(RISK)
PROTECTED_CLS = ("exit", "emergency", "melee")   # never the loser: rescue, escape and the melee stay
# CMD2 goal -> {tier: shift} added by twai_arb5b.score only with CAU1_ON (plan 5.1; "break the stand-off" formation +200
# already exists in twai_arb5b.GOAL_SHIFT and is not added twice)
SHIFT = {
    "hold": {"formation": 300, "caution": 100},
    "win time": {"formation": 300, "caution": 150},
    "attack": {"caution": -150},
    "break the stand-off": {"caution": -250},
    "pursue": {"caution": -250},
    "save the army": {"caution": 400},
}
TIER_CAUTION = 300        # base of the caution tier (twai_arb5b.TIER_BASE["caution"])


def _mod(name):
    from twai_unitq import mod_get
    return mod_get(name)


def _swallow(tac, exc, default=None):
    return _mod("twai_diag").swallow(getattr(tac, "log", None), "CAU1", exc, default)


def on():
    return bool(CAU1_ON)


def soft(tac, st):
    """The caution rules offer instead of vetoing: CAU1 on, the ARB5 resolver on this tick, a field battle (a siege,
    a sea or a landing battle is never touched). Never raises."""
    if not CAU1_ON:
        return False
    try:
        return bool(_mod("twai_propose").on(st)) and bool(_mod("twai_arbclaim").field(tac))
    except Exception as e:  # noqa: BLE001
        return _swallow(tac, e, False)


def shift(gl, tier):
    """The goal shift of a tier column that CAU1 adds (0 with CAU1_ON False)."""
    if not CAU1_ON:
        return 0
    return (SHIFT.get(gl) or {}).get(tier, 0)


def _mem(tac, now):
    m = tac.__dict__.get("_cau1")
    if not isinstance(m, dict) or (now is not None and now < m.get("t", -1)):   # a new battle
        m = tac.__dict__["_cau1"] = {"t": now, "was": {}, "said": {}, "n": {"attack": 0, "caution": 0, "drop": 0},
                                     "offers": {}}
    m["t"] = now
    return m


# ---------------------------------------------------------------- ratio from existing functions

def _r_m():
    try:
        return float(_mod("twai_alone").ALN1_R_M)
    except Exception:  # noqa: BLE001
        return ALN1_R_M_DEFAULT


def ratio_of(tac, st, u, e, kind="rider_foot", foes=None, bound=()):
    """The local ratio of unit u against target e (1.0 = even). Elephant: twai_elstrength.gang. Rider or general:
    twai_gangpower.strength(u, e, helpers of e within ALN1_R_M) summed over u and the own units bound to e, times the
    flank factor (as twai_elstrength.gang). None on an error."""
    try:
        UQ = _mod("twai_unitq")
        foes = foes if foes is not None else [x for x in (st.get("units") or ()) if x.get("side") == "E"]
        if kind == "elephant":
            return _mod("twai_elstrength").gang(tac, u, e, list(bound), foes)
        GP = _mod("twai_gangpower")
        rm = _r_m()
        hl = [f for f in foes if f["id"] != e["id"] and UQ.alive(f) and UQ.dist_xz(f, e) <= rm]
        ms = [u] + [a for a in bound if a["id"] != u["id"]]
        return sum(GP.strength(tac, m, e, hl) for m in ms) * GP.flank_u(tac, ms, [e] + hl)
    except Exception as ex:  # noqa: BLE001
        return _swallow(tac, ex, None)


def ratio_way(tac, st, u, x, mates=(), min_r=None, extra_s=0.0, rider=True):
    """The VIL5 ratio of rider u's way to enemy x: out["r"] of twai_grpcheck.mover. None on an error."""
    try:
        out = {}
        _mod("twai_grpcheck").mover(tac, st, u, x, mates, min_r, extra_s, rider, out)
        return out.get("r")
    except Exception as ex:  # noqa: BLE001
        return _swallow(tac, ex, None)


# ---------------------------------------------------------------- the offer

def _key(against):
    if isinstance(against, (tuple, list)) and len(against) >= 2:
        return ("pt", round(float(against[0])), round(float(against[1])))
    return against


def offer(tac, st, uid, src, alt_group, against, ratio, risk=None, why="", kind="line", now=None):
    """A caution rule offers its alternative group alt_group (a hold, a stay) for unit uid against the attack on
    `against` (an enemy id, or a way point (x, z)) with the local ratio. Offer again every tick. Returns the record
    or None (CAU1 off, no field battle, unknown src, no group). Never raises."""
    if not CAU1_ON:
        return None
    try:
        if src not in RISK or not isinstance(alt_group, dict) or ratio is None or not soft(tac, st):
            return None
        now = (st or {}).get("tick") if now is None else now
        risk = RISK[src] if risk is None else risk
        g = dict(alt_group, name="CAU1 %s %s" % (src, uid), units=[uid])
        label = "CAU1 %s %s" % (src, against if not isinstance(against, (tuple, list)) else "way")
        rec = _mod("twai_propose").propose(tac, uid, "job", ("caution", _key(against)), src, cls="safety", level="F",
                                           why=why, urgency=risk, group=g, label=label, now=now)
        if rec is not None:
            rec["cau"] = {"against": _key(against), "ratio": float(ratio), "risk": float(risk), "kind": kind,
                          "src": src}
        return rec
    except Exception as e:  # noqa: BLE001
        return _swallow(tac, e, None)


def offering(tac, uid, now):
    """ARB7b adapter (twai_commit.ADAPTERS): True while uid has a caution offer of this or last tick."""
    try:
        d = ((tac.__dict__.get("_prop") or {}).get(uid) or {}).get("job") or {}
        return any(r.get("cau") is not None and r.get("t") is not None and now - r["t"] <= 1 for r in d.values())
    except Exception as e:  # noqa: BLE001
        return _swallow(tac, e, False)


# ---------------------------------------------------------------- the rule

def _gives(c, uid, against):
    """True when candidate c gives uid the attack on `against` (an enemy id) or the way to the point."""
    g = c.get("group")
    if g is None:
        return False
    o = _mod("twai_meleeclaim")._job_order(g, uid)
    if not o or o[0] is None:
        return False
    if isinstance(against, tuple) and against and against[0] == "pt":
        return (o[0] == "move" and len(o) > 2 and o[1] is not None and o[2] is not None
                and math.hypot(float(o[1]) - against[1], float(o[2]) - against[2]) <= SAME_M)
    return o[0] == "attack" and o[1] == against


def weigh(tac, uid, cau, now, gl=None):
    """(attack?, T, goal) for one offer record's cau dict, with the per unit hysteresis memory. Never raises."""
    KU = _mod("twai_judge")
    gl = gl or KU.goal(tac)
    t = KU.threshold(tac, cau["kind"], cau["risk"], gl)
    m = _mem(tac, now)
    k = (uid, cau["against"], cau["src"])
    was = m["was"].get(k)
    if was is not None and now - was[1] > CAU1_MEM_S:
        was = None
    prev = was[0] if was else None
    r = cau["ratio"]
    if gl == "save the army" or math.isinf(t):
        atk = False
    elif prev == "caution":
        atk = r >= t + KU.KU1_HYST
    elif prev == "attack":
        atk = r >= t - KU.KU1_HYST
    else:
        atk = r >= t
    m["was"][k] = ("attack" if atk else "caution", now)
    return atk, t, gl


def _say(tac, m, uid, now, text):
    if now - m["said"].get(uid, -10 ** 9) >= CAU1_SAY_S:
        m["said"][uid] = now
        _mod("twai_unitq").log(tac, text)


def rule(tac, uid, dim, cands, now):
    """Resolver family rule (twai_propose.register): the weighing of 5.2. Caution offers of uid against the attacks
    of the other candidates: the loser leaves the list, a caution offer that no candidate attacks drops out. Never
    empties the list, never raises. CAU1 off: the list as it is."""
    if not CAU1_ON or dim != "job":
        return cands
    try:
        cau = [c for c in cands or () if c.get("cau") is not None]
        if not cau:
            return cands
        if not _mod("twai_arbclaim").field(tac):   # a siege, sea or landing battle: no weighing, no offer stays
            return [c for c in cands if c.get("cau") is None] or cands
        m = _mem(tac, now)
        gl = _mod("twai_judge").goal(tac)
        drop = set()
        for c in cau:
            a = c["cau"]
            attackers = [x for x in cands if x.get("cau") is None and x.get("cls") not in PROTECTED_CLS
                         and x.get("src") != "ARB3" and _gives(x, uid, a["against"])]
            if not attackers:   # another target or way: the offer does not belong to the finished group
                drop.add(id(c))
                m["n"]["drop"] += 1
                continue
            atk, t, _gl = weigh(tac, uid, a, now, gl)
            m["n"]["attack" if atk else "caution"] += 1
            _say(tac, m, uid, now, "CAU1: %s %s ratio %.2f T %.2f goal %s -> %s (%s)" % (
                uid, a["against"], a["ratio"], t, gl, "attack" if atk else "caution", a["src"]))
            if atk:
                drop.add(id(c))
            else:
                drop.update(id(x) for x in attackers)
        out = [c for c in cands if id(c) not in drop]
        return out or cands
    except Exception as e:  # noqa: BLE001
        return _swallow(tac, e, cands)


def summary(tac):
    """The counters {attack, caution, drop} of the battle (tools and tests)."""
    return dict((tac.__dict__.get("_cau1") or {}).get("n") or {})


try:   # register the weighing in ARB5's resolver (twai_propose has no import of this module at load)
    _mod("twai_propose").register("CAU1", rule)
except Exception:  # noqa: BLE001
    pass
