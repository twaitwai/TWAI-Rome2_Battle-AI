"""test_twai_z18d.py - Z18d: unit and ship data by mod set (dei = TWAI + DeI, dei_naval = + Venator + Terrain effects
+ the owner's naval mod).

1. set choice from used_mods.txt (twai_unitset.choose): exact set, nearest set with a warning, default without
   used_mods.txt, warning for a pack the dump has never seen, old twai_units.json without a manifest.
2. scale maps (twai_units_build.ref_maps): identity on the reference set, rank order kept.
3. the bug Z18d fixes, replayed with the real data (lesson 5): Venator armour (100-865) made most units "heavy"
   (heavy arrows at armour 50) and swamped the matchup; with armour_ref/melee_ref the dei_naval decisions match dei.
4. ammunition table of the set (twai_siege.set_ammo_file), ship data (twai_ships_<SET>.json).
Parts 3 and 4 need the set files in the data folder (<TWAI_GAME>\\twai\\data); without them they are skipped.
Start: PYTHONPATH=. python3 test_twai_z18d.py   (other game folder: TWAI_GAME)"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import shutil
import tempfile

import twai_artillery as ART
import twai_paths as P
import twai_siege as SG
import twai_tactics as T
import twai_unitset as US
import twai_units_build as B

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
fails, skipped = [], []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def skip(name):
    print("SKIP  " + name)
    skipped.append(name)


# ---------------------------------------------------------------- 1. set choice
print("--- 1. set choice from used_mods.txt")
tmp = tempfile.mkdtemp()
data = os.path.join(tmp, "twai", "data")
os.makedirs(data)
_SAVED_DATA = os.environ.get("TWAI_DATA")
os.environ["TWAI_DATA"] = data   # temp game folder keeps its own data folder (else twai_mod\data wins)
DEI, VEN, TER, SZ = ("___divide_et_impera_010_part1.pack", "@DEI_Venator_Realistic_Combat_Overhaul.pack",
                     "Terrain effects.pack", "naval_battle_mod_szecutor.pack")
man = {"ref": "dei", "default": "dei_naval", "battle_pack_universe": [DEI, VEN, TER, SZ],
       "dumped": [DEI, VEN, TER, SZ, "TWAI_Claude_Rome2.pack", "MIs_tiny_city.pack", "___divide_et_impera_010_part9.pack"],
       "sets": {"dei": {"battle_packs": [DEI], "files": {"units": "u_d.json"}, "note": "dei", "maps": {}},
                "dei_naval": {"battle_packs": [VEN, TER, SZ, DEI], "files": {"units": "u_n.json", "ammo": "a_n.json"},
                              "note": "naval", "maps": {"armour": [[100, 0], [1000, 90]]}}}}
for f in ("u_d.json", "u_n.json", "a_n.json"):
    with open(os.path.join(data, f), "w") as fh:
        fh.write("{}")
with open(os.path.join(data, US.MANIFEST), "w") as fh:
    json.dump(man, fh)


def used(*mods, wd=True):
    txt = ('add_working_directory "C:/x/362473569";\n' if wd else "") + "\n".join('mod "%s";' % m for m in mods)
    with open(os.path.join(tmp, "used_mods.txt"), "w") as fh:
        fh.write(txt)   # the launcher writes no newline after the last line


used("TWAI_Claude_Rome2.pack", DEI, "___divide_et_impera_010_part9.pack")
ch = US.choose(tmp)
check("TWAI + DeI mods -> set dei, exact, no warning", (ch["set"], ch["exact"], ch["warn"]) == ("dei", True, []), ch)
used("TWAI_Claude_Rome2.pack", "MIs_tiny_city.pack", VEN, TER, SZ, DEI)
ch = US.choose(tmp)
check("DeI + naval mod + other mods (campaign packs ignored) -> dei_naval, exact",
      (ch["set"], ch["exact"], ch["warn"]) == ("dei_naval", True, []), ch)
check("dei_naval files: units and ammo of the set", sorted(ch["files"]) == ["ammo", "units"] and
      ch["files"]["units"].endswith("u_n.json"), ch["files"])
check("summary names the set", US.summary(ch).startswith("Unit data: dei_naval (naval)"), US.summary(ch))
used(SZ, VEN, DEI, TER)
ch = US.choose(tmp)
check("same battle packs in another order -> dei_naval with a note", ch["set"] == "dei_naval" and ch["exact"] and
      any("order" in w for w in ch["warn"]), ch)
used(VEN, TER, DEI)
ch = US.choose(tmp)
check("no set for these packs (today's NORMAL without the naval mod) -> default dei_naval with a warning",
      ch["set"] == "dei_naval" and not ch["exact"] and any("default set dei_naval" in w for w in ch["warn"]) and
      "(default)" in US.summary(ch), ch)
used(DEI, "new_mod.pack")
ch = US.choose(tmp)
check("pack the dump never saw -> warning to dump and build", ch["set"] == "dei" and
      any("new_mod.pack" in w and "twai_packdump" in w for w in ch["warn"]), ch["warn"])
os.remove(os.path.join(tmp, "used_mods.txt"))
ch = US.choose(tmp)
check("no used_mods.txt -> default set dei_naval, warning, '(default)'", ch["set"] == "dei_naval" and ch["warn"] and
      "(default)" in US.summary(ch), US.summary(ch))
os.remove(os.path.join(data, US.MANIFEST))
with open(os.path.join(data, "twai_units.json"), "w") as fh:
    fh.write("{}")
ch = US.choose(tmp)
check("no manifest -> old twai_units.json", ch["set"] is None and ch["files"].get("units", "").endswith("twai_units.json"), ch)
shutil.rmtree(tmp)
if _SAVED_DATA is None:
    del os.environ["TWAI_DATA"]
else:
    os.environ["TWAI_DATA"] = _SAVED_DATA

# ---------------------------------------------------------------- 2. scale maps
print("--- 2. scale maps")
ref = {"a": {"armour": 0}, "b": {"armour": 20}, "c": {"armour": 20}, "d": {"armour": 60}}
same = B.ref_maps(ref, ref)
check("reference set maps onto itself", all(abs(v - r) < 1e-9 for v, r in same["armour"]), same)
big = {"a": {"armour": 100}, "b": {"armour": 280}, "c": {"armour": 280}, "d": {"armour": 865}}
m = B.ref_maps(big, ref)["armour"]
check("rescaled set maps rank by rank (100->0, 280->20, 865->60)", [r for _v, r in m] == [0, 20, 60], m)
db = T.UnitDB(data={"x": {"armour": 572.5}, "y": {"armour": None}, "z": {}}, maps={"armour": m})
check("UnitDB adds armour_ref by interpolation (572.5 -> 40)", db.get("x").get("armour_ref") == 40.0, db.get("x"))
check("armour_ref falls back to raw armour / default", (T.UnitDB.armour_ref({"armour": 33}), T.UnitDB.armour_ref({}, 7))
      == (33, 7))

# ---------------------------------------------------------------- 3. real data: the bug and the fix
print("--- 3. real data dei vs dei_naval")
ch_files = {}
mpath = P.data_path(GAME, US.MANIFEST)
try:
    with open(mpath, encoding="utf-8") as fh:
        MAN = json.load(fh)
except (OSError, ValueError):
    MAN = None
if not MAN or not all(s in MAN.get("sets", {}) for s in ("dei", "dei_naval")):
    skip("no dei and dei_naval sets in %s" % mpath)
else:
    base = os.path.dirname(mpath)

    def load(name, maps=True):
        s = MAN["sets"][name]
        return T.UnitDB(os.path.join(base, s["files"]["units"]), maps=s["maps"] if maps else None, set_name=name,
                        set_note=s.get("note"), abil_path=os.path.join(base, s["files"]["abilities"]))

    DT, DN, DR = load("dei"), load("dei_naval"), load("dei_naval", maps=False)
    h_t, h_n = DT.get("Rom_Hastati"), DN.get("Rom_Hastati")
    check("dei_naval is Venator's scale (Hastati armour 20 -> 280, damage 22 -> 116)",
          (h_t["armour"], h_n["armour"], h_t["weapon"]["damage"], h_n["weapon"]["damage"]) == (20, 280, 22, 116),
          (h_t["armour"], h_n["armour"]))
    check("dei maps are the identity (armour_ref = armour for every unit)",
          all(d.get("armour_ref") == d.get("armour") for d in DT.data.values() if d.get("armour") is not None))
    heavy_raw = sum(1 for d in DN.data.values() if (d.get("armour") or 0) >= ART.AMMO_HEAVY_ARMOUR)
    heavy_ref = sum(1 for d in DN.data.values() if DN.armour_ref(d) >= ART.AMMO_HEAVY_ARMOUR)
    heavy_t = sum(1 for d in DT.data.values() if (d.get("armour") or 0) >= ART.AMMO_HEAVY_ARMOUR)
    check("old code: raw Venator armour makes most units 'heavy' (bug): %d of %d" % (heavy_raw, len(DN.data)),
          heavy_raw > 0.8 * len(DN.data), heavy_raw)
    check("armour_ref: about as many heavy units as in dei (+-50 %%): %d vs %d" % (heavy_ref, heavy_t),
          0.5 * heavy_t <= heavy_ref <= 1.5 * heavy_t, (heavy_ref, heavy_t))
    diff = [abs(DN.armour_ref(DN.data[k]) - DT.data[k]["armour"]) for k in DT.data
            if DT.data[k].get("armour") is not None and k in DN.data]
    check("armour_ref of a unit stays near its DeI armour (median diff <= 5)", sorted(diff)[len(diff) // 2] <= 5,
          sorted(diff)[len(diff) // 2])

    # Venator leaves the vanilla armour and weapon keys (bronze, mail, rome_hoplite_sword ...) unscaled: about 966
    # units keep DeI numbers in dei_naval (Socii Extraordinarii armour 60 among Venator's 100-865), so they really are
    # weak there and their armour_ref is low. The tests below use units Venator rescales.
    soc = DN.get("Aux_Ita_Socii_Extraordinarii")
    check("Venator gap: Socii Extraordinarii keep DeI armour 60 -> armour_ref below 10 (really weak in dei_naval)",
          soc.get("armour") == 60 and soc.get("armour_ref") < 10, soc.get("armour_ref"))
    # heavy arrows: Armenian archers against late cataphracts (DeI armour 56, Venator 865) and Alani axemen (15/235)
    TYPES = {"A1.2": ("Rom_Hastati_Early_Allied", "inf"), "A1.7": ("3c_Aux_Armenian_Archers", "ranged"),
             "E1.1": ("Par_Late_Cataphract", "cav"), "E1.2": ("3c_Ala_Alani_Axemen", "inf")}

    def scene(pos):
        us = [{"id": k, "side": k[0], "type": TYPES[k][0], "kind": TYPES[k][1], "x": float(x), "z": float(z),
               "bearing": 0.0, "men": 150, "routing": False, "moving": False, "visible": True, "ammo": None,
               "general": False, "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False,
               "ctl": True, "spear": False} for k, (x, z) in pos.items()]
        return {"tick": 0, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}

    def ammo_for(db, ammo_file, target):
        SG.set_ammo_file(ammo_file)
        t = T.Tactician(db)
        t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
        t.plan = {"intent": "x", "posture": "defend"}
        t.roles = {"A1.2": "line1", "A1.7": "missile"}
        t.phase, t.phase_since, t.game_dir = "deploy", 0, None
        t.gabil.avail, t.gabil.known = {}, True
        st = scene({"A1.2": (0, -40), "A1.7": (0, -60), "E1.1": (0, 60), "E1.2": (20, 60)})   # both within 137 m
        g = [{"name": "x", "units": ["A1.7"], "task": "attack", "target": target}]
        return [l for l in ART.Ammo().lines(t, st, g, {}) if ",ammo," in l]

    an = os.path.join(base, MAN["sets"]["dei_naval"]["files"]["ammo"])
    at = os.path.join(base, MAN["sets"]["dei"]["files"]["ammo"])
    heavy = ["o=A1.7,ammo,flaming,small_arm_heavy"]
    check("dei: heavy arrows at the armoured target (DeI 56)", ammo_for(DT, at, "E1.1") == heavy)
    check("dei: default at the light target (DeI 15)", ammo_for(DT, at, "E1.2") == [])
    check("dei_naval without maps: heavy arrows even at the light target (the bug, Venator armour %d)" %
          DR.get("3c_Ala_Alani_Axemen")["armour"], ammo_for(DR, an, "E1.2") == heavy)
    check("dei_naval with maps: heavy at the armoured target", ammo_for(DN, an, "E1.1") == heavy)
    check("dei_naval with maps: default at the light target", ammo_for(DN, an, "E1.2") == [])

    # matchup: own Hastati against several enemies; the order of the scores must be the same in dei and dei_naval
    foes = ["Par_Late_Cataphract", "3c_Ala_Alani_Axemen", "Gre_Hoplites", "Rom_Equites", "Per_Pike"]

    def scores(db):
        a = {"type": "Rom_Hastati", "men": 120}
        return [T.matchup(db, a, db.role_of(a), {"type": f, "men": 120}, db.role_of({"type": f})) for f in foes]

    st_, sn, sr = scores(DT), scores(DN), scores(DR)
    rank = lambda xs: sorted(range(len(xs)), key=lambda i: xs[i])  # noqa
    check("matchup dei_naval (maps) within 3 points of dei for every foe", all(abs(a - b) <= 3 for a, b in zip(st_, sn)),
          list(zip([round(x, 1) for x in st_], [round(x, 1) for x in sn])))
    check("matchup dei_naval without maps is far off (the bug: > 10 points somewhere)",
          max(abs(a - b) for a, b in zip(st_, sr)) > 10, list(zip(st_, sr)))
    check("matchup ranking of the foes the same in dei and dei_naval", rank(st_) == rank(sn), (rank(st_), rank(sn)))

    # briefing line
    t = T.Tactician(DN)
    check("briefing names the mod set", t.db.set_name == "dei_naval" and "Venator" in (t.db.set_note or ""))

    # ---------------------------------------------------------------- 4. ammunition and ships of the set
    print("--- 4. ammunition and ship data of the set")
    SG.set_ammo_file(at)
    r_t = ART.proj_table().get("arrow_polybolos", [None])[0]
    SG.set_ammo_file(an)
    r_n = ART.proj_table().get("arrow_polybolos", [None])[0]
    check("set_ammo_file switches the table (polybolos range dei 300, dei_naval 280)", (r_t, r_n) == (300, 280), (r_t, r_n))
    check("dei_naval keeps the units part (flaming projectiles of the Armenian archers)",
          SG.flaming_projectile("3c_Aux_Armenian_Archers")[0] is not None)
    SG.set_ammo_file(None)
    check("set_ammo_file(None): back to twai_ammo.json next to the code", ART.proj_table().get("arrow_polybolos", [0])[0] == 300)
    SHIP = {"dei": (4.5, 1.5, 8.0, 600), "dei_naval": (3.05, 0.225, 6.0, 1386)}   # trireme: DeI / naval mod 07.11.
    for name in ("dei", "dei_naval"):
        with open(os.path.join(base, MAN["sets"][name]["files"]["ships"]), encoding="utf-8") as fh:
            S = json.load(fh)
        sh = S["ships"]
        three = next(v for v in sh.values() if v["entity"] == "greek_three")
        check("%s: 1127 naval units with ship values" % name, len(sh) == 1127, len(sh))
        check("%s: every ship has speed, turn, hit points and a category" % name,
              all(v["speed"] and v["turn"] and v["hp"] and v["category"] for v in sh.values()))
        check("%s: trireme (greek_three) speed/accel/turn/hp %s, Row Hard x1.25" % (name, SHIP[name]),
              (three["speed"], three["accel"], three["turn"], three["hp"]) == SHIP[name] and
              three["row_hard"][0]["speed_mult"] == 1.25, three)
        check("%s: ramming heavy -> light 800, light -> heavy 300, fire chance light very_high 0.1" % name,
              (S["ramming"]["heavy_ship"]["light_ship"], S["ramming"]["light_ship"]["heavy_ship"],
               S["fire"]["light_ship"]["very_high"]) == (800, 300, 0.1))
    check("dei_naval crews have Venator's javelin range (65 m, DeI 85 m)", three["crew"]["range"] == 65, three["crew"])

print()
print("RESULT z18d: %s (%d errors, %d skipped)" % ("OK" if not fails else "ERRORS", len(fails), len(skipped)))
for f in fails:
    print("  FAIL", f)
raise SystemExit(1 if fails else 0)
