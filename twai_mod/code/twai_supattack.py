"""twai_supattack.py - DEF2 (owner 30.11.): a superior battle defender attacks when it is very strong or he waits.

Why: game test 20261130_000308 battle 2: TWAI was the battle defender at about 2.15 power ratio (own ~9500 against his
~4400); Claude's plan set posture defend ("hold the high ground"), DW1 said "the timer works for us" and DA1 kept
waiting while his foot closed, so the strong army held for four minutes. Owner (30.11., decision change): a superior
field defender may keep the high ground, it need not always attack.

Rule (plain field battle only: twai_detailstrike.plain, the gate of DD2 and TWO1: no siege, fort, village, settlement,
ambush, river crossing or sea battle; TWAI the battle defender, twai_defwait.defender; posture defend or hold from
Claude's plan, a quick answer or the default plan; phases form, advance, hold, engage; before the main contact,
twai_defattack.main_contact; switch DEF2_ON). Ratio = twai_posture.ratio (Tactician.power, ours against all his known).
1. Strong: ratio DEF2_STRONG or more without a break for DEF2_HOLD_S: attack ("strong").
2. Superior: DEF2_RATIO up to DEF2_STRONG: hold Claude's position while he closes (his foot centre comes nearer to
   our foot centre at more than DEF2_CLOSE_MS over the last DEF2_RATE_S, or our contact is expected within
   DEF2_CONTACT_S at that speed); when he does NOT close for DEF2_WAIT_S (the ratio at DEF2_RATIO or more all along):
   attack ("he waits"). This ends DW1's timer wait.
3. Once his foot is bound with our line (the main contact) DEF2 starts nothing: the normal counter-attack rules run.
Attack = posture attack (the default plan also gets the attack intent); in hold, or in engage before the main contact,
phase advance and DA1's block attack (one BA1 directive, tag DEF2). In form the line still forms at Claude's anchor
first (form -> advance): his high ground or anchor choice stays, only the wait ends. A new plan that says defend again
while DEF2 holds: attack stays (log every DEF2_SAY_S).
4. Back: the ratio under DEF2_BACK_R: Claude's posture comes back (before the main contact phase advance -> hold).
Hook: Tactician.update_phase before DA1 (2 lines): True = the phase changed, update_phase returns. Log "DEF2: ..."
with the reason (strong, he waits, he closes: hold). Never raises ("DEF2 error: ..." once). No import of
twai_tactics. Values: owner 30.11. (2.5, 1.6, 60 s, 0.5 m/s over 20 s, 120 s), DEF2_BACK_R = twai_posture.ATTACK_AT.
"""
import math
import sys

DEF2_ON = True          # owner 30.11.: new switch on (he turns it off if his game test shows a problem)
DEF2_STRONG = 2.5       # owner 30.11.: at this power ratio or more the defender attacks ...
DEF2_HOLD_S = 20        # ... once it held that long
DEF2_RATIO = 1.6        # owner 30.11.: from this ratio up to DEF2_STRONG: hold while he closes, attack when he waits
DEF2_WAIT_S = 60        # owner 30.11.: he did not close for this long: attack
DEF2_CLOSE_MS = 0.5     # owner 30.11.: he closes when his foot centre comes nearer at more than this (m/s) ...
DEF2_RATE_S = 20        # ... over this window (s)
DEF2_RATE_MIN_S = 5     # a shorter history gives no closing speed yet
DEF2_CONTACT_S = 120    # owner 30.11.: or the contact is expected within this (s)
DEF2_BACK_R = 1.3       # brief 30.11.: back to Claude's posture under this ratio
DEF2_SAY_S = 30         # a repeated line at most this often
PHASES = ("form", "advance", "hold", "engage")
WAIT = ("defend", "hold")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def state(tac, now):
    s = tac.__dict__.get("_def2")
    if s is None or (s.get("tick") is not None and now < s["tick"]):   # a new battle
        s = tac.__dict__["_def2"] = {"tick": None, "strong": None, "wait": None, "on": False, "was": None,
                                     "pid": None, "hist": [], "said": {}}
    s["tick"] = now
    return s


def _say(tac, s, key, now, text):
    if now - s["said"].get(key, -10 ** 9) >= DEF2_SAY_S:
        s["said"][key] = now
        tac.log(text)


def _c(us):
    return (sum(float(u["x"]) for u in us) / len(us), sum(float(u["z"]) for u in us) / len(us)) if us else None


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def gate(tac, st):
    """(True, "") when DEF2 may act: a plain field battle step with TWAI the battle defender and a plan."""
    if getattr(tac, "plan", None) is None:
        return False, "no plan"
    if not _mod("twai_detailstrike").plain(tac, st):
        return False, "no plain field battle"
    if not _mod("twai_defwait").defender(tac):
        return False, "not the battle defender"
    return True, ""


def closing(tac, st, s):
    """(closing speed m/s or None, gap m or None): his foot centre towards our foot centre over DEF2_RATE_S."""
    DA = _mod("twai_defattack")
    now = int(st.get("tick") or 0)
    his = DA.foot_of(tac, DA.his_units(tac, st)) or DA.his_units(tac, st)
    mine = DA.foot_of(tac, tac.own(st)) or tac.own(st)
    hc, mc = _c(his), _c(mine)
    s["hist"] = [h for h in s["hist"] if 0 <= now - h[0] <= DEF2_RATE_S] + ([(now, hc)] if hc else [])
    gap = DA._gap(tac, st)
    if not s["hist"] or hc is None or mc is None:
        return None, gap
    t0, c0 = s["hist"][0]
    if now - t0 < DEF2_RATE_MIN_S:
        return None, gap
    return (_d(c0, mc) - _d(hc, mc)) / float(now - t0), gap


def _attack(tac, st, foes, now):
    """Posture attack; in hold (or engage before the main contact) phase advance and the block attack. True = the
    phase changed."""
    PO, DA = _mod("twai_posture"), _mod("twai_defattack")
    tac.plan["posture"] = "attack"
    if PO.is_default(tac.plan):
        tac.plan["intent"] = PO.intent_of("attack")
    ph = getattr(tac, "phase", None)
    if ph == "hold" or (ph == "engage" and not DA.main_contact(tac, st)):
        tac.set_phase("advance", st)
        try:
            DA._block_attack(tac, st, foes, now, "DEF2")
        except Exception:  # noqa: BLE001
            pass
        return True
    return False


def update(tac, st, foes):
    """update_phase hook. True = DEF2 changed the phase (update_phase returns). Never raises."""
    if not DEF2_ON:
        return False
    try:
        return _update(tac, st, foes)
    except Exception as e:  # noqa: BLE001
        try:
            if not tac.__dict__.get("_def2_err"):
                tac.__dict__["_def2_err"] = True
                tac.log("DEF2 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass
        return False


def _running(tac, st, foes, s, r, post, ph, now):
    if post == "attack" and s.get("pid") != id(tac.plan):
        s["was"], s["pid"] = "attack", id(tac.plan)   # a new plan chose attack itself: nothing to give back
    if r is not None and r < DEF2_BACK_R:
        s["on"], s["strong"], s["wait"] = False, None, None
        back = s["was"] or "defend"
        if post == "attack" and back != "attack":
            tac.plan["posture"] = back
        tac.log("DEF2: power ratio %.2f under %.1f: back to Claude's posture %s" % (r, DEF2_BACK_R, back))
        if back != "attack" and ph == "advance" and not _mod("twai_defattack").main_contact(tac, st):
            tac.set_phase("hold", st)
            return True
        return False
    if post in WAIT:   # a new plan or quick answer said defend again
        s["was"], s["pid"] = post, id(tac.plan)
        _say(tac, s, "again", now, "DEF2: the plan says %s again, power ratio %s: the attack stays" % (
            post, "?" if r is None else "%.2f" % r))
        return _attack(tac, st, foes, now)
    return False


def _go(tac, st, foes, s, post, now, text):
    s["on"], s["was"], s["pid"] = True, post, id(tac.plan)
    tac.log("DEF2: %s: posture %s becomes attack, the line keeps the plan's anchor, no wait for the timer" % (text, post))
    return _attack(tac, st, foes, now)


def _update(tac, st, foes):
    now = int(st.get("tick") or 0)
    s = state(tac, now)
    ok, _why = gate(tac, st)
    if not ok:
        s["strong"] = s["wait"] = None
        return False
    r = _mod("twai_posture").ratio(tac, st)
    post = tac.posture()
    ph = getattr(tac, "phase", None)
    v, gap = closing(tac, st, s)
    if s["on"]:
        return _running(tac, st, foes, s, r, post, ph, now)
    if post not in WAIT or ph not in PHASES or r is None or r < DEF2_RATIO \
            or _mod("twai_defattack").main_contact(tac, st):
        s["strong"] = s["wait"] = None   # rule 3: after the main contact the normal counter-attack rules
        return False
    if r >= DEF2_STRONG:
        s["strong"] = now if s["strong"] is None else s["strong"]
        if now - s["strong"] >= DEF2_HOLD_S:
            return _go(tac, st, foes, s, post, now, "strong: battle defender at power ratio %.2f for %d s (%.1f or "
                       "more)" % (r, now - s["strong"], DEF2_STRONG))
    else:
        s["strong"] = None
    closes = v is not None and (v > DEF2_CLOSE_MS or (v > 0 and gap is not None and gap / v <= DEF2_CONTACT_S))
    if v is None or closes:
        s["wait"] = None
        if closes:
            _say(tac, s, "close", now, "DEF2: he closes at %.1f m/s (gap %s m), power ratio %.2f: hold Claude's "
                 "position" % (v, "?" if gap is None else round(gap), r))
        return False
    if s["wait"] is None:
        s["wait"] = now
        _say(tac, s, "stand", now, "DEF2: he does not close (%.1f m/s), power ratio %.2f: attack after %d s unless he "
             "comes" % (v, r, DEF2_WAIT_S))
    if now - s["wait"] >= DEF2_WAIT_S:
        return _go(tac, st, foes, s, post, now, "he waits: no closing for %d s at power ratio %.2f (%.1f or more)" % (
            now - s["wait"], r, DEF2_RATIO))
    return False
