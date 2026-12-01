"""twai_ambush2.py - AM1 (owner rules ambush.2, .3, .5, .6 in twai_dev/docs/karte/battle_ambush.md): ambush battles
without Claude (common.7).

Why: in an ambush battle (twai_tactics.battle_kind "ambush") the engine played a normal field battle: form a line at
the anchor, then advance. Claude's role "ambush" (plan keys ambush_point, ambush_trigger_m) sprang only at 120 m from
the point or 15 s after line 1 contact, and an ambushed column formed one line.

Rules (only kind "ambush", ai side from twai_prebattle.txt; ai "unknown" does nothing):
  ambush.2/.3 AI ambushes (ai attacker): as soon as an enemy is in sight every free own unit strikes at once, missiles
              too ("AM1 strike <uid>" melee runs, "AM1 shoot <uid>" missiles, keep_range_m as missile_groups). Each
              unit keeps its target until it dies or routs; at most AM1_PER_TARGET strikers per enemy while another is
              free. A unit in melee contact is left to the engine (NR1, PR2, BF1, H2). Not the general (general_groups,
              GE1/GE2/JG1 safety) and not artillery (twai_artillery). Claude's ambush role springs at once too
              (tac._ambush_sprung). Before the first enemy is seen the ambushers wait hidden ("AM1 hide", halt).
  ambush.5    AI is ambushed (ai defender): the column order (projection on the long axis of the own positions) is
              taken once; units 1, 3, 5 ... (line 1) step AM1_STEP_M to the side of the main threat (visible or last
              seen enemy men) and face it, units 2, 4, 6 ... (line 2) step to the other side and face away: back to
              back. The general stands on the axis in the middle, behind line 1. Roles line1/line2, anchor and face
              follow, so the engine continues the same layout. A unit in contact is handed to the engine; after
              AM1_DEF_HOLD_S all are ("AM1 line 1 <uid>", "AM1 line 2 <uid>", "AM1 general <uid>").
  ambush.6    no enemy in sight for AM1_HIDDEN_S while enemy units are alive but unseen: the army stays compact (units
              farther than AM1_COMPACT_M from the centre come back, the others halt: "AM1 compact") and one rider
              (missile cavalry first, never the general) rides the flanks ("AM1 scout <uid>"), at most AM1_SCOUT_MAX_M
              from the army centre, the flank flips at each point. Claims class "calm", so JG1 and ESC1 still take it.
              The ambusher waits hidden instead until his first strike. In an ambush defence the two lines are the
              compact stance. AM1_HIDDEN_ALL_FIELD True: the same in every field-like battle (karte text; off until the
              owner says so).
Arbiter (twai_arbclaim): every unit is taken only when may_take allows "AM1" (class task, twai_arbiter.OWNERS row
"AM1 ") or "AM1s" (scout, class calm); claims are rewritten each tick and released as soon as AM1 lets the unit go.
Level easy: local_plan(tac, st) gives the start plan in Claude's answer format (hook in twai_localplan.step); when
the two lines already stand it keeps their roles, anchor and face.
twai_mcover skips every "AM1 " group: the strike missiles shoot at once (ambush.3) and the missiles in the two lines
stay in their line (ML1 rule 3 does not ask the arbiter).
Switch AM1_ON: off, nothing changes (no group, no claim, no log). Never raises ("AM1 error: ..."). No import of
twai_tactics. Numbers below are guessed.
"""
import math
import sys
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

AM1_ON = True
AM1_HIDDEN_ALL_FIELD = False   # ambush.6 in every field-like battle (karte text); owner question, off
AM1_PER_TARGET = 2             # strikers per enemy while another enemy has fewer
AM1_MISSILE_KEEP_M = 70        # missiles keep this distance (as Tactician.missile_groups)
AM1_STEP_M = 25.0              # each line steps this far to its side of the column axis
AM1_FACE_M = 100.0             # face point distance
AM1_RUN_M = 40.0               # farther from its spot: run
AM1_DEF_HOLD_S = 120.0         # two lines held at most this long without contact, then the normal field battle
AM1_HIDDEN_S = 3.0             # no enemy in sight this long: compact and scout
AM1_COMPACT_M = 120.0          # farther from the army centre: come back
AM1_SCOUT_SIDE_M = 200.0       # scout point: this far to the flank
AM1_SCOUT_FWD_M = 100.0        # and this far forward
AM1_SCOUT_MAX_M = 300.0        # never farther from the army centre
AM1_SCOUT_SWAP_M = 30.0        # at the point: the other flank
SRC, SRC_SCOUT = "AM1", "AM1s"
MISSILE = ("missile_inf", "missile_cav", "javelin_inf")
SCOUT_PREF = {"missile_cav": 0, "melee_cav": 1, "shock_cav": 2}


# ---------------------------------------------------------------- helpers

def _pos(u):
    return (float(u["x"]), float(u["z"]))


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _contact():
    return float(getattr(sys.modules.get("twai_tactics"), "CONTACT", 25.0))


def _acl():
    return sys.modules.get("twai_arbclaim") or __import__("twai_arbclaim")


def state(tac):
    s = tac.__dict__.get("_am1")
    if s is None:
        s = tac.__dict__["_am1"] = {"tgt": {}, "mine": set(), "said": set(), "struck": False, "order": None,
                                    "released": set(), "t0": None, "nofoe": None, "scout": None, "side": 1}
    return s


def _say(tac, s, key, text):
    if key not in s["said"]:
        s["said"].add(key)
        tac.log(text)


def kind(tac):
    return (getattr(tac, "battle", None) or {}).get("kind")


def ai_side(tac):
    return (getattr(tac, "battle", None) or {}).get("ai")


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa
        return None


def _is_general(tac, u):
    try:
        return bool(tac.is_general(u))
    except Exception:  # noqa
        return bool(u.get("general"))


def _is_cav(tac, u):
    try:
        return bool(tac.is_cav_unit(u))
    except Exception:  # noqa
        return u.get("kind") == "cav"


def _unseen(st):
    return [u for u in VI.units(None, st) if u.get("side") == "E" and u.get("kind") != "ship" and u.get("men", 0) > 0
            and not u.get("routing") and u.get("visible") is False]


def _may(tac, uid, src, now):
    try:
        return bool(_acl().may_take(tac, uid, src, now, log=True))
    except Exception:  # noqa
        return True


def _claim(tac, s, uid, src, why, now):
    try:
        _acl().write(tac, uid, src, why, now)
    except Exception:  # noqa
        pass
    s["mine_now"].add(uid)


def _release_old(tac, s):
    """Claims of last tick that AM1 did not rewrite this tick are released (the unit is free at once)."""
    for uid in s["mine"] - s["mine_now"]:
        try:
            c = _acl().claim_of(tac, uid)
            if c and c.get("src") in (SRC, SRC_SCOUT):
                _acl().release(tac, uid)
        except Exception:  # noqa
            pass
    s["mine"] = s["mine_now"]


def _in_contact(u, foes, cm):
    p = _pos(u)
    return any(_dist(p, _pos(e)) < cm for e in foes)


def _centre(units):
    if not units:
        return (0.0, 0.0)
    return (sum(u["x"] for u in units) / len(units), sum(u["z"] for u in units) / len(units))


# ---------------------------------------------------------------- column order (ambush.5)

def column(tac, st, foes):
    """(order, axis, normal of line 1, centre, t of the general): non-general units sorted along the long axis of the
    own positions; the line 1 normal points to the main threat (visible enemy men, else the unseen ones)."""
    own = [u for u in tac.own(st)]
    body = [u for u in own if not _is_general(tac, u)]
    c = _centre(own)
    sxx = sum((u["x"] - c[0]) ** 2 for u in own)
    szz = sum((u["z"] - c[1]) ** 2 for u in own)
    sxz = sum((u["x"] - c[0]) * (u["z"] - c[1]) for u in own)
    if sxx + szz < 1.0:
        ax = (1.0, 0.0)
    else:
        ang = 0.5 * math.atan2(2.0 * sxz, sxx - szz)
        ax = (math.cos(ang), math.sin(ang))
    order = sorted(body, key=lambda u: ((u["x"] - c[0]) * ax[0] + (u["z"] - c[1]) * ax[1], u["id"]))
    n = (-ax[1], ax[0])
    threat = [e for e in foes] or [e for e in _unseen(st) if e.get("x") is not None]
    w = sum(float(e.get("men") or 1) * ((e["x"] - c[0]) * n[0] + (e["z"] - c[1]) * n[1]) for e in threat)
    if w < 0:
        n = (-n[0], -n[1])
    return [u["id"] for u in order], ax, n, c


def _setup_lines(tac, st, s, foes):
    order, ax, n, c = column(tac, st, foes)
    spots = {}
    by = st["by_id"]
    for k, uid in enumerate(order):
        u = by[uid]
        t = (u["x"] - c[0]) * ax[0] + (u["z"] - c[1]) * ax[1]
        sgn = 1.0 if k % 2 == 0 else -1.0
        p = (c[0] + ax[0] * t + n[0] * AM1_STEP_M * sgn, c[1] + ax[1] * t + n[1] * AM1_STEP_M * sgn)
        f = (p[0] + n[0] * AM1_FACE_M * sgn, p[1] + n[1] * AM1_FACE_M * sgn)
        spots[uid] = ("AM1 line %d %s" % (1 if sgn > 0 else 2, uid), p, f)
        tac.roles[uid] = "line1" if sgn > 0 else "line2"
    for u in tac.own(st):
        if _is_general(tac, u):
            spots[u["id"]] = ("AM1 general %s" % u["id"], c, (c[0] + n[0] * AM1_FACE_M, c[1] + n[1] * AM1_FACE_M))
    tac.anchor = (c[0], c[1])
    tac.face = (c[0] + n[0] * 300.0, c[1] + n[1] * 300.0)
    s["order"] = spots
    s["n"] = n
    tac.log("AM1: ambushed column into two lines back to back: line 1 %s faces the main threat, line 2 %s the "
            "other side, the general in the middle" % (
                ",".join(order[0::2]) or "-", ",".join(order[1::2]) or "-"))


# ---------------------------------------------------------------- the three rules

def _strike(tac, st, s, foes, used, now):
    cm = _contact()
    out = []
    load = {}
    for uid, tid in s["tgt"].items():
        load[tid] = load.get(tid, 0) + 1
    fid = {e["id"] for e in foes}
    retreating = getattr(tac, "retreating", None) or {}
    n_m = n_all = 0
    for u in tac.own(st):
        uid = u["id"]
        role = _role(tac, u)
        if uid in used or uid in retreating or _is_general(tac, u) or role == "artillery":
            continue
        if role in MISSILE and u.get("ammo") is not None and u["ammo"] <= 0:
            continue
        if _in_contact(u, foes, cm) or not _may(tac, uid, SRC, now):
            continue
        tid = s["tgt"].get(uid)
        if tid not in fid:
            if tid is not None:
                load[tid] = max(0, load.get(tid, 1) - 1)
            p = _pos(u)
            cands = sorted(foes, key=lambda e: (_dist(p, _pos(e)), e["id"]))
            t = next((e for e in cands if load.get(e["id"], 0) < AM1_PER_TARGET), cands[0])
            tid = t["id"]
            s["tgt"][uid] = tid
            load[tid] = load.get(tid, 0) + 1
        if role in MISSILE:
            g = {"name": "AM1 shoot %s" % uid, "units": [uid], "task": "attack", "target": tid,
                 "keep_range_m": AM1_MISSILE_KEEP_M, "on_target_lost": "nearest"}
            n_m += 1
        else:
            g = {"name": "AM1 strike %s" % uid, "units": [uid], "task": "attack", "target": tid, "run": True,
                 "on_target_lost": "nearest"}
        n_all += 1
        out.append(g)
        used.add(uid)
        tac.notes[uid] = "AM1: ambush strike on %s" % tid
        _claim(tac, s, uid, SRC, "ambush strike", now)
    if out and not s["struck"]:
        s["struck"] = True
        tac._ambush_sprung = True   # Claude's ambush role springs at once too (Tactician.ambush_groups)
        tac.log("AM1: ambush strike at once: %d units attack, %d of them missiles" % (n_all, n_m))
    return out


def _hide(tac, st, s, used, now):
    ids = []
    for u in tac.own(st):
        if u["id"] in used or not _may(tac, u["id"], SRC, now):
            continue
        ids.append(u["id"])
        used.add(u["id"])
        tac.notes[u["id"]] = "AM1: waits hidden"
        _claim(tac, s, u["id"], SRC, "ambush waits hidden", now)
    if ids:
        _say(tac, s, "hide", "AM1: the ambushers wait hidden until the enemy is in sight")
        return [{"name": "AM1 hide", "units": ids, "task": "halt"}]
    return []


def _lines(tac, st, s, foes, used, now):
    if s["t0"] is None:
        s["t0"] = now
    if s["order"] is None:
        _setup_lines(tac, st, s, foes)
    cm = _contact()
    if now - s["t0"] > AM1_DEF_HOLD_S:
        _say(tac, s, "hold_end", "AM1: two lines held %d s, the normal field battle leads" % AM1_DEF_HOLD_S)
        return []
    out = []
    by = st["by_id"]
    for uid, (name, p, f) in s["order"].items():
        u = by.get(uid)
        if u is None or uid in s["released"] or uid in used or u["men"] <= 0 or u.get("routing"):
            continue
        if _in_contact(u, foes, cm):
            s["released"].add(uid)
            tac.log("AM1: %s in contact, the engine fights on" % uid)
            continue
        if not _may(tac, uid, SRC, now):
            continue
        out.append({"name": name, "units": [uid], "task": "move", "to": [p[0], p[1]], "shape": "free",
                    "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "face": [f[0], f[1]],
                    "run": _dist(_pos(u), p) > AM1_RUN_M})
        used.add(uid)
        tac.notes[uid] = name
        _claim(tac, s, uid, SRC, "two lines", now)
    return out


def _hidden(tac, st, s, foes, used, now, defence):
    """ambush.6: compact and one scout rider. defence: the two lines are the compact stance (scout only)."""
    out = []
    own = tac.own(st)
    sc = s["scout"]
    if sc is not None and (sc not in st["by_id"] or st["by_id"][sc]["men"] <= 0 or st["by_id"][sc].get("routing")):
        sc = s["scout"] = None
    if sc is None:
        cands = [u for u in own if u["id"] not in used and _is_cav(tac, u) and not _is_general(tac, u)
                 and _role(tac, u) not in ("elephant", "chariot") and _may(tac, u["id"], SRC_SCOUT, now)]
        cands.sort(key=lambda u: (SCOUT_PREF.get(_role(tac, u), 3), u["id"]))
        if cands:
            sc = s["scout"] = cands[0]["id"]
            un = [e for e in _unseen(st) if e.get("x") is not None]
            if un:
                fwd, lat = tac.axes()
                c = _centre([u for u in own if u["id"] != sc])
                w = sum((e["x"] - c[0]) * lat[0] + (e["z"] - c[1]) * lat[1] for e in un)
                s["side"] = 1 if w >= 0 else -1
            tac.log("AM1: no enemy in sight (%d unseen): the army stays compact, %s scouts the %s flank" % (
                len(_unseen(st)), sc, "right" if s["side"] > 0 else "left"))
    rest = [u for u in own if u["id"] != sc]
    c = _centre(rest) if rest else _centre(own)
    fwd, lat = tac.axes()
    if sc is not None and sc not in used and _may(tac, sc, SRC_SCOUT, now):
        u = st["by_id"][sc]
        pt = (c[0] + lat[0] * AM1_SCOUT_SIDE_M * s["side"] + fwd[0] * AM1_SCOUT_FWD_M,
              c[1] + lat[1] * AM1_SCOUT_SIDE_M * s["side"] + fwd[1] * AM1_SCOUT_FWD_M)
        d = _dist(pt, c)
        if d > AM1_SCOUT_MAX_M:
            pt = (c[0] + (pt[0] - c[0]) * AM1_SCOUT_MAX_M / d, c[1] + (pt[1] - c[1]) * AM1_SCOUT_MAX_M / d)
        if _dist(_pos(u), pt) < AM1_SCOUT_SWAP_M:
            s["side"] = -s["side"]
        out.append({"name": "AM1 scout %s" % sc, "units": [sc], "task": "move", "to": [pt[0], pt[1]], "shape": "free",
                    "positions": [{"unit": sc, "x": pt[0], "z": pt[1]}], "run": False})
        used.add(sc)
        tac.notes[sc] = "AM1: scouts the flank"
        _claim(tac, s, sc, SRC_SCOUT, "scout for hidden enemies", now)
    if defence:
        return out
    halt = []
    for u in rest:
        uid = u["id"]
        if uid in used or not _may(tac, uid, SRC, now):
            continue
        p = _pos(u)
        d = _dist(p, c)
        if d > AM1_COMPACT_M:
            k = 0.5 * AM1_COMPACT_M / d
            q = (c[0] + (p[0] - c[0]) * k, c[1] + (p[1] - c[1]) * k)
            out.append({"name": "AM1 compact %s" % uid, "units": [uid], "task": "move", "to": [q[0], q[1]],
                        "shape": "free", "positions": [{"unit": uid, "x": q[0], "z": q[1]}],
                        "face": [q[0] + fwd[0] * AM1_FACE_M, q[1] + fwd[1] * AM1_FACE_M], "run": d > 2 * AM1_COMPACT_M})
        else:
            halt.append(uid)
        used.add(uid)
        tac.notes[uid] = "AM1: compact"
        _claim(tac, s, uid, SRC, "compact, enemies hidden", now)
    if halt:
        out.append({"name": "AM1 compact", "units": halt, "task": "halt"})
    return out


# ---------------------------------------------------------------- hook

def groups(tac, st, foes, used):
    """Tactician.step hook (after DW1, before the lines): AM1 groups; their units join used."""
    if not AM1_ON:
        return []
    k = kind(tac)
    if k != "ambush" and not (AM1_HIDDEN_ALL_FIELD and k in (None, "field")):
        return []
    if st.get("phase") == "deploy" or getattr(tac, "phase", None) in (None, "deploy"):
        return []
    s = state(tac)
    s["mine_now"] = set()
    out = []
    try:
        now = st.get("tick") or 0
        side = ai_side(tac) if k == "ambush" else None
        if k == "ambush" and side not in ("attacker", "defender"):
            _say(tac, s, "unknown", "AM1: ambush, but the side is unknown: the normal field battle leads")
        if foes:
            s["nofoe"] = None
            if s["scout"] is not None:
                tac.log("AM1: enemy in sight, scout %s back to the fight" % s["scout"])
                s["scout"] = None
        elif _unseen(st):
            s["nofoe"] = now if s["nofoe"] is None else s["nofoe"]
        if side == "attacker":
            if foes:
                out += _strike(tac, st, s, foes, used, now)
            elif not s["struck"]:
                out += _hide(tac, st, s, used, now)
        if side == "defender" and s["nofoe"] is not None and now - s["nofoe"] >= AM1_HIDDEN_S:
            out += _hidden(tac, st, s, foes, used, now, defence=True)
        if side == "defender":
            out += _lines(tac, st, s, foes, used, now)
        if side != "defender" and not foes and (side != "attacker" or s["struck"]) and s["nofoe"] is not None \
                and now - s["nofoe"] >= AM1_HIDDEN_S and (k != "ambush" or side == "attacker"):
            out += _hidden(tac, st, s, foes, used, now, defence=False)
    except Exception as ex:  # noqa
        tac.log("AM1 error: %s: %s (the engine leads this tick)" % (type(ex).__name__, ex))
    _release_old(tac, s)
    return out


# ---------------------------------------------------------------- level easy (twai_localplan.step hook)

def local_plan(tac, st):
    """Start plan in Claude's answer format for an ambush battle at level easy, or None (switch off, no ambush, side
    unknown). Attacker: every unit to the strike (posture attack, no reserve). Defender: the two lines of ambush.5."""
    if not AM1_ON or kind(tac) != "ambush" or ai_side(tac) not in ("attacker", "defender"):
        return None
    own = tac.own(st)
    if not own:
        return None
    roles = {}
    if ai_side(tac) == "attacker":
        hs = 0
        for u in sorted(own, key=lambda x: x["id"]):
            r = _role(tac, u)
            if _is_general(tac, u):
                roles[u["id"]] = "general"
            elif r in MISSILE or r == "artillery":
                roles[u["id"]] = "missile"
            elif _is_cav(tac, u):
                roles[u["id"]] = ("hammer_left", "hammer_right")[hs % 2]
                hs += 1
            else:
                roles[u["id"]] = "line1"
        plan = {"intent": "Local plan (ambush, AM1): strike at once with everything, missiles too.",
                "keep_plan": False, "posture": "attack", "min_reserve": 0, "hammer_side": "left"}
    else:
        held = state(tac)["order"]
        if held:   # the two lines already stand (LP1 waited for all_seen): the plan keeps them
            for uid, (name, _p, _f) in held.items():
                roles[uid] = "general" if name.startswith("AM1 general") else (
                    "line1" if name.startswith("AM1 line 1") else "line2")
            c, fc = tuple(tac.anchor), tuple(tac.face)
            d = math.hypot(fc[0] - c[0], fc[1] - c[1])
            n = ((fc[0] - c[0]) / d, (fc[1] - c[1]) / d) if d > 1e-6 else (0.0, 1.0)
        else:
            order, _ax, n, c = column(tac, st, tac.foes(st))
            for k, uid in enumerate(order):
                roles[uid] = "line1" if k % 2 == 0 else "line2"
        for u in own:
            if _is_general(tac, u):
                roles[u["id"]] = "general"
        plan = {"intent": "Local plan (ambush, AM1): the column becomes two lines back to back, line 1 faces the "
                          "main threat, the general in the middle.",
                "keep_plan": False, "posture": "defend", "min_reserve": 0, "hammer_side": "left",
                "anchor": [c[0], c[1]], "face": [c[0] + n[0] * 300.0, c[1] + n[1] * 300.0]}
    plan["roles"] = [{"unit": u, "role": r} for u, r in sorted(roles.items())]
    return plan
