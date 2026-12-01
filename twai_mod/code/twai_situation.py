"""twai_situation.py - SIT1: the order arbiter weighs a claim by the situation, not only by its fixed class
(owner 23.11.: "something that compares which order is more important, also with a view of the whole tactical picture").

Why (game test 20261123_151227, battle 1): the pike wall claimed its three units as class safety (prio 60) for four
minutes and every attack job (H2, shape 50) was refused 108 times, while the army stood still before a waiting enemy;
MC1 cover and CS1 sweep (both safety 60) overruled each other for the missile riders. The arbiter
(twai_arbclaim.may_take) compared only fixed class numbers per unit, with no regard to danger or the whole picture.

SIT1 changes the numbers, not the rules. twai_arbclaim.may_take asks eff_old(...) for the holder's priority and
eff_new(...) for the asker's priority:
 1. Safety without danger: a claim of the class safety counts SIT1_NODANGER_PRIO (45, below shape 50) while no living
    enemy land unit is within SIT1_DANGER_M (150 m) of the unit. Exempt: the pike wall (PKW1, owner rule: the line stays closed; SO1 breaks its stand-off instead) and the claim sources in KEEP_SAFE (the shield of
    the general, SW1 spears waiting for a charge, SP3 end guard); a unit in melee always has an enemy within range.
 2. Stand-off: while the attacker stood without contact (twai_standoff, SO1 state "since" set for SIT1_STAND_S), the
    attack writers (class shape: H2, H2b, F3, PK1, PK2, FE1 and cycle: F5, SP2, EL2) count SIT1_ATTACK_BONUS (+15)
    more: the plan says attack, so the attack job wins over a wait.
Log "SIT1: A1.2 PKW1 claim counts 45 (no enemy within 150 m)" once per SIT1_SAY_S per unit. update(tac, st) runs once
per tick (Tactician.step, after LA1). Switch SIT1_ON False: both functions return the class priority unchanged. Never
raises (an error: the class priority).
"""
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

SIT1_ON = True
SIT1_DANGER_M = 150.0
SIT1_NODANGER_PRIO = 45
SIT1_ATTACK_BONUS = 15
SIT1_STAND_S = 25
SIT1_SAY_S = 60
KEEP_SAFE = ("GE4", "SW1", "SP3")          # sources whose safety claim stays at full priority
KEEP_WHY = ("PKW1", "PK1", "GE4")           # claim texts of the pike wall and the general's escort: the line stays closed
ATTACK_CLS = ("shape", "cycle")


def update(tac, st):
    """Once per tick: the nearest living enemy land unit per own unit, and the stand-off flag. Never raises."""
    if not SIT1_ON:
        return
    try:
        his = [e for e in VI.units(tac, st) if e["side"] == "E" and e.get("kind") != "ship" and (e.get("men") or 0) > 0
               and not e.get("routing")]
        near = {}
        for u in st["units"]:
            if u["side"] != "A":
                continue
            near[u["id"]] = min((((u["x"] - e["x"]) ** 2 + (u["z"] - e["z"]) ** 2) ** 0.5 for e in his), default=9e9)
        so = (tac.__dict__.get("_so1") or {}).get("since")
        tac.__dict__["_sit1"] = {"near": near, "stand": so is not None and st["tick"] - so >= SIT1_STAND_S,
                                 "tick": st["tick"], "said": (tac.__dict__.get("_sit1") or {}).get("said", {})}
    except Exception:  # noqa: BLE001
        tac.__dict__["_sit1"] = None


def _snap(tac):
    return tac.__dict__.get("_sit1") if SIT1_ON else None


def eff_old(tac, uid, c, now):
    """Priority of the holder's claim c (a dict of twai_arbclaim) in the present situation."""
    base = c.get("prio", 0)
    try:
        s = _snap(tac)
        if s is None or c.get("cls") != "safety" or c.get("src") in KEEP_SAFE                 or str(c.get("why") or "").startswith(KEEP_WHY):
            return base
        d = s["near"].get(uid)
        if d is None or d <= SIT1_DANGER_M:
            return base
        if base > SIT1_NODANGER_PRIO:
            m = s["said"]
            if now - m.get(uid, -10 ** 9) >= SIT1_SAY_S:
                m[uid] = now
                tac.log("SIT1: %s %s claim counts %d (no enemy within %d m)" % (
                    uid, c.get("src"), SIT1_NODANGER_PRIO, SIT1_DANGER_M))
            return SIT1_NODANGER_PRIO
    except Exception:  # noqa: BLE001
        pass
    return base


def eff_new(tac, uid, cls, prio):
    """Priority of the asking writer (class cls, class priority prio) in the present situation."""
    try:
        s = _snap(tac)
        if s is not None and s["stand"] and cls in ATTACK_CLS:
            return prio + SIT1_ATTACK_BONUS
    except Exception:  # noqa: BLE001
        pass
    return prio
