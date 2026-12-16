"""test_twai_cmd6b.py - CMD6b: the line 1 leader (twai_cmdlead.py, Plan_CMD6b.md): one target owner per line 1 unit,
advance, hold, close up, refuse. The seed 1 simulator of test_twai_tactics plus synthetic scenes in metres (the line
faces +z from the anchor (0, 0), lateral = x), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_cmd6b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old forecast, CS1 and CMD4 bars (FC 1.2 / 2.0, CS1 2.0, CMD4 1.5), the simulated battle counts flips under them; the live KU1 bars are tested in test_twai_ku1_live_1512
__import__("twai_wingpic").REPLY1_PIC_ON = False   # REPLY1 fix 15.12. pin: the wing picture changes this pinned battle (off run: flank 44, rear 16, own 5, foe 7, max switches 8 vs the pinned 25/35/4/8/10)
__import__("twai_genpos").GE4_RUN_FAR_ON = __import__("twai_gencover").CMD3G_ON = False   # GE4 fix and CMD3 fix 15.12. pin: the general runs to his slot and the riders and foot come to a general under attack; these pinned seed 1 battles change (their exact numbers are checked)
import twai_pursuit2 as _P2PIN   # noqa: E402
_P2PIN.PU2_PLAYER_HOPELESS_ON = False   # PU2 fix 14.12.: this file expects riders that chase routers; the gate itself is tested in test_twai_pu2_hopeless.py
__import__("twai_giveup").LOST1F_ON = False   # LOST1 fix 08.12. pin: the simulated battle compares CMD6b on/off, not the withdraw timing
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12. (owner: all ratios from stats): pins the exact seed 1 battle before CMD6b (cost numbers)
__import__("twai_overranks").CMD7D_ON = False   # this test pins exact simulated battles measured before CMD7d (CMD7d on: flank 29, rear 42, own 3, foe 8, max switches 8 vs the pinned 25/35/4/8/10)
import twai_bracecharge as _BRP  # noqa: E402
_BRP.BR1_ON = _BRP.BR1B_ON = False   # pin 01.12. (BR1): BR1 braces change this simulated battle fingerprint (the switch-off battle before CMD6b)
import twai_genplus as _GN1FP  # noqa: E402
_GN1FP.GN1F_ON = False   # pin 06.12. (GN1f): the general goes straight in on the pinned E1.1 at tick 120 (routs 145), which changes this battle (off: flank 44, rear 21, own 5)
import copy
import json
import os
import sys

import twai_cmdgoal as CG
import twai_cmdlead as LD
import twai_cmdline as CL
import twai_cmdskirm as CM7B
import twai_command as CMD
import twai_formation as CO
import twai_frontface as FC
import twai_lineintact as LI
import twai_linewait as LW
import twai_tactics as T
import test_twai_tactics as TT
__import__("twai_missiletype").MTY1_ON = False   # pin 07.12. (MTY1): the type target preferences change this simulated battle (off: flank 25, rear 38, own 3)
import twai_cavexit as CXP  # noqa: E402
__import__("twai_idlerider").SPV1_ON = False   # pin 07.12. (SPV1): the rider evade moves change this simulated battle
__import__("twai_grpcheck").GRP1_ON = False   # pin 07.12. (GRP1): the board checks group moves, which changes this simulated battle (off: flank 25, rear 33, own 3, max switches 8)
CXP.CX1_ON = False   # pin 01.12. (CX1): the losing riders' exits change this simulated battle (own lost 3, not 4)
import twai_hammercommit as HCCP  # noqa: E402
HCCP.HC1C_ON = False   # pin 05.12. (HC1c): F5 stay, A1.10 attacks E1.1 at tick 119 instead of its arc (flank 46, rear 7)
import twai_brace as WS1BP  # noqa: E402
import twai_pairfront as PR1BP  # noqa: E402
WS1BP.WS1B_ON = PR1BP.PR1B_ON = False   # pin 02.12. (WS1b/PR1b): braced pikes keep their front foe; this changes the
# simulated battle fingerprint (flank 29, rear 38, max switches 11 off); PG1b no doubling stays green with them on
import twai_propose as PROP  # noqa: E402
PROP.ARB5_MODE = "shadow"   # pin 05.12. (GOLIVE1): ARB5 live changes this simulated battle fingerprint (flank 40,
# rear 15, max switches 11 off; on 7 switches)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (LD.CMD6B_ON, CL.CMD6A_ON, CMD.CMD1_ON, CG.CMD2_ON, CG.CMD2B_ON)
fails, N = [], [0]
PIKE, SWORD, GEN = "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen", "Rom_General"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def tactician(logs, roles, st, phase="engage"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": "attack"}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.battle = {"kind": "field", "ai": "attacker"}
    t.notes, t.tick = {}, st["tick"]
    return t


def board(tick, army, tasks, own, enemy, contact=None, weak=(), big=None):
    """A hand board of the CMD1 shape with a CMD2 goal (own/enemy: sector -> ids)."""
    secs = {s: {"own": list(own.get(s, ())), "enemy": list(enemy.get(s, ())), "contact": (contact or {}).get(s, 0),
                "cls_stable": "weak" if s in weak else "even", "ratio": 0.5 if s in weak else 1.0, "lost": 0}
            for s in ("left", "centre", "right")}
    units = {uid: {"sector": s} for s in own for uid in own[s]}
    b = {"tick": tick, "sectors": secs, "goal": {"army": army, "main": None, "sectors": dict(tasks), "formations": {}},
         "formations": {"line1": {"members": sorted(units), "units": units, "contact": sum((contact or {}).values()),
                                  "held": []}}}
    if big is not None:
        b["big"] = big
    return b


def gof(groups):
    return {u: g for g in groups for u in g.get("units") or []}


def pt(g, uid):
    return next(((q["x"], q["z"]) for q in g.get("positions") or [] if q.get("unit") == uid), None)


def free(name, pts):
    return {"name": name, "units": [u for u, _x, _z in pts], "task": "move", "shape": "free", "run": False,
            "to": [0.0, 0.0], "positions": [{"unit": u, "x": float(x), "z": float(z)} for u, x, z in pts]}


def step(t, b, st, groups, k):
    """One settle at tick k on fresh copies (the writers rebuild their groups every tick)."""
    st = dict(st, tick=k)
    b["tick"], t.tick = k, k
    t.board = b
    gs = copy.deepcopy(groups)
    LD.settle(t, st, gs, t.foes(st))
    return gs


def sim(on, uid="A1.7", t0=195, t1=210):
    """test_twai_tactics seed 1; the tac.assign targets of uid over ticks t0..t1."""
    LD.CMD6B_ON = on
    seen, orig = [], T.Tactician.step

    def wrap(self, st, ex_status=None):
        r = orig(self, st, ex_status)
        if t0 <= st["tick"] <= t1:
            seen.append((self.assign.get(uid) or (None,))[0])
        return r
    T.Tactician.step = wrap
    # CMD7b moves the missile foot before contact by design (skirmish line), which changes this pinned seed 1
    # battle; the numbers of checks 1, 4 and 5 are those of the battle without CMD7b. LA1c (PA1's kept detour side and
    # the tie toward the line centre) changes it too: pinned off the same way. FC1 (idle line groups in engage face
    # the enemies near them) turns the Line 1/Line 2 slots: pinned off too.
    keep7b, CM7B.CMD7B_ON = CM7B.CMD7B_ON, False
    keepla, LW.LA1C_ON = LW.LA1C_ON, False
    keepfc, FC.FC1_ON = FC.FC1_ON, False
    # FLD7 (more mass: line 2 units overlap his line ends, then wrap a wing) changes this battle: pinned off too
    import twai_widenline as WL
    keepwl, WL.FLD7_ON = WL.FLD7_ON, False
    # LF2 (line 1 one front, line 2 takes flank and rear threats, FLD7 keeps its wing) changes this battle: pinned off
    import twai_onefront as OF
    keeplf, OF.LF2_ON = OF.LF2_ON, False
    # GEN3 (the general strikes the rear of bound foot) changes this battle too: pinned off
    import twai_genrear as GR3
    keepg3, GR3.GEN3_ON = GR3.GEN3_ON, False
    import twai_strikecycle as SC   # CYC1 (pull out along the approach) changes it as well: pinned off
    import twai_pikefront as PF   # PIKE1 (other units first against pikes, no way through them): pinned off too
    keeppf, PF.PIKE1_ON = PF.PIKE1_ON, False
    import twai_bindfirst as BFG   # BF1 own foe fix (01.12.2026) changes this battle too: pinned off
    keepbf, BFG.BF1_OWN_FOE_ON = BFG.BF1_OWN_FOE_ON, False
    keepsc, SC.CYC1_ON = SC.CYC1_ON, False
    # ARB2 (F5, MS1, FA1 and F3 ask the arbiter) changes which module keeps a rider in this seed: pinned off too
    import twai_cavcycle as A5, twai_mcover as AM, twai_faceflank as AF, twai_gangup as AG
    keeparb = (A5.F5_ARB_ON, AM.MS1_ARB_ON, AF.FA1_ARB_ON, AG.F3_ARB2_ON)
    A5.F5_ARB_ON = AM.MS1_ARB_ON = AF.FA1_ARB_ON = AG.F3_ARB2_ON = False
    # GT2 (a waiting wall member moves onto its slot lateral) changes this battle (flank 106, rear 39, foe 6): pinned off
    import twai_pikewall as PKWG
    keepsw, PKWG.PKW1_SLOTWAIT_ON = PKWG.PKW1_SLOTWAIT_ON, False
    import twai_refront as RFG   # GT2 RF1 (a new front for his main foot off the line 1 front) changes it too: pinned off
    keeprf, RFG.RF1_ON = RFG.RF1_ON, False
    # WS1 (30.11., slots by the DP1 order width) changes it too: the sim keeps every unit 40 m wide and ignores the
    # order width, so DP1 width slots overlap there (crossings 10): pinned off
    import twai_slotwidth as WSG
    keepws, WSG.WS1_ON = WSG.WS1_ON, False
    # OS1 (no attack from the side an own unit fights from) and BA2b change it too (flank 25, rear 11, own 3, foe 8,
    # max switches 5): pinned off
    import twai_oneside as OSG, twai_blocktarget as BTG
    keepos = (OSG.OS1_ON, BTG.BA2B_ON, BTG.BA2C_ON)
    OSG.OS1_ON = BTG.BA2B_ON = BTG.BA2C_ON = False   # BA2c (05.12.) too: CMD6b off flank 55, rear 18, own 3
    # MX1 (30.11., line 2 relief behind line 1) changes it too (rear 33, own 5, foe 8, max switches 8): pinned off
    import twai_line2help as L2G
    keepmx1, L2G.MX1_ON = L2G.MX1_ON, False
    # SPG1 and the GN2 10 m margin (30.11., spears on his general, general cover up to 110 m) change it too: pinned off
    import twai_spearsongen as SPGG, twai_genradius as GRG
    keepspg, SPGG.SPG1_ON = SPGG.SPG1_ON, False
    keepgm, GRG.GN2_MARGIN_M = GRG.GN2_MARGIN_M, 0.0
    # RT1 (30.11., BA1 pops the block attack directive of a holder in melee) changes it too (rear 59, own 3, foe 8, max
    # switches 7 off, 8 on): pinned off
    import twai_blockattack as BAG
    keepba, BAG.BA1_HOLDER_ON = BAG.BA1_HOLDER_ON, False
    # SKB1 (01.12., one unit binds a free skirmisher while LH1 is closed: the hammer A1.11 binds E1.4 and E1.5) changes
    # it too (CMD6b off: flank 55, rear 38, own 3, foe 8, max switches 8; on: flank 32, rear 9, own 3): pinned off
    import twai_skirmbind as SKBG
    keepskb, SKBG.SKB1_ON = SKBG.SKB1_ON, False
    try:
        r = TT.run(os.path.join(MOD_CODE, "twai_units.json"))
    finally:
        OSG.OS1_ON, BTG.BA2B_ON, BTG.BA2C_ON = keepos
        T.Tactician.step = orig
        CM7B.CMD7B_ON = keep7b
        LW.LA1C_ON = keepla
        FC.FC1_ON = keepfc
        WL.FLD7_ON = keepwl
        OF.LF2_ON = keeplf
        GR3.GEN3_ON = keepg3
        SC.CYC1_ON = keepsc
        PF.PIKE1_ON = keeppf
        BFG.BF1_OWN_FOE_ON = keepbf
        A5.F5_ARB_ON, AM.MS1_ARB_ON, AF.FA1_ARB_ON, AG.F3_ARB2_ON = keeparb
        PKWG.PKW1_SLOTWAIT_ON = keepsw
        RFG.RF1_ON = keeprf
        WSG.WS1_ON = keepws
        L2G.MX1_ON = keepmx1
        SPGG.SPG1_ON = keepspg
        GRG.GN2_MARGIN_M = keepgm
        BAG.BA1_HOLDER_ON = keepba
        SKBG.SKB1_ON = keepskb
        LD.CMD6B_ON = True
    return r, seen


CL.CMD6A_ON = CMD.CMD1_ON = CG.CMD2_ON = CG.CMD2B_ON = True   # pinned on (the regression runs them off too), restored

print("--- 1 to 6 seed 1 simulator (test_twai_tactics), off and on")
r_off, seen_off = sim(False)
r_on, seen_on = sim(True)
nums = lambda r: (r["flank_hits"], r["rear_hits"], r["own_alive"], r["foe_alive"], r["max_switches"],  # noqa: E731
                  r["crossings"])
# Owner rule PG1b (23.11., rebuilt 29.11.): an enemy that fights a line unit beside that unit's melee pair is busy, no
# other line unit doubles on it. In this battle E1.3 and E1.10 fight A1.3 beside its pair E1.2 (ticks 184 to 235), so
# A1.7 (its lane enemies busy) gets no pair over ticks 195 to 210 and the battle changes (before PG1b, CMD6b off:
# flank 122, rear 22, own 4, foe 7, max switches 13; A1.7 flipped E1.8/E1.3 off and kept one target on).
# CS1 fix k (16.12.): the sweep rides round to the rear of an enemy rider bound by own foot (CS1_BOUND_REAR_ON); the seed 1
# battle changed from flank 25, rear 35, own 4, foe 8, max switches 10 to flank 32, rear 30, own 4, foe 7, max switches 9 (his general excluded).
check("1 switch off: the simulated battle is the one before CMD6b with PG1b and CS1 fix k (flank 32, rear 30, own 4, foe 7, max "
      "switches 9, no crossing)", nums(r_off) == (32, 30, 4, 7, 9, 0) and "_cmd6b" not in r_off["tac"].__dict__,
      nums(r_off))
check("4 A1.7 has no pair over ticks 195 to 210, on and off (owner rule PG1b: no doubling on an enemy beside A1.3's "
      "melee pair), so it cannot flip", not any(seen_on) and not any(seen_off), (seen_on, seen_off))
# The rest above 9 on (PG1b): LH1 alternates A1.6 between E1.2 and E1.3, two enemies equally near in A1.5's fight
# (ticks 250 to 254); PG1 itself keeps A1.6's pair there.
check("5 max switches at most 12 on (off 9, CS1 fix k)", r_on["max_switches"] <= 12 and r_off["max_switches"] == 9,
      (r_on["max_switches"], r_off["max_switches"]))
print("      sim on:  flank %d, rear %d, own alive %d, foe alive %d, max switches %d, crossings %d" % nums(r_on))
print("      sim off: flank %d, rear %d, own alive %d, foe alive %d, max switches %d, crossings %d" % nums(r_off))
check("6 sim on: no CMD6b error, the leader keeps a book, no pair crossing, the battle runs to the end",
      not r_on["tac"].__dict__.get("_cmd6berr") and r_on["crossings"] == 0 and r_on["ticks"] == 420
      and isinstance(r_on["tac"].__dict__.get("_cmd6b"), dict), nums(r_on))

print("--- 7 to 11 stand-off rebuild (20261123_200448): block of 3, two wings per side, his line 50 m ahead")
LEAD = CO.CO1_AHEAD_S * float(DB.get(PIKE)["speed_walk"])   # CO1 lead of the block's walk (15 m)
SROLES = {"A1.1": "general"}
SROLES.update({"A1.%d" % i: "line1" for i in range(2, 9)})
SPOS = {"A1.2": (-138, 100 + LEAD + 5), "A1.3": (-92, 95), "A1.4": (-46, 100), "A1.5": (0, 100), "A1.6": (46, 100),
        "A1.7": (92, 95), "A1.8": (138, 40)}   # slot spacing 46 m (width 40 + 6): no gap to close
EX = {"E1.1": -138, "E1.2": -92, "E1.3": -46, "E1.4": 0, "E1.5": 46, "E1.6": 92, "E1.7": 138}


def so_scene(k, pos=None):
    p = dict(SPOS, **(pos or {}))
    us = [unit("A1.1", GEN, 0, -80, 100)] + [unit(u, PIKE if u in ("A1.4", "A1.5", "A1.6") else SWORD, x, z)
                                              for u, (x, z) in sorted(p.items())]
    us += [unit(e, SWORD, x, 150) for e, x in sorted(EX.items())]
    return scene(k, us)


SO_GROUPS = [{"name": "Line 1 pike wall", "units": ["A1.4", "A1.5", "A1.6"], "task": "move", "shape": "line",
              "to": [0.0, 100.0], "face": [0.0, 400.0], "gap": 2.0},
             free("Line 1", [("A1.2", -138, 100), ("A1.3", -92, 100)]),
             free("Line 1 right", [("A1.7", 92, 100), ("A1.8", 138, 100)]),
             {"name": "General", "units": ["A1.1"], "task": "move", "shape": "line", "to": [0.0, -80.0]}]


def so_board(k):
    return board(k, "break the stand-off", {"left": "pin", "centre": "break", "right": "hold"},
                 {"left": ["A1.2", "A1.3"], "centre": ["A1.4", "A1.5", "A1.6"], "right": ["A1.7", "A1.8"]},
                 {"left": ["E1.1", "E1.2"], "centre": ["E1.3", "E1.4", "E1.5"], "right": ["E1.6", "E1.7"]})


def so_tac(lg):
    st = so_scene(100)
    t = tactician(lg, SROLES, st)
    return t, st


def pkw(t, k):
    t.__dict__["_pkw1"] = {"mt": k, "phal": ["A1.4", "A1.5", "A1.6"], "members": ["A1.4", "A1.5", "A1.6"]}


lg = []
t, st = so_tac(lg)
b = so_board(100)
out = {}
for k in range(100, 116):
    pkw(t, k)
    out[k] = step(t, b, st, SO_GROUPS, k)
g114, g115 = gof(out[114]), gof(out[115])
check("7 before goal + 15 s nothing changes (tick 114: the writers' groups as they were)",
      json.dumps(out[114], sort_keys=True) == json.dumps(SO_GROUPS, sort_keys=True), [g["name"] for g in out[114]])
a13 = g115.get("A1.3") or {}
pkw(t, 116)
g116 = gof(step(t, b, so_scene(116, {"A1.3": (-92, 40)}), SO_GROUPS, 116))
check("8 goal + 15 s: the pin wing level with the block attacks its lane enemy walking, in the book; 60 m behind it "
      "walks up level first", a13.get("name") == "Line 1 CMD6b A1.3" and a13.get("task") == "attack" and
      a13.get("target") == "E1.2" and a13.get("run") is False and t.assign.get("A1.3", (None,))[0] == "E1.2" and
      (g116.get("A1.3") or {}).get("task") == "move" and pt(g116["A1.3"], "A1.3") == (-92.0, 100.0)
      and any("CMD6b: A1.3 advances on E1.2" in x for x in lg), (a13, g116.get("A1.3")))
r7, r8 = g115.get("A1.7") or {}, g115.get("A1.8") or {}
check("9 hold wings stand 60 m from their lane enemy (z 90), not beyond the block front (z 100)",
      r7.get("task") == r8.get("task") == "move" and pt(r7, "A1.7") == (92.0, 90.0) and pt(r8, "A1.8") == (138.0, 90.0),
      (r7, r8))
a12 = g115.get("A1.2") or {}
pts = [p[1] for g in out[115] if str(g.get("name")).startswith(LD.NAME % "") for p in [pt(g, g["units"][0])] if p]
check("10 a pin wing more than the CO1 lead (%d m) ahead of the block front waits (pure halt), no CMD6b point ahead of "
      "front + lead" % LEAD, a12.get("task") == "halt" and a12.get("pure") is True and
      all(z <= 100 + LEAD for z in pts) and "A1.2" not in t.assign, (a12, pts))
for k in range(117, 211):
    pkw(t, k)
    last = step(t, b, st, SO_GROUPS, k)
wall = [g for g in out[115] if g["name"] == "Line 1 pike wall"]
check("11 block groups unchanged, the wings left their shared groups; after 90 s without contact the advance ends "
      "(log) and the writers' groups stand again",
      wall == [SO_GROUPS[0]] and not any(g["name"] in ("Line 1", "Line 1 right") for g in out[115]) and
      json.dumps(last, sort_keys=True) == json.dumps(SO_GROUPS, sort_keys=True) and
      any("CMD6b: advance ends: 90 s without contact" in x for x in lg) and
      t.board["line1"]["stance"].get("left") == "pin", (t.board.get("line1"), [g["name"] for g in last]))

print("--- 12 to 13 hold (army goal win time): leash 8 m, no lane enemy beyond 30 m")
HROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1"}
hst = scene(200, [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -46, 0), unit("A1.3", SWORD, 46, 0),
                  unit("E1.2", SWORD, -46, 35), unit("E1.3", SWORD, 46, 28)])
hb = board(200, "win time", {"left": "pin", "right": "pin"}, {"left": ["A1.2"], "right": ["A1.3"]},
           {"left": ["E1.2"], "right": ["E1.3"]})


def hold_case(stance_on):
    lg = []
    t = tactician(lg, HROLES, hst)
    hb2 = copy.deepcopy(hb)
    if not stance_on:
        hb2["goal"]["army"] = "attack"
    for k in range(200, 207):
        step(t, hb2, hst, [free("Line 1", [("A1.2", -46, 0), ("A1.3", 46, 0)])], k)
    t.tick = 207
    by = hst["by_id"]
    ctx = {"fwd": (0.0, 1.0), "lat": (1.0, 0.0), "a": (0.0, 0.0), "place": {}, "drop": {}, "away": {},
           "back": set(), "prog": {"A1.2": 10.0}, "tac": t}
    m = {"prev_ok": {"A1.2": ("E1.2", 29.0)}}   # E1.2 stood at depth 29 when LH1 first kept it, now 35: backed 6 m
    leash = LI._leash(m, ctx, by["A1.2"], by["E1.2"], 0.0)
    p2 = LI._pick(t, ctx, by["A1.2"], [by["E1.2"]])
    p3 = LI._pick(t, ctx, by["A1.3"], [by["E1.3"]])
    return t, leash, p2, p3


th, leash_h, p2_h, p3_h = hold_case(True)
tp, leash_p, p2_p, p3_p = hold_case(False)
check("12 hold: the bait leash is 8 m (10 m ahead, target backed 6 m: dropped); pin keeps 15 m (kept)",
      leash_h is not None and leash_p is None and LD.leash_m(th, hst["by_id"]["A1.2"], 15.0) == 8.0 and
      th.board["line1"]["stance"] == {"left": "hold", "right": "hold"}, (leash_h, leash_p, th.board.get("line1")))
check("13 hold: lane enemy at 35 m not taken, at 28 m taken; pin takes both",
      p2_h is None and (p3_h or {}).get("id") == "E1.3" and (p2_p or {}).get("id") == "E1.2" and
      (p3_p or {}).get("id") == "E1.3", (p2_h, p3_h, p2_p, p3_p))

print("--- 14 to 16 close up: a 24 m gap before contact")
CROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1"}
CPOS = {"A1.2": (-110, 0), "A1.3": (-46, 0), "A1.4": (0, 0), "A1.5": (46, 0)}


def close_run(ticks, blk=False, melee=False):
    us = [unit("A1.1", GEN, 0, -80, 100)] + [unit(u, SWORD, x, z) for u, (x, z) in sorted(CPOS.items())]
    us += [unit("E1.2", SWORD, -40, 200), unit("E1.3", SWORD, 40, 200)]
    if melee:
        us.append(unit("E1.4", SWORD, -110, 20))
    st = scene(300, us)
    lg = []
    t = tactician(lg, CROLES, st)
    b = board(300, "attack", {"left": "pin", "centre": "pin", "right": "pin"},
              {"left": ["A1.2"], "centre": ["A1.3", "A1.4"], "right": ["A1.5"]},
              {"left": ["E1.4"] if melee else [], "centre": ["E1.2", "E1.3"]},
              contact={"left": 1} if melee else None)
    gs = [free("Line 1", [(u, x, 20) for u, (x, _z) in sorted(CPOS.items())])]
    res = {}
    for k in range(300, 300 + ticks):
        if blk:
            t.__dict__["_pkw1"] = {"mt": k, "phal": ["A1.2"], "members": ["A1.2"]}
        res[k] = gof(step(t, b, st, gs, k))
    return t, lg, res


tc, lgc, cr = close_run(36)
xs = {k: (pt(cr[k]["A1.2"], "A1.2") or (None,))[0] for k in (304, 305, 309, 310)}
check("14 the outer neighbour's point moves 10 m towards the line (min(24 - 5, 10)) once the stance held 5 s, "
      "depth kept", cr[304]["A1.2"]["name"] == "Line 1" and cr[305]["A1.2"]["name"] == "Line 1 CMD6b A1.2" and
      pt(cr[305]["A1.2"], "A1.2") == (-100.0, 20.0) and tc.board["line1"]["stance"].get("left") == "close", xs)
check("15 at most 10 m per 5 s (tick 309 still -100, tick 310 -91: the shift stops at the first gap minus 5 m); "
      "the inner neighbours keep their points",
      xs[309] == -100.0 and xs[310] == -91.0 and all(cr[310][u]["name"] == "Line 1" for u in ("A1.3", "A1.4", "A1.5"))
      and pt(cr[310]["A1.3"], "A1.3") == (-46.0, 20.0), xs)
tb, _l, crb = close_run(12, blk=True)
tm, _l, crm = close_run(12, melee=True)
check("16 a wall member and a unit in melee do not move",
      all(crb[k]["A1.2"]["name"] == "Line 1" for k in crb) and all(crm[k]["A1.2"]["name"] == "Line 1" for k in crm),
      ([crb[k]["A1.2"]["name"] for k in crb], [crm[k]["A1.2"]["name"] for k in crm]))

print("--- 17 to 18 refuse (CMD5c answer in board['big'], read defensively)")
RROLES = {"A1.1": "general"}
RROLES.update({"A1.%d" % i: "line1" for i in range(2, 8)})
RPOS = {"A1.2": (-150, 0), "A1.3": (-90, 0), "A1.4": (-30, 0), "A1.5": (30, 0), "A1.6": (90, 0), "A1.7": (150, 0)}
rst = scene(400, [unit("A1.1", GEN, 0, -80, 100)] + [unit(u, SWORD, x, z) for u, (x, z) in sorted(RPOS.items())]
            + [unit("E1.2", SWORD, -90, 20), unit("E1.3", SWORD, 0, 120), unit("E1.4", SWORD, 120, 120)])
RGS = [free("Line 1", [(u, x, 0) for u, (x, _z) in sorted(RPOS.items())])]


def refuse_run(big):
    lg = []
    t = tactician(lg, RROLES, rst)
    b = board(400, "attack", {"left": "pin", "centre": "pin", "right": "pin"},
              {"left": ["A1.2", "A1.3"], "centre": ["A1.4", "A1.5"], "right": ["A1.6", "A1.7"]},
              {"left": ["E1.2"], "centre": ["E1.3"], "right": ["E1.4"]}, contact={"left": 1}, big=big)
    for k in range(400, 407):
        b["tick"] = k
        t.board = b
        CL.update(t, dict(rst, tick=k), b)   # CMD6a's snapshot of this tick (bf1_line1_ok reads it)
        gs = gof(step(t, b, rst, RGS, k))
    t.tick = 407
    ok = CL.bf1_line1_ok(t, dict(rst, tick=407), rst["by_id"]["A1.2"], rst["by_id"]["E1.2"])
    return t, gs, ok


BIG = {"sectors": {"left": {"answer": "refuse", "since": 400, "why": "not saveable"}}, "lost": None}
tr, gr, bf_r = refuse_run(BIG)
tn, gn, bf_n = refuse_run(None)
check("17 refuse: the out-of-melee unit walks 30 m behind the line depth and 10 m towards the centre, the engaged one "
      "stays; without board['big'] nothing changes", pt(gr["A1.2"], "A1.2") == (-140.0, -30.0) and
      gr["A1.3"]["name"] == "Line 1" and gr["A1.4"]["name"] == "Line 1" and
      tr.board["line1"]["stance"].get("left") == "refuse" and all(g["name"] == "Line 1" for g in gn.values()) and
      tn.board["line1"]["stance"].get("left") == "pin", (gr.get("A1.2"), tr.board.get("line1")))
check("18 refuse: BF1 takes no line 1 flanker from the refused sector (CMD6a bf1_line1_ok False; True without)",
      bf_r is False and bf_n is True, (bf_r, bf_n))

print("--- 19 to 20 ownership: one owner per line 1 unit")
OROLES = {"A1.1": "general"}
OROLES.update({"A1.%d" % i: "line1" for i in range(2, 7)})
ost = scene(500, [unit("A1.1", GEN, 0, -80, 100)] + [unit("A1.%d" % i, SWORD, -120 + 60 * (i - 2), 0)
                                                     for i in range(2, 7)]
            + [unit("E1.%d" % i, SWORD, -120 + 60 * (i - 2), 60) for i in range(2, 9)])
ob = board(500, "attack", {"left": "pin", "centre": "pin", "right": "pin"},
           {"left": ["A1.2", "A1.3"], "centre": ["A1.4"], "right": ["A1.5", "A1.6"]},
           {"left": ["E1.2", "E1.3"], "centre": ["E1.4"], "right": ["E1.5", "E1.6", "E1.7", "E1.8"]})
OGS = [{"name": "Relief SU1 A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.2"},
       {"name": "BF1 bind A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.3"},
       {"name": "Claude: hold the ford", "units": ["A1.4"], "task": "attack", "target": "E1.4"},
       {"name": "Line 1 LH1 A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.6"},
       {"name": "Line 1 pike wall A1.6", "units": ["A1.6"], "task": "attack", "target": "E1.6"}]
lgo = []
to = tactician(lgo, OROLES, ost)
to.assign = {"A1.2": ("E1.8", 450), "A1.3": ("E1.8", 450), "A1.4": ("E1.8", 450), "A1.5": ("E1.7", 450),
             "A1.6": ("E1.6", 440)}
before = dict(to.assign)
g1 = step(to, ob, ost, OGS, 500)
book1 = dict(to.__dict__["_cmd6b"]["book"])
a1 = dict(to.assign)
check("19 SU1 job, BF1 binder and Claude directive: groups untouched, tac.assign not committed, no book row",
      all(a1[u] == before[u] for u in ("A1.2", "A1.3", "A1.4")) and
      not any(u in book1 for u in ("A1.2", "A1.3", "A1.4"))
      and json.dumps(g1, sort_keys=True) == json.dumps(OGS, sort_keys=True), (a1, book1))
to.assign["A1.5"] = ("E1.7", 501)   # next tick the pairing writes its own pair again ...
OGS2 = [dict(OGS[3], name="Line 1 CO1 waits A1.5", task="halt", target=None)] + OGS[:3] + OGS[4:]
step(to, ob, ost, OGS2, 501)
check("20 the last line writer owns the target: LH1's E1.6 replaces the pairing's E1.7 (since now), PKW1's unchanged "
      "pair keeps its since; under a CO1 halt the unit keeps its book row", a1["A1.5"] == ("E1.6", 500) and
      a1["A1.6"] == ("E1.6", 440) and to.assign["A1.5"] == ("E1.6", 500) and LD.held(to, "A1.5") and
      not LD.held(to, "A1.2"), (a1, to.assign))

print("--- 21 to 22 save the army, pursue, siege, logs and errors")
same = []
for army, siege in (("save the army", False), ("pursue", False), ("break the stand-off", True)):
    lg = []
    t, st = so_tac(lg)
    if siege:
        t.siege_def = lambda: True
    b = so_board(100)
    b["goal"]["army"] = army
    for k in range(100, 120):
        pkw(t, k)
        gs = step(t, b, st, SO_GROUPS, k)
    same.append(json.dumps(gs, sort_keys=True) == json.dumps(SO_GROUPS, sort_keys=True) and not t.assign and
                "line1" not in t.board and t.__dict__["_cmd6b"]["snap"] is None and LD.stance(t, "left") is None)
check("21 save the army, pursue and a siege: no change (groups, tac.assign, no board key, no snapshot)",
      all(same), same)
lge = []
te = tactician(lge, CROLES, scene(600, []))
bad = {"tick": 600, "goal": {"army": "attack"}, "sectors": "broken", "formations": {}}
for k in range(600, 603):
    bad["tick"] = k
    te.board = bad
    LD.settle(te, scene(k, [unit("A1.2", SWORD, 0, 0)]), [], [])
te.__dict__["_cmd6b"]["snap"] = {"tick": 602, "line1": "broken"}
te.board = {"line1": "broken"}
hooks_ok = LD.stance(te, "left") is None and LD.leash_m(te, {"id": "A1.2"}, 15.0) == 15.0 and \
    LD.lane_ok(te, {"id": "A1.2", "x": 0, "z": 0}, {"id": "E1.2", "x": 0, "z": 50}) is True
closes = [x for x in lgc if x.startswith("CMD6b: A1.2 closes")]
check("22 one log line per key per 30 s (A1.2 closes: 1 line in ticks 305 to 334, steps at 305 to 330), one "
      "'CMD6b error' line, the hooks never raise", len(closes) == 1 and
      sum(1 for x in lge if x.startswith("CMD6b error")) == 1 and hooks_ok, (closes, lge))

print("--- 2 to 3 switch off")
LD.CMD6B_ON = False
lg = []
t, st = so_tac(lg)
b = so_board(100)
for k in range(100, 117):
    pkw(t, k)
    gs = step(t, b, st, SO_GROUPS, k)
check("2 switch off: groups and tac.assign identical to a run without the module (advance scene, tick 116)",
      json.dumps(gs, sort_keys=True) == json.dumps(SO_GROUPS, sort_keys=True) and not t.assign and
      "line1" not in t.board and not any(x.startswith("CMD6b") for x in lg), [g["name"] for g in gs])
th.tick = 207
LD.CMD6B_ON = True
DEF = (LD.CMD6B_SO_S, LD.CMD6B_ADV_MAX_S, LD.CMD6B_WING_M, LD.CMD6B_LEASH_M, LD.CMD6B_FAR_M, LD.CMD6B_GAP_M,
       LD.CMD6B_CLOSE_MAX_M, LD.CMD6B_CLOSE_S, LD.CMD6B_REFUSE_M, LD.CMD6B_REFUSE_IN_M, LD.CMD6B_STANCE_S,
       LD.CMD6B_KEEP_S)
LD.CMD6B_ON = False
check("3 switch off: every hook returns its input (leash 15, lane ok, no stance, nothing held); defaults of the plan "
      "(15 s, 90 s, 60 m, 8 m, 30 m, 15 m gap, 10 m per 5 s, refuse 30 / 10 m, stance 5 / 15 s), switch on by default",
      LD.leash_m(th, hst["by_id"]["A1.2"], 15.0) == 15.0 and LD.lane_ok(th, hst["by_id"]["A1.2"], hst["by_id"]["E1.2"])
      is True and LD.stance(th, "left") is None and LD.held(to, "A1.5") is False and
      LD.settle(th, hst, [], []) == [] and DEF == (15, 90, 60.0, 8.0, 30.0, 15.0, 10.0, 5, 30.0, 10.0, 5, 15) and
      any(x.split("#")[0].strip() == "CMD6B_ON = True" for x in open(LD.__file__, encoding="utf-8")), DEF)
LD.CMD6B_ON = True

LD.CMD6B_ON, CL.CMD6A_ON, CMD.CMD1_ON, CG.CMD2_ON, CG.CMD2B_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
