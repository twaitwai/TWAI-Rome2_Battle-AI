"""twai_formprobe.py (FORM1): finds the formation field (phalanx, shield wall, testudo) in the MOR1 probe data.

Usage (from the TWAI_Rome2 folder):
  python twai_dev\\tools\\twai_formprobe.py steps          the owner steps of game test G-FORM1 (German)
  python twai_dev\\tools\\twai_formprobe.py on | off       probe on / off (config.json "mor1_probe", the MOR1 probe)
  python twai_dev\\tools\\twai_formprobe.py <session folder> [--probe F] [--truth F ...] [--mark HH:MM:SS ...] [--top N]
Files: the logs twai_general_log.txt and twai_log.txt of the session folder; the probe and truth files from the session
folder when they are there, else from the game folder (twai_morale_probe.jsonl, twai_mor1_truth.jsonl, and the
*_prev.jsonl copies a TWAI restart leaves: the probe falls back to _prev when its time span holds no toggle).

Method. Events from the logs: every phalanx toggle TWAI sent ("Phalanx: A1.3 on (...)", "off (...)"), merged with the
bridge line of the same toggle ("[battle4f] PH4: A1.3 after toggle <key>"), and the speed evidence ("Phalanx: A1.3 seen
on", "PH4: A1.3 belief corrected to on (speed ...)"). A toggle that later speed evidence contradicts is left out. The
truth row of the same seconds gives the unit pointer of the id (ids are reused from battle to battle). Per 32-bit word
of the unit window and of the soldier object:
  hits   the word changes (net) within -2..+4 s of a toggle (log times are whole seconds): share of the toggles
  quiet  changes on own units far (> 6 s) from any ability toggle of that unit, outside routing and the owner's marks.
         Own units without a formation are the control group: a move, target or order word changes there too.
  prec   hits / (hits + quiet)
  dir    best bit: share of the "on" and "off" toggles where it flips the right way
  sep    best bit: balanced accuracy between the samples believed on and off, per unit that has both, mean
Score = hits * prec * (0.5 + 0.5 * max(dir, sep)), lowered when only one of several toggled units shows it. A word with
prec below 0.5 is rejected (it changes without toggles too). The best word is broken down into the bit or byte that
flips; the output gives the FORM1_* lines for twai_mod/code/twai_formmem.py. Owner marks (--mark, his own shield
wall or testudo toggles, unit unknown) count as a hit when any unit changes the word near the mark.
"""
import argparse
import bisect
import os
import re
import sys
import warnings

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import twai_moraleprobe as MP    # noqa: E402  (probe and truth readers; puts twai_mod/code on sys.path)
import twai_moralemem as MM      # noqa: E402
import twai_paths                # noqa: E402

NEAR_PRE_S, NEAR_POST_S = 2.0, 4.0   # a toggle hit: net change of the word from t0 - 2 s to t0 + 4 s
QUIET_S = 6.0               # control: a change this far from any toggle of the unit counts against the word
ID_JOIN_S = 2.5             # truth row of an event: nearest with the id within this
COVER_S = 2.0               # a sample is in the control group only when a truth row is this close (own side known)
ROUT_PAD_S = 10.0           # routing breaks the formation: samples this close to routing are not counted
MERGE_S = 3.0               # a bridge toggle line this close to a "Phalanx:" toggle of the same unit is that toggle
SPAN_PAD_S = 5.0
SEG_MAX_S = 600.0           # a belief holds at most this long after its event
MIN_PREC = 0.5
STRONG, MARGIN = 0.6, 0.15
TWIN_D = 0.02               # words this close to the best one with the same hits are its twins (one formation sets
                            # a flag and its stat changes at once): a 0/1 word is shown first, the lead is over the rest
BIT_SHARE = 0.8             # the best bit flips in at least this share of the hits: kind "bit"
LOG_NAMES = ("twai_general_log.txt", "twai_log.txt")

RE_TOGGLE = re.compile(r"^(\d\d:\d\d:\d\d) Phalanx: (\S+) (on|off) \(")
RE_SEEN = re.compile(r"^(\d\d:\d\d:\d\d) Phalanx: (\S+) seen (on|off) ")
RE_CORR = re.compile(r"^(\d\d:\d\d:\d\d) PH4: (\S+) belief corrected to (on|off) \(")
RE_BRIDGE = re.compile(r"^(\d\d:\d\d:\d\d) \[battle4f\] PH4: (\S+) after toggle ([^:\s]+)")

STEPS_DE = r"""FORM1 Spieltest G-FORM1: Formation aus dem Spielspeicher finden
1. Probe einschalten: python twai_dev\tools\twai_formprobe.py on
   (das setzt "mor1_probe": true in twai_mod\config.json).
2. TWAI starten (2 Start TWAI.bat) und beim Admin-Fenster "Ja" klicken (das liest den Spielspeicher).
3. Eine Feldschlacht spielen, in der die KI-Armee Pikeniere oder Hopliten hat, mindestens 5 Minuten.
   TWAI schaltet die Phalanx selbst ein und aus und schreibt jede Umschaltung ins Log.
4. Wenn du magst: eine eigene Einheit mit Schildwall oder Testudo 3 bis 4 Mal ein- und ausschalten,
   mindestens 30 Sekunden Abstand, und jedes Mal die PC-Uhrzeit (Stunde:Minute:Sekunde) notieren.
5. Nach der Schlacht TWAI beenden. Vor dem Auswerten TWAI nicht neu starten.
6. Auswerten (neuester Ordner in twai_dev\sitzungen, deine Uhrzeiten als --mark):
   python twai_dev\tools\twai_formprobe.py twai_dev\sitzungen\<Ordner> --mark 21:14:05 --mark 21:15:10
7. Probe ausschalten: python twai_dev\tools\twai_formprobe.py off
8. Die ganze Ausgabe an Claude geben. Claude traegt dann den Platz im Speicher ein."""


# ---------------------------------------------------------------- logs
def parse_logs(lines):
    """[{"hms", "uid", "kind" (toggle, seen, key), "state" (on, off, None), "key"}] in file order."""
    out = []
    for line in lines:
        line = line.rstrip("\n")
        m = RE_TOGGLE.match(line)
        if m:
            out.append({"hms": m.group(1), "uid": m.group(2), "kind": "toggle", "state": m.group(3), "key": None})
            continue
        m = RE_SEEN.match(line) or RE_CORR.match(line)
        if m:
            out.append({"hms": m.group(1), "uid": m.group(2), "kind": "seen", "state": m.group(3), "key": None})
            continue
        m = RE_BRIDGE.match(line)
        if m:
            out.append({"hms": m.group(1), "uid": m.group(2), "kind": "key", "state": None, "key": m.group(3)})
    return out


def build_events(recs, t_first):
    """Toggles [{"uid", "t", "state", "key", "check"}], speed evidence, other ability toggles. Times: wall clock
    seconds (the middle of the logged second, on the day of the first probe sample)."""
    for r in recs:
        r["t"] = MP.mark_times([r["hms"]], t_first)[0] + 0.5
    toggles = [dict(r, check=None) for r in recs if r["kind"] == "toggle"]
    seen = sorted((dict(r) for r in recs if r["kind"] == "seen"), key=lambda r: r["t"])
    others = []
    for b in (r for r in recs if r["kind"] == "key"):
        near = [g for g in toggles if g["uid"] == b["uid"] and g["key"] is None and abs(g["t"] - b["t"]) <= MERGE_S]
        if near:
            g = min(near, key=lambda g: abs(g["t"] - b["t"]))
            g["key"], g["t"] = b["key"], min(g["t"], b["t"])
        else:
            others.append(dict(b))
    keys = {g["key"] for g in toggles if g["key"]}
    toggles += [dict(o, check=None) for o in others if o["key"] in keys]   # a phalanx key toggled by other code
    others = [o for o in others if o["key"] not in keys]
    toggles.sort(key=lambda g: g["t"])
    for i, g in enumerate(toggles):
        if g["state"] is None:
            continue
        nxt = next((h["t"] for h in toggles[i + 1:] if h["uid"] == g["uid"]), float("inf"))
        ev = next((e for e in seen if e["uid"] == g["uid"] and g["t"] + NEAR_POST_S < e["t"] < nxt), None)
        if ev is not None:
            g["check"] = "agrees" if ev["state"] == g["state"] else "contradicts"
    return toggles, seen, others


# ---------------------------------------------------------------- joining
class Truth:
    def __init__(self, truth):
        self.rows = truth
        self.ts = [x[0] for x in truth]

    def near(self, t, tol):
        """Indexes of the truth entries within tol of t, nearest first."""
        j = bisect.bisect_left(self.ts, t)
        out, a, b = [], j - 1, j
        while a >= 0 and t - self.ts[a] <= tol:
            out.append(a)
            a -= 1
        while b < len(self.ts) and self.ts[b] - t <= tol:
            out.append(b)
            b += 1
        return sorted(out, key=lambda k: abs(self.ts[k] - t))

    def rec(self, t, uid):
        for k in self.near(t, ID_JOIN_S):
            for r in self.rows[k][2]:
                if r.get("id") == uid and r.get("ptr"):
                    return r
        return None


def find_unit(by_ptr, ptr, t):
    for u in by_ptr.get(str(ptr), ()):
        if u.t[0] - SPAN_PAD_S <= t <= u.t[-1] + SPAN_PAD_S:
            return u
    return None


def series(u, key):
    """(sample index, value) of the readable values of a word, as changes; unreadable pages (-1) dropped."""
    c = u.ch.get(key)
    if not c:
        return None
    idx, val = np.array(c[0], np.int64), np.array(c[1], np.int64)
    ok = val >= 0
    idx, val = idx[ok], val[ok]
    if not len(val):
        return None
    keep = np.ones(len(val), bool)
    keep[1:] = val[1:] != val[:-1]
    return idx[keep], val[keep]


def value_at(s, i):
    """Value of series s at sample i (the first value before its first change), or None."""
    j = int(np.searchsorted(s[0], i, side="right")) - 1
    return int(s[1][max(j, 0)]) if len(s[1]) else None


def hit(u, s, t0):
    """(before, after) when the word changes net from t0 - NEAR_PRE_S to t0 + NEAR_POST_S, else None."""
    tn = u.tn
    a = int(np.searchsorted(tn, t0 - NEAR_PRE_S, side="left")) - 1
    b = int(np.searchsorted(tn, t0 + NEAR_POST_S, side="right")) - 1
    if b < 0 or b <= a:
        return None
    va, vb = value_at(s, max(a, 0)), value_at(s, b)
    if a < 0 or va is None or vb is None or va == vb:
        return None
    return va, vb


def _far(t_arr, events, pad):
    if not len(events):
        return np.ones(len(t_arr), bool)
    ev = np.sort(np.array(events, float))
    j = np.searchsorted(ev, t_arr)
    d = np.full(len(t_arr), np.inf)
    lo, hi = np.clip(j - 1, 0, len(ev) - 1), np.clip(j, 0, len(ev) - 1)
    d = np.minimum(np.abs(t_arr - ev[lo]), np.abs(t_arr - ev[hi]))
    return d > pad


def control_mask(u, truth, own_side, ev_times, marks):
    """Samples of u that count for the control group: own side known from a near truth row, not routing, far from
    every ability toggle of the unit and from the owner's marks."""
    n = len(u.t)
    own, rout = np.zeros(n, bool), np.zeros(n, bool)
    for i, t in enumerate(u.t):
        ks = truth.near(t, COVER_S)
        if not ks:
            continue
        r = truth.rows[ks[0]][1].get(u.ptr)
        if r is not None and r.get("side") == own_side:
            own[i] = True
            rout[i] = r.get("rout") == 1
    m = own & _far(u.tn, ev_times, QUIET_S) & _far(u.tn, marks, QUIET_S)
    if rout.any():
        m &= _far(u.tn, u.tn[rout], ROUT_PAD_S)
    return m


# ---------------------------------------------------------------- scoring
def _bits(before, after, states):
    """dir: best (bit, value after "on") share of the directional hits where the bit flips the right way."""
    if not len(states):
        return 0.0, None, None
    b = np.array(before, np.uint64)
    a = np.array(after, np.uint64)
    on = np.array([s == "on" for s in states])
    best = (0.0, None, None)
    for bit in range(32):
        bb, ab = (b >> np.uint64(bit)) & np.uint64(1), (a >> np.uint64(bit)) & np.uint64(1)
        flip = bb != ab
        for von in (0, 1):
            right = flip & np.where(on, ab == von, ab != von)
            sh = float(right.mean())
            if sh > best[0]:
                best = (sh, bit, von)
    return best


def separation(units, labels, offs, sp):
    """{offset: (sep 0..1, bit)} from the samples believed on and off, mean over the units that have both."""
    acc, cnt = {}, {}
    for u in units:
        lab = labels.get(id(u))
        if lab is None or not (lab == 1).any() or not (lab == 0).any():
            continue
        cols = [o for o in offs if (sp, o) in u.ch]
        if not cols:
            continue
        m, ok = MP.dense(u, sp, cols)
        rows_on, rows_off = lab == 1, lab == 0
        for bit in range(32):
            bv = ((m >> np.uint32(bit)) & np.uint32(1)).astype(np.float64)
            bv[~ok] = np.nan
            with np.errstate(all="ignore"), warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                ron = np.nanmean(bv[rows_on], axis=0)
                roff = np.nanmean(bv[rows_off], axis=0)
            bal = 0.5 * (ron + 1.0 - roff)
            bal = np.where(np.isfinite(bal), np.maximum(bal, 1.0 - bal), 0.5)
            for o, v in zip(cols, bal):
                a = acc.setdefault(o, np.full(32, 0.0))
                a[bit] += v
        for o in cols:
            cnt[o] = cnt.get(o, 0) + 1
    out = {}
    for o, a in acc.items():
        mean = a / cnt[o]
        bit = int(np.argmax(mean))
        out[o] = (max(0.0, (float(mean[bit]) - 0.5) * 2.0), bit)
    return out


def labels_for(u, toggles, seen):
    """Per sample of u: 1 believed on, 0 off, -1 not known (near an event, routing not known here)."""
    evs = sorted([(g["t"], g["state"]) for g in toggles if g.get("unit") is u and g["state"]
                  and g["check"] != "contradicts"] + [(e["t"], e["state"]) for e in seen if e.get("unit") is u])
    lab = np.full(len(u.t), -1, np.int8)
    tn = u.tn
    for k, (t0, stt) in enumerate(evs):
        t1 = evs[k + 1][0] - NEAR_PRE_S if k + 1 < len(evs) else t0 + SEG_MAX_S
        sel = (tn >= t0 + NEAR_POST_S) & (tn < min(t1, t0 + SEG_MAX_S))
        lab[sel] = 1 if stt == "on" else 0
    return lab


def _flag01(r):
    """The word only takes 0 and 1 at the toggles (a plain flag)."""
    return bool(r["hitlist"]) and all(b in (0, 1) and a in (0, 1) for b, a, _ in r["hitlist"])


def breakdown(sp, off, hits):
    """Config lines for the word: bit, byte or i32 with the values after on and off."""
    xs = [b ^ a for b, a, _ in hits]
    flips = [sum(1 for x in xs if x >> bit & 1) for bit in range(32)]
    bit = int(np.argmax(flips))
    on_after = [a for _, a, s in hits if s == "on"]
    off_after = [a for _, a, s in hits if s == "off"]
    if xs and flips[bit] >= BIT_SHARE * len(xs):
        on1 = sum(1 for a in on_after if a >> bit & 1)
        off1 = sum(1 for a in off_after if a >> bit & 1)
        if on_after:
            von = 1 if on1 * 2 >= len(on_after) else 0
        else:
            von = (0 if off1 * 2 >= len(off_after) else 1) if off_after else None
        cfg = {"FORM1_SPACE": sp, "FORM1_OFFSET": off + bit // 8, "FORM1_KIND": "bit", "FORM1_BIT": bit % 8,
               "FORM1_ON_VALUES": (von,) if von is not None else (), "FORM1_OFF_VALUES": (1 - von,) if von is not None
               else ()}
        return cfg
    for k in range(4):
        if xs and all(x & ~(0xff << (8 * k)) & 0xffffffff == 0 for x in xs):
            return {"FORM1_SPACE": sp, "FORM1_OFFSET": off + k, "FORM1_KIND": "byte",
                    "FORM1_ON_VALUES": tuple(sorted({a >> (8 * k) & 0xff for a in on_after})),
                    "FORM1_OFF_VALUES": tuple(sorted({a >> (8 * k) & 0xff for a in off_after}))}

    def i32(v):
        return v - (1 << 32) if v >= 1 << 31 else v
    return {"FORM1_SPACE": sp, "FORM1_OFFSET": off, "FORM1_KIND": "i32",
            "FORM1_ON_VALUES": tuple(sorted({i32(a) for a in on_after})),
            "FORM1_OFF_VALUES": tuple(sorted({i32(a) for a in off_after}))}


def config_lines(cfg):
    out = []
    for k in ("FORM1_SPACE", "FORM1_OFFSET", "FORM1_KIND", "FORM1_BIT", "FORM1_ON_VALUES", "FORM1_OFF_VALUES"):
        if k in cfg:
            v = cfg[k]
            out.append("%s = %s" % (k, "0x%x" % v if k == "FORM1_OFFSET" else repr(v)))
    return out


def analyze(probe_lines, truth_lines=(), log_lines=(), marks=(), top=10):
    """Result dict: counts, ranking, rejected, state list, verdict, config of the best word."""
    units, blocks = MP.load_probe(probe_lines)
    units = [u for u in units.values() if len(u.t) >= 5]
    for u in units:
        u.tn = np.array(u.t)
    res = {"units": len(units), "blocks": blocks, "rank": [], "rejected": [], "state": [], "verdict": "none",
           "config": None, "notes": []}
    if not units:
        res["notes"].append("no probe units")
        return res
    t_first = min(u.t[0] for u in units)
    truth = MP.load_truth(truth_lines)
    MP.rematch(truth, units)
    T = Truth(truth)
    by_ptr = {}
    for u in units:
        by_ptr.setdefault(str(u.ptr), []).append(u)
    toggles, seen, others = build_events(parse_logs(log_lines), t_first)
    tmarks = MP.mark_times(marks, t_first)
    sides = {}
    for e in toggles + seen + others:
        r = T.rec(e["t"], e["uid"])
        e["unit"] = find_unit(by_ptr, r["ptr"], e["t"]) if r else None
        if r is not None and e["unit"] is not None:
            sides[r.get("side")] = sides.get(r.get("side"), 0) + 1
    own_side = max(sides, key=sides.get) if sides else "A"
    pos = [g for g in toggles if g["unit"] is not None and g["check"] != "contradicts"]
    res.update(toggles=len(toggles), agrees=sum(g["check"] == "agrees" for g in toggles),
               contradicts=sum(g["check"] == "contradicts" for g in toggles), mapped=len(pos),
               marks=len(tmarks), own_side=own_side, keys=sorted({g["key"] for g in toggles if g["key"]}))
    if not pos and not tmarks:
        res["notes"].append("no toggle of the logs falls on a probe unit with a truth row (check the files and times)")
        return res
    evented = []
    for g in pos:
        if g["unit"] not in evented:
            evented.append(g["unit"])
    ev_times = {}
    for e in toggles + others:
        if e["unit"] is not None:
            ev_times.setdefault(id(e["unit"]), []).append(e["t"])
    ctrl = {id(u): control_mask(u, T, own_side, ev_times.get(id(u), []), tmarks) for u in units}
    res["control_units"] = sum(1 for u in units if ctrl[id(u)].any())
    labels = {id(u): labels_for(u, toggles, seen) for u in evented}
    n_pos = len(pos) + len(tmarks)
    for sp in ("u", "s"):
        hits = {}
        for g in pos:
            for (s_, off) in g["unit"].ch:
                if s_ != sp or off in MP.EXCLUDE[sp]:
                    continue
                s = series(g["unit"], (sp, off))
                if s is None or len(s[0]) < 2:
                    continue
                h = hit(g["unit"], s, g["t"])
                if h is not None:
                    hits.setdefault(off, []).append((h[0], h[1], g["state"], g["unit"]))
        mark_hits = {}
        for tm in tmarks:
            for u in units:
                for (s_, off) in u.ch:
                    if s_ != sp or off in MP.EXCLUDE[sp] or (off, tm) in mark_hits:
                        continue
                    s = series(u, (sp, off))
                    if s is not None and len(s[0]) >= 2 and hit(u, s, tm) is not None:
                        mark_hits[(off, tm)] = True
        mh = {}
        for (off, _tm) in mark_hits:
            mh[off] = mh.get(off, 0) + 1
        cand = sorted(set(hits) | set(mh))
        sep = separation(evented, labels, sorted({o for u in evented for (s_, o) in u.ch
                                                  if s_ == sp and o not in MP.EXCLUDE[sp]}), sp)
        for off, (sv, bit) in sep.items():
            res["state"].append({"field": MP.field_name(sp, off), "sep": sv, "bit": bit,
                                 "hits": len(hits.get(off, ()))})
        for off in cand:
            hs = hits.get(off, [])
            quiet = 0
            for u in units:
                m = ctrl[id(u)]
                if not m.any():
                    continue
                s = series(u, (sp, off))
                if s is None or len(s[0]) < 2:
                    continue
                quiet += int(m[s[0][1:]].sum())
            nh = len(hs) + mh.get(off, 0)
            hit_rate = nh / float(n_pos)
            prec = nh / float(nh + quiet) if nh + quiet else 0.0
            dl = [(b, a, st) for b, a, st, _ in hs if st]
            dshare, dbit, _ = _bits([x[0] for x in dl], [x[1] for x in dl], [x[2] for x in dl])
            sv = sep.get(off, (0.0, None))[0]
            units_hit = len({id(x[3]) for x in hs})
            uf = min(1.0, units_hit / float(min(2, len(evented)))) if evented else 1.0
            score = hit_rate * prec * (0.5 + 0.5 * max(dshare, sv)) * (uf if pos else 1.0)
            row = {"field": MP.field_name(sp, off), "sp": sp, "off": off, "score": score, "hits": len(hs),
                   "mark_hits": mh.get(off, 0), "units": units_hit, "quiet": quiet, "prec": prec, "dir": dshare,
                   "sep": sv, "hitlist": [(b, a, st) for b, a, st, _ in hs]}
            (res["rank"] if prec >= MIN_PREC else res["rejected"]).append(row)
    res["rank"].sort(key=lambda r: -r["score"])
    if res["rank"]:
        lead = res["rank"][0]
        twins = [r for r in res["rank"] if lead["score"] - r["score"] <= TWIN_D and r["hits"] == lead["hits"]
                 and r["units"] == lead["units"]]
        twins.sort(key=lambda r: (not _flag01(r), r["sp"] != "u", r["off"]))   # a 0/1 word first, then the lowest
        res["rank"] = twins + [r for r in res["rank"] if r not in twins]
        res["twins"] = [r["field"] for r in twins[1:]]
    res["rejected"].sort(key=lambda r: (-(r["hits"] + r["mark_hits"]), r["field"]))
    res["state"].sort(key=lambda r: -r["sep"])
    res["rank"], res["rejected"], res["state"] = res["rank"][:top], res["rejected"][:top], res["state"][:top]
    if res["rank"]:
        b = res["rank"][0]
        rest = res["rank"][1 + len(res.get("twins", ())):]
        nxt = rest[0]["score"] if rest else 0.0
        res["config"] = breakdown(b["sp"], b["off"], b["hitlist"]) if b["hitlist"] else None
        many = len(evented) < 2 or b["units"] >= 2
        res["verdict"] = ("strong" if b["score"] >= STRONG and b["score"] - nxt >= MARGIN and b["hits"] >= 3 and many
                          else "weak")
    if not res.get("control_units"):
        res["notes"].append("no own unit with a truth row outside the toggles: prec has no control group")
    return res


def report(res):
    out = ["FORM1 formation probe: %d probe units in %d blocks, own side %s" % (res["units"], res["blocks"],
                                                                                res.get("own_side"))]
    if "toggles" in res:
        out.append("toggles in the logs %d (speed evidence agrees %d, contradicts %d: left out), on a probe unit %d, "
                   "owner marks %d, control units %d, keys %s" % (
                       res["toggles"], res["agrees"], res["contradicts"], res["mapped"], res["marks"],
                       res.get("control_units", 0), ", ".join(res["keys"]) or "-"))
    out += ["note: " + n for n in res["notes"]]
    if res["rank"]:
        out.append("")
        out.append("Rank  field        score  hits  marks units quiet  prec   dir   sep")
        for i, r in enumerate(res["rank"], 1):
            out.append("%3d   %-11s  %.2f  %4d  %4d  %4d  %5d  %.2f  %.2f  %.2f" % (
                i, r["field"], r["score"], r["hits"], r["mark_hits"], r["units"], r["quiet"], r["prec"], r["dir"],
                r["sep"]))
    out.append("")
    out.append("Verdict: %s" % {"strong": "strong: set the config lines below",
                                "weak": "weak: check the ranking before setting anything",
                                "none": "none: no field changes with the toggles"}[res["verdict"]])
    if res.get("twins"):
        out.append("Twins of the best field (they change together with it): " + ", ".join(res["twins"]))
    if res["config"]:
        out.append("Config (twai_mod/code/twai_formmem.py):")
        out += ["  " + ln for ln in config_lines(res["config"])]
    if res["rejected"]:
        out.append("")
        out.append("Rejected (they change without toggles too): " + ", ".join(
            "%s (hits %d, quiet %d)" % (r["field"], r["hits"], r["quiet"]) for r in res["rejected"]))
    if res["state"]:
        out.append("")
        out.append("Fields that differ between samples believed in and out of formation (best bit):")
        out += ["  %-11s sep %.2f bit %d hits %d" % (r["field"], r["sep"], r["bit"], r["hits"])
                for r in res["state"] if r["sep"] > 0]
    return "\n".join(out)


# ---------------------------------------------------------------- files
def _span(path):
    """(first t, last t) of a probe file from its head and tail, or None."""
    import json
    try:
        first = last = None
        with open(path, "rb") as f:
            for raw in f:
                r = json.loads(raw)
                if isinstance(r, dict) and isinstance(r.get("t"), (int, float)) and r.get("p"):
                    first = float(r["t"])
                    break
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 65536))
            for raw in f.read().splitlines()[1:] or []:
                try:
                    r = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(r, dict) and isinstance(r.get("t"), (int, float)):
                    last = float(r["t"])
        return (first, last) if first is not None and last is not None else None
    except (OSError, ValueError):
        return None


def pick_probe(dirs, log_lines):
    """The probe file of the first folder that has one; _prev when the main span holds none of the toggles."""
    recs = parse_logs(log_lines)
    for d in dirs:
        main = os.path.join(d, MM.PROBE_NAME)
        prev = main[:-len(".jsonl")] + "_prev.jsonl"
        if not os.path.isfile(main) and not os.path.isfile(prev):
            continue
        for p in (main, prev):
            sp = _span(p) if os.path.isfile(p) else None
            if sp is None:
                continue
            ts = [MP.mark_times([r["hms"]], sp[0])[0] for r in recs if r["kind"] == "toggle"]
            if not recs or any(sp[0] - 5 <= t <= sp[1] + 5 for t in ts):
                return p
        return main if os.path.isfile(main) else prev
    return None


def truth_files(dirs):
    for d in dirs:
        fs = [os.path.join(d, n) for n in (MM.TRUTH_NAME, MM.TRUTH_NAME[:-len(".jsonl")] + "_prev.jsonl")]
        fs = [f for f in fs if os.path.isfile(f)]
        if fs:
            return fs
    return []


def main(argv=None):
    ap = argparse.ArgumentParser(description="FORM1 formation probe: owner steps, switch and analysis")
    ap.add_argument("cmd", nargs="?", default="steps", help="steps | on | off | <session folder>")
    ap.add_argument("--probe", help="probe file (default: session folder, else <game>\\%s)" % MM.PROBE_NAME)
    ap.add_argument("--truth", action="append", default=[], help="truth file (repeatable)")
    ap.add_argument("--mark", "--event", action="append", default=[], help="owner clock time HH:MM:SS of a toggle")
    ap.add_argument("--top", type=int, default=10)
    args = ap.parse_args(argv)
    if args.cmd == "steps":
        print(STEPS_DE)
        return 0
    if args.cmd in ("on", "off"):
        p = MP.set_probe(args.cmd == "on")
        print("Probe %s in %s. %s" % (args.cmd, p, "Start TWAI now (2 Start TWAI.bat)." if args.cmd == "on"
                                      else "TWAI runs as before."))
        return 0
    if not os.path.isdir(args.cmd):
        print("No session folder: %s\n\n%s" % (args.cmd, STEPS_DE))
        return 1
    log_lines = []
    for n in LOG_NAMES:
        log_lines += list(MP._lines(os.path.join(args.cmd, n)) or [])
    dirs = [args.cmd, twai_paths.game_dir() or ""]
    probe = args.probe or pick_probe(dirs, log_lines)
    if not probe or not os.path.isfile(probe):
        print("No probe file (%s). Was \"mor1_probe\" on during the battle?" % (probe or MM.PROBE_NAME))
        return 1
    truths = args.truth or truth_files([os.path.dirname(probe)] + dirs)
    print("probe %s, truth %s" % (probe, ", ".join(truths) or "-"))
    tl = []
    for f in truths:
        tl += list(MP._lines(f) or [])
    print(report(analyze(MP._lines(probe), tl, log_lines, args.mark, args.top)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
