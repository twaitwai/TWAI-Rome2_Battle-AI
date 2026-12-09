"""twai_prebattle_check.py (package PB1): is twai_prebattle.txt about this battle?

The campaign script writes twai_prebattle.txt before a battle. In game test 20261113_012904 (battle 1) the file still
described the pending battle before (Arretium, the owner chose encircle, no battle): the Brundisium assault ran as a
field battle without a city map. Campaign script 3c now marks a battle that is gone (line not_fought=...) and lets the
next pending battle write at once. This module is the Python guard behind it.

1. screen(cmd, st), at the battle start (Commander.setup, before anything reads the file). The file is stale when
   - the campaign script marked it (not_fought=...),
   - it is older than PB_MAX_AGE_S,
   - the role does not fit: player_faction is known but neither attacker.faction nor defender.faction,
   - the roster does not fit. In the first ROSTER_MAX_TICK bridge ticks each side's armies in the battle (ids
     A<n>.x / E<n>.x, ships not counted) are compared with the unit counts in the file (attacker.units,
     defender.units; the player's side from player_faction). Each side needs one army with at least its count
     minus ROSTER_TOL (units already lost). Extra units never make the file stale: a settlement garrison comes on
     top, and reinforcements that arrive at the map edge behind army 1 can already sit in army 1 at tick 15
     (owner answer 17.11.). Later ticks: no roster verdict.
   The battle state has no faction names, and unit key prefixes are no mod values: so the faction match is only the
   role (player_faction is attacker or defender) plus the roster. A stale file is moved to twai_prebattle_stale.txt.
   All readers (battle type, commanders, general abilities, region of the city map) then see no campaign data. The
   reasons go into the log. A "break siege" (the besieger withdraws) is gone like a withdraw: any
   not_fought=<button> mark counts, whatever the button is called (there is no button list in Python).
2. city_fallback(cmd, st), in the deployment and the battle tick. If the AI defends a siege without a city map (or
   the tactician discarded it), or the battle type is unknown (then a city map from the photo is not checked by
   check_city either): the city models of the remembered regions (twai_karten/_regionen.json, every size of each
   template) load in a background thread (about 1 s each; all 129 models would take about 2 minutes).
   Tactician.city_fit checks them and a city map that is already loaded against the deployment, with the AI as the
   defender. The best fitting model (SIEGE_CITY_INSIDE_MIN, as check_city) becomes the city map. An unknown battle
   type becomes "siege, AI defends". Unless screen discarded the file, the fallback first waits PB_FIT_WAIT_S for
   the photo and region lookup. A new city map after a pick without a fit is tested once more.
Switch PB1_ON (default True, owner wish 17.11.; game test G-PB1 still open).
PB1b (owner game test 07.12., battle C): a village battle (campaign battle type settlement_unfortified, or
twai_village.village says village) never gets a remembered city model. VIL1 keeps its model in tac._vil1, so tac.city
stays None there and the fallback used to apply a walled model, which put the whole defence into siege mode (gates,
walls, passages far from the square). _wants is False then, with one "PB1b:" log line. Switch PB1B_ON (default True).
"""
import os
import sys
import threading
import time

import twai_cityproof as CP  # GT1: no campaign data: a pick makes a siege only with proof (zone, photo map, walls)
import twai_sallyfix as SF   # SO2: remember the pick and its zone share (a guess without zone check is weak)
import twai_tactics as T

PB1_ON = True
PB1B_ON = True       # PB1b: no remembered city model in a village battle (settlement_unfortified)

PREBATTLE = "twai_prebattle.txt"
STALE = "twai_prebattle_stale.txt"
TARGETS = "twai_stadt_ziele.txt"        # city targets for the bridge (twai_terrain.write_probe_targets)
TARGETS_STALE = "twai_stadt_ziele_stale.txt"
PB_MAX_AGE_S = 1800.0     # same limit as twai_general2 / battle_kind (30 min)
ROSTER_TOL = 1            # units an army may have fewer than in the file (already lost); more is always fine
ROSTER_MAX_TICK = 15      # roster verdict only this early (bridge ticks, 1 s); 16.11.: 8 units joined E1 after 18 s
PB_FIT_WAIT_S = 40.0      # valid file, AI defends, no city map: wait this long (region fallback after 30 s) first
SPREAD_MIN_M = 20.0       # AI units closer together than this: placeholder before the deployment (as check_city)
CITY_KINDS = ("siege", "settlement")


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def read_kv(path):
    """(dict of the key=value lines, mtime) of the prebattle file, or (None, None) without a file. A key that comes
    more than once (attacker.trait) keeps its last value."""
    try:
        mt = os.path.getmtime(path)
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            kv = dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l)
        return kv, mt
    except OSError:
        return None, None


def player_role(kv):
    """'attacker' or 'defender' for the player from player_faction, None if unknown."""
    pl = kv.get("player_faction")
    if not pl or pl in ("nil", "-"):
        return None
    if kv.get("attacker.faction") == pl:
        return "attacker"
    if kv.get("defender.faction") == pl:
        return "defender"
    return None


def armies(st):
    """{"A": {army number: units}, "E": {...}} from the unit ids (A1.3 = side A, army 1). Ships do not count."""
    out = {"A": {}, "E": {}}
    for u in (st or {}).get("units") or []:
        if u.get("kind") == "ship":
            continue
        uid = str(u.get("id", ""))
        side = u.get("side") or uid[:1]
        a = _int(uid[1:].split(".", 1)[0])
        if side in out and a is not None:
            out[side][a] = out[side].get(a, 0) + 1
    return out


def roster_reason(kv, st):
    """Text if the armies in the battle do not fit the unit counts in the file, else None (also: no verdict)."""
    pr = player_role(kv)
    tick = (st or {}).get("tick")
    if pr is None or tick is None or tick > ROSTER_MAX_TICK:
        return None
    arm = armies(st)
    if not arm["A"] or not arm["E"]:
        return None
    for side, role in (("E", pr), ("A", "defender" if pr == "attacker" else "attacker")):
        n = _int(kv.get(role + ".units"))
        if not n or n <= 0:
            continue
        live = sorted(arm[side].values())
        if max(live) < n - ROSTER_TOL:      # fewer only: garrison and early reinforcements in army 1 are fine
            who = "player" if side == "E" else "AI"
            return "%s %s (%s) has %d units in the file, armies in the battle %s" % (
                who, role, kv.get(role + ".faction", "?"), n, "/".join(str(c) for c in live))
    return None


def role_reason(kv):
    """Text if player_faction is known but is neither the attacker nor the defender in the file, else None."""
    pl = kv.get("player_faction")
    if not pl or pl in ("nil", "-") or player_role(kv) is not None:
        return None
    return "player faction %s is neither attacker (%s) nor defender (%s) in the file" % (
        pl, kv.get("attacker.faction", "?"), kv.get("defender.faction", "?"))


def reasons(kv, st, mtime=None, now=None):
    """Why the prebattle file is not about this battle (empty list: plausible)."""
    out = []
    if "not_fought" in kv:
        out.append("marked by the campaign script: not fought (%s)" % kv.get("not_fought"))
    now = time.time() if now is None else now
    if mtime is not None and now - mtime > PB_MAX_AGE_S:
        out.append("written %.0f min before the battle" % ((now - mtime) / 60.0))
    # role_reason alone is not a reason: the player may join as an allied reinforcement (screen() only logs it).
    r = roster_reason(kv, st)
    if r:
        out.append(r)
    return out


def _log(cmd, text):
    try:
        (getattr(cmd, "log", None) or print)(text)
    except Exception:  # noqa
        pass


def screen(cmd, st, now=None):
    """PB1 check at the battle start. True if the file was stale (then moved to twai_prebattle_stale.txt)."""
    cmd._pb1_gone = False
    p = os.path.join(cmd.dir, PREBATTLE)
    kv, mt = read_kv(p)
    if kv is None:
        return False
    why = reasons(kv, st, mt, now)
    rr = role_reason(kv)
    if rr:
        _log(cmd, "PB1 note: " + rr + " (allied reinforcement? file kept)")
    region = kv.get("defender.region") or kv.get("attacker.region") or "?"
    if not why:
        _log(cmd, "PB1: twai_prebattle.txt fits this battle (%s, region %s, written %s)" % (
            kv.get("pb.battle_type", "?"), region, kv.get("clock", "?")))
        return False
    try:
        os.replace(p, os.path.join(cmd.dir, STALE))
        where = "moved to " + STALE
    except OSError as e:
        where = "could not be moved (%s), the old readers still use it" % e
    cmd._pb1_gone = True
    _log(cmd, "PB1 WARNING: twai_prebattle.txt is not about this battle (%s; file: %s, region %s, written %s by %s): "
              "campaign data ignored, %s" % ("; ".join(why), kv.get("pb.battle_type", "?"), region,
                                             kv.get("clock", "?"), kv.get("event", "?"), where))
    return True


def screen_targets(cmd, now=None):
    """Fix 28.11.: twai_stadt_ziele.txt of an earlier siege must not act in this battle (the bridge reads it for any
    battle). Stale when older than the current prebattle file (minus 1 s), or older than PB_MAX_AGE_S when that file is
    missing or was moved aside. A stale file goes to twai_stadt_ziele_stale.txt. True if moved."""
    p = os.path.join(cmd.dir, TARGETS)
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return False
    try:
        ref = os.path.getmtime(os.path.join(cmd.dir, PREBATTLE))
        old = mt < ref - 1.0
    except OSError:
        old = (now or time.time()) - mt > PB_MAX_AGE_S
    if not old:
        return False
    try:
        os.replace(p, os.path.join(cmd.dir, TARGETS_STALE))
    except OSError as e:
        _log(cmd, "PB1 WARNING: %s is from an earlier battle but could not be moved (%s)" % (TARGETS, e))
        return False
    _log(cmd, "PB1: %s is from an earlier battle: moved to %s" % (TARGETS, TARGETS_STALE))
    return True


# ---------------------------------------------------------------- city map from the deployment

def candidates(game_dir):
    """(tile, size) of every size of the remembered city templates (twai_karten/_regionen.json), remembered first."""
    try:
        import twai_paths as P
        import twai_stadt
        import twai_terrain as TR
        regions = TR.load_regions(game_dir)
        first = [(v.get("tile"), v.get("size")) for v in regions.values() if v.get("tile") and v.get("size")]
        tiles = set(t for t, _s in first)
        more = [ts for ts in twai_stadt.all_cities(P.data_path(game_dir, TR.KARTEN_DIR)) if ts[0] in tiles]
    except Exception:  # noqa
        return []
    out = []
    for ts in first + more:
        if ts not in out:
            out.append(ts)
    return out


def load_models(game_dir, pairs):
    """CityModel for each (tile, size) that loads (slow: about 1 s each, run in a thread)."""
    import twai_paths as P
    import twai_stadt
    import twai_terrain as TR
    karten = P.data_path(game_dir, TR.KARTEN_DIR)
    out = []
    for tile, size in pairs:
        try:
            out.append(twai_stadt.CityModel.get(karten, tile, size))
        except Exception:  # noqa
            pass
    return out


def deployment(st):
    """(AI units, player units) as copies once the AI stands spread out (not the placeholder), else None."""
    units = (st or {}).get("units") or []
    us = [dict(u) for u in units if u.get("side") == "A" and u.get("kind") != "ship" and (u.get("men") or 0) > 0]
    them = [dict(u) for u in units if u.get("side") == "E" and u.get("kind") != "ship" and (u.get("men") or 0) > 0]
    if len(us) < 2 or not them:
        return None
    xs, zs = [u["x"] for u in us], [u["z"] for u in us]
    if max(xs) - min(xs) < SPREAD_MIN_M and max(zs) - min(zs) < SPREAD_MIN_M:
        return None
    return us, them


def pick_city(tac, models, us, them):
    """(fit, model) of the best model with the AI (us) as the defender, or None. fit as Tactician.city_fit."""
    best = None
    for m in models:
        try:
            f = tac.city_fit(m, us, them)
        except Exception:  # noqa
            continue
        if f[1] >= T.SIEGE_CITY_INSIDE_MIN and (f[2] is None or f[2] >= T.SIEGE_CITY_INSIDE_MIN):
            if best is None or f[0] > best[0][0]:
                best = (f, m)
    return best


def battle_for(m):
    """Battle type for an unknown battle on city model m: siege (walls) or settlement, the AI defends."""
    walls = getattr(m, "inside", None) is not None
    b = T.battle_kind(kv={"pb.battle_type": "settlement_standard" if walls else "settlement_unfortified",
                          "player_faction": "player", "attacker.faction": "player", "defender.faction": "ai"})
    b["text"] += " (PB1: from the deployment on the city map, no campaign data)"
    b["pb1"] = True
    return b


class Fit:
    """State of the fallback in one battle: wait start, deployment snapshot, loader thread, result."""

    def __init__(self, now):
        self.t0 = now
        self.snap = None
        self.thread = None
        self.models = None
        self.done = False
        self.tried = None         # tac.city at the last pick

    def start(self, game_dir, pairs, loader=None):
        loader = loader or load_models

        def work():
            try:
                self.models = loader(game_dir, pairs)
            except Exception:  # noqa
                self.models = []
        self.thread = threading.Thread(target=work, name="pb1-city", daemon=True)
        self.thread.start()


def village_battle(tac):
    """PB1b: True when the campaign says village (battle type settlement_unfortified) or twai_village says village."""
    b = getattr(tac, "battle", None)
    if not PB1B_ON or not b:
        return False
    import twai_village as V
    if b.get("battle_type") in V.VIL1_BATTLE_TYPES:
        return True
    try:
        return bool(V.village(tac))
    except Exception:  # noqa
        return False


def _wants(tac, cmd=None):
    """True while the fallback may help: battle type unknown (a loaded city map is unchecked then), or the AI defends
    a siege without a usable city map. PB1b: never in a village battle."""
    b = tac.battle
    if b is None:
        return True
    if village_battle(tac):
        if cmd is not None and not getattr(cmd, "_pb1b_said", False):
            cmd._pb1b_said = True
            _log(cmd, "PB1b: village battle (%s): no walled city model from memory" % b.get("battle_type"))
        return False
    if not (b.get("kind") in CITY_KINDS and b.get("ai") == "defender"):
        return False
    return tac.city is None or tac.city_ok is False


def city_fallback(cmd, st, now=None, loader=None):
    """PB1 fallback (see the module text). Returns the chosen model in the call that applied it, else None."""
    tac = cmd.tac
    now = time.time() if now is None else now
    f = getattr(cmd, "_pb1_fit", None)
    if f is None:
        f = cmd._pb1_fit = Fit(now)
    if f.done and tac.battle is None and tac.city is not None and tac.city is not f.tried:
        f.done = False                       # a city map came after the last pick (photo): test it too
    held = CP.retry(cmd, now) if CP.CITYPROOF_ON else None   # GT1: a held pick, walls on a later terrain map
    if held:
        apply_city(cmd, held[0], held[1])
        return held[1]
    if f.done or not _wants(tac, cmd):
        return None
    if not getattr(cmd, "_pb1_gone", False) and now - f.t0 < PB_FIT_WAIT_S:
        return None                          # file not discarded: the photo and region lookup come first
    if f.snap is None:
        f.snap = deployment(st)
        if f.snap is None:
            return None
    if f.thread is None and f.models is None:
        pairs = candidates(cmd.dir)
        if pairs:
            _log(cmd, "PB1: testing %d remembered city models against the deployment" % len(pairs))
            f.start(cmd.dir, pairs, loader)
            return None
        f.models = []                        # nothing remembered: only a city map that is already loaded
    if f.models is None:
        return None                          # still loading
    f.done, f.tried = True, tac.city
    models = list(f.models) + [m for m in (tac.city,) if m is not None and m not in f.models]
    if not models:
        _log(cmd, "PB1: no city map and no remembered city to test against the deployment")
        return None
    best = pick_city(tac, models, *f.snap)
    if best is None:
        _log(cmd, "PB1: none of %d city models fits the deployment (AI as the defender)" % len(models))
        return None
    if CP.CITYPROOF_ON and not CP.gate(cmd, best[0], best[1], f.tried, now):   # GT1: weak pick, no data: field
        return None
    apply_city(cmd, best[0], best[1])
    return best[1]


def apply_city(cmd, fit, m):
    """Set model m as the city map of the battle (as Commander.try_terrain does) and the battle type if unknown."""
    tac = cmd.tac
    m.source = "fit"
    tac.city, tac.place_fn, tac.map_bounds, tac.city_ok = m, m.place_of, m.bounds, None
    tac.on_city_change = getattr(cmd, "city_changed", None)
    if SF.SALLYFIX_ON:
        SF.remember_pick(tac, m, fit)    # SO2: SO1 checks a pick without zone match against the terrain map
    try:
        import twai_terrain as TR
        TR.LAST_CITY[cmd.dir], TR.LAST_PLACE[cmd.dir], TR.LAST_BOUNDS[cmd.dir] = m, m.place_of, m.bounds
    except Exception:  # noqa
        pass
    try:
        cmd.pending_terrain = cmd.terrain_text = "The terrain map below applies to the whole battle.\n" + m.text()
    except Exception as e:  # noqa
        _log(cmd, "PB1: city map text failed: %s" % e)
    _log(cmd, "PB1: city map %s %s chosen by the deployment (points %.2f, defenders inside %.0f %%, in zone %s)" % (
        getattr(m, "tile", "?"), getattr(m, "size", "?"), fit[0], 100 * fit[1],
        "?" if fit[2] is None else "%.0f %%" % (100 * fit[2])))
    if tac.battle is None:
        tac.battle = battle_for(m)
        _log(cmd, tac.battle["text"])
        try:
            import twai_giveup as GU
            p = GU.profile(tac)              # the cache key (kind, ai, battle_type) changed: recomputed
            _log(cmd, GU.text(p) if GU.GIVEUP_ON else "Give-up profile: switch GIVEUP_ON off (old hopeless rules)")
        except Exception as e:  # noqa
            _log(cmd, "PB1: give-up profile not recomputed: %s" % e)
        if T.STARTPLAN_ON and hasattr(getattr(cmd, "backend", None), "system_prompt"):
            try:
                cmd.setup_s()                # siege prompt and schema instead of the field ones
                if getattr(cmd, "started", False):
                    limit = getattr(sys.modules.get(type(cmd).__module__), "SESSION_TURNS", None)
                    if limit:
                        cmd.turns = max(cmd.turns, limit)   # next question opens a new conversation with it
            except Exception as e:  # noqa
                _log(cmd, "PB1: siege prompt not set: %s" % e)
    if getattr(cmd, "plans", 0) or getattr(cmd, "pending", None) is not None:
        tac.ask("City map found by the deployment (PB1): gates, square and places now follow it")
