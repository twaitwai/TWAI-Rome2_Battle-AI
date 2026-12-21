"""test_twai_uf3.py - UF3: a settlement defence under missile fire it cannot answer shelters out of his range or
sallies out (twai_fireshelter.py, owner rules 20.12.). Synthetic unit data (UnitDB(data=...)), no game files, so the
test runs the same in the Attila and the Rome II repo. Losses are stubbed (tac.losses). Start:
python twai_dev\\tests\\test_twai_uf3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_enemyview as VI
import twai_fireshelter as FSH
import twai_firesortie as FSO
import twai_stayin as SD
import twai_tactics as T

fails = []
UNITS = {
    "T_Gen": {"role": "shock_cav", "men": 60, "speed_run": 9.0, "cost": 900},
    "T_Sword": {"role": "melee_inf", "men": 120, "speed_run": 4.5, "cost": 600},
    "T_Spear": {"role": "spear_inf", "men": 120, "speed_run": 4.2, "cost": 500},
    "T_Cav": {"role": "shock_cav", "men": 80, "speed_run": 9.0, "cost": 700},
    "T_Bow": {"role": "missile_inf", "men": 120, "speed_run": 4.0, "cost": 400, "missile": {"range": 150}},
    "T_Long": {"role": "missile_inf", "men": 120, "speed_run": 4.0, "cost": 450, "missile": {"range": 200}},
    "T_HA": {"role": "missile_cav", "men": 80, "speed_run": 10.0, "cost": 600, "missile": {"range": 160}},
    "T_Levy": {"role": "melee_inf", "men": 60, "speed_run": 4.0, "cost": 150},
    "T_Elite": {"role": "melee_inf", "men": 160, "speed_run": 4.0, "cost": 1500},
}
DB = T.UnitDB(data=dict(UNITS))
KIND = {"T_Gen": "cav", "T_Cav": "cav", "T_HA": "cav", "T_Bow": "ranged", "T_Long": "ranged"}


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, **kw):
    u = {"id": uid, "side": uid[0], "type": typ, "kind": KIND.get(typ, "inf"), "x": float(x), "z": float(z),
         "bearing": 180.0 if uid[0] == "E" else 0.0, "men": UNITS[typ]["men"], "routing": False, "moving": False,
         "visible": True, "ammo": None, "general": uid == "A1.1", "width": 30.0, "hidden": False, "under_fire": False,
         "range": None, "idle": False, "ctl": True, "spear": typ == "T_Spear"}
    u.update(kw)
    return u


def mkst(units, tick):
    us = [dict(u) for u in units]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": set()}


def tac(battle, hit=()):
    td = T.Tactician(DB, log=None)
    td.logs = []
    td.log = td.logs.append
    td.battle = battle
    td.plan = {"intent": "x", "posture": "defend"}
    td.losses = lambda uid, now, span=10: 5 if uid in hit else 0
    return td


SIEGE = {"kind": "siege", "ai": "defender"}
BASE = [un("A1.1", "T_Gen", 0, -20), un("A1.2", "T_Sword", -40, 120), un("A1.3", "T_Sword", 40, 120),
        un("A1.4", "T_Bow", 0, 125), un("E1.1", "T_Long", 0, 330), un("E1.2", "T_Long", 60, 330)]


def run(td, units, t0, t1):
    out = None
    for k in range(t0, t1):
        st = mkst(units, k)
        VI.update(td, st)
        out = []
        for u in td.own(st):
            out.append({"name": "hold %s" % u["id"], "units": [u["id"]], "task": "halt"})
        FSH.apply(td, st, out)
    return out


def of(groups, uid):
    return next((g for g in groups if uid in g["units"]), None)


def name(groups, uid):
    return (of(groups, uid) or {}).get("name", "")


# 1-4 scope
BASE0 = [un("A1.2", "T_Sword", 0, 0), un("E1.1", "T_Long", 0, 300)]
MG_REAL = __import__("twai_mapgate").confirmed_model
check("1 a field battle is no settlement defence", FSH.scope(tac({"kind": "land", "ai": "defender"})) is None)
check("2 a siege defence without a city map is 'nomap'", FSH.scope(tac(SIEGE)) == "nomap")
vt = tac({"kind": "settlement", "battle_type": "settlement_unfortified", "ai": "defender"})
VS = __import__("twai_village").state(vt)
ok3 = FSH.scope(vt, mkst(BASE0, 1)) == "village" and VS["mode"] is None   # no confirmed map: VIL1's mode untouched
FSH.sys.modules["twai_mapgate"].confirmed_model = lambda tac, who="?", st=None: object()   # stub: VIL1 commands
VS["mode"] = "hold"
ok3 = ok3 and FSH.scope(vt, mkst(BASE0, 1)) == "village"
VS["mode"] = "field"
check("3 a village: 'village' (no map: VIL1's mode left undecided; hold mode), VIL1 field mode nothing",
      ok3 and FSH.scope(vt, mkst(BASE0, 1)) is None)
FSH.sys.modules["twai_mapgate"].confirmed_model = MG_REAL


class Box:   # a small walled place (fort stub): inside = a square of +-half m round the plaza
    def __init__(self, half):
        self.half, self.plaza, self.ring_r, self.gaps = half, (0.0, 60.0), half, [{"pt": (0.0, 60.0 + half)}]

    def is_inside(self, x, z):
        return abs(x - self.plaza[0]) <= self.half and abs(z - self.plaza[1]) <= self.half


ft = tac({"kind": "field", "ai": "defender"})
ft._fort1 = {"fort": "defender", "model": Box(70.0)}
ok4 = FSH.scope(ft) == "fort"
ft._fort1["f2mode"] = "out"
check("4 a fort defence is 'fort', FORT2 'out' nothing", ok4 and FSH.scope(ft) is None)

# 5 answer check
td = tac(SIEGE)
st = mkst(BASE, 1)
sh = [e for e in st["units"] if e["side"] == "E"]
loose = FSH.unanswered(td, td.own(st), sh)
st2 = mkst(BASE[:3] + [un("A1.4", "T_Long", 0, 125)] + BASE[4:], 1)
check("5 his 200 m bows out-range our 150 m bows (unanswered), our 200 m bows answer them",
      len(loose) == 2 and FSH.unanswered(td, td.own(st2), sh) == [], [e["id"] for e in loose])

# 6-9 shelter without a map (siege defence, nomap)
td = tac(SIEGE, hit=("A1.2", "A1.3"))
g = run(td, BASE, 1, 6)
s2 = of(g, "A1.2") or {}
pt = tuple(s2.get("to") or (0, 999))
far = min(((pt[0] - e["x"]) ** 2 + (pt[1] - e["z"]) ** 2) ** 0.5 for e in BASE if e["side"] == "E")
cen = td._uf3["centre"]
check("6 a hit sword unit shelters out of every shooter's reach, inside (near the start centre)",
      s2.get("name", "").startswith("UF3 shelter") and far >= 200 + 20 - 0.1
      and ((pt[0] - cen[0]) ** 2 + (pt[1] - cen[1]) ** 2) ** 0.5 <= FSH.UF3_NOMAP_R, (s2, far))
check("7 own bows keep their post and shoot (no UF3 order)", not name(g, "A1.4").startswith("UF3"), name(g, "A1.4"))
check("8 the decision is logged with 'UF3:'", any(x.startswith("UF3:") for x in td.logs), td.logs[-3:])
td0 = tac(SIEGE)
g0 = run(td0, BASE, 1, 6)
td1 = tac(SIEGE, hit=("A1.2", "A1.3"))
g1 = run(td1, BASE[:3] + [un("A1.4", "T_Long", 0, 125)] + BASE[4:], 1, 6)
check("9 no losses, or our shooters answer: no UF3 order", not any(x["name"].startswith("UF3") for x in g0 + g1))


class Plaza:   # a city model without a closed wall ring (no siege_def): only its plaza is known
    plaza, walled, inside, gates = (20.0, 0.0), False, None, []


td = tac(SIEGE, hit=("A1.2", "A1.3"))
td.city = Plaza()
g = run(td, BASE, 1, 6)
pt = tuple((of(g, "A1.2") or {}).get("to") or (0, 999))
check("10 owner 20.12.: without a map the plaza is the centre; the spot lies round it",
      FSH.scope(td) == "nomap" and FSH._centre(td, td._uf3, None, []) == (20.0, 0.0)
      and ((pt[0] - 20.0) ** 2 + pt[1] ** 2) ** 0.5 <= FSH.UF3_NOMAP_R, (pt, of(g, "A1.2")))

# 11 assault: his foot 30 m from our bows' post -> the shelter ends at once
storm = BASE + [un("E1.3", "T_Sword", 0, 160)]
g = run(td, storm, 6, 7)
check("11 his foot assaults a post: sheltered units back to their posts", not name(g, "A1.2").startswith("UF3"),
      name(g, "A1.2"))

# 12 calm: his shooters walk out of range of our posts -> after UF3_CALM_S the shelter ends
td = tac(SIEGE, hit=("A1.2", "A1.3"))
run(td, BASE, 1, 6)
gone = BASE[:4] + [un("E1.1", "T_Long", 0, 700), un("E1.2", "T_Long", 60, 700)]
g_mid = run(td, gone, 6, 8)
g = run(td, gone, 8, 8 + FSH.UF3_CALM_S + 1)
check("12 shooters out of range: shelter holds, then ends after the calm time",
      name(g_mid, "A1.2").startswith("UF3 shelter") and not name(g, "A1.2").startswith("UF3")
      and td._uf3["on"] is False, (name(g_mid, "A1.2"), name(g, "A1.2")))

# 13-18 sortie in a small fort (Box 30: inside z 30..90; his 200 m bows at z 245 reach all of it: no spot).
# 13-20 and 25 test the per-unit sortie of 20.12., kept behind UF3F_ON off (UF3f, owner 21.12.: test_twai_uf3f.py)
FSO.UF3F_ON = False
FORT = [un("A1.1", "T_Gen", 0, 40), un("A1.2", "T_Sword", -25, 88), un("A1.3", "T_Sword", 25, 88),
        un("A1.4", "T_Bow", 0, 85, ammo=0), un("E1.1", "T_Long", 0, 245)]


def fort(units, hit=("A1.2", "A1.3"), half=30.0):
    td = tac({"kind": "field", "ai": "defender", "fort": "defender"}, hit=hit)
    td._fort1 = {"fort": "defender", "model": Box(half)}
    return td, run(td, units, 1, 6)


td, g = fort(FORT + [un("A1.6", "T_Cav", 300, 150), un("E1.7", "T_Levy", 310, 170)])
s2 = of(g, "A1.2") or {}
check("13 no shelter spot in the fort, own bows dry: the unit sallies on his shooter (an own rider out in the field "
      "fighting his foot is no post: no assault)",
      s2.get("name", "").startswith("UF3 sortie") and s2.get("task") == "attack" and s2.get("target") == "E1.1", s2)
check("14 the general never sallies", not name(g, "A1.1").startswith("UF3 sortie"), name(g, "A1.1"))
ELITES = [un("E1.5", "T_Elite", 20, 255), un("E1.6", "T_Elite", -20, 255), un("E1.9", "T_Elite", 0, 265)]
esc = FORT + ELITES + [un("E1.7", "T_Levy", 120, 180)]
td, g = fort(esc)
check("15 his shooter strongly escorted: the sortie takes his nearest weaker foot",
      (of(g, "A1.2") or {}).get("target") == "E1.7", of(g, "A1.2"))
fast = [u for u in FORT if u["id"] != "E1.1"] + [un("E1.1", "T_HA", 0, 205), un("E1.7", "T_Levy", 120, 170)]
td, g = fort(fast)
check("16 a faster shooter is not chased by foot: the sortie takes reachable foot",
      (of(g, "A1.2") or {}).get("target") == "E1.7", of(g, "A1.2"))
cav = [un("A1.5", "T_Cav", 0, 80)] + FORT + ELITES + [un("E1.8", "T_Spear", -40, 160), un("E1.7", "T_Levy", 120, 180)]
td, g = fort(cav, hit=("A1.2", "A1.3", "A1.5"))
t2, t5 = (of(g, "A1.2") or {}).get("target"), (of(g, "A1.5") or {}).get("target")
check("17 a rider never sallies into a spear front (foot may take the spears)", t2 == "E1.8" and t5 == "E1.7",
      (of(g, "A1.2"), of(g, "A1.5")))
td, g = fort(FORT)
rout = [u for u in FORT if u["id"] != "E1.1"] + [un("E1.1", "T_Long", 0, 245, routing=True)]
g = run(td, rout, 6, 7)
check("18 his shooters fled: the sortie ends (back to the posts)", not name(g, "A1.2").startswith("UF3")
      and "A1.2" not in td._uf3["jobs"], name(g, "A1.2"))

# 19-20 SD1 lets UF3's own groups pass, others are still fenced
td, g = fort(FORT)
sg = of(g, "A1.2")
check("19 SD1 judge passes the UF3 sortie, not a plain attack of the same unit",
      SD.judge.__code__ is not None and FSH.passes(td, {"id": "A1.2"}, sg)
      and not FSH.passes(td, {"id": "A1.2"}, {"name": "line", "units": ["A1.2"], "task": "attack"}))
check("20 SD1 sortie_veto: SN5b may support a UF3 sortie target", FSH.open_target(td, {"id": "E1.1"})
      and not FSH.open_target(td, {"id": "E1.9"}))

# 24 the field hook in a full Tactician.step (siege defence without a city map)
td = tac(SIEGE, hit=("A1.2", "A1.3"))
td.anchor, td.face, td.phase, td.phase_since = (0.0, 100.0), (0.0, 400.0), "deploy", 0
for k in range(1, 12):
    td.step(mkst(BASE, k), {})
check("24 Tactician.step: the hit sword units get UF3 shelter orders",
      name(td.last_groups, "A1.2").startswith("UF3 shelter") and name(td.last_groups, "A1.3").startswith("UF3 shelter"),
      [x["name"] for x in td.last_groups])


class Wall:   # walled city stub for SD1: z > 150 is outside the wall
    plaza, gates, walled, inside = (0.0, 0.0), [], True, True

    def wall_dist(self, x, z):
        return abs(z - 150.0)

    def is_inside(self, x, z):
        return z < 150.0


# 25 SD1's fence keeps UF3's sortie outside the walls, a plain attack outside is still called back in
td, g = fort(FORT)
td.city = Wall()
td.siege_def = lambda: True
td.outside_sure = lambda x, z: z > 150.0
td.elevated = lambda u: False
out_units = [un("A1.2", "T_Sword", -25, 200), un("A1.3", "T_Sword", 25, 200)] + FORT[3:]
fenced = SD.fence(td, mkst(out_units, 7), [dict(of(g, "A1.2")), {"name": "line", "units": ["A1.3"], "task": "attack",
                                                                  "target": "E1.1"}])
check("25 SD1 fence: the UF3 sortie stays, a plain attack outside goes back in",
      name(fenced, "A1.2").startswith("UF3 sortie") and name(fenced, "A1.3").startswith("SD1 back in"),
      [x["name"] for x in fenced])
FSO.UF3F_ON = True

# 21 safety wins: a unit in a withdraw group is left alone
td = tac(SIEGE, hit=("A1.2", "A1.3"))
for k in range(1, 6):
    st = mkst(BASE, k)
    VI.update(td, st)
    out = [{"name": "Withdraw A1.2", "units": ["A1.2"], "task": "withdraw"},
           {"name": "hold", "units": ["A1.1", "A1.3", "A1.4"], "task": "halt"}]
    FSH.apply(td, st, out)
check("21 a withdrawing unit is not taken, the other one shelters", of(out, "A1.2")["task"] == "withdraw"
      and name(out, "A1.3").startswith("UF3 shelter"), [x["name"] for x in out])

# 22 switch off
FSH.UF3_ON = False
td = tac(SIEGE, hit=("A1.2", "A1.3"))
g = run(td, BASE, 1, 6)
FSH.UF3_ON = True
check("22 switch off: no UF3 order", not any(x["name"].startswith("UF3") for x in g))

# 23 hook order in the siege path: after SN5b's after() (behind siege_filter), before SD1's fence
src = open(os.path.join(os.path.dirname(T.__file__), "twai_tactics.py"), encoding="utf-8").read()
i_f, i_a, i_u, i_s = (src.find(k) for k in ("groups = self.siege_filter(groups, st)", "groups = SL.after(self, groups)",
                                            "FSH.apply(self, st, groups, foes)", "groups = SD.fence(self, st, groups)"))
i_v = src.find("groups = VCY.finish(self, st, foes, groups, used")
check("23 hooks: siege path filter < SN5b after < UF3 < SD1 fence; field path after VCY.finish",
      0 < i_f < i_a < src.find("FSH.apply", i_a) < i_s and 0 < i_v < i_u, (i_f, i_a, i_u, i_s, i_v))

print("RESULT %d fails" % len(fails))
raise SystemExit(len(fails))
