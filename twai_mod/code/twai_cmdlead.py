"""twai_cmdlead.py - CMD6b (Plan_CMD6b.md, owner delegated 24.11.): the line 1 leader. One target owner per line 1
unit per tick, and the line 1 stances advance, hold, close up and refuse by the sector goal.

Why: test_twai_tactics seed 1, A1.7 flipped E1.8/E1.3 at ticks 198 to 204: the pairing (PR1/PG1) wrote tac.assign by
distance, LH1 refused that pair later in the same late pass and attacked its lane enemy, but never told tac.assign, so
the next tick started from the refused pair. Game test 20261123_200448 battle 1: 359 s without contact under "break the
stand-off", only the pike block moved.

Hook: settle(tac, st, groups, foes) in Tactician.step right after CMD.update (every group writer and every CMD1
extension done, before the 5 m rounding and the signature). Active only in a field battle, phases advance and engage,
a CMD1 board of this tick with a CMD2 goal that is not "save the army" or "pursue".
Decision (once per tick at the top of settle, the point of a last CMD1 extension): one stance per sector with own line
1 (twai_cmdgoal._line1_in), first rule wins:
  refuse   CMD5c answer "refuse" in board["big"]["sectors"][s] (read defensively: absent until CMD5c exists).
  hold     army goal "win time", or a weak sector (CMD2 task hold or delay, cls_stable weak, contact: CMD6a "weak").
  advance  army goal "break the stand-off" held CMD6B_SO_S; ends with the goal, or after CMD6B_ADV_MAX_S without line 1
           contact (log, back to pin until the goal changes).
  close    before line 1 contact: a gap of CMD6B_GAP_M or more between two line 1 neighbours (CMD3 formula: lateral
           centre distance minus half widths, twai_linekeep.width), the outer one (farther from the line centre) in s.
  pin      everything else: the engine as before.
  Hysteresis: a new stance is used after CMD6B_STANCE_S (advance: counted from the goal change, so it starts at goal
  plus CMD6B_SO_S), a used one is kept at least CMD6B_KEEP_S; inactive clears at once.
  board["line1"] = {"stance": {s: stance}, "why": {s: text}}; memory tac._cmd6b (stances with since, candidates, the
  book, close shifts, said keys, the snapshot the hooks read).
Moves (only line writer groups, names "Line 1..." and "Pair ..."; never a CO1 halt, an LF1 pull back or a PKW1 wall
wait; never a unit in melee or held (CMD5 loan, BF1 unit set, CMD2b held marker); the unit leaves a multi-unit group for
a single-unit "Line 1 CMD6b <uid>" group). The late pass ran before settle, so settle keeps the CO1 depth rule itself:
  advance, task pin or break: a line 1 unit outside the PKW1 block (block_ids) and level with the block front (the wall
  line, twai_pikewall.block_line; at most CMD6B_LEVEL_M behind it) attacks the enemy foot in its lane
  (twai_pairfront.lane_enemy), walking; one farther behind walks up level first; one more than the CO1 lead ahead
  (CO1_AHEAD_S of the block's walk) stands. The block stays with SO1/BA1, PKW1 and BA2.
  advance, other tasks (hold, delay): the unit walks level with the block front, at most to CMD6B_WING_M from its lane
  enemy foot, and stands there.
  close: the outer neighbour's point (its writer's slot) moves laterally towards the inner one by min(gap - 5,
  CMD6B_CLOSE_MAX_M) per CMD6B_CLOSE_S; the shift stays until line 1 contact (no snap back). Never a block member.
  refuse: a unit out of melee walks to CMD6B_REFUSE_M behind the line depth (median of line 1), CMD6B_REFUSE_IN_M
  towards the line centre; engaged units stay. Hold rules (leash, lane) on top.
Commit (owner rule, after the moves): a line 1 unit (twai_pairfront.line_units) in a group of another writer (exit,
emergency, directive, PT1, BF1, CMD5 loan, SU1, H4, CMD4, ESC1, SW1, ...) belongs to that writer: its book row is
dropped and tac.assign is untouched. In a line writer attack group on a living enemy foot unit the last line writer
owns the target (LH1's lane refusal beats PKW1's pick): it goes into tac.assign (since kept when unchanged), so PR1/PG1
and PKW1 start the next tick from the ordered target. Halts, waits and moves (pace) keep the book row and put it back
into tac.assign when the pairing dropped or changed it, unless its target is dead, blocked or LH1's dropped bait.
Hooks (read the snapshot of the last tick, at most CMD6B_FRESH_S old or, by the SPD1 window, the last two Python steps;
they return their input when it is missing or the switch is off; never raise):
  leash_m  twai_lineintact._leash: CMD6B_LEASH_M instead of LH_LEASH_M in a hold or refuse sector.
  lane_ok  twai_lineintact._pick: no lane enemy beyond CMD6B_FAR_M in a hold or refuse sector (the unit waits for him).
  stance   twai_cmdline.bf1_line1_ok: no new BF1 flanker from a refused sector.
  held     the line 1 leader's book row of a unit (for a later CMD8 gate, not wired).
Log "CMD6b: ..." one line per key per CMD6B_SAY_S, one "CMD6b error" line ever. No import of twai_tactics.
Switch CMD6B_ON (False: every hook returns its input, the engine as before).
SO1 fix 15.12. (owner 15.12., scene bank Mixes_1412 finding 1, switch CMD6B_ALL_ON): after the first clash of the main
lines (twai_standoff.met) the advance stance means the WHOLE line 1 goes at the enemy line, whatever the sector task:
  _advance: every non-block unit attacks the enemy foot in its lane, else the nearest enemy foot (no hold, delay or
  watch "stand level"), without the "level with the block" wait (the CO1 lead rule keeps the line together).
  The pike block advances as one: the stance asks BA1 for one block attack directive (twai_defattack._block_attack,
  every SO1_REPEAT_S, none while a block member is in contact), the PKW1 wall follows its directive.
  advancing(tac, uid): the unit is a line 1 foot unit in an advance sector and not in melee. The holders that kept such
  a unit out of the line ask it and yield (they write no group, so the unit stays a line writer's and the moves above
  reach it): SP3b (twai_wingguard free), BF1 (twai_bindfirst _free), CO1 waits (twai_formation co2_free). LH1b already
  hands the unit back to a "Line 1 LH1" group. Plan tasks (PT1), Claude directives, SW1, ESC1, F5, H2 and the GE4
  escort are explicit or fight orders and stay. Before the first clash and with the switch off: exactly as before."""
from twai_unitq import sector_of_units   # P2b T15 M5
import sys

CMD6B_ON = True             # owner 17.11.: new switches on
CMD6B_ALL_ON = True         # SO1 fix 15.12. (owner 15.12.): after the first clash "break the stand-off" advances the WHOLE line 1
CMD6B_SO_S = 15             # "break the stand-off" held this long: the wings advance (SO1's first push had its chance)
CMD6B_ADV_MAX_S = 90        # an advance without line 1 contact ends after this long (back to pin)
CMD6B_WING_M = 60.0         # a hold or delay wing stops this far from its lane enemy foot
CMD6B_LEVEL_M = 10.0        # guessed: a wing this far behind the block front is still level with it
CMD6B_LEASH_M = 8.0         # LH1 bait leash in hold (instead of LH_LEASH_M 15 m)
CMD6B_FAR_M = 30.0          # in hold no lane enemy farther than this (the unit waits for him)
CMD6B_GAP_M = 15.0          # a gap between line 1 neighbours from this before contact is closed
CMD6B_CLOSE_S = 5           # the outer neighbour moves its point once per this many seconds ...
CMD6B_CLOSE_MAX_M = 10.0    # ... by min(gap - 5, this)
CMD6B_REFUSE_M = 30.0       # refuse: out-of-melee units step back this far behind the line depth ...
CMD6B_REFUSE_IN_M = 10.0    # ... their point this far towards the line centre
CMD6B_STANCE_S = 5          # a new stance must hold this long ...
CMD6B_KEEP_S = 15           # ... a used stance is kept at least this long
CMD6B_SAY_S = 30            # one log line per key per this many seconds
CMD6B_FRESH_S = 2           # the snapshot may be this old (CMD6a rule), at fast forward the last 2 steps (SPD1)

SECTORS = ("left", "centre", "right")
OFF_GOALS = ("save the army", "pursue")
WEAK_TASKS = ("hold", "delay")
FLANK_TASKS = ("pin", "break")
PHASES = ("advance", "engage")
WRITERS = ("Line 1", "Pair")   # the line writers' group names (PR1, PKW1, LH1, LC1, CO1, LF1, BO2, the pairing, CMD6b)
KEEP = ("Line 1 CO1 waits", "Line 1 LF1 back", "Line 1 pike wall waits")   # halts and pull backs: line and front kept
HOLDS = ("hold", "refuse")    # stances with the hold rules (leash, lane)
NAME = "Line 1 CMD6b %s"
INF = float("inf")


from twai_unitq import mod_get as _mod


from twai_linebook import _lk   # P2b T15 M7
from twai_unitq import err_flag as _err_flag   # P2b B err
from twai_unitq import say_every as _say_every   # P2b B say


def _err(tac, e):
    _err_flag(tac, "_cmd6berr", "CMD6b error: %s: %s", e)


def _mem(tac, now):
    m = tac.__dict__.get("_cmd6b")
    if not isinstance(m, dict) or "book" not in m or (m.get("tick") is not None and now < m["tick"]):
        m = tac.__dict__["_cmd6b"] = {"tick": None, "stance": {}, "cand": {}, "book": {}, "said": {},
                                      "goal": [None, None], "adv": None, "adv_end": False, "close": {},
                                      "snap": None, "field": None}
    return m


def _say(tac, m, key, now, text):
    _say_every(tac, m, key, now, "CMD6b: " + text, CMD6B_SAY_S)


def _clear(m):
    m["stance"], m["cand"], m["close"], m["book"], m["snap"] = {}, {}, {}, {}, None
    m["adv"], m["adv_end"] = None, False


def _frame(tac):
    fwd, lat = _lk().axes(tac)
    return tuple(getattr(tac, "anchor", None) or (0.0, 0.0)), fwd, lat


from twai_unitq import lat_of as _lat   # P2b T15 M6


from twai_unitq import dot2 as _dep   # P2b T07 s8


def _median(v):
    v = sorted(v)
    n = len(v)
    return (v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])) if n else 0.0


def _active(tac, st, now):
    """The CMD2 goal when the leader works this tick (fresh board, field battle, phase advance or engage), else None."""
    board = getattr(tac, "board", None)
    if not isinstance(board, dict) or board.get("tick") != now:
        return None, None
    goal = board.get("goal")
    if not isinstance(goal, dict) or goal.get("army") in OFF_GOALS or getattr(tac, "phase", None) not in PHASES:
        return None, None
    if not _mod("twai_command").field(tac) or not _lk().gate(tac, st):
        return None, None
    return board, goal


# ---------------------------------------------------------------- decision (once per tick)
def _gaps(tac, line):
    """{outer uid: (sign towards the inner one, gap m, inner uid)} for line 1 neighbours CMD6B_GAP_M or more apart."""
    LK = _lk()
    a, _fwd, lat = _frame(tac)
    lt = sorted((_lat(LK.p_(u), a, lat), u["id"], u) for u in line if not u.get("routing"))
    out = {}
    if len(lt) < 2:
        return out
    c = sum(x[0] for x in lt) / float(len(lt))
    for (la, ia, ua), (lb, ib, ub) in zip(lt, lt[1:]):
        gap = (lb - la) - 0.5 * (LK.width(ua) + LK.width(ub))
        if gap < CMD6B_GAP_M:
            continue
        if abs(la - c) > abs(lb - c):
            out[ia] = (1.0, gap, ib)
        else:
            out[ib] = (-1.0, gap, ia)
    return out


def _all(tac):
    """SO1 fix 15.12.: the whole line 1 advance applies (switch on, the first clash of the main lines has happened).
    GT-ATT-1812b (SO1F): also while the line stands under his missile fire (twai_standoff.fire): no wait for a clash."""
    if not CMD6B_ALL_ON:
        return False
    try:
        SO = _mod("twai_standoff")
        return bool(SO.met(tac) or SO.fire(tac))
    except Exception:  # noqa: BLE001
        return False


def _decide(tac, st, board, goal, m, now, line, foes):
    CG = _mod("twai_cmdgoal")
    secs, forms = board.get("sectors") or {}, board.get("formations") or {}
    tasks = goal.get("sectors") or {}
    army = goal.get("army")
    if m["goal"][0] != army:
        m["goal"] = [army, now]
        m["adv"], m["adv_end"] = None, False
    LK = _lk()
    contact = bool((forms.get("line1") or {}).get("contact")) or any(LK.melee(u, foes) for u in line)
    so = army == "break the stand-off" and now - m["goal"][1] >= CMD6B_SO_S and not m["adv_end"]
    if so:
        if m["adv"] is None:
            m["adv"] = now
        elif not contact and now - m["adv"] >= CMD6B_ADV_MAX_S:
            m["adv_end"], so = True, False
            _say(tac, m, ("advance", "end"), now, "advance ends: %d s without contact, line 1 back to pin" % (
                now - m["adv"]))
    sec = sector_of_units(secs, SECTORS)   # P2b T15 M5
    big = (board.get("big") or {}).get("sectors") if isinstance(board.get("big"), dict) else None
    big = big if isinstance(big, dict) else {}
    close = {} if contact else _gaps(tac, line)
    raw = {}
    for s in SECTORS:
        if not CG._line1_in(board, s):
            continue
        S = secs.get(s) or {}
        ans = big.get(s)
        ans = ans.get("answer") if isinstance(ans, dict) else ans
        if ans == "refuse":
            raw[s] = ("refuse", "CMD5c refuses %s" % s)
        elif army == "win time":
            raw[s] = ("hold", "win time")
        elif tasks.get(s) in WEAK_TASKS and S.get("cls_stable") == "weak" and S.get("contact"):
            raw[s] = ("hold", "%s, weak %s, contact %d" % (tasks.get(s), S.get("ratio"), S.get("contact") or 0))
        elif so:
            raw[s] = ("advance", "break the stand-off %d s, task %s" % (now - m["goal"][1], tasks.get(s)))
        elif any(sec.get(x) == s for x in close):
            raw[s] = ("close", "gap %s" % ", ".join("%s %d m" % (x, round(v[1])) for x, v in sorted(close.items())
                                                    if sec.get(x) == s))
        else:
            raw[s] = ("pin", tasks.get(s) or "-")
    stance = {}
    for s in SECTORS:
        if s not in raw:
            m["stance"].pop(s, None)
            m["cand"].pop(s, None)
            continue
        r = raw[s][0]
        used, since = m["stance"].get(s) or ("pin", -INF)
        if r == used:
            m["cand"].pop(s, None)
        else:
            c = m["cand"].get(s)
            if c is None or c[0] != r:
                c = m["cand"][s] = [r, m["goal"][1] if r == "advance" else now]
            if now - c[1] >= CMD6B_STANCE_S and now - since >= CMD6B_KEEP_S:
                used, since = r, now
                m["cand"].pop(s, None)
                _say(tac, m, ("stance", s, r), now, "%s %s (%s)" % (s, r, raw[s][1]))
        m["stance"][s] = [used, since]
        stance[s] = used
    held = {h[0] for f in ("line1", "line2", "reserve") for h in ((forms.get(f) or {}).get("held") or ())}
    snap = {"tick": now, "line1": {"stance": stance, "why": {s: raw[s][1] for s in raw}}, "sec": sec,
            "contact": contact, "close": close, "tasks": dict(tasks), "held": held}
    if _all(tac):   # SO1 fix 15.12.: the holders' yield asks for the line, the melee units and the switch state
        snap["all"] = True
        snap["line"] = {u["id"] for u in line}
        snap["melee"] = {u["id"] for u in line if LK.melee(u, foes)}
    board["line1"] = snap["line1"]
    return snap


from twai_unitq import held as _held


# ---------------------------------------------------------------- moves (advance, close, refuse)
def _group(groups, uid):
    return next(((i, g) for i, g in enumerate(groups) if uid in (g.get("units") or [])), (None, None))


def _move(uid, x, z, fwd):
    return {"name": NAME % uid, "units": [uid], "task": "move", "shape": "free", "to": [x, z],
            "positions": [{"unit": uid, "x": x, "z": z}], "face": [x + fwd[0] * 300.0, z + fwd[1] * 300.0],
            "run": False}


def _at(a, fwd, lat, lo, depth):
    t0 = _dep(a, fwd)
    return a[0] + lat[0] * lo + fwd[0] * (depth - t0), a[1] + lat[1] * lo + fwd[1] * (depth - t0)


def _point(g, uid, st):
    """The writer's point of uid in its move group (free position or executor slot), else None."""
    for q in g.get("positions") or []:
        if q.get("unit") == uid:
            return float(q["x"]), float(q["z"])
    if g.get("task") == "move":
        sl = _lk().slots(g, st)
        if uid in sl:
            return float(sl[uid][0]), float(sl[uid][1])
    return None


def _walk(tac, u):
    try:
        return _mod("twai_formation")._walk(tac, u)
    except Exception:  # noqa: BLE001
        return None


def _nearest_foot(tac, u, foes):
    """SO1 fix 15.12.: the nearest enemy foot unit (main line foot first) when no enemy stands in the lane, else None."""
    LK = _lk()
    ff = [e for e in _mod("twai_pairfront").foot_foes(tac, foes) if not e.get("routing")]
    ff = [e for e in ff if not LK.is_missile_unit(tac, e)] or ff
    return min(ff, key=lambda e: (LK.d_(LK.p_(u), LK.p_(e)), e["id"])) if ff else None


def _advance(tac, st, m, snap, ctx, u, g, foes):
    uid, LK = u["id"], _lk()
    if uid in ctx["blk"]:
        return None, None   # the block stays with SO1/BA1, PKW1 and BA2
    a, fwd, lat = ctx["frame"]
    front, walk = ctx["front"]
    walk = walk or _walk(tac, u)
    lead = getattr(_mod("twai_formation"), "CO1_AHEAD_S", 10.0) * walk if walk else CMD6B_LEVEL_M
    du, lo = ctx["prog"][uid], ctx["slot"](u)
    e = _mod("twai_pairfront").lane_enemy(tac, u, foes)
    task = snap["tasks"].get(snap["sec"].get(uid))
    whole = bool(snap.get("all"))   # SO1 fix 15.12.: the whole line 1 attacks, whatever the sector task
    if whole and e is None:
        e = _nearest_foot(tac, u, foes)
    if task in FLANK_TASKS or whole:
        if du - front > lead:   # CO1 depth rule: never more than the CO1 lead ahead of the block front
            far = [LK.p_(u)[0] + fwd[0] * 2000.0, LK.p_(u)[1] + fwd[1] * 2000.0]
            return {"name": NAME % uid, "units": [uid], "task": "halt", "pure": True, "face": far}, \
                "waits for the block (%d m ahead)" % round(du - front)
        if e is not None and (whole or du >= front - CMD6B_LEVEL_M):
            out = {"name": NAME % uid, "units": [uid], "task": "attack", "target": e["id"], "run": False,
                   "on_target_lost": "halt"}
            if g.get("melee"):
                out["melee"] = g["melee"]
            return out, "advances on %s (%s)" % (e["id"], task)
        x, z = _at(a, fwd, lat, lo, max(du, front))
        return _move(uid, x, z, fwd), "walks up level with the block"
    stop = front if e is None else min(front, LK.dot(LK.p_(e), fwd) - CMD6B_WING_M)
    x, z = _at(a, fwd, lat, lo, stop)
    return _move(uid, x, z, fwd), "stands level with the block (%s, %s)" % (
        task, ("%d m from %s" % (round(LK.dot(LK.p_(e), fwd) - stop), e["id"])) if e is not None else "no lane enemy")


def _close(tac, st, m, snap, ctx, u, g, now, grow):
    uid = u["id"]
    if snap["contact"] or uid in ctx["blk"]:
        return None, None
    c = m["close"].get(uid)
    if grow and uid in snap["close"]:   # the sector's stance is close: the point moves (the shift stays in pin)
        sign, gap, inner = snap["close"][uid]
        if c is None:   # [shift, last step, cap]: never more than the first gap minus 5 m (no overshoot while the
            c = m["close"][uid] = [0.0, None, gap - 5.0]   # unit still walks to its last point)
        if (c[1] is None or now - c[1] >= CMD6B_CLOSE_S) and abs(c[0]) < c[2]:
            c[0] = sign * min(abs(c[0]) + min(gap - 5.0, CMD6B_CLOSE_MAX_M), c[2])
            c[1] = now
            _say(tac, m, ("close", uid), now, "%s closes a %d m gap to %s (point %+d m)" % (
                uid, round(gap), inner, round(c[0])))
    if not c or not c[0]:
        return None, None
    p = _point(g, uid, st)
    if p is None:
        return None, None
    a, fwd, lat = ctx["frame"]
    return _move(uid, p[0] + lat[0] * c[0], p[1] + lat[1] * c[0], fwd), None


def _refuse(tac, st, m, snap, ctx, u, g):
    a, fwd, lat = ctx["frame"]
    lo = ctx["slot"](u)
    lo += max(-CMD6B_REFUSE_IN_M, min(CMD6B_REFUSE_IN_M, ctx["centre"] - lo))
    x, z = _at(a, fwd, lat, lo, ctx["med"] - CMD6B_REFUSE_M)
    return _move(u["id"], x, z, fwd), "steps back %d m (refuse)" % round(CMD6B_REFUSE_M)


def _moves(tac, st, groups, foes, m, snap, line, now):
    LK = _lk()
    if not line:
        return
    a, fwd, lat = _frame(tac)
    PW = _mod("twai_pikewall")
    prog = {u["id"]: _dep(LK.p_(u), fwd) for u in line}
    med = _median(prog.values())
    place = (tac.__dict__.get("_pr1") or {}).get("place") or {}

    def slot(u):
        p = place.get(u["id"])
        return _lat(p if p else LK.p_(u), a, lat)
    bl = PW.block_line(tac, st)
    ctx = {"frame": (a, fwd, lat), "blk": set(PW.block_ids(tac, st)), "prog": prog, "med": med, "slot": slot,
           "front": (bl[0], bl[1]) if bl else (med, None),
           "centre": sum(_lat(LK.p_(u), a, lat) for u in line) / float(len(line))}
    if snap["contact"]:
        m["close"] = {}
    for u in sorted(line, key=lambda x: x["id"]):
        uid = u["id"]
        stn = snap["line1"]["stance"].get(snap["sec"].get(uid))
        if stn not in ("advance", "refuse") and uid not in m["close"] and uid not in snap["close"]:
            continue
        i, g = _group(groups, uid)
        name = str((g or {}).get("name") or "")
        if g is None or not name.startswith(WRITERS) or name.startswith(KEEP):
            continue
        if LK.melee(u, foes) or _held(tac, snap, uid):
            continue
        if stn == "advance":
            new, why = _advance(tac, st, m, snap, ctx, u, g, foes)
        elif stn == "refuse":   # fix 24.11.: a pike block member never steps back (phalanx timing, owner rule)
            new, why = (None, None) if uid in ctx["blk"] else _refuse(tac, st, m, snap, ctx, u, g)
        elif stn in ("close", "pin"):
            new, why = _close(tac, st, m, snap, ctx, u, g, now, stn == "close")
        else:
            new, why = None, None
        if new is None:
            continue
        LK.put(groups, uid, new, at=i)
        if why:
            LK.note(tac, uid, "CMD6b: " + why)
            _say(tac, m, ("move", uid, why.split(" ")[0]), now, "%s %s" % (uid, why))


# ---------------------------------------------------------------- commit (one owner per line 1 unit)
from twai_linebook import _live   # P2b T15 M7


def _commit(tac, st, groups, foes, m, line, now):
    LK = _lk()
    by = st.get("by_id") or {}
    gof = LK.group_of(groups)
    assign = tac.assign
    ids = {u["id"] for u in line}
    for uid in [x for x in m["book"] if x not in ids]:
        m["book"].pop(uid)   # left line 1 (retreat, rout, no block member any more)
    for u in line:
        uid = u["id"]
        g = gof.get(uid)
        name = str((g or {}).get("name") or "")
        if g is None or not name.startswith(WRITERS):
            m["book"].pop(uid, None)   # rule 1: another writer owns the unit, tac.assign stays its business
            continue
        cur = assign.get(uid)
        if name.startswith(KEEP) or g.get("task") != "attack":   # halts, waits and moves (pace): no target change,
            row = m["book"].get(uid)                              # the unit keeps its book row
            if row is None:
                continue
            drop = ((tac.__dict__.get("_lh1") or {}).get("drop") or {}).get(uid)   # LH1 dropped it as bait
            if not _live(tac, by.get(row["target"])) or (callable(getattr(tac, "blocked", None)) and tac.blocked(
                    uid, row["target"], now)) or (drop and drop[0] == row["target"]):
                m["book"].pop(uid)
            elif not cur or cur[0] != row["target"]:
                _say(tac, m, ("keep", uid), now, "%s keeps %s in the book (%s, the pairing had %s)" % (
                    uid, row["target"], name, cur[0] if cur else "none"))
                assign[uid] = (row["target"], row["since"])
            continue
        t = by.get(g.get("target") or "")
        if not _live(tac, t):
            continue
        t = _mod("twai_linebook").ask(tac, st, groups, g, u, m["book"].get(uid), t, now, ids)   # CMD6d: book binds
        cur = assign.get(uid)
        if not cur or cur[0] != t["id"]:
            if cur:
                _say(tac, m, ("book", uid), now, "%s book %s -> %s (%s)" % (uid, cur[0], t["id"], name))
            assign[uid] = (t["id"], now)
        m["book"][uid] = {"target": t["id"], "since": assign[uid][1], "owner": "line 1", "group": name}


def _block(tac, st, foes, m, snap, now):
    """SO1 fix 15.12.: the pike block advances as one: BA1's block attack directive (SO1's own way), when a block member
    stands in an advance sector, none of them is in contact (then the block fights) and the last one is SO1_REPEAT_S old."""
    DA, SO = _mod("twai_defattack"), _mod("twai_standoff")
    ids = set(_mod("twai_pikewall").block_ids(tac, st))
    if not ids or now - m.get("blk", -INF) < SO.SO1_REPEAT_S:
        return
    mem = [u for u in tac.own(st) if u["id"] in ids]
    if not any(snap["line1"]["stance"].get(snap["sec"].get(u["id"])) == "advance" for u in mem):
        return
    his = DA.his_units(tac, st)
    if any(DA._d(DA._p(u), DA._p(e)) < SO.SO1_CONTACT_M for u in mem for e in his):
        return
    m["blk"] = now
    DA._block_attack(tac, st, foes, now, "CMD6b", arb=SO.SO1F_ON,   # GT-ATT-1812b: the holder through twai_arbclaim,
                     depth=_mod("twai_blockattack").reach() if SO.SO1F_ON else None)   # the stand-off's reach


def settle(tac, st, groups, foes):
    """Hook Tactician.step after CMD.update: the stances of this tick, the stance moves on line writer groups, then
    the owner's target of each line 1 unit into tac.assign. Returns groups (changed in place). Never raises."""
    if not CMD6B_ON:
        return groups
    try:
        now = st["tick"]
        m = _mem(tac, now)
        m["tick"], m["snap"] = now, None
        board, goal = _active(tac, st, now)
        if goal is None:
            _clear(m)
            return groups
        line = [u for u in _mod("twai_pairfront").line_units(tac, st) if not u.get("routing")]
        snap = _decide(tac, st, board, goal, m, now, line, foes)
        m["snap"] = snap
        _moves(tac, st, groups, foes, m, snap, line, now)
        if snap.get("all"):
            _block(tac, st, foes, m, snap, now)
        _commit(tac, st, groups, foes, m, line, now)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
    return groups


# ---------------------------------------------------------------- hooks (cheap reads of the snapshot)
def _snap(tac):
    """The last tick's decision, or None (no snapshot, stale or foreign board, wrong phase, no field battle)."""
    m = tac.__dict__.get("_cmd6b")
    snap = m.get("snap") if isinstance(m, dict) else None
    now = getattr(tac, "tick", None)
    if not snap or not isinstance(now, (int, float)):
        return None
    if not m["field"] or m["field"][0] != now:   # once per tick: field battle, freshness window (SPD1)
        m["field"] = (now, bool(_mod("twai_command").field(tac)),
                      _mod("twai_gamespeed").window(tac, CMD6B_FRESH_S, now))
    b = getattr(tac, "board", None)
    if not isinstance(b, dict) or b.get("line1") is not snap["line1"] or not 0 <= now - snap["tick"] <= m["field"][2]:
        return None
    if getattr(tac, "phase", None) not in PHASES:
        return None
    return snap if m["field"][1] else None


def stance(tac, sector):
    """The line 1 stance of a sector ("advance", "hold", "close", "refuse", "pin") or None. Never raises."""
    if not CMD6B_ON:
        return None
    try:
        snap = _snap(tac)
        return snap["line1"]["stance"].get(sector) if snap else None
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def _unit_stance(tac, u):
    snap = _snap(tac)
    if snap is None or _held(tac, snap, u["id"]):
        return None
    return snap["line1"]["stance"].get(snap["sec"].get(u["id"]))


def leash_m(tac, u, base):
    """Hook twai_lineintact._leash: the bait leash of u (CMD6B_LEASH_M in a hold or refuse sector, else base)."""
    if not CMD6B_ON or tac is None:
        return base
    try:
        return min(base, CMD6B_LEASH_M) if _unit_stance(tac, u) in HOLDS else base
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return base


def lane_ok(tac, u, e):
    """Hook twai_lineintact._pick: False for a lane enemy farther than CMD6B_FAR_M in a hold or refuse sector."""
    if not CMD6B_ON:
        return True
    try:
        if _unit_stance(tac, u) not in HOLDS:
            return True
        LK = _lk()
        return LK.d_(LK.p_(u), LK.p_(e)) <= CMD6B_FAR_M
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return True


def advancing(tac, uid, in_melee=False):
    """SO1 fix 15.12.: True when uid is a line 1 foot unit in an advance sector after the first clash and out of melee:
    the holders that would keep it out of the line (SP3b, BF1, CO1 waits) yield. False when off. in_melee=True (PT1 fix
    15.12., a plan task that already yielded) also answers True for a unit in melee. Never raises."""
    if not CMD6B_ON or not CMD6B_ALL_ON:
        return False
    try:
        snap = _snap(tac)
        if snap is None or not snap.get("all") or uid not in snap["line"] or (uid in snap["melee"] and not in_melee):
            return False
        return snap["line1"]["stance"].get(snap["sec"].get(uid)) == "advance"
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False


def held(tac, uid):
    """For a later CMD8 gate: True while the line 1 leader holds a book row for uid (fresh snapshot)."""
    if not CMD6B_ON:
        return False
    try:
        m = tac.__dict__.get("_cmd6b")
        return bool(_snap(tac) is not None and uid in m["book"])
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False
