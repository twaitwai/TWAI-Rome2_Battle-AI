"""twai_moralemem.py (package MOR1): real unit morale from Rome2 memory, next to the fatigue reader FM1b.

Rome 2 has no Lua getter for morale, so H1 (twai_combatstate.py) estimates a break score 0..100. This module brings
the real value once its place in the unit object is known. Three parts:

1. Helper side (called by twai_fatmem.py, the elevated admin process). When MOR1_OFFSET is set, every unit in
   twai_fatigue_mem.json gets "morale" (raw value, ver stays 1, FM1c ignores the key). When the probe is on
   (config.json "mor1_probe": true, read when the helper starts), the helper runs every 1 s and Probe writes
   <game>\\twai_morale_probe.jsonl: per unit and sample the unit object window PROBE_LO..PROBE_HI (it holds the unit
   fatigue at 0x944/0x948) and the whole object of one living soldier, as keyframes (every PROBE_KEY_S) and deltas.
2. TWAI side, probe on: MoraleMem writes <game>\\twai_mor1_truth.jsonl every tick (unit id, side, matched unit
   pointer, men, routing, under fire, flank, H1 score). twai_dev/tools/twai_moraleprobe.py joins both files and
   ranks the candidate fields (owner game test G-MOR1).
3. TWAI side, offset set: blend() gives H1 the memory morale when the reading is fresh (file time at most STALE_S
   old): break = MOR1_WEIGHT * (100 - morale %) + (1 - MOR1_WEIGHT) * estimate. Log line
   "MOR1: A1.3 morale 34 (memory) vs break estimate 58". No offset, no reading, routing or MOR1_ON False: the
   estimate is returned unchanged.

MOR2 (G-MOR1 done): the layout is u+0x8f0 i32 (DeI morale points). Without a global MOR1_FULL/ZERO pair the scale is
per unit: 100 % = the highest value read while the unit was calm (its baseline), 0 % = ums_broken_threshold_upper
of the _kv_morale rows of the active load order, so 100 - morale % is the share of the way from fresh to broken. No
calm reading or no threshold: the estimate stays. The helper also writes "rflag" (byte u+0x8ec, 0 calm, 2 or 3
routing); TWAI logs it ("MOR2: A1.3 rout flag 2 (memory), state routing no") and offers rout_flag(); H1 keeps the
routing of the state.

Units are matched to file units with twai_fatsync.match (the transform FM1c locked, else the best one). Cavalry is not
in the file (riders are another object class), so cavalry keeps the estimate.
Hooks (twai_combatstate.py): update() after CombatState.update, blend() in _eval before rounding.
No import of twai_tactics or twai_combatstate. Nothing here raises into the caller.
"""
import base64
import json
import math
import os
import struct
import time

import twai_morx as MX   # MORX: morale numbers relative to the load order (MX.MORX_ON)

MOR1_ON = True              # MOR1: memory morale for H1 (changes nothing while MOR1_OFFSET is None)
MOR2_ON = True              # MOR2: the configured layout below is used; False = as with MOR1_OFFSET None (no morale)

# Layout, valid only for Empire.Retail.dll PE date 0x69ce2041 (twai_fatmem.DLL_TS; the helper stops on another build).
# Set by MOR2 after the owner game test G-MOR1 (twai_dev/tools/twai_moraleprobe.py analyze).
# MOR2 (01.12., G-MOR1 session 20261201_000321): u+0x8f0 i32 is the clamped current morale in DeI points (fresh 27 to
# 89 by unit, routing below the broken threshold); u+0x8f4 is its near twin (raw or target, goes lower when routing).
MOR1_SPACE = "u"            # "u": offset from the unit pointer, "s": offset in the soldier object (mean of living men)
MOR1_OFFSET = 0x8f0         # byte offset of the morale value
MOR1_KIND = "i32"           # "f32" or "i32"
MOR1_FULL = None            # optional global scale: raw value of a fresh unit (morale 100 %). Both None (MOR2 default):
MOR1_ZERO = None            # per unit scale, 100 % = the calm baseline, 0 % = DeI ums_broken_threshold_upper
MOR2_ROUT_OFFSET = 0x8ec    # MOR2: byte 0 of u+0x8ec is the rout flag (0 calm, 2 or 3 routing or shattered); None = off
MOR2_BREAK_KEY = "ums_broken_threshold_upper"   # _kv_morale row of the active load order: morale at or below = broken
MOR2_MIN_SPAN = 5.0         # baseline minus broken threshold below this: no memory value (estimate kept)

MOR1_WEIGHT = 0.75          # share of the memory value in the H1 break score, the rest is the estimate
STALE_S = 12.0              # a reading whose file time is older than this is not used
SYNC_S = 1.0                # wall clock seconds between two checks of the file
LOG_S = 30.0                # a unit is logged again after this time when its morale moved by LOG_STEP or more
LOG_STEP = 10.0

PROBE_KEY = "mor1_probe"                    # config.json switch for the probe (twai_moraleprobe.py on / off)
PROBE_NAME = "twai_morale_probe.jsonl"      # written by the helper
TRUTH_NAME = "twai_mor1_truth.jsonl"        # written by TWAI
PROBE_LO, PROBE_HI = 0x000, 0x1000          # unit window; covers the unit fatigue 0x944/0x948 +-0x400 and more
PROBE_KEY_S = 30.0                          # keyframe period per object
PROBE_GAP_S = 30.0                          # a longer gap between two samples starts a new battle block
PROBE_MAX_MB = 400                          # the probe stops writing above this file size
PROBE_CHECK_S = 60.0                        # TWAI side: config.json is read again after this time
PAGE = 4096
TRUTH_COLS = ("id", "side", "ptr", "men", "rout", "fire", "h1", "flank", "est", "x", "z", "kind")   # x, z, kind:
# the analysis can match units to pointers again offline when the live match failed (e.g. in a siege)

FILE_OVERRIDE = None        # tests: full path of twai_fatigue_mem.json
TRUTH_OVERRIDE = None       # tests: full path of the truth file
UMS_OVERRIDE = None         # tests: {key: value} instead of the _kv_morale rows of the packs
clock = time.time           # tests replace it


# ---------------------------------------------------------------- shared
def configured():
    scale = (MOR1_FULL is None and MOR1_ZERO is None) or global_scale()
    return MOR2_ON and MOR1_OFFSET is not None and scale and MOR1_KIND in ("f32", "i32") and MOR1_SPACE in ("u", "s")


def global_scale():
    """True when one FULL/ZERO pair is set (MOR1 style); False = per unit scale (MOR2)."""
    return MOR1_FULL is not None and MOR1_ZERO is not None and MOR1_FULL != MOR1_ZERO


def probe_wanted():
    """True when config.json has "mor1_probe": true."""
    try:
        import twai_paths
        return twai_paths.load_config().get(PROBE_KEY) is True
    except Exception:  # noqa
        return False


def decode(raw, kind=None):
    """Finite float from 4 raw bytes, or None."""
    if not raw or len(raw) < 4:
        return None
    v = struct.unpack_from("<f" if (kind or MOR1_KIND) == "f32" else "<i", raw, 0)[0]
    v = float(v)
    return v if math.isfinite(v) else None


def percent(raw, base=None, broken=None, min_span=None):
    """Morale 0..100 from a raw value, or None. Global scale when MOR1_FULL/ZERO are set, else MOR2: the share of the
    way from the unit's calm baseline (100) down to the DeI broken threshold (0). min_span (MORX, a share of the morale
    band of the load order) replaces MOR2_MIN_SPAN."""
    if raw is None or not configured():
        return None
    if global_scale():
        return max(0.0, min(100.0, 100.0 * (raw - MOR1_ZERO) / float(MOR1_FULL - MOR1_ZERO)))
    if base is None or broken is None or base - broken < (MOR2_MIN_SPAN if min_span is None else min_span):
        return None
    return max(0.0, min(100.0, 100.0 * (raw - broken) / float(base - broken)))


def dei_state(raw, ums):
    """DeI morale state of a raw value from the ums_ thresholds (broken, wavering, shaken, steady), or ""."""
    try:
        for name in ("broken", "wavering", "shaken"):
            top = ums.get("ums_%s_threshold_upper" % name)
            if top is not None and raw <= top:
                return name
        return "steady" if ums.get("ums_steady_threshold_lower") is not None else ""
    except Exception:  # noqa
        return ""


_UMS = {}   # (game dir, table, prefix) -> (signature, rows)


def ums_rows():
    """{key: value} of the ums_ rows of the _kv_morale tables of the active load order (highest pack first), cached;
    {} when nothing is readable. TWAI side only: the helper never calls it (lazy imports)."""
    return dict(UMS_OVERRIDE) if UMS_OVERRIDE is not None else kv_rows("_kv_morale_tables", "ums_")


def kv_rows(t, prefix):
    """{key: value} of the numeric rows of a _kv table of the active load order whose key starts with prefix, cached;
    {} when nothing is readable (ums_rows; MORX looks at all _kv_morale rows with prefix "")."""
    try:
        import twai_paths
        import twai_mapfiles as M
        g = twai_paths.game_dir()
        packs = M.active_db_packs(g) if g else None
        if not packs:
            return {}
        sig = M._signature(packs, M.read_used_mods(g)[2])
        hit = _UMS.get((g, t, prefix))
        if hit and hit[0] == sig:
            return dict(hit[1])
        import twai_db as TD
        schema, src = TD.load_schema(M.schema_path(g)), []
        for n, p in packs:
            files = {inner.rsplit("\\", 1)[-1]: M.read_pack_file(p, inner)
                     for inner in M.pack_files(p, "db\\%s\\" % t)}
            if files:
                src.append((n, files))
        out = {}
        for r in (M.merge_rows(src, t, schema) if src else []):
            k, v = str(r.get("key") or ""), r.get("value")
            if k.startswith(prefix) and k not in out and isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = float(v)
        _UMS[(g, t, prefix)] = (sig, out)
        return dict(out)
    except Exception:  # noqa
        return {}


def _rotate(path):
    """An old file becomes <name>_prev.jsonl (one older copy is kept)."""
    try:
        if os.path.isfile(path):
            os.replace(path, path[:-len(".jsonl")] + "_prev.jsonl")
    except OSError:
        pass


# ---------------------------------------------------------------- helper side (twai_fatmem.py)
def read_segments(src, addr, size):
    """[(relative offset, bytes)] of the readable page pieces of addr..addr+size (a bad page loses only itself)."""
    out, a, end = [], addr, addr + size
    while a < end:
        b = min(end, (a // PAGE + 1) * PAGE)
        d = src.read(a, b - a)
        if d is not None and len(d) == b - a:
            if out and out[-1][0] + len(out[-1][1]) == a - addr:
                out[-1] = (out[-1][0], out[-1][1] + d)
            else:
                out.append((a - addr, d))
        a = b
    return out


def _words(segs, base=0):
    w = {}
    for rel, d in segs:
        for i in range(0, len(d) - 3, 4):
            w[base + rel + i] = struct.unpack_from("<I", d, i)[0]
    return w


class Probe:
    """Writes the probe file (one json line per unit and sample). Never raises."""
    def __init__(self, path, log=None, lo=PROBE_LO, hi=PROBE_HI, max_mb=PROBE_MAX_MB):
        self.path, self.lo, self.hi, self.max_bytes = path, lo, hi, int(max_mb * 1024 * 1024)
        self.log = log or (lambda line: None)
        self.prev = {}          # (ptr, space) -> (words, keyframe time)
        self.soldier = {}       # unit ptr -> address of the soldier that is followed
        self.started, self.full, self.size, self.lines, self.last_t = False, False, 0, 0, None
        _rotate(path)

    def reset(self):
        """Battle over: the next sample starts a new battle block."""
        self.prev, self.soldier, self.started = {}, {}, False

    def _frame(self, key, words, now, segs, base=0):
        old = self.prev.get(key)
        if old is None or now - old[1] >= PROBE_KEY_S or set(old[0]) != set(words):
            self.prev[key] = (words, now)
            return {"k": [[base + rel, base64.b64encode(d).decode("ascii")] for rel, d in segs]}
        self.prev[key] = (words, old[1])
        return {"d": [[o, v] for o, v in sorted(words.items()) if old[0].get(o) != v]}

    def sample(self, src, now, units, known, objs, o_unit, is_live, dll_ts=None):
        if self.full:
            return
        if self.last_t is not None and now - self.last_t > PROBE_GAP_S:
            self.reset()                    # no sample for a while: a new battle
        self.last_t = now
        try:
            lines = []
            if not self.started:
                self.started = True
                lines.append({"type": "start", "t": round(now, 3), "lo": self.lo, "hi": self.hi,
                              "dll": "0x%08x" % dll_ts if dll_ts else None})
            men = {}
            for a, d in zip(known, objs):
                if is_live(d):
                    men.setdefault(struct.unpack_from("<I", d, o_unit)[0], []).append((a, d))
            for u in units:
                p = int(str(u["ptr"]), 16)
                segs = read_segments(src, p + self.lo, self.hi - self.lo)
                rec = {"t": round(now, 3), "p": u["ptr"], "x": u.get("x"), "z": u.get("z"),
                       "a": u.get("alive"), "f": u.get("pts")}
                if segs:
                    rec["u"] = self._frame((p, "u"), _words(segs, self.lo), now, segs, self.lo)
                live = dict(men.get(p, []))
                if live:
                    sa = self.soldier.get(p)
                    if sa not in live:
                        sa = self.soldier[p] = min(live)
                        self.prev.pop((p, "s"), None)          # a new soldier starts with a keyframe
                    d = live[sa]
                    rec["s"] = self._frame((p, "s"), _words([(0, d)]), now, [(0, d)])
                    rec["sa"] = "0x%x" % sa
                lines.append(rec)
            text = "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in lines)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(text)
            self.size += len(text)
            self.lines += len(lines)
            if self.size >= self.max_bytes:
                self.full = True
                self.log("MOR1 probe: size limit %d MB reached, probe stopped" % (self.max_bytes // 1048576))
        except Exception as e:  # noqa
            self.log("MOR1 probe: error %r" % (e,))


def add_morale(src, units, known, objs, o_unit, is_live):
    """Adds "morale" (raw, rounded) to each unit dict of the fatigue file when the layout is configured."""
    if not configured():
        return
    by_unit = {}
    if MOR1_SPACE == "s":
        for d in objs:
            if is_live(d):
                by_unit.setdefault(struct.unpack_from("<I", d, o_unit)[0], []).append(d)
    for u in units:
        try:
            p = int(str(u["ptr"]), 16)
            if MOR1_SPACE == "u":
                ro = MOR2_ROUT_OFFSET
                lo = MOR1_OFFSET if ro is None else min(ro, MOR1_OFFSET)
                hi = MOR1_OFFSET + 4 if ro is None else max(ro + 1, MOR1_OFFSET + 4)
                blk = src.read(p + lo, hi - lo) if hi - lo <= 64 else None   # one read for both when they are close
                v = decode(blk[MOR1_OFFSET - lo:MOR1_OFFSET - lo + 4] if blk else src.read(p + MOR1_OFFSET, 4))
                if ro is not None:
                    fb = blk[ro - lo:ro - lo + 1] if blk else src.read(p + ro, 1)
                    if fb and len(fb) >= 1:
                        u["rflag"] = fb[0]   # MOR2: rout flag byte
            else:
                vals = [decode(d[MOR1_OFFSET:MOR1_OFFSET + 4]) for d in by_unit.get(p, [])]
                vals = [x for x in vals if x is not None]
                v = sum(vals) / len(vals) if vals else None
            if v is not None and abs(v) < 1e9:
                u["morale"] = round(v, 3)
        except Exception:  # noqa
            continue


def helper_step(core, now, units, objs, layout):
    """twai_fatmem.FatMem.cycle: units = helper_step(self, now, self.units(objs), objs, (O_UNIT, O_LIVE, O_DEADBYTE)).
    Adds the morale values and writes a probe sample. Returns the unit list. Never raises."""
    probe = getattr(core, "probe", None)
    if not configured() and probe is None:
        return units
    try:
        o_unit, o_live, o_dead = layout

        def is_live(d):
            return struct.unpack_from("<I", d, o_live)[0] != 0 and not d[o_dead] & 0x80
        add_morale(core.src, units, core.known, objs, o_unit, is_live)
        if probe is not None:
            probe.sample(core.src, now, units, core.known, objs, o_unit, is_live, getattr(core, "dll_ts", None))
    except Exception:  # noqa
        pass
    return units


def attach(core, game, log=None, wanted=None):
    """twai_fatmem.main: with the probe on, core.probe writes <game>\\PROBE_NAME and the cycle runs every 1 s."""
    if not (probe_wanted() if wanted is None else wanted):
        return None
    core.probe, core.interval = Probe(os.path.join(game, PROBE_NAME), log), 1
    if log:
        log("MOR1 probe on: %s, interval 1 s" % PROBE_NAME)
    return core.probe


# ---------------------------------------------------------------- TWAI side
def file_path():
    if FILE_OVERRIDE:
        return FILE_OVERRIDE
    import twai_fatsync as FS
    return FS.file_path()


def truth_path():
    if TRUTH_OVERRIDE:
        return TRUTH_OVERRIDE
    import twai_paths
    d = twai_paths.game_dir()
    return os.path.join(d, TRUTH_NAME) if d else None


def parse(text, now):
    """[{"ptr", "alive", "x", "z", "morale"}], file time; or None, None (broken, wrong ver, not ok, stale)."""
    try:
        d = json.loads(text)
    except (ValueError, TypeError):
        return None, None
    if not isinstance(d, dict) or d.get("ver") != 1 or d.get("status") != "ok":
        return None, None
    t = d.get("time")
    if isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t) or now - t > STALE_S:
        return None, None
    out = []
    for e in d.get("units") or []:
        if not isinstance(e, dict):
            continue
        vals = [e.get(k) for k in ("alive", "x", "z")]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in vals) or vals[0] <= 0:
            continue
        m = e.get("morale")
        m = float(m) if isinstance(m, (int, float)) and not isinstance(m, bool) and math.isfinite(m) else None
        rf = e.get("rflag")
        rf = rf if isinstance(rf, int) and not isinstance(rf, bool) and 0 <= rf <= 255 else None
        out.append({"ptr": str(e.get("ptr")), "alive": float(vals[0]), "x": float(vals[1]), "z": float(vals[2]),
                    "morale": m, "rflag": rf})
    return out, float(t)


class MoraleMem:
    def __init__(self):
        self.last_tick = None
        self.next_t = None
        self.mtime = None
        self.read = {}          # uid -> (raw morale, file time)
        self.ptr = {}           # uid -> unit pointer (hex) of the last match
        self.est = {}           # uid -> last H1 estimate given to blend()
        self.logged = {}        # uid -> (wall time, morale %) of the last log line
        self.probe = None
        self.probe_t = None
        self.truth = None       # truth file path once started
        self.err = False
        self.base = {}          # MOR2: uid -> highest raw morale read while the unit was calm (100 %)
        self.rflag = {}         # MOR2: uid -> (rout flag byte, file time)
        self.rlog = {}          # MOR2: uid -> (flag set, state routing) of the last rout flag line
        self.ums = None         # MOR2: ums_ rows of the load order, read once
        self.ums_said = False
        self.rows = None        # MORX: all _kv_morale rows, read once when ums_ has no broken threshold
        self.bkey = None        # MORX: the broken threshold key found by words ("" = none)
        self.bnd = None         # MORX: morale band of the load order (False = unknown)
        self.calm_n = {}        # MORX: uid -> number of calm readings (the baseline is frozen after MX.BASE_N)
        self.applied = {}       # MORX: uid -> True when the last blend() used the memory morale

    def reset(self):
        self.next_t = self.mtime = None
        self.read, self.ptr, self.est, self.logged = {}, {}, {}, {}
        self.base, self.rflag, self.rlog = {}, {}, {}
        self.calm_n, self.applied = {}, {}
        self.probe_t = None
        if self.truth:
            self._write({"type": "start", "t": round(clock(), 3)})

    def step(self, tac, st):
        tick = st.get("tick")
        if tick is not None and self.last_tick is not None and tick < self.last_tick:
            self.reset()
        if tick is not None:
            self.last_tick = tick
        now = clock()
        if self.probe_t is None or now - self.probe_t >= PROBE_CHECK_S:
            self.probe_t, self.probe = now, probe_wanted()
        if not configured() and not self.probe:
            return
        if self.next_t is None or now >= self.next_t:
            self.next_t = now + SYNC_S
            self._sync(tac, st, now)
            if self.read and self.ums is None and configured() and not global_scale():
                self.broken(tac)   # MOR2: the pack read (about 0.6 s once) at the first memory value, often deployment
            self._rout_log(tac, st, now)
        if self.probe:
            self._truth(tac, st, now)

    def _sync(self, tac, st, now):
        path = file_path()
        try:
            mt = os.stat(path).st_mtime_ns if path else None
        except OSError:
            mt = None
        if mt is None or mt == self.mtime:
            return
        self.mtime = mt
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                fus, ftime = parse(f.read(), now)
        except OSError:
            return
        if fus is None:
            return
        import twai_fatsync as FS
        fat = getattr(tac, "fatigue", None)
        sus = FS.state_units(fat, st)
        tf = getattr(getattr(fat, "__dict__", {}).get("_fm1c"), "tf", None)
        m = FS.match(sus, fus, tf) if tf else None
        if not m or len(m) < FS.RECHECK_SHARE * len(sus):
            name, m = FS.best(sus, fus)
            if name is None or len(m) < FS.ACCEPT_MIN or len(m) < FS.ACCEPT_SHARE * len(sus):
                m = {}
        self.ptr = {uid: e["ptr"] for uid, e in m.items()}
        by_id = {u.get("id"): u for u in st.get("units") or []}
        for uid, e in m.items():
            if e.get("rflag") is not None:
                self.rflag[uid] = (e["rflag"], ftime)
            if e["morale"] is not None:
                self.read[uid] = (e["morale"], ftime)
                if self._calm(tac, by_id.get(uid), e):
                    n = self.calm_n.get(uid, 0)
                    self.calm_n[uid] = n + 1
                    if not MX.MORX_ON or n < MX.BASE_N:   # MORX: the baseline of the early calm readings, then frozen
                        self.base[uid] = max(self.base.get(uid, e["morale"]), e["morale"])

    @staticmethod
    def _calm(tac, u, e):
        """MOR2: a reading counts for the baseline only from a calm unit: not routing, no rout flag, not under fire,
        H1 level 1 (ready). A unit first seen in a fight gets no baseline until it is calm, so no memory value."""
        if not u or u.get("routing") or u.get("under_fire") or e.get("rflag"):
            return False
        h1 = getattr(tac, "h1", None)
        try:
            return h1 is None or h1.level(u.get("id")) == 1
        except Exception:  # noqa
            return False

    def broken(self, tac=None):
        """MOR2: DeI broken threshold (MOR2_BREAK_KEY) of the load order, or None (logged once)."""
        if self.ums is None:
            self.ums = ums_rows()
        v = self.ums.get(MOR2_BREAK_KEY)
        if v is None and MX.MORX_ON:
            v = self._other_break(tac)
        if v is None and not self.ums_said and tac is not None:
            self.ums_said = True
            _log(tac, "MOR2: no %s in the load order (memory morale off, H1 keeps the estimate)" % MOR2_BREAK_KEY)
        return v

    def _other_break(self, tac):
        """MORX: the broken threshold of a load order without MOR2_BREAK_KEY, found by words in all _kv_morale rows; the key
        is logged once. None = MOR2 stays off."""
        if self.bkey is None:
            self.rows = dict(UMS_OVERRIDE) if UMS_OVERRIDE is not None else kv_rows("_kv_morale_tables", "")
            self.bkey = MX.find_break_key(self.rows) or ""
            if self.bkey and tac is not None:
                _log(tac, "MORX: no %s, the broken threshold is %s = %s of the load order"
                     % (MOR2_BREAK_KEY, self.bkey, self.rows[self.bkey]))
        return self.rows.get(self.bkey) if self.bkey else None

    def _band(self, tac):
        """MORX: morale band of the load order (steady minus broken threshold, else the unit morale spread), 0 = unknown."""
        if self.bnd is None:
            b = MX.band(self.rows if self.rows else (self.ums or {}), self.broken(tac), getattr(tac, "db", None))
            self.bnd = b if b and b > 0 else 0
        return self.bnd

    def _min_span(self, tac):
        """MORX: smallest accepted baseline minus broken threshold, a share of the band; None = MOR2_MIN_SPAN."""
        b = self._band(tac) if MX.MORX_ON else 0
        return MX.min_span(b) if b else None

    def reading(self, uid, tac=None):
        """(morale %, age s) of a fresh reading, or None."""
        r = self.read.get(uid)
        if r is None or not configured():
            return None
        age = clock() - r[1]
        if age > STALE_S:
            return None
        pct = percent(r[0]) if global_scale() else percent(r[0], self.base.get(uid), self.broken(tac), self._min_span(tac))
        return None if pct is None else (pct, max(0.0, age))

    def rout_flag(self, uid):
        """MOR2: fresh rout flag byte of a unit (0 calm, 2 or 3 routing or shattered), or None."""
        r = self.rflag.get(uid)
        return None if r is None or clock() - r[1] > STALE_S else r[0]

    def was_applied(self, uid):
        """MORX: True when the last blend() of the unit used the memory morale (the score is then not pure estimate)."""
        return bool(self.applied.get(uid))

    def _rout_log(self, tac, st, now):
        """MOR2: logs a unit when its pair (memory rout flag set, state routing) changes; calm units stay silent."""
        for u in st.get("units") or []:
            uid = u.get("id")
            f = self.rout_flag(uid)
            if f is None:
                continue
            pair = (f != 0, bool(u.get("routing")))
            if self.rlog.get(uid, (False, False)) != pair:
                self.rlog[uid] = pair
                _log(tac, "MOR2: %s rout flag %d (memory), state routing %s" % (uid, f, "yes" if pair[1] else "no"))

    def _write(self, rec):
        try:
            with open(self.truth, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, separators=(",", ":")) + "\n")
        except OSError:
            pass

    def _truth(self, tac, st, now):
        if self.truth is None:
            p = truth_path()
            if not p:
                return
            _rotate(p)
            self.truth = p
            self._write({"type": "start", "t": round(now, 3)})
            _log(tac, "MOR1: probe on, truth file %s" % TRUTH_NAME)
        h1 = getattr(tac, "h1", None)
        rows = []
        for u in st.get("units") or []:
            uid = u.get("id")
            if uid is None or u.get("kind") == "ship":
                continue
            facts = h1.facts(uid) if h1 is not None else {}
            sc = h1.score(uid) if h1 is not None else None
            rows.append([uid, u.get("side"), self.ptr.get(uid), u.get("men"), 1 if u.get("routing") else 0,
                         None if u.get("under_fire") is None else (1 if u.get("under_fire") else 0), sc,
                         1 if facts.get("flank") else 0, self.est.get(uid), u.get("x"), u.get("z"), u.get("kind")])
        self._write({"t": round(now, 3), "tick": st.get("tick"), "u": rows})

    def blend(self, tac, u, est):
        self.applied[u["id"]] = False
        r = self.reading(u["id"], tac)
        if r is None:
            return est
        pct = r[0]
        w = MOR1_WEIGHT
        if MX.MORX_ON and not global_scale() and self._band(tac):
            # MORX: a baseline just above the broken threshold carries little memory weight (modifier noise)
            w = MOR1_WEIGHT * MX.span_weight(self.base[u["id"]] - self.broken(tac), self._band(tac))
            if w <= 0.0:
                return est
        self.applied[u["id"]] = True
        self.est[u["id"]] = int(round(est))
        last, now = self.logged.get(u["id"]), clock()
        if last is None or (now - last[0] >= LOG_S and abs(pct - last[1]) >= LOG_STEP):
            self.logged[u["id"]] = (now, pct)
            raw = self.read[u["id"]][0]
            more = ("raw %d" % round(raw) if global_scale() else "raw %d, fresh %d, DeI %s"
                    % (round(raw), round(self.base[u["id"]]), dei_state(raw, self.ums or {}) or "?"))
            _log(tac, "MOR1: %s morale %d (memory) vs break estimate %d (%s)" % (u["id"], round(pct), round(est), more))
        return w * (100.0 - pct) + (1.0 - w) * est


from twai_unitq import log_safe as _log


def update(tac, st):
    """Per tick hook (twai_combatstate.update, after the H1 scores). Never raises."""
    mm = None
    try:
        mm = tac.__dict__.get("mor1")
        if mm is None:
            mm = tac.mor1 = MoraleMem()
        mm.step(tac, st)
    except Exception as ex:  # noqa
        if mm is not None and not mm.err:
            mm.err = True
            _log(tac, "MOR1: error %s: %s (memory morale skipped)" % (type(ex).__name__, ex))


def blend(tac, u, est):
    """H1 break score: the estimate blended with the fresh memory morale, else the estimate unchanged."""
    if not configured():
        return est
    try:
        mm = tac.__dict__.get("mor1")
        return est if mm is None else mm.blend(tac, u, est)
    except Exception:  # noqa
        return est


def applied(tac, uid):
    """MORX: True when the H1 score of the unit was changed by the memory morale in its last evaluation."""
    try:
        mm = tac.__dict__.get("mor1")
        return False if mm is None else mm.was_applied(uid)
    except Exception:  # noqa
        return False


def rout_flag(tac, uid):
    """MOR2: fresh memory rout flag byte of a foot unit (0 calm, 2 or 3 routing or shattered), or None. For later users
    of routing; today only logged ("MOR2: A1.3 rout flag 2 (memory), state routing no")."""
    try:
        mm = tac.__dict__.get("mor1")
        return None if mm is None else mm.rout_flag(uid)
    except Exception:  # noqa
        return None
