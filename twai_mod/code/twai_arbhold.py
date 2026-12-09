"""twai_arbhold.py - MX2 (game test 20261130_000308): minimum hold of a unit's owner against churn.

Why: ARB0 logged "<unit> 3 owners in 10 s" 12 times in battle 1 of 20261130_000308. The pairs that flipped most:
CMD4 <-> hammer (5), ESC1 -> hammer/pair, hammer -> F5/EL2, guard <-> GE3, E1 <-> guard, JG1 <-> CMD4; e.g. A1.5
SV1 -> CMD4 -> JG1 in 10 s (CMD4 "back to hold", JG1 took it 1 s later). Most writers do not ask the claim registry
(twai_arbclaim.may_take), so its hold times only bind the few that do.

Rule (one final pass per field tick, after the last group writer before ARB0's meter; field battles only):
- Every unit has a holder: the owner of its final group (twai_arbiter.owner_of), with the tick it took the unit.
  Only holders of the classes in HELD (safety, shape, cycle, skirmish) are held; role defaults, plan tasks,
  directives, emergencies and exits have their own times.
- Within MX2_HOLD_S of the take a new owner of an equal or lower class (twai_arbclaim.CLASSES priority) does not get
  the unit: it goes back to its holder's job. Always free to take: a higher class; the unit in melee contact (melee
  bound, Tactician.contacts); an escape or a reveal (ALWAYS: ESC1, escape, SV1, SV2, GE4, VIS1c/d/e, SEEK1); a
  return into a line 1 block group (twai_exec.WB1_WALL, PKW1 cohesion first); a role default or unknown group
  (RELEASE: the role groups are built before the special writers, so the unit there means its holder let it go,
  e.g. SP3 "released (no cavalry within 300 m)", CMD4 "back to hold" ending; test_twai_sp3 check 23).
- Back to the holder: only into its group of this tick, when that group still runs with other units (the holder
  kept the job, another writer took the unit out of it: e.g. CMD4's "Cav group" A1.4 + A1.5, JG1 takes A1.5). A
  one-unit job that is gone is never copied back: from the final groups a writer that ended it (ESC1 "free of",
  SP3 "released", CH1) cannot be told from a writer that took the unit (test_twai_tactics seed 1: copies of ESC1 and
  CH1 jobs brought the general within 12 m of an enemy). Attack jobs are never held (a writer that ended an attack
  ended it for a reason, the power ratio rule): only move, halt and keep jobs are held.
Log: "MX2: A1.5 stays with CMD4 (Cav group left holds, 2 s of 8 s): JG1 waits" (once per unit and pair per hold).
State tac._mx2. Switch MX2_ON (off: no change). Never raises. No import of twai_tactics.
"""
import sys

import twai_arbiter as ARB

MX2_ON = True
MX2_HOLD_S = 8                                      # brief: a unit taken by a rule keeps it at least this long
HELD = ("safety", "shape", "cycle", "skirmish")     # holder classes that are held (twai_arbclaim.CLASSES)
ALWAYS = ("ESC1", "escape", "SV1", "SV2", "GE4", "VIS1c", "VIS1d", "VIS1ds", "VIS1e", "SEEK1", "SEEK1s")
FREE_CLASSES = ("exit", "melee", "emergency", "directive", "task")   # a new owner of these always takes
RELEASE = ("role", "calm", "other")   # the unit back at its role default (or unknown): its holder let it go
HOLD_TASKS = ("move", "halt", "keep")              # only these jobs are kept or copied


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _prio(cls):
    return _mod("twai_arbclaim").CLASSES.get(cls, (0, 0))[0]


def _field(tac):
    try:
        return _mod("twai_pikepin").field(tac)
    except Exception:  # noqa: BLE001
        return False


def _wall(name):
    try:
        EX = _mod("twai_exec")
        return str(name or "").startswith(EX.WB1_WALL)
    except Exception:  # noqa: BLE001
        return False


def _first(groups):
    """uid -> (index, group) of the first group that holds it (as ARB0 counts)."""
    out = {}
    for i, g in enumerate(groups or ()):
        for uid in g.get("units") or ():
            out.setdefault(uid, (i, g))
    return out


def free_take(tac, st, uid, new_owner, new_cls, new_name, held, foes):
    """True when the new owner may take uid at once (module text)."""
    if new_owner in ALWAYS or new_cls in FREE_CLASSES or new_cls in RELEASE or _wall(new_name):
        return True
    if _prio(new_cls) > _prio(held["cls"]):
        return True
    u = st["by_id"].get(uid)
    try:
        if u is not None and tac.contacts(u, foes):
            return True
    except Exception:  # noqa: BLE001
        return True
    return False


def apply(tac, st, groups, foes):
    """Final pass hook in Tactician.step (before ARB0's meter). Changes groups in place. Never raises."""
    if not MX2_ON:
        return
    try:
        if _mod("twai_commit").replaces(st):
            return   # ARB7b live: the commitment in ARB5's slot replaces this hold (twai_commit.py)
    except Exception:  # noqa: BLE001
        pass
    try:
        if _field(tac):
            _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("MX2 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass


def _back(groups, uid, cur, held):
    """Move uid from its current group back to its holder's job. True when done."""
    name = held["name"]
    home = next((g for g in groups if g is not cur and str(g.get("name") or "") == name), None)
    if home is None or home.get("task") not in HOLD_TASKS:
        return False
    cur["units"] = [x for x in cur.get("units") or () if x != uid]
    if not cur["units"]:
        groups.remove(cur)
    home["units"] = list(home.get("units") or ()) + [uid]
    return True


def _apply(tac, st, groups, foes):
    now = st.get("tick") or 0
    mem = tac.__dict__.setdefault("_mx2", {"own": {}, "said": {}})
    own = mem["own"]
    by = _first(groups)
    for uid, (_i, g) in list(by.items()):
        u = st["by_id"].get(uid)
        if u is None or u.get("side") != "A":
            continue
        name = str(g.get("name") or "")
        o, c = ARB.owner_of(name)
        h = own.get(uid)
        if h is not None and o != h["owner"] and h["cls"] in HELD and now - h["since"] < MX2_HOLD_S:
            if not free_take(tac, st, uid, o, c, name, h, foes) and _back(groups, uid, g, h):
                key = (uid, h["owner"], o, h["since"])
                if key not in mem["said"]:
                    mem["said"][key] = now
                    tac.log("MX2: %s stays with %s (%s holds, %d s of %d s): %s waits" % (
                        uid, h["owner"], h["name"], now - h["since"], MX2_HOLD_S, o))
                continue
        if h is None or o != h["owner"]:
            h = own[uid] = {"owner": o, "cls": c, "since": now, "name": name}
        h["name"] = name
    if len(mem["said"]) > 400:
        mem["said"] = {k: t for k, t in mem["said"].items() if now - t < 60}
