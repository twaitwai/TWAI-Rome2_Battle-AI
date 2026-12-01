"""twai_ridercast.py - PF1 (orchestrator 23.11., game test 20261123_151227 battle 1): the GN1 forecast runs BEFORE a plan
task of a rider against free enemy cavalry starts, not only when it is already deep in the enemy's reach.

Finding: plan 1 (15:15:59, tick 62) gave A1.5 (75 javelin riders) "shoot E1.1 then E1.3 rear"; E1.1 was the enemy
general's guard (free, Chg48, +4 vs cavalry). twai_plancheck.failed skips the forecast for missile roles, so it ran
only when the javelins were gone (Tactician.eff_role turns an empty javelin rider into melee_cav) at 15:16:42, tick 199:
"forecast A1.5 vs E1.1 ... ratio 0.4". By then the rider stood 280 m deep next to E1.1, E1.2 and E1.5 without
javelins, and it routed 11 s later.

Rule (plan intake twai_plancheck._take and the running check twai_plancheck.failed; switch PF1_ON):
- A plan task of a rider (kind cav or a cavalry role, the general too) whose target is free enemy cavalry
  (Tactician.is_free_cav) gets the forecast (twai_forecast.decide, who "PF1") at intake.
- attack (or a javelin rider without javelins): no go -> refused, "forecast lost (ratio r) against free enemy cavalry".
  The refusal goes the normal PT1 way (log line "PT1: task ... refused", answer warnings, next briefing) and the unit
  gets the "refused" lock as for the other PT1 refusals.
- shoot by a javelin rider with javelins: no go -> shortened. The task stays, but it ends (twai_plancheck.failed ->
  PT1 failure route: back to its role, Claude asked "Plan task broken") once the rider has PF1_AMMO_END or less of the
  javelins it had at intake. It comes back with javelins, so SV1 still evades for it (an empty rider gets no evade).
- The then target: an attack then on free enemy cavalry with no go is dropped (as twai_plancheck drops a then target
  that it refuses); a shoot then is shortened the same way when part 2 begins (checked in failed).
- Mates: other riders of the same answer (or running tasks) on the same enemy count as the rider's own side
  (FC.decide mates), so a planned two or three rider attack is judged together, not one by one.
- Field battles only (twai_plantask.field, as the 18.11. PT1 releases): sieges and settlements stay as before.
Log "PF1: <uid> <action> <E>: forecast <r> below go (free enemy cavalry): refused | shortened, ends at 30 % javelins".
Never raises (None on errors: the task goes on as before). Switch off: PT1 exactly as before.
"""
import sys

PF1_ON = True            # owner go 23.11. (new switches on); False = PT1 exactly as before
PF1_AMMO_END = 0.30      # guessed: a shortened shoot task ends at this share of the javelins it had at intake


def _T():
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _FC():
    return sys.modules.get("twai_forecast") or __import__("twai_forecast")


def rider(tac, u):
    try:
        return u.get("kind") == "cav" or _T().is_cav(tac.db.role_of(u))
    except Exception:  # noqa: BLE001
        return u.get("kind") == "cav"


def javelins(tac, u):
    """True for a missile rider (json role) that still has ammunition."""
    try:
        return tac.db.role_of(u) == "missile_cav" and (u.get("ammo") or 0) > 0
    except Exception:  # noqa: BLE001
        return False


def field(tac):
    try:
        return (sys.modules.get("twai_plantask") or __import__("twai_plantask")).field(tac)
    except Exception:  # noqa: BLE001
        return False


def mates_of(tac, plan, uid, eid):
    """Ids of the other riders tasked on enemy eid: in this answer (plan tasks) or in a running PT1 task."""
    out = set()
    for d in (plan or {}).get("tasks") or ():
        if d.get("unit") != uid and d.get("action") in ("attack", "shoot") and eid in (d.get("target"), d.get("then")):
            out.add(d.get("unit"))
    try:
        for k, t in ((tac.__dict__.get("pt1") or {}).get("tasks") or {}).items():
            if k != uid and t.get("group") and t.get("status") != "done" and eid in (t.get("target"), t.get("then")):
                out.add(k)
    except Exception:  # noqa: BLE001
        pass
    return out


def forecast(tac, st, u, x, mates=()):
    """(go, ratio) of rider u against x, or None when PF1 does not judge this pair (not a rider, x no free rider)."""
    if not PF1_ON or u is None or x is None or not rider(tac, u) or not field(tac):
        return None
    own = tac.own(st)
    if not tac.is_free_cav(x, own):
        return None
    foes = [e for e in tac.foes(st)] if hasattr(tac, "foes") else []
    by = st.get("by_id") or {}
    mates = tuple(m for m in mates or () if m in by and rider(tac, by[m]))   # riders only: foot never comes in time
    return _FC().decide(tac, st, u, x, foes, own, mates=mates, who="PF1")


def take(tac, st, u, x, action, plan=None):
    """twai_plancheck._take hook: (refuse reason or None, shorten info or None). Never raises."""
    try:
        fc = forecast(tac, st, u, x, mates_of(tac, plan, u.get("id"), x.get("id")) if x else ())
        if fc is None or fc[0]:
            return None, None
        r = fc[1]
        if action == "shoot" and javelins(tac, u):
            tac.log("PF1: %s shoot %s: forecast %.1f below go (free enemy cavalry): shortened, ends at %d %% javelins"
                    % (u["id"], x["id"], r, round(100 * PF1_AMMO_END)))
            return None, {"e": x["id"], "a0": float(u.get("ammo") or 0.0), "r": r}
        if action in ("attack", "shoot"):
            tac.log("PF1: %s %s %s: forecast %.1f below go (free enemy cavalry): refused" % (u["id"], action, x["id"], r))
            return "forecast lost (ratio %.1f) against free enemy cavalry" % r, None
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("PF1 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa
            pass
    return None, None


def then_bad(tac, st, u, x, action, plan=None):
    """twai_plancheck._take hook for the then target: refuse text for an attack then on free enemy cavalry with no
    go, else None (a shoot then is judged when part 2 begins). Never raises."""
    if action != "attack":
        return None
    try:
        fc = forecast(tac, st, u, x, mates_of(tac, plan, u.get("id"), x.get("id")))
        if fc is None or fc[0]:
            return None
        tac.log("PF1: %s then %s: forecast %.1f below go (free enemy cavalry): dropped" % (u["id"], x["id"], fc[1]))
        return "forecast lost (ratio %.1f) against free enemy cavalry" % fc[1]
    except Exception:  # noqa: BLE001
        return None


def failed(tac, st, u, t, x):
    """twai_plancheck.failed hook: the reason a shortened shoot task ends now, else None. Never raises."""
    if not PF1_ON or x is None or (t or {}).get("kind") != "shoot":
        return None
    try:
        s = t.get("pf1")
        if (s is None or s.get("e") != x["id"]) and t.get("part") == 2 and not t.get("pf1_part2"):
            t["pf1_part2"] = True   # the shoot then: judged once when part 2 begins
            _, s2 = take(tac, st, u, x, "shoot")
            if s2 is not None:
                t["pf1"] = s = s2
        if s is None or s.get("e") != x["id"] or not s.get("a0"):
            return None
        a = u.get("ammo")
        if a is None or a > PF1_AMMO_END * s["a0"]:
            return None
        return "javelins down to %d %% near free enemy cavalry (forecast %.1f), back with the rest" % (
            round(100.0 * a / s["a0"]), s["r"])
    except Exception:  # noqa: BLE001
        return None
