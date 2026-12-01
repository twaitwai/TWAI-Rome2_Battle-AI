"""twai_standoff.py - SO1: the attacker does not stand still before a waiting enemy (owner 23.11., game test
20261123_151227, battle 1: the phalanx block stood "on slot" 120 to 135 m from his standing line from 15:18:09 to
15:20:37, only Claude's review broke it; PKW1 lets a pike chase an enemy only PKW1_CHASE_M beyond the wall line, and
the phase engage never moves the anchor).

Rule: posture attack, field battle, phase advance or engage, a pike and hoplite block exists. When no block member is
within SO1_CONTACT_M of an enemy land unit and his foot does not close in (DA1 closing speed below DA1_CLOSE_MS) for
SO1_STAND_S game seconds while his foot in front of the block is within SO1_MAX_M, the block gets one attack directive
on the nearest enemy foot in front (DA1's block attack, BA1 moves the whole block as one: the line stays closed).
Repeated every SO1_REPEAT_S while the stand-off lasts. Hook: Tactician.update_phase after the DA1 hook (2 lines).
Never raises ("SO1 error: ..."). Switch SO1_ON (False: the engine exactly as before).
"""
import twai_defattack as DA

SO1_ON = True
SO1_STAND_S = 25          # no block contact and no closing enemy for this many game seconds
SO1_CONTACT_M = 40.0      # a block member this close to an enemy land unit is in contact
SO1_MAX_M = 300.0         # the nearest enemy foot in front of the block is within this
SO1_REPEAT_S = 30         # next directive at the earliest this long after the last


def _state(tac, now):
    s = tac.__dict__.get("_so1")
    if s is None or (s.get("tick") is not None and now < s["tick"]):   # a new battle
        s = tac._so1 = {"tick": None, "since": None, "last": -10 ** 9}
    s["tick"] = now
    return s


def update(tac, st, foes):
    """update_phase hook. Never raises."""
    if not SO1_ON:
        return
    try:
        _update(tac, st, foes)
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("SO1 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa
            pass


def _update(tac, st, foes):
    now = st["tick"]
    s = _state(tac, now)
    if tac.plan is None or tac.posture() != "attack" or tac.phase not in ("advance", "engage")             or not DA.PS.is_field(tac):
        s["since"] = None
        return
    import twai_blockattack as BA
    import twai_pikewall as PW
    ids = PW.block_ids(tac, st)
    members = [u for u in tac.own(st) if u["id"] in ids]
    his = DA.his_units(tac, st)
    if not members or not his:
        s["since"] = None
        return
    contact = any(DA._d(DA._p(u), DA._p(e)) < SO1_CONTACT_M for u in members for e in his)
    v = DA.closing_speed(tac, st, DA.state(tac, now))
    if contact or v is None or v >= DA.DA1_CLOSE_MS:
        s["since"] = None
        return
    if s["since"] is None:
        s["since"] = now
    ahead = BA.front(tac, foes, members) if BA.BA1_ON else []
    if not ahead or now - s["since"] < SO1_STAND_S or now - s["last"] < SO1_REPEAT_S:
        return
    near = min(DA._d(DA._p(u), DA._p(ahead[0])) for u in members)
    if near > SO1_MAX_M:
        return
    s["last"] = now
    tac.log("SO1: stand-off for %d s, his foot %.0f m ahead and not closing" % (now - s["since"], near))
    DA._block_attack(tac, st, foes, now, "SO1")
