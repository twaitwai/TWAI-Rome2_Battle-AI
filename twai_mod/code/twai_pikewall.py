"""twai_pikewall.py - PKW1 (owner 21.11.): in field battles all own pikes stand side by side as one unbroken pike wall
in line 1, and march and fight as that wall. (Package ID PKW1: the ID PW1 is the pila wall of twai_pilawall.py.)

Why: game test 20261121_142115. The pike unit A1.2 (Gre_Bronze_Shield_Pike) walked about 170 m sideways: it defended its
slot against cavalry, took a flank job on cavalry, fought the enemy general, took an H2 rear side, was an EL2 helper and
then fought E1.7. Line units have the lowest arbiter class, so every side job won.

Late pass (twai_tactics hook after SV1, after LC1, before CO1). Wall pikes: all own pikes (twai_pikes.pike: json weapon
long_pike or ability form_pike_phalanx), line 2 and reserve pikes too (fix 21.11., coordinator review: "all pikes").
- Never touched: a pike in melee (it stays in its fight), exit groups, plan tasks (PT1), PK1's holder in front of an
  enemy pike (PK1 groups without attack_from: PK1's pin logic for ENEMY pikes stays), a GE1/GE2 emergency helper within
  LC1_PIKE_NEAR_M of the general. Every other job gives the pike back to the wall. A Claude directive for a pike is
  dropped: "PKW1: directive for pikes A1.2 dropped, the pike wall stays (owner rule 21.11.)". BA1 (owner 22.11.,
  twai_blockattack): an attack directive is kept and the whole block advances straight ahead instead.
- Before contact the wall is part of the "Line 1" group: the line 1 order is the executor's, the pikes are moved next to
  each other at their mean place in that order (the other units shift outward, the line centre stays). The line is
  split into "Line 1 pike wall" (shape line, gap PKW1_GAP_M, centre on the 5 m grid of the rounding loop, so the
  executor's slots are exact), then "Line 1" (left) and "Line 1 right" as free positions on the grid beside the wall
  (gaps PKW1_GAP_M to PKW1_SIDE_GAP_MAX; free groups are never pushed back by the executor's 6 m overlap rule).
- In contact (phase engage, pursuit) the wall keeps its place on the line (block centre remembered from the march). A
  pike with an enemy in front of its wall slot (its frontage, within the line's engage distance) attacks it when that
  enemy is at most PKW1_CHASE_M beyond the wall line, else the wall advances as one; with no enemy in front of the wall
  it reforms on the wall line (the rearmost pike, not behind the anchor). The rest of line 1 is placed beside it.
- The wall marches at the pace of its slowest unit: a pike more than PKW1_AHEAD_M ahead of the wall line (the rearmost
  wall pike; one more than PKW1_CHASE_M behind the front pike is still joining and does not count) that wants to go
  further waits (pure halt "Line 1 pike wall waits": stops where it is) until the wall line has caught up
  (PKW1_RESUME_M).
- Each wall pike gets a claim of class safety (twai_arbclaim.write), so H2, H2b and PK1's flank recruiting (they ask
  may_take) leave it; PK1's front take (class safety) still may. The phalanx formation (PH1) is not changed.
Field only (twai_pikepin.field), not in the deployment, not when hopeless. Never raises. Switch PKW1_ON.

PHX1 (owner rules 1 and 2, 21.11., game test 20261121_202222: the single pike A1.2 stood on its slot while A1.3, A1.7
and A1.8 fought 30 to 70 m to its left; hoplites are used like pikes). Switch PHX1_ON, works only with PKW1_ON.
- Members: all own pikes and all own hoplites (twai_pikes.label "spear phalanx": json role pike_inf, no pike), any role
  (a reserve hoplite and the general's GE4 escort hoplite join too). Exceptions as for the pikes (melee, exit, plan
  task, PK1 holder, a GE1/GE2 emergency within LC1_PIKE_NEAR_M of the general).
- Place: the block stands in the centre of line 1 (the other line 1 units split evenly left and right of it), the pikes
  in the middle and the hoplites beside them, gaps PKW1_GAP_M. While PR1 (twai_pairfront) has fixed the line order, the
  block keeps its place in that order.
- Advance: in the battle phase the block marches straight ahead to the depth of the nearest enemy foot in front of the
  line (within ENGAGE_DIST beyond the wall line), at the pace of its slowest member, until contact; it does not stop on
  its slot (no 30 m limit for the advance). A member attacks: with PR1 owning the pairing its PR1 pair in contact; else
  the enemy in front of its wall slot once that one is within PHX1_CLOSE_M. A member that close to its target never
  waits for the wall line.
- Phalanx: twai_phalanx.want asks phalanx_wish for block members: on within PHX1_FORM_M of the nearest enemy and while
  holding, off only for a march farther away (PH1's belief and toggle logic is reused; keys from the json).
- CO1 (twai_formation) takes the block as the anchor of the line (block_line).
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import sys
import twai_linekeep as LK
from twai_arbiter import tag_same as _tag_same   # ARB0 fix b: FX3 "by" tag, same owner as the name prefix
import twai_marchline as MLN   # PKW2: one common march depth for the block (switch MLN.PKW2_ON)

PKW1_ON = True            # owner 21.11.: new switches on
PKW1_GAP_M = 2.0          # gap between neighbouring pikes in the wall (owner: side by side without gaps)
PKW1_AHEAD_M = 5.0        # no pike more than this ahead of the wall line (the rearmost wall pike)
PKW1_RESUME_M = 0.0       # a waiting pike walks on again when it is no more than this ahead of the wall line
PKW1_CHASE_M = 30.0       # a pike attacks an enemy only this far beyond the wall line: no pursuit beyond it
PKW1_FWD_EPS = 2.0        # a target this far ahead of the unit means it wants to go forward
PKW1_SIDE_GAP_MAX = 10.0  # the other line 1 units beside the wall: gaps at most this (CO1_GAP_M), on the 5 m grid
PHX1_ON = True            # PHX1 (owner 21.11.): pikes and hoplites as one phalanx block in the centre of line 1
PHX1_FORM_M = 150.0       # block members keep the phalanx on within this of the nearest enemy (and while holding)
PHX1_CLOSE_M = 40.0       # a member attacks the enemy in front of its slot from this close (PR1 off); this close to its
                          # target it never waits for the wall line
PKW1_FIX_ON = True        # fix 22.11. (game test 20261122_133832, 240 s wait deadlock): a single run that is not the
                          # whole block keeps its own place, a stuck member does not set the wall line, a wait lasts at
                          # most PKW1_WAIT_MAX_S, a member with a PR1 contact pair never waits. Off: the old behaviour
PKW1_WAIT_MAX_S = 20      # guessed: one wait for the wall line lasts at most this many seconds ...
PKW1_WAIT_FREE_S = 10     # guessed: ... then the member walks this many seconds before it may wait again
PH2_ON = True             # PH2 (game test 20261122_194728, 41 phalanx toggles in battle 3): the block membership of the
                          # last pass counts PKW1_FRESH_TICKS (fast-forward: 3+ bridge ticks per Python step), and every
                          # pike and hoplite wishes the phalanx on within PHX1_FORM_M of enemy foot. Off: the old 2 ticks
PKW1_FRESH_TICKS = 6      # PH2: the last PKW1 pass counts this many ticks (the bridge ran 30 ticks in 7 to 13 s)
PKW1_ORDER_ON = True      # GT2 (game test 20261129_172557, chosen by us): a wall run of 2+ units carries its block
                          # order, so the executor's slots follow the BO1 order and never the order the units stand in
PKW1_REWAIT_S = 0         # GT2 churn: after a wait a member walks at least this long before it waits again, unless it is
                          # more than twice PKW1_AHEAD_M ahead (0 = off). GT2b (owner 29.11.): off, the session waits were
                          # line cohesion (the pikes walked 1.5 m/s, the hoplites 0.9 m/s): the wall moves as one line
PKW1_SLOTWAIT_ON = True   # GT2 (chosen by us): a waiting member moves sideways onto its own slot lateral at its depth
                          # instead of a pure halt where it stands (a neighbour walked into a halted member's place);
                          # in contact only a member that stands nearer to a neighbour's slot than to its own moves
WALL = "Line 1 pike wall"
LINEISH = ("Line 1", "Pair", "others")   # groups a pike leaves for the wall without a "back into the wall" line


from twai_unitq import tick_or0 as _now
from twai_unitq import mem_tick as _mem_tick   # P2b B mem


def _mem(tac, now):
    return _mem_tick(tac, "_pkw1", now, lambda: {"said": {}, "wait": set(), "bc": None, "claims": set(), "order": None,
                                                  "tick": None, "members": set(), "phal": set(), "mt": None})


def apply(tac, st, groups, foes):
    """One call per tick on the final field groups (late pass, after LC1, before CO1). Never raises."""
    _prf().late(tac, st, groups, foes)   # PR1 (own switch, never raises): frontal advance after the line order is fixed
    if not PKW1_ON:
        return
    try:
        if not LK.gate(tac, st):
            return
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "PKW1", e)


def _prf():
    return LK._mod("twai_pairfront")


def _ba():
    return LK._mod("twai_blockattack")


def _bo():
    return LK._mod("twai_blockorder")


def is_hoplite(tac, u):
    """PHX1: a hoplite (spear phalanx): twai_pikes.label "spear phalanx" (json role pike_inf and no pike)."""
    try:
        PKS = LK._mod("twai_pikes")
        return PKS.label(tac.db, tac.db.get(u["type"]) or {}) == "spear phalanx" or PKS.unk_kind(tac.db, u["type"]) == "hoplite"   # W0.2
    except Exception:  # noqa
        return False


def wall_pikes(tac, st, groups):
    """All own pike units, alive, foot, whatever their role (owner 21.11.: all pikes; line 2 and reserve pikes too).
    PHX1: the hoplites too (owner 21.11.: hoplites are used like pikes)."""
    return [u for u in tac.own(st) if LK.foot(tac, u) and (LK.is_pike(tac, u) or (PHX1_ON and is_hoplite(tac, u)))]


def block_ids(tac, st):
    """The wall (block) members of the last PKW1 pass, units in melee included (empty when that pass is old)."""
    m = tac.__dict__.get("_pkw1")
    now = st.get("tick") or 0
    if not PKW1_ON or not m or m.get("mt") is None or not 0 <= now - m["mt"] <= fresh_ticks(tac):
        return set()
    return set(m.get("phal") or ())


def fresh_ticks(tac=None):
    """How many ticks the last PKW1/CO1 pass counts (PH2: PKW1_FRESH_TICKS, else the old 2; SPD1: at least the ticks
    of the last two Python steps, for speeds above 3 ticks per step)."""
    import twai_gamespeed as SPD
    return max(PKW1_FRESH_TICKS if PH2_ON else 2, SPD.window(tac, 2))


def ph2_wish(tac, u, g, foes, st):
    """PH2: ("on", reason) for every pike and hoplite (by unit type, also while a PT1 task or a Claude directive holds
    it) within PHX1_FORM_M of enemy foot (not routing), else None. Exit groups (withdraw, retreat, last stand), routing,
    retreating and hands-off units are left to PH1. No "off" for a march this close to his foot."""
    try:
        return _ph2_wish(tac, u, g, foes, st)
    except Exception:  # noqa
        return None


def _ph2_wish(tac, u, g, foes, st):
    if not (PH2_ON and PHX1_ON) or u.get("routing") or not LK.gate(tac, st):
        return None
    if not (LK.is_pike(tac, u) or is_hoplite(tac, u)):
        return None
    uid = u["id"]
    if uid in (getattr(tac, "hands_off", None) or ()) or uid in (getattr(tac, "retreating", None) or {}):
        return None
    if g and LK.owner(g)[1] == "exit":
        return None
    fwd, c = LK.axes(tac)[0], LK.T().CONTACT   # his foot in front (not more than CONTACT behind it along the line's fwd)
    ff = [e for e in foes if not TRIP.rt(e, "T01-387", "twai_pikewall._ph2_wish") and LK.foot(tac, e)
          and LK.dot((e["x"] - u["x"], e["z"] - u["z"]), fwd) >= -c]
    if not ff:
        return None
    near = min(ff, key=lambda e: (LK.d_(LK.p_(e), LK.p_(u)), e["id"]))
    d = LK.d_(LK.p_(near), LK.p_(u))
    return ("on", "phalanx line, his foot %s %d m away" % (near["id"], round(d))) if d <= PHX1_FORM_M else None


def block_line(tac, st):
    """CO1 anchor (PHX1): (wall line, slowest json walking speed) of the block members of this tick, or None. A member
    still joining (more than PKW1_CHASE_M behind the front member) does not hold the line (a variant with the rearmost
    line 1 member as the anchor gave 30 to 45 pair crossings over 8 simulator seeds)."""
    m = tac.__dict__.get("_pkw1")
    if not (PKW1_ON and PHX1_ON and m and m.get("mt") == (st.get("tick") or 0) and m.get("members")):
        return None
    by = st.get("by_id") or {}
    us = [by[x] for x in m["members"] if x in by and tac.alive(by[x])]
    if not us:
        return None
    vs = []
    for u in us:
        try:
            v = float((tac.db.get(u["type"]) or {}).get("speed_walk") or 0.0)
            v *= LK._mod("twai_underfire").speed_k(tac, u)   # UF2b (GT-ATT-1812b): a mobile shield formation is slower
        except (TypeError, ValueError):
            v = 0.0
        if v > 0:
            vs.append(v)
    return wall_line(us, LK.axes(tac)[0], m.get("stuck") or ()), (min(vs) if vs else None)


def phalanx_wish(tac, u, g, foes, st):
    """PHX1 hook in twai_phalanx.want (after its melee and wall rules): (wish, reason) for a block member, else None
    (PH1's own rules). On within PHX1_FORM_M of the nearest enemy and while holding (not in the advance phase, where the
    line marches in steps); off for a march farther from the enemy (reason "marches ...", PH1 may undo it at once)."""
    try:
        if not PHX1_ON or not LK.gate(tac, st):
            return None
        bf = LK._mod("twai_brace").braced(tac, st, u["id"])   # WS1b: braced against a closing front foe
        if bf:
            return "on", "braced against %s (WS1b)" % bf
        if u["id"] not in block_ids(tac, st):
            return None
        if _ba().running(tac, st) and LK._mod("twai_abillate").ba1_far(st):   # ABL1: far BA1 start, no phalanx
            return "on", "block attack (BA1)"
        near = min(foes, key=lambda e: LK.d_(LK.p_(e), LK.p_(u))) if foes else None
        d = LK.d_(LK.p_(near), LK.p_(u)) if near is not None else None
        if d is not None and d <= PHX1_FORM_M:
            return "on", "phalanx block, %s %d m away" % (near["id"], round(d))
        need = LK._mod("twai_abillate").march_need(tac, u, g, st)   # ABL1: the goal before the late writers too
        if need <= LK.T().FORM_MOVE_M and getattr(tac, "phase", None) != "advance":
            return "on", "phalanx block holds"
        return "off", "marches %.0f m (phalanx block, the enemy %s)" % (
            need, ("%d m away" % round(d)) if d is not None else "not seen")
    except Exception:  # noqa
        return None


def wall_line(members, fwd, skip=()):
    """The wall line: the rearmost member that is at the wall. A member more than PKW1_CHASE_M behind the most
    advanced one is still joining (from line 2 or the reserve): it walks to its slot, but does not set the pace and does
    not pull the wall back. Fix 22.11.: members in skip (stuck, _stuck) do not set it either, unless all are."""
    if skip:
        members = [u for u in members if u["id"] not in skip] or members
    pr = [LK.dot(LK.p_(u), fwd) for u in members]
    top = max(pr)
    return min(p for p in pr if p >= top - PKW1_CHASE_M)


from twai_genpos import _general   # P2b T15 M8


def _sort(tac, st, groups, foes, m):
    """(members, exempt): members go into the wall, exempt keep their job (reason)."""
    gof = LK.group_of(groups)
    gen = _general(tac, st)
    members, exempt = [], {}
    apart = LK._mod("twai_gather").apart(tac, st)   # GATHER1b (own switch): a late part not yet with the main army
    for u in wall_pikes(tac, st, groups):
        uid, g = u["id"], gof.get(u["id"])
        if uid in apart:
            exempt[uid] = "GATHER1b"   # it walks to its line slot, the block never waits for it
            continue
        own, cls = LK.owner(g) if g is not None else ("none", "role")
        name = str((g or {}).get("name") or "")
        if LK._mod("twai_village").plan_owned(g):   # VIL4f (own switch): the village or fort plan owns this unit
            exempt[uid] = "VIL4f"
            continue
        if LK._mod("twai_vilfill").general_free(tac, st, u):   # VIL4d fix 15.12.: VIL1 leads, a general is no block of one
            exempt[uid] = "VIL4d"
            continue
        if LK._mod("twai_elesupport").keeps(tac, st, u, g):   # EL5 (own switch): an elephant's backup for a while
            exempt[uid] = "melee" if LK.melee(u, foes) else "EL5"
            continue
        if _bo().drops(tac, st, u, g, foes, m):   # BO1 (own switch): in contact a target beside its slot is dropped
            g, own, cls, name = None, "none", "role", ""
        if LK.melee(u, foes):
            exempt[uid] = "melee"
        elif cls in ("exit", "task"):
            exempt[uid] = cls
        elif own == "PK1" and not (g or {}).get("attack_from"):
            exempt[uid] = "PK1"
        elif own in ("GE1", "GE2") and name.startswith("Guard general") and gen is not None \
                and LK.d_(LK.p_(u), LK.p_(gen)) <= LK.LC1_PIKE_NEAR_M:
            exempt[uid] = own
            LK.say(tac, m["said"], uid, ("ge", name), "PKW1: %s helps the general %s (%s, %d m)" % (
                uid, gen["id"], own, round(LK.d_(LK.p_(u), LK.p_(gen)))))
        else:
            hop = not LK.is_pike(tac, u)   # PHX1: a hoplite in the block
            if own == "Claude" and sys.modules.get("twai_vilbrief") and sys.modules["twai_vilbrief"].pike_post(tac, uid):
                exempt[uid] = "VIL2j"   # owner 07.12.: in a village Claude may post pikes at a named gap (move only)
                continue
            if own == "Claude":
                if not _ba().wants(tac, st, uid, g):   # BA1 (own switch): an attack order moves the whole block
                    (getattr(tac, "directives", None) or {}).pop(uid, None)
                    LK.say(tac, m["said"], uid, ("dir", name, (g or {}).get("target")),
                           ("PHX1: directive for %s dropped, the phalanx block stays (owner rule 21.11.)" if hop else
                            "PKW1: directive for pikes %s dropped, the pike wall stays (owner rule 21.11.)") % uid)
            elif g is not None and not name.startswith(LINEISH) and not name.startswith(WALL):
                tgt = (g or {}).get("target")
                LK.say(tac, m["said"], uid, ("back", name, tgt), "%s: %s back into the %s (%s%s)" % (
                    "PHX1" if hop else "PKW1", uid, "phalanx block" if hop else "pike wall", name,
                    (" on %s" % tgt) if tgt and tgt not in name else ""))
            members.append(u)
    return members, exempt


def _frame(tac):
    fwd, lat = LK.axes(tac)
    a = tuple(getattr(tac, "anchor", None) or (0.0, 0.0))
    return a, fwd, lat


def _pt(a, fwd, lat, lo, depth):
    """Point with lateral offset lo from the anchor along lat at depth (dot with fwd)."""
    t = depth - LK.dot(a, fwd)
    return (a[0] + lat[0] * lo + fwd[0] * t, a[1] + lat[1] * lo + fwd[1] * t)


def _block(units, gap):
    """Lateral offsets (unit centres) of units side by side from 0, and the total width."""
    off, out = 0.0, {}
    for k, u in enumerate(units):
        w = LK.width(u)
        out[u["id"]] = off + w / 2.0
        off += w + (gap if k < len(units) - 1 else 0.0)
    return out, off


def _place(a, fwd, lat, edge, sign, units, gap0, depth):
    """Free positions on the 5 m grid for units side by side outward from the lateral edge (sign -1 left, +1 right),
    inner unit first; each gap to the inner neighbour within PKW1_GAP_M to PKW1_SIDE_GAP_MAX, as near gap0 as can be."""
    out = []
    for u in units:
        w = LK.width(u)
        nom = _pt(a, fwd, lat, edge + sign * (gap0 + w / 2.0), depth)
        best, bv = None, None
        for dx in (-5.0, 0.0, 5.0):
            for dz in (-5.0, 0.0, 5.0):
                c = (round(nom[0] / 5.0) * 5.0 + dx, round(nom[1] / 5.0) * 5.0 + dz)
                lo = LK.dot((c[0] - a[0], c[1] - a[1]), lat)
                gap = sign * (lo - edge) - w / 2.0
                if PKW1_GAP_M <= gap <= PKW1_SIDE_GAP_MAX:
                    v = abs(gap - gap0) + abs(LK.dot(c, fwd) - depth)
                    if bv is None or v < bv:
                        best, bv = (c, lo), v
        if best is None:
            c = LK.grid(nom)
            best = (c, LK.dot((c[0] - a[0], c[1] - a[1]), lat))
        out.append({"unit": u["id"], "x": best[0][0], "z": best[0][1]})
        edge = best[1] + sign * w / 2.0
    return out


def _line_groups(tac, st, L, left, right, wall_runs, depth_wall, depth_side, bc, a, fwd, lat, block_w):
    """Groups for the split line: the wall runs (shape line, gap PKW1_GAP_M, the single run centred on the 5 m grid so
    the executor's slots are exact), then "Line 1" (left part) and "Line 1 right" as free positions on the grid placed
    from the wall's edges (free groups are never pushed back by the executor's overlap rule, the wall comes first).
    bc: block centre lateral from the anchor; wall_runs: list of (units, lateral centre of the run)."""
    X = LK._mod("twai_exec")
    g0 = float((L or {}).get("gap") or X.DEFAULT_GAP)
    base = {k: v for k, v in (L or {}).items() if k not in ("units", "to", "face", "positions", "order", "name",
                                                             "shape", "gap", "task", "waypoints")}
    base.setdefault("run", False)
    cw = LK.grid(_pt(a, fwd, lat, bc, depth_wall))   # the wall centre as the rounding loop will leave it
    bc_r = LK.dot((cw[0] - a[0], cw[1] - a[1]), lat)
    walls = []
    for k, (run, lo) in enumerate(wall_runs):
        whole = len(wall_runs) == 1 and (not PKW1_FIX_ON or abs(_block(run, PKW1_GAP_M)[1] - block_w) < 0.5)
        to = cw if whole else _pt(a, fwd, lat, bc_r - bc + lo, depth_wall)   # fix 22.11.: a part keeps its own place
        g = {"name": WALL if k == 0 else "%s %d" % (WALL, k + 1), "units": [u["id"] for u in run], "task": "move",
             "shape": "line", "gap": PKW1_GAP_M, "to": [to[0], to[1]],
             "face": [to[0] + fwd[0] * 300.0, to[1] + fwd[1] * 300.0], "run": False}
        _tag_same(g)
        if PKW1_ORDER_ON and len(run) > 1:   # GT2: slots in block order (left to right), not by standing place
            g["order"] = [u["id"] for u in run]
        if (L or {}).get("engage_within_m"):
            g["engage_within_m"] = L["engage_within_m"]
        walls.append(g)
    sides = []
    for part, name, sign in ((left, "Line 1", -1.0), (right, "Line 1 right", 1.0)):
        if not part:
            continue
        inner = list(reversed(part)) if sign < 0 else list(part)
        pos = _place(a, fwd, lat, bc_r + sign * block_w / 2.0, sign, inner, g0, depth_side)
        cx = sum(q["x"] for q in pos) / len(pos)
        cz = sum(q["z"] for q in pos) / len(pos)
        far = LK.grid((cx + fwd[0] * 2000.0, cz + fwd[1] * 2000.0))
        sides.append(dict(base, name=name, units=[u["id"] for u in part], task="move", shape="free", positions=pos,
                          to=list(LK.grid((cx, cz))), face=[far[0], far[1]]))
    return walls + sides


def _runs(block, skip, offs):
    """Contiguous runs of block units not in skip: [(units, lateral centre of the run in block offsets)]."""
    runs, cur = [], []
    for u in block + [None]:
        if u is not None and u["id"] not in skip:
            cur.append(u)
            continue
        if cur:
            lo = offs[cur[0]["id"]] - LK.width(cur[0]) / 2.0
            hi = offs[cur[-1]["id"]] + LK.width(cur[-1]) / 2.0
            runs.append((cur, (lo + hi) / 2.0))
        cur = []
    return runs


def _waits(tac, m, members, want, s_line, now, close=()):
    """AHEAD rule: members ahead of the wall line that want to go further wait. want: uid -> target depth. close: members
    at their target (PHX1, within PHX1_CLOSE_M) never wait."""
    out = set()
    for u in members:
        uid = u["id"]
        if uid in close:
            continue
        prog = LK.dot(LK.p_(u), LK.axes(tac)[0])
        lead = prog - s_line
        fwd_wish = want.get(uid) is not None and want[uid] > prog + PKW1_FWD_EPS
        if fwd_wish and (lead > PKW1_AHEAD_M or (uid in m["wait"] and lead > PKW1_RESUME_M)):
            if PKW1_REWAIT_S and uid not in m["wait"] and now < m.setdefault("rewait", {}).get(uid, -1)                     and lead <= 2.0 * PKW1_AHEAD_M:
                continue   # GT2: it walks on a few seconds after a wait (no stop-go)
            if PKW1_FIX_ON and not _may_wait(tac, m, uid, now):
                continue
            out.add(uid)
            if uid not in m["wait"]:
                LK.say(tac, m["said"], uid, ("wait", now),
                       "PKW1: %s waits for the pike wall (%d m ahead of the slowest pike)" % (uid, round(lead)))
    for uid in m["wait"] - out:
        if PKW1_REWAIT_S:
            m.setdefault("rewait", {})[uid] = now + PKW1_REWAIT_S   # GT2: the next wait at the earliest then
        if PKW1_FIX_ON:
            m.setdefault("freed", {})[uid] = now   # the stuck rule looks at its gain only from now on
            m.setdefault("since", {}).pop(uid, None)
    m["wait"] = out
    return out


def _may_wait(tac, m, uid, now):
    """Fix 22.11.: a wait lasts at most PKW1_WAIT_MAX_S, then the member walks PKW1_WAIT_FREE_S before it may wait
    again (no endless wait behind a member that never comes level)."""
    since, free = m.setdefault("since", {}), m.setdefault("free", {})
    if now < free.get(uid, -10 ** 9):
        return False
    if uid not in m["wait"]:
        since[uid] = now
        return True
    if now - since.get(uid, now) < PKW1_WAIT_MAX_S:
        return True
    free[uid] = now + PKW1_WAIT_FREE_S
    tac.log("PKW1: %s waited %d s for the wall line: it walks on" % (uid, now - since.get(uid, now)))
    return False


def _stuck(tac, st, m, members, want):
    """Fix 22.11. (CO1's stuck rule, twai_formation.gain): members that gained less than CO1_STUCK_M along fwd in
    CO1_STUCK_S while their target (want: uid -> depth) lies ahead do not set the wall line (wall_line skip). A member
    the wall or CO1 holds, or that walks again for less than CO1_STUCK_S, is not stuck. A member becomes stuck only
    while another one has waited CO1_STUCK_S for the wall line, and stays stuck while it gains too little (no flip
    between the wait and the release). Stored in m["stuck"]."""
    CO = LK._mod("twai_formation")
    now, fwd = _now(st), LK.axes(tac)[0]
    held = set(m.get("wait") or ()) | set((tac.__dict__.get("_co1") or {}).get("wait") or ())
    freed, since, old = m.setdefault("freed", {}), m.get("since") or {}, set(m.get("stuck") or ())
    long_wait = any(now - since.get(x, now) >= CO.CO1_STUCK_S for x in m.get("wait") or ())
    out = set()
    for u in members:
        uid, w = u["id"], (want or {}).get(u["id"])
        if uid in held or now - freed.get(uid, -10 ** 9) < CO.CO1_STUCK_S or w is None:
            continue
        if uid not in old and not long_wait:
            continue   # a new stuck member only while the wall has waited CO1_STUCK_S for it (not a short side step)
        gn = CO.gain(tac, uid, now, fwd)
        if w > LK.dot(LK.p_(u), fwd) + PKW1_FWD_EPS and gn is not None and gn < CO.CO1_STUCK_M:
            out.add(uid)
    if len(out) >= len(members):
        out = set()   # everybody is stuck: nobody is left out
    for uid in sorted(out - set(m.get("stuck") or ())):
        tac.log("PKW1: %s does not hold the wall line (stuck or sideways for %d s)" % (uid, CO.CO1_STUCK_S))
    m["stuck"] = out
    return out


def _apply(tac, st, groups, foes):
    now = _now(st)
    m = _mem(tac, now)
    members, exempt = _sort(tac, st, groups, foes, m)
    m["members"] = {u["id"] for u in members}
    m["phal"] = m["members"] | {x for x, why in exempt.items() if why == "melee"}
    m["mt"] = now
    ACL = LK._mod("twai_arbclaim")
    for uid in list(m["claims"]):
        if uid not in {u["id"] for u in members}:
            c = ACL.claim_of(tac, uid)
            if c and str(c.get("why") or "").startswith("PKW1"):
                ACL.release(tac, uid)
            m["claims"].discard(uid)
    if not members:
        m["wait"] = set()
        return
    a, fwd, lat = _frame(tac)
    engaged = getattr(tac, "phase", None) in ("engage", "pursuit")
    ids = {u["id"] for u in members}
    L = LK.find(groups, "Line 1")
    if L is not None and L.get("task") != "move":
        L = None
    at = groups.index(L) if L is not None else next(
        (i for i, g in enumerate(groups) if str(g.get("name") or "").startswith(("Pair", "Line 2"))), len(groups))
    ba = _ba().update(tac, st, foes, members, {x for x, why in exempt.items() if why == "melee"})   # BA1 depth
    if not engaged and ba is None:
        _march(tac, st, groups, m, members, ids, L, at, a, fwd, lat)
    else:
        _battle(tac, st, groups, foes, m, members, ids, L, at, a, fwd, lat, ba)
    for u in members:
        ACL.write(tac, u["id"], "safety", "PKW1 pike wall", now)
        m["claims"].add(u["id"])
        LK.note(tac, u["id"], "PKW1: in the pike wall")
        if engaged or u["id"] in m["wait"]:
            LK.held(tac, st, u["id"])   # the wall holds it on purpose: not idle, its pairing not unreachable
    LK._mod("twai_blockswap").apply(tac, st, groups, foes, m)   # BO2 (own switch): a block swap goes behind the wall
    LK._mod("twai_linefront").apply(tac, st, groups, foes, m)   # LF1 (own switch): nobody ahead of the phalanx block


def _rest_order(L, st, lat_ref):
    """The executor's order of the units of L, sorted along lat_ref (right)."""
    sl = LK.slots(L, st) if L is not None else {}
    c = (float(L["to"][0]), float(L["to"][1])) if L is not None and L.get("to") else (0.0, 0.0)
    return sorted(sl, key=lambda x: LK.dot((sl[x][0] - c[0], sl[x][1] - c[1]), lat_ref)), sl


def _march(tac, st, groups, m, members, ids, L, at, a, fwd, lat):
    """Before contact: the wall inside line 1 at the line's depth."""
    by = st["by_id"]
    if L is None:
        L = {"name": "Line 1", "units": [], "task": "move", "shape": "line", "to": [a[0], a[1]],
             "face": [a[0] + fwd[0] * 300.0, a[1] + fwd[1] * 300.0], "run": False}
        groups.insert(at, L)
    for u in members:
        if u["id"] not in L["units"]:
            LK.put(groups, u["id"], L)
    order, _sl = _rest_order(L, st, lat)
    units = [by[x] for x in order]
    depth = LK.dot((float(L["to"][0]), float(L["to"][1])), fwd)
    pk = [u for u in units if u["id"] in ids]
    want = {u["id"]: depth for u in pk}
    if PKW1_FIX_ON:
        m["want"] = dict(want)
    s_line = wall_line(pk, fwd, _stuck(tac, st, m, pk, want) if PKW1_FIX_ON else ())
    if MLN.on():   # PKW2: the block's common march depth at its slowest walk, no PKW1 waits
        waits, depth_w = MLN.march(tac, st, m, pk, depth, fwd)
    else:
        waits, depth_w = _waits(tac, m, pk, want, s_line, _now(st)), depth
    if len(pk) < (1 if PHX1_ON else 2):
        if waits:
            _wait_group(groups, waits, a, fwd, at + 1)
        return
    if PHX1_ON:
        left, pk, right = _centre(tac, units, ids, _prf().frozen_order(tac), _bo().block_order(tac, st, ids))
    else:
        idx = [k for k, u in enumerate(units) if u["id"] in ids]
        start = int(round(sum(idx) / float(len(idx)) - (len(pk) - 1) / 2.0))
        others = [u for u in units if u["id"] not in ids]
        start = max(0, min(start, len(others)))
        left, right = others[:start], others[start:]
    X = LK._mod("twai_exec")
    g0 = float(L.get("gap") or X.DEFAULT_GAP)
    full = left + pk + right
    wl = [LK.width(u) for u in full]
    total = sum(wl) + sum(PKW1_GAP_M if (full[k]["id"] in ids and full[k + 1]["id"] in ids) else g0
                          for k in range(len(full) - 1))
    c = (float(L["to"][0]), float(L["to"][1]))
    cl = LK.dot((c[0] - a[0], c[1] - a[1]), lat)   # the line centre, lateral from the anchor
    lw = sum(LK.width(u) for u in left) + g0 * len(left)
    offs, bw = _block(pk, PKW1_GAP_M)
    bc = cl - total / 2.0 + lw + bw / 2.0
    m["bc"] = bc
    key = tuple(u["id"] for u in full)
    if m.get("order") != key:
        m["order"] = key
        if PHX1_ON and not all(LK.is_pike(tac, u) for u in pk):
            tac.log("PHX1: phalanx block %s in the centre of line 1 (%d m gaps), line 1 order %s" % (
                ", ".join(u["id"] for u in pk), PKW1_GAP_M, ", ".join(key)))
        else:
            tac.log("PKW1: pike wall %s side by side in line 1 (%d m gaps), line 1 order %s" % (
                ", ".join(u["id"] for u in pk), PKW1_GAP_M, ", ".join(key)))
    runs = [(run, lo - bw / 2.0 + bc) for run, lo in _runs(pk, waits, offs)]
    new = _line_groups(tac, st, L, left, right, runs, depth_w, depth, bc, a, fwd, lat, bw)
    i = groups.index(L)
    groups[i:i + 1] = new
    if waits:
        _wait_group(groups, waits, a, fwd, i + len(new),
                    _slot_places(st, waits, {x: bc - bw / 2.0 + offs[x] for x in offs}, a, fwd, lat))


def _centre(tac, units, ids, fo, bo=None):
    """PHX1: (left, block, right) of line 1 in the executor order units (left to right). The block in the centre (the
    other units split evenly, the split nearest the block's place), the pikes in the middle of the block and the
    hoplites beside them (the larger half on the side where more of them stand). With PR1's fixed order (fo) the block
    keeps its place in that order (no re-order). BO1 (bo: the block ids in twai_blockorder's order): the block in that
    order."""
    idx = [k for k, u in enumerate(units) if u["id"] in ids]
    blk = [units[k] for k in idx]
    mid = sum(idx) / float(len(idx))
    others = [u for u in units if u["id"] not in ids]
    bo = bo if bo and set(bo) == {u["id"] for u in blk} else None
    if bo:
        bi = {x: k for k, x in enumerate(bo)}
        blk = sorted(blk, key=lambda u: bi[u["id"]])
    if fo:
        left = [u for k, u in enumerate(units) if u["id"] not in ids and k < mid]
        return left, blk, [u for u in others if u not in left]
    pikes = [u for u in blk if LK.is_pike(tac, u)]
    hop = [(k, u) for k, u in zip(idx, blk) if not LK.is_pike(tac, u)]
    if pikes and hop and not bo:
        mp = sum(k for k, u in zip(idx, blk) if LK.is_pike(tac, u)) / float(len(pikes))
        n_left = len(hop) // 2 if sum(1 for k, _u in hop if k < mp) <= len(hop) / 2.0 else (len(hop) + 1) // 2
        blk = [u for _k, u in hop[:n_left]] + pikes + [u for _k, u in hop[n_left:]]
    k0 = mid - (len(blk) - 1) / 2.0
    k = min({len(others) // 2, (len(others) + 1) // 2}, key=lambda x: (abs(x - k0), x))
    return others[:k], blk, others[k:]


def _slot_places(st, waits, slot_lat, a, fwd, lat, only_blocking=False):
    """GT2: {uid: (x, z)} of each waiting member on its own slot lateral at its current depth (no step forward).
    only_blocking (in contact): only a member nearer to a neighbour's slot lateral than to its own moves (it stands in
    the neighbour's place), the others halt."""
    by, out = st.get("by_id") or {}, {}
    for uid in waits:
        if uid in by and uid in slot_lat:
            if only_blocking:
                lo = LK.dot((by[uid]["x"] - a[0], by[uid]["z"] - a[1]), lat)
                if not any(abs(lo - v) < abs(lo - slot_lat[uid]) for x, v in slot_lat.items() if x != uid):
                    continue   # nearer to its own slot lateral than to any neighbour's: it halts where it stands
            t = LK.dot(LK.p_(by[uid]), fwd) - LK.dot(a, fwd)
            out[uid] = (a[0] + lat[0] * slot_lat[uid] + fwd[0] * t, a[1] + lat[1] * slot_lat[uid] + fwd[1] * t)
    return out


def _wait_group(groups, waits, a, fwd, at, places=None):
    for uid in waits:
        LK.take_out(groups, uid)
    far = [a[0] + fwd[0] * 2000.0, a[1] + fwd[1] * 2000.0]
    moved = sorted(x for x in waits if x in (places or {})) if PKW1_SLOTWAIT_ON else []
    rest = sorted(x for x in waits if x not in moved)
    if moved:   # GT2: onto its own slot lateral at its depth, so it never stands in a neighbour's place
        pos = [{"unit": x, "x": places[x][0], "z": places[x][1]} for x in moved]
        cx, cz = sum(q["x"] for q in pos) / len(pos), sum(q["z"] for q in pos) / len(pos)
        groups.insert(min(at, len(groups)), {"name": WALL + " waits", "units": moved, "task": "move", "shape": "free",
                                             "positions": pos, "to": [cx, cz], "face": far, "run": False})
        at += 1
    if rest:
        g = {"name": WALL + " waits" + (" here" if moved else ""), "units": rest, "task": "halt", "pure": True,
             "face": far}   # stops where it is
        _tag_same(g)
        groups.insert(min(at, len(groups)), g)


def _engage_m(tac):
    T = LK.T()
    try:
        return T.HOLD_ENGAGE if tac.posture() == "defend" else T.ENGAGE_DIST
    except Exception:  # noqa
        return T.ENGAGE_DIST


def _battle(tac, st, groups, foes, m, members, ids, L, at, a, fwd, lat, ba=None):
    """In contact: each pike fights the enemy in front of its wall slot, the wall advances or reforms as one. ba: the
    BA1 block attack depth (twai_blockattack, also before the battle phase): the wall walks straight to it."""
    T = LK.T()
    lat_of = lambda u: LK.dot((u["x"] - a[0], u["z"] - a[1]), lat)   # noqa: E731
    prog = lambda u: LK.dot(LK.p_(u), fwd)   # noqa: E731
    fo = _prf().frozen_order(tac)   # PR1: the line order is fixed, the block keeps its order
    fi = {x: k for k, x in enumerate(fo or [])}
    block = _bo().sort_units(tac, st, members) or sorted(   # BO1 (own switch): the block in its fixed order
        members, key=lambda u: (fi.get(u["id"], 10 ** 6), lat_of(u)) if fo else lat_of(u))
    offs, bw = _block(block, PKW1_GAP_M)
    bc = m["bc"] if m.get("bc") is not None else sum(lat_of(u) for u in block) / float(len(block))
    slot_lat = {u["id"]: bc - bw / 2.0 + offs[u["id"]] for u in block}
    s_line = wall_line(block, fwd, _stuck(tac, st, m, block, m.get("want")) if PKW1_FIX_ON else ())   # last tick's
    # targets: this tick's need the wall line
    eng = _engage_m(tac)
    front = {}
    for u in block:
        sl = slot_lat[u["id"]]
        cand = [e for e in foes if abs(lat_of(e) - sl) <= (LK.width(u) + LK.width(e)) / 2.0
                and s_line - T.CONTACT <= prog(e) <= s_line + eng]
        if cand:
            front[u["id"]] = min(cand, key=lambda e: LK.d_(LK.p_(e), LK.p_(u)))
    bt = LK._mod("twai_blocktarget").assign(tac, st, block, slot_lat, foes, s_line, eng, a, fwd, lat)   # BA2 (own
    front = front if bt is None else bt   # switch): one enemy per slot, left to right, never two on one while one is free
    close = set()
    if PHX1_ON:
        attack, depth, close = _phx_battle(tac, st, foes, block, front, s_line, a, fwd)
    else:
        attack = {uid: e for uid, e in front.items() if prog(e) <= s_line + PKW1_CHASE_M}
        if front:
            depth = max(s_line, min([s_line + PKW1_CHASE_M] + [prog(e) - T.CONTACT for e in front.values()]))
        else:
            depth = max(s_line, LK.dot(a, fwd))   # reform on the wall line, not behind the anchor
    if ba is not None:
        depth = max(s_line, ba)   # BA1: the whole block straight into the enemy foot in front of it
    want ={u["id"]: (prog(attack[u["id"]]) if u["id"] in attack else depth) for u in block}
    if PKW1_FIX_ON:
        m["want"] = dict(want)
    if MLN.on():   # PKW2: the walking members march at the common depth, no PKW1 waits
        waits, depth = MLN.march(tac, st, m, [u for u in block if u["id"] not in attack], depth, fwd)
    else:
        waits = _waits(tac, m, block, want, s_line, _now(st), close)
    for u in block:
        LK.take_out(groups, u["id"])
    if L is not None and L not in groups:
        L = LK.find(groups, "Line 1")
    out = []
    for uid, e in sorted(attack.items()):
        if uid in waits:
            continue
        out.append({"name": "%s %s" % (WALL, uid), "units": [uid], "task": "attack", "target": e["id"], "run": True,
                    "on_target_lost": "halt"})
    runs = [(run, bc - bw / 2.0 + lo) for run, lo in _runs(block, waits | set(attack), offs)]
    rest = []
    if L is not None and L.get("task") == "move":
        order, sl = _rest_order(L, st, lat)
        rest = [st["by_id"][x] for x in order]
    if rest:
        c = (float(L["to"][0]), float(L["to"][1]))
        if fo and any(u["id"] in fi for u in block):   # PR1: sides by the fixed order, never across the block
            bi = min(fi[u["id"]] for u in block if u["id"] in fi)
            left = [u for u in rest if fi.get(u["id"], 10 ** 6) < bi or (u["id"] not in fi and LK.dot(
                (sl[u["id"]][0] - a[0], sl[u["id"]][1] - a[1]), lat) < bc)]
        else:
            left = [u for u in rest if LK.dot((sl[u["id"]][0] - a[0], sl[u["id"]][1] - a[1]), lat) < bc]
        right = [u for u in rest if u not in left]
        new = _line_groups(tac, st, L, left, right, runs, depth, LK.dot(c, fwd), bc, a, fwd, lat, bw)
        i = groups.index(L)
        groups[i:i + 1] = new
        at = i + len(new)
    else:
        new = _line_groups(tac, st, None, [], [], runs, depth, depth, bc, a, fwd, lat, bw)
        groups[at:at] = new
        at += len(new)
    groups[at:at] = out
    if waits:
        _wait_group(groups, waits, a, fwd, at + len(out), _slot_places(st, waits, slot_lat, a, fwd, lat, True))


def _phx_battle(tac, st, foes, block, front, s_line, a, fwd):
    """PHX1 in the battle phase: (attack {uid: enemy}, wall depth, members close to their target). With PR1 owning the
    pairing: in contact each member attacks its PR1 pair, before contact nobody attacks and the block advances with the
    line to the nearest enemy foot in front of it. Without PR1: a member attacks the enemy in front of its slot within
    PHX1_CLOSE_M, the block advances to the nearest enemy foot in front of the line within ENGAGE_DIST beyond the wall
    line (no 30 m limit), else it reforms on its wall line."""
    T = LK.T()
    PRF = _prf()
    by = st.get("by_id") or {}
    live = {e["id"]: e for e in foes}
    prog = lambda u: LK.dot(LK.p_(u), fwd)   # noqa: E731
    line = [u for u in tac.with_role(st, "line1") if LK.foot(tac, u)] + list(block)
    if PRF.owns(tac):
        pairs = PRF.contact_pairs(tac)
        attack = {u["id"]: live[pairs[u["id"]]] for u in block if pairs and pairs.get(u["id"]) in live}
        attack = LK._mod("twai_blocktarget").pr1(tac, st, attack, live)   # BA2 (own switch): the pair is the slot's
        ahead = PRF.ahead(tac, foes, line, min(prog(u) for u in block))
    else:
        attack = {uid: e for uid, e in front.items() if uid in by and LK.d_(LK.p_(e), LK.p_(by[uid])) <= PHX1_CLOSE_M}
        ahead = PRF.ahead(tac, foes, line, s_line, T.ENGAGE_DIST)
    depth = max(s_line, min(prog(e) for e in ahead)) if ahead else max(s_line, LK.dot(a, fwd))
    close = {uid for uid, e in attack.items() if uid in by and LK.d_(LK.p_(e), LK.p_(by[uid])) <= PHX1_CLOSE_M}
    if PKW1_FIX_ON and PRF.owns(tac) and attack:
        close |= set(attack)   # fix 22.11.: a member with a PR1 contact pair never waits (its attack is not dropped)
    return attack, depth, close
