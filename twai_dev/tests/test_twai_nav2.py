"""test_twai_nav2.py - NAV2: in a sea battle every own archer ship tries fire arrows once (twai_navfire.py, hook in
twai_naval2.tick). Synthetic ammo table plus one check with the DeI naval ammo table.
Start: python twai_dev\\tests\\test_twai_nav2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import tempfile
from types import SimpleNamespace

import twai_naval2 as NV
import twai_navfire as NF
import twai_siege as SG

MOD_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(SG.__file__))), "data")
fails = []
checks = [0]


def check(name, ok, info=""):
    checks[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


AMMO = {"t_archer": {"d": "bow3", "flaming": "bowf3"}, "t_jav": {"d": "pilum1"},
        "t_art": {"d": "stone", "flaming": "stone_fire", "art": True}, "t_tower": {"d": "bow1", "flaming": "bowf1"}}
SHOTS = {"bowf3": "small_arm_flaming", "bowf1": "small_arm_flaming", "bow3": "small_arm_default"}
TABLE = {"ships": {"t_archer": {"class": "shp_mis", "speed": 3.0, "radius": 15.0},
                   "t_jav": {"class": "shp_mel", "speed": 3.0, "radius": 15.0},
                   "t_tower": {"class": "shp_art", "speed": 3.0, "radius": 15.0}}}


def use_table(ammo=AMMO, shots=SHOTS):
    SG.set_ammo_file(None)
    SG._AMMO, SG._SHOTS = ammo, shots


def ship(uid, typ, x=0.0, z=0.0, men=100, ammo=20, routing=False, side=None, kind="ship"):
    return {"id": uid, "side": side or uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": routing, "moving": False,
            "visible": True, "ammo": ammo, "range": 150, "width": 10, "idle": False, "general": False}


def state(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "phase": "battle", "caps": None,
            "buildings": {}, "vehicles": {}, "last_seq": None, "end": None}


def fake(gd, hands_off=()):
    lg = []
    tac = SimpleNamespace(battle={"kind": "naval", "ai": "defender", "battle_type": "naval"}, db=None,
                          hands_off=set(hands_off), game_dir=gd)
    cmd = SimpleNamespace(tac=tac, dir=tempfile.gettempdir(), log=lg.append, sea_coast=None)
    cmd.sea = NV.Sea(TABLE, None, lg.append)
    return cmd, lg


def fleet(extra=()):
    return [ship("A1.1", "t_archer", -50, -300), ship("A1.2", "t_jav", 0, -300), ship("A1.3", "t_tower", 50, -300),
            ship("E1.1", "t_archer", 0, 300), ship("E1.2", "t_jav", 50, 300)] + list(extra)


def nav(lines):
    return [x for x in lines if ",ammo," in x]


gd = tempfile.mkdtemp(prefix="twai_nav2_")
use_table()

# 1. first tick through the naval hook
cmd, lg = fake(gd)
lines = NV.tick(cmd, state(10, fleet()))
am = nav(lines)
check("first tick: exactly one fire arrow line", len(am) == 1, am)
check("the line is the Z24 ammo order with the flaming shot type", am == ["o=A1.1,ammo,flaming,small_arm_flaming"], am)
check("the SEA orders are still there next to the NAV2 line", any(",attack," in x or ",move" in x for x in lines), lines)
check("log line 'NAV2: A1.1 fire arrows on' once",
      len([x for x in lg if x.startswith("NAV2: A1.1 fire arrows on")]) == 1, [x for x in lg if "NAV2" in x])
check("a ship without flaming projectile gets no ammo line", not [x for x in am if "A1.2" in x], am)
check("an artillery ship (class shp_art) gets no ammo line", not [x for x in am if "A1.3" in x], am)
check("an enemy archer ship gets no ammo line", not [x for x in am if "E1." in x], am)

# 2. one-shot
lines2 = NV.tick(cmd, state(11, fleet()))
check("second tick: no ammo line again (one try per ship)", nav(lines2) == [], nav(lines2))
check("second tick: no second NAV2 log for A1.1", len([x for x in lg if x.startswith("NAV2: A1.1")]) == 1, lg)

# 3. a ship that shows up later
lines3 = NV.tick(cmd, state(12, fleet([ship("A1.4", "t_archer", 100, -300)])))
check("a ship that comes later gets its one fire arrow line", nav(lines3) == ["o=A1.4,ammo,flaming,small_arm_flaming"],
      nav(lines3))

# 4. skips: hands_off, no ammo, dead, routing, land unit
cmd, lg = fake(gd, hands_off=("A1.1",))
lines = nav(NV.tick(cmd, state(10, fleet())))
check("a hands_off ship gets no line", lines == [], lines)
nf = NF.NavFire(lambda s: None)
out = nf.lines(state(5, [ship("A1.1", "t_archer", ammo=0), ship("A1.2", "t_archer", men=0),
                         ship("A1.3", "t_archer", routing=True), ship("A1.4", "t_archer", kind="inf")]), gd)
check("no line for: no ammunition, no men, routing, a land unit", out == [], out)
out = nf.lines(state(6, [ship("A1.1", "t_archer", ammo=5)]), gd)
check("the same ship gets its line once it has ammunition", out == ["o=A1.1,ammo,flaming,small_arm_flaming"], out)
out = nf.lines(state(7, [ship("A1.5", "t_art")]), gd)
check("an ammo table entry marked art gets no line", out == [], out)
out = nf.lines(state(8, [ship("A1.6", "t_archer")]), gd, released={"A1.6"})
check("a ship released by SEA gets no line", out == [], out)

# 5. no rain check: a rain marker does not stop the try (the game refuses fire arrows in rain by itself)
open(os.path.join(gd, "twai_rain.txt"), "w").close()
out = NF.NavFire(lambda s: None).lines(state(9, [ship("A1.1", "t_archer")]), gd)
check("twai_rain.txt is not read: the line is still sent", len(out) == 1, out)
os.remove(os.path.join(gd, "twai_rain.txt"))

# 6. general flaming switch off
open(os.path.join(gd, SG.FLAME_OFF_MARKER), "w").close()
cmd, lg = fake(gd)
out = nav(NV.tick(cmd, state(10, fleet())))
check("twai_flaming_off.txt: no ammo line", out == [], out)
os.remove(os.path.join(gd, SG.FLAME_OFF_MARKER))

# 7. switch off
NF.NAV2_ON = False
cmd, lg = fake(gd)
lines = NV.tick(cmd, state(10, fleet()))
check("switch NAV2_ON False: no ammo line and no NAV2 log", nav(lines) == [] and not [x for x in lg if "NAV2" in x],
      lines)
check("switch NAV2_ON False: the SEA orders are unchanged", len(lines) > 0, lines)
NF.NAV2_ON = True

# 8. other battle kinds: the hook is only in the naval path
cmd, lg = fake(gd)
cmd.tac.battle = {"kind": "field", "ai": "defender"}
check("a field battle with harbour ships does not reach the naval path", not NV.active(cmd, state(10, fleet())))

# 9. real DeI naval ammo table
p = SG.set_ammo_file(os.path.join(MOD_DATA, "twai_ammo_dei_naval.json"))
ent = SG.ammo_table().get("inv_missile_raider_iolei") or {}
out = NF.NavFire(lambda s: None).lines(state(1, [ship("A1.1", "inv_missile_raider_iolei")]), gd)
check("DeI naval table: an archer ship type has a flaming projectile", bool(p) and bool(ent.get("flaming")), ent)
check("DeI naval table: the line carries a flaming shot type", len(out) == 1 and out[0].endswith("flaming"), out)
SG.set_ammo_file(None)

print("RESULT nav2: %s (%d checks, %d failed)" % ("OK" if not fails else "FAILED", checks[0], len(fails)))
raise SystemExit(len(fails))
