"""twai_cityproof.py (package GT1): with no campaign data a city map that PB1 only guessed makes no siege.

Game test 20261129_163307 (owner: a field battle, the player attacks, the AI defends): the campaign script wrote no
twai_prebattle.txt (it starts on the campaign UI, after the pre-battle window of the loaded save had opened; Lua fix
proposal in twai_dev/docs/GT1_20261129.md). PB1 screen moved the file of 22.11. aside, so the battle type was
unknown. PB1 city_fallback then tested the remembered city models against the deployment and picked
settlement_persian_cities/persian_city_a large (points 1.40, defenders inside 70 %, in zone ?). battle_for made the
battle "SIEGE, AI defends". SO2 knew the pick was weak, but no terrain map of this battle came (all three loading
screen photos were empty), so the guess stayed: the whole battle ran in siege mode on open ground (gate blocks and
street chokes 380 to 580 m away, pikes and hoplites marching there with the phalanx off). The large city models
cover much of the map round the origin, so a field deployment often stands "inside" them: both PB1 picks of all game
tests were wrong (18.11.: 81 %, 29.11.: 70 %, both "in zone ?").

Rule, only while the battle type is unknown (tac.battle None, no campaign data): a PB1 pick becomes the city map and
the battle type only with proof (proof()):
  1. the zone check: the pick has a zone share of at least SIEGE_CITY_INSIDE_MIN (the template knows both
     deployment zones and both armies stand in theirs), or
  2. the pick is the city map the map evaluation already loaded for this battle (photo city map), or
  3. a terrain map of this battle (pass 2, made after the click on Attack: twai_terrain.newest_map) shows walls or
     gates (gate, tower or breach points, wall or gate cells); for a model without walls any settlement feature of
     twai_battlefield.terrain_settlement counts.
Without proof the pick is held (gate() False): no city map, no battle type, the battle stays a field battle (field
profile, field prompt). retry() looks at the terrain map again every RECHECK_S seconds for HOLD_S seconds; a map with
walls or gates that comes later applies the held pick then. Campaign data (a fresh twai_prebattle.txt says siege, AI
defends) is never touched: PB1 then only picks the model, as before.
Hooks: twai_prebattle_check.city_fallback (retry at the top, gate before apply_city). Switch CITYPROOF_ON (default
True). Off: PB1 sets the siege from any fitting pick, as before.
PB1b second guard (07.12.): with campaign data settlement_unfortified a walled model is refused (switch
twai_prebattle_check.PB1B_ON).
"""
import time

CITYPROOF_ON = True
RECHECK_S = 2.0          # a held pick: look for a terrain map with walls or gates again after this many seconds
HOLD_S = 300.0           # ... for this long after the pick
WALL_POINTS = ("gate", "tower", "breach")   # terrain map points that prove a wall (legend twai_map_legend.json)
WALL_CHARS = "MD"                           # wall and gate cells


def _say(cmd, text):
    fn = getattr(cmd, "log", None)
    if fn:
        try:
            fn(text)
        except Exception:  # noqa
            pass


def _name(m):
    return "%s %s" % (getattr(m, "tile", "?"), getattr(m, "size", "?"))


def _fit_text(fit):
    z = fit[2] if len(fit) > 2 else None
    return "points %.2f, defenders inside %.0f %%, in zone %s" % (
        fit[0], 100 * fit[1], "?" if z is None else "%.0f %%" % (100 * z))


def walls_on_map(ter, walled=True):
    """Description of wall or gate features on a terrain pass 2 result (dict), or None. walled False: any settlement
    feature of twai_battlefield.terrain_settlement (a model without walls)."""
    if not isinstance(ter, dict):
        return None
    if not walled:
        import twai_battlefield as BF
        return BF.terrain_settlement(ter)
    pts = sorted(set(p.get("kind") for p in ter.get("points") or []
                     if isinstance(p, dict) and p.get("kind") in WALL_POINTS))
    if pts:
        return "map points " + ", ".join(pts)
    cells = sum(sum(r.count(c) for c in WALL_CHARS) for r in ter.get("terrain") or [] if isinstance(r, str))
    if cells:
        return "%d wall or gate cells on the map" % cells
    return None


def _terrain(cmd, ter):
    if ter is not None:
        return ter
    try:
        import twai_battlefield as BF
        return BF.newest_terrain(getattr(cmd, "dir", None))
    except Exception:  # noqa
        return None


def proof(cmd, fit, m, loaded=None, ter=None):
    """Why pick m (fit as Tactician.city_fit) is a city of this battle, or None. loaded: tac.city before the pick (the
    map evaluation's city map); ter: terrain pass 2 of this battle (None: the newest one)."""
    import twai_tactics as T
    z = fit[2] if len(fit) > 2 else None
    if z is not None and z >= T.SIEGE_CITY_INSIDE_MIN:
        return "zone check %.0f %%" % (100 * z)
    if loaded is not None and m is loaded:
        return "the city map of the map evaluation"
    w = walls_on_map(_terrain(cmd, ter), getattr(m, "inside", None) is not None)
    return ("terrain map of this battle: " + w) if w else None


def _village_walled(tac, m):
    """PB1b (switch twai_prebattle_check.PB1B_ON): True for a walled model m in a settlement_unfortified battle."""
    import twai_prebattle_check as PC
    import twai_village as V
    return (PC.PB1B_ON and getattr(m, "inside", None) is not None
            and (tac.battle or {}).get("battle_type") in V.VIL1_BATTLE_TYPES)


def gate(cmd, fit, m, loaded=None, now=None, ter=None):
    """city_fallback before apply_city: True = apply (campaign data, or proof), False = the pick is held."""
    tac = cmd.tac
    if getattr(tac, "battle", None) is not None:
        if _village_walled(tac, m):      # PB1b second guard: a walled model contradicts a village battle type
            _say(cmd, "GT1: city map %s has walls, but the campaign says %s: not set" % (
                _name(m), tac.battle.get("battle_type")))
            return False
        return True                      # campaign data: the battle type is known, PB1 only picks the model
    why = proof(cmd, fit, m, loaded, ter)
    if why:
        _say(cmd, "GT1: city map %s from the deployment has proof (%s): city map and battle type set" % (_name(m), why))
        return True
    now = time.time() if now is None else now
    cmd._gt1_hold = {"fit": fit, "m": m, "t0": now, "next": now + RECHECK_S}
    _say(cmd, "GT1: city map %s fits the deployment only weakly (%s) and there is no campaign data: no zone check, no "
              "city map of the map evaluation, no terrain map with walls or gates, so no proof of a settlement: no city "
              "map, the battle stays a field battle" % (_name(m), _fit_text(fit)))
    return False


def retry(cmd, now=None, ter=None):
    """city_fallback at the top: (fit, model) of the held pick once a terrain map of this battle shows walls or gates,
    else None. The hold ends with campaign data, another city map or after HOLD_S."""
    h = getattr(cmd, "_gt1_hold", None)
    if not h:
        return None
    now = time.time() if now is None else now
    tac = cmd.tac
    if getattr(tac, "battle", None) is not None or getattr(tac, "city", None) is not None or now - h["t0"] > HOLD_S:
        cmd._gt1_hold = None
        return None
    if now < h["next"]:
        return None
    h["next"] = now + RECHECK_S
    w = walls_on_map(_terrain(cmd, ter), getattr(h["m"], "inside", None) is not None)
    if not w:
        return None
    cmd._gt1_hold = None
    _say(cmd, "GT1: the terrain map of this battle shows a settlement (%s): the held city map %s is set now" % (
        w, _name(h["m"])))
    return h["fit"], h["m"]
