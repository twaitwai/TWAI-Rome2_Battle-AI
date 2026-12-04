# -*- coding: utf-8 -*-
"""twai_unitset.py - Z18d (2026-11-07): which unit data fits the mods the game runs with.

Three TWAI variants (Plan_TWAI_Rest.md section 0): dei_naval (DeI + the owner's naval mod + his other mods, among them
Venator Realistic Combat Overhaul, which rescales armour, damage, hit points, speeds and mass; the default), dei
(TWAI + DeI 1/9/10 only, the set of all game tests so far; reference scale) and vanilla (Z30).
twai_units_build.py writes one file set per mod set into the data folder (twai_units_<SET>.json,
twai_abilities_<SET>.json, twai_general_effects_<SET>.json, twai_ships_<SET>.json, twai_ammo_<SET>.json) and the
manifest twai_unitsets.json. A set is defined by its battle packs: the packs with battle tables (units, weapons,
projectiles, entities, abilities, rules, ships), in load order. Campaign, map, graphics and sound packs do not count.

choose(game_dir) reads used_mods.txt (written by the launcher at every game start) and returns the set whose battle
packs match (in any order; another order gives a note). Without a match, or without used_mods.txt, it takes the
default set (dei_naval) with a warning; without a manifest the old twai_units.json. twai_general2.py calls it at the start
and before every battle and logs "Unit data: <set>".
"""
import json
import os
import re

import twai_paths as P

MANIFEST = "twai_unitsets.json"
USED_MODS = "used_mods.txt"
LEGACY = {"units": "twai_units.json", "abilities": "twai_abilities.json",
          "general_effects": "twai_general_effects.json"}


def read_used_mods(game_dir):
    """Mod packs of used_mods.txt in load order (first = highest priority); None without the file."""
    game_dir = P.game_root(game_dir)   # XDIR1: exchange folder -> game folder
    try:
        with open(os.path.join(game_dir, USED_MODS), "r", encoding="utf-8", errors="replace") as f:
            txt = f.read()
    except OSError:
        return None
    return re.findall(r'(?:^|;)\s*mod\s+"([^"]+)"', txt, re.M)


def load_manifest(game_dir):
    p = P.data_path(game_dir, MANIFEST)
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f), p
    except (OSError, ValueError):
        return None, p


def _low(xs):
    return [x.lower() for x in xs]


def choose(game_dir, here=None):
    """{'set', 'files' {kind: path}, 'note', 'maps', 'exact', 'warn' [..], 'mods', 'active'}.
    here: folder of the code (last fallback for the old twai_units.json)."""
    out = {"set": None, "files": {}, "note": "", "maps": {}, "exact": False, "warn": [], "mods": None, "active": [],
           "how": "nearest"}
    man, man_path = load_manifest(game_dir)
    mods = read_used_mods(game_dir)
    out["mods"] = mods

    def legacy():
        for k, name in LEGACY.items():
            for p in (P.data_path(game_dir, name), os.path.join(game_dir, name),
                      os.path.join(here, name) if here else None):
                if p and os.path.exists(p):
                    out["files"][k] = p
                    break
        return out

    if not man or not man.get("sets"):
        out["warn"].append("no %s: old unit data (fits the dei variant only)" % MANIFEST)
        return legacy()
    sets = man["sets"]
    universe = set(_low(man.get("battle_pack_universe", [])))
    dumped = set(_low(man.get("dumped", [])))
    name = None
    if mods is None:
        name = man.get("default") if man.get("default") in sets else sorted(sets)[0]
        out["warn"].append("no %s in the game folder: default set %s" % (USED_MODS, name))
        out["how"] = "default"
    else:
        active = [m for m in mods if m.lower() in universe]
        out["active"] = active
        unknown = [m for m in mods if m.lower() not in dumped]
        if unknown:
            out["warn"].append("not in the pack dump, tables unknown (run twai_packdump.py, then twai_units_build.py): "
                               + ", ".join(unknown))
        al = _low(active)
        for n, s in sorted(sets.items()):
            if sorted(_low(s.get("battle_packs", []))) == sorted(al):
                name = n
                out["exact"] = True
                if _low(s.get("battle_packs", [])) != al:   # same packs, other order: matters only if two of them
                    out["warn"].append("set %s was built with the battle packs in the order %s, the game loads %s "
                                       "(only matters if two of them change the same rows; rebuild if in doubt)" % (
                                           n, ", ".join(s.get("battle_packs", [])), ", ".join(active)))
                break
        if name is None:
            name = man.get("default") if man.get("default") in sets else sorted(sets)[0]
            out["how"] = "default"
            out["warn"].append("no unit data set has these battle packs (%s): default set %s (%s); build one with "
                               "twai_units_build.bat <NAME> (twai_units_build.py --set <NAME> --used-mods used_mods.txt)" % (
                                   ", ".join(active) or "none", name, ", ".join(sets[name].get("battle_packs", []))))
    s = sets[name]
    out["set"], out["note"], out["maps"] = name, s.get("note", ""), s.get("maps", {})
    base = os.path.dirname(man_path)
    for k, f in (s.get("files") or {}).items():
        p = os.path.join(base, f)
        if os.path.exists(p):
            out["files"][k] = p
        else:
            out["warn"].append("file of set %s missing: %s" % (name, f))
    if "units" not in out["files"]:
        legacy()
        out["warn"].append("set %s has no units file: old unit data" % name)
    return out


def interp(x, pts):
    """Piecewise linear through pts [[x, y], ...] sorted by x; clamped at both ends."""
    if not pts:
        return x
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


def melee_total(d):
    w = d.get("weapon") or {}
    if w.get("damage") is None:
        return None
    return (w.get("damage") or 0) + (w.get("ap") or 0)


def add_ref_values(data, maps):
    """Z18d: armour_ref and melee_ref on every unit: the value a unit of the same rank has in the reference set
    (dei = TWAI + DeI), so TWAI's thresholds (heavy arrows at 50, light below 30, matchup weights) mean the same in every
    mod set. Without maps the fields are not set and the code uses the raw values."""
    am, mm = (maps or {}).get("armour"), (maps or {}).get("melee")
    if not am and not mm:
        return
    for d in data.values():
        if not isinstance(d, dict):
            continue
        if am and isinstance(d.get("armour"), (int, float)):
            d["armour_ref"] = round(interp(d["armour"], am), 2)
        t = melee_total(d)
        if mm and t is not None:
            d["melee_ref"] = round(interp(t, mm), 2)


def summary(ch):
    """One log line: Unit data: <set> (...)."""
    if not ch.get("set"):
        return "Unit data: old file %s (no mod sets)" % ch["files"].get("units", "-")
    return "Unit data: %s%s (%s)%s" % (
        ch["set"], "" if ch.get("exact") else " (%s)" % ch.get("how", "nearest"), ch.get("note") or "-",
        "" if ch.get("mods") is None else "; battle packs in used_mods.txt: %s" % (", ".join(ch.get("active") or []) or "none"))
