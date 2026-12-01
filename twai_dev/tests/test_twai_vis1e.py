"""test_twai_vis1e.py - VIS1e (twai_farshooter.py): a TWAI defender sends a free unit (riders first) at enemy archers
or artillery that shoot at it from beyond its reaction range, visible ones and hidden shooters (VIS1c walk), also
while it advances (no double send with the hammer hunt), only when nothing more
important is going on (contact, enemy foot or riders near the line, a busy unit, phase, battle side), never at ghosts
or units never seen, always through the VIS1d check (refused send, break off, danger zone); the general's strike takes
a hidden lone shooter only without a visible prey and with twai_shooterrisk.allowed; switch off = the old engine.
Synthetic states. Start: python test_twai_vis1e.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_arbclaim as AC
import twai_enemyview as VI
import twai_farshooter as FS
import twai_seek as SK
import twai_shooterfoe as SF
import twai_shooterrisk as RK
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (VI.VIS1_ON, SK.SEEK1_ON, SF.VIS1C_ON, RK.VIS1D_ON, FS.VIS1E_ON)
VI.VIS1_ON, SK.SEEK1_ON, SF.VIS1C_ON, RK.VIS1D_ON, FS.VIS1E_ON = True, True, True, True, True
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": "Rom_General", "A1.2": "Rom_Hastati", "A1.3": "Rom_Principes", "A1.4": "Rom_Velites",
         "A1.5": "Rom_Equites", "A1.6": "Rom_Equites", "A1.7": "Rom_Hastati",
         "E1.2": "Syr_Greek_Levies", "E1.3": "GAR_Gre_Local_Archers", "E1.4": "Syr_Greek_Levies",
         "E1.5": "GAR_Gre_Local_Archers", "E1.6": "Syr_Greek_Levies", "E1.7": "Rom_Equites",
         "E1.8": "GAR_Gre_Local_Archers", "E1.9": "Gre_Ballista", "A1.8": "Rom_Ballista"}
MEN = {"A1.1": 100, "A1.2": 200, "A1.3": 200, "A1.4": 175, "A1.5": 100, "A1.6": 100, "A1.7": 200,
       "E1.2": 300, "E1.3": 175, "E1.4": 300, "E1.5": 175, "E1.6": 300, "E1.7": 100, "E1.8": 175,
       "E1.9": 40, "A1.8": 40}
POS = {"A1.1": (0, -80), "A1.2": (-60, 0), "A1.3": (0, 0), "A1.4": (0, -40), "A1.5": (-200, 0), "A1.6": (200, 0),
       "A1.7": (60, 0), "E1.2": (100, 700), "E1.3": (-100, 160), "E1.4": (0, 900)}
SPOT = (-100.0, 160.0)   # 165 m from A1.2 (archer range 155 + 20), 224 m from the velites (range 90 + 80)


def unit(uid, x, z, **kw):
    typ = TYPES[uid]
    role = DB.role_of({"type": typ})
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "ranged" if T.is_missile(role)
         else "inf", "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid],
         "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None):
    pos, kw = pos or POS, kw or {}
    us = [unit(k, v[0], v[1], **kw.get(k, {})) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def shoot(tick, vis=False, uid="E1.3"):
    return {uid: {"visible": vis, "ammo": 3000 - 20 * tick}}


def quiet(vis=False, uid="E1.3"):
    return {uid: {"visible": vis, "ammo": None}}


def tactician(ai="defender", logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else (lambda s: None)))
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.plan = {"intent": "x", "posture": "defend" if ai == "defender" else "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.7": "line1", "A1.4": "missile",
               "A1.5": "hammer", "A1.6": "hammer"}
    t.phase, t.phase_since = "hold" if ai == "defender" else "advance", 0
    t.init_men = dict(MEN)
    t.battle = {"kind": "field", "ai": ai}
    t.gabil.avail, t.gabil.known = {}, True
    return t


def run(pos, kw, n=4, t0=10, ai="defender", tt=None, logs=None, phase=None):
    """Full steps; kw(tick) gives the per unit overrides. Returns (tactician, logs, last state)."""
    logs = [] if logs is None else logs
    tt = tactician(ai, logs) if tt is None else tt
    st = None
    for tick in range(t0, t0 + n):
        if phase:
            tt.phase = phase
        st = scene(tick, pos, kw(tick))
        tt.step(st, {})
    return tt, logs, st


def gof(groups, uid):
    return next((g for g in groups if uid in (g.get("units") or [])), None)


def d2(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def on_e(groups, eid, spot):
    """Groups that go for enemy eid: an attack on it or a move onto its spot."""
    return [g for g in groups if g.get("target") == eid or (g.get("task") == "move" and g.get("to")
                                                              and d2(g["to"], spot) < 6)]


def vis1e(groups):
    return [g for g in groups if str(g.get("name") or "").startswith(FS.PRE)]


def merge(*ds):
    out = {}
    for d in ds:
        for k, v in d.items():
            out[k] = dict(out.get(k, {}), **v)
    return out


print("--- 1. far archers that shoot at the line")
t1, l1, _s = run(POS, lambda k: shoot(k, vis=True))
g5 = gof(t1.last_groups, "A1.5")
check("1 a visible far archer shoots (ammo drop, 165 m): one rider attacks it ('VIS1e far A1.5', halt), only one",
      g5["name"] == "VIS1e far A1.5" and g5["task"] == "attack" and g5["target"] == "E1.3"
      and g5["on_target_lost"] == "halt" and any("VIS1e: A1.5 goes for far archers E1.3 (165 m, shooting at A1.2)" in x
                                                for x in l1)
      and [g["name"] for g in on_e(t1.last_groups, "E1.3", SPOT)] == ["VIS1e far A1.5"]   # one unit per shooter
      and not gof(t1.last_groups, "A1.6")["name"].startswith(FS.PRE), (g5, [x for x in l1 if "VIS1e" in x]))
t2, l2, _s = run(POS, lambda k: shoot(k))
g5 = gof(t2.last_groups, "A1.5")
check("2 a hidden far shooter: the same rider walks onto its spot (VIS1c move), a VIS1c chase holds it, log 'hidden'",
      g5["name"] == "VIS1e far A1.5" and g5["task"] == "move" and d2(g5["to"], SPOT) < 6
      and "E1.3" in SF.chased(t2) and any("E1.3 (165 m, shooting at A1.2, hidden)" in x for x in l2), (g5, l2[-6:]))
p3 = dict(POS, **{"E1.5": (100, 160), "E1.8": (0, 170)})
t3, l3, _s = run(p3, lambda k: merge(shoot(k, True), shoot(k, True, "E1.5"), shoot(k, True, "E1.8")))
jb = FS.jobs(t3)
check("3 three far archers: two jobs on two archers (VIS1E_MAX 2), nobody goes for the third",
      len(jb) == 2 and {j["foe"] for j in jb.values()} == {"E1.3", "E1.5"}
      and not [g for g in vis1e(t3.last_groups) if g.get("target") == "E1.8"], jb)
t4, _l, _s = run(POS, lambda k: quiet(vis=True))
t5, _l, _s = run(POS, lambda k: merge(quiet(vis=True), {"A1.2": {"under_fire": True}}))
check("4 a visible archer that does not shoot: nothing; no ammo reading but A1.2 in its range under fire: the rider goes",
      not vis1e(t4.last_groups) and not FS.jobs(t4) and gof(t5.last_groups, "A1.5")["name"] == "VIS1e far A1.5",
      (vis1e(t4.last_groups), gof(t5.last_groups, "A1.5")))
p6 = dict(POS, **{"E1.3": (0, 100)})
t6, _l, _s = run(p6, lambda k: shoot(k, vis=True))
check("5 an archer within the reach of the own missiles (velites shoot it): no VIS1e job, the old answer stays",
      not FS.jobs(t6) and gof(t6.last_groups, "A1.4").get("target") == "E1.3", gof(t6.last_groups, "A1.4"))



def hammers(t):
    t.roles.update({"A1.5": "hammer_left", "A1.6": "hammer_right"})
    return t


la = []
ta, la, _s = run(dict(POS, **{"E1.3": (0, 170)}), lambda k: shoot(k, vis=True), tt=hammers(tactician(logs=la)),
                 logs=la, phase="advance")
check("6 phase advance, an archer 170 m in front, 260 m from both hammer wait points: a hammer rider goes for it",
      ta.phase == "advance" and FS.jobs(ta).get("A1.5", {}).get("foe") == "E1.3"
      and gof(ta.last_groups, "A1.5")["name"] == "VIS1e far A1.5", (ta.phase, FS.jobs(ta)))
lh = []
th, lh, _s = run(POS, lambda k: shoot(k, vis=True), tt=hammers(tactician(logs=lh)), logs=lh, phase="advance")
check("7 phase advance, the archer within 220 m of the left wait point: the old hammer hunt takes it, no VIS1e double",
      [g["name"] for g in on_e(th.last_groups, "E1.3", SPOT)] == ["Hunt A1.5"] and not FS.jobs(th)
      and not vis1e(th.last_groups), (on_e(th.last_groups, "E1.3", SPOT), FS.jobs(th)))

print("--- 2. nothing more important")
p7 = dict(POS, **{"E1.6": (150, 150)})
t7, l7, _s = run(p7, lambda k: shoot(k, vis=True))
p8 = dict(POS, **{"E1.7": (200, 220)})
t8, _l, _s = run(p8, lambda k: shoot(k, vis=True))
check("8 enemy melee foot 175 m or an enemy rider 260 m from line 1 (not next to the archer): nothing is sent",
      not FS.jobs(t7) and not vis1e(t7.last_groups) and not FS.jobs(t8), (vis1e(t7.last_groups), FS.jobs(t8)))
p9 = dict(POS, **{"E1.8": (-210, 20)})
t9, _l, _s = run(p9, lambda k: shoot(k, vis=True))
check("9 the near rider is in melee (a visible enemy within 35 m): it stays, the other rider goes",
      gof(t9.last_groups, "A1.6")["name"] == "VIS1e far A1.6" and not gof(t9.last_groups, "A1.5")["name"].startswith(
          FS.PRE), (gof(t9.last_groups, "A1.5"), gof(t9.last_groups, "A1.6")))
tc = tactician()
for tick in (10, 11):
    stc = scene(tick, dict(POS, **{"E1.8": (-60, 20)}), shoot(tick, vis=True))
    VI.update(tc, stc)
e3 = stc["by_id"]["E1.3"]
why_c = FS.more_important(tc, stc, tc.foes(stc), e3)
tc.phase = "engage"
why_p = FS.more_important(tc, stc, tc.foes(stc), e3)
ta = tactician("attacker")
VI.update(ta, stc)
check("10 line 1 in contact, phase engage or the battle attacker: something more important (no send)",
      why_c == "A1.2 is in contact" and why_p == "phase engage"
      and FS.more_important(ta, stc, ta.foes(stc), e3) == "not the defender of a field battle", (why_c, why_p))
t10, l10, _s = run(POS, lambda k: shoot(k, vis=True))
run(p7, lambda k: shoot(k, vis=True), n=1, t0=14, tt=t10, logs=l10)
check("11 a running job ends when enemy foot comes within 200 m of the line: the rider is back in its own group",
      not FS.jobs(t10) and not gof(t10.last_groups, "A1.5")["name"].startswith(FS.PRE)
      and any("VIS1e: A1.5 stops going for E1.3 (more important: E1.6 threatens the line)" in x for x in l10),
      [x for x in l10 if "VIS1e" in x])
td = tactician()
for tick in (10, 11):
    std = scene(tick, POS, shoot(tick, vis=True))
    VI.update(td, std)
gd = [{"name": "CH1 hold A1.5", "units": ["A1.5"], "task": "move", "to": [-200, -20]},
      {"name": "Hammer right waits", "units": ["A1.6"], "task": "move", "to": [200, 0]},
      {"name": "Line 1", "units": ["A1.2", "A1.3", "A1.7"], "task": "move", "to": [0, 0]}]
FS.apply(td, std, gd, td.foes(std))
check("12 direct pass: the rider held by CH1 (safety) is not taken, the one in its role group is",
      gof(gd, "A1.5")["name"] == "CH1 hold A1.5" and gof(gd, "A1.6")["name"] == "VIS1e far A1.6"
      and (AC.claim_of(td, "A1.6") or {}).get("src") == "VIS1e", gd)
std = scene(12, POS, shoot(12, vis=True))
VI.update(td, std)
f5 = {"name": "F5 out A1.6", "units": ["A1.6"], "task": "move", "to": [150, 60]}
gd = [dict(f5, units=["A1.6"])]
FS.apply(td, std, gd, td.foes(std))
check("13 the F5 cycle on the target pauses the job: the F5 group stays, the job lives", gd == [f5]
      and FS.jobs(td).get("A1.6", {}).get("foe") == "E1.3", (gd, FS.jobs(td)))

print("--- 3. never ghosts, never unseen units")
pg = dict(POS, **{"E1.5": (100, 160)})
tg, _l, stg = run(pg, lambda k: merge(quiet(), quiet(vis=k < 12, uid="E1.5")), n=6)
check("14 a hidden archer that never shot and a ghost (seen, now hidden, quiet): not in tac.foes, no job",
      not {"E1.3", "E1.5"} & {e["id"] for e in tg.foes(stg)} and not FS.jobs(tg) and not vis1e(tg.last_groups),
      (FS.jobs(tg), [e["id"] for e in tg.foes(stg)]))
run(POS, lambda k: quiet(), n=10, t0=14, tt=t2, logs=l2)
g5 = gof(t2.last_groups, "A1.5")
check("15 the hidden shooter stops shooting (ghost): the job ends, its claim is released, the VIS1c walk goes on",
      not FS.jobs(t2) and (AC.claim_of(t2, "A1.5") or {}).get("src") != "VIS1e" and g5["name"] == "VIS1c chase A1.5"
      and any("VIS1e: A1.5 stops going for E1.3 (E1.3 out of sight or in a danger zone)" in x for x in l2),
      (g5, [x for x in l2 if "VIS1e" in x]))

print("--- 4. the VIS1d check")
ps = dict(POS, **{"E1.6": (-130, 220)})   # 67 m from the archer, 231 m from line 1
t11, l11, _s = run(ps, lambda k: shoot(k, vis=True))
check("16 spears next to the archer: twai_shooterrisk.allowed refuses the send, log 'no unit for far archers'",
      not FS.jobs(t11) and not vis1e(t11.last_groups)
      and any("VIS1e: no unit for far archers E1.3 (E1.6 next to the shooter)" in x for x in l11),
      [x for x in l11 if "VIS1" in x])
t12, l12, _s = run(POS, lambda k: shoot(k, vis=True))
run(ps, lambda k: shoot(k, vis=True), n=1, t0=14, tt=t12, logs=l12)
g5 = gof(t12.last_groups, "A1.5")
zs = RK.danger_zones(t12)
check("17 spears show next to the archer during the ride: VIS1d back walk, danger zone at the spot, the job ends",
      g5["name"] == "VIS1d back A1.5" and zs and d2(zs[0]["c"], SPOT) < 1 and not FS.jobs(t12)
      and any("VIS1e: A1.5 stops going for E1.3 (VIS1d: danger, the unit turns back)" in x for x in l12),
      (g5, zs, [x for x in l12 if "VIS1" in x][-4:]))
run(ps, lambda k: merge(shoot(k, vis=True), quiet(uid="E1.6")), n=6, t0=15, tt=t12, logs=l12)
check("18 the spears out of sight (a ghost, still known): nobody is sent to that archer again",
      not FS.jobs(t12) and not vis1e(t12.last_groups) and RK.zone_at(t12, scene(20, ps), SPOT) is not None,
      (FS.jobs(t12), vis1e(t12.last_groups)))
pm = {k: v for k, v in POS.items() if k not in ("A1.5", "A1.6")}
t13, _l, _s = run(pm, lambda k: shoot(k, vis=True))
g4 = gof(t13.last_groups, "A1.4")
check("19 no rider: the velites go, an attack with keep_range_m (they shoot from range, VIS1d A)",
      g4["name"] == "VIS1e far A1.4" and g4["task"] == "attack" and g4.get("keep_range_m", 0) >= 40, g4)

print("--- 5. B: the general's strike")
pgen = dict(POS, **{"E1.3": (-60, -200)})
t14, l14, _s = run(pgen, lambda k: shoot(k), n=3, phase="engage")
g1 = gof(t14.last_groups, "A1.1")
pgv = dict(pgen, **{"E1.5": (80, -200)})
t15, l15, _s = run(pgv, lambda k: merge(shoot(k), shoot(k, True, "E1.5")), n=3, phase="engage")
g1v = gof(t15.last_groups, "A1.1")
check("20 engage, a hidden lone shooter: 'VIS1e general A1.1' walks onto it (log); with a visible lone skirmisher "
      "too the old strike takes the visible one",
      g1["name"] == "VIS1e general A1.1" and g1["task"] == "move" and d2(g1["to"], (-60, -200)) < 6
      and any("VIS1e: general strike (A1.1) takes hidden shooter E1.3" in x for x in l14)
      and g1v["name"] == "General strike" and g1v["target"] == "E1.5" and "A1.1" not in FS.jobs(t15), (g1, g1v))
tb = tactician()
tb.phase = "engage"
pb = dict(pgen, **{"E1.6": (20, -150)})   # 94 m from the shooter, 49 m from the general's way
for tick in (10, 11):
    stb = scene(tick, pb, shoot(tick))
    VI.update(tb, stb)
gb = [{"name": "General", "units": ["A1.1"], "task": "move", "to": [0, -70]}]
alone = [e["id"] for e in FS.gen_targets(tb, stb, stb["by_id"]["A1.1"], tb.foes(stb), tb.own(stb))]
FS.apply(tb, stb, gb, tb.foes(stb))
refused = gb[0]["name"] == "General" and not FS.jobs(tb)
gb = [{"name": "General", "units": ["A1.1"], "task": "move", "to": [0, -70]}]
stb2 = scene(12, pgen, shoot(12))
VI.update(tb, stb2)
FS.apply(tb, stb2, gb, tb.foes(stb2))
check("21 enemy foot near his way: the old gates pass, twai_shooterrisk.allowed refuses; without it the strike is taken",
      alone == ["E1.3"] and refused and gof(gb, "A1.1")["name"] == "VIS1e general A1.1"
      and FS.jobs(tb).get("A1.1", {}).get("kind") == "gen", (alone, refused, gb))

print("--- 6. enemy artillery, own artillery")
PA = dict(POS, **{"E1.9": (300, 380)})   # Gre_Ballista, range 435 m (twai_artillery.ranges): 449 m from A1.7


def art(k, vis):
    return {"E1.9": {"visible": vis, "ammo": 1000 - 30 * k}}


t17, l17, _s = run(PA, lambda k: merge(quiet(vis=True), art(k, True)))
g6 = gof(t17.last_groups, "A1.6")
check("22 visible enemy artillery shoots from about 400 m: the right rider attacks it ('far artillery' log)",
      g6["name"] == "VIS1e far A1.6" and g6["task"] == "attack" and g6["target"] == "E1.9"
      and any("VIS1e: A1.6 goes for far artillery E1.9" in x for x in l17), (g6, [x for x in l17 if "VIS1e" in x]))
t18, l18, _s = run(PA, lambda k: merge(quiet(vis=True), art(k, False)))
g6 = gof(t18.last_groups, "A1.6")
check("23 hidden artillery that shoots (VIS1 shooter): the rider walks onto its spot (VIS1c), log 'hidden'",
      g6["name"] == "VIS1e far A1.6" and g6["task"] == "move" and d2(g6["to"], PA["E1.9"]) < 6
      and any("far artillery E1.9" in x and "hidden" in x for x in l18), (g6, [x for x in l18 if "VIS1" in x]))
po = dict({k: v for k, v in POS.items() if k not in ("A1.4", "A1.5", "A1.6")}, **{"A1.8": (0, -120)})
tq = tactician()
for tick in (10, 11):
    stq = scene(tick, po, shoot(tick, vis=True))
    VI.update(tq, stq)
oth = {"name": "others", "units": ["A1.8"], "task": "halt"}
cq = FS.candidates(tq, stq, stq["by_id"]["E1.3"], tq.own(stq), {"A1.8": oth}, tq.foes(stq), 11, FS._mem(tq, 11))
check("24 own artillery is never sent: not free (role artillery), no candidate",
      FS.free(tq, stq, stq["by_id"]["A1.8"], oth, tq.foes(stq), 11) == "role artillery" and cq == [], cq)

print("--- 7. the switch")
FS.VIS1E_ON = False
t16, l16, _s = run(POS, lambda k: shoot(k, vis=True))
FS.VIS1E_ON = True
check("25 switch off: no VIS1e group, nobody goes for the far archer (the old engine)",
      not vis1e(t16.last_groups) and not on_e(t16.last_groups, "E1.3", SPOT) and not any("VIS1e" in x for x in l16),
      on_e(t16.last_groups, "E1.3", SPOT))

VI.VIS1_ON, SK.SEEK1_ON, SF.VIS1C_ON, RK.VIS1D_ON, FS.VIS1E_ON = SAVE
if fails:
    print("RESULT vis1e: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vis1e: OK (25 checks)")
