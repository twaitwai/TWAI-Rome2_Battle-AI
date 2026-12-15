"""twai_defwait.py - DW1: the battle defender waits for the timer (owner rule karte field.5, interview 20.11., 22.11.).

Field battles only (twai_engineposture.is_field); sieges and sea battles never change.
1. Wait: TWAI is the battle defender (tac.battle["ai"] == "defender": at time-out the defender wins) and the posture
   is defend. Then the old rule "Enemy waits, defence becomes attack" (Tactician.update_phase, 120 s at more than
   250 m) is skipped. As attacker or with an unknown side the old rule stays.
2. Re-check: every DW1_RECHECK_S in the hold phase while the posture is defend (any battle side) the F1 power ratio
   (twai_posture.ratio) decides. Default plan (no Claude, or Claude has not answered): attack over
   twai_engineposture.PS1_ATTACK_OVER (1.0); plan from Claude: attack at twai_posture.ATTACK_AT (1.3) or more.
   Only defence to attack, never back. A later engine call that puts the default plan back on defend (F1 on a
   repeated start ask) is turned back to attack here; a quick answer from Claude (twai_quickask) is left alone.
3. Keep away: battle defender, posture defend, the slowest own living land unit runs faster than the fastest living
   enemy land unit (db speed_run) and the map rectangle is known (tac.map_bounds from the terrain map). Then every
   own unit stays at least max(DW1_KEEP_MIN_M, his largest missile range + DW1_KEEP_PAD_M) from the nearest enemy:
   a closer enemy makes the army run away from his centre ("DW1 keep away" group), the anchor moves with it. Target
   points stay DW1_EDGE_M inside the map; when cornered the army slides along the edge (turned directions); when no
   way gains distance the normal defence goes on. It ends when a condition fails.
4. ATR1 (owner 13.12.2026, twai_underfire): when tac._atr1_away is set (the army is worn down at range and too weak to
   attack) the keep away runs for any battle side and without the speed condition, and keeps the distance to his
   SHOOTERS only (living enemy missile units with ammunition, twai_genfire's test), not to his melee units.
Hooks: Tactician.update_phase hold branch (recheck, waits), Tactician.step after DD1 (groups). "DW1 " is in
twai_front2.KEEP_PREFIX, twai_pikes.NO_RECRUIT and twai_arbiter.OWNERS. The module gets tac as an argument
(no import of twai_tactics: no cycle).
"""
import math

import twai_engineposture as PS
import twai_posture as PO

DW1_ON = True             # DW1 switch (owner: new switches on); False = the engine exactly as before
DW1_RECHECK_S = 10        # owner: re-check the power ratio every 10 s while defending
DW1_KEEP_MIN_M = 200.0    # owner: keep at least this far from the nearest enemy ...
DW1_KEEP_PAD_M = 50.0     # ... and his largest missile range plus this
DW1_EXTRA_M = 50.0        # guessed: a keep-away move restores this much more than the keep distance (no jitter)
DW1_EDGE_M = 80.0         # guessed: target points stay this far inside the known map rectangle
DW1_STEP_M = 25.0         # search step of the move length
DW1_MAX_MOVE_M = 400.0    # guessed: the longest single keep-away move
DW1_SLIDE_GAIN_M = 25.0   # guessed: a partial move (cornered) must gain this much distance, else no way is left
DW1_ARRIVE_M = 20.0       # a unit this close to its target point has arrived
DW1_MOVE_MAX_S = 40       # a move is planned again after this long
DW1_SAY_S = 30            # a repeated log line at most this often
TURN_DEG = (0, 20, -20, 40, -40, 60, -60, 90, -90)   # away from him first, then sliding along an edge
GROUP = "DW1 keep away"


def state(tac):
    s = tac.__dict__.get("_dw1")
    if s is None:
        s = tac._dw1 = {"chk": None, "wait_said": False, "active": False, "move": None, "went": None,
                        "last_phase": None, "said": {}}
    return s


def say(tac, s, key, now, text):
    if s["said"].get(key) is None or now - s["said"][key] >= DW1_SAY_S:
        s["said"][key] = now
        tac.log(text)


def field(tac):
    return PS.is_field(tac)


def defender(tac):
    return (getattr(tac, "battle", None) or {}).get("ai") == "defender"


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


def _c(pts):
    pts = list(pts)
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


# ---------------------------------------------------------------- 1. and 2.: update_phase hold branch

def waits(tac, st):
    """True = skip the 120 s rule: battle defender in a field battle with posture defend (the timer works for us)."""
    if not DW1_ON or not field(tac) or not defender(tac) or tac.posture() != "defend":
        return False
    s = state(tac)
    if not s["wait_said"]:
        s["wait_said"] = True
        tac.log("DW1: battle defender, the timer works for us: no attack after 120 s (posture defend)")
    return True


def recheck(tac, st):
    """Every DW1_RECHECK_S while defending: the power ratio may turn defence into attack. True = it did
    (posture attack and phase advance set, as the 120 s rule does)."""
    if not DW1_ON or not field(tac) or tac.plan is None or tac.posture() != "defend":
        return False
    s, now = state(tac), st["tick"]
    if s["chk"] is None or now < s["chk"]:
        s["chk"] = now
        return False
    if now - s["chk"] < DW1_RECHECK_S:
        return False
    s["chk"] = now
    r = PO.ratio(tac, st)
    if r is None:
        return False
    if PO.is_default(tac.plan):
        ok, txt = r > PS.PS1_ATTACK_OVER, "over %.1f (no Claude)" % PS.PS1_ATTACK_OVER
    else:
        ok, txt = r >= PO.ATTACK_AT, "at or over %.1f (plan from Claude)" % PO.ATTACK_AT
    if not ok:
        return False
    tac.log("DW1: power ratio %.2f now %s: defence becomes attack" % (r, txt))
    tac.plan["posture"] = "attack"
    tac.set_phase("advance", st)
    return True


def _guard(tac, st, s):
    """Defence to attack only, never back: after the hold -> advance switch (DW1 or the 120 s rule) the default plan
    keeps attack when the engine (F1 on a repeated start ask) writes defend into it again. The attack intent marks
    the switch; a quick answer from Claude changes only the posture and is left alone."""
    ph, att = tac.phase, PO.intent_of("attack")
    if s["went"] is None and s["last_phase"] == "hold" and ph == "advance" and tac.posture() == "attack":
        s["went"] = st["tick"]
        if PO.is_default(tac.plan):
            tac.plan["intent"] = att
    s["last_phase"] = ph
    if s["went"] is not None and PO.is_default(tac.plan) and tac.posture() == "defend" \
            and tac.plan.get("intent") != att:
        tac.plan["posture"], tac.plan["intent"] = "attack", att
        tac.log("DW1: the default plan was set back to defend after the attack began: attack kept")


# ---------------------------------------------------------------- 3.: keep away (Tactician.step groups)

def _speed(tac, u):
    return (tac.db.get(u["type"]) or {}).get("speed_run") or 0


from twai_unitq import enemy_range as _range   # P2b T05 M3


def keep_m(tac, st):
    """Keep distance: out of his largest missile range plus DW1_KEEP_PAD_M, at least DW1_KEEP_MIN_M."""
    rng = max([_range(tac, e) for e in PO.enemies(tac, st)] + [0.0])
    return max(DW1_KEEP_MIN_M, rng + DW1_KEEP_PAD_M)


def atr1(tac):
    """ATR1 (twai_underfire): the army leaves his missile range."""
    return bool(getattr(tac, "_atr1_away", False))


def shooters(tac, st):
    """ATR1: his living missile units with ammunition (twai_genfire._shooter, the same test as the general's rule)."""
    GF = __import__("twai_genfire")
    return [e for e in PO.enemies(tac, st) if GF._shooter(tac, e)]


def condition(tac, st):
    """(ok, reason when not, (own slowest, his fastest)). All conditions of the keep away. ATR1: reason "ATR1" and no
    battle side or speed condition."""
    if not field(tac):
        return False, "no field battle", None
    if not defender(tac) and not atr1(tac):
        return False, "not the battle defender", None
    if tac.posture() != "defend":
        return False, "posture attack", None
    if getattr(tac, "hopeless", False):
        return False, "battle lost", None
    if getattr(tac, "withdrawn", None):
        return False, "withdraw", None
    if tac.phase in ("engage", "pursuit"):
        return False, "the fight started (phase %s)" % tac.phase, None
    own, his = tac.own(st), PO.enemies(tac, st)
    if not own or not his:
        return False, "no own unit or no enemy left", None
    if atr1(tac):   # ATR1: no speed condition (it keeps away from his shooters, not from his whole army)
        if not getattr(tac, "map_bounds", None):
            return False, "map edge unknown (no terrain map)", None
        return True, "ATR1", None
    so, se = [_speed(tac, u) for u in own], [_speed(tac, e) for e in his]
    if not all(so) or not all(se):
        return False, "a unit without speed data", None
    sp = (min(so), max(se))
    if sp[0] <= sp[1]:
        return False, "a slower own unit or a faster enemy: own slowest %.1f m/s vs his fastest %.1f m/s" % sp, sp
    if not getattr(tac, "map_bounds", None):
        return False, "map edge unknown (no terrain map)", sp
    return True, "", sp


def clamp(tac, p):
    x0, x1, z0, z1 = tac.map_bounds
    m = DW1_EDGE_M
    cx, cz = (x0 + x1) / 2.0, (z0 + z1) / 2.0
    lo_x, hi_x = min(x0 + m, cx), max(x1 - m, cx)
    lo_z, hi_z = min(z0 + m, cz), max(z1 - m, cz)
    return (min(max(p[0], lo_x), hi_x), min(max(p[1], lo_z), hi_z))


def _min_d(pts, foes):
    return min(min(_d(p, _p(e)) for e in foes) for p in pts)


def plan_move(tac, mine, foes, keep):
    """Target points {uid: (x, z)} that restore keep + DW1_EXTRA_M inside the map, or the best partial move along
    the edge that gains DW1_SLIDE_GAIN_M; None when no way is left. A way that brings any unit closer to him than
    now on its straight path (sampled every DW1_STEP_M) ends there."""
    mc, ec = _c(_p(u) for u in mine), _c(_p(e) for e in foes)
    now_d = _min_d([_p(u) for u in mine], foes)
    ax, az = mc[0] - ec[0], mc[1] - ec[1]
    if math.hypot(ax, az) < 1e-6:
        fwd, _ = tac.axes()
        ax, az = -fwd[0], -fwd[1]
    base = math.atan2(ax, az)
    best = None
    for turn in TURN_DEG:
        a = base + math.radians(turn)
        dx, dz = math.sin(a), math.cos(a)
        n = 1
        while n * DW1_STEP_M <= DW1_MAX_MOVE_M:
            L = n * DW1_STEP_M
            tg = {u["id"]: clamp(tac, (u["x"] + dx * L, u["z"] + dz * L)) for u in mine}
            md = _min_d(tg.values(), foes)
            if md < now_d - 1.0:
                break   # this way runs past him (closer than now): never through his army
            if md >= keep + DW1_EXTRA_M:
                return tg, md
            if best is None or md > best[1] + 1e-6:
                best = (tg, md)
            n += 1
    if best is not None and best[1] >= now_d + DW1_SLIDE_GAIN_M:
        return best
    return None


def _group(tac, mv, ids):
    pos = [{"unit": uid, "x": mv["pos"][uid][0], "z": mv["pos"][uid][1]} for uid in ids]
    for uid in ids:
        tac.notes[uid] = "DW1: keeps away from the enemy until the timer ends"
    to = _c(mv["pos"][uid] for uid in ids)
    return {"name": GROUP, "units": list(ids), "task": "move", "to": [to[0], to[1]], "shape": "free",
            "face": [mv["face"][0], mv["face"][1]], "positions": pos, "run": True}


def _keep(tac, st, s, foes, used):
    now = st["tick"]
    gone = set(getattr(tac, "withdrawn", None) or ())
    mine = [u for u in tac.own(st) if u["id"] not in used and u["id"] not in gone]
    if not mine or not foes:
        s["move"] = None
        return []
    keep = keep_m(tac, st)
    mv = s["move"]
    if mv:
        ids = [u["id"] for u in mine if u["id"] in mv["pos"]]
        done = not ids or now - mv["t"] >= DW1_MOVE_MAX_S or all(
            _d(_p(st["by_id"][uid]), mv["pos"][uid]) <= DW1_ARRIVE_M for uid in ids)
        if not done and _min_d([mv["pos"][uid] for uid in ids], foes) >= keep:
            used |= set(ids)
            return [_group(tac, mv, ids)]
        s["move"] = None
    near = _min_d([_p(u) for u in mine], foes)
    if near >= keep:
        return []
    got = plan_move(tac, mine, foes, keep)
    if got is None:
        say(tac, s, "noway", now, "DW1: no way left inside the map (enemy %.0f m close, keep %.0f m): the normal "
                                  "defence goes on" % (near, keep))
        return []
    tg, md = got
    mc = _c(_p(u) for u in mine)
    tc = _c(tg.values())
    v = (tc[0] - mc[0], tc[1] - mc[1])
    if tac.anchor is not None:   # the line holds where the army goes (no walk back to the old anchor)
        tac.anchor = clamp(tac, (tac.anchor[0] + v[0], tac.anchor[1] + v[1]))
    if tac.face is not None:
        tac.face = (tac.face[0] + v[0], tac.face[1] + v[1])
    ec = _c(_p(e) for e in foes)
    s["move"] = {"t": now, "pos": tg, "face": ec}
    say(tac, s, "move", now, "DW1: enemy %.0f m close (keep %.0f m): the army runs %.0f m away (then %.0f m)" % (
        near, keep, math.hypot(v[0], v[1]), md))
    ids = [u["id"] for u in mine]
    used |= set(ids)
    return [_group(tac, s["move"], ids)]


def groups(tac, st, foes, used):
    """Tactician.step hook (field, after DD1): the "DW1 keep away" group; its units join used."""
    if not DW1_ON or not field(tac) or st.get("phase") == "deploy" or tac.phase in (None, "deploy"):
        return []
    s = state(tac)
    try:
        _guard(tac, st, s)
        ok, why, sp = condition(tac, st)
        if not ok:
            if s["active"]:
                s["active"], s["move"] = False, None
                tac.log("DW1: keep away ends (%s)" % why)
            elif sp is not None and why.startswith("map edge") and not s["said"].get("nomap"):
                s["said"]["nomap"] = st["tick"]
                tac.log("DW1: all own units faster (slowest %.1f m/s vs his fastest %.1f m/s), but the %s: no keep "
                        "away, the normal defence goes on" % (sp[0], sp[1], why))
            return []
        if why == "ATR1":   # ATR1: the distance to his shooters only
            fs = shooters(tac, st)
            if not s["active"]:
                s["active"] = True
                tac.log("DW1 (ATR1): the army keeps %.0f m from his shooters (%s)" % (
                    keep_m(tac, st), ", ".join(sorted(e["id"] for e in fs)) or "none known"))
            return _keep(tac, st, s, fs, used) if fs else []
        if not s["active"]:
            s["active"] = True
            tac.log("DW1: all own units faster (slowest %.1f m/s vs his fastest %.1f m/s): keeps %.0f m away until "
                    "the timer ends" % (sp[0], sp[1], keep_m(tac, st)))
        return _keep(tac, st, s, foes, used)
    except Exception as ex:  # noqa
        say(tac, s, "err", st.get("tick") or 0, "DW1: failed (%s: %s), the engine leads this tick" % (
            type(ex).__name__, ex))
        return []
