"""twai_meleecav.py - MCAV1 (owner rule 29.11.): melee cavalry stays in the melee, only shock riders cycle charge.

Owner: melee cavalry (json role melee_cav) is not shock cavalry. It does not ride out of a melee only to charge
again; it stays and fights. Shock cavalry (shock_cav), chariots and the general keep their cycle charges, missile
cavalry is unchanged.

Places that pulled a melee rider out only to recharge, each with a one-line hook:
1. F5 (twai_cavcycle._cav): the "time" pull out after F5_CONTACT_S in contact (holds). CYC1 (twai_strikecycle) gives
   the out point of that pull out (the way back after a flank or rear charge), so it goes with it.
2. The executor's own 8 s / 100 m cycle (twai_exec.Executor.attack_order, cycle_order): exec_cycle() is False for an
   own melee rider (ids from publish(), st["mcav1"], written at the start of Tactician.step).
3. SN3a street cavalry (twai_streetcav._rider): the 8 s pull out to the last route knot (stays).
Safety exits stay (owner standing rule: the power ratio decides, never stay in a losing fight): F5's H1 break score
pull out (F5_BREAK, with its CYC1 way back), the early pull out before a closing enemy shock rider or chariot (F5
point 3), SR1 free spears, SP2's 5 s on spears or pikes (F5 and the executor cycle on a spear target), GN1, PIKE1,
SP1, CH1 break off, NR1, withdraw and rout. SN3a keeps its ends (rout, enemy cavalry near, losses, tired).
Switch MCAV1_ON (False: every hook as before). Never raises (an error: as before).
"""
import sys

MCAV1_ON = True          # MCAV1 (owner 29.11.): False = melee cavalry cycles as before
ROLES = ("melee_cav",)   # json roles that stay in the melee (owner 29.11.: melee_cav is not shock cavalry)


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def stays(tac, u):
    """True when u is an own melee rider (json role melee_cav, not the general) that does not ride out to recharge."""
    if not MCAV1_ON:
        return False
    try:
        if _role(tac, u) not in ROLES:
            return False
        gen = getattr(tac, "is_general", None)
        return not (gen is not None and gen(u))
    except Exception:  # noqa: BLE001
        return False


def holds(tac, u, near=None, secs=None, key=None):
    """F5 hook: True when the F5 "time" pull out is skipped for u (stays). Logs once per contact episode key."""
    if not stays(tac, u):
        return False
    try:
        said = tac.__dict__.setdefault("_mcav1", set())
        k = (u["id"], key)
        if k not in said:
            said.add(k)
            ids = ", ".join(e["id"] for e in near or ())
            tac.log("MCAV1: %s stays in the melee with %s after %s s (melee cavalry, no recharge)" % (
                u["id"], ids or "?", "%d" % secs if secs is not None else "?"))
        notes = getattr(tac, "notes", None)
        if notes is not None:
            notes[u["id"]] = "MCAV1: melee cavalry stays in the melee"
    except Exception:  # noqa: BLE001
        pass
    return True


def publish(tac, st):
    """Tactician.step hook: st["mcav1"] = ids of the own melee riders that stay (for the executor). Never raises."""
    try:
        st["mcav1"] = set(u["id"] for u in st.get("units") or () if u.get("side") == "A" and stays(tac, u))
    except Exception:  # noqa: BLE001
        st.pop("mcav1", None)


def _spear_target(t, st):
    """SP2 keeps its 5 s executor cycle on a spear or pike target (a safety exit)."""
    try:
        CSP = sys.modules.get("twai_cavspear") or __import__("twai_cavspear")
        SPG = sys.modules.get("twai_spearguard") or __import__("twai_spearguard")
        return bool(CSP.SP2_ON and t is not None and not t.get("routing") and SPG.spear(t, st))
    except Exception:  # noqa: BLE001
        return False


def exec_cycle(u, t, st):
    """Executor hook: False when the executor's own cycle must not pull u out (an own melee rider, not on spears)."""
    if not MCAV1_ON:
        return True
    try:
        if u.get("id") not in ((st or {}).get("mcav1") or ()):
            return True
        return _spear_target(t, st)
    except Exception:  # noqa: BLE001
        return True
