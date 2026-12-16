"""twai_genpos.py: GE4 (owner 21.11., game test 20261121_101943: the general A1.1 followed his escort A1.6 about
300 m across the field and stood outside his own foot on the enemy cavalry's wing), switch GE4_ON. Field only
(twai_genescape.field, the gate of GE1 and GE3); nothing while tac.hopeless is set. Never raises ("GE4 error: ...").
Owner rules: "the general is more important". The escort belongs to the general only while an enemy goes for him;
the general stands behind the centre of the own line, not on the cavalry wing and not behind the escort.
Part A, slot (apply, Tactician.step right after general_groups, before GE3). The general's slot move ("General",
  note "General behind ...": the line slot or the Z13z7 shadow) gets the point behind the centre of line1: the
  centroid of the line1 units minus fwd * GENERAL_BACK (twai_tactics), clamped to the map, kept off the enemy he
  just ran from (Tactician.esc_keep) and moved back by the old Z15b give-way (GENERAL_GIVE_M, GENERAL_GIVE_BACK_M)
  when an enemy is near it. Not towards the escort. Every other general group (GE1, GE2, GN1, H5 strike,
  evade, rally step, "Claude:", "Plan:") is left as it is. No line1 unit: no change.
Part B, escort (escort_groups, in place of twai_startplan.escort_groups in Tactician.step). A threat is an enemy
  that does not rout, is within GE4_THREAT_M of the general, and (a) stands behind the own line (GE4_BEHIND_M behind
  the rearmost line1 unit along fwd) or (b) stands more than GE4_FLANK_M beyond the lateral end of line1 (lat, unit
  centres plus half widths) and closes on the general at GE4_CLOSE_MS or more over the last GE4_CLOSE_S (enemy
  positions in tac.ge4["hist"]). In front of the line and inside its width: never a threat (owner 21.11.: "someone
  goes behind the line towards the general"). No line1 unit: closing alone counts. Needed from the first tick with a
  threat until GE4_FREE_S without one. Needed: the start plan escort (twai_startplan.state(tac)["escort"]) moves
  GE4_ESCORT_M from the general towards the nearest threat ("Guard general GE4 escort <uid>": the "Guard general"
  prefix keeps it in twai_front2), and attacks it once it is within GE4_ENGAGE_M of the general or in melee with the
  escort. MS1 may not take it (escort_bound). Not needed: no escort group, its role or MS1 may use it.
No import of twai_tactics."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

import twai_genescape as GE
import twai_cmdcav as CMD4   # CMD4: a rider the cavalry group answers is no escort threat
import twai_genhome as GH   # GE4 fix 14.12.: 2+ generals, each behind his own line (GH.GE4_MULTI_ON)

GE4_ON = True            # GE4 (owner 21.11.): the general behind the centre, the escort only when a threat goes for him
GE4_OWN_SLOT_ON = True   # B-T04-1 fix 12.12.: the tactician writes no front or escort slot where GE4 owns the slot (owns_slot); off = as before
GE4_THREAT_M = 300.0     # B: a threat is within this of the general ...
GE4_CLOSE_MS = 1.5       # B: ... and behind the own line or closing on him at least this fast
GE4_CLOSE_S = 3          # B: closing measured over this many seconds
GE4_FREE_S = 10          # B: the escort is free after this many seconds without a threat
GE4_ESCORT_M = 25.0      # B: a bound escort stands this far from the general towards the nearest threat
GE4_ENGAGE_M = 80.0      # B: it attacks a threat this close to the general
GE4_BEHIND_M = 20.0      # B: behind the line = this far behind the rearmost line1 unit (the melee at the front is not)
GE4_FLANK_M = 30.0       # B: round a wing = this far beyond the lateral end of line1 (and closing)
GE4_HIST_S = 8           # B: enemy positions kept this long
GE4_RUN_FAR_ON = True    # GE4 fix 15.12.: the slot runs while the general is far from his slot point (off: as before)
# A, run far: he runs while he is more than GENERAL_BACK (his own distance behind the line, twai_tactics) from his slot
# point and walks again within GENERAL_GIVE_M of it (the Z15b give-way distance): no new number, one hysteresis.
NAME = "Guard general GE4 escort %s"   # the "Guard general" prefix: twai_front2.KEEP_PREFIX keeps it
SLOT = "General"                      # the general's slot move in Tactician.general_groups
SLOT_NOTE = "General behind"          # its notes: "General behind the line", "General behind X (...)" (shadow)


from twai_unitq import dist_pt as _d


from twai_unitq import xz_float as _xz
from twai_unitq import err_msg as _err_msg   # P2b B err


def _T(tac):
    return sys.modules.get(type(tac).__module__)


def _SP():
    return sys.modules.get("twai_startplan") or __import__("twai_startplan")


def on(tac):
    return bool(GE4_ON) and GE.field(tac) and not getattr(tac, "hopeless", False)


def _meta(tac, now):
    m = tac.__dict__.get("ge4")
    if not isinstance(m, dict) or (m.get("tick") is not None and now < m["tick"]):   # a new battle: fresh memory
        m = tac.__dict__["ge4"] = {"tick": None, "upd": None, "hist": {}, "need": False, "last": None, "threats": [],
                                   "tp": None, "said": {}, "err": set()}
    m["tick"] = now
    return m


def _err(tac, ex):
    m = tac.__dict__.get("ge4")
    _err_msg(tac, m["err"] if isinstance(m, dict) and isinstance(m.get("err"), set) else set(), "GE4 error: %s", ex)


from twai_unitq import say_class as _say   # P2b T17 M3


def _general(tac, st):
    return next((u for u in tac.own(st) if tac.is_general(u)), None)


def _escort_id(tac):
    try:
        uid = _SP().state(tac).get("escort")
        R5 = __import__("twai_genrescue2")   # GE5 (owner 21.11.): a pike escort is replaced by a free spear unit
        return R5.escort(tac, (tac.__dict__.get("ge4") or {}).get("st"), uid) if (R5.GE5_ON or R5.SP3_ON) else uid
    except Exception:  # noqa
        return None


def _line1(tac, st):
    return [u for u in tac.with_role(st, "line1") if tac.alive(u)]


# ---------------------------------------------------------------- threats and the needed state
def _closing(m, e, gp, now):
    """Metres per second the enemy came nearer to the general's place over the last GE4_CLOSE_S (0 without history)."""
    old = [s for s in m["hist"].get(e["id"], ()) if now - s[0] >= GE4_CLOSE_S]
    if not old:
        return 0.0
    t0, x0, z0 = old[-1]
    return (_d((x0, z0), gp) - _d(_xz(e), gp)) / float(now - t0)


def _update(tac, st, foes, now):
    """Once per tick: threats, the needed state with hysteresis, enemy position history."""
    m = _meta(tac, now)
    m["st"] = st                                   # GE5: the escort choice needs the state
    if m["upd"] == now:
        return m
    m["upd"] = now
    g = _general(tac, st)
    threats = []
    if g is not None:
        gp = _xz(g)
        fwd, lat = tac.axes()
        ln = _line1(tac, st)
        back = (min(u["x"] * fwd[0] + u["z"] * fwd[1] for u in ln) - GE4_BEHIND_M) if ln else None
        half = [0.5 * float(u.get("width") or 0.0) for u in ln]
        left = min(u["x"] * lat[0] + u["z"] * lat[1] - h for u, h in zip(ln, half)) if ln else None
        right = max(u["x"] * lat[0] + u["z"] * lat[1] + h for u, h in zip(ln, half)) if ln else None
        for e in foes:
            d = _d(_xz(e), gp)
            if TRIP.rt(e, "T01-240", "twai_genpos._update") or d > GE4_THREAT_M:
                continue
            if CMD4.escort_free(tac, e["id"], now):   # CMD4: the cavalry group answers this rider, no escort for it
                continue
            if back is not None and e["x"] * fwd[0] + e["z"] * fwd[1] < back:
                threats.append((d, e, "behind the line"))
                continue
            sl = e["x"] * lat[0] + e["z"] * lat[1]
            side = ("" if not ln else "beyond the right end, " if sl > right + GE4_FLANK_M
                    else "beyond the left end, " if sl < left - GE4_FLANK_M else None)
            if side is None:
                continue                           # in front of the line, inside its width: never a threat
            v = _closing(m, e, gp, now)
            if v >= GE4_CLOSE_MS:
                threats.append((d, e, "%sclosing %.1f m/s" % (side, v)))
    threats.sort(key=lambda x: x[0])
    m["threats"] = threats
    for e in foes:                                 # history after the test: the rate uses only older samples
        h = m["hist"].setdefault(e["id"], [])
        h.append((now, float(e["x"]), float(e["z"])))
        while h and now - h[0][0] > GE4_HIST_S:
            h.pop(0)
    for k in [k for k, h in m["hist"].items() if not h or now - h[-1][0] > GE4_HIST_S]:
        m["hist"].pop(k, None)
    esc = _escort_id(tac)
    if threats:
        m["last"], m["tp"] = now, _xz(threats[0][1])
        if not m["need"]:
            m["need"] = True
            d, e, why = threats[0]
            if esc:
                _say(tac, m, "need", True, "GE4: escort %s needed: %s %s, %.0f m from the general"
                     % (esc, e["id"], why, d))
    elif m["need"] and now - (m["last"] or now) >= GE4_FREE_S:
        m["need"] = False
        if esc:
            _say(tac, m, "need", False, "GE4: escort %s free (no threat for %d s)" % (esc, GE4_FREE_S))
    return m


def needed(tac):
    """True while the escort belongs to the general (the state of the last update)."""
    m = tac.__dict__.get("ge4")
    return bool(isinstance(m, dict) and m.get("need"))


def owns_escort(tac, st):
    """Hook at twai_startplan.escort_groups in Tactician.step: True when GE4 decides on the escort this tick (field,
    not hopeless). False on an error: then the old start plan escort runs."""
    try:
        return on(tac)
    except Exception as ex:  # noqa
        _err(tac, ex)
        return False


def owns_slot(tac, st):
    """B-T04-1 fix 12.12. (owner rule GE4 21.11.): True when GE4 decides the general's slot this tick (field, not
    hopeless, line 1 present). The tactician's old slot code (FRONT_FOLLOW front slot, behind the escort) then leaves
    the slot to the place behind the centre of line 1 instead of writing a spot that GE4 overwrites. Never raises."""
    try:
        return bool(GE4_ON and GE4_OWN_SLOT_ON) and on(tac) and bool(_line1(tac, st))
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return False


def escort_bound(tac, uid):
    """MS1 (twai_mcover): True when uid is the start plan escort and the general needs it now."""
    try:
        return on(tac) and needed(tac) and uid is not None and uid == _escort_id(tac)
    except Exception as ex:  # noqa
        _err(tac, ex)
        return False


def escort_groups(tac, st, foes, used):
    """Needed: [the "Guard general GE4 escort <uid>" group] (the unit joins used); free or no escort: [].
    Never raises."""
    try:
        now = st["tick"]
        m = _update(tac, st, foes, now)
        uid = _escort_id(tac)
        u = st["by_id"].get(uid) if uid else None
        g = _general(tac, st)
        if (not m["need"] or u is None or g is None or u["id"] == g["id"] or not tac.alive(u) or uid in used
                or uid in (getattr(tac, "relief", None) or {}).values()
                or uid in (getattr(tac, "retreating", None) or {})):
            return []
        r = _escort_group(tac, m, u, g, foes)
        if r is None:
            return []
        tac.notes[uid] = r[1]
        used.add(uid)
        return [r[0]]
    except Exception as ex:  # a running battle must not stop because of one rule
        _err(tac, ex)
        return []


def _escort_group(tac, m, u, g, foes):
    """(group, note) of the bound escort u at the general g (GE4 part B), or None (busy with another enemy, no threat
    point). No side effect."""
    uid, gp = u["id"], _xz(g)
    e = m["threats"][0][1] if m["threats"] else None
    busy = tac.contacts(u, [f for f in foes if e is None or f["id"] != e["id"]])
    if busy:
        return None                                # in melee with another enemy: the tactician's reflexes lead it
    if e is not None and (_d(_xz(e), gp) <= GE4_ENGAGE_M or tac.contacts(u, [e])):
        grp = {"name": NAME % uid, "units": [uid], "task": "attack", "target": e["id"], "run": True,
               "on_target_lost": "halt"}
        return grp, "GE4 escort: attacks %s at the general" % e["id"]
    tp = _xz(e) if e is not None else m["tp"]
    if tp is None:
        return None
    dn = _d(tp, gp)
    k = GE4_ESCORT_M / dn if dn > 1.0 else 0.0
    p = tac.clamp_to_map((gp[0] + (tp[0] - gp[0]) * k, gp[1] + (tp[1] - gp[1]) * k))
    grp = {"name": NAME % uid, "units": [uid], "task": "move", "to": [p[0], p[1]], "shape": "free",
           "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "face": [tp[0], tp[1]], "run": True}
    return grp, "GE4 escort: shields the general against %s" % (e["id"] if e is not None else "the last threat")


def escort_job(tac, st, foes, uid):
    """ARB5b (twai_arb5b): the group GE4 gives the start plan escort uid in this tick, whichever job holds it now, or
    None (GE4 did not run this tick, the escort is not needed, uid is not the escort, it retreats or is gone).
    Reads GE4's state of this tick only: no update, no note, no used. Never raises."""
    try:
        m = tac.__dict__.get("ge4")
        if not on(tac) or not isinstance(m, dict) or m.get("upd") != st.get("tick") or not m.get("need"):
            return None
        u, g = st["by_id"].get(uid), _general(tac, st)
        if (u is None or g is None or uid != _escort_id(tac) or u["id"] == g["id"] or not tac.alive(u)
                or uid in (getattr(tac, "retreating", None) or {})):
            return None
        r = _escort_group(tac, m, u, g, foes)
        return r[0] if r else None
    except Exception as ex:  # noqa
        _err(tac, ex)
        return None


# ---------------------------------------------------------------- Part A: slot behind the centre
def _was(tac, st, note, old):
    """(token, text) for the log: whom the old slot stood behind."""
    if note.startswith("General behind the line"):
        uid = _escort_id(tac)
        u = st["by_id"].get(uid) if uid else None
        back = getattr(_SP(), "ESCORT_BACK_M", 30.0)
        if u is not None and abs(_d(_xz(u), old) - back) < 5.0:
            return uid, "behind %s" % uid
        return "slot", "the slot (%.0f, %.0f)" % old
    who = note[len(SLOT_NOTE):].strip().split(" ")[0] or "?"
    return who, "behind %s" % who


def apply(tac, st, groups, foes, used):
    """Hook in Tactician.step after general_groups, before GE3: Part A (slot behind the centre of line1), then the SP3
    wing guard (twai_genrescue2). Never raises."""
    _slot(tac, st, groups, foes, used)
    try:
        R5 = __import__("twai_genrescue2")
        if R5.SP3_ON:
            R5.wing_guards(tac, st, groups, foes, used)   # SP3 (owner 21.11.): plain spears against cavalry at the wing
    except Exception as ex:  # noqa
        _err(tac, ex)


def _run_far(tac, m, g, grp, p):
    """GE4 fix 15.12. (game test 20261215_083702: A2.1 walked 640 m at 1.5 m/s, 300 to 450 m behind his group, because
    the slot group only runs with an enemy within 200 m): the slot group runs while the general is far from his slot
    point p (hysteresis GENERAL_BACK / GENERAL_GIVE_M); an existing run stays. Never raises."""
    if not GE4_RUN_FAR_ON:
        return
    try:
        T = _T(tac)
        far, near = float(getattr(T, "GENERAL_BACK", 70.0)), float(getattr(T, "GENERAL_GIVE_M", 45.0))
        run, d = m.setdefault("run", set()), _d(_xz(g), p)
        if d > far:
            run.add(g["id"])
        elif d < near:
            run.discard(g["id"])
            m["said"].pop("far_" + g["id"], None)
        if g["id"] in run and not grp.get("run"):
            grp["run"] = True
            _say(tac, m, "far_" + g["id"], "run", "GE4: general %s runs to his slot, %.0f m away" % (g["id"], d))
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)


def _slot_multi(tac, st, groups, foes, m, now):
    """GE4 fix 14.12.: with 2 or more generals every general's slot group goes behind his own line (twai_genhome); the
    single general path below stays as it was. True: this path handled the tick."""
    homes = GH.assign(tac, st)
    if not homes:   # field with one general: {} (the single path below); a village attack: 1 or more homes
        return False
    if GE.job(tac, now) is not None:
        return True
    T = _T(tac)
    fwd = tac.axes()[0]
    give, give_back = float(getattr(T, "GENERAL_GIVE_M", 45.0)), float(getattr(T, "GENERAL_GIVE_BACK_M", 25.0))
    for gid, h in homes.items():
        g = st["by_id"].get(gid)
        grp = next((x for x in groups if gid in (x.get("units") or [])), None)
        note = str(tac.notes.get(gid) or "")
        if (g is None or grp is None or grp.get("name") != SLOT or grp.get("task") != "move" or not grp.get("to")
                or not note.startswith(SLOT_NOTE) or not h.get("pt")):
            continue
        p = tac.esc_keep(tuple(h["pt"]), foes, now)
        close = min((_d(_xz(e), p) for e in foes), default=1e9)
        if close < give:                           # Z15b give-way of the old slot
            k = min(give_back, give - close)
            p = (p[0] - fwd[0] * k, p[1] - fwd[1] * k)
        _run_far(tac, m, g, grp, p)
        grp["to"] = [p[0], p[1]]
        grp["positions"] = [{"unit": gid, "x": p[0], "z": p[1]}]
        tac.notes[gid] = "General behind his own group (GE4)"
        _say(tac, m, "slot_" + gid, h["key"], "GE4: general %s behind %s (%.0f, %.0f)" % (gid, h["key"], p[0], p[1]))
    return True


def _slot(tac, st, groups, foes, used):
    """Part A: changes the general's slot group in place."""
    if not GE4_ON:
        return
    try:
        if not on(tac):
            return
        now = st["tick"]
        m = _update(tac, st, foes, now)
        if GH.GE4_MULTI_ON and _slot_multi(tac, st, groups, foes, m, now):
            return
        g = _general(tac, st)
        if g is None or GE.job(tac, now) is not None:
            return
        grp = next((x for x in groups if g["id"] in (x.get("units") or [])), None)
        note = str(tac.notes.get(g["id"]) or "")
        if (grp is None or grp.get("name") != SLOT or grp.get("task") != "move" or not grp.get("to")
                or not note.startswith(SLOT_NOTE)):
            return
        ln = _line1(tac, st)
        if not ln:
            return
        T = _T(tac)
        back = float(getattr(T, "GENERAL_BACK", 70.0))
        fwd = tac.axes()[0]
        c = (sum(u["x"] for u in ln) / len(ln), sum(u["z"] for u in ln) / len(ln))
        p = tac.esc_keep(tac.clamp_to_map((c[0] - fwd[0] * back, c[1] - fwd[1] * back)), foes, now)
        give, give_back = float(getattr(T, "GENERAL_GIVE_M", 45.0)), float(getattr(T, "GENERAL_GIVE_BACK_M", 25.0))
        close = min((_d(_xz(e), p) for e in foes), default=1e9)
        if close < give:                           # Z15b give-way of the old slot: an enemy near it moves it back
            k = min(give_back, give - close)
            p = (p[0] - fwd[0] * k, p[1] - fwd[1] * k)
        _run_far(tac, m, g, grp, p)
        old = (float(grp["to"][0]), float(grp["to"][1]))
        if _d(old, p) < 1.0 and not GE4_OWN_SLOT_ON:
            m["said"].pop("slot", None)   # as before the B-T04-1 fix
            return
        if _d(old, p) < 1.0:   # the tactician's slot already is this place (owns_slot, B-T04-1 fix 12.12.)
            grp["to"] = [p[0], p[1]]   # the exact GE4 place, as when it overwrote the old slot
            grp["positions"] = [{"unit": g["id"], "x": p[0], "z": p[1]}]
            tac.notes[g["id"]] = "General behind the centre of the line (GE4)"
            _say(tac, m, "slot", "centre", "GE4: general %s behind the centre (%.0f, %.0f)" % (g["id"], p[0], p[1]))
            return
        tok, was = _was(tac, st, note, old)
        grp["to"] = [p[0], p[1]]
        grp["positions"] = [{"unit": g["id"], "x": p[0], "z": p[1]}]
        tac.notes[g["id"]] = "General behind the centre of the line (GE4)"
        _say(tac, m, "slot", tok, "GE4: general %s behind the centre (%.0f, %.0f) instead of %s"
             % (g["id"], p[0], p[1], was))
    except Exception as ex:  # a running battle must not stop because of one rule
        _err(tac, ex)
