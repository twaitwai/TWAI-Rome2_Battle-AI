"""twai_bracefirst.py - ARB7d (rebuild package 16, owner 04.12.2026: live): brace before re-slot. Switch ARB7D_MODE.

ARCHITECTURE_TARGET 2.4 example 4: a braced unit keeps one order until impact; F proposals for it wait, the F
planners read `braced` from the world view and plan no re-slot. One precondition for the F re-slotters:
  not_braced(tac, uid, st)   True unless the unit is braced this tick (live only).
  exempt(tac, st, u, today, site)   the shared exemption at the planner call sites: today's private rule of the
                             site, or (live) braced. Sites: PR1 contact pairs (twai_pairfront._front_keep, PR1b),
                             DD1 holding line and delay candidates (twai_detail._cands, DD1b), SPG1 spears on his
                             general (twai_spearsongen._free, SPG1b).
  front(tac, st, u, foot)    PR1 site: a braced plain spear keeps its braced foe when it is foot (PR1 pairs foot);
                             it takes no foe from a block member (PR1b's `took` set stays the block's).
Braced (TARGET 2.3.4 brace row):
  a. a pike or hoplite braced by WS1b (twai_brace.braced: a non-routing enemy closing within WS1B_M 60 m in its front
     arc, until melee, the foe 75 m away or stalled 10 s);
  b. a plain spear in an SW1 wait (twai_spearwait record "wait": it takes the charge standing) whose foe stands within
     WS1B_M in its front arc (twai_brace.in_front). The SW1 wait itself ends at the impact or when the foe rides off.
Today's private rules stay as they are (PR1b: every block member, DD1b: every pike and hoplite, SPG1b: every pike):
the owner bugs of 02.12. (KNOWN_FIXES WS1b/DD1b/PR1b/SPG1b) also happened outside a brace, so the precondition
widens them by the braced units and never narrows them (owner question in Nachtrag_ARB7d).
Not a call site: WS1 slot, PA1 detour and BA2 retarget act in the executor; the WS1b freeze (twai_brace.freeze, LAD1
row WS1b) stays their decider for braced pikes and hoplites, the SW1 halt group for braced spears.
Owner G stays: TP1 reads twai_ladrules.tp1_braced (WS1b), never this module; a faster rider from behind within 20 m
still turns a braced unit.
Modes: "off" = exactly today (no call to twai_brace or twai_spearwait); "shadow" = log only ("ARB7d shadow: ...
would wait"), the sites keep today's rule; "live". Field battles only (st["pa1_field"]). Never raises: one
"ARB7d error" line per battle, then today's rule. Memory tac._arb7d. Logs "ARB7d: A1.5 braced against E1.3 (42 m):
SPG1 waits, no re-slot until impact".
"""
import math
import sys

ARB7D_MODE = "live"       # owner 04.12.2026 (everything ON and live); "off" = today; "shadow" = log only
MODES = ("off", "shadow", "live")
SITES = ("PR1", "DD1", "SPG1")
WHAT = {"PR1": "PR1 keeps its front foe", "DD1": "DD1 hold waits", "SPG1": "SPG1 waits"}


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _d(a, b):
    return math.hypot(float(a["x"]) - float(b["x"]), float(a["z"]) - float(b["z"]))


def mode():
    return ARB7D_MODE if ARB7D_MODE in MODES else "off"


def on(st):
    """ARB7d runs this tick: mode not "off" and a field battle."""
    return mode() != "off" and bool(st and st.get("pa1_field"))


def _mem(tac, now):
    m = tac.__dict__.get("_arb7d")
    if m is None or (now is not None and m.get("t") is not None and now < m["t"]):
        m = tac.__dict__["_arb7d"] = {"t": now, "said": {}, "err": False, "n": 0}
    m["t"] = now
    return m


def _err(tac, where, e):
    try:
        m = tac.__dict__.setdefault("_arb7d", {"t": None, "said": {}, "err": False, "n": 0})
        if not m.get("err"):
            m["err"] = True
            tac.log("ARB7d error: %s: %s: %s" % (where, type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _block(tac, u):
    """A pike (PKW1) or a hoplite (PHX1): a unit WS1b may brace."""
    return _mod("twai_pairfront")._phalanx(tac, u)


def braced_foe(tac, st, u):
    """The foe id a unit is braced against this tick (WS1b pike or hoplite, SW1 plain spear), else None."""
    if not st or not u:
        return None
    BRC = _mod("twai_brace")
    if _block(tac, u):
        return BRC.braced(tac, st, u["id"])
    SW = _mod("twai_spearwait")
    rec = ((tac.__dict__.get("_sw1") or {}).get("rec") or {}).get(u["id"])
    if not SW.SW1_ON or not rec or rec.get("state") != "wait" or not SW.plain(tac, u):
        return None
    e = (st.get("by_id") or {}).get(rec.get("eid"))
    if not e or e.get("routing") or (e.get("men") or 0) <= 0 or _d(u, e) > BRC.WS1B_M:
        return None
    return e["id"] if BRC.in_front(tac, u, e) else None


def front(tac, st, u, foot):
    """PR1 site: the braced foe of a braced plain spear when it is enemy foot (PR1 pairs foot only), else None."""
    try:
        foe = braced_foe(tac, st, u) if mode() == "live" and on(st) else None
        return foe if foe is not None and foe in {e["id"] for e in foot or ()} else None
    except Exception as e:  # noqa: BLE001
        _err(tac, "front", e)
        return None


def not_braced(tac, uid, st):
    """The shared precondition of the F re-slotters: True unless ARB7d is live and the unit is braced this tick."""
    if mode() != "live" or not on(st):
        return True
    try:
        u = (st.get("by_id") or {}).get(uid)
        return braced_foe(tac, st, u) is None if u else True
    except Exception as e:  # noqa: BLE001
        _err(tac, "not_braced", e)
        return True


def exempt(tac, st, u, today, site):
    """The exemption at a planner call site: today's private rule, or (live) the unit is braced. Off: today exactly."""
    if today or not on(st):
        return today
    try:
        foe = braced_foe(tac, st, u)
        if foe is None:
            return today
        live = mode() == "live"
        m = _mem(tac, st.get("tick"))
        key = (u["id"], site)
        if m["said"].get(key) != foe:
            m["said"][key] = foe
            e = (st.get("by_id") or {}).get(foe)
            dist = (" (%.0f m)" % _d(u, e)) if e else ""
            if live:
                tac.log("ARB7d: %s braced against %s%s: %s, no re-slot until impact" % (u["id"], foe, dist, WHAT[site]))
            else:
                tac.log("ARB7d shadow: %s braced against %s%s: %s would wait" % (u["id"], foe, dist, site))
        if live:
            m["n"] += 1
        return True if live else today
    except Exception as e:  # noqa: BLE001
        _err(tac, "exempt " + str(site), e)
        return today
