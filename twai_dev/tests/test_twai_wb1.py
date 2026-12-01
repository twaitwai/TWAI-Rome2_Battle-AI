"""test_twai_wb1.py - WB1: resolve_overlaps never shifts the "Line 1 pike wall" back; the group that overlaps it moves
(session 20261122_194728, E501 x11). Synthetic groups (positions in metres). Start: python twai_dev\tests\test_twai_wb1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy

import twai_exec as X

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def st_of(ids):
    by = {u: {"id": u, "width": 40.0, "x": 0.0, "z": 0.0} for u in ids}
    return {"by_id": by, "units": list(by.values()), "tick": 1}


def grp(name, units, z, x0=0.0, shape="line"):
    """A move group facing +z, its units 46 m apart on the line z."""
    slots = {u: (x0 + 46.0 * k, float(z)) for k, u in enumerate(units)}
    return {"name": name, "task": "move", "shape": shape, "units": list(units), "slots": slots,
            "to": [x0 + 23.0 * (len(units) - 1), float(z)], "face": [x0, 500.0]}


def run(groups, on=True):
    X.WB1_ON = on
    try:
        gs = copy.deepcopy(groups)
        warn = X.resolve_overlaps(gs, st_of([u for g in gs for u in g["units"]]))
    finally:
        X.WB1_ON = True
    return {g["name"]: g for g in gs}, warn


def zs(g):
    return sorted(round(p[1], 1) for p in g["slots"].values())


WALL = "Line 1 pike wall"
check("switch WB1_ON is True by default", X.WB1_ON is True)

# 1. H2 group earlier in the list, the wall overlaps it: the H2 group moves, the wall stays
h2_first = [grp("H2 A1.3", ["A1.3", "A1.4"], 100.0), grp(WALL, ["A1.5", "A1.6", "A1.7"], 100.0)]
g, w = run(h2_first)
check("H2 overlap: wall slots unchanged", zs(g[WALL]) == [100.0, 100.0, 100.0], zs(g[WALL]))
check("H2 overlap: wall 'to' unchanged", g[WALL]["to"][1] == 100.0, g[WALL]["to"])
check("H2 overlap: H2 group shifted back", max(zs(g["H2 A1.3"])) < 100.0 - X.LINE_DEPTH_GAP + 0.1, zs(g["H2 A1.3"]))
check("H2 overlap: hint names the H2 group and the wall", len(w) == 1 and w[0].startswith("H2 A1.3: slots lay on those of " + WALL), w)
check("H2 overlap: no hint about the wall shifted", not any(x.startswith(WALL) for x in w), w)

# 2. same scene, switch off: old behaviour (the wall yields)
g0, w0 = run(h2_first, on=False)
check("switch off: wall shifted back as before", max(zs(g0[WALL])) < 100.0, zs(g0[WALL]))
check("switch off: H2 group stays", zs(g0["H2 A1.3"]) == [100.0, 100.0], zs(g0["H2 A1.3"]))
check("switch off: old hint on the wall", len(w0) == 1 and w0[0].startswith(WALL + ": slots lay on those of H2 A1.3"), w0)

# 3. wall first, Line 2 just behind: Line 2 shifted as before (same shift on and off)
l2 = [grp(WALL, ["A1.5", "A1.6"], 100.0), grp("Line 2", ["A1.8", "A1.9"], 80.0)]
g, w = run(l2)
g0, w0 = run(l2, on=False)
check("line 2: shifted back behind the wall", max(zs(g["Line 2"])) <= 100.0 - X.LINE_DEPTH_GAP, zs(g["Line 2"]))
check("line 2: same result as switch off", zs(g["Line 2"]) == zs(g0["Line 2"]) and w == w0, (w, w0))

# 4. Line 2 earlier than the wall in the list: now Line 2 moves, the wall holds
l2b = [grp("Line 2", ["A1.8", "A1.9"], 80.0), grp(WALL, ["A1.5", "A1.6"], 100.0)]
g, w = run(l2b)
check("line 2 listed first: wall holds", zs(g[WALL]) == [100.0, 100.0], zs(g[WALL]))
check("line 2 listed first: line 2 moves", max(zs(g["Line 2"])) < 80.0, zs(g["Line 2"]))

# 5. two non-wall groups: unchanged against switch off
two = [grp("Line 1", ["A1.2", "A1.3"], 100.0), grp("Cavalry", ["A1.10", "A1.11"], 90.0)]
g, w = run(two)
g0, w0 = run(two, on=False)
check("two non-wall groups: same slots on and off",
      all(g[n]["slots"] == g0[n]["slots"] for n in g), (g, g0))
check("two non-wall groups: same hints on and off", w == w0 and len(w) == 1, (w, w0))

# 6. siege style groups (column, free shape, no wall): unchanged
sg = [grp("Gate assault", ["A1.2", "A1.3"], 50.0, shape="column"), grp("Wall left", ["A1.4"], 50.0, shape="free"),
      grp("Reserve", ["A1.5", "A1.6"], 45.0)]
g, w = run(sg)
g0, w0 = run(sg, on=False)
check("siege groups: same slots on and off", all(g[n]["slots"] == g0[n]["slots"] for n in g))
check("siege groups: same hints on and off", w == w0, (w, w0))

# 7. group list order itself is not changed (only the processing order)
gs = copy.deepcopy(h2_first)
X.resolve_overlaps(gs, st_of([u for x in gs for u in x["units"]]))
check("list order kept", [x["name"] for x in gs] == ["H2 A1.3", WALL], [x["name"] for x in gs])

# 8. two wall groups next to each other on the same line: neither shifts
ww = [grp(WALL, ["A1.5", "A1.6"], 100.0), grp(WALL + " 2", ["A1.7"], 100.0, x0=60.0)]
g, w = run(ww)
check("two walls: neither shifted", zs(g[WALL]) == [100.0, 100.0] and zs(g[WALL + " 2"]) == [100.0] and not w, w)

# 9. no overlap at all: nothing moves
far = [grp("H2 A1.3", ["A1.3"], 100.0, x0=400.0), grp(WALL, ["A1.5", "A1.6"], 100.0)]
g, w = run(far)
check("no overlap: no hint, nothing moved", not w and zs(g["H2 A1.3"]) == [100.0], w)

print("RESULT: %d checks failed" % len(fails) if fails else "RESULT: OK (all checks passed)")
raise SystemExit(len(fails))
