"""test_twai_arb0_meters_1512.py - ARB0 fix 15.12. b (ARB_VALUE_1512 step 1): the ARB0 meter also runs in the siege attack and
siege defence paths (ARB0_SIEGE_ON), counts move-point flips (ARB0_MOVE_ON, ARB0_MOVE_M = twai_exec.RESEND_MOVE), splits flips,
untagged owner changes and the ARB0b summary into foot and riders, and the foot writers carry a "by" tag. Log only: the groups
are the same with the switches on and off.
Start: python twai_dev\\tests\\test_twai_arb0_meters_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import sys

import twai_arbiter as ARB
import twai_exec as EX
import twai_paths as P
import twai_stadt as S
import twai_tactics as T

fails, done = [], []


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Tac:
    def __init__(self):
        self.lines = []

    def log(self, s):
        self.lines.append(s)


def mv(uid, x, z, name="Hammer"):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z]}


def run(seq, units, tac=None, start=100):
    tac = tac or Tac()
    for k, g in enumerate(seq):
        st = {"tick": start + k, "units": units}
        ARB.meter(tac).update(tac, st, [] if g is None else [g])
    return tac


UN = [{"id": "A1.1", "kind": "inf", "type": "x"}, {"id": "A1.2", "kind": "cav", "type": "x"}]

print("--- A. switches and constants")
check("A1 switches default ON", ARB.ARB0_SIEGE_ON is True and ARB.ARB0_MOVE_ON is True)
check("A2 the move distance is the executor's RESEND_MOVE", ARB.ARB0_MOVE_M == EX.RESEND_MOVE == 25.0, EX.RESEND_MOVE)

print("--- B. move-point flips")
seq = [mv("A1.1", 0, 0), mv("A1.1", 100, 0), mv("A1.1", 0, 100), mv("A1.1", 100, 100), mv("A1.1", 0, 0)]
t = run(seq, UN)
m = ARB.meter(t)
check("B1 four jumps over 25 m count 4 move flips", m.mflips == {"A1.1": 4}, m.mflips)
check("B2 a move line after the third flip names the points", any("A1.1 3 move flips in 10 s: (0, 0), (100, 0), (0, 100), (100, 100)" in l
                                                                   for l in t.lines), t.lines)
check("B3 a shift of 20 m (slot jitter) is no flip", ARB.meter(run([mv("A1.1", 0, 0), mv("A1.1", 20, 0), mv("A1.1", 0, 0)], UN)).mflips == {})
check("B4 a shift of 26 m is a flip", ARB.meter(run([mv("A1.1", 0, 0), mv("A1.1", 26, 0)], UN)).mflips == {"A1.1": 1})
check("B5 a jump after a gap over ARB0_FLIP_GAP_S is a new order, no flip",
      ARB.meter(run([mv("A1.1", 0, 0), None, None, None, None, None, None, mv("A1.1", 500, 0)], UN)).mflips == {})
check("B6 a zone group counts too", ARB.meter(run([dict(mv("A1.1", 0, 0), task="zone"), dict(mv("A1.1", 90, 0), task="zone")], UN)).mflips == {"A1.1": 1})
ARB.ARB0_MOVE_ON = False
t0 = run(seq, UN)
check("B7 switch off: no move flips and no move line", ARB.meter(t0).mflips == {} and not any("move flips" in l for l in t0.lines))
ARB.ARB0_MOVE_ON = True

print("--- C. foot and rider split")
t = run([mv("A1.1", 0, 0), mv("A1.1", 90, 0)], UN)
run([mv("A1.2", 0, 0), mv("A1.2", 90, 0)], UN, tac=t, start=100)
ARB.meter(t).last_sum = 0
run([mv("A1.2", 0, 0)], UN, tac=t, start=200)
sm = [l for l in t.lines if l.startswith("ARB0 summary")]
check("C1 the summary names move flips split foot 1, riders 1", sm and "2 move flips on 2 units" in sm[-1] and "[foot 1, riders 1]" in sm[-1], sm)
tt = Tac()
g = {"name": "Unknown thing", "units": ["A1.2"], "task": "attack", "target": "E1.1"}
run([g, dict(g, name="Other thing"), dict(g, name="Third")], UN, tac=tt)
check("C2 untagged owner changes split riders", ARB.meter(tt).untag_k == {"foot": 0, "riders": 3}, ARB.meter(tt).untag_k)
tt = Tac()
run([dict(mv("A1.1", 0, 0), name="Unknown thing"), dict(mv("A1.1", 0, 0), name="Other thing")], UN, tac=tt)
check("C3 untagged owner changes split foot", ARB.meter(tt).untag_k == {"foot": 2, "riders": 0}, ARB.meter(tt).untag_k)
tb = Tac()
tb.__dict__["_arb0b"] = {"snap": None, "gates": {}, "last": {}, "hist": {}, "said": {}, "n": {"A1.1": 3, "A1.2": 5}, "lines": {}, "tick": 9}
ARB.meter(tb).kind.update({"A1.1": "foot", "A1.2": "riders"})
ARB.sent_summary(tb)
check("C4 the ARB0b summary splits the sent-order changes foot 3, riders 5", "[foot 3, riders 5]" in tb.lines[-1], tb.lines)

print("--- D. foot writers carry a by tag (same owner as the name)")
import twai_linekeep as LK
import twai_pairside as PS
g = ARB.tag_same({"name": "Line 1 LF1 back A1.4", "units": ["A1.4"]})
check("D1 tag_same sets by and by_name", g.get("by") and g.get("by_name") == g["name"], g)
check("D2 group_owner is unchanged by tag_same", ARB.group_owner(g) == ARB.owner_of(g["name"]), (ARB.group_owner(g), ARB.owner_of(g["name"])))
check("D3 a copy under a new name is not counted as tagged", ARB.group_owner(dict(g, name="Hammer 1"))[0] == "hammer")
check("D4 tag_same never raises on None", ARB.tag_same(None) is None)
import twai_linefront, twai_pikewall, twai_bindfirst, twai_lineintact  # noqa: F401,E402
for mod in ("twai_linefront", "twai_pikewall", "twai_bindfirst", "twai_pairside", "twai_lineintact", "twai_linekeep"):
    check("D5 %s imports the tag helper" % mod, hasattr(sys.modules[mod], "_tag_same"))

print("--- E. hooks in the siege paths")
UNITS = P.data_path(P.game_dir(), "twai_units.json")
KARTEN = P.data_path(P.game_dir(), "twai_karten")
if not os.path.exists(UNITS) or not os.path.isdir(KARTEN):
    print("SKIP  E (no twai_units.json or no twai_karten)")
else:
    DB = T.UnitDB(UNITS)
    city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
    CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}

    def un(uid, typ, x, z, men=150, kind="inf"):
        return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
                "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
                "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3, "bearing": 0.0, "general": uid in ("A1.1", "E1.1")}

    def mkst(units, tick):
        st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {}, "caps": set(CAPS)}
        st["by_id"] = {u["id"]: u for u in st["units"]}
        return st

    def clean(plan):
        plan = copy.deepcopy(plan)
        for g in plan["groups"]:
            g.pop("by", None)
            g.pop("by_name", None)
        return repr(plan)

    def go(ai, units, on, ticks=6):
        ARB.ARB0_SIEGE_ON = on
        log, out = [], []
        td = T.Tactician(DB, log=log.append)
        td.battle = {"kind": "siege", "ai": ai, "text": "BATTLE TYPE SIEGE"}
        td.city, td.city_ok, td.place_fn = city, True, city.place_of
        for k in range(ticks):
            r = td.step(mkst(units, 50 + k), {})
            out.append(clean(r[0]) if isinstance(r, tuple) and r[0] else repr(r)[:0])
        ARB.ARB0_SIEGE_ON = True
        return td, log, out

    A = [un("A1.1", "Rom_General", 139, 36, 39, "cav"), un("A1.4", "GAR_Gre_Garrisoned_Hoplites", 100, 40),
         un("A1.5", "Rom_Hastati", 130, 20), un("E1.1", "Gre_Royal_Cav", 101, 360, 39, "cav"), un("E1.4", "MERC_Ita_Mercenary_Swordsmen", 100, 15, 120)]
    for ai in ("defender", "attacker"):
        U = A if ai == "defender" else [un("A1.1", "Rom_General", 101, 330, 39, "cav"), un("A1.4", "Rom_Hastati", 100, 340),
                                        un("A1.5", "Rom_Hastati", 110, 340), un("E1.4", "GAR_Gre_Garrisoned_Hoplites", 100, 15, 120)]
        tdo, lo, oo = go(ai, U, True)
        tdf, lf, of_ = go(ai, U, False)
        check("E1 %s: the meter ran (state arb0 has the units)" % ai, tdo.__dict__.get("arb0") is not None and len(ARB.meter(tdo).owner) > 0, ARB.meter(tdo).owner if tdo.__dict__.get("arb0") else None)
        check("E2 %s: switch off, no meter state" % ai, tdf.__dict__.get("arb0") is None or not ARB.meter(tdf).owner)
        check("E3 %s: plans identical with the switch on and off (by tags aside)" % ai, oo == of_ and any(oo), (oo[:1], of_[:1]))
        check("E4 %s: log lines apart from ARB0 are identical" % ai, [l for l in lo if not l.startswith("ARB0")] == [l for l in lf if not l.startswith("ARB0")])

print("--- F. field full-step guard")
ARB.ARB0_ON = True
if os.path.exists(UNITS):
    def fld(on):
        ARB.ARB0_MOVE_ON = ARB.ARB0_SIEGE_ON = on
        td = T.Tactician(DB, log=lambda s: None)
        td.battle = {"kind": "land", "ai": "attacker", "text": "BATTLE TYPE LAND"}
        U = [un("A1.1", "Rom_General", 0, 0, 39, "cav"), un("A1.4", "Rom_Hastati", -40, 0), un("A1.5", "Rom_Hastati", 40, 0),
             un("E1.4", "MERC_Ita_Mercenary_Swordsmen", 0, 400, 120)]
        o = []
        for k in range(6):
            r = td.step(mkst(U, 50 + k), {})
            o.append(clean(r[0]) if isinstance(r, tuple) and r[0] else "")
        ARB.ARB0_MOVE_ON = ARB.ARB0_SIEGE_ON = True
        return o
    try:
        DB
        a, b = fld(True), fld(False)
        check("F1 field plans identical with the move and siege switches on and off", a == b and any(a))
    except NameError:
        pass

print("RESULT arb0_meters_1512: %s (%d checks)" % ("OK" if not fails else "FAIL %s" % fails, len(done)))
sys.exit(len(fails))
