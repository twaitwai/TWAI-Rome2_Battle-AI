"""twai_tripwire: log-only tripwires of the SYSMAP P2b cleanup (standard library only).

A check that the map calls "covered" (the unit it tests can never be a routing unit here, because the tactician's own()
/ foes() lists or an earlier test already dropped it) stays in the code. Next to it a tripwire watches the same read:
if the check ever sees a routing unit, the check is not covered after all, and the owner sees one log line
"P2b tripwire <id>: <module.function> skipped routing <uid>" (first hit per id and battle). A later removal of the
check is only allowed when a game test shows zero such lines.

Nothing here changes an order, a flag or a return value: rt() returns exactly what unit.get("routing") returned,
rt_item() what unit["routing"] returned (same KeyError), tripwire(), note() and check() never raise. Switch P2B_TRIP_ON = False turns the logging off (the reads stay plain).
Env TWAI_TRIP_FILE (tests only): every first hit is also appended to that file, so a test run can be checked."""
import os

P2B_TRIP_ON = True

HITS = {}        # id -> number of hits in this process
_SEEN = set()    # ids already logged in this battle
_BOUND = [None]  # the tactician of the running battle (set by bind), for sites that have no tac in reach


def bind(tac):
    """Tactician.step hook: remember the tactician; a new tactician is a new battle (every id may log once more)."""
    try:
        if _BOUND[0] is not tac:
            _BOUND[0] = tac
            _SEEN.clear()
    except Exception:  # noqa
        pass


def tripwire(tac, tag, where, uid):
    """Count a hit of tripwire tag; log the first one per battle as a general-log line. Never raises."""
    try:
        if not P2B_TRIP_ON:
            return
        HITS[tag] = HITS.get(tag, 0) + 1
        if tag in _SEEN:
            return
        _SEEN.add(tag)
        text = "P2b tripwire %s: %s skipped routing %s" % (tag, where, uid)
        path = os.environ.get("TWAI_TRIP_FILE")
        if path:
            with open(path, "a", encoding="utf-8") as f:
                f.write(text + "\n")
        t = tac if tac is not None else _BOUND[0]
        if t is not None:
            t.log(text)
    except Exception:  # noqa
        pass


def rt(u, tag, where, *default):
    """u.get("routing", *default), plus a tripwire when the value is true (the check would skip this unit)."""
    r = u.get("routing", *default)
    if r:
        tripwire(None, tag, where, u.get("id"))
    return r


def rt_item(u, tag, where):
    """u["routing"] (a missing key raises as before), plus a tripwire when the value is true."""
    r = u["routing"]
    if r:
        tripwire(None, tag, where, u.get("id"))
    return r


def note(tag, text, tac=None):
    """Free-text tripwire of the T02 to T06 tables: first hit per tag and battle is logged as "P2b tripwire <tag>: <text>"."""
    try:
        if not P2B_TRIP_ON:
            return
        HITS[tag] = HITS.get(tag, 0) + 1
        if tag in _SEEN:
            return
        _SEEN.add(tag)
        line = "P2b tripwire %s: %s" % (tag, text)
        path = os.environ.get("TWAI_TRIP_FILE")
        if path:
            with open(path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        t = tac if tac is not None else _BOUND[0]
        if t is not None:
            t.log(line)
    except Exception:  # noqa
        pass


def check(tag, text, fn, tac=None):
    """note(tag, text) when fn() is true (fn must be a pure read; an error counts as false)."""
    try:
        if P2B_TRIP_ON and fn():
            note(tag, text, tac)
    except Exception:  # noqa
        pass
