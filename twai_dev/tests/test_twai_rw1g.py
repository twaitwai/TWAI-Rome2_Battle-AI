"""test_twai_rw1g.py - RW1g (owner 21.12., twai_rwsiege): the general of a siege or settlement attack and the withdraw.
Player report (overhaul mods): the AI commander shattered in a siege although his morale was high (sitting on a capture
point, not in combat): a withdraw order that does not move him makes WF1 force a rout after 12 s. Rules: he never
withdraws alone, with the army only from outside the walls and off every capture point, a withdrawn general inside or on a
point is taken back, Claude's withdraw gets the field's plausibility check (own foot inside, gate open, point held, power).
Scene: testdata/rw1_state_t399.txt (own units A1.x, enemy E1.x), a fake walled city (plaza, gate point, wall ring) and a fake
village model; battles are built from prebattle values. Start: python twai_dev\\tests\\test_twai_rw1g.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_grouporder as _GO   # ADV7b/c/p: this test checks the per-unit Claude interface
_GO.ADV7_ON = False
import os
import types

import twai_cityatt as CA
import twai_exec as X
import twai_giveup as GU
import twai_retreat as RW
import twai_rwsiege as RS
import twai_tactics as T

RW.CLAUDE_WD_BAL, RW.CLAUDE_WD_LOSS = 100.0, 0.0   # the balance and loss numbers are pinned open: only the RW1g facts count

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
with open(os.path.join(HERE, "testdata", "rw1_state_t399.txt"), "r", encoding="utf-8") as f:
    STATE = f.read()


def battle(bt, siege, ai_att=True):
    kv = {"pb.battle_type": bt, "pb.seige_battle": siege, "pb.naval_battle": "false", "player_faction": "x",
          "attacker.faction": "rom_rome" if ai_att else "x", "defender.faction": "x" if ai_att else "rom_rome"}
    return T.battle_kind(kv=kv)


SIEGE = battle("settlement_standard", "true")
VILLAGE = battle("settlement_unfortified", "false")
FIELD = battle("land_normal", "false")
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)[:300]))
    if not ok:
        fails.append(name)


class FakeCity:
    """A walled city: wall ring x in -300..300, z in 100..500, the square at (0, 300), one gate point at (0, 100)."""
    walled = True
    inside = object()
    pieces = []
    plaza, plaza_r = (0.0, 300.0), 0
    points = [{"key": "gate", "what": "Gate and towers", "pos": (0, 100), "gate": "North"}]

    def is_inside(self, x, z):
        return abs(x) < 300 and 100 < z < 500


class FakeVillage:
    plaza, plaza_r, ring_r = (0.0, 300.0), 30, 120

    def is_inside(self, x, z):
        return abs(x) < 120 and 180 < z < 420


def scene(tick=399):
    st = X.parse_state(STATE.replace("tick=399", "tick=%d" % tick))
    g = st["by_id"]["A1.1"]
    g["general"], g["gen_set"] = True, True    # A1.1 is the general of this scene
    return st


def put(st, uid, x, z):
    u = st["by_id"][uid]
    u["x"], u["z"] = float(x), float(z)
    return u


def tactician(logs, bat, city=None, lvl="lost"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (77.0, 172.0), (77.0, -128.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "line2", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.6": "line2",
               "A1.7": "reserve", "A1.8": "missile", "A1.9": "missile", "A1.10": "missile"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = {"withdraw", "rout"}, True
    t.battle = bat
    t.city, t.city_ok = city, True   # city_ok: the deployment check of the map is skipped
    t.verdict.level, t.verdict.lost = lvl, lvl == "lost"
    return t


def army(t, st):
    return [{"unit": u["id"], "action": "withdraw"} for u in t.own(st)]


def groups_of(t, n=2):
    out = []
    for k in range(n):
        t.wd_pass, t.kick = set(), set()
        t.step(scene(400 + k))
        out += t.last_groups
    return out


print("--- profile and switch")
t = tactician([], SIEGE, FakeCity())
t2 = tactician([], VILLAGE, None)
check("siege attack city / attack and village attack settlement / attack: RW1g applies, switch default ON",
      GU.profile(t)["kind"] == "city" and GU.profile(t)["side"] == "attack" and RS.RW1G_ON and RS.applies(t)
      and GU.profile(t2)["kind"] == "settlement" and RS.applies(t2))
check("field battle and the AI defending a siege: RW1g does not apply",
      not RS.applies(tactician([], FIELD)) and not RS.applies(tactician([], battle("settlement_standard", "true", False), FakeCity())))

print("--- the report: general on a capture point inside the walls, a withdraw arrives")
L = []
t = tactician(L, SIEGE, FakeCity())
st = scene()
put(st, "A1.1", 5, 295)
w = t.set_directives([{"unit": "A1.1", "action": "withdraw"}], st)
check("Claude's withdraw for the general alone: refused, not withdrawn, log says alone",
      "A1.1" not in t.withdrawn and any("A1.1" in x and "alone" in x for x in w + L), (w, L[-2:]))
L.clear()
w = t.set_directives(army(t, st), st)
others = {u["id"] for u in t.own(st)} - {"A1.1"}
check("whole army withdraws: everybody but the general (he stands on the capture point)",
      "A1.1" not in t.withdrawn and others <= t.withdrawn, (sorted(t.withdrawn), w))
check("log: the general stays on the capture point, once", sum("the general A1.1 stays" in l and "capture point" in l for l in L) == 1, L)
g = groups_of(t)
check("full steps: no withdraw or rout order for the general, the others get theirs",
      not any("A1.1" in x.get("units", []) and (x.get("task") in ("withdraw", "rout") or x.get("force")) for x in g)
      and any(x["task"] == "withdraw" and "A1.8" in x["units"] for x in g), [(x["name"], x["task"]) for x in g][:8])

print("--- outside the walls, inside without a point, retreat move")
t = tactician([], SIEGE, FakeCity())
st = scene()
put(st, "A1.1", 0, -150)
t.set_directives(army(t, st), st)
ok_army = "A1.1" in t.withdrawn
t = tactician([], SIEGE, FakeCity())
st = scene()
put(st, "A1.1", 0, -150)
w = t.set_directives([{"unit": "A1.1", "action": "withdraw"}], st)
check("general outside the walls, off every point: the whole army takes him, alone he is refused",
      ok_army and "A1.1" not in t.withdrawn and any("alone" in x for x in w), (ok_army, w))
t = tactician([], SIEGE, FakeCity())
st = scene()
put(st, "A1.1", -200, 450)
t.set_directives(army(t, st), st)
check("general inside the walls (no point), army withdraws: he stays", "A1.1" not in t.withdrawn and len(t.withdrawn) >= 3, t.withdrawn)
t = tactician([], SIEGE, FakeCity())
st = scene()
put(st, "A1.1", 5, 295)
w = t.set_directives([{"unit": "A1.1", "action": "move", "x": 0, "z": -400, "seconds": 90}], st)
check("lost battle: a move of the general away from the enemy is no withdraw on the point", "A1.1" not in t.withdrawn, (w, t.withdrawn))

print("--- other withdraw paths")
L = []
t = tactician(L, SIEGE, FakeCity())
st = scene()
put(st, "A1.1", 5, 295)
t.endgame = "flight"
check("endgame flight on the point: no group, not withdrawn", RW.endgame_flight(t, st, st["by_id"]["A1.1"], t.foes(st)) is None
      and "A1.1" not in t.withdrawn)
put(st, "A1.1", 0, -150)
t.withdrawn |= {u["id"] for u in st["units"] if u["side"] == "A" and u["id"] != "A1.1"}
gr = RW.endgame_flight(t, st, st["by_id"]["A1.1"], t.foes(st))
check("endgame flight outside after the whole army: the withdraw group", gr is not None and gr["task"] == "withdraw", gr)
t = tactician([], SIEGE, FakeCity())
st = scene()
put(st, "A1.1", 5, 295)
sa = types.SimpleNamespace(tac=t)
added = []
CA.withdraw(sa, st, t.own(st), t.foes(st), lambda g_, why: added.append(g_["units"][0]), "SG1 test")
ok_pt = "A1.1" not in t.withdrawn and "A1.1" not in added and "A1.8" in added
t = tactician([], SIEGE, FakeCity())
st = scene()
put(st, "A1.1", 0, -150)
added = []
CA.withdraw(types.SimpleNamespace(tac=t), st, t.own(st), t.foes(st), lambda g_, why: added.append(g_["units"][0]), "SG1 test")
check("SG1 city.11 / SCV1 pack withdraw: all but the general on the point, the general outside goes with the army",
      ok_pt and "A1.1" in added and "A1.1" in t.withdrawn, (ok_pt, added))
t = tactician([], SIEGE, FakeCity())
st = scene()
put(st, "A1.1", 5, 295)
gu = t.own(st)
res_in = GU.unit_group(t, st, st["by_id"]["A1.1"], t.foes(st), set(), [], "battle hopeless",
                       lambda uid, u, c: "x", lambda f: 0, "last stand %s")
put(st, "A1.1", 0, -150)
res_out = GU.unit_group(t, st, st["by_id"]["A1.1"], t.foes(st), set(), [], "battle hopeless",
                        lambda uid, u, c: "x", lambda f: 0, "last stand %s")
check("hopeless path (GU1 unit_group): general on the point none, outside the withdraw group",
      res_in is None and res_out is not None and res_out["task"] == "withdraw" and "A1.1" in t.withdrawn, (res_in, res_out))
t = tactician([], SIEGE, FakeCity())
st = scene()
g1 = put(st, "A1.1", 5, 295)
for uid in list(st["by_id"]):
    if uid.startswith("A") and uid != "A1.1":
        put(st, uid, 900, 900)
fo = put(st, "E1.1", 20, 300)
fo["speed_run"] = 99
ot = t.general_withdraw(st, g1, [fo], [g1])
ok_pt = ot is None and "A1.1" not in t.withdrawn
RS.RW1G_ON = False   # control: the same scene with the switch off is the old alone rule, the general withdraws
try:
    ctl = t.general_withdraw(st, g1, [fo], [g1])
finally:
    RS.RW1G_ON = True
check("general alone and caught: no withdraw by the alone rule of the tactician in a siege attack (the old rule withdraws)",
      ok_pt and ctl is not None and ctl["task"] == "withdraw", (ot, ctl, t.withdrawn))

print("--- a general withdrawn before: taken back")
L = []
t = tactician(L, SIEGE, FakeCity())
st = scene()
put(st, "A1.1", 5, 295)
t.withdrawn.add("A1.1")
t.rw_why = {"A1.1": "Claude: withdraw"}
t.hands_off.add("A1.1")
t.wdf.rec["A1.1"] = {"chk": 0, "p": (0, 0), "force": False, "n": 0}
out = RW.withdrawn_groups(t, st, t.foes(st), set())
check("withdrawn_groups: his withdraw is revoked (set, why, hands-off, WF1 record), no withdraw group, log",
      "A1.1" not in t.withdrawn and "A1.1" not in t.rw_why and "A1.1" not in t.hands_off and "A1.1" not in t.wdf.rec
      and not out and any("withdraw is taken back" in l for l in L), (t.withdrawn, out, L[-2:]))

print("--- Claude's withdraw: plausibility in a siege attack (battle critical, not lost)")
CA_PR = CA.power_ratio
CA.power_ratio = lambda tac, st_: (100.0, 500.0)
t = tactician([], SIEGE, FakeCity(), "critical")
st = scene()
put(st, "A1.1", 0, -150)
for uid in ("A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.7", "A1.8", "A1.9", "A1.10"):
    put(st, uid, 0, -100)
t.set_directives([{"unit": "A1.8", "action": "withdraw"}], st)
check("no foot inside, no gate open, no point held, weak power: the old field numbers decide (pinned open): withdraws",
      "A1.8" in t.withdrawn, (t.withdrawn, RS.facts(t, st)))
put(st, "A1.4", 0, 400)
L = []
t = tactician(L, SIEGE, FakeCity(), "critical")
w = t.set_directives([{"unit": "A1.8", "action": "withdraw"}], st)
check("own foot inside the walls: Claude's withdraw refused with the reason",
      "A1.8" not in t.withdrawn and any("own foot inside" in x for x in w), (w, L[-2:]))
put(st, "A1.4", 0, -100)
t = tactician([], SIEGE, FakeCity(), "critical")
t.siege_attack = types.SimpleNamespace(open_gates=["North"])
w = t.set_directives([{"unit": "A1.8", "action": "withdraw"}], st)
check("a gate is open: refused", "A1.8" not in t.withdrawn and any("a gate is open" in x for x in w), w)
t.siege_attack = None
CA.power_ratio = lambda tac, st_: (900.0, 500.0)
w = t.set_directives([{"unit": "A1.8", "action": "withdraw"}], st)
check("own power at least the enemy's: refused", "A1.8" not in t.withdrawn and any("power 900 against 500" in x for x in w), w)
CA.power_ratio = CA_PR
t = tactician([], SIEGE, FakeCity(), "lost")
t.set_directives([{"unit": "A1.8", "action": "withdraw"}], st)
check("TWAI's own lost rules true: the withdraw is allowed whatever the facts", "A1.8" in t.withdrawn)

print("--- settlement attack, field, switch off, errors")
t = tactician([], VILLAGE, None)
t._vil1 = {"model": FakeVillage()}
st = scene()
put(st, "A1.1", 10, 260)
t.set_directives(army(t, st), st)
check("village attack: general inside the ring stays, the army withdraws", "A1.1" not in t.withdrawn and len(t.withdrawn) >= 3, t.withdrawn)
t = tactician([], FIELD)
st = scene()
t.set_directives([{"unit": "A1.1", "action": "withdraw"}], st)
check("field battle: the general's withdraw is unchanged (RW1g does not touch it)", "A1.1" in t.withdrawn)
RS.RW1G_ON = False
try:
    t = tactician([], SIEGE, FakeCity())
    st = scene()
    put(st, "A1.1", 5, 295)
    t.set_directives([{"unit": "A1.1", "action": "withdraw"}], st)
    check("switch off: the old rule (alone on the point withdraws)", "A1.1" in t.withdrawn, t.withdrawn)
finally:
    RS.RW1G_ON = True
t = tactician([], SIEGE, FakeCity())
t.city.is_inside = lambda x, z: 1 / 0
st = scene()
put(st, "A1.1", 400, 400)
t.set_directives(army(t, st), st)
check("an error in the city model: old rule, the general goes with the army, nothing raised", "A1.1" in t.withdrawn)

print("RESULT rw1g: %s (%d checks)" % ("OK" if not fails else "%d FAILED: %s" % (len(fails), "; ".join(fails)), N[0]))
raise SystemExit(len(fails))
