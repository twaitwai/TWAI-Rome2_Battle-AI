"""twai_sightquery.py - FA-A: reads sight, spotting and hiding data of the active load order (research tool, read-only).

Same packs and merge rules as twai_mapfiles.ground_effects (movie packs, used_mods.txt mods, game packs; a table file of
the same name in a higher pack replaces the lower one, other rows merge by key, the higher pack wins).
Nothing is written; the output is printed. No game data goes into git.

Usage (from the TWAI_Rome2 folder):
  python twai_dev/tools/twai_sightquery.py tables                 which packs carry the sight related tables
  python twai_dev/tools/twai_sightquery.py units                  land_units spotting and hiding columns: distribution
  python twai_dev/tools/twai_sightquery.py unit <key part> ...    the sight columns of matching land units
  python twai_dev/tools/twai_sightquery.py attrs                  unit attributes about hiding and their unit counts
  python twai_dev/tools/twai_sightquery.py kv                     kv rules about sight, spotting, hiding, fog
  python twai_dev/tools/twai_sightquery.py dump <table> [regex]   rows of any table (regex on the joined row)
  python twai_dev/tools/twai_sightquery.py ground                 ground_types with the hiding related columns
"""
import collections
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CODE = os.path.join(os.path.dirname(os.path.dirname(_HERE)), "twai_mod", "code")
for _p in (_CODE, _HERE):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

SIGHT_COLS = ("spotting_and_hiding", "visibility_spotting_range_min", "visibility_spotting_range_max",
              "spot_dist_tree", "spot_dist_scrub", "hiding_scalar")
SIGHT_WORDS = re.compile(r"(spot|sight|visib|hid|stealth|conceal|detect|fog|ambush|stalk|camou|scout|vision|seen)",
                         re.I)
TABLES = ("land_units_tables", "spotting_and_hiding_values_tables", "unit_attributes_tables",
          "unit_attributes_to_groups_junctions_tables", "unit_attributes_groups_tables",
          "battle_context_unit_attribute_junctions_tables", "unit_set_unit_attribute_junctions_tables",
          "effect_bonus_value_unit_attribute_junctions_tables", "special_ability_phase_attribute_effects_tables",
          "unit_special_abilities_tables", "unit_abilities_tables", "land_units_to_unit_abilites_junctions_tables",
          "_kv_rules_tables", "_kv_morale_tables", "_kv_fatigue_tables", "battle_climate_weather_descriptions_tables",
          "battle_entities_tables", "ground_types_tables", "campaign_ground_types_tables",
          "special_ability_phases_tables", "special_ability_phase_stat_effects_tables")

_CTX = {}


def ctx():
    if not _CTX:
        import twai_db as TD
        import twai_mapfiles as M
        import twai_paths as P
        g = P.game_dir()
        _CTX["packs"] = M.active_db_packs(g)
        _CTX["schema"] = TD.load_schema(M.schema_path(g))
    return _CTX


def rows(table):
    import twai_mapfiles as M
    c = ctx()
    src = []
    for n, p in c["packs"]:
        files = {i.rsplit("\\", 1)[-1]: M.read_pack_file(p, i) for i in M.pack_files(p, "db\\%s\\" % table)}
        if files:
            src.append((n, files))
    return M.merge_rows(src, table, c["schema"]) if src else []


def table_packs():
    import twai_mapfiles as M
    import twai_db as TD
    c = ctx()
    for t in TABLES:
        found = []
        for n, p in c["packs"]:
            for i in M.pack_files(p, "db\\%s\\" % t):
                b = M.read_pack_file(p, i)
                try:
                    v, rr = TD.read_table(b, t, c["schema"])
                    found.append("%s v%s %d rows" % (n, v, len(rr)))
                except Exception as ex:  # noqa
                    found.append("%s ERR %s" % (n, type(ex).__name__))
        print("%-55s %s" % (t, "; ".join(found) or "-"))


def lu_rows():
    return [r for r in rows("land_units_tables") if r.get("key")]


def units():
    lu = lu_rows()
    print("land_units rows:", len(lu), "columns:", sorted(k for k in lu[0] if SIGHT_WORDS.search(k)) if lu else "-")
    for col in SIGHT_COLS:
        if lu and col in lu[0]:
            cnt = collections.Counter(r.get(col) for r in lu)
            print("%-32s %s" % (col, ", ".join("%s:%d" % kv for kv in cnt.most_common(12))))
    combo = collections.Counter(tuple(r.get(c) for c in SIGHT_COLS if lu and c in lu[0]) for r in lu)
    print("combinations (%s):" % ", ".join(c for c in SIGHT_COLS if lu and c in lu[0]))
    for k, n in combo.most_common(15):
        ex = next(r["key"] for r in lu if tuple(r.get(c) for c in SIGHT_COLS if c in r) == k)
        print("  %4d  %s  e.g. %s" % (n, k, ex))
    by_cat = collections.defaultdict(collections.Counter)
    for r in lu:
        by_cat[(r.get("category"), r.get("class"))][(r.get("spot_dist_tree"), r.get("spot_dist_scrub"),
                                                   r.get("hiding_scalar"))] += 1
    print("per category/class: (spot_dist_tree, spot_dist_scrub, hiding_scalar)")
    for k in sorted(by_cat, key=str):
        print("  %-28s %s" % (k, ", ".join("%s:%d" % kv for kv in by_cat[k].most_common(4))))


def unit(parts):
    grp = collections.defaultdict(set)
    for r in rows("unit_attributes_to_groups_junctions_tables"):
        grp[r.get("attribute_group")].add(r.get("attribute"))
    sah = {r["key"]: r for r in rows("spotting_and_hiding_values_tables")}
    for r in lu_rows():
        if all(p.lower() in r["key"].lower() for p in parts):
            g = sah.get(r.get("spotting_and_hiding")) or {}
            hide = sorted(a for a in grp.get(r.get("attribute_group"), ()) if a.startswith("hide") or a in
                          ("stalk", "snipe", "guerrilla_deploy"))
            print("%-40s %-10s %-8s %-20s tree %s scrub %s min %s max %s hs %s %s" % (
                r["key"], r.get("category"), r.get("class"), r.get("spotting_and_hiding"), g.get("spot_dist_tree"),
                g.get("spot_dist_scrub"), g.get("visibility_min_spot_range"), g.get("visibility_max_spot_range"),
                r.get("hiding_scalar"), hide))


def attrs():
    at = rows("unit_attributes_tables")
    print("unit_attributes:", len(at), "columns", sorted(at[0]) if at else "-")
    hits = [r for r in at if SIGHT_WORDS.search(" ".join(str(v) for v in r.values()))]
    for r in hits:
        print(" ", {k: v for k, v in r.items() if k != "_pack"}, r["_pack"])
    # which units carry them: unit_attributes_to_groups + land_units.attribute_group
    j = rows("unit_attributes_to_groups_junctions_tables")
    names = {r["key"] for r in hits} | {r.get("attribute") for r in j if SIGHT_WORDS.search(str(r.get("attribute")))}
    grp = collections.defaultdict(set)
    for r in j:
        grp[r.get("attribute_group")].add(r.get("attribute"))
    lu = lu_rows()
    gcol = "attribute_group"
    print("land_units attribute column:", gcol, "units:", len(lu))
    for a in sorted({r["key"] for r in at}):
        gs = {g for g, s in grp.items() if a in s}
        us = [r for r in lu if r.get(gcol) in gs]
        cat = collections.Counter("%s/%s" % (r.get("category"), r.get("class")) for r in us)
        mark = "*" if a in names else " "
        print(" %s %-24s groups %3d units %4d  %s  e.g. %s" % (mark, a, len(gs), len(us),
                                                            ", ".join("%s:%d" % kv for kv in cat.most_common(6)),
                                                            ", ".join(r["key"] for r in us[:3])))
    hide = [a for a in sorted(names) if a and a.startswith("hide")]
    none = [r for r in lu if not (grp.get(r.get(gcol), set()) & set(hide))]
    cat = collections.Counter("%s/%s" % (r.get("category"), r.get("class")) for r in none)
    print("units with NO hide_* attribute: %d  %s" % (len(none), ", ".join("%s:%d" % kv for kv in cat.most_common(12))))
    print("  e.g.", ", ".join(r["key"] for r in none if r.get("category") != "elephants")[:600])


def kv():
    for t in ("_kv_rules_tables", "_kv_morale_tables", "_kv_fatigue_tables"):
        for r in rows(t):
            if SIGHT_WORDS.search(str(r.get("key"))):
                print("%-18s %-55s %-10s %s" % (t[:-7], r.get("key"), r.get("value"), r["_pack"]))


def dump(table, rx=None):
    pat = re.compile(rx, re.I) if rx else None
    rr = rows(table)
    print(table, len(rr), "rows")
    for r in rr:
        s = " ".join("%s=%s" % (k, v) for k, v in r.items())
        if not pat or pat.search(s):
            print(" ", s[:400])


def ground():
    for r in rows("ground_types_tables"):
        print(" ", {k: v for k, v in r.items()})


if __name__ == "__main__":
    a = sys.argv[1:] or ["tables"]
    {"tables": lambda: table_packs(), "units": lambda: units(), "unit": lambda: unit(a[1:]),
     "attrs": lambda: attrs(), "kv": lambda: kv(), "dump": lambda: dump(a[1], a[2] if len(a) > 2 else None),
     "ground": lambda: ground()}[a[0]]()
