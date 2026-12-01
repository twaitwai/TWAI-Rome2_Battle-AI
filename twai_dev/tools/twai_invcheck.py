"""twai_invcheck.py - IV1: the invariant checker of Plan_IV.md (I1 to I11, plus I12 of packages GW1 and GW2).

A tool, not runtime code. Pure functions over a timeline: no game, no Claude, no file access.

Timeline = ticks in time order. Build it with Timeline.tick(t, units=..., enemies=..., **tick_keys):
  units    {uid: dict} own units. Keys the checks read (all optional):
           pos (x, z), kind (foot, pike, spear, missile, cav, general, ...), men, melee, routing, general,
           owner (module behind the final group; exempt=True for enforced exit, emergency, the plan's "then" step),
           withdrawn (unit is in a withdraw), withdraw_order (a withdraw order was written this tick), gone,
           away (an order moves the unit away from its melee), relieved, faster, charge (enemy id it charges),
           pursue (enemy id it pursues), target + target_side + since + losing (enemy id and side it fights),
           ahead_m (metres ahead of the main army), skirmisher_cav, attacking, leaves (general leaves the field),
           last_resort (GW2 WARNING: no way to save the general, he leaves as the last resort, karte general.9)
  enemies  {eid: dict} pos, kind, pike, spear, facing (bearing deg, 0 = +z, 90 = +x), free, routing
  tick keys  arb_events (list of {"kind": "owners"|"pingpong", "unit", "text"}: ARB0 lines, counted as they are),
           army_speed (m/s), claude (bool), power_ratio, posture (attack|defend), role (defender|attacker),
           verdict (critical|even|ahead|won|lost), lost (bool)
A check says "no data" when the timeline never carries the keys it needs (Timeline.declare(key) adds a key the
builder knows is covered, for example a log that is empty because nothing happened). No data is never a pass.
Pending invariants (I9 to I11) are reported but do not count as failed.
I12 (GW2): a leave within WINDOW_S after a last_resort mark of the same unit is no violation; the marks are counted
apart as "general lost to the AI (last resort)" (Result.last, shown in row).
"""
import math

WINDOW_S = 10            # I1: owners window
MAX_OWNERS = 3           # I1: 3 or more owners in the window is a violation
PING_N, PING_S = 4, 20   # I1: ping-pong, 4 switches in 20 s
RISK_PIKE_DEG = 90       # I4
RISK_SPEAR_DEG = 70      # I4
MISSILE_GAP_M = 70       # I5
CAV_RANGE_M = 400        # I5
AHEAD_S = 10             # I9: seconds of march
FOOT_MELEE = ("foot", "pike", "spear")

# id: (short rule, pending, needs: alternatives, each a tuple of keys that must all be present)
INVARIANTS = {
    "I1": ("3+ owners in 10 s, or ping-pong of two owners", False, [("owner",), ("arb_events",)]),
    "I2": ("a withdraw is not cancelled or repeated when free", False, [("withdrawn",)]),
    "I3": ("foot in melee gets no order away", False, [("melee", "away")]),
    "I4": ("no cavalry charge into a pike or spear front", False, [("charge", "enemies")]),
    "I5": ("missile foot stays near own foot while enemy cavalry is free", False, [("pos", "kind", "enemies")]),
    "I6": ("one pursuer per routing enemy", False, [("pursue", "enemies")]),
    "I7": ("one own unit per enemy side, second only while the first loses", False, [("target", "target_side")]),
    "I8": ("the general never charges free pikes", False, [("charge", "enemies")]),
    "I9": ("no unit more than 10 s of march ahead of the army", True, [("ahead_m", "army_speed")]),
    "I10": ("without Claude: attack over ratio 1, defend under 1", True, [("power_ratio", "posture")]),
    "I11": ("a battle defender does not attack while posture is defend", True, [("role", "posture", "attacking")]),
    "I12": ("the general gets no withdraw while the battle is not lost", False, [("verdict", "leaves")]),
}


class Timeline:
    def __init__(self):
        self.ticks = []
        self.declared = set()

    def tick(self, t, units=None, enemies=None, **kw):
        d = {"t": float(t), "units": units or {}, "enemies": enemies or {}}
        d.update(kw)
        self.ticks.append(d)
        return d

    def declare(self, *keys):
        self.declared.update(keys)

    def provided(self):
        have = set(self.declared)
        for tk in self.ticks:
            for k, v in tk.items():
                if k in ("t", "units", "enemies"):
                    if k == "enemies" and v:
                        have.add("enemies")
                    elif k == "units":
                        for u in v.values():
                            have.update(a for a, b in u.items() if b is not None)
                elif v is not None:
                    have.add(k)
        return have

    def step(self):
        ts = sorted({tk["t"] for tk in self.ticks})
        gaps = [b - a for a, b in zip(ts, ts[1:]) if b > a]
        return min(gaps) if gaps else 1.0


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _bearing(frm, to):
    return math.degrees(math.atan2(to[0] - frm[0], to[1] - frm[1]))


def _angle_between(a, b):
    d = abs(a - b) % 360.0
    return 360.0 - d if d > 180.0 else d


def _fmt_t(t):
    return "t=%d" % t if float(t).is_integer() else "t=%.1f" % t


class Result:
    def __init__(self, inv, status, hits, pending):
        self.inv, self.status, self.pending = inv, status, pending
        self.hits = hits            # list of (t, units, text)
        self.count = len(hits)
        self.rule = INVARIANTS[inv][0]
        self.last = []              # I12 (GW2): last resort leaves, counted apart, never a violation

    def examples(self, n=3):
        return ["%s %s: %s" % (", ".join(u) if u else "-", _fmt_t(t), text) for t, u, text in self.hits[:n]]


def _episodes(raw, gap):
    """raw = [(key, t, units, text)] in time order. Consecutive hits of one key (gap <= `gap`) are one episode:
    only its first hit counts."""
    last, out = {}, []
    for key, t, units, text in raw:
        prev = last.get(key)
        last[key] = t
        if prev is not None and t - prev <= gap:
            continue
        out.append((t, units, text))
    return out


def _ids(d):
    return sorted(d)


def check_i1(tl):
    raw, direct, hist = [], [], {}
    for tk in tl.ticks:
        for ev in tk.get("arb_events") or []:
            direct.append((tk["t"], [ev.get("unit")] if ev.get("unit") else [], "ARB0 %s: %s" % (
                ev.get("kind", "?"), ev.get("text", ""))))
        for uid, u in tk["units"].items():
            own = u.get("owner")
            if own is None or u.get("exempt"):
                continue
            h = hist.setdefault(uid, [])
            h.append((tk["t"], own))
            recent = [o for t, o in h if tk["t"] - t <= WINDOW_S]
            if len(set(recent)) >= MAX_OWNERS:
                raw.append(((uid, "owners"), tk["t"], [uid], "%d owners in %d s: %s" % (
                    len(set(recent)), WINDOW_S, ", ".join(sorted(set(recent))))))
            ch = [(t, o) for i, (t, o) in enumerate(h) if i == 0 or h[i - 1][1] != o]
            win = [(t, o) for t, o in ch if tk["t"] - t <= PING_S]
            idx = ch.index(win[0]) if win else 0
            seq = ([ch[idx - 1][1]] if idx > 0 else []) + [o for t, o in win]
            if len(win) >= PING_N and len(set(seq)) == 2:
                a, b = sorted(set(seq))
                raw.append(((uid, "pingpong"), tk["t"], [uid], "ping-pong %s <-> %s, %d switches in %d s" % (
                    a, b, len(win), PING_S)))
    hits = _episodes(raw, 2 * tl.step()) + direct
    hits.sort(key=lambda h: h[0])
    return hits


def check_i2(tl):
    hits, prev = [], {}
    for tk in tl.ticks:
        for uid, u in tk["units"].items():
            p = prev.get(uid)
            if p is not None and p.get("withdrawn") and u.get("withdrawn") is False and not (
                    u.get("gone") or u.get("routing")):
                hits.append((tk["t"], [uid], "withdraw cancelled, the unit still stands"))
            if u.get("withdraw_order") and p is not None and p.get("withdrawn") and not u.get("melee"):
                hits.append((tk["t"], [uid], "withdraw repeated although the unit is free"))
            if u.get("withdrawn") is not None:
                prev[uid] = u
        for uid in list(prev):
            if uid not in tk["units"]:
                prev.pop(uid)
    return hits


def check_i3(tl):
    raw = []
    for tk in tl.ticks:
        for uid, u in tk["units"].items():
            if (u.get("kind") in FOOT_MELEE or u.get("kind") is None) and u.get("melee") and u.get("away") and not (
                    u.get("relieved") or u.get("faster") or u.get("exempt")):
                raw.append((uid, tk["t"], [uid], "melee foot gets an order away (not relieved, not much faster)"))
    return _episodes(raw, 2 * tl.step())


def _charge_hits(tl, general):
    raw = []
    for tk in tl.ticks:
        for uid, u in tk["units"].items():
            eid = u.get("charge")
            e = tk["enemies"].get(eid) if eid else None
            if not e:
                continue
            is_gen = bool(u.get("general")) or u.get("kind") == "general"
            if general:
                if is_gen and e.get("pike") and e.get("free", True):
                    raw.append((uid, tk["t"], [uid, eid], "the general charges free pikes %s" % eid))
                continue
            if u.get("kind") != "cav" or e.get("facing") is None or not u.get("pos") or not e.get("pos"):
                continue
            ang = _angle_between(e["facing"], _bearing(e["pos"], u["pos"]))
            limit = RISK_PIKE_DEG if e.get("pike") else RISK_SPEAR_DEG if e.get("spear") else None
            if limit is not None and ang <= limit:
                raw.append((uid, tk["t"], [uid, eid], "cavalry charges %s %s front at %d deg (limit %d)" % (
                    eid, "pike" if e.get("pike") else "spear", ang, limit)))
    return _episodes(raw, 2 * tl.step())


def check_i4(tl):
    return _charge_hits(tl, False)


def check_i8(tl):
    return _charge_hits(tl, True)


def check_i5(tl):
    raw = []
    for tk in tl.ticks:
        foot = [u["pos"] for u in tk["units"].values() if u.get("kind") in FOOT_MELEE and u.get("pos") and
                not u.get("routing") and u.get("men", 1) > 0]
        cav = [(eid, e["pos"]) for eid, e in tk["enemies"].items() if e.get("kind") == "cav" and e.get("pos") and
               e.get("free", True) and not e.get("routing")]
        if not foot or not cav:
            continue
        for uid, u in tk["units"].items():
            if u.get("kind") != "missile" or not u.get("pos") or u.get("routing") or u.get("exempt"):
                continue
            gap = min(_dist(u["pos"], f) for f in foot)
            near = [eid for eid, p in cav if _dist(u["pos"], p) <= CAV_RANGE_M]
            if gap > MISSILE_GAP_M and near:
                raw.append((uid, tk["t"], [uid, near[0]], "missile foot %.0f m from own foot, free cavalry %s near" % (
                    gap, near[0])))
    return _episodes(raw, 2 * tl.step())


def check_i6(tl):
    raw = []
    for tk in tl.ticks:
        by = {}
        for uid, u in tk["units"].items():
            eid = u.get("pursue")
            if eid and tk["enemies"].get(eid, {}).get("routing"):
                by.setdefault(eid, []).append(uid)
        for eid, ids in by.items():
            if len(ids) > 1:
                raw.append((eid, tk["t"], sorted(ids) + [eid], "%d pursuers of routing %s" % (len(ids), eid)))
    return _episodes(raw, 2 * tl.step())


def check_i7(tl):
    raw = []
    for tk in tl.ticks:
        by = {}
        for uid, u in tk["units"].items():
            if u.get("target") and u.get("target_side"):
                by.setdefault((u["target"], u["target_side"]), []).append(uid)
        for (eid, side), ids in by.items():
            if len(ids) > 1 and not any(tk["units"][i].get("losing") for i in ids):
                raw.append(((eid, side), tk["t"], sorted(ids), "%d own units on %s side %s, none is losing" % (
                    len(ids), eid, side)))
    return _episodes(raw, 2 * tl.step())


def check_i9(tl):
    raw = []
    for tk in tl.ticks:
        sp = tk.get("army_speed")
        if sp is None:
            continue
        for uid, u in tk["units"].items():
            a = u.get("ahead_m")
            if a is not None and a > sp * AHEAD_S and not u.get("skirmisher_cav"):
                raw.append((uid, tk["t"], [uid], "%.0f m ahead of the army (limit %.0f m)" % (a, sp * AHEAD_S)))
    return _episodes(raw, 2 * tl.step())


def check_i10(tl):
    raw = []
    for tk in tl.ticks:
        r, post = tk.get("power_ratio"), tk.get("posture")
        if r is None or post is None or tk.get("claude"):
            continue
        if (post == "attack" and r < 1) or (post == "defend" and r > 1):
            raw.append(("p", tk["t"], [], "posture %s at power ratio %.2f" % (post, r)))
    return _episodes(raw, 2 * tl.step())


def check_i11(tl):
    raw = []
    for tk in tl.ticks:
        if tk.get("role") == "defender" and tk.get("posture") == "defend":
            for uid, u in tk["units"].items():
                if u.get("attacking"):
                    raw.append((uid, tk["t"], [uid], "defender attacks while posture is defend"))
    return _episodes(raw, 2 * tl.step())


def check_i12(tl):
    hits, last = [], {}
    for tk in tl.ticks:
        for uid, u in tk["units"].items():
            if u.get("last_resort"):
                last[uid] = tk["t"]     # GW2: the last resort leave is allowed (general.9), counted by i12_last
        lvl = str(tk.get("verdict") or "").lower()
        if lvl == "lost" or tk.get("lost") or not lvl:
            continue
        for uid, u in tk["units"].items():
            if uid in last and 0 <= tk["t"] - last[uid] <= WINDOW_S:
                continue
            if u.get("leaves") and (u.get("general") or u.get("kind") == "general"):
                hits.append((tk["t"], [uid], "general leaves the field, battle %s (not lost)" % lvl))
    return hits


def i12_last(tl):
    """GW2: [(t, [uid], text)] for every last_resort mark (one per GW2 WARNING line)."""
    return [(tk["t"], [uid], "general lost to the AI (last resort, GW2 WARNING)")
            for tk in tl.ticks for uid, u in tk["units"].items() if u.get("last_resort")]


CHECKS = {"I1": check_i1, "I2": check_i2, "I3": check_i3, "I4": check_i4, "I5": check_i5, "I6": check_i6,
          "I7": check_i7, "I8": check_i8, "I9": check_i9, "I10": check_i10, "I11": check_i11, "I12": check_i12}


def run(tl):
    """-> {inv: Result}. status is "ok", "violations" or "no data"."""
    have = tl.provided()
    out = {}
    for inv, (rule, pending, needs) in INVARIANTS.items():
        if not any(all(k in have for k in alt) for alt in needs):
            out[inv] = Result(inv, "no data", [], pending)
            continue
        hits = CHECKS[inv](tl)
        out[inv] = Result(inv, "violations" if hits else "ok", hits, pending)
        if inv == "I12":
            out[inv].last = i12_last(tl)
    return out


def failed(results):
    """Active invariants with violations (pending ones do not count)."""
    return [r.inv for r in results.values() if r.status == "violations" and not r.pending]


def row(r):
    tag = " (pending)" if r.pending else ""
    if r.status == "no data":
        return "%-4s no data%s  %s" % (r.inv, tag, r.rule)
    extra = "; %d general lost to the AI (last resort)" % len(r.last) if r.inv == "I12" else ""
    return "%-4s %d violation%s%s  %s%s" % (r.inv, r.count, "" if r.count == 1 else "s", tag, r.rule, extra)
