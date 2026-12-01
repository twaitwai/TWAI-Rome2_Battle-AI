"""test_twai_pw1.py - PW1: pila infantry does not throw at the wall in the siege attack (twai_pilawall.py).
Synthetic situations (positions in metres, types from twai_units.json). Wall along z = 0, city at z > 0.
Start: python twai_dev\\tests\\test_twai_pw1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_pilawall as PW
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("3c_Aux_Archers", "ranged"),
         "A1.5": ("3c_Cal_Ambushers", "inf"), "A1.6": ("ger_mar_phalanx", "inf"),
         "E1.1": ("Rom_Hastati_Early_Allied", "inf"), "E1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "E1.3": ("Rom_Hastati_Early_Allied", "inf")}
RNG = DB.get("Rom_Hastati_Early_Allied")["missile"]["range"]   # range from the unit data, never hard coded


def unit(uid, x, z, alt=None, men=150, ammo=None):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "alt": alt,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": ammo, "general": uid == "A1.1",
            "width": None, "hidden": False, "range": None, "ctl": True}


class City:
    walled, inside, pieces, gates = True, [(0, 0)], [{"k": 1}], []

    def is_inside(self, x, z):
        return z > 2.0

    def wall_dist(self, x, z):
        return abs(z)


class Att:
    def __init__(self):
        self.phase = "assault"
        self.up_ids = set()

    def is_up(self, u, now):
        return u["id"] in self.up_ids

    def step(self, st, foes, used):
        return []


class Tac:
    """Fake tactician with the parts twai_pilawall uses."""

    def __init__(self):
        self.db, self.city, self.siege_attack = DB, City(), Att()
        self.caps, self.hands_off, self.logs = {"fire", "zone"}, set(), []

    def cap(self, k):
        return k in self.caps

    def log(self, s):
        self.logs.append(s)

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A" and u["men"] > 0]

    def elevated(self, u):
        return None

    def foe_on_wall(self, e):
        return abs(e["z"]) <= 3.0   # on the walkway


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}}


def foes(st):
    return [u for u in st["units"] if u["side"] == "E" and u["men"] > 0]


def run(tac, st):
    return PW.lines(tac, st, foes(st))


print("--- 1. eligibility (unit data)")
tac = Tac()
check("hastati (spear_inf with pila) eligible, range from the data", PW.pila_range(tac, unit("A1.2", 0, -30)) == float(RNG))
check("archers (kind ranged) not touched", PW.pila_range(tac, unit("A1.4", 0, -30)) is None)
check("javelin skirmishers with kind inf (role javelin_inf) not touched", PW.pila_range(tac, unit("A1.5", 0, -30)) is None)
check("phalanx with missile ammo 0 not touched", PW.pila_range(tac, unit("A1.6", 0, -30)) is None)
check("cavalry general not touched", PW.pila_range(tac, unit("A1.1", 0, -30)) is None)
check("hastati with state ammo 0 not touched", PW.pila_range(tac, unit("A1.2", 0, -30, ammo=0)) is None)

print("--- 2. ground unit, only wall enemies in range")
tac = Tac()
U = [unit("A1.2", 0, -30), unit("A1.4", 10, -40), unit("A1.5", 20, -30), unit("E1.1", 0, 0, alt=12), unit("E1.2", 15, 1)]
out = run(tac, scene(10, U))
check("fire at will off once for the hastati", out == ["o=A1.2,fire,0"], out)
check("log line PW1 on the change", any(l.startswith("Siege attack: PW1: A1.2 fire at will off") for l in tac.logs), tac.logs)
out = run(tac, scene(11, U))
check("no repeat on the next tick", out == [], out)
n = len(tac.logs)
out = run(tac, scene(10 + PW.PW_REPEAT_S, U))
check("safety repeat after PW_REPEAT_S", out == ["o=A1.2,fire,0"], out)
check("no log line on the repeat", len(tac.logs) == n, tac.logs[n:])
out = run(tac, scene(11 + PW.PW_REPEAT_S, U))
check("no line right after the repeat", out == [], out)

print("--- 3. enemy on the ground in range")
U2 = U + [unit("E1.3", 30, -50)]
out = run(tac, scene(50, U2))
check("enemy outside within range: fire at will on", out == ["o=A1.2,fire,1"], out)
check("log names the ground enemy", "E1.3 not on the wall" in tac.logs[-1], tac.logs[-1])
out = run(tac, scene(51, U2))
check("on is not repeated", out == [], out)

print("--- 4. unit on the wall / inside / phase city")
tac = Tac()
run(tac, scene(10, U))
tac.siege_attack.up_ids.add("A1.2")
out = run(tac, scene(12, U))
check("own unit on the wall: fire at will on", out == ["o=A1.2,fire,1"] and "on the wall" in tac.logs[-1], (out, tac.logs))
tac = Tac()
run(tac, scene(10, U))
Ui = [unit("A1.2", 0, 20)] + U[1:]
out = run(tac, scene(12, Ui))
check("own unit inside the city: fire at will on", out == ["o=A1.2,fire,1"] and "inside" in tac.logs[-1], (out, tac.logs))
tac = Tac()
run(tac, scene(10, U))
tac.siege_attack.phase = "city"
out = run(tac, scene(12, U))
check("siege attack phase city: fire at will on", out == ["o=A1.2,fire,1"], out)

print("--- 5. no enemy in range, no bridge call, hands off")
tac = Tac()
Uf = [unit("A1.2", 0, -300), unit("E1.1", 0, 0, alt=12)]
check("nothing in range at the start: no line (game default on)", run(tac, scene(5, Uf)) == [])
tac = Tac()
run(tac, scene(10, U))
Uo = [unit("A1.2", 0, -300)] + U[1:]
check("off, then out of range of everybody: keeps off, no line", run(tac, scene(12, Uo)) == [])
tac = Tac()
tac.caps = {"zone"}
check("no bridge call fire: no line", run(tac, scene(10, U)) == [] and "no call fire" in tac.logs[-1], tac.logs)
tac = Tac()
tac.hands_off.add("A1.2")
check("unit with the game AI (hands off): no line", run(tac, scene(10, U)) == [])

print("--- 6. hook in Tactician.siege_attack_finish (switch off and on), field battle")
logs = []
t = T.Tactician(DB, log=logs.append)
t.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE"}
t.city, t.city_ok, t.caps = City(), True, {"fire", "zone"}
t.siege_attack = Att()
t.foe_on_wall = lambda e: abs(e["z"]) <= 3.0
st = scene(10, U)
assert t.siege_att(), "fixture is not a siege attack"
PW.PILAWALL_ON = False
_p, abil = t.siege_attack_finish(st, t.foes(st), [], set())
check("switch off: no fire lines", not any(",fire," in l for l in abil), abil)
PW.PILAWALL_ON = True
t.last_groups_sig = None
_p, abil = t.siege_attack_finish(st, t.foes(st), [], set())
check("switch on: the fire off line comes with the step", "o=A1.2,fire,0" in abil, abil)
t2 = T.Tactician(DB, log=logs.append)
t2.battle = {"kind": "field", "ai": "attacker"}
t2.caps = {"fire"}
r = t2.step(scene(10, U), {})
abil2 = r[1] if isinstance(r, tuple) else None
check("field battle with the switch on: no fire lines", abil2 is not None and not any(",fire," in l for l in abil2), r)
PW.PILAWALL_ON = False

print()
print("RESULT pw1: %s (%d errors)" % ("OK" if not fails else "FAILED", len(fails)))
raise SystemExit(len(fails))
