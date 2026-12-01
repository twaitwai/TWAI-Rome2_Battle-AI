"""twai_slingele.py - SLE1 (owner 01.12.): slingers prefer enemy elephants.

Owner: "slingers are really effective against elephants; elephants should be a priority target for slingers".
A sling unit (tac.db.get(type)["missile"]["type"] == "sling", never unit keys) with ammunition left treats a FREE
enemy elephant (role "elephant", twai_elephant.is_elephant; free = no own alive unit within SLE1_FREE_M) within its
sling range as a priority target:
  A. sling_m (twai_startplan.missile_focus_m, next to EL6's ES.fire_m): SLE1_ELE_M metres off the distance in all
     three missile picks (engage engine pick, the pre-engage pref, CMD7a's tier key).
  B. pool (missile_groups engage): a free elephant within sling range joins the engage pool (else only enemies in
     melee with line 1).
  C. prefer (missile_groups engage, right after MS3's keep): the nearest free elephant within sling range replaces
     the target, so MS3's 10 s keep does not hold the old one. Not when CMD7a chose tier 1 (relieve) this tick and
     not when the pick is None (CMD7a walk or threat path). PIKE1 and CMD7a's friendly fire guard run after it.
Elephants in melee with own units get nothing (owner question open: shoot them at all?).
Log: "SLE1: <unit> slings at elephant <E>" once per change of target. Switch SLE1_ON (False: exactly as before).
State: tac._sle = {"tick", "own": [(x, z)], "said": {uid: eid}}.
"""
import math

SLE1_ON = True        # owner 17.11.: new switches on; False = missile picks exactly as before
SLE1_ELE_M = 120.0    # guessed (brief): metres off the distance of a free enemy elephant for a sling unit
SLE1_FREE_M = 35.0    # guessed: an own unit this close to the elephant = in melee (CONTACT 25 m x 1.4, as missile_groups)


def _p(u):
    return float(u["x"]), float(u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _mem(tac):
    m = tac.__dict__.get("_sle")
    if not isinstance(m, dict):
        m = tac.__dict__["_sle"] = {"tick": None, "own": [], "said": {}}
    return m


def _log(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa
        pass


def prime(tac, st):
    """Hook (top of missile_groups): own alive unit positions of this tick for the free test. Never raises."""
    if not SLE1_ON:
        return
    try:
        m = _mem(tac)
        m["tick"] = st.get("tick")
        m["own"] = [_p(u) for u in tac.own(st)]
    except Exception as ex:  # noqa: BLE001
        _log(tac, "SLE1 error: %s: %s" % (type(ex).__name__, ex))


def is_sling(tac, u):
    d = tac.db.get(u["type"]) or {}
    return (d.get("missile") or {}).get("type") == "sling" and not (u.get("ammo") is not None and u["ammo"] <= 0)


def sling_range(tac, u, rng=None):
    if rng:
        return float(rng)
    d = tac.db.get(u["type"]) or {}
    return float((d.get("missile") or {}).get("range") or u.get("range") or 120)


def _free(tac, e):
    """True when no own unit stands within SLE1_FREE_M of elephant e (False without the cache of prime: all three
    picks run inside missile_groups, right after prime)."""
    m = tac.__dict__.get("_sle")
    if not isinstance(m, dict) or m.get("tick") is None:
        return False
    pe = _p(e)
    return not any(_d(pe, a) < SLE1_FREE_M for a in m["own"])


def _target(tac, u, e, rng):
    """e is a free, visible, not routing enemy elephant within sling range of u."""
    import twai_elephant as EL
    return (e.get("side") != u.get("side") and not e.get("routing") and e.get("visible") is not False
            and e.get("men", 1) > 0 and EL.is_elephant(tac, e) and _d(_p(u), _p(e)) <= rng and _free(tac, e))


def sling_m(tac, u, e, foes=None):
    """A. Metres off the missile distance of enemy e for own unit u (0.0 when the rule does not apply). Never raises."""
    if not SLE1_ON:
        return 0.0
    try:
        if is_sling(tac, u) and _target(tac, u, e, sling_range(tac, u)):
            return SLE1_ELE_M
    except Exception as ex:  # noqa: BLE001
        _log(tac, "SLE1 error: %s: %s" % (type(ex).__name__, ex))
    return 0.0


def pool(tac, st, u, pool_, foes, rng):
    """B. The engage pool plus free enemy elephants within sling range (sling units only). Never raises."""
    if not SLE1_ON:
        return pool_
    try:
        if not pool_ or not is_sling(tac, u):
            return pool_
        r = sling_range(tac, u, rng)
        ids = {e["id"] for e in pool_}
        extra = [e for e in foes if e["id"] not in ids and _target(tac, u, e, r)]
        return list(pool_) + extra if extra else pool_
    except Exception as ex:  # noqa: BLE001
        _log(tac, "SLE1 error: %s: %s" % (type(ex).__name__, ex))
        return pool_


def _relieve(tac, st, u):
    """CMD7a chose tier 1 (relieve a weak line 1 sector) for u this tick."""
    c7 = (tac.__dict__.get("_cmd1") or {}).get("cmd7")
    if not isinstance(c7, dict):
        return False
    pt = (c7.get("pt") or {}).get(u["id"])
    rec = (c7.get("units") or {}).get(u["id"]) or {}
    return bool(pt) and pt[0] == st.get("tick") and rec.get("tier") == 1


def prefer(tac, st, u, t, foes, rng):
    """C. After MS3: the nearest free elephant within sling range instead of t (not over relieve, not for None)."""
    if not SLE1_ON or t is None:
        return t
    try:
        m = _mem(tac)
        if not is_sling(tac, u) or _relieve(tac, st, u):
            m["said"].pop(u["id"], None)
            return t
        r = sling_range(tac, u, rng)
        els = [e for e in foes if _target(tac, u, e, r)]
        if not els:
            m["said"].pop(u["id"], None)
            return t
        if t in els or any(t["id"] == e["id"] for e in els):
            n = t
        else:
            n = min(els, key=lambda e: (_d(_p(u), _p(e)), e["id"]))
        if m["said"].get(u["id"]) != n["id"]:
            m["said"][u["id"]] = n["id"]
            _log(tac, "SLE1: %s slings at elephant %s" % (u["id"], n["id"]))
        return n
    except Exception as ex:  # noqa: BLE001
        _log(tac, "SLE1 error: %s: %s" % (type(ex).__name__, ex))
        return t
