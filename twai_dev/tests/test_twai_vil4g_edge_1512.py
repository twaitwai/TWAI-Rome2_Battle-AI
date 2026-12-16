"""test_twai_vil4g_edge_1512.py - VIL4g fix 15.12. (session 20261215_083702): is the south of roman_minor_city_c blocked by
the map edge? Owner: "in the south there is an AI hint line too but it lies right at the map edge, maybe units cannot be
sent there". Proof with the real model: no ring node, stage point or hint line of the south lies outside the playable area
(the model bounds +-959 m, tac.clamp_to_map keeps 40 m), the ring path to the south gaps exists, and the slow arrival of the
Southwest gap (539 s) is the walk round the village (about 1.6 x the East gap), not a dropped point. Nothing in the code was
changed for this proof (FIX 2 is "not needed").
Start: python twai_dev\\tests\\test_twai_vil4g_edge_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_hintmap as H  # noqa: E402
import twai_proxyfight as PF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_vilring as VR  # noqa: E402
import twai_village as V  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


m = H.load_model(PF.KARTEN, "roman_minor_city_c")
x0, x1, z0, z1 = m.bounds
t = T.Tactician(PF.DB, log=[].append)
t.map_bounds = m.bounds
inside = lambda p, mg: x0 + mg <= p[0] <= x1 - mg and z0 + mg <= p[1] <= z1 - mg   # noqa: E731
G = {g["name"]: g for g in m.gaps}
SOUTH = [g for g in m.gaps if g["name"].startswith("South")]
ENTRY = (950.0, 380.0)   # where the reinforcements of the session entered

check("1 the model bounds are the whole map square (+-959 m)", abs(x0 + 959) < 2 and abs(x1 - 959) < 2 and abs(z0 + 959) < 2 and abs(z1 - 959) < 2, m.bounds)
check("2 there are two south gaps", len(SOUTH) == 2, [g["name"] for g in SOUTH])
check("3 every south gap point is more than 600 m inside the edge", all(g["pt"][1] - z0 > 600 for g in SOUTH), [g["pt"] for g in SOUTH])
st = {g["name"]: V._add(g["pt"], g["out"], 148.0) for g in SOUTH}   # the largest stage distance of a plan (40 + 108)
check("4 the stage points of the south gaps are inside the edge with the 40 m clamp margin", all(inside(p, 40.0) for p in st.values()), st)
south_hint = [ln for ln in H.hint_lines(m).get("fort_approach", []) if max(p[1] for p in ln) < -500]
check("5 the south AI hint line lies about 430 m inside the edge, not at it", len(south_hint) == 1 and min(p[1] for p in south_hint[0]) - z0 > 400,
      [(round(min(p[1] for p in ln)), round(z0)) for ln in south_hint])
nodes = VR._nodes(t, m, [], VR.VIL4G_RING_MARGIN_M, VR.VIL4G_RING_AVOID_M)
check("6 every ring node exists (none dropped)", len(nodes) >= 18 and all(n is not None for n in nodes), [i for i, n in enumerate(nodes) if n is None])
check("7 every ring node is inside the edge with the 40 m margin", all(inside(n, 40.0) for n in nodes if n), [n for n in nodes if n and not inside(n, 40.0)])
check("8 the southernmost ring node is still more than 250 m from the edge", min(n[1] for n in nodes if n) - z0 > 250, min(n[1] for n in nodes if n))
for g in SOUTH:
    p = VR._path(t, m, ENTRY, st[g["name"]], [])
    check("9 %s: the ring path from the east entry exists" % g["name"], p is not None, p)
    if p is not None:
        pts = [ENTRY] + list(p) + [st[g["name"]]]
        check("10 %s: all its legs stay inside the edge" % g["name"], all(inside(q, 40.0) for q in pts[1:-1]), pts)
w = {g["name"]: V._walk_way(m, ENTRY, g, 40.0) for g in m.gaps}
check("11 the walk to the Southwest gap is the long way round: more than 1.4 x the East gap", w["Southwest gap"] > 1.4 * w["East gap"], w)
check("12 at 3 m/s it takes over 450 s (the logged 539 s), the East gap under 320 s", w["Southwest gap"] / 3.0 > 450 and w["East gap"] / 3.0 < 320, w)
print("RESULT vil4g_edge_1512: %s (%d fails)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
