"""twai_advhint.py - ADV45 (01.12.): Claude's missile and rider orders become hints for TWAI's own roles (owner rule
01.12.: "Claude should in general not do what TWAI already can. Claude advises (who hits whom, priorities), TWAI
executes.").

Evidence (session 20261201_000321): A1.10 (javelin foot) shot from inside a melee for 3 minutes under a PT1 task
(132 -> about 98 men) until PT1's loss check ended it; A1.5 (javelin riders) "runs down E1.4" became a 70 m shoot group
that flipped between PT1, SV1, guard and PU2 (28 samples). Both were "Plan:" groups, which about 17 modules exempt, so
the engine's own missile and rider rules did not apply.

Field battles only (twai_plantask.field), never the general (GN1 / GW3 / GH5 keep him), only attack and shoot:
(a) Missile units (missile foot, javelin riders with javelins; Tactician.eff_role): Claude's directive attack
    (Tactician.directive_groups, the old "shoots from 70 m" branch) or a PT1 attack/shoot task (twai_plantask._groups)
    makes no group and leaves the unit free. It writes a focus hint for the unit: ADV45_MISSILE_M metres off the
    distance in twai_startplan.missile_focus_m (missile_groups engage and pre-engage picks, CMD7a) and ADV45_HAMMER in
    twai_startplan.focus_bonus (flank_order pick: javelin riders are hammers by default). The "then" target of a part 1
    task gets the smaller ADV45_THEN_M / ADV45_THEN_HAMMER. SK1, SV1/SV2, MC1, CMD7a relieve and the rest lead as usual.
    Spear or pike target (twai_spearguard.spear_db / pike_db; review fix 01.12., I4): no hammer bonus, so the hint
    never makes a charge job on it; the missile metres stay (a throw from the normal skirmish distance).
(b) Riders (cavalry without a missile role, javelin riders out of javelins): a PT1 attack/shoot task and the plain
    directive attack on a non-spear target become TWAI's own rear job (twai_hammerside.job: Tactician.free_group kind
    "hammer", group "Flank <uid>"), as HS1 does for spear targets and attack_from. No "Plan:" or "Claude:" group.
    A rider's plan target that is a spear or pike unit is dropped (no group, no bonus, record "spear target dropped"):
    TWAI's roles decide, as for javelin riders whose javelins ran out on a spear target. Directive spear targets keep
    HS1's branch; rider() leaves a phalanx spear target that HS1 misses on the old plain path.
(c) Expiry: a hint counts only in the tick it was written (tac.tick). The directive or task writes it every tick while
    it lives, so it ends with the same timers (directive until and renewal, directive_lost, PT1 until, then, cap,
    failed, unreachable). Converted PT1 tasks get status "hint": not locked (twai_plantask.locked, spare), no PT2
    "took off its plan task" check (twai_plancheck._check), briefing row "A1.10: shoot E1.4 then E1.5 (plan 3) | hint,
    the engine executes (...)"; directive hints get a HINTS block in the briefing (brief_lines).
Kept: the directive stays in tac.directives (renewal, loss end, catchable, the Commander's renewal check).
State tac._adv45 {"hint": {uid: (tick, target, then, src, what)}, "said": set(), "err_t"}. Log "ADV45: ..." once per
unit, target and kind; "ADV45 error: ..." at most once per minute. Switch ADV45_ON (off = the old "Claude:" / "Plan:"
groups). Never raises."""
import sys

import twai_hammerside as HS
import twai_spearguard as SG   # SP1 spear and pike test (read only)

ADV45_ON = True    # 01.12.: on after the FX1 churn fixes (iv3 scene 4: 26 -> 15 active, owner flips 96 -> 53)
FX1_SET_ON = True  # GE3 FX1 fix 09.12. (owner, session 20261209_103058): in a settlement (village or siege, own gate, not
#                    ADV45's field gate) the guard box and GE3 send no rider into melee with a spear or pike unit (a rider
#                    with javelins only fires: twai_gen4.guard_fire) and no elephant at it (set_spear, box_free, set_hold)
ADV45_MISSILE_M = 120.0    # guessed: metres off the distance for Claude's target (focus rank 1 is 80 m, the hunt 90 m)
ADV45_THEN_M = 40.0        # guessed: for the "then" target of a part 1 plan task
ADV45_HAMMER = 60.0        # guessed: flank_order pick bonus for Claude's target (focus rank 1 is 40, 0.15 per metre)
ADV45_THEN_HAMMER = 20.0   # guessed: for the "then" target
ADV45_ERR_S = 60           # an error is logged at most once per this many seconds
KINDS = ("attack", "shoot")
STATUS = "hint"            # PT1 status of a converted task
BRIEF = "hint, the engine executes"
FOCUS, REAR, SPEAR = "missile focus", "TWAI's rear job", "spear target dropped, TWAI's roles decide"


def _T():
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _PT():
    return sys.modules.get("twai_plantask") or __import__("twai_plantask")


def _mem(tac):
    m = tac.__dict__.get("_adv45")
    if m is None:
        m = tac._adv45 = {"hint": {}, "said": set()}
    return m


def _err(tac, what, ex):
    try:
        m = _mem(tac)
        now = getattr(tac, "tick", 0) or 0
        if now - m.get("err_t", -10 ** 9) >= ADV45_ERR_S:
            m["err_t"] = now
            tac.log("ADV45 error: %s: %s" % (what, ex))
    except Exception:  # noqa
        pass


def _must(tac, uid):
    """ADV7c: a unit under Claude's must order stays on the old executing path (no hint conversion)."""
    GO = sys.modules.get("twai_grouporder")
    return bool(GO is not None and uid and GO.must_unit(tac, uid))


def _on(tac, uid=None):
    return ADV45_ON and _PT().field(tac) and not _must(tac, uid)


def kind(tac, u):
    """"missile" (shoots by a hint), "rider" (TWAI's rear job) or None (unchanged: foot, the general, no unit)."""
    if u is None or tac.is_general(u):
        return None
    T, r = _T(), tac.eff_role(u)
    if r == "missile_cav" or (T.is_missile(r) and not T.is_cav(r)):
        return "missile"
    return "rider" if T.is_cav(r) else None


def _write(tac, uid, target, then, src, what):
    m = _mem(tac)
    m["hint"][uid] = (getattr(tac, "tick", None), target, then, src, what)
    key = (uid, target, then, what)
    if key not in m["said"]:
        m["said"].add(key)
        tac.log("ADV45: %s %s %s%s is a hint: %s" % (
            uid, src, target, (" then %s" % then) if then else "",
            "the engine's missile roles shoot, Claude's target first" if what == FOCUS
            else "TWAI's rear job rides (twai_hammerside), no Claude/Plan group" if what == REAR
            else "no charge job on a spear or pike target, TWAI's roles decide"))


def _spear(tac, e):
    """A spear or pike unit (SP1's json and bridge test, D1 pike blocks): never a charge job from a hint."""
    return bool(e) and (SG.spear_db(tac, e) or SG.pike_db(tac, e))


def _assign(tac, st, u, x):
    now = st["tick"]
    old = tac.assign.get(u["id"], (None, now))
    tac.assign[u["id"]] = (x["id"], old[1] if old[0] == x["id"] else now)


def directive(tac, st, u, t):
    """directive_groups, missile branch: True = Claude's attack is a focus hint (no group, the unit stays free)."""
    try:
        if not _on(tac, u and u.get("id")) or kind(tac, u) != "missile":
            return False
        _write(tac, u["id"], t["id"], None, "directive", FOCUS)
        tac.notes[u["id"]] = "Directive hint: the engine shoots, %s first (ADV45)" % t["id"]
        return True
    except Exception as ex:  # noqa
        _err(tac, "directive", ex)
        return False


def rider(tac, st, u, t):
    """directive_groups, plain attack branch: True = the rider gets TWAI's rear job (HS.job) instead of "Claude:"."""
    try:
        if not _on(tac, u and u.get("id")) or kind(tac, u) != "rider" or _spear(tac, t):
            return False
        _assign(tac, st, u, t)
        _write(tac, u["id"], t["id"], None, "directive", REAR)
        return True
    except Exception as ex:  # noqa
        _err(tac, "rider", ex)
        return False


def plan(tac, st, u, x, t, foes=None):
    """twai_plantask._groups: None = the old "Plan:" group; False = a focus hint (no group, unit free); a group =
    TWAI's rear job for a rider."""
    try:
        if not _on(tac, u and u.get("id")) or t.get("kind") not in KINDS:
            return None
        k = kind(tac, u)
        then = t.get("then") if t.get("part") == 1 else None
        if k == "missile":
            _write(tac, u["id"], x["id"], then, "task", FOCUS)
            tac.notes[u["id"]] = "Plan hint: the engine shoots, %s first (ADV45)" % x["id"]
            return False
        if k == "rider" and _spear(tac, x):   # review fix 01.12. (I4): no rear job on spears or pikes
            _write(tac, u["id"], x["id"], then, "task", SPEAR)
            tac.notes[u["id"]] = "Plan hint: %s is a spear or pike unit, TWAI's roles decide (ADV45)" % x["id"]
            return False
        if k == "rider":
            _assign(tac, st, u, x)
            _write(tac, u["id"], x["id"], then, "task", REAR)
            return __import__("twai_arbiter").tag(HS.job(tac, u, x), "ADV45")   # FX3: the meter names ADV45
        return None
    except Exception as ex:  # noqa
        _err(tac, "plan", ex)
        return None


def ge3_spear(tac, u, c):
    """twai_genguard._why_not (GE3 sticky guard; review fix 01.12., iv3 scene 4 I4): with ADV45 on (field) a rider
    without javelins (not the general) and not in melee is not held on a spear or pike unit: the hint frees javelin
    riders, so the guard box takes them, and GE3 kept A1.2 on E1.5 after its javelins ran out (melee into the front
    at tick 190). A rider with javelins is not touched (G4 guard by fire keeps its throwing range)."""
    try:
        return bool(_on(tac, u and u.get("id")) and kind(tac, u) == "rider" and _spear(tac, c))
    except Exception as ex:  # noqa
        _err(tac, "ge3_spear", ex)
        return False


def unlocked(tac, st, uid, t):
    """twai_plantask.locked / spare, twai_plancheck._check: a converted task binds its unit no more."""
    try:
        if not _on(tac, uid) or not t.get("group") or t.get("kind") not in KINDS:
            return False
        return kind(tac, (st.get("by_id") or {}).get(uid)) is not None
    except Exception as ex:  # noqa
        _err(tac, "unlocked", ex)
        return False


def _rec(tac, uid):
    m = tac.__dict__.get("_adv45")
    r = m["hint"].get(uid) if ADV45_ON and m else None
    return r if r is not None and r[0] == getattr(tac, "tick", None) else None


def cmd4_yields(tac, uid):
    """FX1 (twai_cmdcav.candidates): a rider with a live missile focus hint of this tick is no CMD4 member (a soft
    preference: Claude's target wins over the cavalry group; KEEP, melee and F5 members stay). False with ADV45 off."""
    try:
        r = _rec(tac, uid)
        return bool(r is not None and r[4] == FOCUS)
    except Exception as ex:  # noqa
        _err(tac, "cmd4_yields", ex)
        return False


def box_free(tac, a, threats):
    """FX1 (Tactician.general_guard_groups): the threats a guard box unit may take; a rider without javelins is not
    sent on a spear or pike unit (ge3_spear), so the box and the GE3 drop do not take turns on it."""
    try:
        out = [e for e in threats if not ge3_spear(tac, a, e)]
        sk = [e for e in out if set_spear(tac, a, e) and not set_jav(tac, a)]   # GE3 FX1 fix 09.12. (settlement)
        if sk:
            _set_say(tac, a, sk, "skips the spear or pike threat")
        return [e for e in out if e not in sk]
    except Exception as ex:  # noqa
        _err(tac, "box_free", ex)
        return list(threats)


# ---------------------------------------------------------------- GE3 FX1 fix 09.12.: settlements
def settle(tac):
    """A settlement battle (village or siege: battle kind "siege", as VIL5 and DG1 tell it)."""
    return (getattr(tac, "battle", None) or {}).get("kind") == "siege"


def _elephant(tac, u):
    return (sys.modules.get("twai_elephant") or __import__("twai_elephant")).is_elephant(tac, u)


def _rider(tac, u):
    return bool(_T().is_cav(tac.eff_role(u)))


def set_jav(tac, u):
    """A rider that still has javelins (ammunition known and above 0; any cavalry role, not only missile_cav)."""
    try:
        a = u.get("ammo")
        return _rider(tac, u) and a is not None and float(a) > 0
    except (TypeError, ValueError):
        return False


def set_spear(tac, u, e):
    """GE3 FX1 fix: True when u (a rider or an elephant, not the general) must not take the spear or pike unit e as a
    melee job in a settlement. FX1_SET_ON off or a field battle: False (FX1 as before)."""
    if not FX1_SET_ON or u is None or e is None or e.get("routing") or not settle(tac) or tac.is_general(u):
        return False
    return (_rider(tac, u) or _elephant(tac, u)) and _spear(tac, e)


def set_hold(tac, u, e):
    """twai_genguard._why_not (before the GE6 hold): a GE3 guard u on the spear or pike unit e is released in a
    settlement, in melee too (the guard box gives a javelin rider a fire job instead)."""
    try:
        if set_spear(tac, u, e):
            _set_say(tac, u, [e], "is not held on the spear or pike unit as a GE3 guard")
            return True
        return False
    except Exception as ex:  # noqa
        _err(tac, "set_hold", ex)
        return False


def _set_say(tac, u, es, what):
    m = _mem(tac)
    key = ("set", u["id"], tuple(sorted(e["id"] for e in es)), what)
    if key not in m["said"]:
        m["said"].add(key)
        tac.log("FX1: %s %s %s in a settlement (%s)" % (u["id"], what, ", ".join(e["id"] for e in es),
                                                        "elephant" if _elephant(tac, u) else "rider"))


def missile_m(tac, u, e):
    """twai_startplan.missile_focus_m: metres off the distance for Claude's target (and its "then")."""
    try:
        r = _rec(tac, u["id"])
        if r is None or r[4] != FOCUS:
            return 0.0
        return ADV45_MISSILE_M if e["id"] == r[1] else ADV45_THEN_M if e["id"] == r[2] else 0.0
    except Exception as ex:  # noqa
        _err(tac, "missile_m", ex)
        return 0.0


def hammer_v(tac, u, e):
    """twai_startplan.focus_bonus: flank_order pick bonus for Claude's target of a javelin rider (and its "then")."""
    try:
        r = _rec(tac, u["id"])
        if r is None or r[4] != FOCUS or _spear(tac, e):   # review fix 01.12. (I4): no charge job on spears
            return 0.0
        return ADV45_HAMMER if e["id"] == r[1] else ADV45_THEN_HAMMER if e["id"] == r[2] else 0.0
    except Exception as ex:  # noqa
        _err(tac, "hammer_v", ex)
        return 0.0


def brief(tac, uid):
    """The end of a PT1 briefing row of a converted task."""
    r = _rec(tac, uid)
    return "%s (%s)" % (BRIEF, r[4] if r else "its normal role")


def brief_lines(tac, st):
    """Tactician.briefing: one row per live directive hint (plan task hints are in the PLAN TASKS rows)."""
    try:
        m = tac.__dict__.get("_adv45")
        if not ADV45_ON or not m:
            return []
        rows = ["  %s: attack %s (directive) | %s (%s)" % (uid, r[1], BRIEF, r[4])
                for uid, r in sorted(m["hint"].items()) if r[3] == "directive" and _rec(tac, uid) is r]
        return (["HINTS (Claude's directive targets, the engine executes):"] + rows) if rows else []
    except Exception as ex:  # noqa
        _err(tac, "brief_lines", ex)
        return []
