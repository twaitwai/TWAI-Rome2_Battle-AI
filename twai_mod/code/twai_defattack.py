"""twai_defattack.py - DA1: with clear superiority the waiting army attacks (owner rule 23.11.).

Why: game test G-FX23 (session 20261122_231325, battle 2): TWAI battle defender, power ratio 2.17 (PS1, GL520), foot
power 3131 against 2865, Claude posture defend in every review; the phase went form -> advance -> engage and never
hold, so the DW1 re-check (hold branch of update_phase) never ran and the strong army only waited.

Owner rule: waiting first is good, but with clear superiority the waiting army attacks.
- Applies in field battles (twai_engineposture.is_field) with posture defend, any battle side, in the phases form,
  advance, hold and engage, before the main contact (an own foot unit within CONTACT of a living enemy land unit;
  after that never again in this battle).
- Wait while his foot closes: his visible foot units move towards our foot centre at DA1_CLOSE_MS or more (mean
  speed over the last DA1_RATE_S).
- Check every DA1_CHECK_S once he stood (did not close) for DA1_STAND_S, or after DA1_STANDOFF_S with his foot within
  DA1_STANDOFF_M of ours. Attack when the F1/PS1 power ratio (twai_posture.ratio) is at least twai_posture.ATTACK_AT
  (1.3, plan from Claude) or over twai_engineposture.PS1_ATTACK_OVER (1.0, default plan) AND the foot power ratio
  (arms spears and pikes, melee foot, missile foot of the FORCES line) is at least DA1_FOOT_MIN (1.0). Then posture
  attack (the default plan also gets the attack intent), phase advance, and the pike and hoplite block gets one attack
  directive on the enemy foot in front of it, so BA1 moves the whole block (twai_blockattack).
- While DA1 runs it owns the ratio check: the DW1 re-check timer (twai_defwait state "chk") is pushed each tick, so
  DW1 does not attack while his foot closes. After the main contact or the attack DW1 runs as before.
- brief(tac): one sentence appended to the briefing line "Current plan ... (posture ...)" while the posture is defend.
Hook: Tactician.update_phase before the engage/pursuit return (2 lines). Never raises ("DA1 error: ...").
The module gets tac as an argument (no import of twai_tactics: no cycle).
"""
import math

import twai_engineposture as PS
import twai_posture as PO
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
from twai_unitq import say_every as _say_every   # P2b B say

DA1_ON = True             # DA1 switch (owner: new switches on); False = the engine exactly as before
DA1_CLOSE_MS = 0.3        # owner: keep waiting while his foot closes at this speed or more (m/s)
DA1_STAND_S = 30          # owner: he stood this long -> superiority check
DA1_STANDOFF_S = 90       # owner: or this long of standoff ...
DA1_STANDOFF_M = 300.0    # ... with his foot within this distance of ours
DA1_CHECK_S = 10          # owner: check every 10 s
DA1_FOOT_MIN = 1.0        # owner: our foot power at least his
DA1_RATE_S = 10           # window of the closing speed (s)
DA1_RATE_MIN_S = 5        # a shorter history gives no closing speed yet (no standing time counts)
DA1_DIRECTIVE_S = 60      # length of the block attack directive (directive_groups extends it while the target fights)
DA1_SAY_S = 30            # a repeated log line at most this often
PHASES = ("form", "advance", "hold", "engage")
FOOT = ("spears and pikes", "melee foot", "missile foot")


def state(tac, now):
    s = tac.__dict__.get("_da1")
    if s is None or (s.get("tick") is not None and now < s["tick"]):   # a new battle
        s = tac._da1 = {"tick": None, "hist": [], "stand": None, "near": None, "chk": None, "done": None,
                        "said": {}}
    s["tick"] = now
    return s


def _say(tac, s, key, now, text):
    _say_every(tac, s, key, now, text, DA1_SAY_S)


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


def _arm(tac, u):
    import twai_startplan as SP
    return SP.arm(tac, u)


def foot_of(tac, units):
    return [u for u in units if _arm(tac, u) in FOOT]


def his_units(tac, st):
    return [e for e in VI.units(tac, st) if e["side"] == "E" and e.get("kind") != "ship" and tac.alive(e)]


def foot_ratio(tac, st):
    """Own foot power / his foot power; None when he has no foot (no foot condition)."""
    his = sum(tac.power(e) for e in foot_of(tac, __import__("twai_fullarmy").all_his(st, his_units(tac, st))))   # ARMY1
    if his <= 0:
        return None
    return sum(tac.power(u) for u in foot_of(tac, tac.own(st))) / his


def main_contact(tac, st):
    """True when an own foot unit is within CONTACT of a living enemy land unit."""
    import sys
    c = getattr(sys.modules.get(type(tac).__module__), "CONTACT", 25.0)
    his = his_units(tac, st)
    return any(_d(_p(u), _p(e)) < c for u in foot_of(tac, tac.own(st)) for e in his)


def closing_speed(tac, st, s):
    """Mean speed (m/s) of his visible foot towards our foot centre over the last DA1_RATE_S, None while unknown."""
    now = st["tick"]
    his = [e for e in foot_of(tac, his_units(tac, st)) if e.get("visible", True)]
    s["hist"] = [h for h in s["hist"] if 0 <= now - h[0] <= DA1_RATE_S] + [(now, {e["id"]: _p(e) for e in his})]
    t0, old = s["hist"][0]
    span = now - t0
    mine = foot_of(tac, tac.own(st)) or tac.own(st)
    if span < DA1_RATE_MIN_S or not mine or not his:
        return None
    c = (sum(u["x"] for u in mine) / len(mine), sum(u["z"] for u in mine) / len(mine))
    v = []
    for e in his:
        p0 = old.get(e["id"])
        if p0 is None:
            continue
        L = _d(p0, c) or 1.0
        v.append(((e["x"] - p0[0]) * (c[0] - p0[0]) + (e["z"] - p0[1]) * (c[1] - p0[1])) / L / span)
    return (sum(v) / len(v)) if v else None


def _gap(tac, st):
    mine = foot_of(tac, tac.own(st)) or tac.own(st)
    his = foot_of(tac, his_units(tac, st)) or his_units(tac, st)
    return min((_d(_p(u), _p(e)) for u in mine for e in his), default=None)


def active(tac, st):
    """DA1 applies now: switch on, field battle, a plan with posture defend, phase before the battle proper."""
    return (DA1_ON and tac.plan is not None and tac.posture() == "defend" and tac.phase in PHASES
            and PS.is_field(tac))


def update(tac, st, foes):
    """update_phase hook. True = defence became attack (posture attack, phase advance set): update_phase returns."""
    if not DA1_ON:
        return False
    try:
        return _update(tac, st, foes)
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("DA1 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa
            pass
        return False


def _update(tac, st, foes):
    now = st["tick"]
    s = state(tac, now)
    if s["done"] or not active(tac, st):
        return False
    if main_contact(tac, st):
        s["done"] = "contact"
        tac.log("DA1: main contact: no superiority check any more")
        return False
    import twai_defwait as DW
    DW.state(tac)["chk"] = now          # DA1 owns the ratio check before the main contact
    v = closing_speed(tac, st, s)
    gap = _gap(tac, st)
    s["near"] = (s["near"] if s["near"] is not None else now) if gap is not None and gap <= DA1_STANDOFF_M else None
    if v is None or v >= DA1_CLOSE_MS:
        s["stand"] = None
        if v is not None:
            _say(tac, s, "close", now, "DA1: his foot closes at %.1f m/s: we keep waiting" % v)
        return False
    if s["stand"] is None:
        s["stand"] = now
    if now - s["stand"] < DA1_STAND_S and (s["near"] is None or now - s["near"] < DA1_STANDOFF_S):
        return False
    if s["chk"] is not None and now - s["chk"] < DA1_CHECK_S:
        return False
    s["chk"] = now
    r = PO.ratio(tac, st)
    if r is None:
        return False
    fr = foot_ratio(tac, st)
    dflt = PO.is_default(tac.plan)
    ok = (r > PS.PS1_ATTACK_OVER) if dflt else (r >= PO.ATTACK_AT)
    foot_ok = fr is None or fr >= DA1_FOOT_MIN
    ftxt = "-" if fr is None else "%.2f" % fr
    if not (ok and foot_ok):
        _say(tac, s, "weak", now, "DA1: power %.2f (foot %s), needs %s %.1f and foot %.1f: defence goes on" % (
            r, ftxt, "over" if dflt else "at least", PS.PS1_ATTACK_OVER if dflt else PO.ATTACK_AT, DA1_FOOT_MIN))
        return False
    s["done"] = "attack"
    tac.log("DA1: superiority %.2f (foot %s): defence becomes attack" % (r, ftxt))
    tac.plan["posture"] = "attack"
    if dflt:
        tac.plan["intent"] = PO.intent_of("attack")
    tac.set_phase("advance", st)
    _block_attack(tac, st, foes, now)
    return True


def _block_attack(tac, st, foes, now, tag="DA1", arb=False, depth=None):
    """One attack directive for the block member nearest to the enemy foot in front: BA1 moves the whole block.
    arb (GT-ATT-1812b, SO1F): the holder is chosen only among members that twai_arbclaim lets a directive take and whose
    BA1 safety does not fire (as REAR1's block attack), and its claim is written (class directive). depth: the front
    window (GT-ATT-1812b: the stand-off's reach for SO1 and CMD6b), None = BA1_FRONT_M."""
    import twai_blockattack as BA
    import twai_pikewall as PW
    if not BA.BA1_ON:
        return
    ids = PW.block_ids(tac, st)
    members = [u for u in tac.own(st) if u["id"] in ids]
    dirs = getattr(tac, "directives", None)
    if not members or dirs is None or any(m["id"] in dirs for m in members):
        return
    ahead = BA.front(tac, foes, members, depth)
    if not ahead:
        return
    e = ahead[0]
    ACL = __import__("twai_arbclaim") if arb else None
    if arb:
        members = [m for m in members if ACL.may_take(tac, m["id"], "directive", now, log=True)
                   and BA._safety(tac, st, foes, m, now) is None]
        if not members:
            return
    u = min(members, key=lambda m: (_d(_p(m), _p(e)), m["id"]) if arb else _d(_p(m), _p(e)))
    dirs[u["id"]] = ({"unit": u["id"], "action": "attack", "target": e["id"], "why": tag + " superiority"},
                     now + DA1_DIRECTIVE_S, now)
    if arb:
        ACL.write(tac, u["id"], "directive", "%s block attack" % tag, now)
    tac.log("%s: the block attacks as one (BA1): %s on %s" % (tag, u["id"], e["id"]))


def brief(tac):
    """Suffix of the briefing line "Current plan ... (posture defend ...)": Claude knows the engine rule."""
    try:
        if not DA1_ON or tac.posture() != "defend" or not PS.is_field(tac):
            return ""
        return (" Engine rule DA1: while you defend, TWAI waits as long as his foot closes; once he stands %d s (or after "
                "%d s within %d m) it attacks by itself when the power ratio is %.1f or more and our foot power is at "
                "least his." % (DA1_STAND_S, DA1_STANDOFF_S, DA1_STANDOFF_M, PO.ATTACK_AT))
    except Exception:  # noqa
        return ""
