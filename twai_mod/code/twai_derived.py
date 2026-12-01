# -*- coding: utf-8 -*-
"""twai_derived.py - REL2 (2026-11-29): the data TWAI derives from the player's own game and mod packs.

Owner decision 29.11.: TWAI ships no values derived from DeI or the game. Every such file is built on the player's PC
(again whenever the mod list changes: AB1, twai_autobuild.py) from the packs he has installed:
  - twai_units_<SET>.json, twai_abilities_<SET>.json, twai_general_effects_<SET>.json, twai_ships_<SET>.json:
    twai_units_build.py (unchanged),
  - twai_ammo_<SET>.json: ammo_table(db) here. Z13x rule: every missile unit type (land_units.primary_missile_weapon,
    artillery via land_units.engine -> battlefield_engines.missile_weapon) gets its default projectile "d" and one
    alternative per kind (flaming, whistling, heavy, poison, explosive) from missile_weapons_to_projectiles, taken
    from EVERY table file of the packs (no file override: the shipped twai_ammo.json of 07.11. was made that way,
    a build on the dei packs gives it back except 4 javelin units that DeI changed since); "shots" and "proj" from
    the projectiles table. A base file (--ammo, the old twai_ammo.json) only fills what the packs lack,
  - twai_building_cats.json (data folder): battlefield_buildings key -> category (twai_stadt.categories), merged
    into the file at every set build,
  - twai_mauer_objekte.zip (data folder): wall, tower and gate models of the game packs (twai_mapdump.py --walls,
    WALL_WORDS below), read by twai_siege.wall_doors; missing zip = no wall doors (handled there),
  - twai_karten (twai_mapdump.py) and the reference scale maps (AB1 template twai_unitsets_template.json).
DERIVED_* below is the one list of these names; twai_release.py leaves every match out of the player ZIP and aborts
when one is still in it.
"""
import fnmatch
import glob
import json
import os

REL2_ON = True   # switch: False = the old way (ammo only from a base twai_ammo.json, categories from the code folder)

CATS = "twai_building_cats.json"
WALL_ZIP = "twai_mauer_objekte.zip"
TEMPLATE = "twai_unitsets_template.json"

AMMO_KIND = {"small_arm_flaming": "flaming", "artillery_flammable": "flaming", "small_arm_whistling": "whistling",
             "small_arm_heavy": "heavy", "small_arm_poison": "poison", "artillery_poison": "poison",
             "artillery_explosive": "explosive"}
WALL_WORDS = ("wall", "fort", "tower", "gate", "siege", "barricade")   # model folder words of the wall zip
WALL_PACKS = ("models2.pack", "models2_rome2.pack")                    # game packs with the building models

# names of derived data: file name patterns (lower case) and folder names anywhere in the path
DERIVED_NAMES = ("twai_units*.json", "twai_abilities*.json", "twai_ammo*.json", "twai_general_effects*.json",
                 "twai_ships*.json", "twai_building_cats*.json", "twai_unitsets.json", "twai_ground_effects*.json",
                 "twai_deployables*.json",   # DPL2: stance bundles and deployable values from the campaign tables
                 "twai_autobuild_state.json", "twai_unitload_state.json", "twai_autobuild_log.txt",
                 "twai_mauer_objekte*.zip", "twai_karten*.zip", "twai_packindex*.txt", "twai_scripts.zip")
DERIVED_DIRS = ("twai_karten", "twai_maps", "twai_packdump")
DERIVED_KEEP = ("schema_rom2.ron", TEMPLATE)   # RPFM schema (table layouts, no game values); the data-free template


def is_derived(rel):
    """True for a path (repo or zip relative, slash or backslash) whose name is derived game or mod data."""
    parts = rel.replace("\\", "/").lower().split("/")
    if parts[-1] in DERIVED_KEEP:
        return False
    return any(d in parts[:-1] for d in DERIVED_DIRS) or any(fnmatch.fnmatchcase(parts[-1], g) for g in DERIVED_NAMES)


def all_rows(db, table):
    """Rows of every table file of db.packs (no file override, duplicates once): the Z13x junction rule."""
    from twai_db import read_table
    if not table.endswith("_tables"):
        table += "_tables"
    out, seen = [], set()
    for p in db.packs:
        for f in sorted(glob.glob(os.path.join(db.dump, p, "db", table, "*"))):
            try:
                with open(f, "rb") as fh:
                    _v, rows = read_table(fh.read(), table, db.schema)
            except Exception as e:  # noqa
                db.errors.append(str(e))
                continue
            for r in rows:
                k = json.dumps(r, sort_keys=True, default=str)
                if k not in seen:
                    seen.add(k)
                    out.append(r)
    return out


def ammo_table(db, base=None):
    """twai_ammo_<SET>.json content from the packs of db: {_note, units, shots, proj}; base fills the gaps."""
    base = base or {}
    lu, mw, pr = db.index("land_units"), db.index("missile_weapons"), db.index("projectiles")
    be = db.index("battlefield_engines")
    alts = {}
    for r in all_rows(db, "missile_weapons_to_projectiles"):
        alts.setdefault(r.get("missile_weapon"), []).append(r.get("projectile"))
    units = {}
    for m in db.rows("main_units"):
        l = lu.get(m.get("land_unit"))
        if not l:
            continue
        w, art = l.get("primary_missile_weapon"), False
        if (not w or w == "none") and l.get("engine"):
            w, art = (be.get(l["engine"]) or {}).get("missile_weapon"), True
        if not w or w == "none" or w not in mw:
            continue
        d = mw[w].get("default_projectile")
        u = {"d": d}
        if art:
            u["art"] = 1
        for p in alts.get(w, []):
            k = AMMO_KIND.get((pr.get(p) or {}).get("shot_type"))
            if p != d and k and k not in u:
                u[k] = p
        units[m["unit"]] = u
    shots = {k: r.get("shot_type") for k, r in pr.items() if r.get("shot_type")}
    proj = {k: [r.get("effective_range"), r.get("minimum_range"), r.get("damage"), r.get("ap_damage"),
                r.get("bonus_v_infantry"), 1 if r.get("can_damage_buildings") else 0] for k, r in pr.items()}
    for part, mine in (("units", units), ("shots", shots), ("proj", proj)):
        for k, v in (base.get(part) or {}).items():
            mine.setdefault(k, v)
    return {"_note": "REL2: built on this PC from the active packs (twai_derived.ammo_table, Z13x rule): d = default "
                     "projectile, flaming/whistling/heavy/poison/explosive = alternative ammunition, art = artillery; "
                     "shots = projectile -> shot type; proj = projectile -> [effective_range, minimum_range, damage, "
                     "ap_damage, bonus_v_infantry, can_damage_buildings].",
            "units": units, "shots": shots, "proj": proj}


def building_cats(db):
    """battlefield_buildings key -> category of the packs of db (the normal merge, as twai_building_cats.json)."""
    return {r["key"]: r.get("category") for r in db.rows("battlefield_buildings") if r.get("key")}


def write_building_cats(db, out_dir, write_json):
    """Merges this build's categories into <out_dir>/twai_building_cats.json (this build wins). Returns the count."""
    new = building_cats(db)
    if not new:
        return 0
    path = os.path.join(out_dir, CATS)
    try:
        with open(path, "r", encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = {}
    old = old if isinstance(old, dict) else {}
    old.update(new)
    write_json(path, dict(sorted(old.items())), compact=False)
    return len(new)


def cats_paths(code_dir):
    """Where twai_stadt looks for the categories: the data folder (built on this PC) first, then the code folder."""
    out = []
    try:
        import twai_paths as P
        g = P.game_dir()
        if g:
            out.append(P.data_path(g, CATS))
    except Exception:  # noqa
        pass
    out.append(os.path.join(code_dir, CATS))
    return out


def wall_wanted(path):
    """A file of the wall zip: rigidmodels/buildings/<key>/..._tech.cs2.parsed or ..._zone_tech.xml of a wall,
    tower, gate, fort, siege or barricade model."""
    low = path.replace("\\", "/").lower()
    parts = low.split("/")
    if len(parts) < 4 or parts[0] != "rigidmodels" or parts[1] != "buildings":
        return False
    if not (low.endswith("_tech.cs2.parsed") or low.endswith("_zone_tech.xml")):
        return False
    return any(w in parts[2] for w in WALL_WORDS)


def load_template(code_dir):
    """The data-free manifest template (set definitions = pack names only), {} when missing or broken."""
    try:
        with open(os.path.join(code_dir, TEMPLATE), "r", encoding="utf-8") as f:
            t = json.load(f)
        return t if isinstance(t, dict) else {}
    except (OSError, ValueError):
        return {}
