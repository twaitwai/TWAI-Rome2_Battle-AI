"""twai_cmdbait.py - CMD4f (owner go 06.12.): the cavalry bait plan in field battles.

Why: owner idea 06.12.: with cavalry superiority a cavalry formation rides forward to skirmish, lures single enemy
units out with hit and run and destroys them bundled while they are apart from their army. Nothing provoked a chase on
purpose before: CMD4e (twai_cmdharass) throws only under "break the stand-off", LURE1 (twai_lure) waits for a chase by
itself. Reused, not rebuilt: CS1's rider superiority (twai_cavhold.army_ratio_without_general), CMD4e's ride out,
throw and ride back, LURE1's strike on a lured chaser, CMD4a's gangpower value (twai_cmdcav.value).

Board (CMD2, twai_cmdgoal.formation_tasks, the line after CMD4e's task): the formation "cavalry" gets "bait <sector>"
(the board sector that holds the bait target) when all of this holds:
  - the army goal is one of BAIT_GOALS (attack, break the stand-off, hold; never save the army, pursue, win time);
  - its task of this tick is no "cover" (a free enemy rider at a missile rider), no hammer started (tac.hammer_go), no
    CS1 sweep runs (tac._cs1 mode) and the CMD4a group holds (no screen, charge or fall back): the more urgent tasks;
  - CMD4e is on and the formation holds a missile rider with ammunition (json role missile_cav, not the general): the
    baiter. Shock riders alone get no bait (Nachtrag_CMD4f, owner question);
  - the rider superiority without the general (CS1's mode A measure; INF when he has no free rider) is at least
    CMD4F_SUP_R; a running bait keeps on down to CMD4F_SUP_R * twai_cavsweep.CS1_OFF_F;
  - no free enemy riders within CMD4F_RIDER_M of a cavalry member or the target that the cavalry does not beat at
    CMD4a's solo ratio (twai_cmdcav.value under CMD4_SOLO_R): such a group ends the bait at once;
  - a bait target: his visible melee foot (no rider, missile, javelin, artillery, elephant or chariot unit, no spear,
    pike or hoplite unit: LURE1 never strikes those), not in melee, within twai_cmdharass.CMD4E_REACH_M of a baiter and
    among the CMD4F_END_N outermost units of his foot line on either side (order across our axis); the end rank
    first, then the most exposed (farthest from his next unit, LURE1's his_support), then the fewest men. A target
    stays while it qualifies.
Leaders (field step, only while the CMD4a group holds and the fresh published board says "bait"):
  - baiters: CMD4e's sorties (twai_cmdharass) run under "bait" too, on the bait target only (only()); a sortie rides
    back at once when the bait ends (abort());
  - strikers (apply(), end of twai_cmdcav.apply after CMD4e): the shock and melee riders of the cavalry formation on
    their hammer wait (CMD4a candidates, twai_idlerider.candidate) whose wait point or place lies within CMD4E_REACH_M
    of the target ride to the strike point: on the line from the target to their wait point, CMD4F_STRIKE_M from the target
    but no farther than LURE1_ALONE_M + CMD4F_REACH_S x the slowest striker's speed (a chaser lured out of his line is
    then in reach), pulled back toward the wait point until it lies CMD4F_PAD_M beyond the range of every enemy unit
    with missiles. They stay on their wait point (no order: the hammer wait, DD2's and LURE1's idle riders as today)
    when the wait point is nearer the target, his missiles cover the whole way, the way or the point touches a free
    spear (SR1 path and ring), or an enemy unit (not the target, not a LURE1 target) stands within CMD4F_BACK_M of the
    point: his support comes, they withdraw to the own line. Order "Cav group <uid> waits to strike" (CMD4a's move
    with its CH1, ARB and front exemptions);
  - LURE1 (twai_lure): a strike waiter of this tick is a striker (strikers() in pool), a baiter's sortie target is a
    chase signal (chase() in chase_signals); LURE1's own rules decide the strike (lured, ratio, spears, OS1) and end it
    when his support comes within LURE1_END_M; the riders then fall back to the strike point or their wait point;
  - CMD8a (twai_cmdroute through twai_cmdharass.held): a strike waiter is held for the writers ("cavalry").
Safety stays with the existing rules: SV1/SV2/SV3 and ESC1 escapes, CMD4e's rider checks (SAFE_M, ABORT_M), the
general only through CMD4b (CMD4f never orders him), ML1 and LH1 (no line unit follows).
Fix 06.12. (review, switch CMD4F_FIX_ON): the hammer's missile hunt (Tactician.hammer_groups "Hunt <uid>") took a
sortie rider at its forward spot, CMD4e then left it (simulator: the baiter routed at t 191). Now the hunt asks CMD8a
(writer "Hunt", hunt_yields) and a held rider keeps its hammer wait group, so the sortie and the ride back go on;
escapes (SV1, SV2, SV3, ESC1) and routs stay. CMD4e's stand-off sorties also leave JG1 hunters alone (busy_rider).
Logs "CMD4f: bait left on E1.2 (...)", "CMD4f: bait target E1.7 (was E1.2)", "CMD4f: bait ends (...)", "CMD4f: A1.4
waits to strike E1.2 at (x, z), 234 m from it", "CMD4f: A1.4 stays on its wait point (...)"; one line per change; one
"CMD4f error" line per battle. State tac._cmd4f (made when a bait starts). Switch CMD4F_ON (False: board task, CMD4e, LURE1, CMD8a and the
riders exactly as before; default False since the fix seeds, Nachtrag_CMD4f). Never raises. No import of
twai_tactics.
"""
import math
import sys

CMD4F_ON = False           # fix 06.12. (owner "only better"): 20 seeds own alive off/on A 67/55, C 89/56, D 63/57
                           #     (B 56/79): off until a game test shows a gain; True: the bait plan
CMD4F_FIX_ON = True        # fix 06.12. (review): every CMD4e/CMD4f sortie keeps its rider against the hammer
                           #     Hunt (CMD8a ask) and leaves a JG1 hunter alone; False: as before
CMD4F_SUP_R = 2.0          # owner brief: rider superiority without the general (= twai_cavsweep.CS1_SOLO_R)
KU_CMD4F_ON = True         # KU1 fix 15.12.: the rider superiority bar of the gate (and its keep) comes from twai_judge (goal, kind), keep = T - KU1_HYST; False = CMD4F_SUP_R
CMD4F_RIDER_M = 300.0      # guessed, owner to check: free enemy riders this close to a cavalry member or the target
CMD4F_ABORT_R = None       # None: CMD4a's solo ratio (twai_cmdcav.CMD4_SOLO_R 1.5); the cavalry under it ends the bait
CMD4F_END_N = 2            # guessed, owner to check: a target is among this many outermost units of his foot line
CMD4F_STRIKE_M = 250.0     # guessed, owner to check: the strike point lies at most this far from the target ...
CMD4F_REACH_S = 12.0       # ... and so near that the slowest striker reaches a chaser LURE1_ALONE_M out of his line
                           #     within this (about half of twai_cavhold.CH1_WINDOW_S)
CMD4F_PAD_M = 30.0         # guessed, owner to check: the strike point lies this far beyond the range of his missiles
CMD4F_BACK_M = 150.0       # = LURE1_ALONE_M: another enemy unit this close to the strike point: back to the wait point
CMD4F_STEP_M = 10.0        # the strike point is pulled back in steps of this
CMD4F_FRESH_S = 2          # the board may be this old (SPD1 window, as CMD4e)

BAIT_GOALS = ("attack", "break the stand-off", "hold")
SECTORS = ("left", "centre", "right")
TASK = "bait "
WAIT = "waits to strike"
INF = float("inf")


from twai_unitq import mod_get as _mod


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


from twai_unitq import role as _role


from twai_unitq import has_ammo as _ammo


from twai_unitq import alive_visible as _alive


def _r(v):
    return "none" if v is None else "inf" if v == INF else "%.2f" % v


# ---------------------------------------------------------------- memory, log
def _mem(tac, now):
    m = tac.__dict__.get("_cmd4f")
    if not isinstance(m, dict) or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_cmd4f"] = {"tick": None, "on": False, "tgt": None, "sec": None, "why": None, "w": {},
                                      "wt": None, "said": {}, "err": False}
    m["tick"] = now
    return m


def _err(tac, e):
    try:
        m = tac.__dict__.get("_cmd4f")
        if isinstance(m, dict) and m.get("err"):
            return
        if isinstance(m, dict):
            m["err"] = True
        else:   # an error before the first memory of this battle: one line all the same
            tac.__dict__["_cmd4f"] = {"tick": None, "on": False, "tgt": None, "sec": None, "why": None, "w": {},
                                      "wt": None, "said": {}, "err": True}
        tac.log("CMD4f error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _say(tac, m, key, val, text):
    if m["said"].get(key) == val:
        return
    m["said"][key] = val
    tac.log(text)


def _window(tac, now):
    try:
        return _mod("twai_gamespeed").window(tac, CMD4F_FRESH_S, now)
    except Exception:  # noqa: BLE001
        return CMD4F_FRESH_S


def on_task(cav):
    """CMD4e hook (_active): True when the cavalry task is the bait (switch on)."""
    return bool(CMD4F_ON) and str(cav or "").startswith(TASK)


def on_board(tac, now):
    """True when the fresh published board gives the cavalry the bait task."""
    if not CMD4F_ON:
        return False
    b = getattr(tac, "board", None)
    if not isinstance(b, dict) or not isinstance(b.get("goal"), dict) or b.get("tick") is None:
        return False
    if not 0 <= now - b["tick"] <= _window(tac, now):
        return False
    return on_task((b["goal"].get("formations") or {}).get("cavalry"))


def hunts(tac, uid, now):
    """True while uid rides a JG1 hunt on his general (tac._jg1, fresh): a more urgent task than the bait."""
    m = tac.__dict__.get("_jg1")
    if not isinstance(m, dict) or uid not in (m.get("hunts") or {}) or m.get("tick") is None:
        return False
    return 0 <= (now or 0) - m["tick"] <= _window(tac, now or 0)


def busy_rider(tac, uid, now):
    """CMD4e hook (candidates): True for a rider with a more urgent task (a JG1 hunt): under every CMD4e task with
    CMD4F_FIX_ON (owner answer 06.12.), else only under the bait task."""
    return (bool(CMD4F_FIX_ON) or on_board(tac, now)) and hunts(tac, uid, now)


def hunt_yields(tac, uid, now):
    """Tactician.hammer_groups hook (fix 06.12.): the hammer's missile hunt asks CMD8a (writer "Hunt") before it takes
    a hammer rider; the leader's name when a leader holds it (a CMD4e sortie or ride back, a CMD4f strike waiter,
    CMD4a, PU2, a CS1 sweep or loan), else None. Off (CMD4F_FIX_ON False) or an error: None (the hunt as before)."""
    if not CMD4F_FIX_ON:
        return None
    try:
        return _mod("twai_cmdroute").yields(tac, uid, "Hunt", now)
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- board (CMD2)
def baiters(tac, st, ids, now=None):
    """The missile riders with ammunition among ids (json role missile_cav, alive, not routing, not the general, no
    JG1 hunt)."""
    by = st.get("by_id") or {}
    now = st.get("tick") if now is None else now
    out = []
    for uid in ids or ():
        u = by.get(uid)
        if u is not None and (u.get("men") or 0) > 0 and not u.get("routing") and _role(tac, u) == "missile_cav" \
                and _ammo(u) and not tac.is_general(u) and not hunts(tac, uid, now):
            out.append(u)
    return out


def _team(tac, st, ids):
    """The riders among ids (alive, not routing, not the general)."""
    CH = _mod("twai_cavhold")
    by = st.get("by_id") or {}
    return [u for u in (by.get(x) for x in ids or ()) if u is not None and (u.get("men") or 0) > 0
            and not u.get("routing") and CH.rider(tac, u) and not CH._general(tac, u)]


def danger(ctx, team, pts):
    """(ratio, riders) when the free enemy riders within CMD4F_RIDER_M of any point make a group the team does not beat
    at CMD4a's solo ratio (CMD4F_ABORT_R), else None."""
    C4 = _mod("twai_cmdcav")
    near = [f for f in ctx.free if pts and min(_d(_p(f), p) for p in pts) <= CMD4F_RIDER_M]
    if not near:
        return None
    r = C4.value(ctx, team, near)
    need = C4.CMD4_SOLO_R if CMD4F_ABORT_R is None else CMD4F_ABORT_R
    return (r, near) if r < need else None


def _busy(tac, goal, t, now):
    """Why the cavalry has a more urgent task (or the bait may not run), else None."""
    if goal not in BAIT_GOALS:
        return "goal %s" % goal
    if str(t or "").startswith(("cover", "held")):
        return "cavalry task %s" % t
    if any((getattr(tac, "hammer_go", None) or {}).values()):
        return "the hammer started"
    if (tac.__dict__.get("_cs1") or {}).get("mode") is not None:
        return "CS1 sweep runs"
    m4 = tac.__dict__.get("_cmd4")
    if isinstance(m4, dict) and m4.get("state") not in (None, "hold") and _mod("twai_cmdcav")._fresh(m4, now):
        return "CMD4a group %s" % m4["state"]
    if not getattr(_mod("twai_cmdharass"), "CMD4E_ON", False):
        return "CMD4e off"
    return None


def candidates(tac, st, ctx, baits):
    """[(end rank, -exposure, men, id, unit)] of the bait targets (module text), best first."""
    HX, CH, LK, LU = _mod("twai_cmdharass"), _mod("twai_cavhold"), _mod("twai_linekeep"), _mod("twai_lure")
    foot = [e for e in ctx.fight if e.get("kind") != "ship" and not CH.rider(tac, e)]
    if not foot or not baits:
        return []
    try:
        lat = tac.axes()[1]
    except Exception:  # noqa: BLE001
        lat = (1.0, 0.0)
    order = sorted(foot, key=lambda e: (_p(e)[0] * lat[0] + _p(e)[1] * lat[1], e["id"]))
    n = len(order)
    rank = {e["id"]: min(i, n - 1 - i) for i, e in enumerate(order)}
    out = []
    for e in foot:
        if rank[e["id"]] >= CMD4F_END_N or _role(tac, e) in HX.NOT_TARGET or LK.spear_type(tac, e) \
                or CH._general(tac, e) or CH._touch(e, ctx.own):
            continue
        if min(_d(_p(e), _p(b)) for b in baits) > HX.CMD4E_REACH_M:
            continue
        dh = LU.his_support(tac, st, e)[0]
        out.append((rank[e["id"]], -min(dh, 1e6), e.get("men") or 0, e["id"], e))
    out.sort(key=lambda x: x[:4])
    return out


def _sector(board, eid, F):
    for s in SECTORS:
        if eid in (((board.get("sectors") or {}).get(s) or {}).get("enemy") or ()):
            return s
    return ((F or {}).get("sectors") or ["centre"])[0]


def task(tac, st, board, F, goal, t):
    """twai_cmdgoal.formation_tasks hook (the line after CMD4e's): "bait <sector>" for the cavalry formation by the
    module rule, else t. Never raises."""
    if not CMD4F_ON:
        return t
    try:
        return _task(tac, st, board, F, goal, t)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return t


def _get(tac, now):
    """The memory when the bait ran this battle (a new battle starts a fresh one), else None (no new attribute)."""
    m = tac.__dict__.get("_cmd4f")
    return _mem(tac, now) if isinstance(m, dict) else None


def _ku1(tac, st, baits, r0, go, need, old_go=None):
    """W2.1 KU1 shadow: the first bait rider against the nearest enemy rider with the rider superiority and the
    answer of the CMD4f gate (no bait target is chosen yet at this gate). Shadow: changes nothing. KU1 fix 15.12.: live,
    it counts the answer used (KU1's bar) beside the old one (old_go: CMD4F_SUP_R's)."""
    try:
        KU = __import__("twai_judge")
        if KU.KU1_MODE == "off" or not baits:
            return
        CH = _mod("twai_cavhold")
        u = baits[0]
        es = [f for f in tac.foes(st) if CH.rider(tac, f)]
        if es:
            e = min(es, key=lambda f: _d(_p(f), _p(u)))
            KU.record(tac, st, "CMD4F", u, e, KU.kind_of(tac, st, u, e, False, baits), r0, go,
                      go if old_go is None or not KU.is_live(KU_CMD4F_ON) else old_go, need, on=KU_CMD4F_ON)
    except Exception as ex:  # noqa: BLE001
        __import__("twai_diag").swallow(getattr(tac, "log", None), "KU1", ex)


def _task(tac, st, board, F, goal, t):
    if not st or not isinstance(st.get("by_id"), dict):   # no field state: the task as it is
        return t
    now = board.get("tick") if board.get("tick") is not None else (st.get("tick") or 0)
    m = _get(tac, now) or {"on": False, "tgt": None}   # the memory is made when the bait starts
    CH = _mod("twai_cavhold")
    ids = (F or {}).get("members") or []
    why = _busy(tac, goal, t, now)
    baits, e, r0 = [], None, None
    if why is None:
        baits = baiters(tac, st, ids, now)
        if not baits:
            why = "no missile rider with ammunition"
    if why is None:
        r0 = CH.army_ratio_without_general(tac, st)
        need_old = CMD4F_SUP_R * (_mod("twai_cavsweep").CS1_OFF_F if m["on"] else 1.0)
        need = _mod("twai_judge").bar(tac, "rider_rider", keep=bool(m["on"]), old=need_old, on=KU_CMD4F_ON)   # KU1 fix 15.12.
        _ku1(tac, st, baits, r0, r0 >= need, need_old, r0 >= need_old)   # W2.1 / KU1 fix: the answer used
        if r0 < need:
            why = "rider superiority %s without the general under %.2f" % (_r(r0), need)
    if why is None:
        ctx = CH.Ctx(tac, st, {"u": {}})
        cands = candidates(tac, st, ctx, baits)
        pick = next((c for c in cands if c[3] == m.get("tgt")), None) or (cands[0] if cands else None)
        if pick is None:
            why = "no bait target (melee foot at his line ends within %d m)" % _mod("twai_cmdharass").CMD4E_REACH_M
        else:
            e = pick[4]
            team = _team(tac, st, ids)
            dg = danger(ctx, team, [_p(u) for u in team] + [_p(e)])
            if dg is not None:
                why = "stronger rider group %s, ratio %s" % (", ".join(sorted(f["id"] for f in dg[1])), _r(dg[0]))
    if why is not None:
        if m["on"]:
            tac.log("CMD4f: bait ends (%s)" % why)
        m.update(on=False, tgt=None, sec=None, why=why)
        return t
    sec = _sector(board, e["id"], F)
    if not m["on"]:
        m = _mem(tac, now)
        dh = -pick[1]
        tac.log("CMD4f: bait %s on %s (rider superiority %s without the general, needs %.1f; %s from his next unit): "
                "baiters %s" % (sec, e["id"], _r(r0), CMD4F_SUP_R, "%.0f m" % dh if dh < 1e6 else "far",
                                ", ".join(sorted(u["id"] for u in baits))))
    elif m.get("tgt") != e["id"]:
        tac.log("CMD4f: bait target %s (was %s)" % (e["id"], m.get("tgt")))
    m.update(on=True, tgt=e["id"], sec=sec, why=None)
    return TASK + sec


# ---------------------------------------------------------------- hooks of CMD4e, LURE1, CMD8a
def only(tac, targets, now):
    """CMD4e hook (_unit): under the bait task only the bait target is a sortie target; else targets as they are."""
    if not on_board(tac, now):
        return targets
    m = tac.__dict__.get("_cmd4f") or {}
    tgt = m.get("tgt") if m.get("on") else None
    return [e for e in targets if e["id"] == tgt]


def abort(tac, now):
    """CMD4e hook (_unit, a sortie): why it rides back at once (the bait ended on the board), else None."""
    if not on_board(tac, now):
        return None
    m = tac.__dict__.get("_cmd4f")
    if isinstance(m, dict) and not m.get("on"):
        return "bait ends: %s" % (m.get("why") or "-")
    return None


def chase(tac, uid):
    """LURE1 hook (chase_signals): the bait target when uid is a baiter whose sortie went on it, else None."""
    if not CMD4F_ON:
        return None
    m = tac.__dict__.get("_cmd4f")
    if not isinstance(m, dict) or not m.get("on") or not m.get("tgt"):
        return None
    r = ((tac.__dict__.get("_cmd4e") or {}).get("u") or {}).get(uid)
    return m["tgt"] if r and r.get("tgt") == m["tgt"] else None


def strikers(tac, groups, now):
    """LURE1 hook (pool): ids of this tick's strike waiters that still have their wait order."""
    if not CMD4F_ON:
        return []
    m = tac.__dict__.get("_cmd4f")
    if not isinstance(m, dict) or m.get("wt") != now:
        return []
    out = []
    for uid, w in sorted((m.get("w") or {}).items()):
        g = next((x for x in groups or () if uid in (x.get("units") or ())), None)
        if g is not None and g.get("name") == w.get("g"):
            out.append(uid)
    return out


def held(tac, uid, now):
    """CMD8a hook (through twai_cmdharass.held): "CMD4f waits to strike on <E>" for a strike waiter of this tick or the
    last, else None."""
    if not CMD4F_ON:
        return None
    m = tac.__dict__.get("_cmd4f")
    if not isinstance(m, dict) or uid not in (m.get("w") or {}) or m.get("wt") is None:
        return None
    if not 0 <= (now or 0) - m["wt"] <= _window(tac, now or 0):
        return None
    return "CMD4f waits to strike on %s" % m["w"][uid].get("tgt")


# ---------------------------------------------------------------- leader: the strikers
def strike_point(tac, st, ctx, e, slot, riders):
    """(point, key, why): the strike point (module text), or (None, key, why) when the riders stay on their wait
    point."""
    CH, SR, LU, HX = (_mod("twai_cavhold"), _mod("twai_spearring"), _mod("twai_lure"), _mod("twai_cmdharass"))
    E = _p(e)
    L = _d(E, slot)
    v = min(CH._speed(tac, u) for u in riders)
    D = min(CMD4F_STRIKE_M, LU.LURE1_ALONE_M + CMD4F_REACH_S * v)
    if L <= D:
        return None, "near", "its wait point lies %.0f m from %s" % (L, e["id"])
    ux, uz = (slot[0] - E[0]) / L, (slot[1] - E[1]) / L
    shots = []
    for x in ctx.fight:
        r = HX._rng(tac, st, x)
        if r > 0:
            shots.append((_p(x), r + CMD4F_PAD_M))
    k, pt = D, None
    while k < L:
        q = (E[0] + ux * k, E[1] + uz * k)
        if all(_d(q, a) > r for a, r in shots):
            pt = q
            break
        k += CMD4F_STEP_M
    if pt is None:
        return None, "missiles", "his missiles cover the way to %s" % e["id"]
    spears = SR.free_spears(tac, st)
    sp = SR.path_spear(tac, st, slot, pt, spears) or SR.ring(tac, st, pt, 0.0, spears)
    if sp is not None:
        return None, "spear", "free spear %s on the way" % sp["id"]
    lure = set((tac.__dict__.get("_lure1") or {}).get("s") or {})
    near = [x for x in ctx.fight if x["id"] != e["id"] and x["id"] not in lure and _d(_p(x), pt) <= CMD4F_BACK_M]
    if near:
        x = min(near, key=lambda y: (_d(_p(y), pt), y["id"]))
        return None, "support", "his %s %.0f m from the strike point" % (x["id"], _d(_p(x), pt))
    return pt, "ok", ""


def _row(pt, tgt, n):
    """n points at pt, twai_cmdcav.CMD4_SIDE_M apart across the line to the target."""
    side = _mod("twai_cmdcav").CMD4_SIDE_M
    dx, dz = tgt[0] - pt[0], tgt[1] - pt[1]
    L = math.hypot(dx, dz) or 1.0
    dx, dz = dx / L, dz / L
    out = []
    for k in range(n):
        s = 0.0 if k == 0 else side * ((k + 1) // 2) * (1 if k % 2 else -1)
        out.append((pt[0] - dz * s, pt[1] + dx * s))
    return out


def apply(tac, st, groups, foes):
    """End of twai_cmdcav.apply (field step, after CMD4e): the strike waiters of the bait. Never raises."""
    if not CMD4F_ON:
        return
    try:
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _apply(tac, st, groups, foes):
    now = st.get("tick") or 0
    m = _get(tac, now)
    if m is None:   # no bait in this battle yet
        return
    old = m.get("w") or {}
    m["w"], m["wt"] = {}, now
    C4, CH, HX, IR = _mod("twai_cmdcav"), _mod("twai_cavhold"), _mod("twai_cmdharass"), _mod("twai_idlerider")
    m4 = tac.__dict__.get("_cmd4")
    e = None
    if on_board(tac, now) and m.get("on") and isinstance(m4, dict) and m4.get("state") == "hold":
        e = (st.get("by_id") or {}).get(m.get("tgt") or "")
    riders = []
    if _alive(e):
        ctx = CH.Ctx(tac, st, {"u": {}})
        for uid, (u, g, keep) in sorted(C4.candidates(ctx, groups, now).items()):
            if keep or not str((g or {}).get("name") or "").startswith(HX.WAITS) or not IR.candidate(tac, u):
                continue
            slot = tuple(g.get("to") or _p(u))
            if min(_d(slot, _p(e)), _d(_p(u), _p(e))) <= HX.CMD4E_REACH_M:   # the wait point moves with the line
                riders.append((u, slot))
    if not riders:
        for uid in sorted(old):
            _say(tac, m, uid, "back", "CMD4f: %s back on its wait point (%s)" % (
                uid, "bait over" if not _alive(e) else "no longer free"))
        return
    slot = (sum(s[0] for _u, s in riders) / len(riders), sum(s[1] for _u, s in riders) / len(riders))
    pt, key, why = strike_point(tac, st, ctx, e, slot, [u for u, _s in riders])
    if pt is None:
        for u, _s in riders:
            _say(tac, m, u["id"], "stay " + key, "CMD4f: %s stays on its wait point (%s)" % (u["id"], why))
        return
    for (u, _s), p in zip(riders, _row(pt, _p(e), len(riders))):
        uid = u["id"]
        grp = C4._move(tac, u, p, _p(e), WAIT)
        C4._put(groups, {uid: grp})
        m["w"][uid] = {"tgt": e["id"], "pt": [round(p[0], 1), round(p[1], 1)], "g": grp["name"]}
        _say(tac, m, uid, "wait " + e["id"], "CMD4f: %s waits to strike %s at (%.0f, %.0f), %.0f m from it" % (
            uid, e["id"], p[0], p[1], _d(p, _p(e))))
