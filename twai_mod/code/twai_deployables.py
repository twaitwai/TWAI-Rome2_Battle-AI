# -*- coding: utf-8 -*-
"""twai_deployables.py - DPL2: which battlefield deployables each side has, from the campaign situation (30.11.).

Why (owner 30.11.): the DPL1 probe showed that the placed deployables are not visible to the battle script
(bm:buildings() empty, no list function). The owner: in DeI the deployables come from the situation, e.g. the
defender of a settlement (also when he sallies out) or an ambush (fireballs). In his test battle (sally out of a
settlement he attacked) the defender had fire pits, stakes, barricades, deadfall traps, caltrops and slowing stones.

Data chain (campaign tables of the active packs, built once into twai_deployables.json by build()):
  stance x culture/subculture/faction (campaign_stance_effects_junctions) -> effect bundle
  -> effects with a count (effect_bundles_to_effects_junctions, scope this_army)
  -> deployables enabled by the effect (effect_bonus_value_battlefield_deployables_junctions)
  -> deployable values (deployables: hit points, kill chance, ...).
  Faction -> subculture (factions), subculture -> culture (cultures_subcultures).
The stance comes from the situation in twai_prebattle.txt: defender in a settlement or with a garrison residence ->
MILITARY_FORCE_SITUATIONAL_STANCE_GARRISON; ambush battle -> attacker MILITARY_FORCE_ACTIVE_STANCE_TYPE_AMBUSH;
fort battle (FORT1, tac.battle["fort"]) -> defender MILITARY_FORCE_ACTIVE_STANCE_TYPE_SET_CAMP.
Only the kinds and counts are known, never the positions (placed by the game AI or the player in the deployment).
Counts are maximums: the game AI may place fewer (game test 30.11.). A side without a military force with a general
(settlement garrison only: twai_genfind nogen_armies or <side>.has_military_force=false) has no stance and none.

Hooks: twai_general2.setup calls setup() (log line "DPL2: ..."), twai_startplan.start_text adds start_lines().
State: tac._dpl2. Switch DPL2_ON: off, nothing changes. Never raises ("DPL2 error: ...").
Build: python twai_deployables.py --dump <twai_packdump> --schema <schema_rom2.ron> --used-mods <game>/used_mods.txt
       [--out twai_mod/data/twai_deployables.json]
"""
import json
import os

try:   # ATTFIX1: per game (Attila: twai_game); Rome II has no twai_game.py and keeps the values below
    import twai_game as _GM
except ImportError:
    _GM = None
PER_SET = bool(getattr(_GM, "DEPLOYABLES_PER_SET", False))   # Attila: twai_deployables_<set>.json built by AB1, no old file
SCOPE = getattr(_GM, "DEPLOYABLES_SCOPE", "this_army")        # effect scope of a bundle row that counts
SKIP_ZERO = bool(getattr(_GM, "DEPLOYABLES_SKIP_ZERO", False))   # a row with count 0 gives no deployable

DPL2_ON = True

DATA = "twai_deployables.json"
BASE_PACKS = ("data.pack",)   # the game itself, lowest priority (data_rome2.pack in the dump is a copy of it)
GARRISON = "MILITARY_FORCE_SITUATIONAL_STANCE_GARRISON"
AMBUSH = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_AMBUSH"
SET_CAMP = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_SET_CAMP"
STANCE_WORD = {GARRISON: "garrison", AMBUSH: "ambush", SET_CAMP: "fortified camp"}
VALUE_KEYS = ("hitpoints", "kill_chance", "min_columns", "min_rows", "how")


# ---------------------------------------------------------------- build (from the pack dump)

def _table_rows(dump, pack, table, schema):
    import twai_db
    d = os.path.join(dump, pack, "db", table + "_tables")
    out = []
    if not os.path.isdir(d):
        return out
    name = table + "_tables" if table + "_tables" in schema else table
    for f in sorted(os.listdir(d)):
        with open(os.path.join(d, f), "rb") as fh:
            _v, rows = twai_db.read_table(fh.read(), name, schema)
        out.extend(rows)
    return out


def _merged(dump, packs, table, schema, key):
    """Rows of all packs, highest priority first; a row whose key a higher pack already gave is dropped."""
    seen, out = set(), []
    for p in packs:
        for r in _table_rows(dump, p, table, schema):
            k = key(r)
            if k not in seen:
                seen.add(k)
                out.append(r)
    return out


def build(dump, packs, schema):
    """twai_deployables.json content. packs: highest priority first (mods of used_mods.txt, then data.pack)."""
    packs = [p for p in packs if os.path.isdir(os.path.join(dump, p))]
    dep = {}
    for r in _merged(dump, packs, "deployables", schema, lambda r: r.get("key")):
        dep[r["key"]] = {k: r.get(k) for k in VALUE_KEYS}
    eff = {}
    for r in _merged(dump, packs, "effect_bonus_value_battlefield_deployables_junctions", schema,
                     lambda r: (r.get("effect"), r.get("battlefield_deployable"), r.get("bonus_value_id"))):
        eff.setdefault(r["effect"], [])
        if r["battlefield_deployable"] not in eff[r["effect"]]:
            eff[r["effect"]].append(r["battlefield_deployable"])
    bundles = {}
    for r in _merged(dump, packs, "effect_bundles_to_effects_junctions", schema,
                     lambda r: (r.get("effect_bundle_key"), r.get("effect_key"))):
        if r.get("effect_key") in eff and str(r.get("effect_scope") or "").startswith(SCOPE):
            if SKIP_ZERO and int(round(r.get("value") or 0)) <= 0:
                continue   # ATTFIX1: Attila lists every deployable in every stance bundle, most with count 0
            b = bundles.setdefault(r["effect_bundle_key"], {})
            for d in eff[r["effect_key"]]:
                b[d] = b.get(d, 0) + int(round(r.get("value") or 0))
    stances = []
    for r in _merged(dump, packs, "campaign_stance_effects_junctions", schema,
                     lambda r: (r.get("stance"), r.get("culture"), r.get("subculture"), r.get("faction"))):
        if r.get("stance") in STANCE_WORD:
            stances.append({k: r.get(k) for k in ("stance", "culture", "subculture", "faction", "effect_bundle")})
    fac = {r["key"]: r.get("subculture") for r in _merged(dump, packs, "factions", schema, lambda r: r.get("key"))}
    sub = {r["subculture"]: r.get("culture") for r in _merged(dump, packs, "cultures_subcultures", schema,
                                                               lambda r: r.get("subculture"))}
    return {"packs": packs, "deployables": dep, "effects": eff, "bundles": bundles, "stances": stances,
            "factions": fac, "subcultures": sub}


# ---------------------------------------------------------------- lookup

def set_file(game_dir):
    """ATTFIX1: path of twai_deployables_<set>.json of the active unit set (manifest key "deployables"), or None."""
    try:
        import twai_unitset as US
        return US.choose(game_dir).get("files", {}).get("deployables")
    except Exception:  # noqa
        return None


def missing_text():
    return ("no deployables file built for the active unit set (AB1 builds it; the Rome II file is not used)" if PER_SET
            else "no " + DATA)


def load(game_dir):
    """twai_deployables.json from the data folder (twai_paths.data_path) or next to this file; None without it.
    ATTFIX1 (Attila, PER_SET): only the file AB1 built for the active unit set; never the old Rome II file."""
    if PER_SET:
        p = set_file(game_dir)
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError, TypeError):
            return None
    cands = []
    try:
        import twai_paths as P
        cands.append(P.data_path(game_dir, DATA))
    except Exception:  # noqa
        pass
    here = os.path.dirname(os.path.abspath(__file__))
    cands += [os.path.join(here, "..", "data", DATA), os.path.join(here, DATA)]
    for p in cands:
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            continue
    return None


def bundle_of(data, stance, faction):
    """The effect bundle of a stance for a faction: the most specific row (faction > subculture > culture > any)."""
    sc = (data.get("factions") or {}).get(faction)
    cu = (data.get("subcultures") or {}).get(sc)
    best, rank = None, -1
    for r in data.get("stances") or []:
        if r.get("stance") != stance:
            continue
        if r.get("faction") and r["faction"] != faction:
            continue
        if r.get("subculture") and r["subculture"] != sc:
            continue
        if r.get("culture") and r["culture"] != cu:
            continue
        k = 3 if r.get("faction") else 2 if r.get("subculture") else 1 if r.get("culture") else 0
        if k > rank:
            best, rank = r.get("effect_bundle"), k
    return best


def kv_of(lines):
    kv = {}
    for l in lines or []:
        if "=" in l:
            k, v = l.split("=", 1)
            kv.setdefault(k.strip(), v.strip())
    return kv


def _true(v):
    return str(v).strip().lower() == "true"


def stances(kv, fort=None):
    """{side: stance} from the prebattle values. fort: tac.battle["fort"] ("defender"/"attacker") or None."""
    out = {}
    if _true(kv.get("defender.in_settlement")) or _true(kv.get("defender.has_garrison_residence")):
        out["defender"] = GARRISON
    if fort in ("defender", "attacker"):
        out["defender"] = SET_CAMP
    if _true(kv.get("pb.ambush_battle")):
        out["attacker"] = AMBUSH
    return out


def garrison_only(kv, side, ai, st=None):
    """True when the side fights without a military force with a general (settlement garrison only): no stance.
    Battle state first (twai_genfind: every army of the side without a general), then the prebattle value."""
    if _false(kv.get(side + ".has_military_force")):
        return True
    if st:
        import twai_genfind as GN
        return GN.side_without_general(st, "A" if ai else "E")
    return False


def _false(v):
    return str(v).strip().lower() == "false"


def expect(data, kv, fort=None, st=None):
    """{side: {"faction", "stance", "bundle", "items" {deployable: count}, "ai", "reason"}} for both sides.
    st: battle state with "nogen_armies" (twai_genfind.mark) or None. Counts are maximums: the AI may place fewer."""
    player = kv.get("player_faction", "")
    sts = stances(kv, fort)
    out = {}
    for side in ("attacker", "defender"):
        fac = kv.get(side + ".faction", "")
        ai = bool(fac) and fac not in ("-", "nil") and player not in ("", "-", "nil") and fac != player
        known = ai or (bool(fac) and fac == player)
        s = sts.get(side)
        reason = None
        if s and garrison_only(kv, side, ai, st if known else None):
            s, reason = None, "garrison only"
        b = bundle_of(data, s, fac) if s else None
        items = dict((data.get("bundles") or {}).get(b) or {}) if b else {}
        out[side] = {"faction": fac, "stance": s, "bundle": b, "items": items, "ai": ai, "reason": reason}
    return out


def short(key):
    return key[len("deployable_"):] if key.startswith("deployable_") else key


def items_text(items):
    return ", ".join("up to %d %s" % (v, short(k)) for k, v in sorted(items.items())) or "none"


def side_text(e):
    if not e.get("stance"):
        return "none (%s)" % (e.get("reason") or "no deployable situation")
    return "%s (%s stance, bundle %s)" % (items_text(e["items"]), STANCE_WORD[e["stance"]], e.get("bundle") or "none")


# ---------------------------------------------------------------- hooks

def _state(tac):
    return tac.__dict__.setdefault("_dpl2", {"exp": None, "lines": None, "data": None, "kv": None, "fort": None})


def setup(tac, game_dir, log=None, lines=None, st=None):
    """twai_general2.setup: read the prebattle, expect the deployables of both sides, one log line. Never raises."""
    if not DPL2_ON:
        return None
    try:
        s = _state(tac)
        if lines is None:
            import twai_genabil as GA
            lines, _eff = GA.read_prebattle(game_dir)
        data = load(game_dir)
        if not lines or not data:
            if log:
                log("DPL2: deployables unknown (%s)" % ("no twai_prebattle.txt" if not lines else missing_text()))
            return None
        s["data"], s["kv"] = data, kv_of(lines)
        s["exp"] = expect(data, s["kv"], st=st)
        if log:
            log("DPL2: " + summary(s["exp"]))
        return s["exp"]
    except Exception as e:  # noqa
        if log:
            log("DPL2 error: %s" % e)
        return None


def summary(exp):
    parts = []
    for side in ("attacker", "defender"):
        e = exp[side]
        parts.append("%s %s %s: %s" % ("AI" if e["ai"] else "player", side, e["faction"] or "?", side_text(e)))
    return "; ".join(parts)


def start_lines(tac, st=None):
    """START PLAN DATA line for Claude (twai_startplan.start_text); [] when nobody has deployables. Never raises."""
    if not DPL2_ON:
        return []
    try:
        s = tac.__dict__.get("_dpl2")
        if not s or not s.get("data"):
            return []
        fort = (getattr(tac, "battle", None) or {}).get("fort")
        if fort != s.get("fort") or st is not None:   # FORT1 is known only in the deployment: recompute with it
            s["fort"] = fort
            s["exp"] = expect(s["data"], s["kv"], fort, st)
        exp = s["exp"]
        mine = [e for e in exp.values() if e["ai"]]
        his = [e for e in exp.values() if not e["ai"]]
        if not any(e["items"] for e in mine + his):
            return []
        dep = s["data"].get("deployables") or {}

        def one(es):
            e = es[0] if es else {}
            if not e.get("items"):
                return "none"
            return ", ".join("up to %d %s (kill chance %s, hit points %s)" % (
                v, short(k), (dep.get(k) or {}).get("kill_chance", "?"), (dep.get(k) or {}).get("hitpoints", "?"))
                for k, v in sorted(e["items"].items())) + " from the %s stance" % STANCE_WORD[e["stance"]]
        return ["DEPLOYABLES (DPL2, from the campaign situation; kinds and counts only, positions unknown, placed in the "
                "deployment zone before the battle; the game AI places some or all of them): yours %s; his %s." % (
                    one(mine), one(his))]
    except Exception:  # noqa
        return []


# ---------------------------------------------------------------- CLI

def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="DPL2: build twai_deployables.json from the pack dump")
    ap.add_argument("--dump", required=True, help="pack dump folder (one folder per pack with db/<table>_tables/)")
    ap.add_argument("--schema", required=True, help="schema_rom2.ron")
    ap.add_argument("--used-mods", default=None, help="used_mods.txt: mod packs in load order (first = highest)")
    ap.add_argument("--packs", nargs="*", default=None, help="mod packs, highest priority first (instead of --used-mods)")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", DATA))
    a = ap.parse_args(argv)
    import twai_db
    import twai_units_build as UB
    mods = list(a.packs or [])
    if a.used_mods:
        mods = UB.read_used_mods(a.used_mods)
    data = build(a.dump, mods + list(BASE_PACKS), twai_db.load_schema(a.schema))
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, sort_keys=True)
    print("DPL2: %s written: packs %s, %d deployables, %d bundles, %d stance rows, %d factions" % (
        os.path.normpath(a.out), ", ".join(data["packs"]), len(data["deployables"]), len(data["bundles"]),
        len(data["stances"]), len(data["factions"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
