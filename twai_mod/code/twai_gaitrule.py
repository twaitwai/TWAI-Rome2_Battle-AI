"""twai_gaitrule.py - ARB7e: gait under the phase pace policy (rebuild package 17, owner 04.12.2026: live).

Why: ARCHITECTURE_TARGET 2.3.2 and 2.4 example 5 (RN1b vs advance): a unit-level gait proposal (RN1, RN1b, TERR2c,
any writer that sets "run") acts only inside the pace policy of the phase (level S). Before ARB7e RN1b kept its own
private list of phases without a run (twai_formrun.RN1B_NO_PHASES, fix 02.12.: a run in the advance carried lines and
pike blocks into contact).

Pace policy (POLICY, by Tactician.phase):
- form, hold: "slot": a unit may run to its slot (RN1, RN1b, TERR2c hill race act as today).
- advance: "line": the line walks together. In the resolver slot every move group of class role (Line, Reserve,
  Spear, Flank, Join, ...) whose living units are all foot loses "run" and its "rn1b" list. Never touched: the classes
  exit, emergency, skirmish (RW1, WF1, GE1, CX1, escape, ARB7c's exit point users, SV1), level R reflexes (ESC1,
  PIKE1, SKV1, VIS1d back), F jobs, plan tasks and Claude directives, attack tasks (hammer and charge runs), riders.
- engage, pursuit: "job": the job sets the gait (today's groups, RS1 reserve run and attack runs unchanged); U-level
  runs to a slot (RN1b) are not allowed.
- other phases (deploy, unknown): no policy, today's behaviour.
The pass only ever removes a run, it never sets one, so the fatigue limits (B1b calm_groups, the RN1 and TERR2c
tired tests) stay exactly as today.
Hooks: twai_propose.resolve (ARB5's slot, after ARB7b commitment; field only, never with ARB5 "off") calls apply();
twai_formrun._apply_b asks u_run_blocked() instead of reading RN1B_NO_PHASES (unread when live and the slot runs).
Modes ARB7E_MODE: "off" (exactly today), "shadow" (the pass logs "ARB7e shadow: ..." and changes nothing; RN1b keeps
its list), "live". Logs "ARB7e: ..." once per group name and phase, "ARB7e error" once. State tac._arb7e. Never
raises. No import of twai_tactics.
"""
import sys

ARB7E_MODE = "live"        # owner 04.12.: everything on and live ("off" | "shadow" | "live")
MODES = ("off", "shadow", "live")
POLICY = {"form": "slot", "hold": "slot", "advance": "line", "engage": "job", "pursuit": "job"}
LINE_CLASSES = ("role",)   # chosen: only role groups are "the line" (S level role defaults)
ARB7E_KEEP = 400           # said keys kept before the oldest are dropped


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def mode():
    """The acting mode: ARB7E_MODE, unknown values "off"."""
    return ARB7E_MODE if ARB7E_MODE in MODES else "off"


def policy(tac):
    """The pace policy of the tactician's phase: "slot", "line", "job" or None (no policy)."""
    return POLICY.get(getattr(tac, "phase", None))


def slot_on(st):
    """ARB5's resolver slot runs this tick (twai_propose.on: ARB5 not "off", field battle)."""
    try:
        return bool(_mod("twai_propose").on(st))
    except Exception:  # noqa: BLE001
        return False


def u_run_blocked(tac, st, old_phases):
    """twai_formrun RN1b gate: True when a unit-level run to a slot is not allowed in this phase. Live with the slot
    running: the pace policy (only "slot" phases allow it; no policy: as the old list). Else the old list."""
    ph = getattr(tac, "phase", None)
    if mode() == "live" and slot_on(st):
        p = POLICY.get(ph)
        if p is not None:
            return p != "slot"
    return ph in old_phases


def _state(tac):
    s = tac.__dict__.get("_arb7e")
    if s is None:
        s = {"said": {}, "err": False, "n": 0}
        tac.__dict__["_arb7e"] = s
    return s


def _say(tac, s, key, text):
    if key in s["said"]:
        return
    if len(s["said"]) >= ARB7E_KEEP:
        s["said"].pop(next(iter(s["said"])))
    s["said"][key] = True
    try:
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


def _line_group(g, by):
    """A move group of the line: class role, no reflex tag, all living units foot (not the general)."""
    if g.get("task") != "move" or not (g.get("run") is True or g.get("rn1b")):
        return False
    ARB = _mod("twai_arbiter")
    own, cls = ARB.group_owner(g)
    if cls not in LINE_CLASSES or ARB.level_of(own) == "R":
        return False
    us = [by.get(x) for x in g.get("units") or ()]
    us = [u for u in us if u is not None and not u.get("routing") and (u.get("men") or 0) > 0]
    return bool(us) and all(u.get("kind") == "inf" and not u.get("general") for u in us)


def apply(tac, st, groups, foes=None):
    """ARB5 slot pass on the final groups. Never raises; changes groups only in "live"."""
    m = mode()
    if m == "off" or not st or not st.get("pa1_field") or not groups:
        return 0
    try:
        return _apply(tac, st, groups, m)
    except Exception as e:  # noqa: BLE001
        s = _state(tac)
        if not s["err"]:
            s["err"] = True
            try:
                tac.log("ARB7e error: %s: %s" % (type(e).__name__, e))
            except Exception:  # noqa: BLE001
                pass
        return 0


def _apply(tac, st, groups, m):
    p = policy(tac)
    if p != "line":
        return 0
    by = st.get("by_id") or {u["id"]: u for u in st.get("units") or ()}
    ph = getattr(tac, "phase", None)
    n = 0
    for g in groups:
        if not _line_group(g, by):
            continue
        name = g.get("name") or "?"
        ids = ", ".join(str(x) for x in (g.get("units") or ())[:6])
        s = _state(tac)   # created at the first hit only (no state change in ticks without one)
        if m == "shadow":
            _say(tac, s, ("shadow", name, ph), "ARB7e shadow: t=%s %s (%s) would walk in line (phase %s)" % (
                st.get("tick"), name, ids, ph))
            continue
        g["run"] = False
        g.pop("rn1b", None)
        n += 1
        _say(tac, s, (name, ph), "ARB7e: t=%s %s (%s) walks in line (phase %s: no run into contact)" % (
            st.get("tick"), name, ids, ph))
        s["n"] += 1
    return n
