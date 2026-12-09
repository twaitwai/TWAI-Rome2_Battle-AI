"""test_twai_flip_fix.py - VIL5 fix / ELP1 fix / PA1 fix / ZR1 fix 09.12. (village sim Beneventum, owner: units must not
go back and forth). Each order flip-flop of the sim run "new" in a small scene:
  P1 VIL5: the VIL4d queue asked twai_vil5.way() every tick and got a direct way and a 300 m way round in turn
     (start node of a unit on the border of a street and an area); now a kept way between re-checks, hysteresis.
  P1 PA1: a moving own blocker in the corridor one tick, out the next (side point 100 m away and back), and a side
     free for one tick only (a hold left for one tick, the side changed every tick).
  P2 ELP1: the followed line 1 unit changed, the elephant halted and walked every 6 s behind a walking line unit.
  P3 ZR1: dry javelins on a VIL4b shoot order walked in, B5 evaded, shoot again.
Start: python twai_dev\\tests\\test_twai_flip_fix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import subprocess
import sys

import twai_cmdelpre as ELP
import twai_patharound as PA
import twai_vil5 as V5
import twai_z15row as ZR

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Tac:
    def __init__(self):
        self.lines, self.notes, self.roles, self.anchor = [], {}, {}, (0.0, 0.0)

    def log(self, m):
        self.lines.append(m)

    def alive(self, u):
        return u.get("men", 0) > 0

    def axes(self):
        return (0.0, 1.0), (1.0, 0.0)   # forward +z, lateral +x


# ---------------------------------------------------------------- P1 VIL5: kept way between re-checks
def fake_way1(tac, st, u, dst, route=None, back=False, **kw):
    """Two shortest ways in turn by tick (the border flip), route mode: the kept rest as it is."""
    p = (u["x"], u["z"])
    if route is not None:
        pts = [p] + [tuple(q) for q in route]
        L = sum(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 for a, b in zip(pts, pts[1:]))
        return {"how": "direct", "pts": pts, "L": L, "t": L / 3.0, "blk": [], "why": ""}
    if tac.__dict__.get("fast"):
        return {"how": "direct", "pts": [p, (20.0, -150.0), tuple(dst)], "L": 100.0, "t": 30.0, "blk": [], "why": ""}
    if st["tick"] % 2:
        return {"how": "direct", "pts": [p, (14.5, -29.8), (-20.0, -24.0), (-2.6, -120.0), tuple(dst)], "L": 345.0,
                "t": 115.0, "blk": [], "why": ""}
    return {"how": "direct", "pts": [p, (13.6, -183.7), tuple(dst)], "L": 276.0, "t": 92.0, "blk": [], "why": ""}


def walk(on, ticks, x0=28.0, z0=-99.0, dst=(70.0, -190.0), fast_at=None):
    V5.VIL5_STICK_ON = on
    tac, first = Tac(), []
    u = {"id": "A1.6", "x": x0, "z": z0}
    for t in ticks:
        if fast_at is not None and t >= fast_at:
            tac.fast = True
        w = V5.way(tac, {"tick": t}, u, dst, who="VIL4d queue")
        first.append(tuple(round(c) for c in w["pts"][1]))
        u["z"] -= 0.5
    return first


orig = V5._way1
V5._way1 = fake_way1
try:
    old = walk(False, range(321, 339))
    new = walk(True, range(321, 339))
    check("P1 VIL5 off: the first knot flips every tick (the sim bug, A1.6 t=321..338)", len(set(old)) == 2, old)
    check("P1 VIL5 fix: the way of the first call is kept for the whole window (re-check every %d s, hysteresis)"
          % V5.VIL5_RECHECK_S, len(set(new)) == 1, new)
    sw = walk(True, range(100, 120), fast_at=110)
    check("P1 VIL5 fix: a clearly faster new way (30 s against 115 s) replaces the kept one at the next re-check",
          sw[0] != sw[-1] and sw[-1] == (20, -150), sw)
    V5.VIL5_STICK_ON = True
    rest = V5._rest({"x": 0.0, "z": -95.0}, [(28.0, -99.0), (-2.6, -120.0), (0.0, -182.0), (73.0, -200.0)], (60.0, -190.0))
    check("P1 VIL5 fix: a knot within RT_KNOT_MIN_M is left out of the kept rest, the new end comes last",
          rest[1] == (0.0, -182.0) and rest[-1] == (60.0, -190.0), rest)
finally:
    V5._way1 = orig
    V5.VIL5_STICK_ON = True


# ---------------------------------------------------------------- P1 PA1: one-tick block gone, one-tick side free
mem = {"u": {}}
s = {"pt": (105.0, -147.0), "hold": None, "gone": None, "t0": 315, "side": 1.0}
k1 = PA._debounce(mem, "A1.6", s, False, (18.0, -105.0), (0.0, -182.0), 323)
k2 = PA._debounce(mem, "A1.6", dict(s, gone=323), False, (18.0, -105.0), (0.0, -182.0), 324)
k3 = PA._debounce(mem, "A1.6", dict(s, t0=322), False, (18.0, -105.0), (0.0, -182.0), 323)
check("P1 PA1 fix: a detour that ran 8 s keeps its side point one tick when the block is gone one tick, ends the "
      "second (a detour of one tick ends at once)", k1 == (105.0, -147.0) and k2 is None and k3 is None, (k1, k2, k3))
sides = {1.0: ((89.0, -74.0), 195.0, {"A1.6"}, True), -1.0: ((-44.0, -50.0), 307.0, {"A1.10"}, True)}
was, keep = {-1.0}, -1.0
ps = {sg: v if (not v[3] or sg in was or sg == keep) else v[:3] + (False,) + tuple(v[4:]) for sg, v in sides.items()}
check("P1 PA1 fix: a side free this tick only (not the tick before) does not take the walk off its kept side "
      "(A1.9 t=284..291: the side changed every tick)", PA._pick(ps, keep, False) == -1.0 and PA._pick(sides, keep, False)
      == 1.0, (PA._pick(ps, keep, False), PA._pick(sides, keep, False)))


# ---------------------------------------------------------------- P2 ELP1: sticky pick, no halt behind a walking unit
def l1(uid, x, z, moving=False):
    return {"id": uid, "x": x, "z": z, "men": 150, "moving": moving, "type": "Gre_Hoplites_Epirus"}


tac = Tac()
ele = {"id": "A1.9", "x": 0.0, "z": 0.0, "men": 27}
by = {"A1.9": ele, "A1.2": l1("A1.2", 20.0, 40.0), "A1.3": l1("A1.3", -22.0, 40.0)}
board = {"formations": {"elephants": {"units": {"A1.9": {"sector": "centre"}}},
                        "line1": {"units": {"A1.2": {"sector": "centre"}, "A1.3": {"sector": "centre"}}}}}
picks = []
for k in range(6):   # the two line units are about as near, the elephant swings a little from side to side
    ele["x"] = 2.0 if k % 2 else -2.0
    ELP.ELP1_STICKY_ON = False
    a0 = ELP._behind(tac, {}, board, "A1.9", by)[1]
    ELP.ELP1_STICKY_ON = True
    picks.append((a0, ELP._behind(tac, {}, board, "A1.9", by, prev="A1.3")[1]))
check("P2 ELP1 fix: the followed line 1 unit is kept while the other is not clearly nearer (off: it changes)",
      len({p[0] for p in picks}) == 2 and {p[1] for p in picks} == {"A1.3"}, picks)
by["A1.2"]["x"], by["A1.2"]["z"] = 2.0, 20.0
check("P2 ELP1 fix: a clearly nearer line 1 unit (under %.1f x the distance) is followed" % ELP.ELP1_KEEP_K,
      ELP._behind(tac, {}, board, "A1.9", by, prev="A1.3")[1] == "A1.2")


def follow(on, moving):
    ELP.ELP1_STICKY_ON = on
    t = Tac()
    t.roles = {"A1.3": "line1"}
    t.own = lambda st: [a]
    t.db = type("DB", (), {"role_of": staticmethod(lambda e: "melee_inf")})()
    a = l1("A1.3", 0.0, 100.0, moving)
    st = {"by_id": {"A1.3": a}}
    m = {"mode": {}, "run": {}}
    out = []
    for z in (40.0, 50.0, 55.0, 60.0, 66.0, 72.0):   # the elephant walks up, the follow point is at z 70
        u = {"id": "A1.9", "x": 0.0, "z": z, "men": 27}
        out.append(ELP._group(t, st, m, u, {"behind": "A1.3"}, [])["task"])
    return out


off_w, on_w, on_s = follow(False, True), follow(True, True), follow(True, False)
check("P2 ELP1 fix: behind a WALKING line unit the elephant keeps walking (off: halt within 25 m of the point)",
      "halt" in off_w and set(on_w) == {"move"}, (off_w, on_w))
check("P2 ELP1 fix: behind a STANDING line unit it halts within 25 m as before", on_s[-1] == "halt" and on_s[0] == "move",
      on_s)
ELP.ELP1_STICKY_ON = True


# ---------------------------------------------------------------- P3 ZR1: a dry javelin unit holds on a shoot order
class Ex:
    def __init__(self, retreat=False):
        self.mem, self.status = {"A1.10": {"retreat": retreat}}, {}


jav = {"id": "A1.10", "kind": "ranged", "x": 40.0, "z": -147.0, "ammo": 0}
foe = {"id": "E1.2", "x": 0.0, "z": -210.0}   # 75 m
g = {"task": "attack", "target": "E1.2", "keep_range_m": 68.0}
h = ZR.dry_hold(Ex(), jav, g, foe, 68.0)
w = ZR.dry_hold(Ex(), dict(jav, ammo=4), g, foe, 68.0)
c = ZR.dry_hold(Ex(), jav, g, dict(foe, z=-190.0), 68.0)
r = ZR.dry_hold(Ex(retreat=True), jav, g, foe, 68.0)
ZR.ZR1_DRY_ON = False
o = ZR.dry_hold(Ex(), jav, g, foe, 68.0)
ZR.ZR1_DRY_ON = True
check("P3 ZR1 fix: dry javelins on a shoot order hold (no walk in); with ammunition, an enemy within keep range, a "
      "running evade or the switch off: the executor as before", h == ("halt",) and w is None and c is None and r is None
      and o is None, (h, w, c, r, o))


# ---------------------------------------------------------------- full step: the sim window of the owner bug
SESSION = os.path.join(ROOT, "twai_dev", "sessions", "20261209_103058")
if not os.path.isdir(SESSION):
    check("full step (village sim Beneventum): skipped, no session data on this PC", True)
else:
    code = r"""
import sys, os, json, math
sys.path.insert(0, r'%s'); sys.path.insert(0, r'%s')
import _twaipath
import twai_vilsim_bene as B
raw = os.path.join(r'%s', '_flip_fix_raw.json')
B.run_one('new', 304, raw)
d = json.load(open(raw)); os.remove(raw)
O = d['rec']['ord']
def flips(u, a, b):   # the sim tool's measure: back to the move point of two changes before within 30 s
    seqs, last = [], None
    for t in range(a, b):
        o = O.get(str(t), {}).get(u)
        if o is None:
            continue
        cur = ('move', (o[1], o[2])) if o[0] == 'move' and isinstance(o[1], (int, float)) else (o[0], o[1])
        if last is None or cur[0] != last[0] or (cur[0] == 'move' and math.dist(cur[1], last[1]) > 20) or (
                cur[0] == 'attack' and cur[1] != last[1]):
            seqs.append((t, cur))
        last = cur
    mv = [(t, c) for t, c in seqs if c[0] == 'move']
    return sum(1 for x, y, z in zip(mv, mv[1:], mv[2:]) if z[0] - x[0] <= 30 and math.dist(x[1][1], z[1][1]) <= 20
               and math.dist(x[1][1], y[1][1]) > 20)
print(flips('A1.6', 170, 210), flips('A1.6', 310, 345), flips('A1.9', 170, 210), flips('A1.10', 320, 350))
""" % (os.path.join(ROOT, "twai_dev", "tools"), HERE, HERE)
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         env=dict(os.environ, PYTHONHASHSEED="0"))
    try:
        n = [int(x) for x in res.stdout.strip().splitlines()[-1].split()]
    except Exception:  # noqa: BLE001
        n = None
    check("full step (village sim Beneventum, 350 s): flips (A-B-A in 30 s) of A1.6 t=170..210 and 310..345, A1.9 "
          "t=170..210, A1.10 t=320..350 at most 1 each (switches off: 6, 6, 2, 2)", n is not None and max(n) <= 1,
          (n, res.stderr[-400:]))

print("RESULT flip_fix: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
