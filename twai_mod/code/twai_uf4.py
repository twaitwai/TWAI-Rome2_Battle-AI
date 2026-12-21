"""twai_uf4.py - UF4: the army under missile fire never just repositions, it attacks (owner rule 20.12.).

UF1/ATR1 (twai_underfire) ended the defence once per battle and ATR1 could keep the army "away" for ever. Three rules:
  1. Re-arm: after UF1/ATR1 fired, the next defend posture (Claude plan, other rule) can fire again, at most once
     per UF4_REARM_S since the last fire (the fire history and the attrition balance start fresh).
  2. Away cap: the ATR1 away state ends in an attack after UF4_AWAY_MAX_S, at once when DW1 reports "no way left"
     inside the map, when the keep away cannot run (no map edge) or no shooter of his is left.
  3. No leaving at the same speed: ATR1 does not leave his missile range when his shooters are at least as fast as our
     slowest unit (the DW1 speed test, twai_defwait._speed); the army attacks instead. Unknown speeds do not block.
The attack is UF1's `_attack`: posture attack and phase advance for the whole army (melee included).
Safety first: nothing here fires on a lost battle (tac.hopeless) or an army withdraw (tac.withdrawn holds at least
half of the own units; a few withdrawn units do not stop UF4, fix 21.12.: the set is never cleared).
Hooks (twai_underfire): the gate in attack(), the away branch, _can_leave, _attack and _away_end. State: tac._uf4.
Switch UF4_ON. Log prefix "UF4:"."""
import twai_engineposture as PS

UF4_ON = True
UF4_REARM_S = 60      # guessed
UF4_AWAY_MAX_S = 60   # guessed


def state(tac):
    s = tac.__dict__.get("_uf4")
    if s is None:
        s = tac._uf4 = {"fired": None, "away0": None, "n": 0}
    return s


def _safe(tac, st):
    """False when the battle is lost or the army withdraws (half of the own units or more): UF4 stays out."""
    if getattr(tac, "hopeless", False):
        return False
    gone = getattr(tac, "withdrawn", None) or ()
    if not gone:
        return True
    own = [u["id"] for u in tac.own(st)]
    return sum(1 for x in own if x in gone) * 2 < len(own)


def fired(tac, now):
    """_attack hook: UF1/ATR1 fired at tick now."""
    if UF4_ON:
        s = state(tac)
        s["fired"], s["away0"] = now, None


def ended(tac):
    """_away_end hook: the away state is over."""
    if UF4_ON and "_uf4" in tac.__dict__:
        tac._uf4["away0"] = None


def rearm(tac, st, s1):
    """Gate hook in attack(): True when UF1 may fire again (s1["done"] is cleared here)."""
    if not UF4_ON:
        return False
    s, now = state(tac), st["tick"]
    t = s["fired"]
    if t is None or (0 <= now - t < UF4_REARM_S):
        return False
    if not PS.is_field(tac) or tac.posture() != "defend" or not _safe(tac, st):
        return False
    s1["done"], s1["away"] = False, None
    s1["hits"].clear()
    del s1["men"][:]   # the attrition balance starts fresh (no old men count over the gap)
    s["n"] += 1
    tac.log("UF4: defend posture again %d s after the last attack: the under fire rule is armed again (#%d)" % (
        max(0, now - t), s["n"]))
    return True


def speed_ok(tac, st):
    """(ok, reason) ATR1 may leave his range: not when his shooters are at least as fast as our slowest unit.
    Same test as DW1 (twai_defwait._speed, own slowest vs his fastest), but against his shooters. Unknown speeds block
    nothing (the old ATR1 behaviour)."""
    if not UF4_ON:
        return True, ""
    import twai_defwait as DW
    so = [DW._speed(tac, u) for u in tac.own(st)]
    se = [DW._speed(tac, e) for e in DW.shooters(tac, st)]
    if not so or not se or not all(so) or not all(se):
        return True, ""
    if min(so) <= max(se):
        return False, "his shooters are as fast as our slowest unit (own slowest %.1f m/s vs his fastest shooter %.1f " \
                      "m/s)" % (min(so), max(se))
    return True, ""


def away_over(tac, st, s1):
    """Away branch hook: the reason text when the ATR1 away state must end in an attack, else None."""
    if not UF4_ON or not _safe(tac, st):
        return None
    s, now = state(tac), st["tick"]
    if s["away0"] is None or now < s["away0"]:
        s["away0"] = s1["away"] if s1["away"] is not None else now
    t0 = s["away0"]
    if now - t0 >= UF4_AWAY_MAX_S:
        return "the army was away for %d s (at most %d s): it attacks" % (now - t0, UF4_AWAY_MAX_S)
    import twai_defwait as DW
    nw = (tac.__dict__.get("_dw1") or {}).get("said", {}).get("noway")
    if nw is not None and nw >= t0:
        return "DW1 has no way left inside the map: it attacks"
    ok, why, _ = DW.condition(tac, st)
    if not ok and why.startswith("map edge"):
        return "the keep away cannot run (%s): it attacks" % why
    if not DW.shooters(tac, st):
        return "no shooter of his is left: it attacks"
    ok, why = speed_ok(tac, st)
    if not ok:
        return "%s: it attacks" % why
    return None
