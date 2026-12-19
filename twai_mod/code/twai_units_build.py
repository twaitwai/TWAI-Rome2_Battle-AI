"""twai_units_build.py - builds twai_units.json and twai_abilities.json from the tables of the game and DeI (Z18d: per mod set, with ships).

Workshop tool. Input: folder written by twai_packdump.py (packs as subfolders). Output:
  twai_units.json      key = unit key from main_units (the way the bridge reports it as type)
  twai_abilities.json  key = ability (unit_abilities), with name, effect, duration, target

Start:
    python twai_units_build.py --dump <twai_packdump> --schema schema_rom2.ron --packs ___divide_et_impera_010_part1.pack data.pack

Z18d (mod sets): one set of files per mod set plus the manifest twai_unitsets.json, chosen at battle start by
twai_general2.py from used_mods.txt:
    python twai_units_build.py --dump <twai_packdump> --schema schema_rom2.ron --set dei --used-mods <game>/used_mods.txt
        --ammo twai_ammo.json --out <twai>/twai_mod/data
  writes twai_units_dei.json, twai_abilities_dei.json, twai_general_effects_dei.json, twai_ships_dei.json,
  twai_ammo_dei.json. Build the reference set (--ref, default dei = TWAI + DeI) first: the other sets get scale maps
  to it. Variants (Plan_TWAI_Rest section 0): dei_naval (default, --default dei_naval), dei, vanilla.
  On the PC: twai_units_build.bat <NAME> (twai_packdump and schema_rom2.ron lie in twai_dev\\data).
REL2 (2026-11-29): the ammo table is built from the packs (twai_derived.ammo_table; --ammo is only a base that fills
gaps) and twai_building_cats.json is merged into --out at every set build. A set built without the reference set has
no scale maps: TWAI then uses the raw values (twai_unitset.add_ref_values).
"""

from twai_unitq import read_json_or   # P2b T17 M6
import argparse
import json
import re

import twai_derived as D   # REL2: ammo table and building categories from the packs
from twai_dbmerge import DB

ROLE_BY_CLASS = {
    "inf_mel": "melee_inf", "inf_spr": "spear_inf", "inf_pik": "pike_inf", "inf_mis": "missile_inf",
    "cav_shk": "shock_cav", "cav_mel": "melee_cav", "cav_mis": "missile_cav", "com": "general",
    "elph": "elephant", "chariot": "chariot", "art_fld": "artillery", "art_fix": "artillery",
    "art_siege": "artillery",   # ATTFIX1: Attila onagers and siege catapults (36 vanilla, 67 MK1212 units)
    "spcl": "special", "cav_supply": "supply",
}


def clean(txt):
    """Game text without colour codes. 'Name||Description' -> (name, description)."""
    if not txt:
        return None, None
    txt = re.sub(r"\[\[/?[a-z]+(:[^\]]*)?\]\]", "", txt)
    if "||" in txt:
        a, b = txt.split("||", 1)
        return a.strip(), " ".join(b.split())
    return None, " ".join(txt.split())


def build(db):
    lu = db.index("land_units")
    mu = db.rows("main_units")
    mw = db.index("melee_weapons")
    miss = db.index("missile_weapons")
    proj = db.index("projectiles")
    ent = db.index("battle_entities")
    mounts = db.index("mounts")
    arm = db.index("unit_armour_types")
    shields = db.index("unit_shield_types")
    spc = db.index("unit_spacings")   # DP1: file spacing per man (not in BATTLE_TABLES: pack detection unchanged)
    attrs = db.group("unit_attributes_to_groups_junctions", "attribute_group")
    ab_of = db.group("land_units_to_unit_abilites_junctions", "land_unit")
    ua = db.index("unit_abilities")
    usa = db.index("unit_special_abilities")
    phases_of = db.group("special_ability_to_special_ability_phase_junctions", "special_ability")
    phase = db.index("special_ability_phases", "id")
    stat_of = db.group("special_ability_phase_stat_effects", "phase")

    # --- Abilities
    abilities = {}
    for k, a in ua.items():
        name, desc = clean(db.text("unit_abilities_tooltip_text_" + k) or db.text("unit_abilities_onscreen_name_" + k))
        s = usa.get(k, {})
        effects = []
        for pj in sorted(phases_of.get(k, []), key=lambda r: r.get("order", 0)):
            ph = phase.get(pj["phase"], {})
            effects.append({"phase": pj["phase"], "duration": ph.get("duration"), "type": ph.get("effect_type"),
                            "cant_move": ph.get("cant_move"), "unbreakable": ph.get("unbreakable"),
                            "rally": ph.get("rally_amount"), "fatigue_ratio": ph.get("fatigue_change_ratio"),
                            "stats": [[e["stat"], e["how"], e["value"]] for e in stat_of.get(pj["phase"], [])]})
        target = [t for t, f in (("ground", "target_ground"), ("enemy", "target_enemies"), ("friend", "target_friends"))
                  if s.get(f)] or (["self"] if s and not s.get("passive") else [])
        abilities[k] = {"name": name or k, "desc": desc, "passive": bool(s.get("passive", False)) if s else None,
                        "active_time": s.get("active_time"), "recharge_time": s.get("recharge_time"),
                        "num_uses": s.get("num_uses"), "effect_range": s.get("effect_range"),
                        "wind_up_time": s.get("wind_up_time"), "projectile": s.get("activated_projectile"),
                        "target": target, "phases": effects}

    # --- Units
    units = {}
    for m in mu:
        key = m["unit"]
        l = lu.get(m["land_unit"])
        if l is None:
            continue
        w = mw.get(l["primary_melee_weapon"], {})
        mwpn = l.get("primary_missile_weapon")
        mis = miss.get(mwpn) if mwpn and mwpn != "none" else None
        pr = proj.get(mis["default_projectile"]) if mis else None
        man = ent.get(l["man_entity"], {})
        mount = mounts.get(l.get("mount") or "")
        speed_ent = ent.get(mount["entity"], {}) if mount else man
        sh = shields.get(l["shield"], {})
        role = ROLE_BY_CLASS.get(l["class"], l["class"])
        if l["category"] == "inf_ranged" and role in ("melee_inf", "spear_inf"):
            role = "missile_inf"
        if role == "missile_inf" and pr and pr.get("category") == "javelin" and l["melee_attack"] >= 8:
            role = "javelin_inf"
        abil = [a["ability"] for a in ab_of.get(l["key"], [])]
        u = {
            "name": db.text("land_units_onscreen_name_" + l["key"]) or l["key"],
            "land_unit": l["key"], "category": l["category"], "class": l["class"], "role": role,
            "training": l["training_level"], "men": m["num_men"], "cost": m["multiplayer_cost"],
            "melee_attack": l["melee_attack"], "melee_defence": l["melee_defence"],
            "charge": l["charge_bonus"], "morale": l["morale"],
            "hp": (man.get("hit_points") or 0) + (l["bonus_hit_points"] or 0),
            "armour": arm.get(l["armour"], {}).get("armour_value"),
            "shield_def": sh.get("shield_defence_value"), "shield_armour": sh.get("shield_armour_value"),
            "shield_block": sh.get("missile_block_chance"),
            "weapon": {"type": w.get("melee_weapon_type"), "damage": w.get("damage"), "ap": w.get("ap_damage"),
                       "v_cav": w.get("bonus_v_cavalry"), "v_inf": w.get("bonus_v_infantry"),
                       "v_large": w.get("bonus_v_elephants", w.get("bonus_v_large")), "length": w.get("weapon_length")},
            "missile": None if not pr else {
                "type": pr.get("category"), "damage": pr.get("damage"), "ap": pr.get("ap_damage"),
                "range": pr.get("effective_range"), "ammo": l["ammo"], "reload": pr.get("base_reload_time"),
                "v_inf": pr.get("bonus_v_infantry"), "v_cav": pr.get("bonus_v_cavalry")},
            "speed_walk": speed_ent.get("walk_speed"), "speed_run": speed_ent.get("run_speed"),
            "speed_charge": speed_ent.get("charge_speed"), "mass": speed_ent.get("mass"),
            "rank_depth": l["rank_depth"], "accuracy": l["accuracy"],
            "spacing": _spacing(spc, l),
            "spot": l.get("spotting_and_hiding"), "hiding_scalar": l.get("hiding_scalar"),
            "attributes": sorted({a["attribute"] for a in attrs.get(l.get("attribute_group") or "", [])}),
            "abilities": [a for a in abil if a in abilities],
        }
        # Spear in the rock-paper-scissors sense: foot troops that can brace against cavalry (not lance cavalry)
        u["spear"] = l["category"] != "cavalry" and (
            w.get("melee_weapon_type") in ("spear", "short_spear", "long_spear", "long_pike")
            or l["class"] in ("inf_spr", "inf_pik"))
        u["active_abilities"] = [a for a in u["abilities"] if abilities[a]["passive"] is False]
        units[key] = u
    return units, abilities


def _spacing(spc, l):
    """DP1: [close horizontal, close vertical] spacing in metres of the unit's formation, or None when missing."""
    r = spc.get(l.get("spacing") or "")
    if not r:
        return None
    h, v = r.get("close_formation_spacing_horizontal"), r.get("close_formation_spacing_vertical")
    try:
        return [round(float(h), 3), round(float(v), 3)] if h is not None and v is not None else None
    except (TypeError, ValueError):
        return None


BATTLE_SCOPES = ("this_general_force", "this_army", "this_general", "this_general_enemy_force", "this_force",
                 "this_force_general")


def effect_text(db, key, value):
    t = db.text("effects_description_" + key)
    if not t:
        return None
    t = re.sub(r"\[\[/?[a-z]+(:[^\]]*)?\]\]", "", t)
    return t.replace("%+n", "%+g" % value).replace("%n", "%g" % value).replace("%%", "%").strip()


def build_general(db):
    """Skills, traits and retinue with their effects. Only effects with a battle-relevant scope."""
    def eff(rows, kcol, scol="effect_scope", vcol="value", ecol="effect"):
        return [{"effect": r[ecol], "scope": r[scol], "value": r[vcol],
                 "text": effect_text(db, r[ecol], r[vcol])} for r in rows]

    skills = {}
    lvl = db.group("character_skill_level_to_effects_junctions", "character_skill_key")
    for s in db.rows("character_skills"):
        k = s["key"]
        by_level = {}
        for r in lvl.get(k, []):
            by_level.setdefault(r["level"], []).append(r)
        nice = re.sub(r"^general_(background_[a-z]+_(personal|public)_|[a-z]+_[a-z]+_\d_)?", "", k).replace("_", " ").title()
        skills[k] = {"name": db.text("character_skills_localised_name_" + k) or nice,
                     "rank": s.get("unlocked_at_rank"), "background": s.get("is_background_skill"),
                     "levels": {str(l): eff(rs, None, ecol="effect_key") for l, rs in sorted(by_level.items())}}
    traits = {}
    tle = db.group("trait_level_effects", "trait_level")
    for t in db.rows("character_trait_levels"):
        k = t["key"]
        traits[k] = {"trait": t["trait"], "level": t["level"],
                     "name": db.text("character_trait_levels_onscreen_name_" + k) or k,
                     "effects": eff(tle.get(k, []), None)}
    ancs = {}
    ate = db.group("ancillary_to_effects", "ancillary")
    for a in db.rows("ancillaries"):
        k = a["key"]
        if a.get("applies_to") not in (None, "general"):
            continue
        ancs[k] = {"name": db.text("ancillaries_onscreen_name_" + k) or k, "category": a.get("category"),
                   "effects": eff(ate.get(k, []), None)}
    return {"skills": skills, "traits": traits, "ancillaries": ancs}


# ---------------------------------------------------------------- Z18d: mod sets, ships, ammunition, manifest

# Tables that change how a battle plays. A pack with one of them is a "battle pack": a mod set is defined by its
# battle packs in load order (campaign, map, graphics and sound packs do not change TWAI's data).
BATTLE_TABLES = (
    "land_units", "main_units", "melee_weapons", "missile_weapons", "missile_weapons_to_projectiles", "projectiles",
    "battle_entities", "mounts", "unit_armour_types", "unit_shield_types", "unit_attributes_to_groups_junctions",
    "land_units_to_unit_abilites_junctions", "unit_abilities", "unit_special_abilities",
    "special_ability_to_special_ability_phase_junctions", "special_ability_phases", "special_ability_phase_stat_effects",
    "_kv_rules", "_kv_fatigue", "_kv_morale", "unit_fatigue_effects", "unit_category", "battlefield_engines",
    "naval_units", "naval_units_to_unit_abilites_junctions", "naval_ramming_events", "naval_weapons",
    "naval_fire_junctions", "_kv_naval_morale", "ship_dbs", "ground_types", "ground_type_to_stat_effects",
    "unit_ground_type_movement_modifiers", "character_skills", "character_skill_level_to_effects_junctions",
    "character_trait_levels", "trait_level_effects", "ancillaries", "ancillary_to_effects")

BASE_PACKS = ("data.pack", "local_en.pack")     # the game itself, always last (lowest priority); PACK2 fix: default of
# --base-packs only, twai_autobuild passes the game packs of the PC (data_rome2.pack before data.pack, DLC packs)

# Row Hard: the link ability -> phase is not in any pack (special_ability_to_special_ability_phase_junctions has no
# hard_* rows); the phases ship_speed_1/2/3 exist and match hard_10/20/30 by their order (10/20/30 strokes).
ROW_HARD_PHASE = {"hard_10": "ship_speed_1", "hard_20": "ship_speed_2", "hard_30": "ship_speed_3"}

KV_SHIP_WORDS = ("naval", "ship_", "boarding", "fire_damage", "projectile_incendiary")


def read_used_mods(path):
    """Mod packs of a used_mods.txt in load order (first line = highest priority)."""
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return re.findall(r'(?:^|;)\s*mod\s+"([^"]+)"', f.read(), re.M)


def _game_pack_name(p):
    """PACK2 fix: a folder name of a game pack in the dump (data.pack, data_rome2.pack, DLC data_*.pack, local_*.pack)."""
    low = p.lower()
    return p in BASE_PACKS or low.startswith("local_") or (low.startswith("data") and low[4:5] in (".", "_"))


def battle_packs_of_dump(dump):
    """Packs in the dump folder that hold at least one battle table (folder names)."""
    import os
    out = []
    for p in sorted(os.listdir(dump)):
        d = os.path.join(dump, p, "db")
        if os.path.isdir(d) and not _game_pack_name(p):   # PACK2 fix: DLC data_*.pack are no battle mods
            if any(os.path.isdir(os.path.join(d, t + "_tables")) for t in BATTLE_TABLES):
                out.append(p)
    return out


def num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def build_ships(db, units):
    """Z18d: ship values per naval main unit (the type the bridge reports) and the naval rules of the mod set."""
    nu = db.index("naval_units")
    sdb = db.index("ship_dbs")
    ent = db.index("battle_entities")
    nw = db.index("naval_weapons")
    ab_of = db.group("naval_units_to_unit_abilites_junctions", "naval_unit")
    usa = db.index("unit_special_abilities")
    stat_of = db.group("special_ability_phase_stat_effects", "phase")
    ships, missing = {}, []
    for m in db.rows("main_units"):
        if not m.get("is_naval"):
            continue
        n = nu.get(m.get("naval_unit") or "")
        if n is None:
            missing.append(m["unit"])
            continue
        s = sdb.get(n.get("ship") or "", {})
        e = ent.get(s.get("entity") or n.get("ship") or "", {})
        rows = []
        for a in ab_of.get(n["key"], []):
            k = a["ability"]
            sp = usa.get(k, {})
            mult = None
            for st in stat_of.get(ROW_HARD_PHASE.get(k, ""), []):
                if st["stat"] == "stat_ship_move_speed" and st["how"] == "mult":
                    mult = st["value"]
            rows.append({"ability": k, "speed_mult": mult, "active_s": sp.get("active_time"),
                         "recharge_s": sp.get("recharge_time"), "initial_s": sp.get("initial_recharge")})
        crew = units.get(m["unit"], {})
        mis = crew.get("missile") or {}
        weapons = [w for w in (n.get("primary_naval_weapon"), n.get("secondary_naval_weapon")) if w]
        ships[m["unit"]] = {
            "name": crew.get("name") or m["unit"], "naval_unit": n["key"], "ship": n.get("ship"),
            "entity": s.get("entity") or (n.get("ship") if e else None),
            "category": n.get("category"), "class": n.get("class"),
            "can_ram": bool(n.get("can_ram")), "can_board": bool(n.get("can_board")),
            "ignition": n.get("ignition_threshold"),
            "weapons": [{"key": w, "type": (nw.get(w) or {}).get("type")} for w in weapons],
            "row_hard": rows,
            "speed": num(e.get("run_speed")), "speed_walk": num(e.get("walk_speed")),
            "speed_charge": num(e.get("charge_speed")), "speed_crawl": num(e.get("crawl_speed")),
            "accel": num(e.get("acceleration")), "decel": num(e.get("deceleration")),
            "turn": num(e.get("turn_speed")), "min_turn_speed": num(e.get("min_turning_speed")),
            "radius": num(e.get("radius")), "radii_ratio": num(e.get("radii_ratio")), "mass": num(e.get("mass")),
            "hp": num(e.get("hit_points")),
            "crew": {"land_unit": m.get("land_unit"), "men": m.get("num_men"), "role": crew.get("role"),
                     "missile": mis.get("type"), "range": mis.get("range"), "ammo": mis.get("ammo"),
                     "melee_attack": crew.get("melee_attack"), "melee_defence": crew.get("melee_defence")},
            "cost": m.get("multiplayer_cost"),
        }
    ram = {}
    for r in db.rows("naval_ramming_events"):
        ram.setdefault(r["ramming_ship"], {})[r["rammed_ship"]] = r["base_damage"]
    fire = {}
    for r in db.rows("naval_fire_junctions"):
        fire.setdefault(r["unit_category"], {})[r["incendiary_level"]] = r["chance_of_fire"]
    kv = {r["key"]: r["value"] for r in db.rows("_kv_rules") if any(w in r["key"] for w in KV_SHIP_WORDS)}
    morale = {r["key"]: r["value"] for r in db.rows("_kv_naval_morale")}
    return {"_note": "Z18d: ships by naval main unit (the type the bridge reports). speed m/s (run_speed of the ship "
                     "entity), accel/decel m/s2, turn = turn_speed (probably deg/s), hp = hull hit points, "
                     "row_hard speed_mult from phases ship_speed_1/2/3 (link to hard_10/20/30 by order, not in "
                     "the packs). ramming = base damage [ramming category][rammed category]; fire = chance of "
                     "fire per hit [category][incendiary level].",
            "ships": ships, "ramming": ram, "fire": fire, "kv": kv, "morale": morale,
            "missing_naval_unit": missing}


def build_ammo(db, base):
    """Z18d: twai_ammo.json for this mod set: 'units' as before (missile weapons and their projectiles), 'proj' and
    'shots' from this set's projectiles table (ranges and shot types may differ)."""
    pr = db.index("projectiles")
    out = {"_note": base.get("_note", "") + " Z18d: proj and shots rebuilt from the projectiles of this mod set.",
           "units": base.get("units", {}), "shots": {}, "proj": {}}
    for k, v in base.get("shots", {}).items():
        r = pr.get(k)
        out["shots"][k] = r["shot_type"] if r and r.get("shot_type") else v
    for k, v in base.get("proj", {}).items():
        r = pr.get(k)
        out["proj"][k] = ([r["effective_range"], r["minimum_range"], r["damage"], r["ap_damage"], r["bonus_v_infantry"],
                           1 if r["can_damage_buildings"] else 0] if r else v)
    return out


def rank_pairs(values):
    """[(value, mid rank 0..1)] over the distinct values."""
    vals = sorted(v for v in values if isinstance(v, (int, float)))
    n = len(vals)
    out, i = [], 0
    while i < n:
        j = i
        while j < n and vals[j] == vals[i]:
            j += 1
        out.append((vals[i], (i + (j - i) / 2.0) / n))
        i = j
    return out


from twai_unitq import interp


def scale_values(units):
    """The values whose scale depends on the mod set (Venator: armour about x14, weapon damage about x5)."""
    arm = [u.get("armour") for u in units.values()]
    mel = [((u.get("weapon") or {}).get("damage") or 0) + ((u.get("weapon") or {}).get("ap") or 0)
           for u in units.values() if (u.get("weapon") or {}).get("damage") is not None]
    return {"armour": arm, "melee": mel}


def ref_maps(units, ref_units):
    """Z18d: value -> reference-set value by rank (quantile mapping), for every scale-dependent field.
    TWAI's thresholds (heavy arrows at armour 50, light below 30, the matchup weights) were tuned on the reference
    set (dei = TWAI + DeI); a unit with the same rank among all units gets the same reference value."""
    own, ref = scale_values(units), scale_values(ref_units)
    maps = {}
    for f in own:
        rp = [(r, v) for v, r in rank_pairs(ref[f])]
        maps[f] = [[v, round(interp(r, rp), 3)] for v, r in rank_pairs(own[f])]
    return maps


def write_json(path, obj, compact=True):
    """AB1: temp file + os.replace, so the commander never reads a half written file."""
    import os
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        if compact:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def main(argv=None):
    """argv: AB1, the argument list (default: the command line)."""
    import os
    import time
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", required=True)
    ap.add_argument("--schema", required=True)
    ap.add_argument("--packs", nargs="+", default=None,
                    help="pack folders in load order, highest priority first (mods, then data.pack local_en.pack)")
    ap.add_argument("--used-mods", default=None, help="Z18d: take the mod packs and their order from this used_mods.txt")
    ap.add_argument("--set", default=None, help="Z18d: mod set name; writes twai_units_<SET>.json etc. and the manifest")
    ap.add_argument("--note", default="", help="Z18d: one line about the set for the log and Claude's briefing")
    ap.add_argument("--ref", default="dei", help="Z18d: reference set for the scale maps (thresholds tuned on it)")
    ap.add_argument("--default", default=None, help="Z18d: set used when no set fits used_mods.txt (plan: dei_naval)")
    ap.add_argument("--ammo", default=None, help="Z18d: base twai_ammo.json (units part); proj/shots are rebuilt")
    ap.add_argument("--battle-packs", nargs="*", default=None,
                    help="Z18d: packs with battle tables (default: found in the dump folder)")
    ap.add_argument("--base-packs", nargs="+", default=None,
                    help="PACK2 fix: the game packs, highest priority first (default data.pack local_en.pack)")
    ap.add_argument("--out", default=".")
    a = ap.parse_args(argv)
    known = a.battle_packs if a.battle_packs is not None else battle_packs_of_dump(a.dump)
    dumped = sorted(p for p in os.listdir(a.dump) if os.path.isdir(os.path.join(a.dump, p)))
    try:   # packs the dump looked at but took nothing from (no tables, e.g. DeI part9/10) count as dumped
        with open(os.path.join(a.dump, "_bericht.json"), "r", encoding="utf-8") as f:
            dumped = sorted(set(dumped) | {p["pack"] for p in json.load(f).get("packs", []) if p.get("pack")})
    except (OSError, ValueError):
        pass
    if a.used_mods:
        mods = read_used_mods(a.used_mods)
        packs = [m for m in mods if m in dumped] + list(a.base_packs or BASE_PACKS)
        not_dumped = [m for m in mods if m not in dumped]
        if not_dumped:
            print("WARNING: not in the dump (run twai_packdump.py first): %s" % ", ".join(not_dumped))
    elif a.packs:
        packs = a.packs
    else:
        ap.error("--packs or --used-mods is needed")
    db = DB(a.dump, packs, a.schema)
    units, abilities = build(db)
    gen = build_general(db)
    sfx = ("_" + a.set) if a.set else ""
    write_json(os.path.join(a.out, "twai_units%s.json" % sfx), units)
    write_json(os.path.join(a.out, "twai_abilities%s.json" % sfx), abilities, compact=False)
    write_json(os.path.join(a.out, "twai_general_effects%s.json" % sfx), gen)
    print("%d units, %d abilities, %d skills, %d trait levels, %d ancillaries, %d table errors" % (
        len(units), len(abilities), len(gen["skills"]), len(gen["traits"]), len(gen["ancillaries"]), len(db.errors)))
    for e in db.errors[:10]:
        print("  ", e)
    if not a.set:
        return
    ships = build_ships(db, units)
    write_json(os.path.join(a.out, "twai_ships_%s.json" % a.set), ships, compact=False)
    print("%d ships (%d naval units without naval_units row)" % (len(ships["ships"]), len(ships["missing_naval_unit"])))
    files = {"units": "twai_units_%s.json" % a.set, "abilities": "twai_abilities_%s.json" % a.set,
             "general_effects": "twai_general_effects_%s.json" % a.set, "ships": "twai_ships_%s.json" % a.set}
    if a.ammo or D.REL2_ON:   # REL2: the ammo table comes from the packs, a base file only fills the gaps
        base = {}
        if a.ammo:
            with open(a.ammo, "r", encoding="utf-8") as f:
                base = json.load(f)
        ammo = D.ammo_table(db, base) if D.REL2_ON else build_ammo(db, base)
        write_json(os.path.join(a.out, "twai_ammo_%s.json" % a.set), ammo)
        files["ammo"] = "twai_ammo_%s.json" % a.set
    try:   # ATTFIX1: deployables of the stances from the same packs (games that use twai_deployables.PER_SET)
        import os
        import twai_deployables as DPL
        if DPL.PER_SET:
            import twai_db
            dep = DPL.build(a.dump, packs, twai_db.load_schema(a.schema))
            write_json(os.path.join(a.out, "twai_deployables_%s.json" % a.set), dep, compact=False)
            files["deployables"] = "twai_deployables_%s.json" % a.set
            print("%d deployables, %d stance bundles, %d stance rows" % (len(dep["deployables"]), len(dep["bundles"]),
                                                                          len(dep["stances"])))
    except Exception as e:  # noqa
        print("WARNING: deployables not built: %s" % e)
    if D.REL2_ON:   # REL2: building categories for twai_stadt from the same packs
        print("%d building categories" % D.write_building_cats(db, a.out, write_json))
    man_path = os.path.join(a.out, "twai_unitsets.json")
    man = read_json_or(man_path, {})   # P2b T17 M6
    man.setdefault("_note", "Z18d: TWAI unit data per mod set. twai_general2.py reads used_mods.txt at the start of "
                            "every battle and takes the set whose battle_packs (packs with battle tables, in load "
                            "order) match. maps: value -> reference-set value by rank (for thresholds tuned on ref).")
    man["ref"] = a.ref
    man["battle_pack_universe"] = sorted(set(man.get("battle_pack_universe", [])) | set(known))
    man["dumped"] = sorted(set(man.get("dumped", [])) | set(dumped))
    sets = man.setdefault("sets", {})
    if a.set == a.ref:
        ref_units = units
    else:
        rf = (sets.get(a.ref) or {}).get("files", {}).get("units")
        try:
            with open(os.path.join(a.out, rf), "r", encoding="utf-8") as f:
                ref_units = json.load(f)
        except (OSError, ValueError, TypeError):
            print("WARNING: reference set %s not built yet (its packs are not active on this PC): no scale maps, "
                  "TWAI uses the raw values" % a.ref)
            ref_units = None
    sets[a.set] = {"packs": packs, "battle_packs": [p for p in packs if p in known], "files": files,
                   "note": a.note, "built": time.strftime("%Y-%m-%d %H:%M"), "units": len(units),
                   "ships": len(ships["ships"]), "maps": ref_maps(units, ref_units) if ref_units else {}}
    if a.default:
        man["default"] = a.default
    man.setdefault("default", a.ref)
    write_json(man_path, man, compact=False)
    print("manifest %s: set %s, battle packs %s" % (man_path, a.set, ", ".join(sets[a.set]["battle_packs"]) or "-"))


if __name__ == "__main__":
    main()
