"""twai_groundall.py - GRD2 (owner 30.11.): every ground effect of the active load order, carried and applied.

Owner rule: every ground type can carry buffs and nerfs and mods change them, so TWAI reads all ground effects of the
active load order at game start whenever the mod list changed, never hard-coded.

Schema audit (schema_rom2.ron): battle ground effects live only in
  ground_type_to_stat_effects   ground_type, affected_stat, multiplier, affected_group (key; newer table versions)
  ground_type_stat_effect_groups  group names; land_units.ground_stat_effect_group gives a unit its group
  unit_ground_type_movement_modifiers  category, ground_type, speed_modifier
  ground_types                  enum_value, type, penalty_immune_attribute (a unit with that attribute ignores the
                                ground's penalties; assumption, the same table in later games)
  _kv_rules / _kv_morale / _kv_fatigue  global rules about forest, cover, snow, water (e.g. DeI
                                melee_environment_forest_multiplier 0.2, projectile_environment_forest_multiplier 0.3,
                                missile_target_in_cover_penalty 0.2, idle_snow -15).
Other tables with a ground column are campaign, audio, texture or building data (no battle stat effect).

What this module adds (twai_mapfiles.ground_effects calls extend(), twai_groundfx calls the rest):
  extend(res, rows, packs, schema)  grouped stat rows -> res["stat_group"], unit groups -> res["unit_group"] (land_units
                                    read only when a group exists), res["immune"], res["env"] (kv rules), res["fmt"].
  unit_mults(eff, ground, d)        combat multipliers of one unit on a ground: ungrouped rows, its group's rows win,
                                    penalties (< 1) dropped when the unit has the ground's immune attribute.
  modded(d2, mults)                 the stats twai_groundfx did not map yet: bonus vs infantry and elephants, armour,
                                    health, shield armour.
  missile_points(...)               missile side: accuracy x missile damage x reloading of a shooter (missile roles)
                                    and the missile block chance of its target, as 6 x ln of the damage ratio.
  log_once(tac, eff)                one "GRD2: ground effects: ..." line per battle; stats outside the matchup math are
                                    kept in the structure and only logged.
Switch GRD2_ON. Off: twai_mapfiles and twai_groundfx behave exactly as before GRD2. Never raises.
"""
import math

GRD2_ON = True

EFFECTS_FMT = 2           # format of twai_ground_effects.json with GRD2 (an older cache file is read again)
MEN_SCALE = 6.0           # twai_groundfx.MEN_SCALE: 6 x ln of a damage ratio = matchup points
BLOCK_CAP = 0.95          # a missile block chance never goes above this
ENV_TABLES = ("_kv_rules_tables", "_kv_morale_tables", "_kv_fatigue_tables")
ENV_WORDS = {"forest", "snow", "water", "cover", "mud", "sand", "scrub", "rock", "road", "ground", "terrain",
             "environment", "tree", "trees", "river", "ford", "swim", "swimming", "wade", "wading", "stones"}
# unit json keys per ground stat that twai_groundfx (TR1b) does not scale yet
EXTRA_TOP = {"stat_armour": ("armour", "armour_ref"), "stat_health": ("hp",), "stat_shield_armour": ("shield_armour",)}
EXTRA_WEAPON = {"stat_bonus_vs_infantry": "v_inf", "stat_bonus_vs_elephants": "v_large"}
MISSILE_OUT = ("stat_accuracy", "stat_missile_damage", "stat_reloading")
MISSILE_IN = ("stat_missile_block_chance",)
# stats twai_groundfx (TR1b) already maps; everything else that is not here or above is kept and only logged
TR1B_STATS = ("stat_melee_attack", "stat_melee_defence", "stat_charge_bonus", "stat_morale", "stat_shield_defence",
              "stat_melee_damage_base", "stat_melee_damage_ap", "stat_bonus_vs_cavalry", "stat_speed")
MISSILE_ROLES = ("missile_inf", "missile_cav", "artillery", "javelin_inf")


def applied_stats():
    return set(TR1B_STATS) | set(EXTRA_TOP) | set(EXTRA_WEAPON) | set(MISSILE_OUT) | set(MISSILE_IN)


# ---------------------------------------------------------------------------------------------------------------
# reading (inside twai_mapfiles.ground_effects, the same packs and merge rules)
def _table(packs, table, schema):
    import twai_mapfiles as M
    src = []
    for n, p in packs:
        files = {inner.rsplit("\\", 1)[-1]: M.read_pack_file(p, inner) for inner in M.pack_files(p, "db\\%s\\" % table)}
        if files:
            src.append((n, files))
    return M.merge_rows(src, table, schema) if src else []


def extend(res, rows, packs, schema):
    """Adds the GRD2 parts to a ground_effects result. rows: the merged rows of twai_mapfiles.EFFECT_TABLES."""
    res["fmt"] = EFFECTS_FMT
    res["stat_group"], res["unit_group"], res["immune"], res["env"], res["groups"] = {}, {}, {}, {}, []
    try:
        for r in rows.get("ground_type_to_stat_effects") or []:
            g = r.get("affected_group")
            if g:
                res["stat_group"].setdefault(g, {}).setdefault(r["ground_type"], {})[r["affected_stat"]] = r["multiplier"]
        for r in rows.get("ground_types") or []:
            if r.get("penalty_immune_attribute"):
                res["immune"][r["type"]] = r["penalty_immune_attribute"]
        if res["stat_group"]:
            res["groups"] = sorted({r.get("group_name") for r in _table(packs, "ground_type_stat_effect_groups_tables",
                                                                            schema) if r.get("group_name")})
            for r in _table(packs, "land_units_tables", schema):
                if r.get("ground_stat_effect_group") and r.get("key"):
                    res["unit_group"][r["key"]] = r["ground_stat_effect_group"]
        for t in ENV_TABLES:
            for r in _table(packs, t, schema):
                k = str(r.get("key") or "")
                if ENV_WORDS & set(k.lower().split("_")) and k not in res["env"]:
                    res["env"][k] = r.get("value")
    except Exception as ex:  # noqa
        res["grd2_error"] = "%s: %s" % (type(ex).__name__, ex)
    return res


def cache_ok(old):
    """A cache file of ground_effects is usable with GRD2 only in the GRD2 format."""
    return (not GRD2_ON) or old.get("fmt") == EFFECTS_FMT


# ---------------------------------------------------------------------------------------------------------------
# applying
def unit_mults(eff, ground, d):
    """Combat multipliers (no stat_speed) of a unit (json dict d) on a ground: ungrouped rows, then the rows of its
    group; penalties dropped when the unit has the ground's penalty_immune_attribute."""
    if not eff or not ground:
        return {}
    m = dict((eff.get("stat") or {}).get(ground) or {})
    d = d or {}
    grp = (eff.get("unit_group") or {}).get(d.get("land_unit"))
    if grp:
        m.update(((eff.get("stat_group") or {}).get(grp) or {}).get(ground) or {})
    imm = (eff.get("immune") or {}).get(ground)
    if imm and imm in (d.get("attributes") or ()):
        m = {k: v for k, v in m.items() if v is None or float(v) >= 1.0}
    return {k: v for k, v in m.items() if k != "stat_speed" and v is not None and abs(float(v) - 1.0) > 1e-9}


def speed_ok(eff, ground, d, f):
    """Speed factor f of a ground for a unit: 1.0 instead of a penalty when the unit is immune there."""
    imm = (eff or {}).get("immune", {}).get(ground) if ground else None
    if imm and f < 1.0 and imm in ((d or {}).get("attributes") or ()):
        return 1.0
    return f


def modded(d2, mults):
    """Scales the json keys of the stats TR1b left out (d2 is already a copy; its weapon dict too)."""
    for k, keys in EXTRA_TOP.items():
        if k in mults:
            for key in keys:
                if d2.get(key) is not None:
                    d2[key] = d2[key] * mults[k]
    w = d2.get("weapon")
    if isinstance(w, dict):
        for k, key in EXTRA_WEAPON.items():
            if k in mults and w.get(key) is not None:
                w[key] = w[key] * mults[k]
    return d2


def _out(d, m):
    """Missile output factor of a shooter on its ground (accuracy x missile damage x reloading multipliers)."""
    if not m or not (d or {}).get("missile"):
        return 1.0
    f = 1.0
    for k in MISSILE_OUT:
        if k in m:
            f *= max(0.01, float(m[k]))
    return f


def _in(d, m):
    """Factor of the missile damage a unit takes on its ground through its block chance multiplier."""
    if not m or "stat_missile_block_chance" not in m:
        return 1.0
    sb = float((d or {}).get("shield_block") or 0) / 100.0
    if sb <= 0:
        return 1.0
    b0 = min(BLOCK_CAP, sb)
    b1 = min(BLOCK_CAP, sb * float(m["stat_missile_block_chance"]))
    return max(0.01, 1.0 - b1) / max(0.01, 1.0 - b0)


def missile_points(ra, da, ma, re_, de, me):
    """Matchup points of a against e from the ground's missile stats: a shoots when it has a missile role, e likewise."""
    pts = 0.0
    if ra in MISSILE_ROLES:
        r = _out(da, ma) * _in(de, me)
        if r != 1.0:
            pts += MEN_SCALE * math.log(r)
    if re_ in MISSILE_ROLES:
        r = _out(de, me) * _in(da, ma)
        if r != 1.0:
            pts -= MEN_SCALE * math.log(r)
    return pts


# ---------------------------------------------------------------------------------------------------------------
# log
def _fmt(v):
    return ("%.3f" % float(v)).rstrip("0").rstrip(".")


def lines(eff):
    """The GRD2 log lines of an effects structure (also for tests)."""
    out = []
    parts = []
    for g in sorted(eff.get("stat") or {}):
        for k, v in sorted((eff["stat"][g] or {}).items()):
            parts.append("%s %s %s (all)" % (g, k, _fmt(v)))
    for grp in sorted(eff.get("stat_group") or {}):
        for g in sorted(eff["stat_group"][grp]):
            for k, v in sorted(eff["stat_group"][grp][g].items()):
                parts.append("%s %s %s (%s)" % (g, k, _fmt(v), grp))
    out.append("GRD2: ground effects: %s" % (", ".join(parts) or "none"))
    known = applied_stats()
    unk = {}
    for g, st in (eff.get("stat") or {}).items():
        for k in st:
            if k not in known:
                unk.setdefault(k, []).append(g)
    for grp, gs in (eff.get("stat_group") or {}).items():
        for g, st in gs.items():
            for k in st:
                if k not in known:
                    unk.setdefault(k, []).append(g)
    if unk:
        out.append("GRD2: ground stats outside the matchup math (kept, logged only): %s" % ", ".join(
            "%s (%s)" % (k, " ".join(sorted(set(v)))) for k, v in sorted(unk.items())))
    imm = {g: a for g, a in (eff.get("immune") or {}).items() if g != "INVALID_GROUND_TYPE"}
    if imm:
        by = {}
        for g, a in imm.items():
            by.setdefault(a, []).append(g)
        out.append("GRD2: ground penalty immune attributes: %s" % ", ".join(
            "%s on %s" % (a, " ".join(sorted(gs))) for a, gs in sorted(by.items())))
    if eff.get("unit_group"):
        out.append("GRD2: ground stat groups %s, %d units in a group" % (
            " ".join(sorted(eff.get("stat_group") or {})), len(eff["unit_group"])))
    if eff.get("env"):
        out.append("GRD2: ground kv rules (kept, not in the math): %s" % ", ".join(
            "%s %s" % (k, _fmt(v) if isinstance(v, (int, float)) else v) for k, v in sorted(eff["env"].items())))
    if eff.get("grd2_error"):
        out.append("GRD2: reading error %s (the base tables still apply)" % eff["grd2_error"])
    return out


def log_once(tac, eff):
    """Writes the GRD2 lines once per battle (tactician)."""
    if not GRD2_ON or not eff or tac.__dict__.get("_grd2_logged"):
        return
    tac.__dict__["_grd2_logged"] = True
    try:
        for s in lines(eff):
            tac.log(s)
    except Exception:  # noqa
        pass
