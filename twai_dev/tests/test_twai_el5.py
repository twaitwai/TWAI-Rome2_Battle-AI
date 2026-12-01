"""test_twai_el5.py - EL5: elephants get block support at the end of the battle (twai_elesupport.py, hooks in
twai_elescort.py, twai_pikewall.py, twai_lineintact.py). Synthetic situations (positions in metres, types from
twai_units.json), through Tactician.step so that PKW1/PHX1, LH1, CO1 and the arbiter have run on the final groups.
Scene of game test 20261124_155201 battle 4 (16:58:45): the elephant A1.9 fights the free E1.4, the only own foot
left is the phalanx block (pike A1.2, hoplites A1.3 and A1.6) idle on its slots. LH1, PKW1 and PHX1 stay on.
Start: python twai_dev\\tests\\test_twai_el5.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import twai_elescort as E3
import twai_elesupport as E5
import twai_tactics as T
import twai_giveup as GU
GU.GIVEUP_ON = False   # as test_twai_el3: no GU1 profiles in these small scenes

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
COUNT = [0]

TYP = {"gen": ("Rom_General", "cav"), "cit": ("GAR_Gre_Armed_Citizens", "inf"), "eq": ("Rom_Equites", "cav"),
       "ele": ("MERC_Syri_Mercenary_Elephants_Start", "ranged"), "pike": ("Gre_Bronze_Shield_Pike", "inf"),
       "hop": ("AOR_9_lucanian_hoplites", "inf"), "sword": ("Gal_Shortswordsmen", "inf")}


def check(name, ok, info=""):
    COUNT[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=120, bearing=None, routing=False):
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


def el(logs, pre="EL"):
    return [x for x in logs if x.startswith(pre)]


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.7": "line2", "A1.8": "line1",
         "A1.9": "hammer_right"}
GEN = unit("A1.1", "gen", 0, -250, 35)
BLOCK = [unit("A1.2", "pike", -40, 0, 190), unit("A1.3", "hop", 0, 0, 150), unit("A1.6", "hop", 40, 0, 140)]
FAR_FIGHT = [unit("A1.8", "cit", -300, 40, 90), unit("E1.9", "cit", -300, 60, 150)]   # fight_on, out of reach
E14 = unit("E1.4", "cit", 60, 90, 120)
BUMP = [unit("A1.9", "ele", 60, 75, 21)] + [E14]          # the elephant in melee with the free E1.4 (15 m)
WARM = [unit("A1.9", "ele", 0, -120, 21)]                 # tick 1: no enemy near, the PKW1 pass forms the block


def battle(units_melee, ticks, roles=ROLES, logs=None, t=None, start=100, warm=True):
    """One warm-up tick (the block exists), then the melee scene for ticks steps; per tick the A1.9 and A1.6 groups."""
    logs = [] if logs is None else logs
    t = t or tactician(roles, logs)
    if warm:
        t.step(scene(start, [GEN] + BLOCK + WARM + FAR_FIGHT))
    seq = []
    for k in range(1, ticks + 1):
        t.step(scene(start + k, units_melee))
        seq.append({uid: dict(grp(t, uid) or {}) for uid in ("A1.9", "A1.6", "A1.3", "A1.7")})
    return t, logs, seq


print("--- 1. battle 4 scene: the elephant in melee with free E1.4, the idle block member A1.6 is its backup")
t, L, seq = battle([GEN] + BLOCK + BUMP + FAR_FIGHT, 12)
check("log 'EL5: A1.6 leaves the block as backup of A1.9 on E1.4 (92 m, at most 30 s)'",
      "EL5: A1.6 leaves the block as backup of A1.9 on E1.4 (92 m, at most 30 s)" in L, el(L))
check("EL3 takes it: 'EL3: A1.9 charges E1.4 with A1.6 (backup 92 m)'",
      "EL3: A1.9 charges E1.4 with A1.6 (backup 92 m)" in L, el(L))
g6 = seq[2]["A1.6"]
check("tick 3: A1.6 attacks E1.4 as 'EL3 backup A1.6' on the final groups, no attack_from (frontal)",
      g6.get("name") == "EL3 backup A1.6" and g6.get("target") == "E1.4" and not g6.get("attack_from"), g6)
check("ticks 2 to 12: the PKW1/PHX1 wall never takes A1.6 back ('back into the phalanx block')",
      all(s["A1.6"].get("name") == "EL3 backup A1.6" for s in seq[1:])
      and not any("A1.6 back into the" in x for x in L), [x for x in L if "A1.6" in x][-4:])
check("the elephant stays in melee with E1.4 (ticks 2 to 12), no 'EL3: A1.9 leaves' line",
      all(s["A1.9"].get("name") == "Elephant EL2 A1.9" and s["A1.9"].get("target") == "E1.4" for s in seq[1:])
      and not any(x.startswith("EL3: A1.9 leaves") for x in L), [s["A1.9"].get("name") for s in seq])
check("one EL5 assignment line in 12 ticks, A1.2 and A1.3 stay in the block",
      sum(1 for x in L if x.startswith("EL5: A1.6 leaves")) == 1
      and not str(seq[-1]["A1.3"].get("name") or "").startswith("EL3"), el(L, "EL5"))
OLD_KEEPS = E5.keeps
E5.keeps = lambda *a, **k: False
tk, Lk, seqk = battle([GEN] + BLOCK + BUMP + FAR_FIGHT, 3)
E5.keeps = OLD_KEEPS
check("control (keeps hook neutral): the wall takes A1.6 back, so the PKW1 hook is what keeps it",
      seqk[-1]["A1.6"].get("name") != "EL3 backup A1.6" and any("A1.6 back into the" in x for x in Lk),
      (seqk[-1]["A1.6"], [x for x in Lk if "A1.6" in x][-3:]))

print("--- 2. one EL5 backup for at most 30 s, then the elephant leaves after EL3's 10 s")
for k in range(13, 46):
    t.step(scene(100 + k, [GEN] + BLOCK + BUMP + FAR_FIGHT))
check("after 30 s: 'EL5: A1.6 back to its place (30 s on E1.4)' and EL3 'lost its backup A1.6 ... (EL5 30 s over)'",
      "EL5: A1.6 back to its place (30 s on E1.4)" in L
      and any(x.startswith("EL3: A1.9 lost its backup A1.6 on E1.4 (EL5 30 s over)") for x in L), el(L)[-6:])
check("then no second EL5 backup on E1.4, the elephant leaves after 10 s ('EL3: A1.9 leaves E1.4')",
      sum(1 for x in L if x.startswith("EL5: ") and "leaves the" in x) == 1
      and any(x.startswith("EL3: A1.9 leaves E1.4: no backup for 10 s") for x in L), el(L)[-4:])

E15 = unit("E1.5", "cit", 45, 20, 120)                    # fights the hoplite A1.6 (bound), 66 deg beside A1.3


def bump(ticks, logs=None):
    """Battle 4 pattern: A1.9 charges the bound E1.5 from 111 m, the next tick it meets the free E1.4 on the way."""
    logs = [] if logs is None else logs
    tt = tactician(ROLES, logs)
    tt.step(scene(100, [GEN] + BLOCK + WARM + FAR_FIGHT))
    tt.step(scene(101, [GEN] + BLOCK + [unit("A1.9", "ele", 60, 130, 21), E15] + FAR_FIGHT))
    for k in range(2, ticks + 2):
        tt.step(scene(100 + k, [GEN] + BLOCK + [unit("A1.9", "ele", 60, 105, 21), E15, E14] + FAR_FIGHT))
    return tt, logs


print("--- 2b. battle 4 pattern: charge on the bound E1.5, meets the free E1.4 on the way: A1.3 comes as backup")
t, L = bump(6)
check("'meets E1.4 on the way to E1.5', EL5 sends the idle hoplite A1.3 (108 m), the group stands at the end",
      "EL2: A1.9 meets E1.4 on the way to E1.5: fights it" in L
      and "EL5: A1.3 leaves the block as backup of A1.9 on E1.4 (108 m, at most 30 s)" in L
      and (grp(t, "A1.3") or {}).get("name") == "EL3 backup A1.3"
      and not any(x.startswith("EL3: A1.9 in melee with E1.4 without backup") for x in L), el(L))

print("--- 3. (a) a free target 40 m in front of the idle hoplite A1.3 counts as backed by the block")
FRONT = [unit("A1.9", "ele", 0, 25, 21), unit("E1.4", "cit", 0, 40, 120)]
t, L, seq = battle([GEN] + BLOCK + FRONT + FAR_FIGHT, 12)
check("log 'EL5: E1.4 counts as backed by A1.3 (40 m in front)' and EL3 'bound', no separate backup",
      "EL5: E1.4 counts as backed by A1.3 (40 m in front)" in L
      and "EL3: A1.9 charges E1.4: bound (fights A1.3), no separate backup" in L, el(L))
check("no block member leaves: no 'EL3 backup' group, no 'EL5: ... leaves' line",
      not any(str(g.get("name") or "").startswith("EL3 backup") for g in t.last_groups)
      and not any("leaves the" in x for x in el(L, "EL5")), el(L, "EL5"))
check("the elephant stays 12 ticks in E1.4 (no lost-backup exit while it is backed)",
      all(s["A1.9"].get("target") == "E1.4" for s in seq) and not any(x.startswith("EL3: A1.9 leaves") for x in L),
      [s["A1.9"].get("name") for s in seq])
BLOCK_S = [dict(u, bearing=180.0) for u in BLOCK]          # the block faces south: E1.4 stands behind it
t, L, seq = battle([GEN] + BLOCK_S + FRONT + FAR_FIGHT, 3)
check("the same E1.4 behind the block (facing 180): not backed, a block member is sent instead (b)",
      not any("counts as backed" in x for x in L) and any(x.startswith("EL5: A1.3 leaves the block") for x in L),
      el(L, "EL5"))

print("--- 4. who is no EL5 backup")
BUSY6 = [BLOCK[0], BLOCK[1], unit("A1.6", "hop", 40, 0, 140), unit("E1.5", "cit", 40, 45, 120)]   # E1.5 in front
t, L, seq = battle([GEN] + BUSY6 + BUMP + FAR_FIGHT, 3)
check("A1.6 with another enemy 45 m in its front cone is not idle: the next holder A1.3 (108 m) is sent",
      any(x.startswith("EL5: A1.3 leaves the block as backup of A1.9 on E1.4 (108 m") for x in L)
      and not any(x.startswith("EL5: A1.6") for x in L), el(L, "EL5"))
FARB = [unit("A1.9", "ele", 60, 145, 21), unit("E1.4", "cit", 60, 160, 120)]   # A1.6 152 m from E1.4
t, L, seq = battle([GEN] + BLOCK + FARB + FAR_FIGHT, 12)
check("block beyond 120 m: no EL5 backup, EL3 as before ('EL3: A1.9 waits: no backup for E1.4')",
      not el(L, "EL5") and any(x.startswith("EL3: A1.9 waits: no backup for E1.4") for x in L)
      and not any(str(g.get("name") or "").startswith("EL3 backup") for g in t.last_groups), el(L)[-4:])
tc = tactician(ROLES, [])
stc = scene(300, [GEN] + BLOCK + [unit("A1.9", "ele", 60, 75, 21), unit("E1.4", "eq", 60, 90, 60)])
own, foes = tc.own(stc), tc.foes(stc)
check("a rider target gets no EL5 backup and no front backing (find, front: neutral)",
      E5.find(tc, stc, stc["by_id"]["A1.9"], stc["by_id"]["E1.4"], own, foes, set(), 15.0) == (None, None)
      and E5.front(tc, stc, stc["by_id"]["A1.9"], stc["by_id"]["E1.4"], own, foes, 15.0) == [])
stg = scene(301, [unit("A1.1", "gen", 60, 40, 35), unit("A1.9", "ele", 60, 75, 21), E14])
check("the general is never the EL5 backup",
      E5.find(tc, stg, stg["by_id"]["A1.9"], stg["by_id"]["E1.4"], tc.own(stg), tc.foes(stg), set(), 15.0)
      == (None, None))

print("--- 5. a foot unit under a Claude hold directive is freed only for an elephant in melee")
A17 = unit("A1.7", "sword", 60, 20, 100)                   # line2 swordsmen 70 m from E1.4, Claude: hold
L = []
t = tactician(ROLES, L)
t.step(scene(100, [GEN] + WARM + [A17] + FAR_FIGHT))
t.directives["A1.7"] = ({"action": "hold"}, 10 ** 6, 100)
_t, L, seq = battle([GEN, A17] + BUMP + FAR_FIGHT, 4, logs=L, t=t, warm=False)
check("log 'EL5: Claude's hold for A1.7 ends: backup of A1.9 on E1.4 (70 m)', the directive is gone",
      "EL5: Claude's hold for A1.7 ends: backup of A1.9 on E1.4 (70 m)" in L and "A1.7" not in t.directives,
      el(L, "EL5"))
check("from the next tick A1.7 attacks E1.4 as 'EL3 backup A1.7' (one group per unit)",
      seq[-1]["A1.7"].get("name") == "EL3 backup A1.7" and seq[-1]["A1.7"].get("target") == "E1.4"
      and sum(1 for g in t.last_groups if "A1.7" in g["units"]) == 1, [s["A1.7"].get("name") for s in seq])
L = []
t = tactician(ROLES, L)
t.directives["A1.7"] = ({"action": "hold"}, 10 ** 6, 100)
stw = scene(110, [GEN, A17, unit("A1.9", "ele", 60, -20, 21), E14] + FAR_FIGHT)
check("an elephant not in melee (gate) never ends a Claude hold",
      E5.find(t, stw, stw["by_id"]["A1.9"], stw["by_id"]["E1.4"], t.own(stw), t.foes(stw), {"A1.7"}, 15.0)
      == (None, None) and "A1.7" in t.directives)

print("--- 6. switch off and errors")
E5.EL5_ON = False
t, L = bump(14)
E5.EL5_ON = True
check("switch off, battle 4 pattern: no EL5 line, no tac._el5, EL3 as in the game (without backup, leaves after 10 s)",
      not el(L, "EL5") and "_el5" not in t.__dict__
      and any(x.startswith("EL3: A1.9 in melee with E1.4 without backup") for x in L)
      and any(x.startswith("EL3: A1.9 leaves E1.4: no backup for 10 s") for x in L), el(L)[-4:])


def dump(neutral):
    """Groups and log lines of 14 ticks of the battle 4 scene, EL5 off (neutral False) or every EL5 entry neutral."""
    saved = (E5.find, E5.front, E5.lost, E5.keeps)
    if neutral:
        E5.find, E5.front = (lambda *a, **k: (None, None)), (lambda *a, **k: [])
        E5.lost, E5.keeps = (lambda *a, **k: None), (lambda *a, **k: False)
    else:
        E5.EL5_ON = False
    logs, out = [], []
    for units in (BUMP, None):            # the gate path in melee, then the battle 4 bump path
        tt = tactician(ROLES, logs)
        if units is None:
            tt, _l = bump(14, logs)
            out.append(json.dumps(tt.last_groups, sort_keys=True, default=str))
            continue
        tt.step(scene(100, [GEN] + BLOCK + WARM + FAR_FIGHT))
        for k in range(1, 15):
            tt.step(scene(100 + k, [GEN] + BLOCK + units + FAR_FIGHT))
            out.append(json.dumps(tt.last_groups, sort_keys=True, default=str))
    E5.find, E5.front, E5.lost, E5.keeps = saved
    E5.EL5_ON = True
    return out, logs


off, neu = dump(False), dump(True)
check("switch off: groups and log lines byte identical to every EL5 hook neutral (EL3 without EL5)",
      off == neu and len(off[0]) == 15 and any("without backup" in x for x in off[1]), (len(off[0]), len(neu[0])))
tb = tactician(ROLES, [])
logs_b = []
tb.log = logs_b.append
bad = {"id": "A1.9", "type": "x", "x": 0.0, "z": 0.0}
check("a broken record never raises: neutral result and one 'EL5 error' line",
      E5.find(tb, {"tick": 1, "by_id": {}}, bad, {"id": "E1.4"}, [], [], set(), 15.0) == (None, None)
      and E5.front(tb, {"tick": 1}, bad, {"id": "E1.4"}, [bad], [], 15.0) == []
      and sum(1 for x in logs_b if x.startswith("EL5 error")) == 1, logs_b)
SW = unit("A1.7", "sword", 30, 60, 100)                   # a free line 2 swordsman 30 m from E1.4
t, L, seq = battle([GEN] + BLOCK + FRONT[:1] + [unit("E1.4", "cit", 0, 40, 120), SW] + FAR_FIGHT, 3)
check("EL3 first: a free swordsman in reach is the backup, (a) does not count E1.4 as backed by the block",
      any(x.startswith("EL3: A1.9 charges E1.4 with A1.7") for x in L) and not any("counts as backed" in x for x in L)
      and (grp(t, "A1.7") or {}).get("name") == E3.NAME % "A1.7", el(L))

print("EL5: %d checks, %d failed" % (COUNT[0], len(fails)))
raise SystemExit(len(fails))
