"""test_twai_el4.py - EL4: elephants chain from melee to melee (twai_elchain.py, hooks in twai_elshock.py and
twai_noretreat.py). Synthetic situations (positions in metres, types from twai_units.json), through Tactician.step as
test_twai_el3.py; the NR1 gate is called directly (it runs in Commander.tick, not in Tactician.step).
Start: python twai_dev\\tests\\test_twai_el4.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_elchain as E4
import twai_noretreat as NR
import twai_tactics as T
import twai_giveup as GU
GU.GIVEUP_ON = False   # as test_twai_el2: no GU1 profiles in these small scenes

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
COUNT = [0]

ELE = "MERC_Syri_Mercenary_Elephants_Start"
TYP = {"gen": ("Rom_General", "cav"), "cit": ("GAR_Gre_Armed_Citizens", "inf"), "eq": ("Rom_Equites", "cav"),
       "ele": (ELE, "ranged"), "pike": ("Gre_Bronze_Shield_Pike", "inf")}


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


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)      # we look towards +z
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = {"withdraw", "rout"}, True
    return t


def tgt(t, uid="A1.9"):
    g = next((g for g in t.last_groups if uid in g["units"]), None)
    return g.get("target") if g else None


def el4(L):
    return [l for l in L if l.startswith("EL4")]


ROLES = {"A1.1": "general", "A1.7": "line2", "A1.6": "line2", "A1.5": "hammer_left", "A1.8": "line1",
         "A1.9": "hammer_right", "A1.3": "line1"}   # A1.7 line 2: a free line 1 unit is no EL3 backup (fix 23.11.)
GEN = unit("A1.1", "gen", 0, -250, 35)
FAR_FIGHT = [unit("A1.8", "cit", -300, 40, 90), unit("E1.9", "cit", -300, 60, 150)]   # fight_on, out of reach
ELEP = unit("A1.9", "ele", 0, 160, 13)
E13 = unit("E1.3", "cit", 0, 177, 150)                  # T: in contact with the elephant (17 m)
E14 = unit("E1.4", "cit", 80, 190, 120)                 # next target, 85 m from the elephant
A16_ON_E14 = unit("A1.6", "cit", 80, 175, 80)           # binds E1.4 (15 m)
A17_FAR = unit("A1.7", "cit", 0, 120, 90)               # backup on its way (57 m from E1.3)
A17_IN = unit("A1.7", "cit", 5, 170, 90)                # backup in contact with E1.3


def chain(own_by_tick, foe, t0, n, t=None, L=None):
    L = [] if L is None else L
    t = t or tactician(L)
    seq = []
    for k in range(n):
        t.step(scene(t0 + k, [GEN, ELEP] + own_by_tick(k) + foe + FAR_FIGHT))
        seq.append(tgt(t))
    return t, L, seq


print("--- 1. T free at the hit: stays until the backup is in contact 2 s, then the next bound target")
t, L, seq = chain(lambda k: [A17_FAR if k < 2 else A17_IN, A16_ON_E14], [E13, E14], 200, 5)
check("backup not yet in contact: it stays on E1.3 (ticks 200, 201)", seq[:2] == ["E1.3", "E1.3"], seq)
check("backup in contact 1 s: still on E1.3 (ticks 202, 203)", seq[2:4] == ["E1.3", "E1.3"], seq)
check("backup in contact 2 s: on to E1.4, bound by A1.6 (tick 204)", seq[4] == "E1.4", seq)
check("log 'EL4: A1.9 leaves E1.3 (backup A1.7 in contact 2 s) -> E1.4'",
      any(l.startswith("EL4: A1.9 leaves E1.3 (backup A1.7 in contact 2 s) -> E1.4") for l in L), el4(L))
check("EL3 takes the bound new target without a separate backup (A1.6 already fights it, fix 23.11.)",
      any(l.startswith("EL3: A1.9 charges E1.4: bound (fights A1.6), no separate backup") for l in L),
      [l for l in L if l.startswith("EL3")])
t.step(scene(205, [GEN, ELEP, A17_IN, A16_ON_E14, E13, E14] + FAR_FIGHT))
check("next tick, still touching E1.3: no bump back to it", tgt(t) == "E1.4"
      and not any(l.startswith("EL2: A1.9 meets E1.3") for l in L), (tgt(t), [l for l in L if "meets" in l]))
check("NR1 skips the switching elephant (nr_free) for EL4_FREE_S", "A1.9" in E4.nr_free(t, 205)
      and "A1.9" not in E4.nr_free(t, 205 + E4.EL4_FREE_S + 1), E4._mem(t)["free"])


class Ex:
    def __init__(self):
        self.status = {}


print("--- 2. NR1 gate: the attack on the next target passes in the free window, else it stays in melee")
nr_st = [GEN, unit("A1.9", "ele", 0, 172, 13), E13, unit("E1.7", "eq", 8, 176, 60), E14] + FAR_FIGHT
#   E1.7 (riders, speed_run 7) in contact too: the elephant (5.6) is not 1.4 x faster, NR1 would hold it
o = {"A1.9": ("attack", "E1.4", "melee")}
out = NR.gate(t, Ex(), scene(206, nr_st), dict(o))
check("in the free window the order 'attack E1.4' passes NR1", out.get("A1.9") == o["A1.9"], out.get("A1.9"))
out = NR.gate(t, Ex(), scene(206 + E4.EL4_FREE_S + 5, nr_st), dict(o))
check("after the window NR1 turns it into an attack on E1.3 (old rule)", (out.get("A1.9") or ("",))[:2]
      == ("attack", "E1.3"), out.get("A1.9"))

print("--- 3. T bound at the hit: stays 10 s (the 2 s backup rule does not apply), then on")
t, L, seq = chain(lambda k: [A17_IN, A16_ON_E14], [E13, E14], 300, 11)
check("bound E1.3: 10 s on it although A1.7 is in contact all along (ticks 300-309)",
      all(s == "E1.3" for s in seq[:10]), seq)
check("after 10 s on to E1.4 (tick 310)", seq[10] == "E1.4", seq)
check("log 'EL4: A1.9 in bound E1.3 10 s -> E1.4'",
      any(l.startswith("EL4: A1.9 in bound E1.3 10 s -> E1.4") for l in L), el4(L))

print("--- 4. no next target: it stays in T (cavalry, free foot nobody engages, pikes from the front)")
A16_FAR = unit("A1.6", "cit", 80, 140, 80)              # 50 m from E1.4: not soon
E15 = unit("E1.5", "eq", -80, 190, 60)                  # cavalry, bound by A1.5
A15_ON_E15 = unit("A1.5", "cit", -80, 175, 80)
t, L, seq = chain(lambda k: [A17_IN, A16_FAR, A15_ON_E15], [E13, E14, E15], 300, 13)
check("free E1.4 (A1.6 50 m off) and bound cavalry E1.5 are no next target: stays on E1.3 (ticks 300-312)",
      all(s == "E1.3" for s in seq), seq)
check("log 'EL4: A1.9 may leave E1.3: no next target ... stays'",
      any(l.startswith("EL4: A1.9 may leave E1.3: no next target") for l in L), el4(L))
A16_STILL = unit("A1.6", "cit", 80, 154, 80)            # 36 m from E1.4, standing still: not approaching
t, L, seq = chain(lambda k: [A17_IN, A16_STILL], [E13, E14], 300, 13)
check("an own unit 36 m from E1.4 that stands still is not 'soon': stays on E1.3", all(s == "E1.3" for s in seq), seq)
import twai_elescort as E3
PIKE = unit("E1.4", "pike", 20, 200, 120)               # the elephant stands in its front (27 deg)
PIKE_SIDE = unit("E1.4", "pike", 100, 170, 120)         # the elephant stands at its side (84 deg)
for pk, bind, want, what in ((PIKE, unit("A1.6", "cit", 20, 215, 80), None, "in their front are no next target"),
                             (PIKE_SIDE, unit("A1.6", "cit", 100, 185, 80), "E1.4", "seen from the side are taken")):
    us = [GEN, ELEP, A17_IN, bind, E13, pk] + FAR_FIGHT
    t = tactician([])
    t.step(scene(300, us))
    E3.EL3_ON = False                                   # the rule alone (PK1 may take the units EL3 would need)
    n, why = E4.choose(t, scene(300, us), ELEP, E13, [E13, pk, FAR_FIGHT[1]], [GEN, ELEP, A17_IN, bind, FAR_FIGHT[0]],
                       25.0 * 1.4, set(), t.eleph._r("A1.9", 300))
    E3.EL3_ON = True
    check("bound pikes with the elephant %s (FL1c / EL2 allowed)" % what, (n or {}).get("id") == want, (n, why))

print("--- 5. 'soon': an own unit within 40 m approaching makes a free enemy the next target")
t, L, seq = chain(lambda k: [A17_IN, unit("A1.6", "cit", 80, 134 + 2 * k, 80)], [E13, E14], 300, 11)
check("A1.6 closing on E1.4 (36 m at tick 310): on to E1.4", seq[10] == "E1.4", seq)
check("log names the reason 'A1.6 about to fight it'",
      any(l.startswith("EL4: A1.9 in bound E1.3 10 s -> E1.4 (A1.6 about to fight it") for l in L), el4(L))

print("--- 6. 'and back again': a target hit in the last 20 s comes after the others, later it is first again")
E16 = unit("E1.6", "cit", -100, 200, 120)               # 108 m, bound by A1.5
A15_ON_E16 = unit("A1.5", "cit", -100, 185, 80)
L = []
t0 = tactician(L)
E4._mem(t0)["hits"]["A1.9"] = {"E1.4": 295}            # hit E1.4 at 295: at 310 it was 15 s ago
t, L, seq = chain(lambda k: [A17_IN, A16_ON_E14, A15_ON_E16], [E13, E14, E16], 300, 11, t=t0, L=L)
check("E1.4 (nearer, hit 15 s ago) comes after E1.6: on to E1.6", seq[10] == "E1.6", (seq, el4(L)))
L = []
t0 = tactician(L)
E4._mem(t0)["hits"]["A1.9"] = {"E1.4": 280}            # 30 s ago: back again to the nearest
t, L, seq = chain(lambda k: [A17_IN, A16_ON_E14, A15_ON_E16], [E13, E14, E16], 300, 11, t=t0, L=L)
check("E1.4 hit 30 s ago: the nearest again (back to E1.4)", seq[10] == "E1.4", (seq, el4(L)))

print("--- 6b. fix 23.11. (game 20261123_014110 battle 3): the next target is held by a block member")
A13_ON_E14 = unit("A1.3", "pike", 80, 175, 90)          # pike, PKW1 block member, binds E1.4
t, L, seq = chain(lambda k: [A17_IN, A13_ON_E14], [E13, E14], 300, 13)
check("bound E1.3 10 s, then on to E1.4 held by block member A1.3, without a separate backup",
      all(s == "E1.3" for s in seq[:10]) and seq[10:] == ["E1.4"] * 3
      and any(l.startswith("EL3: A1.9 charges E1.4: bound (fights A1.3), no separate backup") for l in L),
      (seq, [l for l in L if l.startswith(("EL3", "EL4"))]))
check("the block member gets no 'EL3 backup' group (it stays in the block)",
      "A1.3" in __import__("twai_flankrule").block(t, scene(312, [])) and not any(
          g["name"].startswith("EL3 backup") for g in t.last_groups), [g["name"] for g in t.last_groups])

print("--- 7. switch off: EL2 as before (stays until it routs), NR1 unchanged")
E4.EL4_ON = False
t, L, seq = chain(lambda k: [A17_FAR if k < 2 else A17_IN, A16_ON_E14], [E13, E14], 200, 12)
check("switch off: on E1.3 all 12 ticks, no EL4 line, no EL4 state",
      all(s == "E1.3" for s in seq) and not el4(L) and not hasattr(t, "_el4"), (seq, el4(L)))
check("switch off: nr_free is empty", E4.nr_free(t, 205) == set(), E4.nr_free(t, 205))
E4.EL4_ON = True

print("\nEL4: %d checks, %d failed" % (COUNT[0], len(fails)))
raise SystemExit(len(fails))
