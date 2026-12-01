"""test_twai_grd2.py - GRD2: every ground effect of the active load order carried and applied (twai_groundall.py,
twai_mapfiles.ground_effects, twai_groundfx). A fake game folder with the vanilla and DeI table files of testdata/tr0
plus a fixture pack written here (bonus vs cavalry and a missile nerf in forest, a melee nerf in shallow water, an
unknown stat, a grouped row, kv ground rules). Checks on the installed game run only when the game folder is found.
Start: python twai_dev\\tests\\test_twai_grd2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import shutil
import struct
import tempfile

import twai_db as TD
import twai_groundall as GA
import twai_groundfx as GX
import twai_mapfiles as M
import twai_paths as P
import twai_tactics as T
import twai_terrainmap as TM

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "testdata", "tr0")
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------------------------------------------------------
# packs and tables
def write_pack(path, files, ptype):
    names = sorted(files)
    idx = b"".join(struct.pack("<I", len(files[n])) + n.encode("latin-1") + b"\0" for n in names)
    with open(path, "wb") as f:
        f.write(b"PFH4" + struct.pack("<6I", ptype, 0, 0, len(names), len(idx), 0) + idx)
        for n in names:
            f.write(files[n])


def db_files(pack):
    out = {}
    root = os.path.join(FIX, "db", pack)
    for t in os.listdir(root):
        for fn in os.listdir(os.path.join(root, t)):
            with open(os.path.join(root, t, fn), "rb") as f:
                out["db\\%s\\%s" % (t, fn)] = f.read()
    return out


def s8(s):
    b = s.encode("utf-8")
    return struct.pack("<H", len(b)) + b


def table(version, rows):
    return TD.VER_MARK + struct.pack("<I", version) + b"\x01" + struct.pack("<I", len(rows)) + b"".join(rows)


def stat_v1(stat, ground, mult):
    return s8(stat) + s8(ground) + struct.pack("<f", mult)


def stat_v4(stat, ground, mult, group):
    return s8(stat) + s8(ground) + struct.pack("<f", mult) + (b"\x01" + s8(group) if group else b"\x00")


FX_STATS = [("stat_bonus_vs_cavalry", "forest", 1.5), ("stat_accuracy", "forest", 0.5),
            ("stat_missile_damage", "forest", 0.5), ("stat_missile_block_chance", "forest", 1.5),
            ("stat_melee_attack", "shallow_water", 0.6), ("stat_melee_defence", "shallow_water", 0.6),
            ("stat_fixture_unknown", "mud", 0.5), ("stat_bonus_vs_infantry", "sand", 3.0)]
FX_KV = [("projectile_environment_forest_multiplier", 0.3), ("missile_target_in_cover_penalty", 0.2),
         ("melee_hit_chance_min", 0.1)]
fx_files = {
    "db\\ground_type_to_stat_effects_tables\\grd2_fx": table(1, [stat_v1(*r) for r in FX_STATS]),
    "db\\ground_type_to_stat_effects_tables\\grd2_fx_group": table(4, [stat_v4("stat_melee_attack", "forest", 1.2,
                                                                               "light_inf")]),
    "db\\_kv_rules_tables\\grd2_fx": table(0, [s8(k) + struct.pack("<f", v) for k, v in FX_KV])}

SCHEMA = TD.load_schema(M.schema_path())
tmp = tempfile.mkdtemp(prefix="grd2_")
game = os.path.join(tmp, "game")
ws = os.path.join(tmp, "ws")
for d in (os.path.join(game, "data"), os.path.join(ws, "dei"), os.path.join(ws, "fx")):
    os.makedirs(d)
write_pack(os.path.join(game, "data", "data.pack"), db_files("data.pack"), 1)
write_pack(os.path.join(ws, "dei", "dei_part1.pack"), db_files("___divide_et_impera_010_part1.pack"), 3)
write_pack(os.path.join(ws, "fx", "grd2_fx.pack"), fx_files, 3)


def used(mods):
    with open(os.path.join(game, "used_mods.txt"), "w", encoding="utf-8") as f:
        f.write('add_working_directory "%s";\nadd_working_directory "%s";\n' % (os.path.join(ws, "dei"),
                                                                              os.path.join(ws, "fx")))
        f.write("".join('mod "%s";\n' % m for m in mods))


# ---------------------------------------------------------------------------------------------------------------
# tactician with a fake terrain: x < 0 forest, 0 <= x < 100 shallow water, 100 <= x < 200 mud, 200 <= x < 300 sand,
# else grass
class FakeBT:
    def features(self):
        return True

    def ground(self, x, z):
        return ("forest" if x < 0 else "shallow_water" if x < 100 else "mud" if x < 200 else "sand" if x < 300
                else "grass")


def tactician(eff, logs):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
    t.gabil.avail = {}
    t.gabil.known = True
    t._tr1_eff = eff
    t.tr1 = FakeBT()
    return t


def unit(uid, typ, x, men=150):
    return {"id": uid, "side": uid[0], "type": typ, "kind": "inf", "x": float(x), "z": 0.0, "men": men, "alt": None,
            "bearing": 0.0, "routing": False, "moving": False, "visible": True, "width": 30.0}


ARCH, SPEAR, CAV, INF = "3c_Aux_Archers", "Rom_Hastati_Early_Allied", "Gre_Royal_Cav", "Rom_Principes_Early_Allied"
GRASS, FOREST, WATER, MUD, SAND = 500.0, -50.0, 50.0, 150.0, 250.0


def with_off(fn):
    GA.GRD2_ON = False
    try:
        return fn()
    finally:
        GA.GRD2_ON = True


# ---------------------------------------------------------------------------------------------------------------
# 1 to 7: reading the fixture load order
M._EFFECTS.clear()
used(["grd2_fx.pack", "dei_part1.pack"])
e = M.ground_effects(game, cache_file=None, schema=SCHEMA)
fst = e["stat"].get("forest") or {}
check("fixture first: forest speed of DeI 0.7, bonus vs cavalry 1.5, accuracy and missile damage 0.5 carried",
      abs(fst.get("stat_speed", 0) - 0.7) < 1e-6 and abs(fst.get("stat_bonus_vs_cavalry", 0) - 1.5) < 1e-6
      and abs(fst.get("stat_accuracy", 0) - 0.5) < 1e-6 and abs(fst.get("stat_missile_damage", 0) - 0.5) < 1e-6, fst)
check("shallow water melee nerf (attack, defence 0.6) and the unknown stat on mud are kept",
      abs(e["stat"]["shallow_water"].get("stat_melee_attack", 0) - 0.6) < 1e-6
      and abs(e["stat"]["mud"].get("stat_fixture_unknown", 0) - 0.5) < 1e-6, e["stat"].get("mud"))
check("grouped row goes to stat_group (light_inf), not into the rows for all units",
      abs(e["stat_group"].get("light_inf", {}).get("forest", {}).get("stat_melee_attack", 0) - 1.2) < 1e-6
      and "stat_melee_attack" not in fst and e["fmt"] == GA.EFFECTS_FMT, (e.get("stat_group"), e.get("fmt")))
check("kv ground rules carried (forest projectile 0.3, cover penalty 0.2), unrelated kv key left out",
      e["env"].get("projectile_environment_forest_multiplier") is not None
      and abs(e["env"]["projectile_environment_forest_multiplier"] - 0.3) < 1e-6
      and "missile_target_in_cover_penalty" in e["env"] and "melee_hit_chance_min" not in e["env"], e.get("env"))
check("immune attributes of ground_types carried (forest all_ranks_fire of the vanilla table)",
      e["immune"].get("forest") == "all_ranks_fire", e.get("immune"))
ls = GA.lines(e)
check("log: GRD2 line names forest stat_bonus_vs_cavalry 1.5 (all) and the group row (light_inf)",
      ls[0].startswith("GRD2: ground effects:") and "forest stat_bonus_vs_cavalry 1.5 (all)" in ls[0]
      and "forest stat_melee_attack 1.2 (light_inf)" in ls[0], ls[0][:300])
check("log: unknown stat kept and logged once as outside the matchup math",
      any("outside the matchup math" in s and "stat_fixture_unknown (mud)" in s for s in ls), ls)

# 8 to 15: applying
logs = []
tac = tactician(e, logs)
GA.log_once(tac, e)
GA.log_once(tac, e)
check("log_once writes the GRD2 lines once per battle",
      sum(1 for s in logs if s.startswith("GRD2: ground effects:")) == 1, logs)
sp_f, cav_g = unit("A1.1", SPEAR, FOREST), unit("E1.1", CAV, GRASS)
check("bonus vs cavalry in forest applied: spear in forest gains against cavalry on grass",
      GX.delta(tac, sp_f, cav_g) > 0.5, GX.delta(tac, sp_f, cav_g))
ar_f, ar_g, inf_g = unit("A1.2", ARCH, FOREST), unit("A1.3", ARCH, GRASS), unit("E1.2", INF, GRASS)
d_on = GX.delta(tac, ar_f, inf_g)
d_off = with_off(lambda: GX.delta(tac, ar_f, inf_g))
check("missile nerf in forest: archer in forest loses points (missile side), switch off: 0.0 as before GRD2",
      d_on < -3.0 and d_off == 0.0, (d_on, d_off))
uf = GX.unit_factor(tac, ar_f)
check("forecast power: archer in forest has unit factor under 1 (accuracy x missile damage 0.25)",
      0.0 < uf < 0.8 and with_off(lambda: GX.unit_factor(tac, ar_f)) == 1.0, uf)
sp_ff = unit("E1.3", SPEAR, FOREST)
check("missile block chance in forest: archer on grass shooting at a spear in forest loses points",
      GX.delta(tac, ar_g, sp_ff) < -0.5 and GX.delta(tac, ar_g, unit("E1.4", SPEAR, GRASS)) == 0.0,
      GX.delta(tac, ar_g, sp_ff))
in_w, in_g = unit("A1.4", INF, WATER), unit("E1.5", INF, GRASS)
check("shallow water melee nerf: foot in the ford loses against the same foot on grass, unit factor under 1",
      GX.delta(tac, in_w, in_g) < -3.0 and GX.unit_factor(tac, in_w) < 0.9,
      (GX.delta(tac, in_w, in_g), GX.unit_factor(tac, in_w)))
check("unknown stat alone (mud) changes nothing in the math", GX.delta(tac, unit("A1.5", INF, MUD), in_g) == 0.0,
      GX.delta(tac, unit("A1.5", INF, MUD), in_g))
cav_s = unit("A1.6", CAV, SAND)
check("bonus vs infantry on sand (new in GRD2) helps the rider against foot; switch off: 0.0",
      GX.delta(tac, cav_s, in_g) > 0.5 and with_off(lambda: GX.delta(tac, cav_s, in_g)) == 0.0,
      GX.delta(tac, cav_s, in_g))
eg = dict(e, unit_group={SPEAR: "light_inf"}, immune={"shallow_water": "hide_forest"})
m_sp, m_ar = GA.unit_mults(eg, "forest", DB.get(SPEAR)), GA.unit_mults(eg, "forest", DB.get(ARCH))
m_imm = GA.unit_mults(eg, "shallow_water", DB.get(SPEAR))
check("stat group: the group's forest melee attack 1.2 only for its units; immune unit keeps no penalty in the ford",
      abs(m_sp.get("stat_melee_attack", 0) - 1.2) < 1e-6 and "stat_melee_attack" not in m_ar and m_imm == {}
      and GA.speed_ok(eg, "shallow_water", DB.get(SPEAR), 0.65) == 1.0
      and GA.speed_ok(eg, "shallow_water", DB.get(ARCH), 0.65) == 0.65, (m_sp, m_ar, m_imm))

# 16 to 17: vanilla-like rows give the same numbers as before GRD2
M._EFFECTS.clear()
used(["dei_part1.pack"])
ev = M.ground_effects(game, cache_file=None, schema=SCHEMA)
tv = tactician(ev, [])
pairs = [(unit("A1.7", ARCH, FOREST), unit("E1.6", INF, GRASS)), (unit("A1.8", SPEAR, WATER), unit("E1.7", CAV, FOREST)),
         (unit("A1.9", CAV, SAND), unit("E1.8", ARCH, MUD))]
on = [(GX.delta(tv, a, b), GX.unit_factor(tv, a), GX.path_speed(tv, a, (b["x"], b["z"]))) for a, b in pairs]
off = with_off(lambda: [(GX.delta(tv, a, b), GX.unit_factor(tv, a), GX.path_speed(tv, a, (b["x"], b["z"])))
                        for a, b in pairs])
check("DeI rows (speed only): delta, unit factor and path speed equal with the switch on and off", on == off,
      (on, off))
check("DeI rows: no combat stat, no group, forest speed 0.7", set(k for g in ev["stat"].values() for k in g)
      == {"stat_speed"} and not ev["stat_group"] and abs(M.ground_factor(ev, "forest") - 0.7) < 1e-6, ev["stat"])

# 18 to 20: rebuild when the mod list changes, cache format
cache = os.path.join(tmp, "effects.json")
M._EFFECTS.clear()
used(["grd2_fx.pack", "dei_part1.pack"])
e1 = M.ground_effects(game, cache_file=cache, schema=SCHEMA)
M._EFFECTS.clear()
e2 = M.ground_effects(game, cache_file=cache, schema=SCHEMA)
used(["dei_part1.pack"])
e3 = M.ground_effects(game, cache_file=cache, schema=SCHEMA)
check("mod list change: memory and file cache read again (fixture bonus gone), unchanged list reused",
      not e1["cached"] and e2["cached"] and not e3["cached"]
      and "stat_bonus_vs_cavalry" not in (e3["stat"].get("forest") or {}), (e1["cached"], e2["cached"], e3["cached"]))
with open(cache, "r", encoding="utf-8") as f:
    old = json.load(f)
old.pop("fmt", None)
for k in ("env", "immune", "stat_group", "unit_group", "groups"):
    old.pop(k, None)
with open(cache, "w", encoding="utf-8") as f:
    json.dump(old, f)
M._EFFECTS.clear()
e4 = M.ground_effects(game, cache_file=cache, schema=SCHEMA)
check("cache file of the old format (before GRD2, same mods) is read again, not used stale",
      not e4["cached"] and e4.get("fmt") == GA.EFFECTS_FMT and "immune" in e4, (e4["cached"], e4.get("fmt")))

# 21 to 22: switch off and errors
GA.GRD2_ON = False
M._EFFECTS.clear()
used(["grd2_fx.pack", "dei_part1.pack"])
eo = M.ground_effects(game, cache_file=None, schema=SCHEMA)
GA.GRD2_ON = True
check("switch off: the old structure (no fmt, env, stat_group), grouped row folded in as before",
      "fmt" not in eo and "env" not in eo and "stat_group" not in eo
      and "stat_melee_attack" in (eo["stat"].get("forest") or {}), sorted(eo))
bad = GA.extend({}, {"ground_type_to_stat_effects": [{"affected_group": "g"}]}, [], SCHEMA)
check("broken rows: no exception, the error is kept for the log", "grd2_error" in bad
      and any("reading error" in s for s in GA.lines(bad)), bad)
M._EFFECTS.clear()
shutil.rmtree(tmp, ignore_errors=True)

# 23: the installed game (skipped without it)
real = P.game_dir()
if real and os.path.isdir(os.path.join(real, "data")) and M.active_db_packs(real):
    er = M.ground_effects(real, cache_file=None)
    check("installed game: GRD2 format, forest speed known, kv ground rules read",
          er and er.get("fmt") == GA.EFFECTS_FMT and M.ground_factor(er, "forest") < 1.0
          and "projectile_environment_forest_multiplier" in (er.get("env") or {}),
          er and (er.get("fmt"), er.get("env")))
    M._EFFECTS.clear()
else:
    print("SKIP  installed game not found")

print("RESULT: %s" % ("OK (%d)" % 0 if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
