"""Builds a synthetic cs2.parsed v13 / v11 following the RPFM writer and reads it back with twai_cs2.read."""
import struct, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import twai_cs2 as C

def s16(t): e = t.encode("utf-16-le"); return struct.pack("<H", len(t)) + e
def f(*v): return struct.pack("<%df" % len(v), *v)
def u(*v): return struct.pack("<%dI" % len(v), *v)
def i(*v): return struct.pack("<%di" % len(v), *v)
def coll(name): return s16(name) + i(0, 0) + u(1) + f(1, 2, 3) + u(1) + b"\0" * 81

def build(ver):
    b = u(ver) + f(0, 0, 0, 1, 1, 1) + s16("flag") + f(*range(16)) + i(0) + u(1)
    b += s16("piece01") + s16("node") + f(*range(16)) + i(0) + u(1)
    b += s16("destruct01") + u(0) + coll("c") + i(0, 0)
    b += i(1) + coll("g1") + coll("g2") + u(0, 0)                 # gates
    b += u(1) + s16("o") + u(2) + f(0, 0, 0, 1, 0, 0) + u(0)       # collision outlines
    b += u(1) + s16("stairs") + u(2) + f(0, 0, 0, 0, 17, 5) + i(9)  # pipes
    b += u(1) + u(1) + f(1, 2) + u(0)                              # orange
    b += u(1) + f(0, 1, 0) + u(3) + f(0, 17, 0, 10, 17, 0, 10, 17, 4) + b"\1\0\0"  # platforms
    b += i(0) + f(0, 0, 0, 1, 1, 1) + i(0)
    b += u(1) + s16("arrow") + f(*range(16))
    b += i(2)                                                      # docking points
    b += u(1) + s16("soft") + f(*range(16)) + struct.pack("<h", 0) + f(0, 0)
    b += i(0)
    b += u(1) + s16("k") + s16("n") + f(*range(16)) + struct.pack("<h", 0)
    b += u(1) + s16("wall1") + i(1) + f(-5, 17.1, 2) + f(5, 17.1, 2) + f(0, 0, -1) + u(0)   # EF high wall
    if ver in (9, 10, 11):
        b += f(0)
    elif ver >= 12:
        b += u(1) + s16("dock") + f(-5, -4) + f(5, -4) + f(0, -1)
        b += u(0) + u(0) + u(1) + u(2) + struct.pack("<2h", 1, 2) + u(0)
    b += f(0)
    return b

ok = True
for v in (8, 11, 13):
    m = C.read(build(v))
    d = C.intact(m)[0][1]
    good = (d["ef"][0]["action"] == 1 and d["ef"][0]["start"][1] == 17.100000381469727 and d["platforms"][0]["flags"] == [1, 0, 0]
            and d["pipes"][0]["type"] == 9 and d["docking_points"] == 2 and (len(d["docks"]) == (1 if v >= 12 else 0)))
    print("v%d" % v, "PASS" if good else "FAIL", d["ef"][0], d["docks"])
    ok &= good
b = {"x": 512 + 10, "y": 512, "dir": 90.0}
print("to_game", C.to_game(b, (1, 0, 0)), C.to_game(b, (1, 0, 0), True))
sys.exit(0 if ok else 1)
