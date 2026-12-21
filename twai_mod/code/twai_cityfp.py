"""twai_cityfp.py - CFP1: the walled city map from the game's buildings (owner 16.12.: the map is always the same, it must not
depend on the screen; player report on 0.1.9, level 1: ladder crews went into a field line).

Why: which city map is played came only from the loading screen photo (its crop is known for two screen sizes, level 1 has no
Claude to find it on others) or from the remembered region. Without a map SO1 called the siege an open field battle and the
field step put the ladder crews into Line 1. The village battles already read the map from the buildings the bridge writes
(twai_buildings_map.txt, twai_mapfp); the bridge writes that file in every battle with 100 buildings or more, also in sieges.

How: in a campaign siege (no village, no sally) a background thread loads the buildings of all walled maps of the dump (about
4 s), waits for the file and asks twai_mapfp.match (index, pair and set way, turned maps too). Maps with nearly the same
buildings (roman_city_a and inv_roman_city_a, 97 %) have no clear lead there: then the building count decides, then the index
way. The model is built in the thread; step() puts it in as the city map (city_ok True: the buildings decide, no other size is
tried), also in place of a wrong one, remembers the region and writes the gate targets for the bridge.
SO1 (twai_battlefield) waits for the answer at most WAIT_S and takes 100 buildings or more as a settlement even without a match.
Hooks: twai_general2 before both PC.city_fallback calls; twai_battlefield.check. Switch CFP1_ON. Log "CFP1:". Never raises.
Not covered: custom battles (no campaign data, the side that attacks is not known). No import of twai_tactics.
"""
import os
import threading
import time

import twai_mapfp as F
import twai_paths as P
import twai_stadt as S

CFP1_ON = True
PRELOAD_ON = True    # MPW1 21.12.: the maps load when twai_prebattle.txt shows a siege (cold: 19 of 28 s of the search)
PRELOAD_AGE_S = 1800.0  # an older twai_prebattle.txt starts no preload
NEAR_COUNT = 0.2     # guessed: the maps whose building count is this near the battle's are tried first (6.7 s -> 0.8 s)
WAIT_S = 40.0        # chosen: SO1 waits at most this long for the file and the match (both took under 15 s)
FILE_WAIT_S = 60.0   # chosen: the thread gives up on the file after this long
TWIN_MIN = 0.90      # chosen: without a clear lead a map must hold this share by index (measured twins: 97 to 98 %)
TURN_COUNT = 0.05    # chosen: a turned map is tried only when its building count is this near
PENDING = "pending"
LBL = "CFP1: "
_CITIES = {}         # (karten, tile, size) -> Cand, kept for the next battle
_LOCK = threading.Lock()   # MPW1: the search waits for a running preload instead of loading everything twice
_PRE = {}


class Cand:
    """A walled map of the dump with its buildings only (all twai_mapfp needs)."""

    def __init__(self, karten, tile, size, city=None, xf=None):
        self.karten, self.tile, self.size, self.xf = karten, tile, size, xf
        self.city = city if city is not None else S.City(karten, tile, size).load(S.categories())

    def turned(self, xf):
        xf = S.xf_norm(xf)
        if xf is None:
            return self
        c = S.turn_city(self.city, xf)
        c.radar_base = self.city   # the water comes from the radar picture of the unturned map
        return Cand(self.karten, self.tile, self.size, c, xf)


class TurnedCity(S.CityModel):
    """The city model of a map the game placed turned by xf (angle, x, z)."""

    def __init__(self, cand):   # noqa: no super().__init__, it would load the unturned city
        self.karten, self.tile, self.size = cand.karten, cand.tile, cand.size
        self.city, self.inside, self.xf = cand.city, None, cand.xf
        self._build()


def is_walled(tile, size):
    return "minor" not in size and "minor" not in tile


def candidates(karten):
    with _LOCK:
        return _candidates(karten)


def preload(gd, log=None, karten=None):
    """MPW1, hook of the main loop: a new twai_prebattle.txt of a siege loads the city maps in a thread, long before the
    battle is on. Returns the thread, or None (nothing new, no siege, already loading). Never raises."""
    try:
        if not (CFP1_ON and PRELOAD_ON) or not gd:
            return None
        p = os.path.join(gd, "twai_prebattle.txt")
        mt = os.path.getmtime(p) if os.path.exists(p) else None
        if mt is None or _PRE.get("mt") == mt:
            return None
        _PRE["mt"] = mt
        if time.time() - mt > PRELOAD_AGE_S or _PRE.get("done"):
            return None
        with open(p, encoding="utf-8", errors="replace") as f:
            kv = dict(ln.strip().split("=", 1) for ln in f if "=" in ln)
        siege = kv.get("pb.seige_battle") == "true" or kv.get("pb.siege_battle") == "true"
        bt = kv.get("pb.battle_type")
        if bt == "settlement_unfortified" or (bt != "settlement_standard" and not siege):
            return None   # a village has its own map pick (twai_village)
        karten = karten or P.data_path(gd, "twai_karten")
        if not os.path.isdir(karten):
            return None
        _PRE["done"] = True   # once per run: _CITIES keeps the maps

        def work():
            try:
                t0 = time.time()
                n = len(candidates(karten))
                if log:
                    log(LBL + "%d walled city maps loaded ahead of the siege in %.0f s" % (n, time.time() - t0))
            except Exception as e:  # noqa: BLE001
                if log:
                    log(LBL + "maps not loaded ahead: %s: %s" % (type(e).__name__, e))
        t = threading.Thread(target=work, name="cfp1-preload", daemon=True)
        t.start()
        return t
    except Exception:  # noqa: BLE001  (the search loads them itself, as before)
        return None


def _candidates(karten):
    out = []
    for tile, size in S.all_cities(karten):
        if not is_walled(tile, size):
            continue
        key = (karten, tile, size)
        if key not in _CITIES:
            try:
                _CITIES[key] = Cand(karten, tile, size)
            except Exception:  # noqa: BLE001  (one unreadable map never stops the others)
                _CITIES[key] = None
        if _CITIES[key] is not None:
            out.append(_CITIES[key])
    return out


def twin(cands, items, n):
    """(cand, text) among maps with nearly the same buildings: the nearest building count, then the index share."""
    rows = sorted(((F.score_index(m, items)[0], m) for m in cands), key=lambda r: -r[0])
    rows = [r for r in rows if r[0] >= TWIN_MIN and rows[0][0] - r[0] < F.MAPFP_MARGIN]
    if not rows:
        return None, "no map holds %.0f %% of the buildings" % (100 * TWIN_MIN)
    off = lambda m: abs(len(m.city.buildings) - (n or 0))
    rows.sort(key=lambda r: (off(r[1]), -r[0]))
    if len(rows) > 1 and (off(rows[0][1]), rows[0][0]) == (off(rows[1][1]), rows[1][0]):
        return None, "%s and %s are equal" % (rows[0][1].tile, rows[1][1].tile)
    sh, m = rows[0]
    return m, "%.0f %% by index, building count %s against %d, %d maps alike" % (100 * sh, n, len(m.city.buildings), len(rows))


def twin_turned(cands, items, n):
    """As twin, for a map the game placed turned: every map alone through twai_mapfp's rigid fit (no lead asked there)."""
    rows = []
    for m in cands:
        if n and abs(len(m.city.buildings) - n) > TURN_COUNT * n:
            continue
        r = F._turned([m], items)
        if r[0] is not None:
            rows.append((r[2], m, r[1]))
    if not rows:
        return None, "no turned map"
    top = max(r[0] for r in rows)
    sh, m, fit = min((r for r in rows if top - r[0] < F.MAPFP_MARGIN), key=lambda r: (abs(len(r[1].city.buildings) - (n or 0)), -r[0]))
    xf = F.to_battle(fit)
    return m.turned(xf), "turned by %.0f deg, offset (%.0f, %.0f) m, keys agree %.0f %%" % (xf + (100 * sh,))


def set_turned(cands, items, n, why):
    """CITY-ATT: (turned cand, text) of twai_attmaps.set_turned, or (None, why + its reason). Rome II: (None, why)."""
    import twai_attmaps as AM
    r = AM.set_turned(cands, items, n, F)
    if r[0] is None:
        return None, why if r[1] == "off" else "%s; %sset way: %s" % (why, AM.LBL, r[1])
    m, fit, sh, twins = r
    xf = F.to_battle(fit)
    return m.turned(xf), "%sturned by %.0f deg, offset (%.0f, %.0f) m, set way %.0f %%, rest %.1f m, %d maps alike" % (
        (AM.LBL,) + xf + (100 * sh, fit[3], twins))


def find(cands, gd):
    """(cand, log text) for the fingerprint in gd; cand None without a match. MPW1: first among the maps with a building
    count near the battle's (NEAR_COUNT), all maps only when none of those fits."""
    fp = F.read(gd) if NEAR_COUNT else None
    n = fp.get("count") if isinstance(fp, dict) else None
    near = [m for m in cands if n and abs(len(m.city.buildings) - n) <= NEAR_COUNT * n]
    if near and len(near) < len(cands):
        r = _find(near, gd)
        if r[0] is not None:
            return r
    return _find(cands, gd)


def _find(cands, gd):
    m, line = F.match(cands, gd, wait_s=0)
    if m is not None:
        return m, (line or "").replace(F.LBL, "")
    fp = F.read(gd)
    if isinstance(fp, str) or len(fp["items"]) < F.MAPFP_MIN_ITEMS:
        return None, (line or "").replace(F.LBL, "")
    m, txt = twin(cands, fp["items"], fp.get("count"))
    if m is None and getattr(F, "VIL1_MAPROT_ON", False):
        m, txt = twin_turned(cands, fp["items"], fp.get("count"))
        if m is None:   # CITY-ATT: a turned map whose live order drifts (Attila, MK1212): set way, order ignored
            m, txt = set_turned(cands, fp["items"], fp.get("count"), txt)
    return (m, "%s %s (%s)" % (m.tile.split("/")[-1], m.size, txt)) if m else (None, "no match (%s)" % txt)


def build(cand):
    return TurnedCity(cand) if cand.xf is not None else S.CityModel.get(cand.karten, cand.tile, cand.size)


def wants(tac):
    b = getattr(tac, "battle", None) or {}
    if not CFP1_ON or b.get("kind") != "siege" or b.get("sally") or b.get("ai") not in ("attacker", "defender"):
        return False
    import twai_village as V
    return b.get("battle_type") not in V.VIL1_BATTLE_TYPES


class Job:
    """The search of one battle, run in a thread. result: None while it runs, then (model or None, text)."""

    def __init__(self, gd, karten=None, sync=False):
        self.gd, self.t0, self.count, self.result, self.applied = gd, time.time(), None, None, False
        self.karten = karten or P.data_path(gd, "twai_karten")
        if sync:
            self.run()
        else:
            threading.Thread(target=self.run, name="cfp1-city", daemon=True).start()

    def run(self):
        try:
            if not has_file(self.gd):
                self.result = (None, "no %s (the bridge of the pack is too old)" % F.MAPFP_FILE)
                return
            cands = candidates(self.karten) if os.path.isdir(self.karten) else []
            if not cands:
                self.result = (None, "no walled city map on this PC (run 1 Install TWAI.bat)")
                return
            while True:
                fp = F.read(self.gd)
                if not isinstance(fp, str):
                    break
                if time.time() - self.t0 >= FILE_WAIT_S or "bridge part is off" in fp:
                    self.result = (None, fp)
                    return
                time.sleep(0.5)
            self.count = fp.get("count")
            m, txt = find(cands, self.gd)
            self.result = (build(m) if m is not None else None, txt)
        except Exception as e:  # noqa: BLE001
            self.result = (None, "error %s: %s" % (type(e).__name__, e))


def has_file(gd):
    """The bridge writes the file ("pending") when it loads, before the first state: without it nothing will come."""
    return bool(gd) and os.path.exists(os.path.join(gd, F.MAPFP_FILE))


def job(tac, gd):
    if tac.__dict__.get("_cfp1") is None:
        tac._cfp1 = Job(gd)
    return tac._cfp1


def so1_evidence(tac, gd):
    """For SO1: PENDING while the search runs, the reason text when the game lists a settlement, else None."""
    if not gd or not wants(tac) or (tac.__dict__.get("_cfp1") is None and not has_file(gd)):
        return None
    j = job(tac, gd)
    if j.result is None and time.time() - j.t0 < WAIT_S:
        return PENDING
    if j.result is not None and j.result[0] is not None:
        return "the game's buildings are those of a city map"
    if isinstance(j.count, int) and j.count >= F_MIN_COUNT:
        return "the game lists %d buildings" % j.count
    return None


F_MIN_COUNT = 100    # the bridge's own limit (twai_mfp.MIN): field battles have 1 to 7


def step(cmd, st=None):
    """Hook of the Commander (deployment and battle tick): start the search, put the found city in once."""
    try:
        if not wants(cmd.tac):
            return None
        j = job(cmd.tac, cmd.dir)
        if j.applied or j.result is None:
            return None
        j.applied = True
        m, txt = j.result
        if m is None:
            cmd.log(LBL + "no city map from the game's buildings: %s" % txt)
            return None
        if not getattr(m, "walled", False):   # greek_rhodes aa has no walls: no siege mode to serve
            cmd.log(LBL + "the map %s %s has no walls, not used as a city map" % (m.tile, m.size))
            return None
        return apply(cmd, m, txt)
    except Exception as e:  # noqa: BLE001
        if not getattr(cmd, "_cfp1_err", False):
            cmd._cfp1_err = True
            cmd.log(LBL + "error %s: %s" % (type(e).__name__, e))
        return None


def apply(cmd, m, txt):
    tac, old = cmd.tac, cmd.tac.city
    same = old is not None and (old.tile, old.size) == (m.tile, m.size) and getattr(m, "xf", None) is None
    if same:
        tac.city_ok = True   # the buildings decide: no size check can swap or discard it
        cmd.log(LBL + "city map confirmed by the game's buildings: %s" % txt)
        return old
    m.source = "buildings"
    tac.city, tac.place_fn, tac.map_bounds, tac.city_ok = m, m.place_of, m.bounds, True
    tac.on_city_change = getattr(cmd, "city_changed", None)
    tac.siege_attack = None   # a siege attack planned on another map starts anew
    cmd.log(LBL + "city map from the game's buildings: %s%s; %d gates, square at (%d, %d)" % (
        txt, "" if old is None else ", instead of %s %s" % (old.tile, old.size), len(m.gates), m.plaza[0], m.plaza[1]))
    text = "The terrain map below applies to the whole battle.\n" + m.text()
    cmd.pending_terrain = cmd.terrain_text = text
    import twai_terrain as TR
    TR.LAST_CITY[cmd.dir], TR.LAST_PLACE[cmd.dir], TR.LAST_BOUNDS[cmd.dir] = m, m.place_of, m.bounds
    logp = os.path.join(cmd.dir, "twai_terrain_log.txt")
    if getattr(m, "xf", None) is None:   # a turned map is no template for the region memory
        TR.remember_region(cmd.dir, {"tile": m.tile, "size": m.size, "score": None}, logp)
    targets(cmd.dir, m, TR)
    if getattr(cmd, "plans", 0) or getattr(cmd, "pending", None) is not None:
        tac.ask("City map found by the game's buildings: gates, square and places now follow it")
    return m


def targets(gd, m, TR):
    """The gate and wall targets for the bridge (gate health), from this model (turned or not)."""
    txt = S.probe_targets(m, S.ai_role_from_prebattle(os.path.join(gd, "twai_prebattle.txt")))
    p = os.path.join(gd, TR.PROBE_TARGETS)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        f.write(txt)
    os.replace(p + ".tmp", p)
