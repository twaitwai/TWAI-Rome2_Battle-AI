"""twai_posture.py - F1: start posture by power ratio (owner 17.11.).

Ratio = own tac.power() sum / enemy tac.power() sum, the same numbers as the FORCES line of the start plan
(own = tac.own(st); enemy = every living enemy land unit, also out of sight). Plain cost, no type weights.
At ATTACK_AT or more the posture is attack, at DEFEND_AT or less it is defend, in between Claude decides
(the default plan keeps its own posture). F1 only sets the DEFAULT PLAN posture that runs until Claude answers
(the plan read by Tactician.posture()); a plan from Claude is never changed.
Hook: twai_startplan.start_text after tac.default_plan(st). The module gets the tactician as an argument
(no import of twai_tactics: no cycle).
"""
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_fullarmy as FAR   # ARMY1: his full army (types and men of all his units, reinforcements to come)

F1_ON = True       # F1 (owner wish 17.11.: every new switch on)
ATTACK_AT = 1.3    # owner decision: ratio 1.3 or more = attack
DEFEND_AT = 0.8    # owner decision: ratio 0.8 or less = defend
DEFAULT_TAG = "Default plan"   # intent start of Tactician.default_plan: the plan Claude has not replaced yet


def enemies(tac, st):
    """Living enemy land units, also out of sight (as in the FORCES line)."""
    return [e for e in VI.units(tac, st) if e["side"] == "E" and e["kind"] != "ship" and tac.alive(e)]


def ratio(tac, st):
    """Own power sum / enemy power sum, None without enemy power."""
    mine = sum(tac.power(u) for u in tac.own(st))
    his = FAR.his_power(tac, st) if FAR.ARMY1_ON else None   # ARMY1: his full army, not only the units seen
    his = sum(tac.power(e) for e in enemies(tac, st)) if his is None else his
    return (mine / his) if his > 0 else None


def pick(r):
    """Posture for a ratio: "attack", "defend" or None (Claude decides)."""
    if r is None:
        return None
    if r >= ATTACK_AT:
        return "attack"
    if r <= DEFEND_AT:
        return "defend"
    return None


def intent_of(posture):
    return "Default plan: form a line, %s, cavalry on both wings." % (
        "advance and attack" if posture == "attack" else "hold the position")


def is_default(plan):
    """True while the running plan is the tactician's default plan (Claude has not answered)."""
    return bool(plan) and str(plan.get("intent") or "").startswith(DEFAULT_TAG)


def apply(tac, st, dp):
    """Sets the posture of the DEFAULT PLAN dp and of the running default plan by the power ratio.
    Returns the chosen posture or None. A plan from Claude stays untouched."""
    r = ratio(tac, st)
    posture = pick(r)
    if posture is None:
        if r is not None:
            tac.log("F1: power ratio %.2f between %.1f and %.1f, posture left to Claude (default %s)" % (
                r, DEFEND_AT, ATTACK_AT, dp.get("posture")))
        return None
    dp["posture"] = posture
    dp["intent"] = intent_of(posture)
    if tac.plan is None:
        tac.set_plan(None, st)   # the same call Tactician.step makes on its first tick
    if is_default(tac.plan):
        tac.plan["posture"] = posture
        tac.plan["intent"] = intent_of(posture)
        tac.log("F1: power ratio %.2f, start posture %s" % (r, posture))
    else:
        tac.log("F1: power ratio %.2f (%s), plan from Claude kept" % (r, posture))
    return posture
