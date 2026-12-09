"""twai_vilreplan.py - VIL2h: a village map found late makes the start plan again (owner 06.12. "ja muss dann neu
gemacht werden"). When the village map pick stays undecided at the start, VIL2i (battle start recheck, late
"battle start"), VIL2f (movement, sure "movement") or VIL2g can decide the map later. twai_village.groups then starts
the VIL1 groups, but the start plan stayed the one made without the map (posture, anchor, face).

step(cmdr, st)   Commander.tick hook, each tick before the Claude ask check and LP1 (switch VIL2H_ON). Never raises.
    The start plan counts as made once Claude was asked (tac.last_ask set), at level easy once LP1 ran (LP1 state
    done), without Claude (no_claude) at the first tick. Late: the village map (the loader result, also before
    twai_village.model took it) was missing when the start plan was made and is there now. Once per battle:
    - level easy with LP1 on: LP1 runs once more (its state reset), its VIL1 village start plan now finds the map;
    - no Claude (no_claude, or level easy with LP1 off): one log line, the plan stays, the VIL1 groups lead;
    - levels normal and hard: the existing review path asks Claude (tac.ask with an OBJ_REASONS and QUICK_REASONS
      prefix "Battle start", REASON below) in a new conversation with the full briefing as SO1 and FORT1 do
      (turns = SESSION_TURNS): want_claude asks only when no ask is pending and the ask gap is over, RQ1 adds its
      quick ask by its own rules, C0r keeps a fundamental reason.
A map known when the start plan was made: nothing. State: cmdr._vil2h. Log prefix "VIL2h:"."""
import sys

VIL2H_ON = True
REASON = "Battle start again: village map found late: %s, the start plan was made without it"
_UNSEEN = "unseen"


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def _st(cmdr):
    g = cmdr.__dict__.get("_vil2h")
    if g is None:
        g = cmdr.__dict__["_vil2h"] = {"done": False, "blind": None, "last": _UNSEEN}
    return g


def vil_model(tac):
    """The village map of this battle: twai_village's model or the loader result not taken yet, else None."""
    s = _V().state(tac)
    if s.get("model") is not None:
        return s["model"]
    ld = s.get("load")
    return ld.get("model") if isinstance(ld, dict) else None


def _lp_on():
    lp = sys.modules.get("twai_localplan")
    return bool(lp is not None and getattr(lp, "LP1_ON", False))


def planned(cmdr):
    """True once the start plan was made (see the module text)."""
    if getattr(cmdr, "level", None) == "easy" and _lp_on():
        return bool((cmdr.__dict__.get("_lp1") or {}).get("done"))
    if getattr(cmdr, "no_claude", False):
        return True
    if (cmdr.__dict__.get("_lv6") or {}).get("start") is not None:   # LV6b: a base start plan was made
        return True
    return getattr(cmdr.tac, "last_ask", None) is not None


def step(cmdr, st):
    """Commander.tick hook (see the module text)."""
    if not VIL2H_ON:
        return
    g = _st(cmdr)
    if g["done"]:
        return
    try:
        _step(cmdr, st, g)
    except Exception as ex:  # noqa
        g["done"] = True
        cmdr.log("VIL2h error: %s: %s (the start plan stays)" % (type(ex).__name__, ex))


def _step(cmdr, st, g):
    V = _V()
    tac = cmdr.tac
    if not V.VIL1_ON or not V.village(tac):
        return
    m = vil_model(tac)
    if g["blind"] is None:
        if not planned(cmdr):
            g["last"] = m
            return
        before = m if g["last"] is _UNSEEN else g["last"]   # the map when the start plan was made (last tick)
        if before is not None:
            g["done"] = True                                 # the map was known: nothing to do
            return
        g["blind"] = True
    g["last"] = m
    if m is None:
        return
    g["done"] = True
    _replan(cmdr, st, m)


def _replan(cmdr, st, m):
    V = _V()
    s = V.state(cmdr.tac)
    ld = s.get("load") if isinstance(s.get("load"), dict) else {}
    how = ld.get("late") or ld.get("sure") or "late pick"
    head = "VIL2h: village map %s found late (tick %s, %s), the start plan was made without it" % (
        V._short(m), st.get("tick"), how)
    if getattr(cmdr, "level", None) == "easy" and _lp_on():
        lp = cmdr.__dict__.get("_lp1")
        if isinstance(lp, dict):
            lp["done"], lp["t0"] = False, None
        V.model(cmdr.tac, st, s)   # twai_village takes the loader's map now, LP1 runs right after this hook
        cmdr.log(head + ": LP1 makes the local start plan once more")
        return
    if getattr(cmdr, "no_claude", False):
        cmdr.log(head + ": no Claude, the plan stays, the VIL1 groups lead")
        return
    if getattr(cmdr, "started", False):
        turns = getattr(sys.modules.get(type(cmdr).__module__), "SESSION_TURNS", 25)
        cmdr.turns = max(getattr(cmdr, "turns", 0), turns)   # a new conversation with the full briefing (SO1, FORT1)
    bc = sys.modules.get("twai_basecall")
    if bc is not None and getattr(bc, "LV6B_ON", False):   # LV6b: the base start plan again at once, Claude improves it
        V.model(cmdr.tac, st, s)
        bc.again(cmdr, st)
    cmdr.tac.ask(REASON % V._short(m))
    cmdr.log(head + ": Claude is asked for a new start plan%s" % (
        " after the running ask" if getattr(cmdr, "pending", None) is not None else ""))
