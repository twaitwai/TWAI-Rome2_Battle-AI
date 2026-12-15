"""twai_fatigue.py (package B1a): fatigue estimate 0 (fresh) .. 5 (exhausted) per unit.

The bridge gives no fatigue value, so the level is integrated from what the state
shows every tick: how fast a unit moves (running or not), whether it stands in melee
contact and whether it rests. Own units are tracked always, enemy units only while
they are visible. Pure Python, no import of twai_tactics (no cycle).

Hook (B1b, later):  self.fatigue = XX.Fatigue()  in Tactician.__init__,
                    if FATIGUE_ON: self.fatigue.update(self, st)  after self.observe(st).
Reading:            tac.fatigue.level(uid) -> float 0..5 or None,
                    tac.fatigue.tired_text(uid), tac.fatigue.fresh_first(uids).

Scale: 0..100 points, level = points / 20. FT2 (17.11.): the rates come from the DeI fatigue table
(see DEI_KV below); one TWAI level is exactly one DeI fatigue step (18000 DeI points). Unit data
(fatigue_res, cant_run, speeds, class, category) come only from the unit json (tac.db.get(type)).
"""
import math
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

import twai_fatsync as FS   # FM1c: measured fatigue from game memory (imports twai_fatigue lazily: no cycle)

# ---- FT2: DeI fatigue table ------------------------------------------------------------
# Source: ___divide_et_impera_010_part1.pack, db/_kv_fatigue_tables/DeI_kv_fatigue (dump in
# twai_dev/data/twai_packdump, read with twai_mod/code/twai_dbmerge.DB; vanilla data_rome2 is much
# faster: running 7, combat 6, idle -12, thresholds 4400 apart). Values are DeI points per engine tick.
# Thresholds: fresh 0, active 18000, winded 36000, tired 54000, very_tired 72000, exhausted 90000
# (max 92500); they are evenly spaced, so TWAI level n = DeI threshold n * 18000.
# Not modelled (no signal in the state or unclear unit): shooting 125, reloading 125 (per tick or per
# shot is unknown), ready -15, slopes, tight_formation 5, under_fire_* 50/75, idle_rain/idle_snow -15.
# Rome 2 has no armour or weight term in these tables; the only unit modifier is the fatigue_res
# attribute (fatigue_resistant_delta, added to every rate per tick).
DEI_KV = {"idle": -25.0, "walking": 3.0, "walking_artillery": 12.0, "running": 15.0,
          "running_cavalry": 15.0, "running_cavalry_light": 11.0, "combat": 20.0, "charging": 30.0,
          "fatigue_resistant_delta": -5.0}
DEI_EXHAUSTED = 90000.0     # threshold_exhausted = 100 TWAI points = level 5
SIM_HZ = 10.0               # ASSUMPTION: engine ticks per real second (not in the data). Check in the game:
                            # a fresh DeI foot unit that only runs should show "winded" after about 240 s.
CHARGE_S = 3.0              # ASSUMPTION: seconds a charge lasts at the moment of contact (charging rate)
LIGHT_CAV_CLASSES = ("cav_mis",)   # ASSUMPTION: json class that the engine treats as light cavalry

TICK_S = 1.0            # seconds per state tick
GAP_RECOVER = 0.30      # share of the idle recovery applied to an unobserved gap
STILL_MS = 0.30         # below this speed (m/s) a unit counts as standing
MELEE_M = 28.0          # centroid distance (m) that counts as contact
GAP_MAX = 10            # ticks; a longer gap without sighting gives no movement data
LATE_ENEMY_PRIOR = 20.0 # points assumed for an enemy first seen after FIRST_GRACE
FIRST_GRACE = 30        # ticks after battle start in which new units count as fresh
FORGET_AFTER = 600      # ticks without sighting before a record is dropped
SPEED_SCALE = 1.0       # factor from json speed to m/s (check against real data)
OWN_SIDE = "A"

# B1b (hooks); values are estimates, to be calibrated in the game test
WALK_ABOVE_LEVEL = 3.0  # groups whose units are tired above this level walk instead of run ...
WALK_FAR_M = 200.0      # ... while no visible enemy is closer than this to any unit of the group
WALK_SHARE = 0.5        # share of the group's units above the level that makes the group walk
RELIEF_PENALTY_M = 25.0 # metres added to the reliever's cost per fatigue level (fresh units win ties)

LABELS = ("fresh", "active", "winded", "tired", "very tired", "exhausted")


def attrs_of(data):
    """Attribute names of a unit as a lower-case set (list, set, dict or text)."""
    raw = (data or {}).get("attributes")
    if not raw:
        return set()
    if isinstance(raw, dict):
        return {str(k).lower() for k, v in raw.items() if v}
    if isinstance(raw, str):
        return {p.lower() for p in raw.replace(",", " ").split() if p}
    try:
        return {str(a).lower() for a in raw}
    except TypeError:
        return set()


def run_threshold(data):
    """Speed (m/s) from which movement counts as running, from walk and run speed."""
    walk = _num((data or {}).get("speed_walk"))
    run = _num((data or {}).get("speed_run"))
    if walk > 0 and run > walk:
        return (walk + run) / 2.0 * SPEED_SCALE
    if run > 0:
        return 0.75 * run * SPEED_SCALE
    return None


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def level_of(points):
    return max(0.0, min(5.0, points / 20.0))


def label_of(level):
    return LABELS[max(0, min(5, int(level)))]


def dei_rate(key, fres=False):
    """TWAI points per second for a DeI state key; fatigue_res adds fatigue_resistant_delta per tick."""
    per_tick = DEI_KV[key] + (DEI_KV["fatigue_resistant_delta"] if fres else 0.0)
    return per_tick * SIM_HZ * 100.0 / DEI_EXHAUSTED


def run_key(data):
    """DeI running key of a unit: light cavalry, cavalry or foot (elephants, chariots count as foot)."""
    data = data or {}
    if data.get("category") == "cavalry":
        return "running_cavalry_light" if data.get("class") in LIGHT_CAV_CLASSES else "running_cavalry"
    return "running"


class _Rec:
    __slots__ = ("pts", "x", "z", "tick", "seen", "running", "melee")

    def __init__(self, pts, x, z, tick):
        self.pts, self.x, self.z = pts, x, z
        self.tick = self.seen = tick
        self.running = False
        self.melee = False


class Fatigue:
    def __init__(self, db=None, own_side=OWN_SIDE):
        self.db = db
        self.own_side = own_side
        self.mem = {}
        self.last_tick = None
        self.t0 = None          # first tick of the battle phase

    # ---- data helpers -------------------------------------------------------------
    def _data(self, tac, u):
        db = getattr(tac, "db", None) or self.db
        if db is None:
            return {}
        try:
            return db.get(u.get("type")) or {}
        except Exception:
            return {}

    @staticmethod
    def _alive(u):
        m = u.get("men")
        return m is None or m > 0

    @staticmethod
    def _seen(u, own):
        if own:
            return True
        return u.get("visible") is not False and not u.get("hidden")

    # ---- per tick -----------------------------------------------------------------
    def update(self, tac, st):
        tick = st.get("tick")
        if tick is None:
            return
        if self.last_tick is not None and tick < self.last_tick:
            self.reset()
        self.last_tick = tick
        battle = st.get("phase") == "battle"
        if battle and self.t0 is None:
            self.t0 = tick
        units = [u for u in st.get("units") or []
                 if u.get("kind") != "ship" and self._alive(u)]
        pos = {side: [] for side in ("own", "foe")}
        for u in units:
            own = u.get("side") == self.own_side
            if self._seen(u, own) and not u.get("routing"):
                pos["own" if own else "foe"].append((u.get("x", 0.0), u.get("z", 0.0)))
        alive_ids = set()
        for u in units:
            uid = u.get("id")
            if uid is None:
                continue
            alive_ids.add(uid)
            own = u.get("side") == self.own_side
            if not self._seen(u, own):
                continue
            opp = pos["foe" if own else "own"]
            self._unit(tac, u, uid, own, opp, tick, battle)
        for uid in list(self.mem):
            rec = self.mem[uid]
            if uid not in alive_ids or tick - rec.seen > FORGET_AFTER:
                del self.mem[uid]
        if battle and FS.FM1C_ON:   # FM1c: set matched records to the measured fatigue (never raises)
            FS.sync(self, tac, st)

    def _unit(self, tac, u, uid, own, opp, tick, battle):
        x, z = u.get("x", 0.0), u.get("z", 0.0)
        rec = self.mem.get(uid)
        if rec is None:
            late = (not own and battle and self.t0 is not None
                    and tick - self.t0 > FIRST_GRACE)
            self.mem[uid] = _Rec(LATE_ENEMY_PRIOR if late else 0.0, x, z, tick)
            return
        dt = tick - rec.tick
        if dt <= 0:
            return
        gap = tick - rec.seen
        moved = math.hypot(x - rec.x, z - rec.z)
        rec.x, rec.z, rec.tick, rec.seen = x, z, tick, tick
        if not battle:
            return                      # deployment moves cost nothing
        data = self._data(tac, u)
        attrs = attrs_of(data)
        fres = "fatigue_res" in attrs
        secs = dt * TICK_S
        gm = max(GAP_MAX, SPD.window(tac, 2))   # SPD1: very fast speeds can give more than GAP_MAX ticks per step
        if dt > gm or gap > gm:
            rec.pts = max(0.0, rec.pts + dei_rate("idle", fres) * GAP_RECOVER * secs)
            rec.running = rec.melee = False
            return
        speed = moved / secs
        moving = speed > STILL_MS
        thr = run_threshold(data)
        cant_run = "cant_run" in attrs
        running = (not cant_run) and moving and (
            bool(u.get("routing")) or (thr is not None and speed >= thr))
        melee = (not u.get("routing")) and self._contact(x, z, opp)
        # FT2: one DeI state per tick (combat before running before walking before idle)
        if melee:
            delta = dei_rate("combat", fres) * secs
            if running and not rec.melee:
                delta += dei_rate("charging", fres) * CHARGE_S
        elif running:
            delta = dei_rate(run_key(data), fres) * secs
        elif moving:
            walk = "walking_artillery" if data.get("category") == "artillery" else "walking"
            delta = dei_rate(walk, fres) * secs
        else:
            delta = dei_rate("idle", fres) * secs
        rec.pts = max(0.0, min(100.0, rec.pts + delta))
        rec.running, rec.melee = running, melee

    @staticmethod
    def _contact(x, z, opp):
        lim = MELEE_M * MELEE_M
        for ox, oz in opp:
            if (ox - x) ** 2 + (oz - z) ** 2 <= lim and (ox, oz) != (x, z):
                return True
        return False

    # ---- reading ------------------------------------------------------------------
    def reset(self):
        self.mem.clear()
        self.t0 = None
        self.last_tick = None

    def level(self, uid, default=None):
        rec = self.mem.get(uid)
        return default if rec is None else level_of(rec.pts)

    def levels(self, prefix=None):
        """{uid: level}; prefix like "A" keeps only ids that start with it."""
        return {k: level_of(r.pts) for k, r in self.mem.items()
                if prefix is None or str(k).startswith(prefix)}

    def tired_text(self, uid):
        lv = self.level(uid)
        return "" if lv is None else "%s %.1f" % (label_of(lv), lv)

    def fresh_first(self, uids):
        """uids sorted from most rested to most tired; unknown units count as fresh."""
        return sorted(uids, key=lambda i: self.level(i, 0.0))

    def is_running(self, uid):
        rec = self.mem.get(uid)
        return bool(rec and rec.running)

    def in_melee(self, uid):
        rec = self.mem.get(uid)
        return bool(rec and rec.melee)


# ---- B1b: helpers for the three hooks in twai_tactics.py ---------------------------------
def relief_cost(tac, uid):
    """Extra cost (m) of choosing uid as reliever: RELIEF_PENALTY_M per fatigue level; unknown = fresh."""
    fat = getattr(tac, "fatigue", None)
    if fat is None:
        return 0.0
    return RELIEF_PENALTY_M * fat.level(uid, 0.0)


def group_tired(fat, ids):
    """True when at least WALK_SHARE of the units are above WALK_ABOVE_LEVEL (owner 12.12.: then the group walks)."""
    return sum(1 for i in ids if fat.level(i, 0.0) > WALK_ABOVE_LEVEL) >= WALK_SHARE * len(ids)


def calm_groups(tac, st, groups, foes):
    """Walk instead of run: a group with "run" True and at least WALK_SHARE of its units above
    WALK_ABOVE_LEVEL gets "run" False when every unit is farther than WALK_FAR_M from every visible
    enemy (foes). Near the enemy the order stays as it is. Returns the ids of the groups changed."""
    fat = getattr(tac, "fatigue", None)
    if fat is None:
        return []
    by = st.get("by_id") or {}
    changed = []
    for g in groups:
        if g.get("run") is not True:
            continue
        ids = [i for i in (g.get("units") or []) if i in by]
        if not ids:
            continue
        if not group_tired(fat, ids):
            continue
        near = False
        for i in ids:
            u = by[i]
            for e in foes:
                if ((u["x"] - e["x"]) ** 2 + (u["z"] - e["z"]) ** 2) ** 0.5 < WALK_FAR_M:
                    near = True
                    break
            if near:
                break
        if not near:
            g["run"] = False
            changed.append(g.get("name"))
    return changed
