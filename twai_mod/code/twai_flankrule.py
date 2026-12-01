"""twai_flankrule.py - FL1 (owner rule R-FL1, owner 22.11.): no walk round and no flank or rear attack on a free enemy.

Owner: no unit walks round an enemy or makes a flank or rear attack while that enemy is not bound in melee with an own
unit. Against a free enemy: frontal or wait. Phalanx units (pikes and hoplites) never walk round at all. Cavalry
against free foot that is not spear, pike or hoplite: frontal charge allowed. Cavalry against a free spear, pike or
hoplite: wait (halt facing it, never frontal). Routing targets and the "Guard general" group stay as they are.
Session 20261122_194728: H2 side walk then FR1 walk round (GL187/189 A1.6, GL1388, GL1969), EL2 helper "from the
flank" (GL376), FR1 flank walk (GL382).

FL1a (switch FL1_ON): executor gate in twai_exec.Executor.attack_order (gate, route). Result None = old code, "frontal"
= no FR1 walk round, no attack_from run-up, no PA1 side approach (the PA1 path round unit blocks stays), no SP2 ride
round; a halt order = the rider waits facing the free spears. Field battles only (st["pa1_field"]), sieges unchanged.
FL1b (switch FL1B_ON): the producers ask may_round before they create a side walk or an angle (twai_front2, twai_gangup,
Tactician.flank_order via hammer_free), phalanx units are no EL2 or SU1 helpers (no_round), PHX1 block members count
each other in the H2 suicide check (block).
bound: the enemy is not routing and an own non-routing unit other than the mover is within FL1_BOUND_M of it (as
Tactician.contacts and SP2 engaged; a unit of the mover's own group only within SP1_CONTACT_M), or PK2 pins it
(st["pk1_pinned"], twai_pikepin) by a unit that is neither the mover nor one of its mates.
Executor side: st["fl1_phal"] (own pike and hoplite ids) is written by publish (twai_front2.apply, field tick).
FL1c (switch FL1C_ON): elephants and chariots (role elephant / chariot, also kind "cav") attack any free target frontally
(spears, hoplites, swordsmen, cavalry, missiles) except pikes: against a free pike unit they wait facing it, like riders
before free spears. They never walk round a free enemy. Bound targets unchanged. Ids: st["fl1_big"], st["fl1_pike"].
Log lines "FL1: ..." are flushed by publish through tac.log. This module imports neither twai_exec nor twai_tactics at
load time. Never raises."""
import math

FL1_ON = True             # FL1a (owner R-FL1 22.11., new switches on): executor gate, no walk round a free enemy
FL1B_ON = True            # FL1b: the producers (H2 sides, F3 angles, hammer arc, EL2 / SU1 helpers) follow R-FL1
FL1C_ON = True            # FL1c (owner 22.11.): elephants and chariots attack any free target frontally except pikes
FL1_BOUND_M = 35.0        # an own unit this close binds the enemy (Tactician.contacts CONTACT x 1.4, SP2_MELEE_M)
FL1_MATE_M = 25.0         # a unit of the mover's own group binds only this close (SP1_CONTACT_M: in contact)
FL1_CONTACT_M = 25.0      # a rider this close to a free spear target is in melee: it fights (frontal), no halt
FL1_SAY_S = 10            # the same unit logs at most every this many seconds
FL1_LINES_MAX = 200       # pending log lines kept at most
GUARD = "Guard general"

_LINES = []


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _alt_ok(a, b):
    if a.get("alt") is None or b.get("alt") is None:
        return True
    return abs(a["alt"] - b["alt"]) <= 5.0   # as twai_noretreat.NR_ALT_M: wall against street is no melee


def _id(x):
    return x.get("id") if isinstance(x, dict) else x


# ---------------------------------------------------------------- the two questions

def bound(st, e, mover, mates=()):
    """True when the enemy e is bound: not routing, and in melee with an own non-routing unit other than mover (a mate
    only in contact), or pinned by PK2 by a unit that is neither mover nor a mate."""
    try:
        if e is None or e.get("routing") or e.get("men", 1) <= 0:
            return False
        mid, mates = _id(mover), set(_id(x) for x in (mates or ()))
        try:
            import twai_pikepin as PP
            pin = (st.get("pk1_pinned") or {}).get(e["id"]) if PP.PK2_ON else None
        except Exception:  # noqa
            pin = None
        if pin is not None and pin != mid and pin not in mates:
            return True
        side = (st.get("by_id") or {}).get(mid, {}).get("side") or "A"
        for a in st.get("units") or ():
            if a.get("side") != side or a["id"] == mid or a.get("kind") == "ship" or a.get("men", 0) <= 0 \
                    or a.get("routing"):
                continue
            if _d(a, e) < (FL1_MATE_M if a["id"] in mates else FL1_BOUND_M) and _alt_ok(a, e):
                return True
        return False
    except Exception:  # noqa
        return False


def phalanx(tac, u):
    """True for an own pike (twai_pikes.pike) or hoplite (twai_pikewall.is_hoplite) unit. Guarded: False on errors."""
    try:
        import twai_pikes as PK
        if PK.pike(tac.db, u.get("type")):
            return True
        import twai_pikewall as PKW
        return bool(PKW.is_hoplite(tac, u))
    except Exception:  # noqa
        return False


def big(tac, u):
    """FL1c: own elephant or chariot unit (role helper, also when the kind is cav). False on errors."""
    try:
        return tac.db.role_of(u) in ("elephant", "chariot")
    except Exception:  # noqa
        return False


def pikes(tac, e):
    """FL1c: a pike unit (twai_pikes.pike). False on errors."""
    try:
        import twai_pikes as PK
        return bool(PK.pike(tac.db, e.get("type")))
    except Exception:  # noqa
        return False


def may_round(tac, st, e, u, mates=()):
    """FL1b producers: u may walk round e or take a flank or rear angle on it (switch off: always)."""
    if not FL1B_ON:
        return True
    try:
        return bound(st, e, u, mates) and not phalanx(tac, u)
    except Exception:  # noqa
        return True


def no_round(tac, u):
    """FL1b helper pools (EL2, SU1): a phalanx unit is no flank or rear helper."""
    return FL1B_ON and phalanx(tac, u)


def block(tac, st):
    """FL1b: PHX1 block member ids (twai_pikewall.block_ids), empty with the switch off or on errors."""
    if not FL1B_ON:
        return set()
    try:
        import twai_pikewall as PKW
        return set(PKW.block_ids(tac, st))
    except Exception:  # noqa
        return set()


# ---------------------------------------------------------------- tactician side: publish and log

def _say(ex, uid, now, text):
    m = ex.__dict__.setdefault("_fl1", {})
    last = m.get(uid)
    if last is not None and 0 <= now - last < FL1_SAY_S:
        return
    m[uid] = now
    if len(_LINES) < FL1_LINES_MAX:
        _LINES.append(text)


def flush(log):
    lines = list(_LINES)
    del _LINES[:]
    if log is not None:
        for s in lines:
            log(s)
    return lines


def publish(tac, st):
    """Field tick (twai_front2.apply): st["fl1_phal"] for the executor, pending FL1 lines to tac.log. Never raises."""
    try:
        if FL1_ON:
            st["fl1_phal"] = set(u["id"] for u in tac.own(st) if phalanx(tac, u))
            if FL1C_ON:
                st["fl1_big"] = set(u["id"] for u in tac.own(st) if big(tac, u))
                st["fl1_pike"] = set(e["id"] for e in tac.foes(st) if pikes(tac, e))
        flush(getattr(tac, "log", None))
    except Exception:  # noqa
        pass


# ---------------------------------------------------------------- executor side (FL1a)

def _spear(t, st):
    try:
        import twai_spearguard as SPG
        return bool(SPG.spear(t, st)) or t.get("id") in ((st or {}).get("fr1_blocks") or {})
    except Exception:  # noqa
        return bool(t.get("spear"))


def _throws(u, g):
    try:
        import twai_cavspear as CSP
        return bool(CSP._throws(u, g))
    except Exception:  # noqa
        return False


def _bearing(a, b):
    return math.degrees(math.atan2(b["x"] - a["x"], b["z"] - a["z"])) % 360.0


def gate(ex, u, m, t, foes, st, g):
    """Executor.attack_order: None (old code), "frontal" (no walk round, no flank run-up) or a halt facing the target."""
    if not FL1_ON:
        return None
    try:
        g = g or {}
        if t is None or not (st or {}).get("pa1_field") or (st or {}).get("phase") == "deploy" or t.get("routing"):
            return None
        if str(g.get("name") or "").startswith(GUARD) or u.get("kind") == "ship":
            return None
        kind = u.get("kind")
        if kind == "ranged" and not g.get("melee"):
            return None   # missile foot shoots
        if kind == "cav" and g.get("keep_range_m") and not g.get("melee"):
            return None   # missile cavalry in fire mode shoots from range
        mates = set(g.get("units") or ()) - {u["id"]}
        phal = u["id"] in ((st or {}).get("fl1_phal") or ())
        if not phal and bound(st, t, u["id"], mates):
            return None
        w = __import__("twai_pikeback").fl1_wait(ex, u, t, st, g, phal)   # PK4: waits facing free pikes
        if w is not None:
            return w
        uid, now = u["id"], (st or {}).get("tick") or 0
        if FL1C_ON and uid in ((st or {}).get("fl1_big") or ()):
            if t["id"] in ((st or {}).get("fl1_pike") or ()) and _d(u, t) >= FL1_CONTACT_M:
                ex.status[uid] = "FL1: waits facing %s (free pikes)" % t["id"]
                _say(ex, uid, now, "FL1: E-unit %s waits facing %s (free pikes)" % (uid, t["id"]))
                return ("halt", u["x"], u["z"], _bearing(u, t))
            if g.get("attack_from"):
                _say(ex, uid, now, "FL1: %s frontal on %s (E-unit, not bound)" % (uid, t["id"]))
            if kind == "cav":   # a chariot: SP1 / SP2 guards are for riders, so the attack goes out straight from here
                ex.status[uid] = "attacks %s" % t["id"]
                return ("attack", t["id"], ex.attack_mode(u, g))
            return "frontal"
        if kind == "cav" and _spear(t, st) and _d(u, t) >= FL1_CONTACT_M and not _throws(u, g):
            ex.status[uid] = "FL1: waits facing %s (free spears, no frontal charge)" % t["id"]
            _say(ex, uid, now, "FL1: %s waits facing %s (free spears)" % (uid, t["id"]))
            return ("halt", u["x"], u["z"], _bearing(u, t))
        if g.get("attack_from"):
            _say(ex, uid, now, "FL1: %s frontal on %s (%s)" % (uid, t["id"], "phalanx" if phal else "not bound"))
        return "frontal"
    except Exception:  # noqa
        return None


def route(ex, u, m, t, foes, st):
    """Executor path for a frontal attack: only the PA1 path round unit blocks (no side approach), else the old one."""
    try:
        import twai_patharound as PA
        if not PA.active(st):
            return ex.path_detour(u, t, foes, m, st)
        g = (m or {}).get("group") or {}
        if u.get("kind") == "ranged" and not g.get("melee"):
            return None
        if u.get("kind") == "cav" and g.get("keep_range_m") and not g.get("melee"):
            return None
        r = PA.route(ex, u, m, (t["x"], t["z"]), t["id"], st, foes)
        return PA._mem(ex)["u"][u["id"]]["hold"] if r == "hold" else r
    except Exception:  # noqa
        return None


# ---------------------------------------------------------------- tactician side: hammer (FL1b)

def hammer_free(tac, st, u, target, easy, own, line1, forced=None):
    """Tactician.flank_order: the target is not bound. Easy prey or a forced target: attack straight (no arc), the
    executor gate decides frontal or wait. Else wait with the own spears (the old "all targets guarded" order) and the
    next tick picks again among bound and soft targets."""
    uid = u["id"]
    if easy or forced:
        tac.notes[uid] = "Hammer: attack %s straight (FL1: not bound, no arc)" % target["id"]
        return {"name": "Hammer %s" % uid, "units": [uid], "task": "attack", "target": target["id"],
                "run": True, "on_target_lost": "nearest"}
    import twai_tactics as T
    tac.assign.pop(uid, None)
    spears = [a for a in own if T.is_spear(tac.db.get(a["type"]), tac.db.role_of(a))] or line1 or own
    h = min(spears, key=lambda a: _d(a, u)) if spears else None
    back = T.add(T.pos(h), tac.axes()[0], -40) if h else T.pos(u)
    tac.notes[uid] = "Hammer: %s not bound (FL1), waits at %s" % (target["id"], h["id"] if h else "?")
    _say(tac, uid, st.get("tick") or 0, "FL1: hammer %s waits at %s (%s not bound, no arc round it)" % (
        uid, h["id"] if h else "?", target["id"]))
    return {"name": "Hammer %s" % uid, "units": [uid], "task": "move", "to": list(back),
            "shape": "free", "positions": [{"unit": uid, "x": back[0], "z": back[1]}], "run": True,
            "engage_within_m": 40}
