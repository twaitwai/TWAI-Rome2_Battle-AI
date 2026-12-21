"""twai_recrewdock.py - RCD1: a re-crewed tower gets occupy first, then the dock order (owner game test 20261221_195615).

Finding: the original crews (A1.5, A1.6: the game assigned their towers at the deployment) moved on TWAI's dock order
(attack_building on the wall piece) and docked. The take-over crews (A1.3 after the missile crew dropped vehicle 3, MSC1;
A1.2 on vehicle 2) got the same order, the bridge accepted it (WSH1: the item fits), but the game never started their
towers: 60 s standing, then LG1 handed them to the game AI, which drove them at once. Cause in twai_siege: direct_claim
saw the take-over crew narrow at its vehicle and logged "holds its tower since the deployment" (false for a take-over),
sent no occupy order and set j["claimed"], which also switched off the Z13z fallback (occupy after ATT_CLAIM_S). Rules G13v,
Z13z4, Z13z6: occupy first, hold ATT_CLAIM_HOLD_S at the vehicle, then one attack_building.

RCD1, wall piece jobs of take-over crews only (never the deployment crews):
1. took_over(sa, uid, i, now): update_vehicles marks the crew of a take-over (Z13x).
2. step(sa, j, u): _carrier_group, right after the TS1 hold (so the claim clock starts when the tower may go): once per
   take-over the claim j["claim"] = (vehicle, now) is set. The existing claim branch sends occupy, _update_job pops it
   after ATT_CLAIM_HOLD_S at the vehicle and the dock order follows.
3. A take-over tower that gained less than RCD1_GAIN_M in RCD1_STUCK_S after that order goes to the game AI at once
   (twai_ladgame.refuse, which drove them at once in the test) instead of after 60 s.
4. Fix 21.12. (owner, test 20261221_212014): with RCD1_AT_ONCE the take-over tower goes to the game AI on its first tick
   free of TS1 (twai_ladgame.refuse), only where the map's wall numbers are not the game's (WSH1 shift or LG1 unsure;
   owner: in Rome II TWAI drives the towers itself); else, or when LG1 refuses, steps 2 and 3 run as before.
Switch RCD1_ON. State sa._rcd1 (and the job key rcd1). Log "RCD1:". Never raises.
"""
import math

RCD1_ON = True
RCD1_STUCK_S = 20     # chosen (owner test 195615): the original crews moved within seconds, the re-crewed ones never
RCD1_GAIN_M = 3.0     # less progress than this towards the wall piece in RCD1_STUCK_S counts as "did not start"
RCD1_FAR_M = 30.0     # at the wall piece (EQUIP_FOOT_M scale) there is nothing to gain any more
RCD1_AT_ONCE = True   # owner 21.12. (test 20261221_212014: the second occupy did not start the re-crewed towers either,
#                       the game AI drove both at once after the 20 s fallback): a take-over tower goes to the game
#                       AI on its first tick free of TS1, only where the wall numbers do not fit (False: occupy again,
#                       then the dock order, 20 s fallback, as on maps whose numbers fit)
LBL = "RCD1: "


def _st(sa):
    m = sa.__dict__.get("_rcd1")
    if m is None:
        m = sa.__dict__["_rcd1"] = {"crew": {}}
    return m


def took_over(sa, uid, i, now):
    """update_vehicles: uid took vehicle i over (a new crew). A new take-over earns a new claim."""
    if not RCD1_ON:
        return
    try:
        m = _st(sa)
        m["crew"][uid] = i
        j = (getattr(sa, "jobs", None) or {}).get(uid)
        if j:
            j.pop("rcd1", None)
    except Exception:  # noqa
        pass


def _vehicle(sa, uid):
    return next((i for i, c in (getattr(sa, "veh_crew", None) or {}).items() if c == uid), None)


def _shifted(sa):
    """Owner 21.12.: the hand-over at once only where the map's wall numbers are not the game's (Attila: WSH1 shift or LG1
    unsure); where they fit (Rome II, 5505 = 5505) TWAI drives a take-over tower itself (occupy path, 20 s fallback)."""
    try:
        import twai_ladgame as LG
        import twai_wallshift as WSH
        return bool(WSH.sure(sa.tac) or LG.unsure(sa))
    except Exception:  # noqa
        return False


def step(sa, j, u):
    """_carrier_group, after the TS1 hold: claim once per take-over, give a tower that did not start to the game AI.
    Returns True when the job went to the game AI this tick. Never raises."""
    if not RCD1_ON or j.get("what") != "wall piece" or j.get("game") or j.get("gallery") or j.get("docked"):
        return False
    try:
        m = _st(sa)
        uid, now = u["id"], int(getattr(sa.tac, "tick", 0) or 0)
        i = m["crew"].get(uid)
        if i is None or _vehicle(sa, uid) != i:
            return False
        if "rcd1" not in j:
            j["rcd1"] = now
            if RCD1_AT_ONCE and _shifted(sa) and __import__("twai_ladgame").refuse(sa, j, uid, now,
                                                                               "is a script take-over crew"):
                sa.tac.log(LBL + "%s took vehicle %d over by script: the game AI drives its tower to wall piece %d at once "
                           "(owner 21.12.)" % (uid, i, j["k"]))
                return True
            j["claim"], j["claimed"] = (i, now), True
            sa.tac.log(LBL + "%s took vehicle %d over by script: occupy again, then the dock order on wall piece %d" % (
                uid, i, j["k"]))
            return False
        if j.get("claim"):
            return False      # the claim is running (ATT_CLAIM_HOLD_S at the vehicle), the dock order comes after it
        d = math.hypot(u["x"] - j["pos"][0], u["z"] - j["pos"][1])
        if (now - (j.get("since") or now) >= RCD1_STUCK_S and d > RCD1_FAR_M
                and (j.get("start_d") or d) - d < RCD1_GAIN_M):
            if __import__("twai_ladgame").refuse(sa, j, uid, now, "did not start in %d s" % RCD1_STUCK_S):
                sa.tac.log(LBL + "%s's %s did not start in %d s: to the game AI" % (
                    uid, (getattr(sa, "kinds", None) or {}).get(uid) or "tower", RCD1_STUCK_S))
                return True
        return False
    except Exception as ex:  # noqa
        try:
            sa.tac.log(LBL + "error %r" % (ex,))
        except Exception:  # noqa
            pass
        return False
