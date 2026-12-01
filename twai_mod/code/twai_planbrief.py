"""twai_planbrief.py - PT1 fix 19.11.: the briefing row of a plan task tells Claude the real state.

Session 20261119_113034 battle 2: the briefing said "A1.3: hold_off E1.2 (plan 4) | done | held by PK1, part 1 since
202 s" while A1.3 had fought the pikes E1.2 frontally for 3 minutes. Cause: twai_plancheck._check skips done tasks, so
holder, part and start tick stayed frozen from before the end. Now (brief_lines, switch twai_plantask.PT1_ON):
- hold_off in part 1 and the unit in contact with its target: "in melee with E1.2 (front), the hold failed"
  (front/side/rear from the target's facing, no qualifier without a bearing), running or done;
- a done task: "ended (<why>)", no holder, part or time;
- held by PK1: "held by PK1 (state HOLD)" from tac._pk1 (read only); plain "held by PK1" without a PK1 state.
Pure text, never raises (brief_lines catches)."""
import twai_pikes as PK
import twai_plantask as PT


def _side(x, u):
    """Where u stands seen from x's facing: front, side, rear; None without a bearing."""
    a = PK._off(x, u)
    if a is None:
        return None
    return "front" if a < PK.PK1_FRONT_DEG else ("rear" if a > 180.0 - PK.PK1_FRONT_DEG else "side")


def melee(tac, st, uid, t):
    """The melee text when a part 1 hold_off unit is in contact with its target, else None."""
    if t.get("kind") != "hold_off" or t.get("part") != 1:
        return None
    by = st.get("by_id") or {}
    u, x = by.get(uid), by.get(t.get("target"))
    if u is None or x is None or not tac.alive(u) or not tac.alive(x) or not tac.contacts(u, [x]):
        return None
    s = _side(x, u)
    return "in melee with %s%s, the hold failed" % (x["id"], " (%s)" % s if s else "")


def holder(tac, t):
    """Who holds the unit; PK1 with its state for the task target when tac._pk1 has one."""
    hold = t.get("holder") or "-"
    if hold == "PT1":
        return "its plan group"
    if hold == "PK1":
        s = PK._state(tac, t.get("target")) or {}
        return "PK1 (state %s)" % s["st"] if s.get("st") else "PK1"
    return hold


def row(tac, st, uid, t, now):
    """One "PLAN TASKS" row of a task with a group."""
    text = PT._text(uid, t, True).split(" task ", 1)[1]
    head = "  %s: %s (%s) | %s%s" % (uid, text, t["src"], t["status"],
                                     " (now on %s)" % PT.current(t) if t["part"] == 2 else "")
    if t["status"] == PT.AH.STATUS:   # ADV45: a missile or rider task is a hint, the engine executes
        return "  %s: %s (%s) | %s" % (uid, text, t["src"], PT.AH.brief(tac, uid))
    m = melee(tac, st, uid, t)
    if m:
        return head + " | " + m
    if t["status"] == "done":
        return head + (" | ended (%s)" % t["why"] if t.get("why") else "")
    since = now - (t["t1"] if t["t1"] is not None else now)
    return head + " | held by %s, part %d since %d s" % (holder(tac, t), t["part"], since)
