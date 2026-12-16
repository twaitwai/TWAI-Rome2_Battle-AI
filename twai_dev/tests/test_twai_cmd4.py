"""test_twai_cmd4.py - CMD4a: the cavalry leader (twai_cmdcav.py, hook in Tactician.step after CS1, before CH1).
Frame of test_twai_z24.py / test_twai_cs1.py. Owner rules 23.11. evening (Plan_CMD 7a): the cavalry formation and the
mounted general as one group, full twai_gangpower score per member (no javelin cap), 2.0 with the general, 1.5
without. Synthetic states: line 1 at z 0, fwd +z, lat +x, the general's slot (0, -70).
Note: one enemy rider "stronger than each member but weaker than both" cannot reach 2.0 with two members (each under
1.0), so the 2.0 scene uses the general and two javelin riders (each weaker than the enemy rider).
Start: python twai_dev/tests/test_twai_cmd4.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old CMD4 bar 1.5 (keep 1.2); the live KU1 bars are tested in test_twai_ku1_live_1512
import copy
import json
import os

import twai_arbiter as ARB
import twai_cavhold as CH
import twai_cavsweep as CS
import twai_cmdcav as C4
import twai_flankround as FR
import twai_front2 as F2
import twai_gangpower as GP
import twai_genguard as GG
import twai_genpos as GPOS
import twai_idlerider as IR
import twai_pikes as PK
import twai_tactics as T
import twai_wingguard as WG

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.1 the general (Rom_General 6.5 m/s); A1.2 principes, A1.3 hoplites (line 1); A1.4 Equites (shock_cav);
# A1.5, A1.6 Campanian riders (missile_cav, javelins); A1.7 principes (line 2, a plain spear unit for SP3b);
# E1.1 Gre_Royal_Cav (shock_cav 6.5 m/s, the player's general); E1.2 Gre_Hoplites (an enemy block for FR1);
# E1.6 Gre_Light_Cav (shock_cav 7.5 m/s, faster than the general).
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Rom_Equites", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.6": ("AOR_9_Campanian_Cav", "cav"), "A1.7": ("Rom_Principes_Early_Allied", "inf"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Hoplites", "inf"), "E1.6": ("Gre_Light_Cav", "cav")}
MEN = {"A1.1": 60, "A1.2": 150, "A1.3": 150, "A1.4": 100, "A1.5": 100, "A1.6": 100, "A1.7": 150, "E1.1": 50,
       "E1.2": 150, "E1.6": 100}
# GP2: with the owner's numbers two Campanian riders alone beat a 50 men Royal (3.38, solo). 118 men keep the scenes'
# meaning: each member under 1.0, both riders under 1.5, with the general 2.08 (switch off: 50 as before)
MEN["E1.1"] = 118 if GP.GP2_ON else 50
# GT2 EK1 (29.11.): one enemy rider alone at a solo ratio of 2.0 or more is an easy kill and gets charged; these scenes
# test CMD4a's screen and commit mechanics: EK1 pinned off here (its checks are in test_twai_gt2d.py)
import twai_easykill as EK  # noqa: E402
EK.EK1_ON = False


def unit(uid, x, z, men=None, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men or MEN[uid], "routing": False, "moving": False,
         "visible": True, "ammo": 100.0 if uid in ("A1.5", "A1.6") else None, "general": uid.endswith(".1"),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_left",
               "A1.6": "hammer_left", "A1.7": "line2"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = dict(MEN)
    return t


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


GROUPS = [mv("Hammer left waits", "A1.4", -130.0, 100.0), mv("Hammer left waits A1.5", "A1.5", -100.0, 100.0),
          mv("Hammer left waits A1.6", "A1.6", -70.0, 100.0), mv("General", "A1.1", 0.0, -70.0),
          {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"},
          {"name": "Line 2", "units": ["A1.7"], "task": "halt"}]
LINE = {"A1.1": (-60, 60), "A1.2": (-40, 0), "A1.3": (40, 0), "A1.7": (0, -30)}
S1 = dict(LINE, **{"A1.5": (-100, 80), "A1.6": (-70, 80), "E1.1": (-90, 230)})   # general + 2 javelin riders
S3 = dict(S1, **{"A1.4": (-130, 60)})                                            # + a shock rider


def run(t, st, groups=None):
    gs = copy.deepcopy(GROUPS if groups is None else groups)
    gs = [g for g in gs if all(u in st["by_id"] for u in g["units"])]
    C4.apply(t, st, gs, t.foes(st))
    return gs


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def c4(logs):
    return [x for x in logs if x.startswith("CMD4")]


def gp_sum(st, ids, eids):
    """The expected group ratio: each member's full twai_gangpower score against the enemies (no cap)."""
    t = tactician([])
    by = st["by_id"]
    s = sum(1.0 / sum(1.0 / GP.ratio(t, by[a], by[e]) for e in eids) for a in ids)
    return s * GP.flank_u(t, [by[a] for a in ids], [by[e] for e in eids])   # GP2: flank by unit count (1.0 off)


OLD = (C4.CMD4_ON, CH.CH1_ON, CH.CH1B_ON, CS.CS1_ON)
C4.CMD4_ON = CH.CH1_ON = CH.CH1B_ON = CS.CS1_ON = True

print("--- 1. one group, full score, modes")
st1 = scene(100, S1)
exp_g, exp_s = gp_sum(st1, ("A1.1", "A1.5", "A1.6"), ("E1.1",)), gp_sum(st1, ("A1.5", "A1.6"), ("E1.1",))
each = [gp_sum(st1, (a,), ("E1.1",)) for a in ("A1.1", "A1.5", "A1.6")]
ctx = CH.Ctx(tactician([]), st1, {"u": {}})
team = [st1["by_id"][a] for a in ("A1.1", "A1.5", "A1.6")]
got = C4.value(ctx, team, [st1["by_id"]["E1.1"]])
capped = ctx.value([st1["by_id"]["A1.5"], st1["by_id"]["A1.6"]], [st1["by_id"]["E1.1"]]) + each[0]
check("1 group ratio = full gangpower score of every member (no 0.25 cap, no javelin damage)",
      abs(got - exp_g) < 1e-9 and got > capped + 0.5 and max(each) < 1.0 and exp_g >= 2.0 and exp_s < 1.5,
      (got, exp_g, capped, each, exp_s))
lg1 = []
t1 = tactician(lg1)
gs = run(t1, st1)
g1, g5, g6 = holder(gs, "A1.1"), holder(gs, "A1.5"), holder(gs, "A1.6")
m = t1._cmd4
check("2 ratio %.2f >= 2.0 with the general: screen, the general rides in the group" % exp_g,
      m["state"] == "screen" and m["mode"] == "gen" and m["gen"] == "A1.1" and g1.get("name") == "Cav group A1.1 screens E1.1"
      and g1.get("task") == "move" and C4.member(t1, "A1.5", 100) and C4.member(t1, "A1.1", 100), (m, g1))
check("3 the javelin riders skirmish at E1.1 (fire attack with keep range, SK1 mode)",
      all(g.get("name") == "Cav group %s skirmishes E1.1" % u and g.get("task") == "attack" and g.get("target") == "E1.1"
          and (g.get("keep_range_m") or 0) > 0 and not g.get("melee") for u, g in (("A1.5", g5), ("A1.6", g6))),
      (g5, g6))
core = st1["by_id"][m["core"]]
to = g1.get("to") or [0, 0]
dcore = ((to[0] - core["x"]) ** 2 + (to[1] - core["z"]) ** 2) ** 0.5
check("4 the screen point lies 40 m from the core towards E1.1, facing E1.1",
      abs(dcore - C4.CMD4_SCREEN_M) < 0.5 and g1.get("face") == [-90.0, 230.0] and m["core"] in ("A1.5", "A1.6"),
      (to, m["core"], dcore, g1.get("face")))
run(t1, scene(101, S1))
check("5 log only on a change: one screen line and one join line in two ticks",
      len(c4(lg1)) == 2 and c4(lg1)[0].startswith("CMD4: cavalry group screens against E1.1 (ratio %.2f with the general, "
                                                    "needs %.1f): A1.1, A1.5, A1.6" % (exp_g, C4.CMD4_GEN_R))   # owner 15.12.: CMD4_GEN_R 1.5
      and c4(lg1)[1].startswith("CMD4: general A1.1 joins the cavalry group (ratio %.2f with him, %.2f without)"
                                % (exp_g, exp_s)), c4(lg1))
st2 = scene(100, S1, **{"A1.5": {"men": 79}, "A1.6": {"men": 79}})
r18 = gp_sum(st2, ("A1.1", "A1.5", "A1.6"), ("E1.1",))
lg2 = []
gs = run(tactician(lg2), st2)
# owner 15.12.: CMD4_GEN_R 1.5 (was 2.0): a ratio of 1.78 is over the general's need now, the group takes him in
check("6 same group at ratio %.2f (owner 15.12.: CMD4_GEN_R 1.5): the general joins the group, one join line" % r18,
      1.75 <= r18 < 1.85 and str(holder(gs, "A1.1").get("name")).startswith("Cav group A1.1")
      and any("general A1.1 joins the cavalry group" in x for x in c4(lg2)), (r18, c4(lg2)))
st3 = scene(100, S3)
r3 = gp_sum(st3, ("A1.4", "A1.5", "A1.6"), ("E1.1",))
lg3 = []
t3 = tactician(lg3)
gs = run(t3, st3)
check("7 cavalry alone at %.2f >= 1.5: screen without the general (he keeps his slot), A1.4 screens" % r3,
      t3._cmd4["state"] == "screen" and t3._cmd4["mode"] == "solo" and t3._cmd4["gen"] is None
      and holder(gs, "A1.1").get("name") == "General" and holder(gs, "A1.4").get("name") == "Cav group A1.4 screens E1.1"
      and not any("joins" in x for x in c4(lg3)), (t3._cmd4, c4(lg3)))
st4 = scene(100, S3, **{"A1.4": {"men": 60}, "A1.5": {"men": 70}, "A1.6": {"men": 70}})
r4 = gp_sum(st4, ("A1.4", "A1.5", "A1.6"), ("E1.1",))
g4 = copy.deepcopy(GROUPS)
holder(g4, "A1.1")["name"] = "General SU1"
lg4 = []
gs = run(tactician(lg4), st4, g4)
check("8 ratio %.2f under 1.5 and the general in an SU1 emergency: no group" % r4,
      r4 < 1.5 and not any(str(g.get("name")).startswith("Cav group") for g in gs) and not c4(lg4)
      and holder(gs, "A1.1").get("name") == "General SU1", (r4, c4(lg4)))

print("--- 2. charge")
stb = scene(100, dict(S3, **{"E1.1": (-40, 20)}))   # E1.1 in melee with the own foot A1.2
lgb = []
tb = tactician(lgb)
gs = run(tb, stb)
gb4, gb5 = holder(gs, "A1.4"), holder(gs, "A1.5")
check("9 E1.1 bound with own foot: the group charges at once; A1.4 at a run, the javelin riders join the melee",
      tb._cmd4["state"] == "charge" and tb._cmd4["tgt"] == "E1.1" and gb4.get("name") == "Cav group A1.4 charges E1.1"
      and gb4.get("run") is True and not gb4.get("keep_range_m") and gb5.get("melee") is True
      and not gb5.get("keep_range_m") and any("charges E1.1 (bound with own foot A1.2" in x for x in c4(lgb)),
      (gb4, gb5, c4(lgb)))
blk = unit("E1.2", 60, 120)
stb["units"].append(blk)
stb["by_id"]["E1.2"] = blk
others = [e["id"] for e in FR._others(stb["by_id"]["A1.3"], blk, stb)]
stb2 = dict(stb)
stb2.pop("cmd4_engaged", None)
check("10 FR1: the rider the group charges (st cmd4_engaged) blocks no way round, without the key it does",
      stb.get("cmd4_engaged") == ["E1.1"] and "E1.1" not in others
      and "E1.1" in [e["id"] for e in FR._others(stb["by_id"]["A1.3"], blk, stb2)], (stb.get("cmd4_engaged"), others))
lgc = []
tc = tactician(lgc)
run(tc, scene(100, S1))
tc.poshist = {"E1.1": [(99, -90.0, 150.0), (100, -90.0, 145.0)]}
gs = run(tc, scene(101, dict(S1, **{"E1.1": (-90, 135)})))   # 55 m from A1.6, closing 5 m/s
gc1, gc5 = holder(gs, "A1.1"), holder(gs, "A1.5")
check("11 E1.1 closes on a member: screen -> charge; the general charges, javelin riders keep firing (E1.1 free)",
      tc._cmd4["state"] == "charge" and gc1.get("name") == "Cav group A1.1 charges E1.1" and gc1.get("task") == "attack"
      and (gc5.get("keep_range_m") or 0) > 0 and not gc5.get("melee")
      and any("charges E1.1 (closes on" in x for x in c4(lgc)), (gc1, gc5, c4(lgc)))

print("--- 3. fall back")
# owner 15.12.: CMD4_GEN_R 1.5 (was 2.0) moves the keep value to 1.2; this section tests the fall back below 1.7, so it
# runs with the old need of 2.0 (the keep value 1.7 in the texts)
_GEN_R15, C4.CMD4_GEN_R = C4.CMD4_GEN_R, 2.0
lgf = []
tf = tactician(lgf)
S1N = {k: v for k, v in S1.items() if k != "A1.7"}   # no line 2 spears near his slot: no safety on his way back
run(tf, scene(100, S1N))
stf = scene(101, dict(S1N, **{"E1.6": (-40, 125)}))   # a faster rider joins, 68 m from the general, in front of him
rf = gp_sum(stf, ("A1.1", "A1.5", "A1.6"), ("E1.1", "E1.6"))
gs = run(tf, stf)
gf1, gf5 = holder(gs, "A1.1"), holder(gs, "A1.5")
check("12 ratio drops to %.2f under 1.7: fall back, the riders run to CH1's wait point" % rf,
      rf < 1.7 and tf._cmd4["state"] == "fall" and gf5.get("name") == "Cav group A1.5 falls back"
      and gf5.get("run") is True and gf5.get("task") == "move" and (gf5.get("to") or [0, 99])[1] < 0
      and any(x.startswith("CMD4: cavalry group falls back (ratio %.2f under 1.7)" % rf) for x in c4(lgf)),
      (rf, tf._cmd4["state"], gf5, c4(lgf)))
check("13 the general cannot ride back (ESC1 can_escape: E1.6 faster and in front): he counter-charges E1.6",
      gf1.get("name") == "Cav group A1.1 counter E1.6" and gf1.get("task") == "attack"
      and any("general A1.1 cannot ride back" in x for x in c4(lgf)), (gf1, c4(lgf)))
lgf2 = []
tf2 = tactician(lgf2)
run(tf2, scene(100, S1))
gs = run(tf2, scene(101, dict(S1, **{"E1.6": (-230, 220)})))   # in reach of the group, far from the general
gs11 = run(tf2, scene(111, dict(S1, **{"E1.6": (-230, 220)})))
gs12 = run(tf2, scene(113, S1))
check("14 no pursuer: the general rides back on his own slot; fall back over after 10 s, no restart within 5 s",
      holder(gs, "A1.1").get("name") == "General" and any("rides back on his own orders" in x for x in c4(lgf2))
      and any("back to hold (fall back over)" in x for x in c4(lgf2)) and tf2._cmd4["state"] == "hold"
      and holder(gs12, "A1.5").get("name") == "Hammer left waits A1.5", (c4(lgf2), tf2._cmd4["state"]))

lga = []
ta = tactician(lga)
run(ta, scene(100, S1N))
gs = run(ta, scene(101, dict(S1N, **{"E1.6": (-40, 125)}), **{"A1.5": {"ammo": 0.0}, "A1.6": {"ammo": 0.0}}))
check("14b javelins spent while screening (no core) with the faster E1.6 near the general: fall back, he counters",
      ta._cmd4["state"] == "fall" and holder(gs, "A1.1").get("name") == "Cav group A1.1 counter E1.6"
      and holder(gs, "A1.5").get("name") == "Cav group A1.5 falls back"
      and any(x.startswith("CMD4: cavalry group falls back (no skirmisher)") for x in c4(lga)), (c4(lga), holder(gs, "A1.1")))

C4.CMD4_GEN_R = _GEN_R15
print("--- 4. other rules release, CH1, lists")
lgh = []
th = tactician(lgh)
sth = scene(100, S1)
gs = run(th, sth)
CH.apply(th, sth, gs, th.foes(sth))
C4.CMD4_ON = False
lgo = []
to_ = tactician(lgo)
gso = copy.deepcopy(GROUPS)
C4.apply(to_, sth, gso, to_.foes(sth))
CH.apply(to_, sth, gso, to_.foes(sth))
C4.CMD4_ON = True
check("15 CH1 leaves a CMD4 member alone (no CH1 hold), with CMD4 off CH1 holds the same rider",
      holder(gs, "A1.5").get("name") == "Cav group A1.5 skirmishes E1.1" and not any("CH1: A1.5 holds" in x for x in lgh)
      and holder(gso, "A1.5").get("name") == "CH1 A1.5 waits", (holder(gs, "A1.5"), holder(gso, "A1.5"), lgo[-2:]))
gu = sth["by_id"]["A1.1"]
S6 = dict({k: v for k, v in S1.items() if k != "E1.1"}, **{"E1.6": (-60, 230)})
st6 = scene(100, S6, **{"E1.6": {"men": 180 if GP.GP2_ON else 130}})   # only the faster E1.6 (a danger to him);
# 2.14 with him, 1.34 without (GP2: 180 men give 2.07 and 1.43; at 130 the two riders alone reach 1.98)
lg6 = []
t6 = tactician(lg6)
run(t6, st6)
d_on = [e["id"] for e, _a in GG._dangers(t6, st6, st6["by_id"]["A1.1"], t6.foes(st6), 100)]
C4.CMD4_ON = False
d_off = [e["id"] for e, _a in GG._dangers(t6, st6, st6["by_id"]["A1.1"], t6.foes(st6), 100)]
C4.CMD4_ON = True
check("16 GE3 keep-away: no danger from a rider the group with the general answers (switch off: E1.6 is one)",
      t6._cmd4["gen"] == "A1.1" and "E1.6" in t6._cmd4["ans"] and "E1.6" not in d_on and "E1.6" in d_off,
      (t6._cmd4["state"], t6._cmd4["gen"], d_on, d_off))


def ge4_threats(on):
    C4.CMD4_ON = on
    lgx = []
    tx = tactician(lgx)
    run(tx, scene(100, S1))
    for k, z in ((100, 230), (101, 220), (102, 210), (103, 200)):
        stx = scene(k, dict(S1, **{"E1.1": (-90, z)}))
        if on:
            run(tx, stx)
        GPOS._update(tx, stx, tx.foes(stx), k)
    C4.CMD4_ON = True
    return [e["id"] for _d, e, _w in tx.ge4["threats"]], tx


thr_on, tx_on = ge4_threats(True)
thr_off, _tx = ge4_threats(False)
check("17 GE4 escort: E1.1 beyond the left end and closing is no threat while the group with the general answers it",
      thr_off == ["E1.1"] and thr_on == [] and C4.escort_free(tx_on, "E1.1", 103), (thr_on, thr_off))


def sp3b(on):
    C4.CMD4_ON = on
    lgx = []
    tx = tactician(lgx)
    sx = scene(100, S1)
    gx = run(tx, sx) if on else copy.deepcopy(GROUPS)
    WG.apply(tx, sx, gx, tx.foes(sx), set())
    C4.CMD4_ON = True
    return gx, lgx


gw_on, lw_on = sp3b(True)
gw_off, lw_off = sp3b(False)
check("18 SP3b: no wing guard against the rider the group answers (switch off: A1.7 guards the left end)",
      str(holder(gw_off, "A1.7").get("name")).startswith("Spear guard SP3b") and
      not str(holder(gw_on, "A1.7").get("name")).startswith("Spear guard SP3b"),
      (holder(gw_on, "A1.7").get("name"), holder(gw_off, "A1.7").get("name"),
       [x for x in lw_off if "SP3b" in x][:2]))
check("19 lists: Cav group in CH1 EXEMPT, IR1 JOBS, H2 KEEP_PREFIX, PK1 NO_RECRUIT, ARB owner CMD4 (safety), karte",
      C4.PREFIX in CH.EXEMPT and C4.PREFIX in IR.JOBS and C4.PREFIX in F2.KEEP_PREFIX and C4.PREFIX in PK.NO_RECRUIT
      and ARB.owner_of("Cav group A1.5 skirmishes E1.1") == ("CMD4", "safety")
      and json.load(open(os.path.join(_twaipath.DEV, "docs", "karte", "areas.json"), encoding="utf-8")).get(
          "twai_cmdcav") == "area_cavalry", ARB.owner_of("Cav group A1.5"))
le = []
te = tactician(le)
bad = scene(100, S1)
bad["units"].append(unit("E1.6", 0, 0))
del bad["units"][-1]["x"]
try:
    run(te, bad)
    run(te, scene(101, S1))
    ok = True
except Exception as ex:  # noqa
    ok = ex
check("20 never raises on a broken unit (one CMD4 error line)", ok is True and sum("CMD4 error" in x for x in le) == 1,
      (ok, le[-2:]))

print("--- 5. full Tactician.step, switch off")


def steps(on, pos, ticks=6, kw=None):
    C4.CMD4_ON = on
    lgx = []
    tx = tactician(lgx)
    out = []
    for k in range(ticks):
        sx = scene(300 + k, pos, **(kw or {}))
        plan, abil = tx.step(sx)
        out.append((json.dumps(tx.last_groups, sort_keys=True, default=str), json.dumps(abil, default=str),
                    json.dumps(tx.roles, sort_keys=True), json.dumps(tx.assign, sort_keys=True, default=str),
                    "cmd4_engaged" in sx))
    C4.CMD4_ON = True
    return tx, out, lgx


tn, out_n, lg_n = steps(True, S1)
last = tn.last_groups
check("21 full step, switch on: A1.1, A1.5, A1.6 in Cav groups after CH1 and ESC1, no CMD4 or CH1 error",
      all(str(holder(last, u).get("name")).startswith("Cav group A1") for u in ("A1.1", "A1.5", "A1.6"))
      and not any("CMD4 error" in x or "CH1 error" in x or "ESC1 error" in x for x in lg_n)
      and not any(x.startswith("CH1: A1.5 holds") for x in lg_n),
      ([(u, holder(last, u).get("name")) for u in ("A1.1", "A1.5", "A1.6")], [x for x in lg_n if "error" in x][:3]))
tf_, out_f, lg_f = steps(False, S1)
check("22 full step, switch off: no Cav group, no CMD4 line, no CMD4 state, no st key (the engine as before)",
      not any("Cav group" in o[0] for o in out_f) and not c4(lg_f) and "_cmd4" not in vars(tf_)
      and not any(o[4] for o in out_f), [x for x in c4(lg_f)][:2])
kw18 = {"A1.5": {"men": 79}, "A1.6": {"men": 79}}
_t1, o18_on, _l1 = steps(True, S1, 8, kw18)
_t2, o18_off, _l2 = steps(False, S1, 8, kw18)
# owner 15.12.: CMD4_GEN_R 1.5: the 1.78 scene is no hold any more (the group acts with the general), the identity
# check moves to a scene with weaker riders (23b)
check("23 a battle at ratio 1.78 (over CMD4_GEN_R 1.5, owner 15.12.): the group acts, switch on and off differ",
      o18_on != o18_off and _t1._cmd4["state"] != "hold", _t1._cmd4["state"])
kw17 = {"A1.5": {"men": 40}, "A1.6": {"men": 40}}
_t3, o17_on, _l3 = steps(True, S1, 8, kw17)
_t4, o17_off, _l4 = steps(False, S1, 8, kw17)
check("23b a battle where the group stays in hold (ratio %.2f under 1.5): switch on and off give identical groups, "
      "abilities, roles every tick" % gp_sum(scene(100, S1, **kw17), ("A1.1", "A1.5", "A1.6"), ("E1.1",)),
      o17_on == o17_off and _t3._cmd4["state"] == "hold", [k for k in range(len(o17_on)) if o17_on[k] != o17_off[k]])
check("24 defaults: owner 1.5 / 1.5 (CMD4_GEN_R owner 15.12., was 2.0), guessed keep 0.3, hold 5 s, fall back 10 s, screen 40 m, switch on",
      OLD[0] is True and (C4.CMD4_SOLO_R, C4.CMD4_GEN_R, C4.CMD4_KEEP_D, C4.CMD4_STATE_S, C4.CMD4_FALL_S,
                          C4.CMD4_SCREEN_M) == (1.5, 1.5, 0.3, 5, 10, 40.0), OLD)

C4.CMD4_ON, CH.CH1_ON, CH.CH1B_ON, CS.CS1_ON = OLD
print("CMD4: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
