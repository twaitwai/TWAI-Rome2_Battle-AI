"""twai_cmdroute.py - CMD8a (Plan_CMD8.md sections 3 and 4, owner delegated 24.11.): writers report to their leaders.

GN1, EL2, H2, H2b and PK1 keep their maths and become proposers. Before one of them takes an own unit it asks
yields(tac, uid, writer, now): the name of the leader that holds the unit (the writer leaves it), or None (as before).
CMD8a is a gate, not a decider: no claims, no hold timers, no priority compare. Holdings are read live from the
leaders' stores and end when the leaders end them, so a released unit is free at once.
WRITERS {writer: (own leader, asks the claim part)}. Any other writer (safety, exit, emergency, evade, direct): None.
Checks in this order, field battle only (twai_arbclaim.field):
  1. claim part (GN1, EL2): a live ARB1 claim (twai_arbclaim.claim_of) of class exit or emergency from another source
     (GE1, GE2, GE3, WF1, ...): "general" for the general's writer, else "unit safety".
  2. CMD5 book (twai_cmdhelp._live, so CMD5 ends count): a live loan of another writer "commander", an MC1 cover
     "cavalry"; a pending CMD5b re-route (tac._cmd5["reroute"], the twai_cmdassign._rr window) "commander".
  3. twai_cmdhelp._core: CMD4 group in screen, charge or fall, PU2 chase "cavalry"; BF1 binder or flanker "line 1";
     a CMD4e stand-off sortie or ride back of a missile rider (twai_cmdharass.held) "cavalry".
  4. CS1 live sweep: mode set, its tick fresh (SPD1 window of CMD8_FRESH_S) and the unit's last CS1 line a hunt, a
     ride ahead, a cover or a strike (a refusal key or none: free) "cavalry".
  5. missile leader, fresh snapshots: CMD7a tier 1 relieve, 2 soften or 6 duel (CMD7b) in board["missiles"]["units"],
     or a CMD7c stand-off shot of this tick (twai_cmdshoot.held), or a CMD7b skirmish slot in board["skirm"]["slots"]
     "missiles".
  6. leader books, never against the leader's own writers (they execute that book): the CMD6b line 1 book
     (twai_cmdlead.held) "line 1"; a member of the formation "elephants" while CMD9a commits a sector "elephants".
  7. VIL3 (twai_vilcmd.holds, village without walls): a unit in a VIL1 foot group with a live VIL1 claim "village"
     (not VIL1 riders, not the general, never against PT1).
Logs: "CMD8: GN1 yields A1.1 to general (GE2 claim, emergency)", "CMD8: EL2 yields A1.4 to cavalry (CS1 sweep)";
one line per writer and unit per CMD8_SAY_S; "CMD8 summary t=600: GN1 x4, EL2 x2, H2b x1" (logged yields since the
last summary) once CMD8_SUM_S passed after the first of them; one "CMD8 error" line per battle (then None).
Memory tac._cmd8. No import at load (lazy sys.modules lookups), no import of twai_tactics. Switch CMD8A_ON False:
yields returns None, no log, no tac._cmd8."""
import sys

CMD8A_ON = True            # owner 17.11.: new switches on
CMD8_SAY_S = 10            # guessed (as CMD5a's refusal gap): one yield line per writer and unit per this many s
CMD8_SUM_S = 60            # guessed: the summary line this long after the first yield it counts
CMD8_FRESH_S = 2           # the CS1 sweep state may be this old (SPD1 window of the last two steps)

WRITERS = {"GN1": ("general", True), "EL2": ("elephants", True), "H2": ("line 1", False), "H2b": ("line 1", False),
           "PK1": ("line 1", False), "GEN3": ("general", True),   # GEN3: the general's rear strike (twai_genrear)
           "PT1": ("plan", False), "SPG1": ("general", False),   # ARB5b: special tasks ask in the resolver (twai_arb5b)
           "Hunt": ("hammer", False)}   # CMD4f fix: the hammer's missile hunt (Tactician.hammer_groups)
CLAIMS = ("exit", "emergency")
CS1_KEYS = ("hunt", "ahead", "cover", "strike", "pack")   # twai_cavsweep _say keys of a rider the sweep drives
TIERS = {1: "CMD7 relieve", 2: "CMD7 soften", 6: "CMD7b duel"}
INF = float("inf")


from twai_unitq import mod_or_none as _mod


def _on(mod, flag):
    return mod is not None and bool(getattr(mod, flag, False))


def _mem(tac, now):
    m = tac.__dict__.get("_cmd8")
    if not isinstance(m, dict) or (m.get("tick") is not None and now < m["tick"]):   # new battle: time went back
        m = tac.__dict__["_cmd8"] = {"tick": None, "said": {}, "n": {}, "t0": None, "err": False}
    return m


def _err(tac, e):
    try:
        m = tac.__dict__.setdefault("_cmd8", {"tick": None, "said": {}, "n": {}, "t0": None, "err": False})
        if m.get("err"):
            return
        m["err"] = True
        tac.log("CMD8 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _say(tac, m, writer, uid, who, why, now):
    key = (writer, uid)
    if now - m["said"].get(key, -INF) < CMD8_SAY_S:
        return
    m["said"][key] = now
    m["n"][writer] = m["n"].get(writer, 0) + 1
    if m["t0"] is None:
        m["t0"] = now
    tac.log("CMD8: %s yields %s to %s (%s)" % (writer, uid, who, why))


def _summary(tac, m, now):
    if m["n"] and m["t0"] is not None and now - m["t0"] >= CMD8_SUM_S:
        tac.log("CMD8 summary t=%d: %s" % (now, ", ".join("%s x%d" % (w, m["n"][w]) for w in WRITERS if m["n"].get(w))))
        m["n"], m["t0"] = {}, None


# ---------------------------------------------------------------- holdings
def _claim(tac, uid, writer, now):
    c = _mod("twai_arbclaim").claim_of(tac, uid, now)
    if c and c.get("cls") in CLAIMS and c.get("src") != writer:
        return ("general" if WRITERS[writer][0] == "general" else "unit safety"), "%s claim, %s" % (c.get("src"),
                                                                                                    c.get("cls"))
    return None


def _loan(tac, uid, writer, now):
    H, m5 = _mod("twai_cmdhelp"), tac.__dict__.get("_cmd5")
    if not _on(H, "CMD5A_ON") or not isinstance(m5, dict):
        return None
    rec = H._live(tac, m5).get(uid)
    if rec is not None and rec[0] != writer:
        if rec[0] == "MC1":
            return "cavalry", "MC1 cover of %s" % rec[1]
        return "commander", "loan %s to %s" % (rec[0], rec[1] or "a side")
    r = (m5.get("reroute") or {}).get(uid) if _on(_mod("twai_cmdassign"), "CMD5B_ON") else None
    if r and r["since"] <= now <= r["until"]:
        return "commander", "CMD5b re-route to %s" % r.get("to")
    return None


def _core(tac, uid, writer, now):
    why = _mod("twai_cmdhelp")._core(tac, uid, writer, now)
    if why:
        return ("cavalry" if why.startswith(("CMD4", "PU2")) else "line 1"), why
    return None


def _cmd4e(tac, uid, now):
    HX = _mod("twai_cmdharass")   # CMD4e: a stand-off sortie or ride back of a missile rider
    why = HX.held(tac, uid, now) if _on(HX, "CMD4E_ON") else None
    return ("cavalry", why) if why else None


def _sweep(tac, uid, now):
    m = tac.__dict__.get("_cs1")
    if not _on(_mod("twai_cavsweep"), "CS1_ON") or not isinstance(m, dict) or m.get("mode") is None \
            or m.get("tick") is None or not 0 <= now - m["tick"] <= _mod("twai_gamespeed").window(tac, CMD8_FRESH_S, now):
        return None
    key = (m.get("u") or {}).get(uid)
    for p in (m.get("parts") or {}).values():   # GT-ATT-1812b: a late part's own pack
        if not (isinstance(key, tuple) and key) and p.get("mode") is not None:
            key = (p.get("u") or {}).get(uid)
    return ("cavalry", "CS1 sweep") if isinstance(key, tuple) and key and key[0] in CS1_KEYS else None


def _missiles(tac, uid, now):
    st = {"tick": now}
    C7 = _mod("twai_cmdmiss")
    s = C7._snap(tac, st) if _on(C7, "CMD7A_ON") else None
    rec = ((s[1]["missiles"].get("units") or {}).get(uid)) if s else None
    if rec and rec.get("tier") in TIERS:
        return "missiles", "%s on %s" % (TIERS[rec["tier"]], rec.get("target"))
    C7C = _mod("twai_cmdshoot")   # CMD7c: a stand-off shot of this tick
    why = C7C.held(tac, uid, now) if _on(C7C, "CMD7C_ON") else None
    if why:
        return "missiles", why
    C7B = _mod("twai_cmdskirm")
    s = C7B._snap(tac, st) if _on(C7B, "CMD7B_ON") else None
    slots = (s[1]["skirm"].get("slots") or {}) if s else {}
    return ("missiles", "CMD7b skirmish line %s" % slots[uid]) if uid in slots else None


def _books(tac, uid, writer, now):
    lead = WRITERS[writer][0]
    LD = _mod("twai_cmdlead")
    if lead != "line 1" and LD is not None and LD.held(tac, uid):
        return "line 1", "CMD6b book on %s" % (tac.__dict__["_cmd6b"]["book"][uid].get("target"))
    C9 = _mod("twai_cmdeleph")
    s = C9._snap(tac, {"tick": now}) if lead != "elephants" and _on(C9, "CMD9A_ON") else None
    if s and s[1].get("sector") and uid in (s[1].get("members") or ()):
        return "elephants", "CMD9a commit %s" % s[1]["sector"]
    return None


def _village(tac, uid, writer, now):
    VC = _mod("twai_vilcmd")   # VIL3: a VIL1 foot group (gap holder, missiles, reserve, gap attack) holds its unit
    why = VC.holds(tac, uid, writer, now) if _on(VC, "VIL3_ON") else None
    return ("village", why) if why else None


def holder(tac, uid, writer, now):
    """(leader, why) of the first live holding of uid against writer (module text order), or None. May raise."""
    if WRITERS[writer][1]:
        got = _claim(tac, uid, writer, now)
        if got:
            return got
    return (_loan(tac, uid, writer, now) or _core(tac, uid, writer, now) or _cmd4e(tac, uid, now)
            or _sweep(tac, uid, now) or _missiles(tac, uid, now) or _books(tac, uid, writer, now)
            or _village(tac, uid, writer, now))


def yields(tac, uid, writer, now):
    """Hook (GN1 _start/_keep, EL2 helpers, H2/H2b arb_ok, PK1 _arb_ok, Hunt: twai_cmdbait.hunt_yields): the name of the leader that holds uid when
    writer must leave it, else None. Off, siege, an unlisted writer or an error: None. Never raises."""
    if not CMD8A_ON or writer not in WRITERS or uid is None:
        return None
    try:
        if not _mod("twai_arbclaim").field(tac):
            return None
        now = now if now is not None else 0
        m = _mem(tac, now)
        m["tick"] = now
        _summary(tac, m, now)
        got = holder(tac, uid, writer, now)
        if not got:
            return None
        _say(tac, m, writer, uid, got[0], got[1], now)
        return got[0]
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None
