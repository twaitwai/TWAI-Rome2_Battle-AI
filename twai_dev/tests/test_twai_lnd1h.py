"""test_twai_lnd1h.py - LND1 fix 08.12. (6) attack (twai_landatt, switch twai_landing.LND1_ATT_ON): own transport ships of
the attacker. Owner rules 08.12.: few land troops -> the ships land at once near the army; walled city with enough land
troops -> the ships wait out of tower range until the walls fall, then land in the harbour; only ships -> harbour landing
at once; every free harbour place takes one ship (several at once); the others wait in a double column and move up.
Scenes: village roman_minor_port_b as attacker (full Tactician.step), a walled city stub (the siege attack hook calls
LND.attack / LND.attack_lines). Start: python twai_dev\\tests\\test_twai_lnd1h.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import math
import os
import sys
import types

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_landatt as LA  # noqa: E402
import twai_landing as LND  # noqa: E402
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
LND.LND1_PROBE_SKIP_ON = False   # fix 09.12. (15): these checks pin the probe path; way C at once: test_twai_lnd1n.py
LND.LND1_HARB_NOWAIT_ON = False   # fix 11.12.: these checks pin the old walled "wait for the wall fall" mode; the new one: test_twai_lnd1q.py
LND.LND1_NOW_ON = False   # fix 11.12.: (the village checks pin the old few / none rule)
LND.LND1_GATHER_ON = False   # fix 11.12.: (the old join to the army point)
import twai_siege as SG  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def vun(uid, typ, x, z, kind):
    u = PF.un(uid, typ, x, z, kind=kind)
    u["general"] = False
    return u


def every(out, word, who="o=A1.20,"):
    return [(k, x) for k in sorted(out) for x in out[k] if word in x and x.startswith(who)]


def releases(out):
    return [x for k in out for x in out[k] if ",release" in x]


# ---- village scene (field path, full Tactician.step)
MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_port_b") and x[1] == "minor_b"][0]
VM = V.load(PF.KARTEN, *MAP)
PZ = tuple(VM.plaza)


def vrun(ticks, n_own, n_his, on=True, teleport_at=None):
    LND.LND1_ATT_ON = on
    own = [vun("A1.%d" % (2 + i), "Rom_Hastati", PZ[0] - 40 + 20 * i, PZ[1] - 250, "inf") for i in range(n_own)]
    sh = {"A1.20": vun("A1.20", "3c_Aux_Archers", 486.0, 251.0, "ship")}
    his = [vun("E1.%d" % (i + 2), "Rom_Hastati", PZ[0] - 60 + 25 * i, PZ[1] + 10.0, "inf") for i in range(n_his)]
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = (PZ[0], PZ[1] - 250), PZ
    t.plan = {"intent": "Default plan: attack.", "posture": "attack"}
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    V.state(t)["model"] = VM
    t.roles = {u["id"]: "line1" for u in own}
    out = {}
    try:
        for k in range(1, ticks + 1):
            j = t.ship_hand.get("A1.20")
            if teleport_at is not None and k == teleport_at and j and j.get("off"):
                sh["A1.20"]["x"], sh["A1.20"]["z"] = j["off"]
            st = PF.mkst(own + list(sh.values()) + his, k)
            _plan, abil = t.step(st, {})
            out[k] = list(abil or [])
    finally:
        LND.LND1_ATT_ON = True
    return t, lg, out


# 1. few land troops in a village: the ship lands at once near the army (LND1 pick, the Z13z11b chain, the probe)
t1, lg1, o1 = vrun(8, 1, 6, teleport_at=4)
j1 = t1.ship_hand.get("A1.20") or {}
check("few: mode few logged", any(x.startswith("LND1a: mode few") for x in lg1), [x for x in lg1 if "LND1a" in x][:3])
check("few: the ship got a landing job at once (LND1a few, beach near the army)", j1.get("lnd1a") == "few",
      j1)
check("few: tick 1 sail move to its water point", any(k == 1 for k, _x in every(o1, ",move,")), every(o1, ",move,")[:2])
check("few: at the water point the landing probe goes out (o=ID,land)", len(every(o1, ",land,")) == 1,
      every(o1, ",land,"))
check("few: never a release line", not releases(o1), releases(o1))

# 2. switch off: the attacker's ship gets no order, no LND1a state or log (as before)
t2, lg2, o2 = vrun(8, 1, 6, on=False)
check("switch off: no ship line, no LND1a log, no state",
      not every(o2, "") and not any("LND1a" in x for x in lg2) and "_lnd1a" not in t2.__dict__, every(o2, "")[:2])

# 3. village with enough land troops: not in the owner rules: the game AI keeps the ship, orders as with the switch off
t3, lg3, o3 = vrun(6, 6, 2)
t3o, _lg3o, o3o = vrun(6, 6, 2, on=False)
check("village enough: mode none, no ship line, same orders as switch off",
      any(x.startswith("LND1a: mode none") for x in lg3) and not every(o3, "") and o3 == o3o,
      [x for x in lg3 if "LND1a" in x][:2])


# ---- walled city stub (siege attack hook: LND.attack before SiegeAttack.step, LND.attack_lines into its lines)
class City:
    walled = True
    inside = object()
    pieces = [1]
    plaza = (0.0, 0.0)
    hint_lines = {19: [[(-20.0, 200.0), (20.0, 200.0)]], 36: []}   # harbour quay inside the walls: 2 places (40 m)
    tower_pts = [(0.0, 260.0), (180.0, 180.0), (-180.0, 180.0), (0.0, -260.0)]
    gates = [{"name": "gate S", "pos": (0.0, -260.0)}]

    def is_inside(self, x, z):
        return math.hypot(x, z) <= 260.0

    def wall_dist(self, x, z):
        return abs(math.hypot(x, z) - 260.0)


SHIPS4 = {"A1.20": (-30.0, 700.0), "A1.21": (30.0, 700.0), "A1.22": (-30.0, 780.0), "A1.23": (30.0, 780.0)}


class Walled:
    def __init__(self, n_own, n_his, ships=SHIPS4):
        self.lg = []
        t = self.t = T.Tactician(PF.DB, log=self.lg.append)
        t.battle = {"kind": "siege", "ai": "attacker"}
        t.city = City()
        t.city_ok = None
        t.siege_attack = types.SimpleNamespace(tac=t, phase="assault", open_gates=set())
        self.own = [vun("A1.%d" % (2 + i), "Rom_Hastati", -60.0 + 20 * i, -420.0, "inf") for i in range(n_own)]
        self.sh = {uid: vun(uid, "3c_Aux_Archers", p[0], p[1], "ship") for uid, p in ships.items()}
        self.his = [vun("E1.%d" % (i + 2), "Rom_Hastati", -20.0 + 20 * i, -150.0, "inf") for i in range(n_his)]
        self.out, self.k = {}, 0

    def tick(self):
        self.k += 1
        st = PF.mkst(self.own + list(self.sh.values()) + self.his, self.k)
        self.t.last_state = st
        g = LND.attack(self.t, st, [], set())
        self.out[self.k] = list(LND.attack_lines(self.t))
        return g

    def stage(self, uid):
        return (self.t.ship_hand.get(uid) or {}).get("stage")


check("hook: Tactician.siege_attack_finish calls LND.attack before SiegeAttack.step and adds LND.attack_lines",
      (lambda src: "LND.attack(self" in src and src.index("LND.attack(self") < src.index("self.siege_attack.step(")
       and "LND.attack_lines(self)" in src)(inspect.getsource(T.Tactician.siege_attack_finish)))

# 4. walled city, enough land troops: wait out of tower range, no landing before the wall fall
w = Walled(6, 2)
for _ in range(5):
    w.tick()
s4 = w.t._lnd1a
check("walled enough: siege_att() holds for the stub, mode wait logged",
      w.t.siege_att() and any(x.startswith("LND1a: mode wait") for x in w.lg), [x for x in w.lg if "LND1a" in x][:3])
check("walled: no landing before the wall fall (all four ships queued, no land line)",
      all(w.stage(x) == "queue" for x in SHIPS4) and not any(",land," in x for k in w.out for x in w.out[k]),
      {x: w.stage(x) for x in SHIPS4})
need = SG.ATT_TOWER_RANGE_M
sp = {uid: s4["spot"][uid] for uid in s4["queue"]}
check("walled: every queue spot is out of tower range (%.0f m)" % need,
      len(sp) == 4 and all(d(p, tw) >= need for p in sp.values() for tw in City.tower_pts), sp)
q4 = s4["queue"]
hd = s4["head"]
along = [((sp[x][0] - hd["head"][0]) * hd["out"][0] + (sp[x][1] - hd["head"][1]) * hd["out"][1]) for x in q4]
check("walled: the queue is a double column (2 per row, rows %.0f m, columns %.0f m)" % (LA.LND1A_ROW_M, LA.LND1A_COL_M),
      abs(along[0] - along[1]) < 1.0 and abs(along[2] - along[3]) < 1.0 and abs(along[2] - along[0] - LA.LND1A_ROW_M) < 1.0
      and abs(d(sp[q4[0]], sp[q4[1]]) - LA.LND1A_COL_M) < 1.0, along)
check("walled: one move per queued ship, no resend while the spot stays",
      all(len([x for k in w.out for x in w.out[k] if x.startswith("o=%s,move" % uid)]) == 1 for uid in SHIPS4))

# 5. breach with own men only on the wall: no fall; ground melee at the open gate: the walls fall, two places, two ships
w.t.siege_attack.phase = "breach"
w.tick()
check("walled: breach phase alone (no ground melee) is no wall fall", not s4["fallen"])
w.t.siege_attack.open_gates = {"gate S"}
w.own[0]["x"], w.own[0]["z"] = 0.0, -265.0
w.his[0]["x"], w.his[0]["z"] = 0.0, -258.0
w.tick()
k5 = w.k
sail = [x for x in SHIPS4 if w.stage(x) == "sail"]
check("walled: ground melee at the open gate = the walls fall (logged)", s4["fallen"] and any(
    "LND1a: the walls have fallen" in x and "at the open gate gate S" in x for x in w.lg))
check("walled: two free harbour places -> two ships land in the same tick", len(sail) == 2 and len(
    {w.t.ship_hand[x]["slot"] for x in sail}) == 2, sail)
front = q4[:2] if len(q4) == 4 else []
check("walled: the two front ships of the queue got the places", sorted(sail) == sorted(front), (sail, front))
rest = s4["queue"]
moved_up = [x for x in w.out[k5] if ",move," in x and x[2:].split(",", 1)[0] in rest]
check("walled: the two waiting ships move up to the front row", len(rest) == 2 and len(moved_up) == 2 and all(
    abs(((s4["spot"][x][0] - hd["head"][0]) * hd["out"][0] + (s4["spot"][x][1] - hd["head"][1]) * hd["out"][1])) < 1.0
    for x in rest), (rest, moved_up))
for x in sail:
    w.sh[x]["x"], w.sh[x]["z"] = w.t.ship_hand[x]["off"]
w.tick()
lands = [x for x in w.out[w.k] if ",land," in x]
check("walled: both ships send the landing probe in the same tick", len(lands) == 2, lands)

# 6. a place stays taken while landed troops stand on it, then the next ship takes it
a = sail[0]
q_a = w.t.ship_hand[a]["q"]
w.sh[a]["kind"], w.sh[a]["x"], w.sh[a]["z"] = "inf", q_a[0], q_a[1]
w.tick()
check("walled: landed troops on the place: no new ship lands there", all(w.stage(x) == "queue" for x in rest),
      {x: w.stage(x) for x in rest})
w.sh[a]["x"], w.sh[a]["z"] = 0.0, 100.0
w.tick()
check("walled: the troops left the place: the front ship of the queue takes it",
      w.stage(rest[0]) == "sail" and w.t.ship_hand[rest[0]]["slot"] == w.t.ship_hand[a]["slot"],
      (w.stage(rest[0]), w.t.ship_hand.get(rest[0])))

# 7. only ships (no own land army): harbour landing at once
w7 = Walled(0, 3, ships={"A1.20": (-30.0, 700.0), "A1.21": (30.0, 700.0)})
w7.tick()
check("ships only: mode ships, both ships land in the harbour at once",
      any(x.startswith("LND1a: mode ships") for x in w7.lg) and all(w7.stage(x) == "sail" for x in ("A1.20", "A1.21")),
      [x for x in w7.lg if "LND1a" in x][:3])

# 7b. a queued ship that the game AI landed by itself: Z13z11b's land stage, its troops join the army
wf = Walled(6, 2, ships={"A1.20": (-30.0, 700.0), "A1.21": (30.0, 700.0), "A1.22": (-30.0, 780.0)})
wf.tick()
wf.tick()
wf.sh["A1.22"]["kind"] = "inf"
wf.tick()
wf.tick()
check("queued ship landed by itself: job done, its troops join the army, the others still wait",
      wf.stage("A1.22") == "done" and "A1.22" in (getattr(wf.t, "ship_join", None) or {})
      and wf.stage("A1.20") == "queue" and wf.stage("A1.21") == "queue", (wf.t.ship_hand, getattr(wf.t, "ship_join", None)))
errs = [x for lg in (lg1, lg2, lg3, w.lg, w7.lg, wf.lg) for x in lg if "LND1" in x and "error" in x]
check("never a release line, no LND1 error log in any scene", not releases(w.out) and not releases(w7.out)
      and not releases(wf.out) and not errs, (releases(w.out), errs[:2]))

# 8. switch off on the walled path: no state, no lines
LND.LND1_ATT_ON = False
try:
    w8 = Walled(6, 2)
    g8 = w8.tick()
finally:
    LND.LND1_ATT_ON = True
check("walled switch off: no job, no line, no state", not g8 and not w8.t.ship_hand and not w8.out[1]
      and "_lnd1a" not in w8.t.__dict__)

print("RESULT: %s (%d fails)" % ("OK" if not fails else "FAIL " + ", ".join(fails), len(fails)))
sys.exit(len(fails))
