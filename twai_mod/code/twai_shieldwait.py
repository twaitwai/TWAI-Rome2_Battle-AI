"""twai_shieldwait.py - UF2c: shield formations by distance, a waiting shield unit takes the charge (owner 19.12.).

Owner decision 19.12. (both games; in Rome II DeI the shield wall slows a unit to x0.5): the shield formation of a unit
(twai_tactics.SHIELD keys in its json active_abilities) follows the distance to the enemy, not only the fire flag:
1. Far: always off while the unit is farther than UF2C_ON_M from the nearest known enemy unit (VIS1 known enemies,
   twai_enemyview.units: visible, hidden shooters, ghosts), also under fire. Hysteresis: once on, the far rule turns it
   off only beyond UF2C_HYST_M (no toggling at 120 m).
2. Walk (the unit attacks, or its job needs more than twai_tactics.FORM_MOVE_M): a mobile shield formation
   (twai_underfire.UF2_MOBILE: shield wall, mobile testudo) is on in the last UF2C_ON_M before the enemy during an
   attack walk (task attack, or the army's attack posture), under fire or not; a move of the defence (a side shift, a
   move back) only under fire, as before. Off at UF2C_OFF_M to his foot and in melee: the charge goes without it (this
   replaces the 45 m drop of the old branch for this decision). Static ones (UF2_STATIC) stay off while moving (UF2).
   The UF2b line pacing (twai_underfire.speed_k) applies while a mobile one is on, as before.
3. Wait (not attacking, the job needs at most FORM_MOVE_M): on when his foot comes within UF2C_ON_M and closes on it
   (Tactician.approaching) or the unit is under fire; once on it stays while his foot is within UF2C_HYST_M, under fire
   or in melee (no 45 m drop: it absorbs the charge like the phalanx of formation_want).
   Walk or wait by need(): Tactician.job_need, but for a "Line 1" style line group (no slot positions) only the depth
   to the line (job_need measures to the line centre, a wing unit on its slot was 50 m from it).
   Riders and the general (cavalry testudo): the old branch (under fire, no foot within 45 m) inside the far rule, never
   held (cavalry keeps its charge).
   A waiting unit with its shield formation on does not run to meet his foot: no counter-charge until the melee runs
   (twai_noretreat.touching with melee evidence twai_noretreat.fighting, as SPR1). Then the attack goes through, the
   unit attacks (walk) and the shield goes off at UF2C_OFF_M as before.
The hold (held(), set by mark() at the end of Tactician.abilities for the next tick and for this tick's executor):
only while the army does not attack (posture not "attack": UF1/ATR1, DEF2, DA1, SO1 and the other rules that turn a
defence into an attack end it), not for a routing, withdrawn, retreating or hands-off unit, not in melee, and only
against his foot (riders keep the old rules: spears against cavalry, SW1). Writers it holds, each under its own group
name (no late rewrite, no new owner: twai_arbiter/ARB0, ARB1 claims and ARB5 see the same writers):
  line 1 pair       Tactician.step engaged branch "Pair <uid>" (the defending line's counter-charge from 90 m)
  PR1 advance       twai_pairfront._late "Line 1" free positions: a held unit keeps its own depth instead of walking
                    to the depth of his foot (CO1 then holds the rest of the line level with it)
  LC1 pair          twai_linekeep._pair "Pair <uid>" (a line 1 unit returned to its pair)
  H2 / H2b take     twai_front2._take (H2 sides, unfaced enemies and gaps, H2b flank) on an attack
  engage reflex     twai_patharound.may_engage (the executor's engage_within "defends slot against"), st["uf2c_wait"]
  settlement posts  twai_spearblock.hold: a waiting shield unit at a blocker post holds like SPR1's spears
fix() turns the writer's attack into {"task": "halt", "face": his unit}. Not held: exits, Claude directives, guards of
the general, rear strikes and every other writer (they keep their rules).
Logs "UF2c: A1.4 waits for the charge in form_shield_wall (E1.4 closing, 80 m)" once per wait episode, "UF2c: A1.4
holds instead of Pair A1.4 on E1.4 (60 m)" once per (unit, writer, enemy), "UF2c: A1.4 melee runs: the charge is
free" when the hold ends by melee. State tac._uf2c. Never raises ("UF2c error: ..." once, then the old order).
No import of twai_tactics at load time (lazy).
"""
import math

import twai_enemyview as VI   # VIS1: known enemies only
import twai_underfire as UF   # UF2/UF2b: UF2_MOBILE, UF2_STATIC, speed_k
from twai_unitq import mod_get as _mod

UF2C_ON = True          # UF2c switch (owner 19.12.); False = the old shield branch (UF2/UF2b) exactly as before
UF2C_ON_M = 120.0       # owner 19.12.: shield formations only within this distance of the enemy
UF2C_HYST_M = 135.0     # chosen: once on, the far rule turns it off only beyond this (no toggle at UF2C_ON_M)
UF2C_OFF_M = 40.0       # owner 19.12.: on the attack walk off at this distance to his foot (the charge goes without it)
OLD_CLOSE_M = 45.0      # the old branch's foot distance (inf_close), kept for riders
SAFE = ("withdrawn", "retreating", "hands_off")
ATTACK_KEYS = ("task", "target", "on_target_lost", "run", "attack_from", "keep_range_m", "engage_within_m", "cycle",
               "pursue", "melee", "face", "to", "positions", "waypoints")
LBL = "UF2c: "
_CONTACT = 25.0         # fallback of twai_tactics.CONTACT


def _T():
    return _mod("twai_tactics")


def _mem(tac):
    m = tac.__dict__.get("_uf2c")
    if m is None:
        m = tac.__dict__["_uf2c"] = {"mode": {}, "wait": set(), "said": set(), "err": False}
    return m


def _err(tac, ex):
    try:
        m = _mem(tac)
        if not m["err"]:
            m["err"] = True
            tac.log("UF2c error: %s: %s (old order)" % (type(ex).__name__, ex))
    except Exception:  # noqa: BLE001
        pass


def _d(a, b):
    return math.hypot(float(a["x"]) - float(b["x"]), float(a["z"]) - float(b["z"]))


def _shield_keys():
    return tuple(getattr(_T(), "SHIELD", UF._FALLBACK_SHIELD))


def _known(tac, st):
    """His known units (VIS1), alive, no ships."""
    return [e for e in VI.units(tac, st) if e.get("side") == "E" and e.get("kind") != "ship" and tac.alive(e)]


def _foot(tac, es):
    T = _T()
    return [e for e in es if e.get("kind") != "cav" and not T.is_cav(tac.db.role_of(e))]


def _rider(tac, u):
    if u.get("kind") == "cav" or u.get("general"):
        return True
    T = _T()
    return bool(T.is_cav(tac.db.role_of(u)) or tac.is_general(u))


def need(tac, u, g, st):
    """Metres u still has to go for its job: Tactician.job_need, but for a line group of several units without slot
    positions only the depth to its line (job_need measures to the line centre, so a wing unit on its slot counted as
    marching half the line width)."""
    g = g or {}
    to, face = g.get("to"), g.get("face")
    if (g.get("task") == "move" and to and face and not g.get("positions") and len(g.get("units") or ()) > 1
            and (g.get("shape") or "line") == "line"):
        fx, fz = float(face[0]) - float(to[0]), float(face[1]) - float(to[1])
        n = math.hypot(fx, fz)
        if n > 1.0:
            return abs((float(u["x"]) - float(to[0])) * fx + (float(u["z"]) - float(to[1])) * fz) / n
    return tac.job_need(u, g, st)


def want(tac, u, g, on, shld, st, attacking, in_melee):
    """Hook in Tactician.abilities (before the old shield branch): the shield key that should be on for u, or None
    (off; the old branch is not asked while UF2C_ON). Records the unit's mode (far, walk, wait) for mark(). Never
    raises (an error: None, the formation goes off)."""
    if not UF2C_ON:
        return None
    try:
        T = _T()
        m = _mem(tac)
        uid = u["id"]
        es = _known(tac, st)
        cur = on if on in shld else None
        d_any = min((_d(u, e) for e in es), default=1e9)
        if d_any > (UF2C_HYST_M if cur else UF2C_ON_M) and not in_melee:
            m["mode"][uid] = "far"   # rule 1: long march, also under fire
            return None
        foot = _foot(tac, es)
        d_foot = min((_d(u, e) for e in foot), default=1e9)
        if _rider(tac, u):   # riders and the general (cavalry testudo): the old branch inside the far rule, never held
            m["mode"][uid] = "rider"
            if (u.get("under_fire") and d_foot >= OLD_CLOSE_M and not in_melee
                    and (not attacking or UF.mobile_ok(tac, u, g, shld[0], st)) and UF.shield_ok(tac, u, g, shld[0], st)):
                return shld[0]
            return None
        if attacking or need(tac, u, g, st) > T.FORM_MOVE_M:
            m["mode"][uid] = "walk"   # rule 2
            mob = [k for k in shld if k in UF.UF2_MOBILE]
            if in_melee or d_foot <= UF2C_OFF_M:
                return None
            if not mob:   # static only: UF2 (off while the job needs more than FORM_MOVE_M; UF2_ON off: as before)
                ok = u.get("under_fire") and not attacking and UF.shield_ok(tac, u, g, shld[0], st)
                return shld[0] if ok else None
            if not (attacking or u.get("under_fire") or tac.posture() == "attack"):
                return None   # a move of the defence without fire: no shield (as before)
            return cur if cur in mob else mob[0]
        m["mode"][uid] = "wait"   # rule 3
        if cur:
            return cur if (in_melee or u.get("under_fire") or d_foot <= UF2C_HYST_M) else None
        if u.get("under_fire") or any(_d(u, e) <= UF2C_ON_M and tac.approaching(e, u) for e in foot):
            return shld[0]
        return None
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return None


def _melee(tac, st, u):
    """The melee runs: an enemy touches u (twai_noretreat.touching) with melee evidence (fighting), as SPR1."""
    NR = _mod("twai_noretreat")
    foes = [f for f in (st.get("units") or ()) if f.get("side") not in (None, u.get("side")) and f.get("kind") != "ship"
            and (f.get("men") or 0) > 0 and not f.get("routing")]
    near = NR.touching(u, foes)
    return bool(near) and bool(NR.fighting(tac, u, st.get("tick", 0), near))


def _free(tac, st, u):
    """u may be held: the army does not attack, u is not routing or under a safety rule, and not in melee."""
    if u is None or u.get("routing") or (u.get("men") or 0) <= 0 or u.get("kind") == "ship":
        return False
    if tac.posture() == "attack":
        return False
    if any(u["id"] in (getattr(tac, k, None) or ()) for k in SAFE):
        return False
    return not _melee(tac, st, u)


def mark(tac, st, foes=None):
    """Hook at the end of Tactician.abilities: the units that wait with their shield formation on and may be held
    (tac._uf2c["wait"], st["uf2c_wait"] for the executor). Logs the start of a wait and its end by melee."""
    if not UF2C_ON:
        return
    try:
        m = _mem(tac)
        keys = _shield_keys()
        on = getattr(tac, "ability_on", None) or {}
        old, new = m["wait"], set()
        for u in tac.own(st):
            uid = u["id"]
            if m["mode"].get(uid) != "wait" or on.get(uid) not in keys:
                if uid in old and _melee(tac, st, u):
                    tac.log(LBL + "%s melee runs: the charge is free" % uid)
                continue
            if _free(tac, st, u):
                new.add(uid)
                if uid not in old:
                    foot = _foot(tac, _known(tac, st))
                    e = min(foot, key=lambda f: _d(u, f), default=None)
                    tac.log(LBL + "%s waits for the charge in %s (%s)" % (
                        uid, on[uid], "%s %.0f m" % (e["id"], _d(u, e)) if e else "under fire"))
            elif uid in old and _melee(tac, st, u):
                tac.log(LBL + "%s melee runs: the charge is free" % uid)
        m["wait"] = new
        m["said"] = {k for k in m["said"] if k[0] in new}
        st["uf2c_wait"] = new
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)


def held(tac, st, u):
    """True while u waits with its shield formation on (mark of the last abilities call) and may be held now."""
    if not UF2C_ON or u is None:
        return False
    try:
        m = tac.__dict__.get("_uf2c")
        if not m or u["id"] not in m["wait"]:
            return False
        if (getattr(tac, "ability_on", None) or {}).get(u["id"]) not in _shield_keys():
            return False
        return _free(tac, st, u)
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return False


def fix(tac, st, u, g):
    """Writer hook: g as it is, or, for an attack on his foot by a held unit, a halt facing that enemy under the same
    group name and units."""
    if not UF2C_ON or not g or g.get("task") != "attack" or u is None:
        return g
    try:
        e = (st.get("by_id") or {}).get(g.get("target"))
        if e is not None and (e.get("kind") == "cav" or _T().is_cav(tac.db.role_of(e))):
            return g   # riders: the old rules (spears against cavalry, SW1)
        if not held(tac, st, u):
            return g
        out = {k: v for k, v in g.items() if k not in ATTACK_KEYS}   # name, units, the ARB0 "by" tag stay
        out["task"] = "halt"
        if e is not None:
            out["face"] = [float(e["x"]), float(e["z"])]
        m = _mem(tac)
        k = (u["id"], g.get("name"), g.get("target"))
        if k not in m["said"]:
            m["said"].add(k)
            tac.log(LBL + "%s holds instead of %s on %s%s" % (u["id"], g.get("name"), g.get("target"),
                                                             " (%.0f m)" % _d(u, e) if e is not None else ""))
        return out
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return g


def fix_id(tac, st, uid, g):
    """fix() for a writer that knows only the unit id."""
    try:
        return fix(tac, st, (st.get("by_id") or {}).get(uid), g)
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return g


def no_engage(u, e, st):
    """Executor gate (twai_patharound.may_engage): True when u waits with its shield formation on (st["uf2c_wait"])
    and e is his foot not yet touching u: the engage_within reflex starts no charge on it."""
    if not UF2C_ON:
        return False
    try:
        w = (st or {}).get("uf2c_wait")
        if not w or u.get("id") not in w or e is None or e.get("kind") == "cav":
            return False
        return _d(u, e) > float(getattr(_T(), "CONTACT", _CONTACT))
    except Exception:  # noqa: BLE001
        return False


def unshielded(tac, u):
    """UF1 hook (twai_underfire.attack): True when u has a shield formation that UF2c keeps off because every known
    enemy is far (mode far of the last abilities call): under fire it counts like a unit without one."""
    if not UF2C_ON:
        return False
    try:
        return (tac.__dict__.get("_uf2c") or {}).get("mode", {}).get(u["id"]) == "far"
    except Exception:  # noqa: BLE001
        return False


def post_word(tac, st, u):
    """SPR1 hook (twai_spearblock.hold): "shield" for a foot unit at a settlement post that waits with its shield
    formation on, else None."""
    if not UF2C_ON or u is None or u.get("kind") == "cav":
        return None
    return "shield" if held(tac, st, u) else None
