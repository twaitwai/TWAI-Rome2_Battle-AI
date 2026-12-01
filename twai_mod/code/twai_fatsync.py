"""twai_fatsync.py (package FM1c): set the fatigue estimate to the real fatigue measured in game memory.

The admin process twai_fatmem.py (FM1b) writes <game dir>\\twai_fatigue_mem.json every 5 s. Each file unit has
pts (DeI fatigue points 0..92500), level (tooltip level 0..5, lags behind pts, for logs only), alive (living soldier
objects, officer and standard bearer not counted) and x, z (centroid of the living soldiers, game world coordinates).

Every 5 s (wall clock) sync() reads the file when its mtime changed and checks it (ver 1, status "ok", not older
than 15 s). It pairs state units with file units (greedy nearest unique pairs, at most MATCH_M metres, men check).
The file coordinates may differ from the state by a sign or axis swap, so all 8 transforms are tried. A transform
is accepted when at least 70 % of the state units (and at least 2) match. It stays locked for the battle and is
checked again when the matches fall below 50 %. Matched units get their record points set to the measured value.
Units without a match keep their calculated points. Nothing here raises.

Hook: twai_fatigue.Fatigue.update end (battle only):  if FS.FM1C_ON: FS.sync(self, tac, st)
Reading: measured(uid) -> (level float 0..5, tooltip level int, age s) or None.
No import of twai_tactics. twai_fatigue is imported only inside the functions (no cycle).
"""
import json
import math
import os
import time

FM1C_ON = True              # FM1c: use the measured fatigue from twai_fatigue_mem.json (owner rule 17.11.: default on)

FILE_NAME = "twai_fatigue_mem.json"
FILE_OVERRIDE = None        # tests: full path of the json file (else <game dir>\\FILE_NAME)
clock = time.time           # tests replace it with a fake clock
SYNC_S = 5.0                # wall clock seconds between two checks of the file
STALE_S = 15.0              # a file whose "time" is older than this is ignored
LOG_S = 30.0                # wall clock seconds between two summary lines
MATCH_M = 40.0              # max distance of a state unit to its file unit
MEN_ABS = 6                 # men check: |men - alive| <= max(MEN_ABS, MEN_REL * men)
MEN_REL = 0.15
ACCEPT_SHARE = 0.70         # share of state units (no cavalry) that must match to accept a transform
ACCEPT_MIN = 2              # and at least this many units
RECHECK_SHARE = 0.50        # below this share the locked transform is checked again
LOG_UNITS = 6               # units per summary line
OWN_SIDE = "A"

# Name -> function from file (x, z) to state (x, z). The name shows the state point built from the file x and z.
TRANSFORMS = (
    ("x,z", lambda x, z: (x, z)), ("x,-z", lambda x, z: (x, -z)),
    ("-x,z", lambda x, z: (-x, z)), ("-x,-z", lambda x, z: (-x, -z)),
    ("z,x", lambda x, z: (z, x)), ("z,-x", lambda x, z: (z, -x)),
    ("-z,x", lambda x, z: (-z, x)), ("-z,-x", lambda x, z: (-z, -x)),
)
_TF = dict(TRANSFORMS)

_ACTIVE = None              # the Sync object used last (for measured())


def _num(v):
    """Finite float or None (bool is not a number here)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    v = float(v)
    return v if math.isfinite(v) else None


def _consts():
    """(DeI points per record point, DeI points per level, labels) from twai_fatigue."""
    import twai_fatigue as FA
    per_level = FA.DEI_EXHAUSTED / 5.0          # 18000 DeI points per level
    per_point = per_level / 20.0                # 20 record points per level -> 900
    return per_point, per_level, FA.LABELS


def file_path():
    if FILE_OVERRIDE:
        return FILE_OVERRIDE
    import twai_paths
    d = twai_paths.game_dir()
    return os.path.join(d, FILE_NAME) if d else None


def men_ok(men, alive):
    return abs(men - alive) <= max(MEN_ABS, MEN_REL * men)


def parse(text, now):
    """(units, None, file time) or (None, reason, None).
    units: [{"ptr", "alive", "x", "z", "pts", "level", "time"}]."""
    try:
        d = json.loads(text)
    except (ValueError, TypeError):
        return None, "broken json", None
    if not isinstance(d, dict):
        return None, "broken json", None
    if d.get("ver") != 1:
        return None, "wrong ver %r" % (d.get("ver"),), None
    if d.get("status") != "ok":
        return None, "status %s (%s)" % (d.get("status"), str(d.get("msg", ""))[:60]), None
    t = _num(d.get("time"))
    if t is None:
        return None, "no time", None
    if now - t > STALE_S:
        return None, "stale file", None
    raw = d.get("units")
    if not isinstance(raw, list):
        return None, "no unit list", None
    units = []
    for e in raw:
        if not isinstance(e, dict):
            continue
        alive, x, z, pts = (_num(e.get(k)) for k in ("alive", "x", "z", "pts"))
        if alive is None or alive <= 0 or x is None or z is None or pts is None:
            continue
        lv = _num(e.get("level"))
        units.append({"ptr": str(e.get("ptr")), "alive": alive, "x": x, "z": z, "pts": pts,
                      "level": int(lv) if lv is not None else None, "time": t})
    return units, None, t


def state_units(fatigue, st):
    """State units that can be matched: alive, no ship, id, numeric x, z, men; enemies only when seen
    (the same rule as twai_fatigue: hidden enemies may carry stale positions)."""
    own_side = getattr(fatigue, "own_side", OWN_SIDE)
    out = []
    for u in st.get("units") or []:
        # cavalry riders are another object class: FM1b never reports them (game test 17.11.)
        if not isinstance(u, dict) or u.get("kind") in ("ship", "cav") or u.get("id") is None:
            continue
        men, x, z = _num(u.get("men")), _num(u.get("x")), _num(u.get("z"))
        if men is None or men <= 0 or x is None or z is None:
            continue
        if u.get("side") != own_side and (u.get("visible") is False or u.get("hidden")):
            continue
        out.append(u)
    return out


def match(sus, fus, tf):
    """Greedy nearest unique pairs under transform tf: {uid: file unit}."""
    f = _TF[tf]
    moved = [(f(e["x"], e["z"]), e) for e in fus]
    pairs = []
    for i, u in enumerate(sus):
        ux, uz, men = float(u["x"]), float(u["z"]), float(u["men"])
        for j, ((fx, fz), e) in enumerate(moved):
            d = math.hypot(ux - fx, uz - fz)
            if d <= MATCH_M and men_ok(men, e["alive"]):
                pairs.append((d, i, j))
    pairs.sort()
    used_u, used_f, out = set(), set(), {}
    for d, i, j in pairs:
        if i in used_u or j in used_f:
            continue
        used_u.add(i)
        used_f.add(j)
        out[sus[i]["id"]] = moved[j][1]
    return out


def best(sus, fus):
    """(name, matches) of the transform with the most matches (ties: the order of TRANSFORMS)."""
    top = (None, {})
    for name, _ in TRANSFORMS:
        m = match(sus, fus, name)
        if len(m) > len(top[1]):
            top = (name, m)
    return top


class Sync:
    def __init__(self):
        self.next_t = None      # wall clock of the next file check
        self.mtime = None       # mtime_ns of the last read file
        self.ftime = None       # "time" of the last accepted file
        self.reason = None      # last reject reason (logged once per change)
        self.err = False        # an exception was logged
        self.tf = None          # locked transform name
        self.t0 = None          # fatigue.t0 of this battle
        self.last_tick = None
        self.meas = {}          # uid -> (pts DeI, tooltip level, file time)
        self.last = None        # (matched, total, [(uid, name, mem, calc, lvl)]) of the last apply
        self.logged = True      # self.last was logged
        self.next_log = None

    def reset(self):
        self.tf = None
        self.meas.clear()
        self.last = None
        self.logged = True
        self.mtime = None
        self.ftime = None

    def _log(self, tac, text):
        lg = getattr(tac, "log", None)
        if callable(lg):
            try:
                lg(text)
            except Exception:
                pass

    def _reject(self, tac, reason):
        if reason != self.reason:
            self.reason = reason
            self._log(tac, "FM1c: memory fatigue not used (%s)" % reason)

    def step(self, fatigue, tac, st):
        tick = st.get("tick")
        if (tick is not None and self.last_tick is not None and tick < self.last_tick) \
                or getattr(fatigue, "t0", None) != self.t0:
            self.reset()
            self.t0 = getattr(fatigue, "t0", None)
        if tick is not None:
            self.last_tick = tick
        now = clock()
        self._summary(tac, now)
        if self.next_t is not None and now < self.next_t:
            return
        self.next_t = now + SYNC_S
        path = file_path()
        if not path or not os.path.isfile(path):
            self._reject(tac, "no file")
            return
        try:
            mt = os.stat(path).st_mtime_ns
        except OSError:
            self._reject(tac, "no file")
            return
        if mt == self.mtime:
            if self.ftime is not None and now - self.ftime > STALE_S:
                self._reject(tac, "stale file")     # FM1b stopped writing
            return
        self.mtime = mt
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                text = f.read()
        except OSError:
            self._reject(tac, "unreadable file")
            return
        fus, why, ftime = parse(text, now)
        if why:
            self._reject(tac, why)
            return
        self.ftime = ftime
        if self.reason is not None:
            self.reason = None
            self._log(tac, "FM1c: memory fatigue file ok")
        self._apply(fatigue, tac, st, fus)

    def _pick(self, tac, sus, fus):
        """Matches under the locked transform, or a new transform when none is locked or too few match."""
        n = len(sus)
        if self.tf is not None:
            m = match(sus, fus, self.tf)
            if len(m) >= RECHECK_SHARE * n:
                return m
        name, m = best(sus, fus)
        if name is not None and len(m) >= ACCEPT_MIN and len(m) >= ACCEPT_SHARE * n:
            if name != self.tf:
                self._log(tac, "FM1c: coordinate transform %s (%d/%d units matched)" % (name, len(m), n))
            self.tf = name
            return m
        if self.tf is not None:
            self._log(tac, "FM1c: transform %s lost (%d/%d units match)" % (self.tf, len(m), n))
            self.tf = None
        self.last = (len(m), n, [])
        self.logged = False
        return None

    def _apply(self, fatigue, tac, st, fus):
        per_point, per_level, labels = _consts()
        sus = state_units(fatigue, st)
        m = self._pick(tac, sus, fus)
        if not m:
            return
        mem = getattr(fatigue, "mem", {})
        own_side = getattr(fatigue, "own_side", OWN_SIDE)
        rows = []
        for u in sus:
            e = m.get(u["id"])
            if e is None:
                continue
            uid = u["id"]
            self.meas[uid] = (e["pts"], e["level"], e["time"])
            rec = mem.get(uid)
            calc = None
            if rec is not None:
                calc = rec.pts
                rec.pts = max(0.0, min(100.0, e["pts"] / per_point))
            lvl = e["level"]
            lab = labels[max(0, min(5, lvl))] if lvl is not None else "?"
            rows.append((uid, u.get("name") or uid, min(5.0, max(0.0, e["pts"] / per_level)),
                         None if calc is None else calc / 20.0, lab, u.get("side") == own_side))
        rows.sort(key=lambda r: (not r[5], str(r[0])))
        self.last = (len(m), len(sus), rows)
        self.logged = False

    def _summary(self, tac, now):
        """One line every LOG_S seconds, only when there is a new result."""
        if self.logged or self.last is None:
            return
        if self.next_log is not None and now < self.next_log:
            return
        self.next_log = now + LOG_S
        self.logged = True
        k, n, rows = self.last
        if not rows:
            self._log(tac, "FM1c: %d/%d units matched, no transform, calculation kept" % (k, n))
            return
        parts = ["%s: mem %.1f calc %s lvl %s" % (name, mem, "?" if calc is None else "%.1f" % calc, lab)
                 for _, name, mem, calc, lab, _own in rows[:LOG_UNITS]]
        self._log(tac, "FM1c: %d/%d units matched (transform %s), %s" % (k, n, self.tf, ", ".join(parts)))

    def measured(self, uid):
        r = self.meas.get(uid)
        if r is None:
            return None
        pts, lvl, t = r
        _, per_level, _ = _consts()
        return (min(5.0, max(0.0, pts / per_level)), lvl, max(0.0, clock() - t))


def sync(fatigue, tac, st):
    """Hook from Fatigue.update (battle only). Never raises."""
    global _ACTIVE
    s = None
    try:
        s = fatigue.__dict__.get("_fm1c")
        if s is None:
            s = Sync()
            fatigue._fm1c = s
        _ACTIVE = s
        s.step(fatigue, tac, st)
    except Exception as ex:     # never break the tactician
        if s is not None and not s.err:
            s.err = True
            lg = getattr(tac, "log", None)
            if callable(lg):
                try:
                    lg("FM1c: error %s: %s (memory fatigue skipped)" % (type(ex).__name__, ex))
                except Exception:
                    pass


def measured(uid, fatigue=None):
    """(level float 0..5, tooltip level int or None, age s) of the last measurement, or None."""
    try:
        s = fatigue.__dict__.get("_fm1c") if fatigue is not None else _ACTIVE
        return s.measured(uid) if s is not None else None
    except Exception:
        return None
