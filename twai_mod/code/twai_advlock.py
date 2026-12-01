"""twai_advlock.py - ADV2 (01.12.): Claude's plan locks become hints (owner rule 01.12.: "Claude advises, TWAI must be
smart enough for everything").

Audit (session 20261201_000321): ARB1 logged 51 "PT1 -> X refused" lines. 34 came from the opposite pairs of line units
(PT1 lock-only entries, owner wish of 18.11.), 2 from tasks that PT1 had already refused at intake. The engine jobs H2,
F5, AM1, F3, PR2 and the safety writers could not take those units even when their own rules needed them.

What ADV2 changes: twai_plantask.locked no longer returns
  a) a "refused" entry (every battle kind: in a siege freed never ends it): a task refused at intake never locks its
     unit, and H2 does not keep its target (keeps_target);
  b) an "opposite" entry (field battles only, as every PT1 release): the pairing stays a preference only
     (twai_startplan.pair_bonus in update_assign, SP.line_order, keeps_target for H2 side changes), so the engine
     still prefers Claude's pair but may reassign the unit.
Unchanged: explicit tasks ("Plan: <uid>" groups) and the escort lock. The lock entries keep their life cycle (freed,
release log, briefing "released"); only the lock answer changes. The briefing row of a hint says so.
Hooks: twai_plantask.locked and keeps_target, twai_plancheck.brief_lines. Switch ADV2_ON (off = the 18.11. locks).
Log: "ADV2: A1.6 opposite E1.6 is a hint, not a lock" once per unit, kind and target. Never raises."""
import sys

ADV2_ON = True
HINTS = ("opposite", "refused")   # PT1 lock-only kinds that only advise (escort stays a lock)
BRIEF = "hint, not a lock (the engine prefers it but may reassign the unit)"


def _PT():
    return sys.modules.get("twai_plantask") or __import__("twai_plantask")


def hint(tac, t):
    """True when the PT1 entry t only advises: ADV2 on, a lock-only refused entry (every battle kind) or an opposite
    entry (field battles only, as every PT1 release)."""
    try:
        return bool(ADV2_ON and t and not t.get("group") and t.get("kind") in HINTS
                    and (t.get("kind") == "refused" or _PT().field(tac)))
    except Exception:   # noqa: BLE001
        return False


def unlocked(tac, uid, t):
    """twai_plantask.locked hook (after freed, so the lock clocks run as before): True skips the lock, logs once."""
    if not hint(tac, t):
        return False
    GO = sys.modules.get("twai_grouporder")
    if GO is not None and GO.must_unit(tac, uid):   # ADV7c: a must order of Claude keeps the old lock
        return False
    try:
        said = tac.__dict__.setdefault("_adv2", set())
        key = (uid, t.get("kind"), t.get("target"))
        if key not in said:
            said.add(key)
            tac.log("ADV2: %s %s %s is a hint, not a lock" % (uid, t.get("kind"), t.get("target") or ""))
    except Exception:   # noqa: BLE001
        pass
    return True


def keeps(tac, t):
    """twai_plantask.keeps_target hook: False for a refused entry (H2 need not keep a target the engine refused)."""
    return not (hint(tac, t) and t.get("kind") == "refused")
