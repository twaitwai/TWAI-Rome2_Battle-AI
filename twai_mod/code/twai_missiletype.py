"""twai_missiletype.py - MTY1: missile foot picks targets by its missile type (owner 07.12., DeI).

Owner: "Adjust the missile target preferences a little; the general stays number 1."
  - javelins (missile type "javelin"): heavy or armoured foot (armour_ref >= MTY1_ARMOUR_REF), shock and melee cavalry;
  - slings ("sling"): missile and skirmisher foot (missile_inf, javelin_inf), pike and phalanx units (role pike_inf or
    twai_elephant.is_pike), armoured troops (same constant);
  - bows ("arrow"): light foot (armour_ref < 30, not cavalry), missile and skirmisher foot; plus MTY1_BOW_OPEN_M on any
    target without a shield (shield_block under twai_shieldside.MSH1_BLOCK_MIN). A shield that faces the shooter is
    MSH1's job (twai_shieldside.pick_pen), not repeated here.
One preferred class gives MTY1_PREF_M once (never a sum over classes). Only foot shooters (role missile_inf or
javelin_inf); missile riders keep their hammer pick and MTP1. His general gets no type_m: twai_missiletarget.general_m
gives him MTP1_GEN_M + MTY1_PREF_M + MTY1_BOW_OPEN_M instead, so he keeps his lead (rule 1).
Hook: twai_startplan.missile_focus_m (all foot missile picks). The pre-engage pref() in twai_tactics skips its old
sling-light and javelin-heavy -40 lines while MTY1_ON. State: tac._mty1. Log: "MTY1:" at most one line per shooter
and 30 s, on a new target."""
import twai_missiletarget as MT
import twai_shieldside as MSH

MTY1_ON = True              # owner 17.11.: new switches on; False = missile_focus_m and pref() exactly as before
MTY1_PREF_M = 30.0          # brief (owner "a little", like MTP1): metres off the distance for a preferred class
MTY1_BOW_OPEN_M = 10.0      # brief: bows, metres off the distance of a target without a shield
MTY1_ARMOUR_REF = 35.0      # guessed: armour_ref (Z18d reference scale) from which a unit counts as armoured; about
#                             the top quarter of melee and spear foot (30 = everything not light, 40 = only 5 %)
MTY1_LIGHT_REF = 30.0       # light below this armour_ref (as the tactician's pref() and Z18d)
MTY1_SAY_S = 30             # at most one log line per shooter in this many seconds
MTY1_INRANGE_ON = True      # fix 07.12. (owner): a preference only for a target in range (+ MTP1 pad), so no
#                             order on a farther preferred target pulls the shooters forward

SHOOTERS = ("missile_inf", "javelin_inf")
SKIRM = ("missile_inf", "javelin_inf")
CAV = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot")


def _mem(tac):
    m = tac.__dict__.get("_mty1")
    if not isinstance(m, dict):
        m = tac.__dict__["_mty1"] = {"said": {}, "err": False}
    return m


def _log(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


def _err(tac, ex):
    try:
        m = _mem(tac)
        if not m["err"]:
            m["err"] = True
            _log(tac, "MTY1 error: %s: %s" % (type(ex).__name__, ex))
    except Exception:  # noqa: BLE001
        pass


def _armour(d):
    v = d.get("armour_ref")
    if v is None:
        v = d.get("armour")
    return 0.0 if v is None else float(v)


def _pike(tac, e, role):
    if role == "pike_inf":
        return True
    try:
        import twai_elephant as EL   # lazy, as twai_elephant does with twai_pikes
        return bool(EL.is_pike(tac, e))
    except Exception:  # noqa: BLE001
        return False


def mtype(tac, u):
    """Missile type of a foot shooter u ("javelin", "sling", "arrow"), None for riders, melee foot or no missile."""
    d = tac.db.get(u["type"]) or {}
    if tac.db.role_of(u) not in SHOOTERS:
        return None
    return (d.get("missile") or {}).get("type")


def klass(tac, mt, e):
    """Name of the preferred class of e for missile type mt, None when e is not preferred."""
    d = tac.db.get(e["type"]) or {}
    r = tac.db.role_of(e)
    arm = _armour(d)
    cav = r in CAV
    if mt == "javelin":
        if r in ("shock_cav", "melee_cav"):
            return "cavalry"
        if not cav and arm >= MTY1_ARMOUR_REF:
            return "armoured foot"
    elif mt == "sling":
        if r in SKIRM:
            return "missile foot"
        if _pike(tac, e, r):
            return "pike"
        if arm >= MTY1_ARMOUR_REF:
            return "armoured"
    elif mt == "arrow":
        if r in SKIRM:
            return "missile foot"
        if not cav and r not in ("elephant", "artillery") and arm < MTY1_LIGHT_REF:
            return "light foot"
    return None


def open_m(tac, mt, e):
    """Bows: MTY1_BOW_OPEN_M on a target without a shield."""
    if mt != "arrow":
        return 0.0
    return MTY1_BOW_OPEN_M if MSH.block(tac.db, e) < MSH.MSH1_BLOCK_MIN else 0.0


def type_m(tac, u, e):
    """Metres off the distance for foot shooter u on enemy e by u's missile type. 0 when off, for his general, for a
    routing or dead target, for riders and melee foot. Never raises (one "MTY1 error" line per battle)."""
    if not MTY1_ON:
        return 0.0
    try:
        if e.get("routing") or (e.get("men") is not None and e["men"] <= 0) or MT._general(tac, e):
            return 0.0
        mt = mtype(tac, u)
        if mt not in ("javelin", "sling", "arrow"):
            return 0.0
        if MTY1_INRANGE_ON and MT._d(MT._p(u), MT._p(e)) > MT._rng(tac, u) + MT.MTP1_RANGE_PAD_M:
            return 0.0   # fix 07.12.: out of range, the plain distance decides
        k = klass(tac, mt, e)
        m = (MTY1_PREF_M if k else 0.0) + open_m(tac, mt, e)
        if k:
            _say(tac, u, e, mt, k)
        return m
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return 0.0


def _say(tac, u, e, mt, k):
    """One "MTY1:" line per shooter at most every MTY1_SAY_S seconds and only for a new target."""
    m = _mem(tac)
    now = getattr(tac, "tick", 0) or 0
    last = m["said"].get(u["id"])
    if last is not None and (last[1] == e["id"] or 0 <= now - last[0] < MTY1_SAY_S):
        return
    m["said"][u["id"]] = (now, e["id"])
    _log(tac, "MTY1: %s (%s) prefers %s (%s)" % (u["id"], mt, e["id"], k))


def general_extra(tac, u):
    """twai_missiletarget.general_m: the general's extra lead over any type-preferred target for a foot shooter u (0
    when off and for riders, so MTP1's hammer pick general_v stays as it is)."""
    if not MTY1_ON:
        return 0.0
    try:
        return (MTY1_PREF_M + MTY1_BOW_OPEN_M) if mtype(tac, u) in ("javelin", "sling", "arrow") else 0.0
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return 0.0
