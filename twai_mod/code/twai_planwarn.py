"""twai_planwarn.py - MX3 (game test 20261130_000308): E501 only for notes on Claude's groups.

Why: the commander (twai_general2) filed every executor note on the tactician's plan as E501 "notes on the plan"
(cause text "Claude forgot units, set wrong targets or invalid values"). In that game test six of them came from
engine groups: "Line 2: slots lay on those of Line 1 pike wall waits, shifted back by 25 m" (the PKW1 wall wins
the overlap since WB1) and "Line 2: slots lay on those of Elephant out A1.9". The tactician's plan holds Claude's
groups ("Claude: <uid>" directives, "Plan: <uid>" plan tasks) next to the engine's own groups.

Rule: a note belongs to the group whose name it starts with (longest name first). Notes on a group named with one
of CLAUDE_PREFIX go on as E501, all others (engine groups, notes without a group) go to the general log as one
info line "MX3: engine plan note: ..." (the same text at most once per MX3_SAY_S seconds).
  split(warn, groups)            -> (claude_notes, engine_notes)
  e501(cmdr, warn, plan, now)    the commander hook: logs the engine notes, returns the notes for E501
Switch MX3_ON (off: every note is E501 as before). Never raises (on an error all notes stay E501).
"""

MX3_ON = True
MX3_SAY_S = 30                        # the same engine note at most once in this many seconds
CLAUDE_PREFIX = ("Claude:", "Plan:")  # group name prefixes of Claude's groups (directives, plan tasks)


def owner_group(note, names):
    """The longest group name the note starts with ("<name>: ..."), or None."""
    best = None
    for n in names:
        if n and note.startswith(n + ":") and (best is None or len(n) > len(best)):
            best = n
    return best


def split(warn, groups):
    """(claude_notes, engine_notes) of the executor notes."""
    names = [str(g.get("name") or "") for g in groups or ()]
    mine, eng = [], []
    for w in warn or ():
        n = owner_group(str(w), names)
        (mine if n is not None and n.startswith(CLAUDE_PREFIX) else eng).append(w)
    return mine, eng


def e501(cmdr, warn, plan, now=None):
    """Commander hook after Executor.set_plan: the notes that go on as E501 (Claude's), the engine notes logged."""
    if not MX3_ON or not warn:
        return warn
    try:
        mine, eng = split(warn, (plan or {}).get("groups"))
        said = cmdr.__dict__.setdefault("_mx3", {})
        for w in eng:
            last = said.get(w)
            if last is not None and now is not None and now - last < MX3_SAY_S:
                continue
            said[w] = now if now is not None else 0
            cmdr.log("MX3: engine plan note: %s" % w)
        return mine
    except Exception as e:  # noqa: BLE001
        try:
            cmdr.log("MX3 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass
        return warn
