"""test_twai_t1fit.py - TR1-T1: the battle frame fit on the campaign LF height map (twai_dev/tools/twai_t1fit.py).
Synthetic terrain with a known frame (normal and mirrored), the log parsers on synthetic session files, the verdict
rules, and the real Cosentia field battle extracted to testdata/t1fit_b1.json (unit heights + raw LF crop, no game
files needed). One optional check reads the game LF map (skipped without the game). Start: python test_twai_t1fit.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os
import shutil
import tempfile

import numpy as np

import twai_t1fit as T

HERE = os.path.dirname(os.path.abspath(__file__))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def quiet(*a, **k):
    pass


# ---------------------------------------------------------------- 1. frame model and bilinear window
u, v = T.to_uv(np.array([64.0, 0.0]), np.array([0.0, 64.0]), 100.0, 200.0, 0.0, 64.0, False)
u1, v1 = T.to_uv(np.array([64.0]), np.array([0.0]), 0.0, 0.0, 90.0, 64.0, False)
u2, v2 = T.to_uv(np.array([0.0]), np.array([64.0]), 0.0, 0.0, 0.0, 64.0, True)
check("1a frame: +x east, +z north (rows grow southwards), rot 90 turns +x north, mirror turns +z south",
      np.allclose(u, [101, 100]) and np.allclose(v, [200, 199]) and np.allclose([u1[0], v1[0]], [0, -1]) and
      np.allclose([u2[0], v2[0]], [0, 1]), (u, v, u1, v1, u2, v2))
W = T.Window(np.array([[0.0, 10.0], [20.0, 30.0]]), 5, 7, 1.0)
val = W.at(np.array([5.0, 5.5, 9.0]), np.array([7.0, 7.5, 7.0]))
check("1b window: exact at a sample, mean in the middle, NaN outside", val[0] == 0 and abs(val[1] - 15) < 1e-9 and
      math.isnan(val[2]), val)
q = np.arange(12, dtype=float).reshape(3, 4) * 1000
check("1c window code round trip", np.array_equal(T.decode_window(T.encode_window(q), 4, 3), q))

# ---------------------------------------------------------------- 2. synthetic terrain, known frame
uu, vv = np.meshgrid(np.arange(1900, 2100, dtype=float), np.arange(1400, 1600, dtype=float))
Q = 8000 + 900 * np.sin(uu / 7.0) * np.cos(vv / 11.0) + 40 * (uu - 2000) + 25 * (vv - 1500)
SYN = T.Window(Q, 1900, 1400, 3000.0 / 65535)


def synthetic(frame, b, n=500, seed=3):
    rs = np.random.RandomState(seed)
    x, z = rs.uniform(-900, 900, n), rs.uniform(-900, 900, n)
    pu, pv = T.to_uv(x, z, frame["u0"], frame["v0"], frame["rot"], frame["s"], frame["mirror"])
    h = SYN.a * SYN.at(pu, pv) + b + rs.normal(0, 0.2, n)
    return [(x[i], z[i], h[i], 0 if x[i] < 0 else 1) for i in range(n)]


TRUE = {"u0": 2000.4, "v0": 1500.7, "rot": 6.0, "s": 62.0, "mirror": False}
res = T.analyse(synthetic(TRUE, -21.0), SYN, (2002.0, 1499.0), 20.0, radius=8, log=quiet)
bst = res["best"]
check("2a synthetic: centre found within 0.3 samples", math.hypot(bst["u0"] - 2000.4, bst["v0"] - 1500.7) < 0.3, bst)
check("2b synthetic: rotation within 1 deg, mirror off", abs(bst["rot"] - 6.0) < 1.0 and not bst["mirror"], bst)
check("2c synthetic: metres per sample within 1, offset within 1 m",
      abs(bst["s"] - 62.0) < 1.0 and abs(bst["b"] + 21.0) < 1.0, bst)
check("2d synthetic: rms under 0.5 m, unique, accepted", bst["rms"] < 0.5 and res["accepted"],
      (bst["rms"], res["reasons"]))
MIR = {"u0": 1998.2, "v0": 1502.3, "rot": 183.0, "s": 60.0, "mirror": True}
res_m = T.analyse(synthetic(MIR, -18.0, seed=5), SYN, (2000.0, 1500.0), 20.0, radius=8, log=quiet)
bm = res_m["best"]
check("2e synthetic mirrored: mirror and rotation found",
      bm["mirror"] and abs(((bm["rot"] - 183.0) + 180) % 360 - 180) < 1.0 and bm["rms"] < 0.5, bm)

# ---------------------------------------------------------------- 3. session files (synthetic)
tmp = tempfile.mkdtemp(prefix="t1fit_")
try:
    def session(name, a11, heights=True, pb=True, n=40):
        d = os.path.join(tmp, name)
        os.makedirs(d)
        if heights:
            with open(os.path.join(d, "twai_heights_log.txt"), "w") as f:
                f.write("# TR1 height log (owner test T1): tick id x z alt, all units, both sides\n")
                f.write("10 A1.1 120.0 41.0 2.20\n12 A1.1 121.0 41.0 2.20\n")          # a siege before
                f.write("# TR1 height log (owner test T1): tick id x z alt, all units, both sides\n")
                for t in range(n):
                    f.write("%d A1.1 %.1f %.1f %.2f\n" % (20 + t, a11[0] + 20 * t, a11[1], a11[2] + 0.5 * t))
                    f.write("%d E1.1 %.1f %.1f %.2f\n" % (20 + t, -a11[0], 300.0, 400.0))
        with open(os.path.join(d, "twai_trace_log.txt"), "w") as f:
            f.write("01:00:00 t=5 A1.1 general (%d,%d) h=%.1f w=22 men=75 | task: x\n" % (a11[0], a11[1], a11[2]))
            f.write("01:00:05 t=10 A1.1 general (%d,%d) h=%.1f w=22 men=75 | task: x\n" % (a11[0] + 50, a11[1], a11[2] + 1))
        if pb:
            with open(os.path.join(d, "twai_prebattle.txt"), "w") as f:
                f.write("pb.battle_type=land_normal\nattacker.region=emp_test\n"
                        "attacker.display_position_x=233.29705810547\nattacker.display_position_y=261.28344726563\n"
                        "defender.display_position_x=233.29705810547\ndefender.display_position_y=262.82720947266\n")
        return d

    s1 = session("20990101_000001", (7.0, -260.0, 382.2))
    session("20990101_000002", (7.0, -260.0, 382.2), heights=False, pb=False)
    session("20990101_000003", (45.0, 219.0, 394.3), pb=False)
    segs = T.read_heights_log(os.path.join(s1, "twai_heights_log.txt"))
    check("3a heights log: one segment per header, the last one is the field battle",
          len(segs) == 2 and len(segs[1]["rows"]) == 80 and T.signature(segs[1])[2] == 382.2, [len(s["rows"]) for s in segs])
    ts = T.read_trace_log(os.path.join(s1, "twai_trace_log.txt"))
    check("3b trace log: (x,z) h= rows of the own units", len(ts) == 1 and ts[0]["rows"][1] == (57.0, -260.0, 383.2), ts)
    pb = T.read_prebattle(os.path.join(s1, "twai_prebattle.txt"))
    pos = T.prebattle_positions(pb)
    check("3c prebattle: land battle and both display positions", pb["pb.battle_type"] == "land_normal" and
          abs(pos[1][1] - 262.82720947266) < 1e-9, pos)
    rows, sources, _ = T.gather(s1, tmp)
    check("3d gather: same start signature in another session is added, another place is not",
          len(sources) == 3 and all("000003" not in s[0] for s in sources), sources)
    check("3e gather: rows carry the source index (hold-out halves)", sorted(set(r[3] for r in rows)) == [0, 1, 2],
          sorted(set(r[3] for r in rows)))
    c = T.cells([(1.0, 1.0, 10.0, 0), (3.0, 2.0, 12.0, 1), (40.0, 1.0, 5.0, 1)])
    check("3f cells: means per 16 m cell", len(c) == 2 and any(abs(r[2] - 11.0) < 1e-9 for r in c), c)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- 4. verdict rules
good = {"rms": 4.0, "r2": 0.98, "rot": -1.0, "s": 61.0, "b": -28.0, "u0": 10.0, "v0": 10.0, "mirror": False}
ho = [{"train": dict(good, rot=-1.6), "test_rms": 1.3}, {"train": dict(good, rot=0.6), "test_rms": 5.4}]
ok, why = T.verdict(good, dict(good, rms=17.0, mirror=True), ho, {"b0": -20.0, "mid": (11.0, 12.0)})
check("4a verdict: hold-out halves 2.2 deg apart are not accepted", not ok and len(why) == 1 and "rotation" in why[0], why)
ok, why = T.verdict(dict(good, b=280.0), None, [dict(h, train=dict(good)) for h in ho], {"b0": -20.0, "mid": (11.0, 12.0)})
ok2, why2 = T.verdict(good, dict(good, rms=4.5, rot=60.0), [dict(h, train=dict(good)) for h in ho],
                      {"b0": -20.0, "mid": (11.0, 12.0)})
check("4b verdict: an implausible height offset or a second solution almost as good is not accepted",
      not ok and "implausible" in why[0] and not ok2 and "unique" in why2[0], (why, why2))

# ---------------------------------------------------------------- 5. real data: Cosentia field battle (B1)
with open(os.path.join(HERE, "testdata", "t1fit_b1.json"), encoding="utf-8") as f:
    D = json.load(f)
L = D["lf"]
win = T.Window(T.decode_window(L["q"], L["w"], L["h"]), L["x0"], L["y0"], D["lf_height"] / 65535.0)
ua, va = T.display_to_lf(D["attacker_display"][0], D["attacker_display"][1], *D["lf_size"])
ud, vd = T.display_to_lf(D["defender_display"][0], D["defender_display"][1], *D["lf_size"])
check("5a display position to LF sample (defender at 2794.8, 3026.4)", abs(ud - 2794.8) < 0.1 and abs(vd - 3026.4) < 0.1,
      (ud, vd))
rows = [tuple(p) for p in D["points"]]
R = T.analyse(rows, win, ((ua + ud) / 2, (va + vd) / 2), D["vertical_offset"], radius=6, log=quiet)
B = R["best"]
check("5b B1: axes +x east, +z north, no mirror, rotation within -5..3 deg", not B["mirror"] and -5 <= B["rot"] <= 3, B)
check("5c B1: 57..64 m per LF sample (Plan_TR: 64), offset -35..-22 m (vertical_offset 20 plus tile detail)",
      57 <= B["s"] <= 64 and -35 <= B["b"] <= -22, B)
check("5d B1: rms under 6 m and R2 over 0.98 (old fit: 27 m, 0.58)", B["rms"] < 6 and B["r2"] > 0.98, B)
check("5e B1: unique (second best at least 1.3 x worse)", R["second"] is None or R["second"]["rms"] >= 1.3 * B["rms"],
      R["second"])
d_rot = abs(R["holdout"][0]["train"]["rot"] - R["holdout"][1]["train"]["rot"]) if R["holdout"] else 99
check("5f B1: hold-out halves agree on the rotation within 5 deg (accept needs 2)", d_rot < 5, R["holdout"])
check("5g B1: the centre lies 1..4 samples west and north of the display midpoint",
      -4 < B["u0"] - (ua + ud) / 2 < -1 and -4 < B["v0"] - (va + vd) / 2 < -1, (B["u0"], B["v0"]))

# registration against the logged heights of a reference battle (owner test evaluation, no LF map needed)
ref = [p for p in rows if p[3] == 1]
ang = math.radians(-30.0)
new = [((x - 150.0) * math.cos(ang) - (z + 90.0) * math.sin(ang), (x - 150.0) * math.sin(ang) + (z + 90.0) * math.cos(ang),
        h, 0) for x, z, h, s in rows if s == 0]
reg, other = T.register(new, ref)
hs = np.random.RandomState(7).permutation([p[2] for p in new])
other_place = [(p[0], p[1], hs[i], 0) for i, p in enumerate(new)]
reg_far, other_far = T.register(other_place, ref)
check("5h registration: a battle turned 30 deg and moved (150, -90) m is found, a different place is not",
      T.clear_match(reg, other) and abs(reg[0]["rot"] - 30) <= 3 and not reg[0]["mirror"] and
      math.hypot(reg[0]["tx"] - 150, reg[0]["tz"] + 90) < 40 and not T.clear_match(reg_far, other_far),
      (reg[:1], other, reg_far[:1]))

# ---------------------------------------------------------------- 6. optional: the game LF map
try:
    import twai_paths
    g = twai_paths.game_dir()
    ch = T.lf_chmf(g) if g else None
except Exception:   # noqa: BLE001  (no game on this PC)
    ch = None
if ch is None:
    print("SKIP  6a game LF map not found")
else:
    jr, jc, n = T.seam_jumps(ch, 60)
    check("6a LF seams of sections with qmin > 0: raw q is continuous, the old qmin/qmax rescale is not",
          n > 10 and jr < 100 and jc > 5 * jr, (jr, jc, n))

if fails:
    print("RESULT t1fit: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT t1fit: OK (0 errors)")
