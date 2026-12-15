"""test_twai_maprot_1515.py - VIL1 fix 15.12. (owner test 20261214_160005): rotated village maps. The game placed
barbarian_minor_port_b turned by 180 degrees (battle 1: rigid fit rest 0.0 m, keys 100 %), and the old matcher only knew the
unturned maps; battle 3 (roman_minor_port_b, count 2766) had the same ground plan as greek_minor_port_c and no way led by 30 %.
A. the matcher (twai_mapfp.match): a turned map with its angle and offset, the same-ground-plan tie by index and count.
B. the turned model (twai_village.load with a transform, twai_stadt.turn_city): gaps, plaza, houses, zones, type 19 lines,
   VIL2g heights in battle coordinates; the cached unturned model stays as it was.
C. twai_mapgate confirms a turned map from the game's buildings; VIL1b does not remember a turned map for the region.
Switch twai_mapfp.VIL1_MAPROT_ON (off = old: no turned match, no tie way, load ignores the transform).
Start: python twai_dev\\tests\\test_twai_maprot_1515.py [off]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os
import random
import sys
import tempfile

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_landing as LND  # noqa: E402
import twai_mapfp as MF  # noqa: E402
import twai_mapgate as MG  # noqa: E402
import twai_proxyfight as PF  # noqa: E402
import twai_stadt as S  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_vilheight as VH  # noqa: E402
import twai_village as V  # noqa: E402

if "off" in sys.argv[1:]:
    MF.VIL1_MAPROT_ON = False
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


KARTEN = PF.KARTEN
MODELS = [V.load(KARTEN, t, z) for t, z in V.minor_maps(KARTEN)]
BY = {MF._short(m): m for m in MODELS}
GD = tempfile.mkdtemp(prefix="twai_maprot_")
FILE = os.path.join(GD, MF.MAPFP_FILE)


def turn(p, a_deg, off):
    """A game point turned by a_deg about (0, 0) and moved by off (the battle frame of a turned tile)."""
    a = math.radians(a_deg)
    return (math.cos(a) * p[0] - math.sin(a) * p[1] + off[0], math.sin(a) * p[0] + math.cos(a) * p[1] + off[1])


def sample(pts, n_items=150, rot=0.0, off=(0.0, 0.0), extra=0, mix_from=None, seed=1):
    """Items (k, position, central_position, name) as the bridge samples them from a building list pts [(x, z, key)], the
    tile turned by rot degrees and moved by off. mix_from: from this share of the list on the item numbers are mixed
    (the game lists a part of the buildings in another order, battle 3); extra: objects the game adds (count)."""
    rnd = random.Random(seed)
    n, out = len(pts), []
    for i in range(n_items):
        j = (i * n) // n_items
        x, z, key = pts[j]
        x, z = turn((x, z), rot, off)
        k = j + 1
        if mix_from is not None and j >= mix_from * n:
            k = min(n, max(1, k + rnd.choice((-1, 1)) * rnd.randint(30, 80)))
        out.append((k, (x, z), (x + 0.6, z - 0.8), key))
    return out, n + extra


def run(items_count):
    MF.write_file(FILE, items_count[0], items_count[1])
    return MF.match(MODELS, GD, wait_s=0)


def xf_of(m):
    return getattr(m, "xf", None)


# ------------------------------------------------------------------ A. the matcher
print("--- A. matcher")
BPB = BY["barbarian_minor_port_b"]
r1 = run(sample(MF.points(BPB), rot=180.0, off=(-1.0, 0.0), extra=4))
x1 = xf_of(r1[0])
check("A1 battle 1: barbarian_minor_port_b turned by 180 deg (count 1370) is named with its angle", r1[0] is not None
      and MF._short(r1[0]) == "barbarian_minor_port_b" and x1 is not None and abs(((x1[0] + 180) % 360) - 0) < 1.0
      and "turned by 180 deg" in (r1[1] or ""), r1)
check("A2 battle 1: the offset of the turned map is (-1, 0) m", x1 is not None and abs(x1[1] + 1.0) < 0.5 and abs(x1[2]) < 0.5, x1)
GPC = BY["greek_minor_port_c"]
r2 = run(sample(MF.points(GPC), rot=90.0, off=(10.0, -20.0)))
ok2 = r2[0] is not None and MF._short(r2[0]) == "greek_minor_port_c" and xf_of(r2[0]) is not None
if ok2:   # direction: building 100 of the turned model lies where the sample put it
    p0 = MF.points(GPC)[99]
    p1 = MF.points(r2[0])[99]
    want = turn(p0[:2], 90.0, (10.0, -20.0))
    ok2 = math.hypot(p1[0] - want[0], p1[1] - want[1]) < 0.5
check("A3 greek_minor_port_c turned by +90 deg and moved (10, -20) m: the turned model puts building 100 on the live spot",
      ok2, r2)
r3 = run(sample(MF.points(BY["roman_minor_port_b"]), extra=4, mix_from=0.5))
check("A4 battle 3: roman_minor_port_b with half the list in another order (count 2766): the tie of the same ground plan "
      "(greek_minor_port_c) is decided by index and count", r3[0] is not None and MF._short(r3[0]) == "roman_minor_port_b"
      and "tie way" in (r3[1] or "") and xf_of(r3[0]) is None, r3)
r4 = run(sample(MF.points(GPC), extra=2, mix_from=0.5))
check("A5 the same disturbance on greek_minor_port_c names greek_minor_port_c (not roman_minor_port_b, no transform)",
      r4[0] is GPC and "turned" not in (r4[1] or ""), r4)
r5 = run(sample(MF.points(GPC)))
check("A6 identity: an unturned greek_minor_port_c is named by the index way, the cached model itself (no transform)",
      r5[0] is GPC and "index way" in (r5[1] or "") and "turned" not in (r5[1] or ""), r5)
r6 = run(sample(MF.points(GPC), off=(300.0, 0.0)))
check("A7 a map moved by 300 m stays no match (the game turns a tile about its centre)", r6[0] is None, r6)
it7, n7 = sample(MF.points(BPB), rot=180.0)
it7 = [(k, p, c, "x_%d" % (k % 7)) for k, p, c, _nm in it7]
r7 = run((it7, n7))
check("A8 a turned sample whose keys do not agree is no match", r7[0] is None, r7)
r8 = run(sample(MF.points(BY["roman_minor_port_b"]), mix_from=0.0, seed=4))
check("A9 the whole list in another order: no lead by index, no tie decision (no match)", r8[0] is None, r8)

# ------------------------------------------------------------------ B. the turned model
print("--- B. the turned model")
XF = (180.0, -1.0, 0.0)
plz0 = tuple(BPB.plaza)
TM = V.load(KARTEN, BPB.tile, BPB.size, XF)
check("B1 the turned model is a new model, the cached unturned one keeps its plaza", TM is not BPB and xf_of(TM) is not None
      and tuple(BPB.plaza) == plz0 and xf_of(BPB) is None, (xf_of(TM), BPB.plaza, plz0))


def near(a, b, tol=0.6):
    return math.hypot(a[0] - b[0], a[1] - b[1]) < tol


T0 = lambda p: turn(p, XF[0], XF[1:])   # noqa: E731
check("B2 plaza of the turned model = the unturned plaza turned", near(TM.plaza, T0(BPB.plaza)), (TM.plaza, T0(BPB.plaza)))
g0 = sorted(T0(g["pt"]) for g in BPB.gaps)
g1 = sorted(tuple(g["pt"]) for g in TM.gaps)
check("B3 gaps: as many, each at the turned spot, the out vector turned", len(g0) == len(g1) > 0
      and all(near(a, b, 1.0) for a, b in zip(g0, g1)) and all(
          any(near(T0((g["pt"][0] + 10 * g["out"][0], g["pt"][1] + 10 * g["out"][1])),
                   (h["pt"][0] + 10 * h["out"][0], h["pt"][1] + 10 * h["out"][1]), 1.5) for h in TM.gaps) for g in BPB.gaps),
      (g0[:3], g1[:3]))
hc = [((h[0] + h[1]) / 2.0, (h[2] + h[3]) / 2.0) for h in BPB.houses]
inside0 = [p for p in hc if BPB.in_house(*p)]
moved = [p for p in inside0 if not BPB.in_house(*T0(p))]
check("B4 in_house: every house point of the unturned map is in a house of the turned model at its turned spot",
      inside0 and all(TM.in_house(*T0(p)) for p in inside0), len(inside0))
check("B5 in_house: the turned model is not the unturned one (house points that move out of the old houses are free in the "
      "turned model's old spots)", moved and sum(1 for p in moved if not TM.in_house(*p)) >= 0.5 * len(moved)
      and all(TM.in_house(*T0(p)) for p in moved), (len(moved),))
b19_0 = LND.beach_lines(BPB)[0]
b19_1 = LND.beach_lines(TM)[0]
check("B6 type 19 lines (LND1 beach_lines) of the turned model = the unturned lines turned", len(b19_0) == len(b19_1) > 0
      and all(near(T0(p), q) for l0, l1 in zip(b19_0, b19_1) for p, q in zip(l0, l1)), (len(b19_0), len(b19_1)))
z0 = [T0(p) for qs in BPB.zones.values() for q in qs for p in q]
z1 = [p for qs in TM.zones.values() for q in qs for p in q]
bx = TM.bounds
check("B7 deployment zones turned and the bounds hold them (min below max on both axes)", len(z0) == len(z1) > 0
      and all(near(a, b) for a, b in zip(z0, z1)) and bx[0] < bx[1] and bx[2] < bx[3]
      and all(bx[0] - 1 <= p[0] <= bx[1] + 1 and bx[2] - 1 <= p[1] <= bx[3] + 1 for p in z1), bx)
h0, h1 = VH._houses(BPB), VH._houses(TM)
check("B8 VIL2g heights: building spots turned, heights kept", len(h0) == len(h1) > 0
      and all(near(T0(tuple(a[:2])), tuple(b[:2])) and abs(a[2] - b[2]) < 1e-6 for a, b in zip(h0, h1)), (len(h0), len(h1)))
check("B9 the same transform gives the same cached model; no transform or 0 deg / 0 m gives the unturned model",
      V.load(KARTEN, BPB.tile, BPB.size, XF) is TM and V.load(KARTEN, BPB.tile, BPB.size) is BPB
      and V.load(KARTEN, BPB.tile, BPB.size, (0.0, 0.0, 0.0)) is BPB)

# ------------------------------------------------------------------ C. map gate, VIL1b, loader
print("--- C. map gate, VIL1b, loader")
mem = os.path.join(GD, "_villages.json")
with open(mem, "w", encoding="utf-8") as f:
    json.dump({}, f)
ld = V.from_game(TM, "line", MODELS, "reg_x", mem)
with open(mem, encoding="utf-8") as f:
    kept = json.load(f)
check("C1 a turned map from the game is sure 'buildings' and not remembered for the region (VIL1b knows no angle)",
      ld["model"] is TM and ld["sure"] == "buildings" and "reg_x" not in kept and "turned by 180 deg" in ld["text"], (ld, kept))
lg = []
tac = T.Tactician(PF.DB, log=lg.append)
s = V.state(tac)
s["model"], s["load"] = TM, ld
s["vil2d"] = {"type": "settlement_unfortified", "main": "level1_rom_Barbarian"}
check("C2 the map gate confirms the turned map from the game's buildings", MG.confirmed_model(tac, "test") is TM,
      [x for x in lg if "map gate" in x])
r9 = run(sample(MF.points(BPB), rot=180.0, off=(-1.0, 0.0), extra=4))
s2 = {"vil2g_live": (None, GD)}
V._loader(s2, KARTEN, [], [], None, None)
lm = (s2.get("load") or {}).get("model")
check("C3 the loader takes the turned map (the model VIL1, LND1, portdef and the gate see)", lm is not None
      and MF._short(lm) == "barbarian_minor_port_b" and xf_of(lm) is not None and (s2["load"] or {}).get("sure") == "buildings",
      (s2.get("load") or {}).get("text"))

print("RESULT maprot_1515 (%s): %s" % ("on" if MF.VIL1_MAPROT_ON else "off",
                                       ("%d FAILED: %s" % (len(fails), "; ".join(fails))) if fails else "OK"))
sys.exit(len(fails))
