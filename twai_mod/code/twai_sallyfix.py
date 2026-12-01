"""twai_sallyfix.py (package SO2): a city map that PB1 only guessed from the deployment is no settlement evidence.

Game test 20261118_221526, battle 2 (22:50): the battle was fought on an open field map, TWAI defended a city that was
not there (wall places, gates). The chain:
1. No twai_prebattle.txt was written for this battle. The file of 22:49:19 described the pending battle before it
   (player army of 9 units; this battle had one player army of 6 units from the first tick to the end), so PB1
   (twai_prebattle_check.screen) moved it aside: right, the battle type was unknown.
2. PB1 city_fallback tested the remembered city models against the deployment and picked persian_city_a large
   (81 % of the AI inside, "in zone ?"). battle_for made the battle "settlement_standard, AI defends" (pb1 flag).
3. SO1 (twai_battlefield.check) saw tac.city and kept the siege ("city map loaded"), and its "campaign said
   settlement_standard" was PB1's guess too: circular. The terrain pass 2 at 22:50:31 showed open ground.

SO2 rules (hooks: twai_prebattle_check.apply_city, twai_battlefield.check, twai_general2.Commander.so1):
- weak_guess(tac): tac.city is PB1's pick without a zone match (zone share None), or the battle type is PB1's guess
  (tac.battle["pb1"]) and the city is not a pick with a zone match. A pick with a zone match stays a city map.
- For a weak guess SO1 ignores the loaded city map. A *_city.json of this battle, b= lines or a twai_stadt_ziele.txt
  of this battle still count. Then SO1 needs positive open ground: a terrain pass 2 map made for this battle
  (created at most MAP_LEAD_S before the first SO2 check) without settlement features. No such map: the guess stays.
- After the switch drop_city() removes the guessed city, its place names, bounds and the siege state (siege_on,
  siege roles, gate blocks) from the tactician and the twai_terrain LAST_* cache. reset_terrain() removes PB1's city
  text from the commander and loads the field terrain map, so the next question (new conversation, SO1 review) has
  the field prompt and the real map.
Why PB1 still guesses with "in zone ?": all six remembered models have two deployment zones, but the square of
persian_city_a (all sizes) lies in both, so city_fit never has a zone share for that template, also in a real assault.
Refusing such picks would switch the PB1 fallback off for those cities; the terrain cross check removes a wrong pick.
Switch SALLYFIX_ON (default True). Off: SO1 counts any loaded city map, as before.
"""
import time

SALLYFIX_ON = True
MAP_LEAD_S = 180.0      # terrain map or twai_stadt_ziele.txt made this long before the first SO2 check: this battle
SIEGE_STATE = {"siege_roles": dict, "gates_hot": set, "sally": set, "wall_track": dict, "shooter_wait": dict,
               "stuck_t": dict}


def _say(log, text):
    if log:
        try:
            log(text)
        except Exception:  # noqa
            pass


def _name(m):
    return "%s %s" % (getattr(m, "tile", "?"), getattr(m, "size", "?"))


def remember_pick(tac, m, fit):
    """PB1 apply_city: which model was picked from the deployment and its zone share (None: no zone check)."""
    tac._so2_pick = (m, fit[2] if fit and len(fit) > 2 else None)


def weak_guess(tac):
    """True if tac.city is only PB1's guess from the deployment without a zone match."""
    c = getattr(tac, "city", None)
    if c is None:
        return False
    pick = getattr(tac, "_so2_pick", None)
    if pick and c is pick[0]:
        return pick[1] is None
    return bool((getattr(tac, "battle", None) or {}).get("pb1"))


def first_seen(tac, now):
    t = getattr(tac, "_so2_t0", None)
    if t is None:
        t = tac._so2_t0 = now
    return t


def prepare(tac, bt, t0, now, log=None):
    """SO1 check with a weak guess: label for the log line and the time reference for twai_stadt_ziele.txt (the
    prebattle file is gone, the battle start t0 is unknown in the deployment). Logs once per battle."""
    if not getattr(tac, "_so2_noted", False):
        tac._so2_noted = True
        _say(log, "SO2: city map %s was only guessed from the deployment (PB1, no zone check): it is no settlement "
                  "evidence, the terrain map of this battle decides" % _name(tac.city))
    lab = bt + (" (PB1 guess, no campaign data)" if (tac.battle or {}).get("pb1") else " (city map guessed by PB1)")
    return lab, (t0 if t0 is not None else first_seen(tac, now) - MAP_LEAD_S)


def no_open_map(tac, ter, now=None):
    """Reason why a weak guess stays (no terrain map of this battle to check it), or None (ter decides)."""
    now = time.time() if now is None else now
    if not isinstance(ter, dict):
        return "SO2: city map only guessed, no terrain map of this battle to check it"
    made = ter.get("created")
    if isinstance(made, (int, float)) and made < first_seen(tac, now) - MAP_LEAD_S:
        return "SO2: city map only guessed, the newest terrain map is from an earlier battle"
    return None


def drop_city(tac, game_dir=None, log=None):
    """After SO1 switched a weakly guessed city battle to the field: guessed city map and siege state go."""
    c = tac.city
    tac.city = tac.place_fn = tac.map_bounds = None
    tac.city_ok = tac.city_note = tac.on_city_change = None
    tac.siege_on = False
    for k, make in SIEGE_STATE.items():
        if hasattr(tac, k):
            setattr(tac, k, make())
    tac._so2_dropped = True
    try:
        import twai_terrain as TR
        for cache in (TR.LAST_CITY, TR.LAST_PLACE, TR.LAST_BOUNDS):
            cache.pop(game_dir, None)
    except Exception:  # noqa
        pass
    b = tac.battle or {}
    if b.get("pb1"):
        b["text"] = ("BATTLE TYPE FIELD (no campaign data; the city map was only guessed from the deployment, the "
                     "battlefield is open ground); you " + ("attack" if b.get("ai") == "attacker" else "defend"))
    _say(log, "SO2: city map %s was only guessed from the deployment and the terrain map of this battle shows open "
              "ground: city map, place names, gate blocks and siege mode dropped" % _name(c))


def reset_terrain(cmd, st=None):
    """Commander.so1 after drop_city: PB1's city text is not the terrain map; load the field map for the next question."""
    tac = getattr(cmd, "tac", None)
    if not getattr(tac, "_so2_dropped", False) or getattr(cmd, "_so2_terrain", False):
        return False
    cmd._so2_terrain = True
    cmd.terrain_text = cmd.pending_terrain = None
    cmd.terrain_sent = False
    txt = None
    if getattr(cmd, "terrain", None) is not None and hasattr(cmd, "try_terrain"):
        try:
            txt = cmd.try_terrain(st)
        except Exception:  # noqa
            txt = None
    _say(getattr(cmd, "log", None), "SO2: guessed city text removed, %s" % (
        "terrain map of this battle loaded for Claude" if txt else "the terrain map follows with the next question"))
    return True
