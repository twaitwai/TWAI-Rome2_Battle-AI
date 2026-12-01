"""twai_cs2.py - reads the gameplay data of building models (*_tech.cs2.parsed) and puts the wall lines into game
coordinates (changes nothing). Status 2026-11-06 22:10 (Z13v).

Format after RPFM (rpfm_lib/src/files/cs2_parsed, versions 8 to 13 = Rome 2 / Attila era):
  u32 version, Cube bounding box, ui flag (u16 string, 4x4 matrix), i32, u32 pieces.
  Piece: name, node name (u16 strings), 4x4 matrix, i32, u32 destructs ... f32.
  Destruct: name, u32 index, collision (name, i32, i32, points, triangles), i32 windows, i32 doors, gates, collision
  outlines, pipes (name, 3d line, i32 type), orange lines, platforms (normal, 3d outline, 3 bools), i32, Cube, i32,
  arrow emitters, i32 docking points, soft collisions, i32, file refs, EF lines (name, i32 action, start, end,
  direction, u32 parent), then
    v8:      nothing more     v9-v11: f32     v12-v13: docking lines (key, 2d start, end, direction), vfx, vfx
    attachments, two i16 lists.
  Strings: u16 length, then UTF-16 LE.
EF line actions (RPFM): 0 LowWall, 1 HighWall, 2 Window, 3 Overflow, 15 EntranceDefense, 18-21 crenel positions.
Pipe types: 8/35 siege ladder, 9 stairs, 13 door, 30 wall door (teleport), 33/34 ladder left/right, 38 ground teleport.

Commands:
  python twai_cs2.py dump <file.cs2.parsed>            the lines of one model
  python twai_cs2.py city <zip> <karten> <tile> <size> wall lines of all wall pieces of a city in game coordinates,
                                                       compared with the hint lines 28 (walkway) and 35 (dock line)
"""
import json
import math
import os
import struct
import sys
import zipfile

EF_NAMES = {0: "low_wall", 1: "high_wall", 2: "window", 3: "overflow", 15: "entrance_defence", 18: "crenel_lo",
            19: "crenel_li", 20: "crenel_ri", 21: "crenel_ro", 22: "engine", 23: "engine2"}
PIPE_NAMES = {1: "ship_stairs", 2: "ship_walk", 3: "ship_ladder", 8: "siege_ladder", 9: "stairs", 10: "rope",
              11: "sambuca", 13: "door", 14: "jump", 30: "wall_door", 32: "jump_ramp", 33: "ladder_left",
              34: "ladder_right", 35: "siege_ladder2", 38: "ground_teleport"}


class Reader:
    def __init__(self, b):
        self.b, self.i = b, 0

    def take(self, fmt):
        v = struct.unpack_from("<" + fmt, self.b, self.i)
        self.i += struct.calcsize("<" + fmt)
        return v if len(v) > 1 else v[0]

    def u32(self):
        return self.take("I")

    def i32(self):
        return self.take("i")

    def s16(self):
        n = self.take("H")
        s = self.b[self.i:self.i + 2 * n].decode("utf-16-le", errors="replace")
        self.i += 2 * n
        return s

    def p2(self):
        return self.take("2f")

    def p3(self):
        return self.take("3f")

    def m44(self):
        return self.take("16f")

    def cube(self):
        return self.take("6f")

    def line3(self):
        return [self.p3() for _ in range(self.u32())]

    def collision(self):
        name = self.s16()
        self.i32()
        self.i32()
        for _ in range(self.u32()):
            self.p3()
        n = self.u32()
        self.i += n * (1 + 20 * 4)   # i32 face, i8, 3 vertices, 3 edges x 5, i32 = 81 bytes
        return name


def read(b):
    """Decodes a cs2.parsed (versions 8 to 13). Returns dict(version, pieces=[dict(name, node, matrix,
    destructs=[dict(name, platforms, pipes, ef, docks, docking_points)])])."""
    r = Reader(b)
    ver = r.u32()
    if ver == 0:
        return {"version": 0, "pieces": []}   # trees and props: collision only, no wall data
    if ver not in (8, 9, 10, 11, 12, 13):
        raise ValueError("cs2.parsed version %d not supported (only 8-13)" % ver)
    r.cube()
    r.s16()
    r.m44()
    r.i32()
    pieces = []
    for _ in range(r.u32()):
        pc = {"name": r.s16(), "node": r.s16(), "matrix": r.m44(), "destructs": []}
        r.i32()
        for _ in range(r.u32()):
            d = {"name": r.s16(), "index": r.u32(), "platforms": [], "pipes": [], "ef": [], "docks": []}
            r.collision()
            d["windows"], d["doors"] = r.i32(), r.i32()
            for _ in range(r.i32()):
                r.collision()
                r.collision()
                r.u32()
                r.u32()
            for _ in range(r.u32()):
                r.s16()
                r.line3()
                r.u32()
            for _ in range(r.u32()):
                d["pipes"].append({"name": r.s16(), "line": r.line3(), "type": r.i32()})
            for _ in range(r.u32()):
                for _ in range(r.u32()):
                    r.p2()
                    r.u32()
            for _ in range(r.u32()):
                n = r.p3()
                v = r.line3()
                f = r.take("3B")
                d["platforms"].append({"normal": n, "verts": v, "flags": list(f)})
            r.i32()
            r.cube()
            r.i32()
            for _ in range(r.u32()):
                r.s16()
                r.m44()
            d["docking_points"] = r.i32()
            for _ in range(r.u32()):
                r.s16()
                r.m44()
                r.take("h")
                r.p2()
            r.i32()
            for _ in range(r.u32()):
                r.s16()
                r.s16()
                r.m44()
                r.take("h")
            for _ in range(r.u32()):
                d["ef"].append({"name": r.s16(), "action": r.i32(), "start": r.p3(), "end": r.p3(), "dir": r.p3(),
                                "parent": r.u32()})
            if ver in (9, 10, 11):
                r.take("f")
            elif ver >= 12:
                for _ in range(r.u32()):
                    d["docks"].append({"key": r.s16(), "start": r.p2(), "end": r.p2(), "dir": r.p2()})
                for _ in range(2):
                    for _ in range(r.u32()):
                        r.s16()
                        r.m44()
                for _ in range(2):
                    for _ in range(r.u32()):
                        n = r.u32()
                        r.i += 2 * n
            pc["destructs"].append(d)
        r.take("f")
        pieces.append(pc)
    if r.i != len(r.b):
        raise ValueError("cs2.parsed: %d bytes left over (format guess wrong)" % (len(r.b) - r.i))
    return {"version": ver, "pieces": pieces}


def intact(model):
    """The first destruct of every piece (destruct01 = undamaged)."""
    out = []
    for pc in model["pieces"]:
        if pc["destructs"]:
            ds = sorted(pc["destructs"], key=lambda d: d["index"])
            out.append((pc, ds[0]))
    return out


def to_game(b, p, flip=False):
    """Model point (x, y up, z) of building b (twai_stadt buildings(): x, y map units, dir degrees) -> game (x, z).
    flip: the other sign of the rotation (checked against the hint lines)."""
    a = math.radians(b["dir"]) * (-1 if flip else 1)
    ca, sa = math.cos(a), math.sin(a)
    lx, lz = p[0], p[2] if len(p) > 2 else p[1]
    gx = 2 * b["x"] - 1024
    gz = 1024 - 2 * b["y"]
    return (gx + ca * lx - sa * lz, gz + sa * lx + ca * lz)


def city_lines(zf, karten, tile, size):
    """EF wall lines and docking lines of all wall pieces of a city in game coordinates, both rotation signs."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import twai_stadt as S
    c = S.City(karten, tile, size).load()
    names = {}
    for n in zf.namelist():
        if n.endswith("_tech.cs2.parsed"):
            key = n.split("/")[-1][:-len("_tech.cs2.parsed")]
            if key not in names or "rome2" in n.split("/")[0]:
                names[key] = n    # the *_rome2 pack wins (loaded later by the game)
    cache, out = {}, []
    for k, b in enumerate(c.buildings, 1):
        key = b["key"]
        if key not in names or "fort" not in key:
            continue
        if key not in cache:
            try:
                cache[key] = read(zf.read(names[key]))
            except Exception as e:  # noqa
                cache[key] = e
        m = cache[key]
        if isinstance(m, Exception):
            out.append({"k": k, "key": key, "error": str(m)})
            continue
        rec = {"k": k, "key": key, "dir": round(b["dir"], 1), "ef": [], "docks": [], "platforms": 0, "pipes": {}}
        for pc, d in intact(m):
            rec["platforms"] += len(d["platforms"])
            for p in d["pipes"]:
                t = PIPE_NAMES.get(p["type"], str(p["type"]))
                rec["pipes"][t] = rec["pipes"].get(t, 0) + 1
            for e in d["ef"]:
                rec["ef"].append({"action": EF_NAMES.get(e["action"], str(e["action"])), "h": round(e["start"][1], 1),
                                  "a": [to_game(b, e["start"], f) for f in (False, True)],
                                  "b": [to_game(b, e["end"], f) for f in (False, True)],
                                  "dir": [to_game({"x": 512, "y": 512, "dir": b["dir"]}, e["dir"], f) for f in (False, True)]})
            for dl in d["docks"]:
                s3 = (dl["start"][0], 0.0, dl["start"][1])
                e3 = (dl["end"][0], 0.0, dl["end"][1])
                rec["docks"].append({"key": dl["key"], "a": [to_game(b, s3, f) for f in (False, True)],
                                     "b": [to_game(b, e3, f) for f in (False, True)]})
        out.append(rec)
    return c, out


_MODEL_CACHE = {}


def model_names(zf):
    names = {}
    for n in zf.namelist():
        if n.endswith("_tech.cs2.parsed"):
            key = n.split("/")[-1][:-len("_tech.cs2.parsed")]
            if key not in names or "rome2" in n.split("/")[0]:
                names[key] = n    # the *_rome2 pack wins (loaded later by the game)
    return names


def city_doors(zf, c, flip=True):
    """Z13z5: the ways between the ground and the walkway of a city: wall_door pipes (type 30) of the intact wall and tower
    models (greek_port_a: 6 pipes in every tower and in every straight_with_doors piece, ground end at height 0 inside,
    top end at 15 m on the walkway). c = twai_stadt.City (loaded). flip=True: the rotation sign that fits the hint line 28
    (claude/Befund_Mauerobjekte.md). Returns [{k, key, ground: (x, z), top: (x, z), n}] in game coordinates, one per
    building (the mean of its pipes)."""
    names = model_names(zf)
    out = []
    for k, b in enumerate(c.buildings, 1):
        key = b.get("key") or ""
        if key not in names or "fort" not in key:
            continue
        ck = (getattr(zf, "filename", None), key)
        if ck not in _MODEL_CACHE:
            try:
                _MODEL_CACHE[ck] = read(zf.read(names[key]))
            except Exception as e:  # noqa
                _MODEL_CACHE[ck] = e
        m = _MODEL_CACHE[ck]
        if isinstance(m, Exception):
            continue
        gs, ts = [], []
        for _pc, d in intact(m):
            for p in d["pipes"]:
                if p["type"] != 30 or len(p["line"]) < 2:
                    continue
                a, z = p["line"][0], p["line"][-1]
                lo, hi = (a, z) if a[1] <= z[1] else (z, a)
                if hi[1] - lo[1] < 5.0:
                    continue   # a door on one level (no way up)
                gs.append(to_game(b, lo, flip))
                ts.append(to_game(b, hi, flip))
        if gs:
            n = len(gs)
            out.append({"k": k, "key": key, "n": n,
                        "ground": (sum(g[0] for g in gs) / n, sum(g[1] for g in gs) / n),
                        "top": (sum(t[0] for t in ts) / n, sum(t[1] for t in ts) / n)})
    return out


def compare(karten, tile, size, recs):
    """Distances of the EF wall line ends to hint line 28 and of the docking line ends to 35, per rotation sign."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import twai_stadt as S
    import twai_siege as SG
    cm = S.CityModel(karten, tile, size)

    def lines(t):
        return [list(pl) for pl in SG._lines(cm, t)]

    def dseg(p, a, b):
        ax, az, bx, bz = a[0], a[1], b[0], b[1]
        L = (bx - ax) ** 2 + (bz - az) ** 2
        t = 0 if L == 0 else max(0, min(1, ((p[0] - ax) * (bx - ax) + (p[1] - az) * (bz - az)) / L))
        return math.hypot(p[0] - ax - t * (bx - ax), p[1] - az - t * (bz - az))

    def dline(p, pls):
        return min((dseg(p, pl[i], pl[i + 1]) for pl in pls for i in range(len(pl) - 1)), default=None)

    res = {}
    for t, what in ((28, "ef"), (35, "docks")):
        pls = lines(t)
        for f in (0, 1):
            ds = []
            for r in recs:
                for e in r.get(what, []):
                    if what == "ef" and e["action"] not in ("high_wall", "low_wall"):
                        continue
                    for end in ("a", "b"):
                        d = dline(e[end][f], pls) if pls else None
                        if d is not None:
                            ds.append(d)
            ds.sort()
            res["%s->line%d flip=%d" % (what, t, f)] = {"n": len(ds), "median": ds[len(ds) // 2] if ds else None,
                                                        "p90": ds[int(len(ds) * 0.9)] if ds else None}
    return res


def main(argv):
    if len(argv) >= 2 and argv[0] == "dump":
        m = read(open(argv[1], "rb").read())
        print("version", m["version"], "pieces", len(m["pieces"]))
        for pc, d in intact(m):
            print("piece %s destruct %s: %d platforms, %d pipes %s, %d EF lines, %d docking lines, docking points %d" % (
                pc["name"], d["name"], len(d["platforms"]), len(d["pipes"]),
                sorted({PIPE_NAMES.get(p["type"], p["type"]) for p in d["pipes"]}, key=str), len(d["ef"]), len(d["docks"]),
                d["docking_points"]))
            for e in d["ef"]:
                print("   EF %-16s %s -> %s dir %s" % (EF_NAMES.get(e["action"], e["action"]),
                                                       tuple(round(v, 1) for v in e["start"]),
                                                       tuple(round(v, 1) for v in e["end"]), tuple(round(v, 2) for v in e["dir"])))
            for dl in d["docks"]:
                print("   DOCK %s %s -> %s dir %s" % (dl["key"], tuple(round(v, 1) for v in dl["start"]),
                                                  tuple(round(v, 1) for v in dl["end"]), tuple(round(v, 2) for v in dl["dir"])))
        return 0
    if len(argv) >= 5 and argv[0] == "city":
        zf = zipfile.ZipFile(argv[1])
        c, recs = city_lines(zf, argv[2], argv[3], argv[4])
        print(json.dumps(compare(argv[2], argv[3], argv[4], recs), indent=1))
        out = os.path.splitext(argv[1])[0] + "_%s_%s.json" % (argv[3].replace("/", "_"), argv[4])
        json.dump(recs, open(out, "w"), indent=0)
        print("written", out, len(recs), "wall pieces,", sum(1 for r in recs if "error" in r), "errors")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
