"""twai_giveup.py - GU1: give-up rules per battle type and side (owner 12.11., session 20261112_144449).

The bug: TWAI defended a village (settlement_unfortified) at a starting balance of 25:75. With 0 % losses per minute and
96 % still fighting the verdict said LOST from the balance alone, every unit got withdraw, as defender withdraw has no
effect, so WF1 forced each one to rout after 12 s and after 3 units the rest at once. The army fled without a fight.

The owner's rules:
  A. The balance alone never means lost. Lost (hopeless) needs balance <= bal_max AND own losses >= loss_min, own losses
     = dead or gone + routing, in percent of the own starting power (twai_verdict measures both).
  B. One profile per battle kind and side (PROFILES below). "hold" = TWAI sends no withdraw and no rout to anyone; units
     fight on (surrounded units make the usual last stand) and only the game's morale makes them flee.
  C. The general is treated like every other unit (no special flight in the hopeless mode).
  D. Forced rout only for a single unit that was ordered to withdraw and did not move in the 12 s check; never for a
     surrounded unit or one on last stand; no "N units did not obey, force every further unit at once".
  E. The same profile gates the verdict level "lost" and the tactician's own hopeless rule (HOPELESS_RATIO).

Hooks (all behind GIVEUP_ON): twai_verdict.judge / _update, twai_tactics.hopeless_groups, directive_groups,
general_withdraw, twai_withdraw.Forced._group, twai_general2.Commander.setup. No import of twai_tactics (no cycle).
"""

GIVEUP_ON = True     # GU1 switch for the whole package (owner 12.11.: on for his game test)

# TWAI tuning values (not mod values). (kind, side): (bal_max, loss_min, after)
# bal_max: balance of power (own share in percent) at or below; loss_min: own losses (dead or gone + routing, percent of
# the own starting power) at or above; after: what TWAI does once the battle is hopeless.
LOST1F_ON = True   # LOST1 fix switch (owner 08.12.): field withdraw later (routing half, loss_min 40, LOST1 hold 45 s,
                   # own balance gate 45, sign 8 info only, general veto, fresh 0.7); off = the rules before 08.12.

PROFILES = {
    ("field", "attack"): (25.0, 40.0, "withdraw"),    # owner 08.12.: loss_min 30 -> 40
    ("field", "defend"): (25.0, 40.0, "withdraw"),
    ("settlement", "attack"): (25.0, 40.0, "withdraw"),
    ("settlement", "defend"): (20.0, 50.0, "hold"),
    ("city", "attack"): (20.0, 40.0, "withdraw"),
    ("city", "defend"): (15.0, 60.0, "hold"),
    ("naval", "attack"): (25.0, 35.0, "withdraw"),    # only ships not boarded / not in melee withdraw
    ("naval", "defend"): (25.0, 35.0, "withdraw"),
}
FALLBACK = ("field", "defend")   # battle type or side unknown: the field profile (both field sides are equal)


def battle_profile(battle):
    """(kind, side, profile) from twai_tactics.battle_kind() (dict with kind, ai, battle_type) or None.
    kind: field|settlement|city|naval, side: attack|defend. Settlement = pb.battle_type settlement_unfortified (village,
    DeI minor settlement without walls). City = every other settlement_* type (settlement_standard = walled) and a siege
    flag without a settlement type. Ambush = field. Unknown type or unknown side: the field profile (profile["known"]
    False)."""
    b = battle or {}
    bt = str(b.get("battle_type") or "")
    k = b.get("kind")
    if k == "naval" or bt.startswith("naval"):
        kind = "naval"
    elif bt == "settlement_unfortified":
        kind = "settlement"
    elif k in ("siege", "settlement") or bt.startswith("settlement"):
        kind = "city"
    elif k in ("field", "ambush") or bt.startswith("land"):
        kind = "field"
    else:
        kind = None
    side = {"attacker": "attack", "defender": "defend"}.get(b.get("ai"))
    known = kind is not None and side is not None
    if not known:
        kind, side = FALLBACK
    bal, loss, after = PROFILES[(kind, side)]
    if not LOST1F_ON and kind == "field":
        loss = 30.0   # LOST1 fix off: the field loss_min before owner 08.12.
    return kind, side, {"kind": kind, "side": side, "bal_max": bal, "loss_min": loss, "after": after, "known": known,
                        "battle_type": bt or "-"}


def profile(tac):
    """The profile of the tactician's battle, cached and recomputed when tac.battle changes. Sets tac.battle_kind,
    tac.battle_side and tac.giveup (for the overlay)."""
    try:
        b = getattr(tac, "battle", None) or {}
        key = (b.get("kind"), b.get("ai"), b.get("battle_type"))
        p = getattr(tac, "giveup", None)
        if p is None or getattr(tac, "_gu_key", None) != key:
            tac.battle_kind, tac.battle_side, p = battle_profile(b)
            tac.giveup, tac._gu_key = p, key
        return p
    except Exception:          # never stops a battle: the field profile
        return battle_profile(None)[2]


def text(p):
    return "Give-up profile: %s %s: hopeless at balance <= %d and own losses >= %d %%, then %s%s" % (
        p["kind"], p["side"], round(p["bal_max"]), round(p["loss_min"]), p["after"],
        "" if p["known"] else " (battle type or side unknown: field profile)")


def setup(tac):
    """Once at battle start (Commander.setup, after tac.battle is set): compute and log the profile."""
    p = profile(tac)
    tac.log(text(p) if GIVEUP_ON else "Give-up profile: switch GIVEUP_ON off (old hopeless rules)")
    return p


def own_losses(ind):
    """Own losses in percent of the own starting power (twai_verdict.measure). Owner 08.12.: dead or gone count fully,
    routing units HALF (they rally), unless they cannot rally (rout_full: shattered or routing too long): fully."""
    o = ind["own"]
    if not LOST1F_ON:
        return o["rout"] + o["dead"]   # LOST1 fix off: routing counts fully
    full = min(o.get("rout_full", o["rout"]), o["rout"])
    return o["dead"] + full + 0.5 * (o["rout"] - full)


def allows(p, ind):
    """A: True when the battle may be declared hopeless: balance <= bal_max and own losses >= loss_min. Switch off: True.
    p None (verdict without a tactician profile): the field profile."""
    if not GIVEUP_ON:
        return True
    p = p or battle_profile(None)[2]
    return ind["balance"] <= p["bal_max"] and own_losses(ind) >= p["loss_min"]


def tac_allows(tac, st):
    """E: the gate for the tactician's own hopeless rule (HOPELESS_RATIO). Uses the verdict's last measurement, else
    measures now. On an error: not allowed (the game's morale decides)."""
    if not GIVEUP_ON:
        return True
    try:
        v = tac.verdict
        ind = v.ind or v.measure(tac, st)
        return allows(profile(tac), ind)
    except Exception:
        return False


def hold_now(tac):
    """True: the battle is hopeless and the profile says hold (no withdraw, no rout from TWAI)."""
    return bool(GIVEUP_ON and getattr(tac, "hopeless", False) and profile(tac)["after"] == "hold")


def hold_profile(tac):
    """RW1: True when the battle's profile says hold (settlement / city defence), hopeless or not."""
    return bool(GIVEUP_ON and profile(tac)["after"] == "hold")


def general_flees(tac, u):
    """C: the general's special flight in the hopeless mode, only with the switch off."""
    return bool(tac.is_general(u)) and not GIVEUP_ON


def melee_may_go(tac):
    """B naval: with the switch on, ships in contact (boarded or in melee) do not withdraw."""
    return not (GIVEUP_ON and profile(tac)["kind"] == "naval")


def hold_groups(tac, st, foes, used):
    """B hold: no withdraw, no rout. Surrounded units in contact make the usual last stand; all others stay with the
    normal tactics (not marked used)."""
    if not getattr(tac, "_gu_hold_said", False):
        tac._gu_hold_said = True
        p = profile(tac)
        tac.log("Battle hopeless, give-up profile %s %s says hold: no withdraw and no rout from TWAI, every unit fights on "
                "(the general too), only its morale makes it flee" % (p["kind"], p["side"]))
    out = []
    for u in tac.own(st):
        uid = u["id"]
        if uid in used or uid in tac.withdrawn:
            continue
        c = tac.contacts(u, foes)
        if c and tac.surrounded(u, c):
            e = min(c, key=lambda f: (f["x"] - u["x"]) ** 2 + (f["z"] - u["z"]) ** 2)
            out.append({"name": "Last stand %s" % uid, "units": [uid], "task": "attack", "target": e["id"],
                        "on_target_lost": "nearest"})
            tac.notes[uid] = "last stand against %s (cannot get away)" % e["id"]
            used.add(uid)
    return out


def may_force(tac, u, foes):
    """D: may this withdrawn unit that did not obey get the rout line? Not in the hold mode, not when it is surrounded
    or on last stand. Switch off: always (old WF1)."""
    if not GIVEUP_ON:
        return True
    if hold_now(tac) or "last stand" in str(getattr(tac, "notes", {}).get(u["id"], "")):
        return False
    c = tac.contacts(u, foes or [])
    return not (c and tac.surrounded(u, c))


def mass_escalation():
    """D: the WF1 rule "WDF_LEARN units did not obey, force every further unit at once" only with the switch off."""
    return not GIVEUP_ON
