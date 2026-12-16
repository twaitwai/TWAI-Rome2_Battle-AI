"""twai_cmdcav.py - CMD4a (Plan_CMD.md section 6, owner 23.11. evening, section 7a): the cavalry leader, first slice.

Why: game test 20261123_200448 battle 2 (general log from line 903). One free enemy rider (the player's general E1.1,
Gre_Royal_Cav) froze most of the AI army, each unit through another rule: CH1 held the javelin riders A1.5 ("own riders
0.90 of his", javelin cap 0.25), the general stayed in his GE4 slot (CMD2 "stay safe", GN1 "one against one"), the
foot A1.4 stood as GE4 escort and SP3b wing guard facing E1.1, FR1 found both ways round the pikes blocked by E1.1.

Owner rules (owner 23.11. evening, Plan_CMD 7a):
- The cavalry formation (twai_command, javelin riders and horse archers included) and the mounted general when he
  joins are judged and led as ONE group against the free enemy riders.
- One score per unit: twai_gangpower.ratio (men, attack, defence, armour, bonuses; matchup based). Every member counts
  with its full score, the general too. No expected javelin damage, no CH1_JAV_CAP (CH1 keeps it for its own judge).
- The group acts at a ratio of CMD4_SOLO_R (1.5) without the general and CMD4_GEN_R (1.5, owner 15.12.; 2.0 until then) with him.
- Never a back turned to a faster or closer enemy (cavalry.18): ESC1 judges every move of the group (its pass runs
  after CMD4); ESC1 never judges the general, so CMD4 calls twai_escape.can_escape for his way back itself.
- Tactic: the javelin riders skirmish, the melee riders and the general screen them between the skirmishers and the
  enemy riders' approach; when an enemy rider commits the whole group charges; under the keep value it falls back.

The group (per field tick; hook in Tactician.step right after CS1, before CH1, so CH1 sees this tick's members and
IR1, WR1 and ESC1 still judge the new orders):
- Core: the skirmisher (json role missile_cav with ammunition, twai_cavhold._javelin) nearest to a free enemy rider;
  the old core is kept while it qualifies. No skirmisher: no group (CMD4a screens skirmishers only).
- Clash point = the core's position. Enemies: CH1's free enemy riders (twai_cavhold.Ctx.free: not in melee with own
  foot, artillery or elephants, CH1 men share) that reach it within CH1_WINDOW_S; a charge target bound with own foot
  counts too.
- Members: own units of the cavalry formation (twai_command._formation, CMD1b) that reach the clash point within
  CH1_WINDOW_S; not routing, CH1 men share, not wavering (H1 level twai_spearring.SR1_WAVER_LEVEL or more), not in
  melee with enemy foot; no Claude or plan group ("Claude:", "Plan:": Claude keeps priority, as CS1), no CH1-exempt
  group (twai_cavhold.exempt: guard, general, exit, elephant, DW1, SW1, CS1 groups, NEVER tasks, withdrawn, hands
  off, exit owners, emergency claims) and no exit or emergency claim. SV1/SV2 evades ("Escape SV") stay members and
  keep their group, as do F5 cycle groups (except in the fall back), riders in melee with an enemy rider and (screen)
  a javelin rider already in a fire attack (its target in the forefield).
- The general: mounted, alive, not routing, CH1 men share, not worn (twai_genescape.worn), no GE1 job, no exit or
  emergency claim, not in melee with enemy foot, within CH1_WINDOW_S of the clash point, and his group is the GE4 slot
  ("General"), a GN1 job ("General GN1") or the GE3 keep-away ("General GE3 keeps off", "General GE3 holds"); not
  within CMD4_GEN_COOL_S after he left the group for a safety rule. Every other general group wins (GE1/GE2
  escapes and evades, SU1, GW2, H5 strike, rally, endgame, Claude).
- Ratio = sum over members of 1 / sum(1 / twai_gangpower.ratio(member, enemy)) (twai_cavhold.Ctx.value, no cap).
- Mode "solo" when the ratio without the general reaches CMD4_SOLO_R (he stays out: "the general is more important",
  the CS1 order); else "gen" when the ratio with him reaches CMD4_GEN_R; else no group.

States (tac._cmd4, game seconds from the state tick): hold, screen, charge, fall.
- hold -> screen (or charge at once when an enemy commits): a mode is reached; after a fall back only when hold
  lasted CMD4_STATE_S. No CMD4 groups in hold: the old rules (CH1, MC1, GE4, ...) as before.
- screen: skirmishers fire at the nearest enemy rider (attack with keep_range_m, the SK1 fire mode, as CS1); melee
  riders and the general move CMD4_SCREEN_M from the core towards the threat, CMD4_SIDE_M apart, facing it.
- charge (an enemy rider commits: in melee with a member, bound with own foot, within CMD4_CLASH_M of a member, or
  closing on a member within CMD4_COMMIT_M at CMD4_CLOSE_MPS or more): melee riders and the general attack it at a
  run; skirmishers keep firing at it while it is free and join the melee once it is bound with a member or own foot.
  The target is kept while it lives, does not rout and stays in reach; then screen again.
- fall (the mode ratio under its threshold minus CMD4_KEEP_D, the general gone with no solo ratio, the commander goal
  "save the army", or a running group losing its core or every enemy rider in reach): members ride to CH1's wait
  point behind the nearest own spears ("Cav group <id> falls back", a run judged by ESC1); the general goes back on
  his own orders when twai_escape.can_escape lets their way go, else he counter-charges the pursuer ("Cav group <id>
  counter <e>"). A fall back runs CMD4_FALL_S whatever else changes, then hold. A CS1 sweep dissolves the group at once.
- In screen or charge: the general leaving (a safety rule) keeps the group only at the solo keep value; a solo group
  under its keep value takes the general in when the ratio with him reaches CMD4_GEN_R.
Hooks of other modules (all read tac._cmd4 of this or the last tick, all False while CMD4_ON is off):
- member(tac, uid, now): twai_cavhold (late filter skip) ; "Cav group " in twai_cavhold.EXEMPT (CH1, IR1 JOBS).
- covers_general(tac, eid, now): twai_genguard._dangers (GE3 keep-away) while the general is in the group.
- escort_free(tac, eid, now): twai_genpos._update (GE4 escort threats): the general in the group, or the charge target.
- answers(tac, eid, now): twai_wingguard._apply (SP3b wing guard riders).
- st["cmd4_engaged"] (the charge target ids): twai_flankround._others (FR1 blockers, executor side).
- hold_general(tac, st, g, foes) (CMD4b, switch CMD4B_ON): Tactician.general_groups after withdraw and endgame. While
  holds_general (group in screen or charge with him at CMD4_GEN_R or more, he is safe), he gets the plain slot
  "General" and no SU1, GN1, GE1/GE2/GE5 escape, rescue, evade or strike takes him; the group releases him itself.
Log "CMD4:" only on a state change and when the general joins or leaves. Never raises ("CMD4 error: ..." once per
battle, the groups stay as they were). No import of twai_tactics.
"""
from twai_unitq import clamp_pt   # P2b T16 M5
import math
import sys

import twai_cavhold as CH
import twai_cmdhelp as CMDH   # CMD5a: a unit on another writer's loan is no candidate
import twai_easykill as EK   # GT2 EK1: an easy kill at a good ratio is charged, not screened (EK.EK1_ON)

CMD4_ON = True             # owner 23.11.: new switches on; False = the engine exactly as before
CMD4B_ON = True            # CMD4b (owner 24.11.): the general stays in a group that holds CMD4_GEN_R (hold_general)
CMD4_SOLO_R = 1.5          # owner 23.11.: the cavalry group without the general acts at this ratio
CMD4_GEN_R = 1.5           # owner 15.12. (was 2.0, owner 23.11.): ... with the general taking part at this ratio
CMD4_KEEP_D = 0.3          # guessed (orchestrator brief): a running group keeps on down to its threshold minus this
KU_CMD4_ON = True          # KU1 fix 15.12.: the solo, general and keep bars come from twai_judge (goal, kind), keep = T - KU1_HYST; False = the constants
CMD4_STATE_S = 5           # guessed: after a fall back the hold lasts at least this long (s)
CMD4_FALL_S = 10           # guessed: a fall back lasts this long (s), then hold
CMD4_SCREEN_M = 40.0       # guessed (brief: 30 to 50 m): screen point this far from the core towards the threat
CMD4_SIDE_M = 20.0         # guessed (CH1_SIDE_M): lateral spacing of several screeners
CMD4_CLASH_M = 40.0        # guessed (CH1_NEAR_M): an enemy rider this close to a member is the clash: charge
CMD4_COMMIT_M = 60.0       # guessed: an enemy rider closing on a member within this commits ...
CMD4_CLOSE_MPS = 1.5       # ... at this closing speed or more (WR1_CLOSE_MPS)
CMD4_RUN_M = 60.0          # guessed (CH1_RUN_M): a screen move runs beyond this distance
CMD4_GEN_COOL_S = 10       # guessed: after leaving for a safety rule the general rejoins at the earliest after this
CMD4_STALE_S = 2           # hooks ignore a group state older than this (s)
PREFIX = "Cav group "
ENGAGED = "cmd4_engaged"
GEN_TAKE = ("General GN1", "General GE3 keeps off", "General GE3 holds")   # besides the plain slot "General"
KEEP = ("Escape SV1", "Escape SV2")      # SV1/SV2 evades: members, their group stays
GUARD = "Guard general "                 # CMD4b: the plain Z13z7 guard box job "Guard general <uid>" (tactics)
CYCLE = ("F5",)                          # F5 cycle (charge, out ride): members, their group stays (not in a fall back)
CLAUDE = ("Claude:", "Plan:")
ACTIVE = ("screen", "charge")
INF = float("inf")


from twai_unitq import mod_get as _mod


from twai_unitq import mod_const as _val


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


def _r(v):
    return "none" if v is None or v == INF else "%.2f" % v


from twai_unitq import group_name as _name
from twai_unitq import err_mem as _err_mem   # P2b B err


def _mem(tac, now):
    m = tac.__dict__.get("_cmd4")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # new battle: time went backwards
        m = tac.__dict__["_cmd4"] = {"tick": None, "state": "hold", "t0": None, "was": False, "mode": None,
                                     "core": None, "gen": None, "gen_out": None, "ids": [], "ans": [], "tgt": None,
                                     "cnt": None, "err": False, "r": None, "said": None}
    return m


def _err(tac, m, e):
    _err_mem(tac, m, "CMD4 error: %s: %s", e)


def _fresh(m, now):
    if m is None or m.get("tick") is None:
        return False
    return now is None or 0 <= now - m["tick"] <= CMD4_STALE_S


# ---------------------------------------------------------------- public hooks of other modules
def member(tac, uid, now=None):
    """CH1 late filter: True when uid belongs to the running CMD4 group (screen, charge or fall back)."""
    if not CMD4_ON:
        return False
    m = tac.__dict__.get("_cmd4")
    return _fresh(m, now) and m["state"] in ACTIVE + ("fall",) and uid in m["ids"]


def answers(tac, eid, now=None):
    """SP3b: True when the screening or charging CMD4 group answers the enemy rider eid."""
    if not CMD4_ON:
        return False
    m = tac.__dict__.get("_cmd4")
    return _fresh(m, now) and m["state"] in ACTIVE and eid in m["ans"]


def covers_general(tac, eid, now=None):
    """GE3 keep-away: True when the general rides in the CMD4 group and the group answers eid."""
    if not CMD4_ON:
        return False
    m = tac.__dict__.get("_cmd4")
    return answers(tac, eid, now) and m.get("gen") is not None


def escort_free(tac, eid, now=None):
    """GE4 escort: True when the group with the general answers eid, or the group charges eid."""
    if not CMD4_ON:
        return False
    m = tac.__dict__.get("_cmd4")
    return covers_general(tac, eid, now) or (_fresh(m, now) and m["state"] == "charge" and eid == m.get("tgt"))


def _gen_bar(tac):
    """The ratio a running gen group must keep to hold the general: CMD4_GEN_R, or (KU1 fix 15.12., KU_CMD4_ON, live)
    the KU1 keep bar of the goal for the general riding with it."""
    return __import__("twai_judge").bar(tac, "general", keep=True, old=CMD4_GEN_R, on=KU_CMD4_ON)


def holds_general(tac, st, g, foes, now=None):
    """CMD4b (owner 24.11.): True when the screening or charging group of the last tick rides with the general g in
    mode gen at a ratio of CMD4_GEN_R or more, he is not routing, worn (twai_genescape.worn) or wavering, has no exit
    or emergency claim, and no enemy outside the group's answered riders touches him (GENERAL_ESC_CONTACT_M) or comes
    at him as a GE2 threat (twai_genfight.threats). Then no GE1/GE2/GE5 escape, SU1, GN1 or other general job takes
    him. False with CMD4_ON or CMD4B_ON off, and on any error."""
    if not (CMD4_ON and CMD4B_ON) or not g:
        return False
    try:
        m = tac.__dict__.get("_cmd4")
        now = st.get("tick") if now is None else now
        if not _fresh(m, now) or m["state"] not in ACTIVE or m.get("mode") != "gen" or m.get("gen") != g["id"] \
                or (m.get("r") or 0.0) < _gen_bar(tac) or g.get("routing"):
            return False
        GE = _mod("twai_genescape")
        lv = _level(tac, g["id"])
        if GE.worn(tac, g) or (lv is not None and lv >= _val("twai_spearring", "SR1_WAVER_LEVEL", 4.0)) \
                or _claim_cls(tac, g["id"], now) in ("exit", "emergency"):
            return False
        cover = set(m.get("ans") or ()) | {m.get("tgt")}
        reach = float(GE._T(tac).GENERAL_ESC_CONTACT_M)
        if any(e["id"] not in cover and not e.get("routing") and _d(_p(e), _p(g)) < reach for e in foes):
            return False
        return not any(e["id"] not in cover for e in _mod("twai_genfight").threats(tac, st, g, foes))
    except Exception as e:  # noqa: BLE001
        _err(tac, tac.__dict__.get("_cmd4"), e)
        return False


def hold_general(tac, st, g, foes):
    """Hook in Tactician.general_groups (after withdraw and endgame, before SU1/GN1, escape, rescue, evade, strike):
    while holds_general, the general gets the plain slot group "General" at his place (CMD4 takes it this tick and
    gives the group's order), else None (the old rules)."""
    if not holds_general(tac, st, g, foes):
        return None
    m = tac.__dict__["_cmd4"]
    if m.get("said") != g["id"]:
        m["said"] = g["id"]
        tac.log("CMD4b: general %s stays in the cavalry group (ratio %s, needs %.1f): no escape, SU1 or GN1 job" % (
            g["id"], _r(m.get("r")), _gen_bar(tac)))
    p = _p(g)
    return {"name": "General", "units": [g["id"]], "task": "move", "to": [p[0], p[1]], "shape": "free",
            "positions": [{"unit": g["id"], "x": p[0], "z": p[1]}]}


# ---------------------------------------------------------------- who belongs to the group
from twai_unitq import h1_level as _level


def _claim_cls(tac, uid, now):
    try:
        c = _mod("twai_arbclaim").claim_of(tac, uid, now)
        return (c or {}).get("cls")
    except Exception:  # noqa
        return None


def _foot_melee(ctx, u):
    return bool(CH._touch(u, [e for e in ctx.fight if not CH.rider(ctx.tac, e)]))


def _skirm(tac, u):
    return CH._javelin(tac, u) and not CH._ammo_spent(u)


def _fire(tac, st, u, g):
    if (g or {}).get("task") != "attack":
        return False
    if g.get("keep_range_m"):
        return True
    return CH._fire(tac, st, u, g)


def candidates(ctx, groups, now):
    """{uid: (unit, group, keep)} for the riders of the cavalry formation that may belong to the group (not the general).
    keep: the member's group stays ("Escape SV", F5, melee with an enemy rider)."""
    tac, st = ctx.tac, ctx.st
    C1 = _mod("twai_command")
    T = C1._T(tac)
    wav = _val("twai_spearring", "SR1_WAVER_LEVEL", 4.0)
    out = {}
    for u in ctx.own:
        uid = u["id"]
        if CH._general(tac, u) or u.get("routing") or not CH.rider(tac, u) or not CH._share_ok(tac, u):
            continue
        try:
            if C1._formation(tac, u, T) != "cavalry":
                continue
        except Exception:  # noqa
            continue
        g = next((x for x in groups if uid in (x.get("units") or ())), None)
        if g is None:
            continue
        name = _name(g)
        lv = _level(tac, uid)
        if (lv is not None and lv >= wav) or name.startswith(CLAUDE) or _foot_melee(ctx, u) \
                or _claim_cls(tac, uid, now) in ("exit", "emergency"):
            continue
        if name.startswith(KEEP):
            if uid in (getattr(tac, "withdrawn", None) or ()) or uid in (getattr(tac, "hands_off", None) or ()):
                continue
            out[uid] = (u, g, True)
            continue
        if CMD4B_ON and name == GUARD + uid and CH.rider(tac, ctx.by.get(g.get("target") or "") or {}):
            out[uid] = (u, g, True)   # CMD4b: the Z13z7 guard box on an enemy rider: a member, its guard order stays
            continue
        if CH.exempt(tac, st, u, g, now):
            continue
        if CMDH.lent(tac, uid, "CMD4"):   # CMD5a: on loan to SU1, H4, MC1 or PR2
            continue
        melee = bool(CH._touch(u, [e for e in ctx.fight if CH.rider(tac, e)]))
        if not (melee or name.startswith(CYCLE)) and _mod("twai_advhint").cmd4_yields(tac, uid):
            continue   # FX1: a live ADV45 missile focus hint (Claude's target) wins over a CMD4 membership
        out[uid] = (u, g, melee or name.startswith(CYCLE))
    return out


def general(ctx, groups, m, now):
    """(general unit, group) when CMD4 may take the general this tick, else (None, why or None)."""
    tac, st = ctx.tac, ctx.st
    gu = next((u for u in ctx.own if CH._general(tac, u)), None)
    if gu is None or not CH.rider(tac, gu) or gu.get("routing") or not CH._share_ok(tac, gu):
        return None, None
    g = next((x for x in groups if gu["id"] in (x.get("units") or ())), None)
    name = _name(g)
    if g is None or not (name == "General" or name.startswith(GEN_TAKE)):
        return None, name or "no group"
    GE = _mod("twai_genescape")
    try:
        if GE.job(tac, now) or GE.worn(tac, gu):
            return None, "GE1"
    except Exception:  # noqa
        pass
    lv = _level(tac, gu["id"])
    if lv is not None and lv >= _val("twai_spearring", "SR1_WAVER_LEVEL", 4.0):
        return None, "wavering"
    if _claim_cls(tac, gu["id"], now) in ("exit", "emergency"):
        return None, "emergency claim"
    if _foot_melee(ctx, gu):
        return None, "in melee with foot"
    out = m.get("gen_out")
    if out is not None and 0 <= now - out < CMD4_GEN_COOL_S:
        return None, "left %d s ago" % (now - out)
    return gu, g


def value(ctx, team, enemies):
    """The group's ratio: every member with its full twai_gangpower score (no javelin cap, no javelin damage)."""
    if not enemies:
        return INF
    team = _mod("twai_gen4").counted(ctx, team, enemies)   # GEN4 F1: no evading member, only members in reach
    if not team:
        return 0.0
    s = sum(1.0 / max(1e-6, sum(1.0 / ctx.ratio(a, f) for f in enemies)) for a in team)
    return s * _mod("twai_gangpower").flank_u(getattr(ctx, "tac", None), team, enemies)   # GP2: flank by count (1.0 off)


def _core(ctx, cand, m, prey):
    """The skirmisher the group forms round: the old core while it qualifies, else the one nearest to an enemy rider."""
    sk = [u for u, _g, _k in cand.values() if _skirm(ctx.tac, u)]
    if not sk:   # CMD4 fix 15.12.: no skirmisher: the job book's pack (melee riders) forms the group
        sk = _mod("twai_cavjob").pack_riders(ctx.tac, [u for u, _g, _k in cand.values()], ctx.st.get("tick"))
    if not sk or not prey:
        return None
    old = next((u for u in sk if u["id"] == m.get("core")), None)
    if old is not None:
        return old
    return min(sk, key=lambda u: (min(_d(_p(u), _p(f)) for f in prey), u["id"]))


def _bound_to(ctx, e, team):
    """Who holds enemy e in melee: a group member or own foot (artillery, elephants), else None."""
    hit = CH._touch(e, team) or CH._touch(e, ctx.own_nc)
    return hit[0] if hit else None


def _commit(ctx, team, enemies, now):
    """(enemy, why) for the enemy rider that commits on the group, nearest first, else (None, None)."""
    SV = _mod("twai_skirmevade")
    team = _mod("twai_gen4").counted(ctx, team)   # GEN4 F1: an evading member is no reason to charge
    best = None
    for e in enemies:
        if not CH.rider(ctx.tac, e):
            continue
        why = None
        hit = CH._touch(e, team)
        if hit:
            why = "in melee with %s" % hit[0]["id"]
        elif ctx.bound(e):
            why = "bound with own foot %s" % CH._touch(e, ctx.own_nc)[0]["id"]
        else:
            for a in sorted(team, key=lambda x: (_d(_p(x), _p(e)), x["id"])):
                d = _d(_p(a), _p(e))
                if d <= CMD4_CLASH_M:
                    why = "within %d m of %s" % (CMD4_CLASH_M, a["id"])
                    break
                if d <= CMD4_COMMIT_M:
                    try:
                        v = SV.approach(ctx.tac, e, a, now)
                    except Exception:  # noqa
                        v = None
                    if v is not None and v >= CMD4_CLOSE_MPS:
                        why = "closes on %s at %.1f m/s" % (a["id"], v)
                        break
        if why is None:
            continue
        k = min(_d(_p(e), _p(a)) for a in team) if team else 0.0
        if best is None or (k, e["id"]) < best[0]:
            best = ((k, e["id"]), e, why)
    return (best[1], best[2]) if best else (None, None)


# ---------------------------------------------------------------- orders
def _keep_range(tac, st, u):
    try:
        r = _mod("twai_pilanow").rng(u, dict(st, pj2_db=getattr(tac, "db", None)))
    except Exception:  # noqa
        r = None
    return round(_val("twai_cavsweep", "CS1_KEEP_FRAC", 0.8) * r) if r else _val("twai_cavsweep", "CS1_KEEP_M", 80.0)


def _attack(tac, st, u, e, what, fire=False, melee=False):
    g = {"name": PREFIX + "%s %s %s" % (u["id"], what, e["id"]), "units": [u["id"]], "task": "attack",
         "target": e["id"], "run": True, "on_target_lost": "halt"}
    if fire:
        g["keep_range_m"] = _keep_range(tac, st, u)
    if melee:
        g["melee"] = True
    return g


def _move(tac, u, pt, face, what, run=None):
    pt = clamp_pt(tac, pt)   # P2b T16 M5
    return {"name": PREFIX + "%s %s" % (u["id"], what), "units": [u["id"]], "task": "move", "to": [pt[0], pt[1]],
            "shape": "free", "positions": [{"unit": u["id"], "x": pt[0], "z": pt[1]}], "face": [face[0], face[1]],
            "run": (_d(_p(u), pt) > CMD4_RUN_M) if run is None else run}


def screen_points(core, threat, n):
    """n points CMD4_SCREEN_M from the core towards the threat, CMD4_SIDE_M apart across that line."""
    c, t = _p(core), _p(threat)
    dx, dz = t[0] - c[0], t[1] - c[1]
    L = math.hypot(dx, dz) or 1.0
    dx, dz = dx / L, dz / L
    base = (c[0] + dx * CMD4_SCREEN_M, c[1] + dz * CMD4_SCREEN_M)
    out = []
    for k in range(n):
        s = 0.0 if k == 0 else CMD4_SIDE_M * ((k + 1) // 2) * (1 if k % 2 else -1)
        out.append((base[0] - dz * s, base[1] + dx * s))
    return out


def _nearest(u, es):
    return min(es, key=lambda e: (_d(_p(u), _p(e)), e["id"]))




def _target_ok(ctx, g):
    e = ctx.by.get((g or {}).get("target") or "")
    return e is not None and e.get("side") == "E" and (e.get("men") or 0) > 0 and not e.get("routing") \
        and e.get("visible") is not False


def _put(groups, new):
    for uid, g in new.items():
        at = next((i for i, x in enumerate(groups) if uid in (x.get("units") or ())), None)
        CH.LK.put(groups, uid, g, at)


def _orders(ctx, groups, m, team, cand, gu, gg, core, ens, tgt):
    """Screen or charge orders of this tick for the members (kept groups stay)."""
    tac, st = ctx.tac, ctx.st
    new, screeners = {}, []
    for u in team:
        uid = u["id"]
        c = cand.get(uid)
        if c is not None and c[2]:
            continue   # its group stays: SV1/SV2 evade, F5 cycle, melee with an enemy rider
        g = c[1] if c is not None else gg
        skirm = c is not None and _skirm(tac, u)
        if tgt is not None:
            if skirm:
                bound = _bound_to(ctx, tgt, [x for x in team if x["id"] != uid])
                new[uid] = _attack(tac, st, u, tgt, "charges", fire=bound is None, melee=bound is not None)
            else:
                new[uid] = _attack(tac, st, u, tgt, "charges")
        elif skirm:
            if not (_fire(tac, st, u, g) and _target_ok(ctx, g)):
                new[uid] = _attack(tac, st, u, _nearest(u, ens), "skirmishes", fire=True)
        else:
            screeners.append(u)
    if screeners:
        threat = _nearest(core, ens)
        screeners.sort(key=lambda u: (CH._general(tac, u), u["id"]))   # the general takes the last slot
        for u, pt in zip(screeners, screen_points(core, threat, len(screeners))):
            G4 = _mod("twai_gen4")   # GEN4 F2: the general's screen point off enemy shock riders and pikes
            sp = G4.screen_at(ctx, u, pt) if CH._general(tac, u) else pt
            new[u["id"]] = G4.slot_group(tac, st, u) if sp is None else \
                _move(tac, u, sp, _p(threat), "screens %s" % threat["id"])
    _put(groups, new)
    for uid, g in new.items():   # ARB5 fix 15.12.: a charge is a rider offer the resolver values
        if g.get("task") == "attack":
            _mod("twai_arb5rider").offer(tac, uid, "CMD4", g, "charge", g.get("target"), None)


def _fall_orders(ctx, groups, m, cand, gu, gg, foes, now):
    """Fall back: members to CH1's wait point (ESC1 judges the run). The general (ESC1 never judges him) keeps his own
    orders unless twai_escape.can_escape says their way turns his back on a faster or closer pursuer: then he
    counter-charges it. A general CMD4 may not take (a safety rule owns him) is left alone."""
    tac, st = ctx.tac, ctx.st
    new = {}
    for uid in m["ids"]:
        c = cand.get(uid)
        if c is None or _name(c[1]).startswith(KEEP) or _name(c[1]) == GUARD + uid:   # CMD4b: a guard keeps guarding
            continue
        u = c[0]
        pt, _s = CH.spear_at(ctx, u, {})
        new[uid] = _move(tac, u, pt, (pt[0] + ctx.fwd[0] * 100.0, pt[1] + ctx.fwd[1] * 100.0), "falls back", run=True)
    if m.get("gen") is not None and gu is not None and gu["id"] == m["gen"]:
        ESC = _mod("twai_escape")
        to0 = ESC.dest(gg, gu, ctx.by) if isinstance(gg, dict) else None
        to = _mod("twai_gen4").fall_dest(tac, st, gu, to0, foes)   # GEN4 F3: his slot, never his own position
        res = None
        if to is not None:
            try:
                res = ESC.can_escape(tac, st, gu, to, foes, now=now)
            except Exception:  # noqa
                res = None
        if res is not None and not res[0]:
            e = res[1]
            if m.get("cnt") != e["id"]:
                m["cnt"] = e["id"]
                tac.log("CMD4: general %s cannot ride back (%s %s): counter-charges %s" % (gu["id"], e["id"], res[2],
                                                                                          e["id"]))
            new[gu["id"]] = _attack(tac, st, gu, e, "counter")
        elif to is not None and to != to0:   # GEN4 F3: his own orders keep him standing: he rides to his slot
            new[gu["id"]] = _mod("twai_gen4").slot_group(tac, st, gu, to, foes)
            if m.get("cnt") != "slot":
                m["cnt"] = "slot"
                tac.log("CMD4: general %s rides back to his slot (%.0f, %.0f) (GEN4)" % (gu["id"], to[0], to[1]))
        elif m.get("cnt") != "back":
            m["cnt"] = "back"
            tac.log("CMD4: general %s rides back on his own orders (no faster or closer pursuer)" % gu["id"])
    _put(groups, new)


# ---------------------------------------------------------------- the state
def _set(tac, m, now, state, text):
    if state == m["state"]:
        return
    if m["state"] in ACTIVE + ("fall",):
        m["was"] = True
    m["state"], m["t0"] = state, now
    if state != "charge":
        m["tgt"] = None
    if state == "hold":
        m.update(mode=None, gen=None, ids=[], ans=[], cnt=None, core=None, r=None, said=None)
    if text:
        tac.log("CMD4: " + text)


def _gen_note(tac, m, gid, on, why, now):
    """The general joins or leaves the group: state and one log line (only on a change)."""
    was = m.get("gen")
    if on and was is None:
        m["gen"] = gid
        tac.log("CMD4: general %s joins the cavalry group (%s)" % (gid, why))
    elif not on and was is not None:
        m["gen"], m["gen_out"], m["said"] = None, now, None
        tac.log("CMD4: general %s leaves the cavalry group (%s)" % (was, why))


def apply(tac, st, groups, foes=None):
    """Tactician.step hook (field, after CS1, before CH1): the cavalry group's state and orders. Never raises."""
    if not CMD4_ON:
        return
    m = None
    try:
        now = st.get("tick") or 0
        m = _mem(tac, now)
        st.pop(ENGAGED, None)
        if not CH.field(tac, st) or not _mod("twai_command").field(tac):
            _set(tac, m, now, "hold", "cavalry group dissolved (no field step)")
        else:
            _apply(tac, st, groups, foes if foes is not None else tac.foes(st), m, now)
            P2 = _mod("twai_pursuit2")   # PU2: the cavalry leader rides down routers (switch twai_pursuit2.PU2_ON)
            if P2.PU2_ON:
                P2.apply(tac, st, groups, foes)
            HX = _mod("twai_cmdharass")   # CMD4e: stand-off sorties of the missile riders (twai_cmdharass.CMD4E_ON)
            if HX.CMD4E_ON:
                HX.apply(tac, st, groups, foes)
            BT = _mod("twai_cmdbait")   # CMD4f: the bait plan's strike waiters (twai_cmdbait.CMD4F_ON)
            if BT.CMD4F_ON:
                BT.apply(tac, st, groups, foes)
        m["tick"] = now
    except Exception as e:  # noqa: BLE001
        _err(tac, m, e)


def _bar(ctx, core, x, near, gen, old, keep=False):
    """The ratio bar of the group: CMD4_SOLO_R / CMD4_GEN_R (old; keep: minus CMD4_KEEP_D), or (KU1 fix 15.12., KU_CMD4_ON,
    twai_judge live) T of the goal for the kind of the core against its target (the general riding with it: general),
    keep: T - KU1_HYST."""
    KU = __import__("twai_judge")
    if not KU.is_live(KU_CMD4_ON):
        return old - (CMD4_KEEP_D if keep else 0.0)
    x = x or (near[0] if near else None)
    kind = "general" if gen else KU.kind_of(ctx.tac, ctx.st, core, x, False, ctx.own) if x is not None else "rider_rider"
    return KU.bar(ctx.tac, kind, keep=keep, old=old, on=KU_CMD4_ON)


def _ku1(ctx, core, x, near, r, go, thr, old_go=None):
    """W2.1 KU1 shadow: the group core against the committed target (else the first rider in reach) with the group's
    value r, its answer (act / keep) and its threshold. Shadow: changes nothing. KU1 fix 15.12.: live, it counts the
    answer used (the bars above) beside the old one (old_go: the constants' answer)."""
    try:
        KU = __import__("twai_judge")
        x = x or (near[0] if near else None)
        if KU.KU1_MODE != "off" and core is not None and x is not None:
            live = KU.is_live(KU_CMD4_ON)
            KU.record(ctx.tac, ctx.st, "CMD4", core, x, KU.kind_of(ctx.tac, ctx.st, core, x, False, ctx.own), r, go,
                      go if old_go is None or not live else old_go, thr, on=KU_CMD4_ON)
    except Exception as e:  # noqa: BLE001
        __import__("twai_diag").swallow(getattr(ctx.tac, "log", None), "KU1", e)


def _ids(xs):
    return ", ".join(sorted(x["id"] for x in xs))


def _plus(es, *more):
    out = list(es)
    for x in more:
        if x is not None and all(x["id"] != f["id"] for f in out):
            out.append(x)
    return out


def _apply(tac, st, groups, foes, m, now):
    ctx = CH.Ctx(tac, st, {"u": {}})
    ctx.g4_groups = groups   # GEN4 F1: this tick's group names show the evading members
    W = CH.CH1_WINDOW_S
    save = (((getattr(tac, "board", None) or {}).get("goal") or {}).get("army")) == "save the army"
    cand = candidates(ctx, groups, now)
    CJ = _mod("twai_cavjob")   # CMD4 fix 15.12.: the job book offers rear and pack jobs (switch CJ.CMD4_JOB_ON)
    if CJ.CMD4_JOB_ON:
        CJ.step(ctx, cand, groups, now)
    gu, gg = general(ctx, groups, m, now)
    prey = [f for f in ctx.fight if CH.rider(tac, f) and CH._share_ok(tac, f)]   # free and bound enemy riders
    core = _core(ctx, cand, m, prey)
    c = _p(core) if core is not None else None
    free = {f["id"] for f in ctx.free}
    near = [f for f in prey if c is not None and ctx.eta(f, c) <= W]
    ens = [f for f in near if f["id"] in free]
    team_s = [u for u, _g, _k in cand.values() if c is not None and ctx.eta(u, c) <= W]
    gen_in = gu is not None and c is not None and ctx.eta(gu, c) <= W
    with_g = team_s + ([gu] if gen_in else [])
    gwhy = gg if isinstance(gg, str) else "out of reach" if gu is not None else "not mounted or gone"
    dissolve = "CS1 sweep runs" if any(_name(g).startswith("CS1 ") for g in groups) else \
        "no skirmisher" if core is None else "no enemy rider in reach" if not near else None
    if dissolve == "no skirmisher" and CMD4B_ON and m.get("core"):   # CMD4b: say why the core is no member any more
        og = _name(next((x for x in groups if m["core"] in (x.get("units") or ())), None))
        cu = ctx.by.get(m["core"])
        dissolve = "core %s under %s" % (m["core"], og) if og and cu is not None and _skirm(tac, cu) else dissolve
    CS = _mod("twai_cmdstay")   # CMD4c: no fall back while the general helps a member in melee (switch CS.CMD4C_ON)
    if CS.CMD4C_ON and CS.stay(ctx, groups, m, core, gu, gg, dissolve, now):
        return
    G4 = _mod("twai_gen4")
    if G4.core_evades(ctx, core):   # GEN4 F1: no general round an evading core; in mode gen the group falls back
        gen_in, with_g = False, team_s
        if m["state"] in ACTIVE and m.get("mode") == "gen" and m.get("gen") is not None:
            G4.leaves(tac, m, m["gen"], core, now)
            _set(tac, m, now, "fall", "cavalry group falls back (core %s evades): %s" % (core["id"], ", ".join(m["ids"])))
    if m["state"] == "fall":   # a fall back runs its time whatever else changed (the runs, the general's way back)
        if now - (m["t0"] or now) < CMD4_FALL_S:
            _fall_orders(ctx, groups, m, cand, gu, gg, foes, now)
            return
        _set(tac, m, now, "hold", "cavalry group back to hold (fall back over)")
        return
    if dissolve:
        if m["state"] in ACTIVE and dissolve != "CS1 sweep runs":   # no back turned: the general's way gets ESC1's test
            _set(tac, m, now, "fall", "cavalry group falls back (%s): %s" % (dissolve, ", ".join(m["ids"])))
            _fall_orders(ctx, groups, m, cand, gu, gg, foes, now)
        else:
            _set(tac, m, now, "hold", "cavalry group dissolved (%s)" % dissolve)
        return
    tgt = ctx.by.get(m.get("tgt") or "") if m["state"] == "charge" else None
    if tgt is not None and (tgt.get("routing") or (tgt.get("men") or 0) <= 0 or tgt.get("visible") is False
                            or all(tgt["id"] != f["id"] for f in near)):
        tgt = None
    if m["state"] == "hold":
        if save or (m["was"] and now - (m["t0"] or now) < CMD4_STATE_S):
            return
        mode, team = None, team_s
        cm, cwhy = _commit(ctx, team_s, near, now)
        r = value(ctx, team_s, _plus(ens, cm))
        solo_r = _bar(ctx, core, cm, near, False, CMD4_SOLO_R)   # KU1 fix 15.12.: KU1's bars (live), else the constants
        if r >= solo_r:
            mode, need = "solo", "%s without the general, needs %.1f" % (_r(r), solo_r)
        elif gen_in:
            cm, cwhy = _commit(ctx, with_g, near, now)
            r_s, r = r, value(ctx, with_g, _plus(ens, cm))
            gen_r = _bar(ctx, core, cm, near, True, CMD4_GEN_R)
            if r >= gen_r:
                mode, team, need = "gen", with_g, "%s with the general, needs %.1f" % (_r(r), gen_r)
        _ku1(ctx, core, cm, near, r, mode is not None, CMD4_GEN_R if mode == "gen" or (mode is None and gen_in)
             else CMD4_SOLO_R, r >= CMD4_SOLO_R or (gen_in and r >= CMD4_GEN_R))   # W2.1 / KU1 fix: the answer used
        if mode is None:
            return
        if cm is None and EK.EK1_ON:   # GT2 EK1: no rider commits: an easy kill at a good ratio is charged
            cm, cwhy = EK.pick(ctx, team, ens, r, now)
        m["mode"], m["r"] = mode, r
        if cm is not None:
            m["tgt"] = cm["id"]
            _set(tac, m, now, "charge", "cavalry group charges %s (%s; ratio %s): %s" % (cm["id"], cwhy, need,
                                                                                          _ids(team)))
        else:
            _set(tac, m, now, "screen", "cavalry group screens against %s (ratio %s): %s" % (_ids(ens), need,
                                                                                              _ids(team)))
        if mode == "gen":
            _gen_note(tac, m, gu["id"], True, "ratio %s with him, %s without" % (_r(r), _r(r_s)), now)
    else:
        mode = m.get("mode")
        if mode == "gen" and not gen_in:
            _gen_note(tac, m, None, False, gwhy, now)
            mode = "solo"
        team = with_g if mode == "gen" else team_s
        cm, cwhy = _commit(ctx, team, near, now)
        r = value(ctx, team + _mod("twai_huntchain").melee_mates(ctx, team, tgt or cm),   # GH5: own units in melee
                  _plus(ens, tgt, cm))                                                 # with the target count
        keep = _bar(ctx, core, tgt or cm, near, mode == "gen", CMD4_GEN_R if mode == "gen" else CMD4_SOLO_R, True)
        keep_old = (CMD4_GEN_R if mode == "gen" else CMD4_SOLO_R) - CMD4_KEEP_D   # KU1 fix 15.12.: the constants' bar
        if mode == "solo" and r < keep and gen_in:
            cm2, why2 = _commit(ctx, with_g, near, now)
            r2 = value(ctx, with_g, _plus(ens, tgt, cm2))
            if r2 >= _bar(ctx, core, cm2, near, True, CMD4_GEN_R):
                _gen_note(tac, m, gu["id"], True, "ratio %s with him, %s without" % (_r(r2), _r(r)), now)
                mode, team, r, cm, cwhy = "gen", with_g, r2, cm2, why2
                keep = _bar(ctx, core, cm, near, True, CMD4_GEN_R, True)
                keep_old = CMD4_GEN_R - CMD4_KEEP_D
        m["mode"], m["r"] = mode, r
        _ku1(ctx, core, tgt or cm, near, r, not (save or r < keep), keep, not (save or r < keep_old))   # W2.1 / KU1 fix
        if save or r < keep:
            _set(tac, m, now, "fall", "cavalry group falls back (%s): %s" % (
                "goal save the army" if save else "ratio %s under %.1f" % (_r(r), keep), _ids(team)))
            m["ans"] = []
            _fall_orders(ctx, groups, m, cand, gu, gg, foes, now)
            return
        if tgt is None and cm is None and EK.EK1_ON:   # GT2 EK1: the screen charges an easy kill
            cm, cwhy = EK.pick(ctx, team, ens, r, now)
        if tgt is None and cm is not None:
            if m["state"] == "screen":
                _set(tac, m, now, "charge", "cavalry group charges %s (%s; ratio %s)" % (cm["id"], cwhy, _r(r)))
            m["tgt"] = cm["id"]
        elif m["state"] == "charge" and tgt is None:
            _set(tac, m, now, "screen", "cavalry group screens again (charge target gone; ratio %s)" % _r(r))
    # ------------------------------------------------ orders of the screen or charge state
    if m.get("mode") != "gen" and m.get("gen") is not None:
        _gen_note(tac, m, None, False, "not needed", now)
    tgt = ctx.by.get(m.get("tgt") or "") if m["state"] == "charge" else None
    m["ids"] = [u["id"] for u in team]
    m["core"] = core["id"]
    m["ans"] = sorted({f["id"] for f in _plus(ens, tgt)})
    if not ens and tgt is None:
        return
    _orders(ctx, groups, m, team, cand, gu, gg, core, ens or [tgt], tgt)
    if tgt is not None:
        st[ENGAGED] = [tgt["id"]]
