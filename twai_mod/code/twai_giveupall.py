"""twai_giveupall.py - GUA1: the battle is given up once, over all TWAI armies, with a hopeless veto (05.12.2026).

Why: owner decision 5 (MULTIARMY_DESIGN.md section 11, 02.12.): total forces and total losses of all TWAI armies
together decide; no army gives up alone; helpers follow the player. Owner answers 04.12. (ARCHITECTURE_TARGET.md
section 12): a locally lost army holds its normal line without withdraw, so the enemy stays bound there (I); its
general may still escape (GE1); a helper army takes "the player's units routed or gone at the map edge" as the
player giving up (J). CRITIC_2 N7: the veto must act BEFORE `tac.hopeless` is set, because NR1, MK1, TP1, RP1 and
ESC1 return early on it (the army would walk out of its melees). MULTIARMY_DESIGN L45 ("give up per army on its own
view") is overridden by decision 5.

gate(tac, st, foes, ratio) is called at the top of Tactician.hopeless_groups (only while not hopeless; field only by the
GU1 battle profile, since st["pa1_field"] is set later in the step):
- None: pass through, today's rule decides. This is the result with one army and with today's state: one Tactician
  sees every side "A" unit (A1, A2, ... all in tac.own), so today's verdict already counts all own armies. Nothing
  writes st["friends"] yet (MULTI1c will), so the wing and helper branches below wait for their inputs.
- "hold": a wing view (st["friends"] holds other TWAI armies, side "A") whose side is not lost. hopeless_groups
  returns [] before tac.hopeless is set: the army keeps its plan and line, the melee rules stay on, GE1 (the general's
  escape, no hopeless check) still works. Logged once per change when the army is locally lost.
- "give_up": the side is lost over all armies (own men + friends' men below ratio x the enemy's men), or a helper
  view whose player army has no unit left that is alive and not routing. The hook sets tac.hopeless (sticky, never
  undone), the usual withdraw and last stand code runs.
Inputs later packages provide (contract): st["friends"] (MULTI1c: other own armies; HELP1: the player's army and
other player allies); st["gua1_foes"] (optional, MULTI1c: the whole enemy, since a wing view holds only its enemy
lane; without it the view's foes count, which undercounts the enemy and so holds rather than gives up);
st["help1"] (True in a helper view) and st["help1_player"] (army key of the player's army, e.g. "E1", from the
Lua `la=` field). "Gone at the map edge" needs no map bounds: a player unit seen alive that is now missing or at
0 men no longer fights.
State: tac._gua1. Never raises (one "GUA1 error" log line, then pass through). Switch GUA1_ON.
"""
import twai_armycensus as AC
import twai_giveup as GU

GUA1_ON = True   # owner 17.11.: new switches default ON


def state(tac):
    s = tac.__dict__.get("_gua1")
    if s is None:
        s = tac._gua1 = {"seen": set(), "hold": None, "err": False, "done": False}
    return s


def _men(units, side=None):
    return sum(int(u.get("men") or 0) for u in units or []
               if u.get("kind") != "ship" and (u.get("men") or 0) > 0 and (side is None or u.get("side") == side))


def _army(tac, st):
    ids = sorted({AC._key(u.get("id", "")) for u in tac.own(st)})
    return "+".join(k for k in ids if k) or "?"


def gate(tac, st, foes, ratio):
    if not GUA1_ON:
        return None
    try:
        return _gate(tac, st, foes, ratio)
    except Exception as e:  # noqa: BLE001
        s = state(tac)
        if not s["err"]:
            s["err"] = True
            tac.log("GUA1 error: %s (today's give up rule decides)" % e)
        return None


def _gate(tac, st, foes, ratio):
    if GU.profile(tac)["kind"] != "field":
        return None   # field only: settlements, cities and naval battles keep today's rule (the hook is after the siege returns)
    friends = st.get("friends") or []
    if st.get("help1"):
        return _helper(tac, st, friends)
    mates = [u for u in friends if u.get("side") == "A"]
    if not mates:
        return None   # one army (today): pass through
    s = state(tac)
    own = tac.own(st)
    own_men, mate_men = _men(own), _men(mates, "A")
    all_foes = st.get("gua1_foes")
    foe_men = _men(all_foes if all_foes is not None else foes)
    keys = sorted({AC._key(u.get("id", "")) for u in mates} - {""})
    if foe_men and own_men + mate_men < ratio * foe_men:
        if not s["done"]:
            s["done"] = True
            tac.log("GUA1: side lost over all armies: %d own men (army %s %d, armies %s %d) against %d; army %s gives up "
                    "with the others" % (own_men + mate_men, _army(tac, st), own_men, "+".join(keys) or "-", mate_men,
                                         foe_men, _army(tac, st)))
        return "give_up"
    view_foe = _men(foes)
    verdict = getattr(tac, "verdict", None)
    local = bool(view_foe and own_men < ratio * view_foe) or bool(getattr(verdict, "lost", False))
    if local != s["hold"]:
        s["hold"] = local
        if local:
            tac.log("GUA1: army %s is locally lost (%d men against %d in its lane) but the side is not (%d against %d): "
                    "it holds its line, no withdraw, melee rules stay on; the general may still escape"
                    % (_army(tac, st), own_men, view_foe, own_men + mate_men, foe_men))
    return "hold"


def _helper(tac, st, friends):
    """Rule J: the helper gives up when the player's army has no unit left alive and not routing; else its own rule."""
    key = st.get("help1_player")
    if not key:
        return None
    s = state(tac)
    player = [u for u in friends if AC._key(u.get("id", "")) == key]
    alive = [u for u in player if u.get("kind") != "ship" and (u.get("men") or 0) > 0]
    s["seen"].update(u["id"] for u in alive)
    fighting = [u for u in alive if not u.get("routing")]
    if s["seen"] and not fighting:
        if not s["done"]:
            s["done"] = True
            tac.log("GUA1: helper army: the player's army %s is routed or gone (%d units seen, %d routing, none "
                    "fighting); the helper gives up with the player" % (key, len(s["seen"]), len(alive)))
        return "give_up"
    return None
