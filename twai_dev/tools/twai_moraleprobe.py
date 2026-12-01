"""twai_moraleprobe.py (MOR1): finds the morale field in the probe data of the owner game test G-MOR1.

Usage (from the TWAI_Rome2 folder):
  python twai_dev\\tools\\twai_moraleprobe.py on       probe on (config.json "mor1_probe": true), then start TWAI
  python twai_dev\\tools\\twai_moraleprobe.py off      probe off again after the test
  python twai_dev\\tools\\twai_moraleprobe.py analyze [--probe F] [--truth F] [--event HH:MM:SS ...] [--top N]
Default files: <game>\\twai_morale_probe.jsonl (helper twai_fatmem.py) and <game>\\twai_mor1_truth.jsonl (TWAI).

Method. The probe holds per unit object and second the raw 32-bit words of the unit window and of one living soldier.
Every word that changes is a candidate, read as f32 and as i32, with two signs (the value falls or rises when the
unit loses morale). The truth file gives per second the unit id, the unit pointer (FM1c matching), routing, under
fire, flank and the H1 score. Features per candidate, 0..1:
  drop   sharp fall within 20 s after the unit comes under fire or is flanked (and at the owner's --event times)
  recov  how much of the fall comes back within 90 s (men lost, kills and ammo never come back)
  rout   fresh value minus the value while routing (a morale value is near its bottom while the unit routs)
  event  share of all change that happens near events and routing (timers and positions change all the time)
  men    1 - correlation with the living men (a men counter follows them exactly)
  h1     correlation with the H1 break score (inverted)
  fresh  a fresh unit starts in the upper quarter of its own values
  calm   few big 1 s jumps (angles, animation and random noise jump all the time)
Score = weighted mean, halved when there is no recovery, no low value while routing (when that data exists) or no
calm. Words with at most 16 distinct values are states or flags: they go to the rout flag list (a byte that leaves its
calm value exactly while routing). Pointers and garbage (no sane i32 or f32) are dropped first. A "strong" verdict needs
a routing unit in the data, a fall at the hits and a clear lead over the next field.
"""
import argparse
import array
import base64
import bisect
import json
import math
import os
import struct
import sys
import time
import warnings

import numpy as np

CODE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "twai_mod", "code")
if CODE not in sys.path:
    sys.path.insert(0, CODE)

import twai_fatmem as FM         # noqa: E402
import twai_moralemem as MM      # noqa: E402
import twai_paths                # noqa: E402

EXCLUDE = {"u": {0, FM.U_LEVEL, FM.U_PTS},                                   # vtable, unit fatigue level and points
           "s": {0, FM.O_POS, FM.O_POS + 4, FM.O_POS + 8, FM.O_UNIT, FM.O_FAT, FM.O_LIVE}}
PRE_S, DROP_S, REC_FROM_S, REC_TO_S = 10.0, 20.0, 5.0, 90.0
FLAG_LAG_S = 5.0            # the bridge reads under fire only every 5 ticks: the hit can be up to 5 s before the flag
NEW_UNIT_GAP_S = 600.0      # a pointer unseen this long is another unit (next battle); shorter gaps are pauses
FRESH_S, ZONE_PRE_S, ZONE_POST_S, ROUT_PAD_S, JOIN_S = 10.0, 2.0, 60.0, 10.0, 1.5
MAX_ABS, MIN_F, VALID_MIN = 1e7, 1e-6, 0.9
WEIGHTS = (("drop", 2.0), ("recov", 3.0), ("rout", 3.0), ("event", 1.0), ("men", 1.0), ("h1", 1.0), ("fresh", 0.5))
JUMP, JUMP_SHARE = 0.1, 0.2     # calm: share of 1 s steps larger than JUMP * range; JUMP_SHARE of them gives calm 0
FLAG_MAX_WORDS = 16         # a flag word takes at most this many distinct values
CHUNK = 128                 # offsets per column chunk
STRONG, MARGIN = 0.55, 0.10


# ---------------------------------------------------------------- loading
class Unit:
    """One unit object of one battle block: sample times and the value changes per (space, offset)."""
    def __init__(self, block, ptr):
        self.block, self.ptr = block, ptr
        self.t, self.alive, self.x, self.z = [], [], [], []
        self.ch = {}            # (space, off) -> (array of sample index, array of value; -1 = not readable)
        self.cur = {"u": {}, "s": {}}
        self.events = []        # (kind, time, uid)

    def add(self, sp, off, i, v):
        c = self.ch.get((sp, off))
        if c is None:
            c = self.ch[(sp, off)] = (array.array("l"), array.array("q"))
        c[0].append(i)
        c[1].append(v)

    def frame(self, sp, fr, i):
        cur = self.cur[sp]
        if "k" in fr:
            new = {}
            for off, b64 in fr["k"]:
                d = base64.b64decode(b64)
                n = len(d) // 4
                for j, v in enumerate(struct.unpack("<%dI" % n, d[:4 * n])):
                    new[int(off) + 4 * j] = v
            for off in set(cur) | set(new):
                v = new.get(off, -1)
                if cur.get(off, -1) != v:
                    self.add(sp, off, i, v)
            self.cur[sp] = new
        else:
            for off, v in fr.get("d") or []:
                if cur.get(off, -1) != v:
                    cur[off] = v
                    self.add(sp, off, i, v)


def load_probe(lines):
    """{(n, ptr): Unit}, number of blocks. A pause (new block, same pointers) continues the series; a pointer
    unseen for NEW_UNIT_GAP_S starts a new Unit (n + 1)."""
    units, block, last = {}, 0, {}
    for line in lines:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r, dict):
            continue
        if r.get("type") == "start":
            block += 1
            continue
        p, t = r.get("p"), r.get("t")
        if p is None or isinstance(t, bool) or not isinstance(t, (int, float)):
            continue
        n = last.get(p, 1)
        u = units.get((n, p))
        if u is not None and float(t) - u.t[-1] > NEW_UNIT_GAP_S:
            n, u = n + 1, None
        if u is None:
            u = units[(n, p)] = Unit(block, p)
            last[p] = n
        i = len(u.t)
        u.t.append(float(t))
        for arr, key in ((u.alive, "a"), (u.x, "x"), (u.z, "z")):
            v = r.get(key)
            arr.append(float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else float("nan"))
        for sp in ("u", "s"):
            fr = r.get(sp)
            if isinstance(fr, dict):
                u.frame(sp, fr, i)
    return units, block


def load_truth(lines):
    """Sorted [(time, {ptr: row dict}, [row dicts])]."""
    out = []
    for line in lines:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r, dict) or r.get("type") == "start" or not isinstance(r.get("t"), (int, float)):
            continue
        byptr, rows = {}, []
        for row in r.get("u") or []:
            if isinstance(row, list):
                rec = dict(zip(MM.TRUTH_COLS, row))
                rows.append(rec)
                if rec.get("ptr"):
                    byptr[str(rec["ptr"])] = rec
        out.append((float(r["t"]), byptr, rows))
    out.sort(key=lambda x: x[0])
    return out


def _at(u, t):
    """Index of the sample of u nearest to t within JOIN_S, or None."""
    j = bisect.bisect_left(u.t, t)
    near = [k for k in (j - 1, j) if 0 <= k < len(u.t) and abs(u.t[k] - t) <= JOIN_S]
    return min(near, key=lambda k: abs(u.t[k] - t)) if near else None


def rematch(truth, units):
    """When most truth rows have no pointer (the live FM1c match failed), pair them with the probe units by
    position and men with the FM1c rules (all 8 transforms, then the locked one). Returns the rows filled."""
    import twai_fatsync as FS
    rows = sum(len(x[2]) for x in truth)
    if not rows or sum(1 for x in truth for r in x[2] if r.get("ptr")) >= 0.3 * rows:
        return 0
    tf, filled = None, 0
    for t, byptr, recs in truth:
        fus = []
        for u in units:
            i = _at(u, t)
            if i is not None and all(math.isfinite(v) for v in (u.x[i], u.z[i], u.alive[i])) and u.alive[i] > 0:
                fus.append({"ptr": u.ptr, "x": u.x[i], "z": u.z[i], "alive": u.alive[i]})
        sus = FS.state_units(None, {"units": [dict(r, visible=True) for r in recs if not r.get("ptr")]})
        if not sus or not fus:
            continue
        if tf is None:
            name, m = FS.best(sus, fus)
            if name is None or len(m) < FS.ACCEPT_MIN or len(m) < FS.ACCEPT_SHARE * len(sus):
                continue
            tf = name
        for uid, e in FS.match(sus, fus, tf).items():
            rec = next(r for r in recs if r.get("id") == uid)
            rec["ptr"] = e["ptr"]
            byptr[e["ptr"]] = rec
            filled += 1
    return filled


def _f(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else float("nan")


def join(units, truth, marks):
    """numpy arrays per unit (tn, alivn, routn, firen, flankn, h1n), uid list, events and the event zone."""
    ts = [x[0] for x in truth]
    for u in units:
        n = len(u.t)
        u.tn, u.alivn = np.array(u.t), np.array(u.alive)
        u.routn, u.firen, u.flankn, u.h1n = (np.full(n, np.nan) for _ in range(4))
        u.uid = [None] * n
        for i, t in enumerate(u.t):
            j = bisect.bisect_left(ts, t)
            near = [k for k in (j - 1, j) if 0 <= k < len(ts) and abs(ts[k] - t) <= JOIN_S]
            best = min(near, key=lambda k: abs(ts[k] - t)) if near else None
            rec = truth[best][1].get(u.ptr) if best is not None else None
            if rec:
                for arr, c in ((u.routn, "rout"), (u.firen, "fire"), (u.flankn, "flank"), (u.h1n, "h1")):
                    arr[i] = _f(rec.get(c))
                u.uid[i] = rec.get("id")
        u.events = []
        for kind, arr in (("fire", u.firen), ("flank", u.flankn)):
            for i in range(3, n):
                if arr[i] == 1 and all(arr[k] == 0 for k in range(i - 3, i)):
                    u.events.append((kind, u.t[i], u.uid[i]))
        tz = u.tn
        zone = np.zeros(n, bool)
        for t0 in [e[1] for e in u.events] + list(marks):
            zone |= (tz >= t0 - ZONE_PRE_S) & (tz <= t0 + ZONE_POST_S)
        rt = tz[u.routn == 1]
        if len(rt):
            zone |= np.any(np.abs(tz[:, None] - rt[None, :]) <= ROUT_PAD_S, axis=1)
        u.zone = zone
        ids = [x for x in u.uid if x]
        u.name = max(set(ids), key=ids.count) if ids else None


# ---------------------------------------------------------------- candidates
def candidates(units, sp):
    """{offset: number of distinct raw values (capped)} of the words that change in at least one unit."""
    seen, some = {}, {}
    for u in units:
        for (s, off), (_, vals) in u.ch.items():
            if s != sp or off in EXCLUDE[sp]:
                continue
            got, smp = seen.setdefault(off, set()), some.setdefault(off, [])
            if len(got) <= FLAG_MAX_WORDS:
                got.update(v for v in vals if v >= 0)
            if len(smp) < 400:
                smp.extend(v for v in vals[:100] if v >= 0)
    return {off: len(v) for off, v in sorted(seen.items()) if len(v) >= 2 and _plausible(some[off])}


def _plausible(vals):
    """At least half of the sampled raw values read as a sane i32 or f32 (drops pointers and garbage early)."""
    if not vals:
        return False
    m = np.array(vals, np.int64).astype(np.uint32)[:, None]
    ok = np.ones(m.shape, bool)
    return any(np.isfinite(as_float(m, ok, kind)).mean() >= 0.5 for kind in ("f32", "i32"))


def dense(u, sp, offs):
    n, k = len(u.t), len(offs)
    m, ok = np.zeros((n, k), np.uint32), np.zeros((n, k), bool)
    for j, off in enumerate(offs):
        c = u.ch.get((sp, off))
        if not c:
            continue
        idx, val = np.array(c[0], np.int64), np.array(c[1], np.int64)
        col = np.repeat(val, np.diff(np.append(idx, n)))
        m[idx[0]:, j] = np.where(col >= 0, col, 0).astype(np.uint32)
        ok[idx[0]:, j] = col >= 0
    return m, ok


def as_float(m, ok, kind):
    with np.errstate(all="ignore"):
        v = (m.view(np.int32) if kind == "i32" else m.view(np.float32)).astype(np.float64)
        bad = ~ok | ~np.isfinite(v) | (np.abs(v) > MAX_ABS)
        if kind == "f32":
            bad |= (v != 0) & (np.abs(v) < MIN_F)
    v[bad] = np.nan
    return v


# ---------------------------------------------------------------- features
def _clip(x):
    return np.clip(x, 0.0, 1.0)


def drop_at(t, w, rout, t0, rng):
    """(drop, recovery, (pre, low, low time, later)) of every column at time t0, or None."""
    pre = (t >= t0 - FLAG_LAG_S - PRE_S) & (t < t0 - FLAG_LAG_S)
    post = (t >= t0 - FLAG_LAG_S) & (t <= t0 + DROP_S)
    if not pre.any() or not post.any():
        return None
    k = w.shape[1]
    pre_v = np.nanmedian(w[pre], axis=0)
    p, tp = w[post], t[post]
    am = np.where(np.isnan(p), np.inf, p).argmin(axis=0)
    low = p[am, np.arange(k)]
    tm = tp[am]
    d = _clip((pre_v - np.nanmedian(p, axis=0)) / rng)     # median after the hit: noise does not count as a drop
    late = ((t[:, None] >= tm[None, :] + REC_FROM_S) & (t[:, None] <= tm[None, :] + REC_TO_S)
            & (rout != 1)[:, None])
    later = np.nanmax(np.where(late, w, np.nan), axis=0)
    span = pre_v - low
    rc = _clip((later - low) / np.where(span > 1e-12, span, np.nan))
    rc = np.where(d >= 0.05, rc, 0.0)
    return d, rc, (pre_v, low, tm, later)


def _corr(w, a):
    rows = np.isfinite(a)
    if rows.sum() < 5 or np.nanstd(a[rows]) <= 0:
        return None
    wc = w[rows] - np.nanmean(w[rows], axis=0)
    wc[np.isnan(wc)] = 0.0
    ac = a[rows] - a[rows].mean()
    den = np.sqrt((wc ** 2).sum(axis=0) * (ac ** 2).sum())
    return np.where(den > 0, (wc * ac[:, None]).sum(axis=0) / np.where(den > 0, den, 1.0), np.nan)


def features(units, ws, marks):
    """{feature: column vector}, range per column, valid share per column."""
    k = ws[0].shape[1]
    pool = np.vstack(ws)
    lo, hi = np.nanpercentile(pool, [5, 95], axis=0)
    rng = hi - lo
    rng = np.where(rng > 1e-9, rng, np.nan)
    valid = np.isfinite(pool).mean(axis=0)
    feat, drops, recs = {}, [], []
    for u, w in zip(units, ws):
        for _, t0, _ in u.events:
            r = drop_at(u.tn, w, u.routn, t0, rng)
            if r is not None:
                drops.append(r[0])
                recs.append(r[1])
    for t0 in marks:
        per = [r for r in (drop_at(u.tn, w, u.routn, t0, rng) for u, w in zip(units, ws)) if r is not None]
        if per:
            dd, rr = np.vstack([r[0] for r in per]), np.vstack([r[1] for r in per])
            best = np.where(np.isnan(dd), -1.0, dd).argmax(axis=0)
            drops.append(dd[best, np.arange(k)])
            recs.append(rr[best, np.arange(k)])
    if drops:
        feat["drop"], feat["recov"] = np.nanmean(np.vstack(drops), axis=0), np.nanmean(np.vstack(recs), axis=0)
    ros, cs, hs, fr = [], [], [], []
    num, den, zoned = np.zeros(k), np.zeros(k), False
    jumps, steps = np.zeros(k), 0
    for u, w in zip(units, ws):
        r = u.routn == 1
        fresh = (u.tn <= u.tn[0] + FRESH_S) & ~r
        if r.sum() >= 3 and fresh.any():
            ros.append(_clip((np.nanmedian(w[fresh], axis=0) - np.nanmean(w[r], axis=0)) / rng))
        if len(w) >= 2:
            dw = np.abs(np.diff(w, axis=0))
            dw[np.isnan(dw)] = 0.0
            num += dw[u.zone[1:]].sum(axis=0)
            den += dw.sum(axis=0)
            jumps += (dw > JUMP * np.nan_to_num(rng, nan=np.inf)).sum(axis=0)
            steps += len(dw)
            zoned = zoned or bool(u.zone.any())
        c = _corr(w, u.alivn)
        if c is not None:
            cs.append(c)
        c = _corr(w, -u.h1n)
        if c is not None:
            hs.append(c)
        if fresh.any():
            q = np.nanpercentile(w, 75, axis=0)
            fr.append(np.where(np.isnan(q), np.nan,
                               (np.nanmedian(w[fresh], axis=0) >= q - 0.1 * rng).astype(float)))
    if ros:
        feat["rout"] = np.nanmean(np.vstack(ros), axis=0)
    if zoned:
        feat["event"] = np.where(den > 0, num / np.where(den > 0, den, 1.0), 0.0)
    if cs:
        feat["men"] = 1.0 - _clip(np.nanmean(np.vstack(cs), axis=0))
    if hs:
        feat["h1"] = _clip(np.nanmean(np.vstack(hs), axis=0))
    if fr:
        feat["fresh"] = np.nanmean(np.vstack(fr), axis=0)
    if steps:
        feat["calm"] = 1.0 - _clip(jumps / float(steps) / JUMP_SHARE)
    return feat, rng, valid


def combine(feat, k):
    num, den = np.zeros(k), 0.0
    for name, wt in WEIGHTS:
        if name in feat:
            num += wt * np.nan_to_num(feat[name], nan=0.0)
            den += wt
    score = num / den if den else np.zeros(k)
    if "recov" in feat:
        score = score * (0.5 + 0.5 * _clip(np.nan_to_num(feat["recov"], nan=0.0) / 0.25))
    if "rout" in feat:
        score = score * (0.5 + 0.5 * _clip(np.nan_to_num(feat["rout"], nan=0.0) / 0.3))
    if "calm" in feat:
        score = score * (0.5 + 0.5 * feat["calm"])
    return score


def flags(units, mats, offs, sp):
    """Rout flag candidates: a byte that leaves its calm value exactly while the bridge reports routing."""
    rout = np.concatenate([u.routn for u in units])
    known = np.isfinite(rout)
    rr_all = rout == 1
    if (rr_all & known).sum() < 3 or (~rr_all & known).sum() < 3:
        return []
    mp, okp = np.vstack([m for m, _ in mats]), np.vstack([ok for _, ok in mats])
    out = []
    for j, off in enumerate(offs):
        sel = okp[:, j] & known
        if sel.sum() < 10 or len(np.unique(mp[sel, j])) > FLAG_MAX_WORDS:
            continue
        rr = rr_all[sel]
        if rr.sum() < 3 or (~rr).sum() < 3:
            continue
        for b in range(4):
            v = ((mp[sel, j] >> np.uint32(8 * b)) & np.uint32(0xFF)).astype(np.int64)
            if len(np.unique(v)) < 2:
                continue
            calm = int(np.bincount(v[~rr]).argmax())
            pred = v != calm
            ba = 0.5 * ((pred & rr).sum() / rr.sum() + (~pred & ~rr).sum() / (~rr).sum())
            if ba >= 0.8:
                out.append({"space": sp, "off": off, "byte": b, "ba": float(ba), "calm": calm,
                            "rout_val": int(np.bincount(v[rr]).argmax())})
    return out


# ---------------------------------------------------------------- analysis
def _clock(t):
    return time.strftime("%H:%M:%S", time.localtime(t))


def mark_times(marks, t_first):
    """HH:MM:SS on the day of the first probe sample -> wall clock seconds."""
    out = []
    for m in marks or ():
        try:
            h, mi, s = (int(x) for x in str(m).split(":"))
        except ValueError:
            continue
        lt = time.localtime(t_first)
        t = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, h, mi, s, 0, 0, -1))
        out.append(t + 86400 if t < t_first - 43200 else t)
    return out


def field_name(sp, off):
    return "%s+0x%x" % (sp, off)


def rank(units, mats, offs, nvals, sp, tmarks):
    """Score rows of one column chunk: every offset as f32 and i32, both signs."""
    rows = []
    for kind in ("f32", "i32"):
        vs = [as_float(m, ok, kind) for m, ok in mats]
        for sign in (1, -1):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                feat, rng, valid = features(units, [sign * v for v in vs], tmarks)
                score = combine(feat, len(offs))
            for j, off in enumerate(offs):
                if valid[j] < VALID_MIN or not np.isfinite(rng[j]) or nvals[off] <= FLAG_MAX_WORDS:
                    continue        # few distinct values: a state or flag, listed by flags()
                rows.append({"space": sp, "off": off, "kind": kind, "sign": sign, "score": float(score[j]),
                             "feat": {n: float(np.nan_to_num(f[j], nan=0.0)) for n, f in feat.items()}})
    return rows


def analyze(probe_lines, truth_lines=(), marks=(), top=10):
    umap, blocks = load_probe(probe_lines)
    units = [u for u in umap.values() if len(u.t) >= 5]
    res = {"ranking": [], "best": None, "verdict": "no data", "config": None, "flags": [], "evidence": [],
           "info": {"blocks": blocks, "units": len(units), "samples": sum(len(u.t) for u in units)}}
    if not units:
        return res
    truth = load_truth(truth_lines or ())
    tmarks = mark_times(marks, min(u.t[0] for u in units))
    res["info"]["rematched"] = rematch(truth, units)
    join(units, truth, tmarks)
    res["info"].update({"truth": len(truth), "events": sum(len(u.events) for u in units), "marks": len(tmarks),
                        "routing_units": sum(1 for u in units if (u.routn == 1).sum() >= 3)})
    rows, fl = [], []
    for sp in ("u", "s"):
        nvals = candidates(units, sp)
        allo = sorted(nvals)
        for c0 in range(0, len(allo), CHUNK):           # column chunks keep the memory small
            offs = allo[c0:c0 + CHUNK]
            mats = [dense(u, sp, offs) for u in units]
            fl += flags(units, mats, offs, sp)
            rows += rank(units, mats, offs, nvals, sp, tmarks)
    rows.sort(key=lambda r: (-r["score"], -r["feat"].get("drop", 0.0), r["space"], r["off"]))
    res["ranking"] = rows[:max(1, top)]
    res["flags"] = sorted(fl, key=lambda f: -f["ba"])[:5]
    if not rows:
        return res
    best = res["best"] = rows[0]
    other = next((r for r in rows[1:] if (r["space"], r["off"]) != (best["space"], best["off"])), None)
    f = best["feat"]
    ok = (best["score"] >= STRONG and (other is None or best["score"] - other["score"] >= MARGIN)
          and f.get("drop", 0.0) >= 0.2 and f.get("rout", 0.0) >= 0.3)
    if "drop" not in f and "rout" not in f:
        res["verdict"] = "no ground truth (no events, no routing): do not configure"
    elif "rout" not in f:
        res["verdict"] = "weak: no routing unit in the data, do not configure (score %.2f)" % best["score"]
    else:
        res["verdict"] = ("strong" if ok else "weak: do not configure, repeat the test") + \
            " (score %.2f, next other field %.2f)" % (best["score"], other["score"] if other else 0.0)
    describe(res, units, best, tmarks)
    return res


def describe(res, units, best, tmarks):
    """Config values (fresh and routing raw values) and evidence lines of the best field."""
    sp, off, kind, sign = best["space"], best["off"], best["kind"], best["sign"]
    fresh, routv, ev = [], [], []
    for u in units:
        m, ok = dense(u, sp, [off])
        v = as_float(m, ok, kind)[:, 0]
        r = u.routn == 1
        fm = (u.tn <= u.tn[0] + FRESH_S) & ~r & np.isfinite(v)
        if fm.any():
            fresh.append(float(np.median(v[fm])))
        if r.sum() >= 3 and np.isfinite(v[r]).any():
            routv.append(float(np.nanmean(v[r])))
            if len(ev) < 12:
                ev.append("rout %s %s from %s: %.3g while routing, %.3g fresh" % (
                    u.name or "?", u.ptr, _clock(u.t[int(np.argmax(r))]), np.nanmean(v[r]),
                    fresh[-1] if fm.any() else float("nan")))
        for kd, t0, uid in u.events:
            out = drop_at(u.tn, (sign * v)[:, None], u.routn, t0, np.array([1.0]))
            if out is not None and len(ev) < 12:
                pre, low, tm, later = (float(x[0]) for x in out[2])
                ev.append("%s %s %s %s: %.3g -> %.3g (at +%d s), later %.3g" % (
                    kd, _clock(t0), uid or "?", u.ptr, sign * pre, sign * low, round(tm - t0), sign * later))
    for t0 in tmarks:
        ev.append("owner mark %s" % _clock(t0))
    full = float(np.median(fresh)) if fresh else None
    if routv:
        zero, how = float(np.median(routv)), "mean while routing"
    else:
        zero, how = None, "no routing seen"
    res["config"] = {"MOR1_SPACE": sp, "MOR1_OFFSET": off, "MOR1_KIND": kind, "MOR1_FULL": full, "MOR1_ZERO": zero,
                     "zero_from": how}
    res["evidence"] = ev


def report(res):
    i = res["info"]
    out = ["MOR1 probe analysis",
           "Data: %d battle block(s), %d units, %d samples; truth %d samples, %d events, %d routing units, "
           "%d owner marks" % (i.get("blocks", 0), i.get("units", 0), i.get("samples", 0), i.get("truth", 0),
                               i.get("events", 0), i.get("routing_units", 0), i.get("marks", 0))]
    if i.get("rematched"):
        out.append("Truth rows without a unit pointer: %d matched again by position and men" % i["rematched"])
    if not res["ranking"]:
        out.append("No candidate field found.")
        return "\n".join(out)
    out.append("Top fields (score 0..1, features 0..1):")
    for n, r in enumerate(res["ranking"], 1):
        out.append("  %2d. %-9s %s %-5s %.2f  %s" % (n, field_name(r["space"], r["off"]), r["kind"],
                                                    "falls" if r["sign"] > 0 else "rises", r["score"],
                                                    " ".join("%s %.2f" % kv for kv in sorted(r["feat"].items()))))
    out.append("Verdict: %s" % res["verdict"])
    c = res["config"]
    if c:
        out.append("Config for twai_mod/code/twai_moralemem.py (only with a strong verdict):")
        out.append('    MOR1_SPACE = "%s"' % c["MOR1_SPACE"])
        out.append("    MOR1_OFFSET = 0x%x" % c["MOR1_OFFSET"])
        out.append('    MOR1_KIND = "%s"' % c["MOR1_KIND"])
        out.append("    MOR1_FULL = %s" % (None if c["MOR1_FULL"] is None else "%.4g" % c["MOR1_FULL"]))
        out.append("    MOR1_ZERO = %s   # %s" % (None if c["MOR1_ZERO"] is None else "%.4g" % c["MOR1_ZERO"],
                                                  c["zero_from"]))
    if res["evidence"]:
        out.append("Evidence:")
        out += ["  " + e for e in res["evidence"]]
    if res["flags"]:
        out.append("Rout flag candidates:")
        out += ["  %s byte %d: calm %d, routing %d, balanced accuracy %.2f" % (
            field_name(f["space"], f["off"]), f["byte"], f["calm"], f["rout_val"], f["ba"]) for f in res["flags"]]
    return "\n".join(out)


# ---------------------------------------------------------------- config switch and command line
def config_file():
    return twai_paths.config_path() or os.path.normpath(os.path.join(twai_paths.CODE_DIR, os.pardir, "config.json"))


def set_probe(on, path=None):
    """Sets or removes "mor1_probe" in config.json, all other keys kept. Returns the path."""
    path = path or config_file()
    text = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
    try:
        c = json.loads(text) if text.strip() else {}
    except ValueError:
        raise SystemExit("config.json is broken, nothing changed: %s" % path)
    if on:
        c[MM.PROBE_KEY] = True
    else:
        c.pop(MM.PROBE_KEY, None)
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(c) + ("\n" if text.endswith("\n") else ""))
    return path


def _lines(path):
    """Lines of a file, read one by one (the probe file can hold some hundred MB)."""
    if not path or not os.path.isfile(path):
        return
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            yield line


def main(argv=None):
    ap = argparse.ArgumentParser(description="MOR1 morale probe: switch and analysis")
    ap.add_argument("cmd", choices=("on", "off", "analyze"))
    ap.add_argument("--probe", help="probe file (default <game>\\%s)" % MM.PROBE_NAME)
    ap.add_argument("--truth", help="truth file (default <game>\\%s)" % MM.TRUTH_NAME)
    ap.add_argument("--event", action="append", default=[], help="owner clock time HH:MM:SS of a hit (repeatable)")
    ap.add_argument("--top", type=int, default=10)
    args = ap.parse_args(argv)
    if args.cmd in ("on", "off"):
        p = set_probe(args.cmd == "on")
        print("MOR1 probe %s in %s. %s" % (args.cmd, p, "Start TWAI now (2 Start TWAI.bat)." if args.cmd == "on"
                                           else "TWAI runs as before."))
        return 0
    game = twai_paths.game_dir() or ""
    probe = args.probe or os.path.join(game, MM.PROBE_NAME)
    truth = args.truth or os.path.join(game, MM.TRUTH_NAME)
    if not os.path.isfile(probe):
        print("No probe file: %s" % probe)
        return 1
    print(report(analyze(_lines(probe), _lines(truth), args.event, args.top)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
