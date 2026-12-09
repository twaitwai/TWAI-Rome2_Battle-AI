"""twai_overranks.py - CMD7d (owner rule 06.12.): javelins and slings may throw over own ranks.

Owner: "They may throw over own ranks, but best, as always, not frontal; yet never go around alone."
Before: CMD7a (twai_cmdmiss._blocker) and CMD7c (twai_cmdshoot._corridor) refused a javelin or sling shot when an own
unit stood within CMD7_LOF_M (12 m) of the line of fire up to CMD7_LOF_SHORT_M (20 m) short of the target ("free
corridor"), and CMD7b (twai_cmdskirm) let only bows shoot from the back spot behind line 1 ("over the line").
Now (switch on):
  - the corridor no longer refuses: CMD7a, CMD7c and CMD7b's back spot only refuse a javelin or sling shot when an own
    unit stands right in front of the thrower (centre within CMD7D_FRONT_M of the firing spot, ahead towards the
    target): the missiles would hit its back (blocker, front_ok);
  - CMD7c keeps the preference: a spot with a free corridor ranks before a spot over own ranks (rank 0 before 1), the
    shortest walk inside each class; the here-pick and a kept pick over own ranks give way to a free-corridor spot;
  - unchanged: CMD7a's friendly-fire angle with own melee at the target (CMD7_FF_DEG, CMD7_MELEE_M), every cover and
    alone rule (MTP1, MS1 MC_COVER_M, MSH1, CMD7b screen and pull back, ALN1, ML1); bows arc over as before.
Log "CMD7d: A1.10 may throw at E1.2 over own A1.3 (no free corridor)", once per (unit, target) per CMD7D_SAY_S.
Memory tac._cmd1["cmd7d"] (nested in the CMD1 memory as CMD7a to CMD7c). Switch CMD7D_ON (False: the old corridor
refusal exactly). say() never raises; the other helpers run inside the callers' guarded hooks.
"""
import math
import sys

CMD7D_ON = True          # owner rule 06.12. (javelins and slings over own ranks)
CMD7D_WALK_M = 60.0         # fix 06.12.: a free-corridor spot beats a shot over own ranks only within this much more
                            # walk (as CMD7C_RUN_M: beyond it the unit would walk far and alone; the shorter walk wins)
CMD7D_FRONT_M = 8.0      # guessed: an own unit centre this close ahead of the thrower stands in its ranks' way (the
#                          missiles hit its back). Must stay below MC_HOLD_BACK_M (20 m): CMD7c's "behind" spot lies
#                          that far behind the line 1 unit and must stay legal.
CMD7D_SAY_S = 30         # one line per (unit, target) per this many game seconds

INF = float("inf")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def corridor_block(u, sp, e, own):
    """The old CMD7a corridor: the own unit within CMD7_LOF_M of the line of fire sp -> e (up to CMD7_LOF_SHORT_M short
    of e), or None. Callers have excluded bows."""
    CM7 = _mod("twai_cmdmiss")
    pe = _p(e)
    vx, vz = sp[0] - pe[0], sp[1] - pe[1]
    lp = math.hypot(vx, vz)
    if lp <= CM7.CMD7_LOF_SHORT_M:
        return None
    end = (pe[0] + vx * (CM7.CMD7_LOF_SHORT_M / lp), pe[1] + vz * (CM7.CMD7_LOF_SHORT_M / lp))
    for a in own:
        if a["id"] != u["id"] and CM7._seg_d(_p(a), sp, end) < CM7.CMD7_LOF_M:
            return a
    return None


def front_block(u, sp, e, own):
    """The own unit whose centre stands within CMD7D_FRONT_M of sp and ahead towards e, or None."""
    pe = _p(e)
    vx, vz = pe[0] - sp[0], pe[1] - sp[1]
    lv = math.hypot(vx, vz)
    if lv < 1e-6:
        return None
    for a in own:
        if a["id"] == u["id"]:
            continue
        rx, rz = a["x"] - sp[0], a["z"] - sp[1]
        if math.hypot(rx, rz) <= CMD7D_FRONT_M and (rx * vx + rz * vz) / lv > 0.0:
            return a
    return None


def blocker(tac, st, u, sp, e, own, log=False):
    """Javelin or sling at e from sp: the own unit that refuses the shot, or None (switch off: the old corridor)."""
    if not CMD7D_ON:
        return corridor_block(u, sp, e, own)
    b = front_block(u, sp, e, own)
    if b is not None:
        return b
    if log:
        c = corridor_block(u, sp, e, own)
        if c is not None:
            say(tac, st, (u["id"], e["id"]), "%s may throw at %s over own %s (no free corridor)" % (
                u["id"], e["id"], c["id"]))
    return None


def rank(tac, u, sp, e, c):
    """CMD7c class of a legal spot: 0 a free corridor (or a bow, or switch off), 1 over own ranks."""
    if not CMD7D_ON or c.get("mtype") == "arrow":
        return 0
    return 0 if corridor_block(u, sp, e, c["own"]) is None else 1


def step_back(u, e, c):
    """Owner 06.12.: a javelin or sling whose place is blocked right in front (front_block) may step back
    CMD7D_FRONT_M away from its target and throw from there; the spot, or None (bow, switch off, no block)."""
    if not CMD7D_ON or c.get("mtype") == "arrow":
        return None
    p, pe = _p(u), _p(e)
    if front_block(u, p, e, c["own"]) is None:
        return None
    vx, vz = p[0] - pe[0], p[1] - pe[1]
    lv = math.hypot(vx, vz)
    if lv < 1e-6:
        return None
    return (p[0] + vx / lv * CMD7D_FRONT_M, p[1] + vz / lv * CMD7D_FRONT_M)


def relax(cands):
    """CMD7c candidates ((class, walk/10, ...), kind, sp, e): a free spot (class 0) whose walk is more than CMD7D_WALK_M
    longer than the shortest walk over own ranks (class 1) counts as class 1, so the shorter walk wins."""
    if not CMD7D_ON:
        return cands
    w1 = min((c[0][1] for c in cands if c[0][0] == 1), default=None)
    if w1 is None:
        return cands
    return [((1,) + c[0][1:], c[1], c[2], c[3]) if c[0][0] == 0 and (c[0][1] - w1) * 10.0 > CMD7D_WALK_M else c
            for c in cands]


def note(tac, st, u, kind, sp, e, c):
    """One line when CMD7c's pick throws over own ranks."""
    if CMD7D_ON and c.get("mtype") != "arrow":
        b = corridor_block(u, sp, e, c["own"])
        if b is not None:
            say(tac, st, (u["id"], e["id"]), "%s throws at %s over own %s from %s (no free-corridor spot in reach)" % (
                u["id"], e["id"], b["id"], "the " + kind if kind != "here" else "its place"))


def back(tac, u):
    """CMD7b back spot: bows shoot over the line; with CMD7d javelins and slings as well."""
    return CMD7D_ON or _mod("twai_cmdmiss")._mtype(tac, u) == "arrow"


def front_ok(tac, st, u, e):
    """CMD7b back spot: a javelin or sling shot at e needs no own unit right in front (bows always pass)."""
    if not CMD7D_ON or _mod("twai_cmdmiss")._mtype(tac, u) == "arrow":
        return True
    own = [a for a in st["units"] if a.get("side") == "A" and a["id"] != u["id"] and a.get("kind") != "ship"
           and tac.alive(a)]
    return front_block(u, _p(u), e, own) is None


def say(tac, st, key, text):
    try:
        c1 = tac.__dict__.get("_cmd1")
        if not isinstance(c1, dict):
            tac.log("CMD7d: " + text)
            return
        now = st.get("tick") or 0
        m = c1.get("cmd7d")
        if not isinstance(m, dict) or (m.get("tick") is not None and now < m["tick"]):   # a new battle
            m = c1["cmd7d"] = {"tick": None, "said": {}}
        m["tick"] = now
        if now - m["said"].get(key, -INF) >= CMD7D_SAY_S:
            m["said"][key] = now
            tac.log("CMD7d: " + text)
    except Exception as ex:  # noqa: BLE001
        try:
            tac.log("CMD7d error: %s: %s" % (type(ex).__name__, ex))
        except Exception:  # noqa: BLE001
            pass
