"""test_twai_el3.py - EL3: an elephant never attacks alone (twai_elescort.py, hooks in twai_elshock.py). Synthetic
situations (positions in metres, types from twai_units.json), always through Tactician.step so that F3, H2, CH1, the
arbiter and the other filters on the final groups have run. Scene of battle 2 (session 20261122_231325): A1.9 charges
E1.3 at 177 m, A1.7 stands 108 m from E1.3. Start: python twai_dev\\tests\\test_twai_el3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_arbiter as ARB
import twai_cavhold as CH
import twai_elchain as E4
import twai_elescort as E3
import twai_front2 as F2
import twai_linekeep as LK
import twai_pikes as PK
import twai_tactics as T
import twai_lineintact as LH1M; LH1M.LH1_ON = False   # LH1 pinned off (decision 23.11.: LH1 wins before dissolution, no line 1 EL3 backup)
import twai_giveup as GU
GU.GIVEUP_ON = False   # as test_twai_el2: no GU1 profiles in these small scenes

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
COUNT = [0]

ELE = "MERC_Syri_Mercenary_Elephants_Start"
TYP = {"gen": ("Rom_General", "cav"), "hast": ("Rom_Hastati", "inf"), "cit": ("GAR_Gre_Armed_Citizens", "inf"),
       "eq": ("Rom_Equites", "cav"), "ele": (ELE, "ranged"), "vel": ("Rom_Velites", "ranged"),
       "pike": ("Gre_Bronze_Shield_Pike", "inf")}


def check(name, ok, info=""):
    COUNT[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=70, bearing=None, routing=False):
    t, kind = TYP[typ]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": routing, "moving": False, "visible": True, "ammo": 400 if kind == "ranged" else None,
            "general": uid == "A1.1", "width": 20.0, "hidden": False, "under_fire": False,
            "range": 180.0 if typ == "ele" else None, "idle": False, "ctl": True, "spear": False}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {},
            "vehicles": {}, "caps": {"withdraw", "rout"}}


def tactician(roles, logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)      # we look towards +z
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = dict(roles)
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = {"withdraw", "rout"}, True
    return t


def grp(t, uid):
    return next((g for g in t.last_groups if uid in g["units"]), None)


ROLES = {"A1.1": "general", "A1.7": "line2", "A1.6": "line2", "A1.5": "hammer_left", "A1.4": "missile",
         "A1.8": "line1", "A1.9": "hammer_right"}
ROLES_L1 = dict(ROLES, **{"A1.7": "line1"})   # EL4 fix 23.11.: a free line 1 unit is no backup (line intact)
GEN = unit("A1.1", "gen", 0, -250, 35)
FAR_FIGHT = [unit("A1.8", "cit", -300, 40, 90), unit("E1.9", "cit", -300, 60, 150)]   # fight_on, out of reach
ELEP = unit("A1.9", "ele", 0, 0, 13)
E13 = unit("E1.3", "cit", 0, 177, 150)


def run(units, tick=100, roles=ROLES, logs=None, t=None):
    logs = [] if logs is None else logs
    t = t or tactician(roles, logs)
    t.step(scene(tick, units))
    return t, logs


print("--- 1. battle 2 scene: A1.7 at 108 m is the backup (LC2's 40 m line 1 limit does not apply)")
A17 = unit("A1.7", "cit", 60, 87, 90)
t, L = run([GEN, ELEP, A17, E13] + FAR_FIGHT)
g9, g7 = grp(t, "A1.9"), grp(t, "A1.7")
check("A1.9 charges E1.3 (EL2 group, attack)", g9 is not None and g9["name"] == "Elephant EL2 A1.9"
      and g9.get("target") == "E1.3", g9)
check("log 'EL3: A1.9 charges E1.3 with A1.7 (backup 108 m)'",
      "EL3: A1.9 charges E1.3 with A1.7 (backup 108 m)" in L, [l for l in L if l.startswith("EL")])
check("A1.7 gets the same target at once: 'EL3 backup A1.7' attack E1.3, no attack_from (frontal)",
      g7 is not None and g7["name"] == "EL3 backup A1.7" and g7.get("target") == "E1.3"
      and not g7.get("attack_from"), g7)
t1, L1 = run([GEN, ELEP, A17, E13] + FAR_FIGHT, roles=ROLES_L1)
check("EL4 fix: the same A1.7 as free line 1, E1.3 60 m beside its lane: no backup, waits, no 'EL3 backup'",
      E4.EL4_ON and any(l.startswith("EL3: A1.9 waits: no backup for E1.3") for l in L1)
      and not any(g["name"].startswith("EL3") for g in t1.last_groups), [l for l in L1 if l.startswith("EL")])
t1, L1 = run([GEN, ELEP, unit("A1.7", "cit", 5, 87, 90), E13] + FAR_FIGHT, roles=ROLES_L1)   # 5 m beside, 90 m ahead
check("EL4 fix: a free line 1 unit with E1.3 in its own lane in front (5 m sideways) is the backup",
      any(l.startswith("EL3: A1.9 charges E1.3 with A1.7") for l in L1)
      and (grp(t1, "A1.7") or {}).get("name") == "EL3 backup A1.7", [l for l in L1 if l.startswith("EL")])
for k in range(1, 6):
    t.step(scene(100 + k, [GEN, ELEP, A17, E13] + FAR_FIGHT))
g7 = grp(t, "A1.7")
check("5 ticks later the backup group is kept on the final groups (H2, CH1, CO1, arbiter left it)",
      g7 is not None and g7["name"] == "EL3 backup A1.7" and g7.get("target") == "E1.3", g7)
check("one charge log only (no new assignment every tick)",
      sum(1 for l in L if l.startswith("EL3: A1.9 charges")) == 1, [l for l in L if l.startswith("EL3")])

print("--- 2. no backup: the elephant waits behind the line")
far = unit("A1.7", "cit", 60, 30, 90)            # 156 m from E1.3
t, L = run([GEN, ELEP, far, E13] + FAR_FIGHT)
g9 = grp(t, "A1.9")
check("only a unit 156 m away: no charge (%s)" % (g9 and g9["task"]),
      g9 is not None and g9["task"] in ("move", "halt") and g9.get("target") != "E1.3", g9)
check("log 'EL3: A1.9 waits: no backup ...'", any(l.startswith("EL3: A1.9 waits: no backup") for l in L), L[-5:])
check("no EL2 charge log", not any(l.startswith("EL2: A1.9 charges") for l in L), L)
slow = unit("A1.7", "hast", 30, -50, 90)          # 114 m, Hastati 3.2 m/s: 36 s vs elephant 60 m / 5.6 m/s: 11 s
t, L = run([GEN, ELEP, slow, unit("E1.3", "cit", 0, 60, 150)] + FAR_FIGHT)
check("a slow unit (arrives 35 s after the elephant) is no backup: waits", not any(
    l.startswith("EL3: A1.9 charges") for l in L) and any(l.startswith("EL3: A1.9 waits") for l in L), L[-4:])
t, L = run([GEN, ELEP, unit("A1.5", "eq", 40, 120, 60), unit("E1.3", "hast", 0, 177, 150)] + FAR_FIGHT)
check("a rider is no backup on spears (Hastati): waits", any(l.startswith("EL3: A1.9 waits") for l in L)
      and (grp(t, "A1.5") or {}).get("name", "").startswith("EL3") is False, L[-4:])
t, L = run([GEN, ELEP, unit("A1.5", "eq", 40, 120, 60), E13] + FAR_FIGHT)
check("a shock rider is a backup on swords (citizens)", any(l.startswith("EL3: A1.9 charges E1.3 with A1.5")
                                                             for l in L), L[-4:])
t, L = run([unit("A1.1", "gen", 30, 120, 35), ELEP, unit("A1.4", "vel", -30, 120, 80), E13] + FAR_FIGHT)
check("the general and missile foot are no backup: waits", any(l.startswith("EL3: A1.9 waits") for l in L), L[-4:])

print("--- 3. backup lost: another within 60 m takes over, else the elephant leaves after 10 s")
own = [GEN, unit("A1.9", "ele", 0, 160, 13), unit("A1.7", "cit", 20, 170, 90)]
foe = [unit("E1.3", "cit", 0, 177, 150)]
L = []
t = tactician(ROLES, L)
t.step(scene(200, own + foe + FAR_FIGHT))
check("in contact: A1.9 charges E1.3 with A1.7 (EL4 on: bound by A1.7, no separate backup)", any(l.startswith(
      "EL3: A1.9 charges E1.3: bound (fights A1.7)" if E4.EL4_ON else "EL3: A1.9 charges E1.3 with A1.7") for l in L),
      [l for l in L if l.startswith("EL")])
own_l = [GEN, own[1], unit("A1.7", "cit", 20, 170, 40, routing=True), unit("A1.6", "cit", 40, 200, 80)]
t.step(scene(201, own_l + foe + FAR_FIGHT))
check("A1.7 routs, A1.6 is 46 m from E1.3: new backup", any(l.startswith("EL3: A1.9 new backup A1.6 on E1.3")
                                                           for l in L), [l for l in L if l.startswith("EL3")])
check("A1.6 attacks E1.3 as 'EL3 backup A1.6'", (grp(t, "A1.6") or {}).get("name") == "EL3 backup A1.6", grp(t, "A1.6"))
own_x = [GEN, own[1], unit("A1.6", "cit", 40, 200, 30, routing=True)]
seq = []
for k in range(12):
    t.step(scene(202 + k, own_x + foe + FAR_FIGHT))
    g = grp(t, "A1.9")
    seq.append((k, g["name"] if g else None))
check("A1.6 routs, nobody within 60 m: log 'lost its backup ... leaves in 10 s'",
      any(l.startswith("EL3: A1.9 lost its backup A1.6 on E1.3 (routs)") for l in L), [l for l in L if "EL3" in l])
check("the elephant keeps fighting for 9 s (Elephant EL2 A1.9)", all(n == "Elephant EL2 A1.9" for k, n in seq[:9]), seq)
check("after 10 s it leaves to the free side ('Elephant out', log 'EL3: A1.9 leaves E1.3')",
      any(n and n.startswith("Elephant out") for k, n in seq[9:])
      and any(l.startswith("EL3: A1.9 leaves E1.3: no backup for 10 s") for l in L), seq)

print("--- 3b. EL4 fix: no lost-backup exit while the target is bound (backup fights E1.3 and a neighbour)")
L = []
t = tactician(ROLES, L)
el_in = unit("A1.9", "ele", 0, 160, 13)
foe_b = [unit("E1.3", "cit", 0, 177, 150), unit("E1.5", "eq", 15, 182, 60)]   # riders: no EL4 next target
seq = []
for k in range(14):
    a17 = unit("A1.7", "cit", 0, 120, 90) if k == 0 else unit("A1.7", "cit", 8, 172, 90)   # walks up, then in both
    t.step(scene(400 + k, [GEN, el_in, a17] + foe_b + FAR_FIGHT))
    seq.append((grp(t, "A1.9") or {}).get("name"))
check("A1.7 touches E1.3 and E1.5: E1.3 stays bound, the elephant fights on 13 s (no 'Elephant out')",
      seq[0] == "Elephant EL2 A1.9" and all(n == "Elephant EL2 A1.9" for n in seq[1:]), seq)
check("no 'lost its backup' and no 'leaves E1.3: no backup' log",
      not any(l.startswith(("EL3: A1.9 lost its backup", "EL3: A1.9 leaves E1.3")) for l in L),
      [l for l in L if l.startswith("EL3")])

print("--- 4. lists and switch")
check("'EL3 backup' in twai_cavhold.EXEMPT, twai_front2.KEEP_PREFIX, twai_pikes.NO_RECRUIT",
      "EL3 backup A1.7".startswith(CH.EXEMPT) and "EL3 backup A1.7".startswith(F2.KEEP_PREFIX)
      and "EL3 backup A1.7".startswith(PK.NO_RECRUIT), "")
check("arbiter: 'EL3 backup' is EL3, class safety", ARB.owner_of("EL3 backup A1.7") == ("EL3", "safety"),
      ARB.owner_of("EL3 backup A1.7"))
E3.EL3_ON = False
t, L = run([GEN, ELEP, far, E13] + FAR_FIGHT)
g9 = grp(t, "A1.9")
check("switch off: EL2 as before, the elephant charges E1.3 alone, no EL3 line",
      g9 is not None and g9.get("target") == "E1.3" and not any("EL3" in l for l in L)
      and not any(g["name"].startswith("EL3") for g in t.last_groups), g9)
E3.EL3_ON = True

print("\nEL3: %d checks, %d failed" % (COUNT[0], len(fails)))
raise SystemExit(len(fails))
