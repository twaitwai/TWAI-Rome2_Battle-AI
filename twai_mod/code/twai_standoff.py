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
SO1 fix 15.12. (owner 15.12., scene bank Mixes_1412 finding 1, switch SO1_NOBLOCK_ON): an army without a pike or hoplite
block never measured a stand-off, so CMD2 never set "break the stand-off" and CMD6b never advanced line 1: after the
first clash the line stood 80 to 130 m from a holding enemy for 116 to 294 s. Without a block the same measure runs on
the line 1 foot (no missile units, not withdrawn) once the first clash has happened (not during the approach): a line 1
foot or block unit within SO1_CONTACT_M of an enemy foot unit that is no skirmisher (no rider, no missile foot) latches
tac._so1["met"] (also with a block, read by twai_cmdlead's whole line advance via met()); then no member that close to
an enemy and his foot not closing starts the clock. It only starts the clock (tac._so1["since"], read by twai_cmdgoal);
the block attack directive stays a block matter, and a block army keeps its old stand-off during the approach.
SO1_NOBLOCK_ON off: no clock without a block, exactly as before.
SO1F (GT-ATT-1812b, owner 18.12.: "the main army must not stop close and freeze as in the test battle", switch SO1F_ON):
missile fire on the measured line (bridge flag under_fire or UF1's losses without melee, within SO1F_KEEP_S) is a
stand-off reason at once: the clock is not reset by an unknown or closing speed of his foot, and a line without a block
does not wait for the first clash. Then the block gets the BA1 attack after SO1_STAND_S as before (its holder chosen
through twai_arbclaim and BA1's safety, claim class directive), and a line without a block counts as met for CMD6b's
whole line advance (fire()). A block attack the stand-off started (SO1, CMD6b) sees his foot as far as SO1_MAX_M
(twai_blockattack.reach; Claude's directives keep BA1_FRONT_M). Hold jobs never count: hidden units (an ambush), a fort battle, a given-up battle (GUA1,
twai_linekeep.gate); villages, cities and walls are no field battle. While GATHER1 gathers the army (twai_gather.active)
SO1 does not push at all: the gathering is a planned move. Log "SO1: ... under his missile fire ...". Off: as before.
"""
import twai_defattack as DA

SO1_ON = True
SO1_STAND_S = 25          # no block contact and no closing enemy for this many game seconds
SO1_CONTACT_M = 40.0      # a block member this close to an enemy land unit is in contact
SO1_MAX_M = 300.0         # the nearest enemy foot in front of the block is within this
SO1_REPEAT_S = 30         # next directive at the earliest this long after the last
SO1_NOBLOCK_ON = True        # SO1 fix 15.12.: without a block the line 1 foot is measured (stand-off clock only)
SO1F_ON = True            # GT-ATT-1812b: fire on the line is a stand-off reason at once; no push while GATHER1 gathers
SO1F_KEEP_S = 5           # chosen: a hit within this many seconds still counts (the bridge flag has gaps)
SO1F_MARGIN_S = 5         # chosen: a line under fire stands at most SO1_STAND_S + this (the test bound of the guard)


def _line_foot(tac, st):
    """SO1 fix 15.12.: the line 1 foot that is measured without a block (no missile foot, not withdrawn)."""
    import twai_linekeep as LK
    wd = getattr(tac, "withdrawn", None) or ()
    return [u for u in tac.with_role(st, "line1") if tac.alive(u) and LK.foot(tac, u)
            and not LK.is_missile_unit(tac, u) and u["id"] not in wd]


def _clash(tac, st, block, his):
    """SO1 fix 15.12.: True when a line 1 foot unit (or a block member) stands within SO1_CONTACT_M of an enemy foot unit
    that is no skirmisher (no rider, no missile foot): the first clash of the main lines. Skirmishes do not count."""
    import twai_linekeep as LK
    foes = [e for e in his if not LK.mounted(tac, e) and not LK.is_missile_unit(tac, e)]
    if not foes:
        return False
    mine = {u["id"]: u for u in _line_foot(tac, st)}
    mine.update({u["id"]: u for u in block})
    return any(DA._d(DA._p(u), DA._p(e)) < SO1_CONTACT_M for u in mine.values() for e in foes)


def met(tac):
    """SO1 fix 15.12.: True after the first clash of the main lines (read by CMD6b's whole line advance)."""
    try:
        return bool((tac.__dict__.get("_so1") or {}).get("met"))
    except Exception:  # noqa: BLE001
        return False


def fire(tac):
    """SO1F (GT-ATT-1812b): True while the running stand-off is one under his missile fire (read by CMD6b's whole line
    advance beside met(): a line without a block under fire does not wait for the first clash)."""
    try:
        s = tac.__dict__.get("_so1") or {}
        return bool(SO1F_ON and s.get("since") is not None and s.get("fso"))
    except Exception:  # noqa: BLE001
        return False


def _hot(tac, st, members, s, now):
    """SO1F: True when a measured member (not hidden: an ambush waits) was under his missile fire within SO1F_KEEP_S:
    the bridge flag under_fire or UF1's losses without melee (the caller checks contact)."""
    if not SO1F_ON or (tac.battle or {}).get("fort"):
        return False
    import twai_linekeep as LK
    import twai_underfire as UF
    if not LK.gate(tac, st):   # GUA1: a given-up battle retreats, the deployment
        return False
    for u in members:
        if u.get("hidden"):
            continue
        if u.get("under_fire") or (UF.UF1_LOSS_ON and UF._lossy(tac, u, now)):
            s["hit"] = now
            break
    return s.get("hit") is not None and now - s["hit"] <= SO1F_KEEP_S


def _gathering(tac, s):
    """SO1F: GATHER1 gathers the army (both parts meet half way): no stand-off push (a planned move, no freeze)."""
    if not SO1F_ON:
        return False
    try:
        on = bool(__import__("twai_gather").active(tac))
    except Exception:  # noqa: BLE001
        return False
    if on and not s.get("gsaid"):
        tac.log("SO1: GATHER1 gathers the army: no stand-off push while both parts meet (GT-ATT-1812b)")
    s["gsaid"] = on
    return on


def _state(tac, now):
    s = tac.__dict__.get("_so1")
    if s is None or (s.get("tick") is not None and now < s["tick"]):   # a new battle
        s = tac._so1 = {"tick": None, "since": None, "last": -10 ** 9, "met": False, "fso": None,
                           "hit": None}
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
    if tac.plan is None or tac.posture() != "attack" or tac.phase not in ("advance", "engage")             or not DA.PS.is_field(tac) or _gathering(tac, s):
        s["since"] = s["fso"] = None
        return
    import twai_blockattack as BA
    import twai_pikewall as PW
    ids = PW.block_ids(tac, st)
    members = [u for u in tac.own(st) if u["id"] in ids]
    his = DA.his_units(tac, st)
    s["met"] = bool(s.get("met")) or _clash(tac, st, members, his)   # SO1 fix 15.12.: the first clash is latched
    line = not members and SO1_NOBLOCK_ON
    if line:   # SO1 fix 15.12.: no block, the line 1 foot is measured
        members = _line_foot(tac, st)
    if not members or not his:
        s["since"] = s["fso"] = None
        return
    contact = any(DA._d(DA._p(u), DA._p(e)) < SO1_CONTACT_M for u in members for e in his)
    hot = not contact and _hot(tac, st, members, s, now)   # SO1F: his missile fire is a stand-off reason at once
    if line and not s["met"] and not hot:   # SO1 fix 15.12.: only after the first clash (before it the advance and its missile phase run)
        s["since"] = s["fso"] = None
        return
    v = DA.closing_speed(tac, st, DA.state(tac, now))
    if contact or ((v is None or v >= DA.DA1_CLOSE_MS) and not hot):
        s["since"] = s["fso"] = None
        return
    if s["since"] is None:
        s["since"] = now
    if hot and not s.get("fso"):
        s["fso"] = now
        tac.log("SO1: the line stands under his missile fire without contact: the stand-off counts at once (%s)" % (
            "whole line 1 advance after %d s, no block" % SO1_STAND_S if line else "block attack after %d s" % SO1_STAND_S))
    if line:   # SO1 fix 15.12.: the clock only, one log line per SO1_REPEAT_S
        if now - s["since"] >= SO1_STAND_S and now - s["last"] >= SO1_REPEAT_S:
            s["last"] = now
            tac.log("SO1: line 1 stand-off for %d s (no block), %s (SO1 fix 15.12.)" % (
                now - s["since"], "under his missile fire" if s.get("fso") else "his foot not closing"))
        return
    depth = BA.reach() if SO1F_ON else None   # SO1F: the block attack sees as far as the stand-off (SO1_MAX_M)
    ahead = BA.front(tac, foes, members, depth) if BA.BA1_ON else []
    if not ahead or now - s["since"] < SO1_STAND_S or now - s["last"] < SO1_REPEAT_S:
        return
    near = min(DA._d(DA._p(u), DA._p(ahead[0])) for u in members)
    if near > SO1_MAX_M:
        return
    s["last"] = now
    tac.log("SO1: stand-off for %d s, his foot %.0f m ahead and %s" % (
        now - s["since"], near, "shooting at the block" if s.get("fso") else "not closing"))
    DA._block_attack(tac, st, foes, now, "SO1", arb=SO1F_ON, depth=depth)
