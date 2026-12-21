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

# GU2 (owner 13.12.2026, player reports "retreats at 40 %", "withdrew before the attack"): later withdraw and never
# before the armies really fought. Both switches off = the rules before 13.12.
GU2_LOSS_ON = True       # loss_min of the profiles in GU2_LOSS_MIN (field both sides, village attack) ...
GU2_LOSS_MIN = {("field", "attack"): 60.0, ("field", "defend"): 60.0, ("settlement", "attack"): 60.0}   # ... (owner: 60)
GU2_CONTACT_ON = True    # no hopeless before the first contact + GU2_CONTACT_S (owner 13.12.: every battle type)
GU2_CONTACT_S = 120      # owner 13.12.: seconds after the first contact
GU2_CONTACT_PCT = 1.0    # chosen: dead or gone + routing of either side at or above this percent counts as contact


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
    elif GU2_LOSS_ON and (kind, side) in GU2_LOSS_MIN:
        loss = GU2_LOSS_MIN[(kind, side)]   # GU2 (owner 13.12.): later withdraw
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
        return allows(profile(tac), ind) and contact_ok(tac, st)   # GU2: not before the first contact + 120 s
    except Exception:
        return False


def track_contact(tac, st, ind=None):
    """GU2: remembers the tick of the first contact in tac._gu2_contact (melee of an own unit, or dead or gone +
    routing of either side at or above GU2_CONTACT_PCT). Called by twai_verdict every tick and by contact_ok. A new
    battle (the tick went back) starts again. Never raises."""
    try:
        now = st.get("tick") or 0
        c = getattr(tac, "_gu2_contact", None)
        if c is not None and now < c:
            c = tac._gu2_contact = None
        if c is not None:
            return c
        hit = False
        if ind and ind.get("own") and ind.get("foe"):
            o, f = ind["own"], ind["foe"]
            hit = (o.get("dead", 0) + o.get("rout", 0) >= GU2_CONTACT_PCT
                   or f.get("dead", 0) + f.get("rout", 0) >= GU2_CONTACT_PCT)
        if not hit:
            foes = [e for e in tac.foes(st) if (e.get("men") or 0) > 0]
            hit = any(tac.contacts(u, foes) for u in tac.own(st)) if foes else False
        if hit:
            tac._gu2_contact = now
            tac.log("GU2: first contact at t=%d: no withdraw before t=%d (owner 13.12.)" % (now, now + GU2_CONTACT_S))
        return tac._gu2_contact if hit else None
    except Exception as e:  # noqa: BLE001
        return __import__("twai_diag").swallow(getattr(tac, "log", None), "GU2", e, None)   # W0


def contact_ok(tac, st):
    """GU2: True when hopeless may be set: the first contact lies GU2_CONTACT_S or more back. Switch off: True. One
    gate for every place that sets tac.hopeless (Tactician.hopeless_groups, twai_cmdbig._lost, twai_vilattr.withdraw)
    and for the verdict level "lost" (twai_verdict). On an error: True (the old rules)."""
    if not (GIVEUP_ON and GU2_CONTACT_ON):
        return True
    try:
        c = track_contact(tac, st, getattr(getattr(tac, "verdict", None), "ind", None))
        return c is not None and (st.get("tick") or 0) - c >= GU2_CONTACT_S
    except Exception as e:  # noqa: BLE001
        return __import__("twai_diag").swallow(getattr(tac, "log", None), "GU2", e, True)   # W0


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


def last_stand_group(tac, u, c, key, note):
    """P2b M1: the last-stand group: attack the nearest enemy (smallest key); note has one %s for his id."""
    e = min(c, key=key)
    tac.notes[u["id"]] = note % e["id"]
    return {"name": "Last stand %s" % u["id"], "units": [u["id"]], "task": "attack", "target": e["id"],
            "on_target_lost": "nearest"}


GIVEUP_PHALANX_STAY_ON = True   # owner 12.12.: when the army gives up, encircled units (last stand, always) and phalanx
                                # units do not flee: a phalanx in contact makes the last stand, without contact it stays
                                # with the normal tactics; off = a phalanx withdraws like any other unit


def phalanx_stays(tac, u):
    """True for a unit with a phalanx ability (twai_noretreat.phalanx, NR1d) that is not the general. Never raises."""
    try:
        if tac.is_general(u):
            return False
        return bool(__import__("twai_noretreat").phalanx(tac, u))   # the NR1d test (twai_phalanx.phal_keys)
    except Exception:  # noqa
        return False


def unit_group(tac, st, u, foes, used, c, why, wd_log, key, note, sticky=True):
    """P2b M1: one unit of the hopeless army (c = its contacts): withdraw (log wd_log once) when it has no contact, or
    with sticky when withdrawn, the general flees, or in melee not surrounded and allowed to go; else last stand.
    Owner 12.12.: a phalanx does not flee: last stand in contact, None (normal tactics) without contact."""
    uid = u["id"]
    wd = uid in tac.withdrawn
    if __import__("twai_rwsiege").gen_stays(tac, st, u, True):   # RW1g: the general inside the walls / on a capture point stays
        return None
    if GIVEUP_PHALANX_STAY_ON and not wd and phalanx_stays(tac, u):   # owner 12.12.: a phalanx does not flee
        if not c:
            return None   # no contact: it stays with the normal tactics (not used), as the hold profile leaves it
        used.add(uid)
        return last_stand_group(tac, u, c, key, note)
    if not c or (sticky and (wd or general_flees(tac, u) or (not tac.surrounded(u, c) and melee_may_go(tac)))):
        if not wd:
            tac.withdrawn.add(uid)
            tac.log(wd_log(uid, u, c))
        g = tac.wd_group(st, u, foes, why)
    else:
        g = last_stand_group(tac, u, c, key, note)
    used.add(uid)
    return g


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
            out.append(last_stand_group(tac, u, c, lambda f: (f["x"] - u["x"]) ** 2 + (f["z"] - u["z"]) ** 2,
                                        "last stand against %s (cannot get away)"))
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
