"""test_twai_rm1.py - RM1: the ram crew keeps its ram and its gate (twai_ramkeep.py, switch twai_siege.RAMKEEP_ON).
Scene of session 20261116_175936 (Brundisium greek_port_a, siege attack): ram crew A1.6, ram = vehicle 4 at (-110, 112),
West gate = building 65 at (-104, 108), gate health 0.71. The gate counts open (taken from inside) but is not broken,
the crew is pulled into a melee, the stall at the gate, the game AI takes the crew off its ram, other units go for the
ram. Switch off: the old behaviour; switch on: RM1. Needs the maps (TWAI_GAME with twai_karten) and twai_units.json.
Start: python twai_dev\\tests\\test_twai_rm1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_paths as P
import twai_ramkeep as RK
import twai_siege as SG
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json"))
              if os.path.exists(p)), None)
if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  no twai_karten in %s or no twai_units.json" % KARTEN)
    raise SystemExit(1)
import twai_stadt as S  # noqa: E402

DB = T.UnitDB(UNITS)
bru = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
SPEAR, GROUND = "Rom_Hastati", 2.4
K, VEH = 65, {4: {"x": -110.0, "z": 112.0}}
AT_GATE, AT_RAM = (-121.0, 124.0), (-112.0, 128.0)      # crew 24 m from the gate (16 m from the ram); 16 m from the ram


def un(uid, x, z, men=144, width=30.0, kind="inf", typ=SPEAR):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": width, "idle": False, "alt": GROUND, "bearing": 0.0,
            "general": uid == "A1.1"}


def army(crew=AT_GATE, cw=9.0, foe=None, routing=False):
    us = [un("A1.1", -423, 338, 48, 21.0, "cav", "Rom_General"), un("A1.6", crew[0], crew[1], 144, cw),
          un("A1.5", -330, 125), un("A1.8", -340, 180), un("E1.1", 136, 37, 60, 21.0, "cav", "Rom_General")]
    us[1]["routing"] = routing
    if foe:
        us.append(un("E1.3", foe[0], foe[1], 120))
    return us


def mk(units, tick, h=0.71, owner=1.0):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units],
          "vehicles": {i: dict(v) for i, v in VEH.items()},
          "buildings": {K: {"health": h, "owner": owner}}, "caps": {"zone", "skirmish", "planner", "teleport"}}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def fresh(on, job):
    """A SiegeAttack in the breach with A1.6 as the known crew of the ram (vehicle 4) and the given gate job."""
    SG.RAMKEEP_ON = on
    log = []
    ta = T.Tactician(DB, log=log.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    ta.city, ta.city_ok, ta.place_fn = bru, True, bru.place_of
    ta.step(mk(army((-323.0, 125.0)), 1))
    sa = ta.siege_attack
    sa.step(mk(army((-323.0, 125.0)), 2), [], set())     # owner0 of the gate = 1 (the defender)
    sa.phase, sa.phase_t = "breach", 2
    sa.veh_crew, sa.veh_kind, sa.kinds = {4: "A1.6"}, {4: "ram"}, {"A1.6": "ram"}
    ta.hands_off.clear()
    j = {"what": "gate", "k": K, "pos": (-104.0, 108.0), "since": 3, "start_d": 219.0}
    j.update(job)
    sa.jobs = {"A1.6": j}
    if "hands" in job:
        sa.hands_off("A1.6", True)
        sa.hands_tried.add("A1.6")
    return ta, sa, log


def run(sa, units, t, **kw):
    st = mk(units, t, **kw)
    gr = sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())
    return next((g for g in gr if "A1.6" in g["units"]), None)


def taken(sa, t):
    sa.gate_state["West gate"].update(taken=True, since=t, away=None, front=None, hold=None)


def rm1(log):
    return [s for s in log if "RM1:" in s]


print("--- 1. the gate counts open (taken from inside) at health 0.71: the never commanded crew keeps its ram")
ta, sa, log = fresh(False, {"hands": 3, "hands_moved": True})
taken(sa, 10)
run(sa, army(), 10)
check("switch off: the job ends, the crew goes in (old: 'is done at West gate (open)', hands_off cleared), no RM1 line",
      "A1.6" not in sa.jobs and "A1.6" not in ta.hands_off and any("is done at West gate" in s for s in log)
      and not rm1(log), [s for s in log if "A1.6" in s][-2:] + rm1(log))
ta, sa, log = fresh(True, {"hands": 3, "hands_moved": True})
taken(sa, 10)
g = run(sa, army(), 10)
check("switch on: the job stays, the crew stays with the game AI (hands_off, task keep, no order)",
      "A1.6" in sa.jobs and sa.jobs["A1.6"].get("hands") is not None and "A1.6" in ta.hands_off
      and g is not None and g["task"] == "keep", (g, sa.jobs.get("A1.6")))
check("log: RM1 'counts open ... but is not broken'", any("counts open" in s and "not broken" in s for s in rm1(log)),
      rm1(log))
for t in range(11, 11 + SG.ATT_GATE_STUCK_S + 5):
    run(sa, army() + [un("A1.3", -85, 95)], t)     # A1.3 holds the gate from inside, A1.6 stays 23 m in front of it
check("the kept crew 23 m in front of the gate is no unit 'waiting in front of it': the gate stays taken %d s"
      % (SG.ATT_GATE_STUCK_S + 5), sa.gate_state["West gate"]["taken"] and not any("waits in front" in s for s in log),
      [s for s in log if "not open" in s])
run(sa, army(), t + 1, owner=0.0)
check("the attacker owns the gate (owner 1 -> 0): stably open, the job ends", "A1.6" not in sa.jobs,
      [s for s in log if "A1.6" in s][-2:])
ta, sa, log = fresh(True, {"hands": 3, "hands_moved": True})
run(sa, army(), 10, h=0.0)
check("the gate is broken (health 0.0): the job ends", "A1.6" not in sa.jobs)
ta, sa, log = fresh(True, {"hands": 3, "hands_moved": True})
taken(sa, 10 - RK.RM_OPEN_S)
run(sa, army(), 10)
check("the gate counted open %d s: the job ends" % RK.RM_OPEN_S, "A1.6" not in sa.jobs)

print("--- 2. the crew TWAI commands is pulled into a melee, then takes its ram again")
FIGHT = (-83.0, 170.0)          # A1.6 against E1.3, 60 m from the ram (session 18:09:44)
ta, sa, log = fresh(False, {"direct": 20, "claimed": True})
for t in range(21, 45):
    run(sa, army(FIGHT, 25.0, foe=(-80.0, 172.0)), t)
check("switch off: the crew off its ram is dropped ('lost its ram', no siege equipment)", "A1.6" not in sa.jobs
      and "A1.6" in sa.no_equip, [s for s in log if "A1.6" in s][-2:])
ta, sa, log = fresh(True, {"direct": 20, "claimed": True})
for t in range(21, 51):
    g = run(sa, army(FIGHT, 25.0, foe=(-80.0, 172.0)), t)
j = sa.jobs.get("A1.6") or {}
check("switch on: 30 s in melee off its ram: the job stays, no claim while it fights",
      "A1.6" in sa.jobs and not j.get("claim") and "A1.6" not in sa.no_equip, j)
check("log: RM1 'fights off its ram'", any("fights off its ram" in s for s in rm1(log)), rm1(log))
t_free = None
for t in range(51, 51 + RK.RM_FREE_S + 2):
    g = run(sa, army(FIGHT, 25.0), t)       # E1.3 is gone: the melee is over
    if t_free is None and (sa.jobs.get("A1.6") or {}).get("claim"):
        t_free = t
check("RM_FREE_S (%d s) after the melee: occupy vehicle 4 (claim, task occupy) (at tick %s)" % (RK.RM_FREE_S, t_free),
      t_free is not None and t_free - 51 <= RK.RM_FREE_S and g is not None and g["task"] == "occupy"
      and g.get("vehicle") == 4, g)
for t in range(t_free + 1, t_free + SG.ATT_CLAIM_HOLD_S + 2):
    g = run(sa, army(AT_RAM, 9.0), t)       # back at the ram, narrow
check("then the ram order on the same gate (direct, assault on building 65)", g is not None and g["task"] == "assault"
      and g.get("building") == K and sa.jobs["A1.6"].get("direct") is not None, g)

print("--- 3. stall at the gate, the game AI takes the crew off its ram, TWAI takes it back")
ta, sa, log = fresh(True, {"direct": 20, "claimed": True, "gate_t": 21, "gate_h": 0.71})
for t in range(22, 22 + SG.ATT_RAM_GATE_S + 1):
    g = run(sa, army(), t)
check("first stall (30 s, health 0.71): handed to the game AI (old rule, task release)",
      g is not None and g["task"] == "release" and sa.jobs["A1.6"].get("game"), g)
ta2, sa2, log2 = fresh(True, {"direct": 20, "claimed": True, "gate_t": 21, "gate_h": 0.71})
for t2 in range(22, 22 + SG.ATT_RAM_GATE_S + 5):
    g2 = run(sa2, army(), t2, owner=-1.0)    # session 18:10:02: owner 1 -> -1, the own men are taking the gate
check("the gate is being taken (owner -1): no stall, no hand-over, the crew waits at its ram (RM1 'waits with its ram')",
      not sa2.jobs["A1.6"].get("game") and (g2 is None or g2["task"] != "release")
      and any("waits with its ram" in s for s in rm1(log2)), (g2, rm1(log2)))
t0 = t + 1
for t in range(t0, t0 + 3):
    run(sa, army((-114.0, 136.0), 25.0), t)  # the game AI took it off the ram (session 18:10:59, width 25)
j = sa.jobs.get("A1.6") or {}
check("the game AI took it off its ram: TWAI takes it back (claim on vehicle 4, no hands_off, no game)",
      j.get("claim", (None,))[0] == 4 and not j.get("game") and "A1.6" not in ta.hands_off, j)
check("log: RM1 'the game AI took it off its ram ... takes its ram (vehicle 4) again'",
      any("the game AI took it off its ram" in s and "takes its ram (vehicle 4) again" in s for s in rm1(log)),
      rm1(log))
for t in range(t0 + 3, t0 + RK.RM_RETRY_S - 2):
    run(sa, army((-57.0, 215.0), 25.0), t)   # it does not come: no new take-back before RM_RETRY_S
n = sum(1 for s in rm1(log) if "takes its ram" in s)
check("no order spam: one take-back in %d s (%d)" % (RK.RM_RETRY_S - 2, n), n == 1, rm1(log))
t1 = t0 + RK.RM_RETRY_S
for t in range(t1, t1 + SG.ATT_CLAIM_MAX_S + 1):
    g = run(sa, army(AT_GATE, 9.0), t)       # back at the ram at the gate
j = sa.jobs["A1.6"]
for t in range(t + 1, t + SG.ATT_RAM_GATE_S + 3):
    g = run(sa, army(AT_GATE, 9.0), t)
j = sa.jobs["A1.6"]
check("second stall after the take-back: no second hand-over (no game, task assault)",
      not j.get("game") and g is not None and g["task"] == "assault", (g, j))
check("... the ram order is sent once more (tac.kick) and logged", "A1.6" in ta.kick
      and any("no second hand-over" in s for s in rm1(log)), rm1(log))

print("--- 4. no other unit takes over the ram of a living crew")
ta, sa, log = fresh(False, {"direct": 20, "claimed": True})
for t in range(21, 21 + SG.ATT_VEH_FREE_S + 3):
    run(sa, army((-140.0, 160.0), 25.0, foe=(-142.0, 162.0)), t)
check("switch off: A1.5 or A1.8 goes to take over vehicle 4 (old re-crew)",
      any(r["i"] == 4 for r in sa.reocc.values()), sa.reocc)
ta, sa, log = fresh(True, {"direct": 20, "claimed": True})
for t in range(21, 21 + SG.ATT_VEH_FREE_S + 3):
    run(sa, army((-140.0, 160.0), 25.0, foe=(-142.0, 162.0)), t)
check("switch on: nobody is sent to vehicle 4 while A1.6 lives and fights", not sa.reocc
      and any("keeps its crew A1.6" in s for s in rm1(log)), (sa.reocc, rm1(log)))
for t in range(t + 1, t + 4):
    run(sa, army((-140.0, 160.0), 25.0, foe=(-142.0, 162.0), routing=True), t)
check("the crew routs: the old re-crew goes on (a unit goes to vehicle 4)", any(r["i"] == 4 for r in sa.reocc.values()),
      sa.reocc)

print("--- 5. the never commanded crew off its ram")
ta, sa, log = fresh(True, {"hands": 3, "hands_moved": False})
for t in range(4, 10):
    run(sa, army(FIGHT, 25.0), t)            # off its ram before it reached the gate: the game AI keeps it (G13r2)
ok = "A1.6" in ta.hands_off and not sa.jobs["A1.6"].get("claim")
run(sa, army(), 10)                          # at the gate with its ram
for t in range(11, 11 + RK.RM_HANDS_GRACE_S + 5):
    run(sa, army(FIGHT, 25.0, foe=(-80.0, 172.0)), t)
check("before the gate, and later in melee off its ram: it stays with the game AI (hands_off, no claim)",
      ok and "A1.6" in ta.hands_off and not sa.jobs["A1.6"].get("claim"), sa.jobs["A1.6"])
for t in range(t + 1, t + RK.RM_HANDS_GRACE_S + 2):
    run(sa, army(FIGHT, 25.0), t)
j = sa.jobs["A1.6"]
check("off its ram and out of melee %d s: TWAI takes it (claim, hands_off cleared)" % RK.RM_HANDS_GRACE_S,
      j.get("claim", (None,))[0] == 4 and j.get("hands") is None and "A1.6" not in ta.hands_off, j)
check("every RM1 line starts with 'Siege attack: RM1:'", all(s.startswith("Siege attack: RM1:") for s in rm1(log)),
      rm1(log))
SG.RAMKEEP_ON = False

if fails:
    print("RESULT rm1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT rm1: OK (0 errors)")
