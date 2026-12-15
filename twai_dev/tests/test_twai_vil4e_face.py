"""test_twai_vil4e_face.py - VIL4e fix 08.12. (2): waiting units of the square (missiles, reserve, riders, general)
face his nearest missile unit (shields), else the street entry he reaches first, else the old face. Entry holders
keep their face out along their street. Hysteresis (angle and time), one log per change, switch off = old face.
Real map roman_minor_city_c (2 entries). Start: python twai_dev\\tests\\test_twai_vil4e_face.py"""
import _twaipath  # noqa: F401,E402
import os

import twai_paths as P
import twai_tactics as T
import twai_village as V
import twai_vilsquare as VS

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
# owner 12.12.: the database missile range counts first (unitq.db_range); these scenes put his missiles in range, so the
# test database gives the two enemy missile types 400 m (test data only, as the unit range 400 before)
_db_get = DB.get
FAR = [False]   # True: the real database range (85 m for Rom_Leves) for the out-of-range check


def _get400(key, *a, **k):
    d = _db_get(key, *a, **k)
    if key in ("Rom_Leves", "Rom_Velites") and d and not FAR[0]:
        d = dict(d, missile=dict(d.get("missile") or {}, range=400.0))
    return d


DB.get = _get400
KARTEN = P.data_path(P.game_dir(), "twai_karten")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(KARTEN, *MAP)
PZ = VM.plaza
ST = {"tick": 1, "units": [], "by_id": {}}


def unit(uid, x, z, typ="Rom_Hastati", routing=False):
    return {"id": uid, "side": uid[0], "type": typ, "kind": "inf", "x": float(x), "z": float(z), "bearing": 0.0,
            "men": 160, "routing": routing, "moving": False, "visible": True, "ammo": None, "general": False,
            "gen_set": True, "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": False}


LG = []


def tac():
    t = T.Tactician(DB, log=LG.append)
    t.anchor = (PZ[0], PZ[1])
    return t


def at(face, d=60.0):   # a point 'd' m outside the entry's face, on the street line
    o = V._norm(face[0] - PZ[0], face[1] - PZ[1])
    return (face[0] + o[0] * d, face[1] + o[1] * d)


def run(foes, s=None, now=0, free=None):
    s = s if s is not None else {"mine_now": set()}
    s["mine_now"] = set()
    out = VS._orders(t, ST, s, VM, foes, set(), now, free or FREE, HOLD, ents)
    return {g["units"][0]: g for g in out}, s


t = tac()
ents = VS.entries(t, ST, {}, VM)
E = {x["name"]: x for x in ents}
eE, eN = E["East street"], E["Northwest street"]
HOLD = [unit("A1.1", *PZ)]
FREE = [unit("A1.2", PZ[0] + 5, PZ[1], "Rom_Velites"), unit("A1.3", PZ[0] - 5, PZ[1])]
MSL = unit("E1.9", *at(eE["face"], 250), "Rom_Leves")
MSL["range"] = 400.0   # owner 08.12.: his missiles count only within their own range; these scenes put him in range
MEL = unit("E1.6", *at(eE["face"], 150))
MELN = unit("E1.7", *at(eN["face"], 60))

# 1. switch off: old face exactly
VS.VIL4E_FACE_ON = False
g0, _ = run([MEL, MSL])
check("switch off: reserve faces the first held slot (old)", g0["A1.3"]["face"] == list(eE["slot"]), g0["A1.3"]["face"])
check("switch off: square missiles face the entry's far point (old)", g0["A1.2"]["face"] == list(eE["face"]))
check("switch off: no face log", not any("faces" in x for x in LG), LG)
VS.VIL4E_FACE_ON = True

# 2. enemy missiles present
LG.clear()
g, s = run([MEL, MSL])
check("missiles: reserve faces his missile unit", g["A1.3"]["face"] == list(V._pos(MSL)), g["A1.3"]["face"])
check("missiles: square missiles face his missile unit", g["A1.2"]["face"] == list(V._pos(MSL)))
check("entry holder keeps its face out along the street", g["A1.1"]["face"] == list(eE["face"]), g["A1.1"]["face"])
check("log: faces his missiles (shields)", "VIL4e: A1.3 faces his missiles E1.9 (shields)" in LG, LG)
near = unit("E1.8", *at(eE["face"], 120), "Rom_Velites")
near["range"] = 400.0
g2, _ = run([MEL, MSL, near])
check("the nearest of his missile units is faced", g2["A1.3"]["face"] == list(V._pos(near)), g2["A1.3"]["face"])
g3, _ = run([MEL, dict(MSL, routing=True)])
check("a routing missile unit is not faced", g3["A1.3"]["face"] != list(V._pos(MSL)))

# 3. no missiles: the entry of his earliest arrival
LG.clear()
g, s = run([MELN])
check("no missiles: reserve faces the Northwest street (his arrival)", g["A1.3"]["face"] == list(eN["face"]),
      g["A1.3"]["face"])
check("no missiles: square missiles face that street too", g["A1.2"]["face"] == list(eN["face"]))
check("log: faces the street (his arrival)", "VIL4e: A1.3 faces the Northwest street (his arrival)" in LG, LG)
check("the holder of the held entry keeps its own street face",
      all(x["face"] == list(eN["face"]) or x["face"] == list(eE["face"]) for k, x in g.items() if k == "A1.1"))
g, _ = run([])
check("no foes at all: the old face (first held slot)", g["A1.3"]["face"] in (list(eE["slot"]), list(eN["slot"])),
      g["A1.3"]["face"])

# 4. hysteresis and one log per change
LG.clear()
sh = {"mine_now": set()}
run([MEL, MSL], sh, now=0)
n0 = sum("A1.3 faces" in x for x in LG)
run([MEL, MSL], sh, now=1)
check("one log per change (same face again: no new line)", sum("A1.3 faces" in x for x in LG) == n0 == 1, LG)
moved = dict(MSL, x=MSL["x"], z=MSL["z"] + 10.0)
g, _ = run([MEL, moved], sh, now=10)
check("a small turn (under the angle) keeps the last face", g["A1.3"]["face"] == list(V._pos(MSL)), g["A1.3"]["face"])
MSLN = unit("E1.5", *at(eN["face"], 60), "Rom_Leves")
MSLN["range"] = 400.0
g, _ = run([MSLN], sh, now=20)
check("a big turn after the time is made", g["A1.3"]["face"] == list(V._pos(MSLN)), g["A1.3"]["face"])
g, _ = run([MSL], sh, now=22)
check("a big turn back within the time keeps the last face", g["A1.3"]["face"] == list(V._pos(MSLN)), g["A1.3"]["face"])
g, _ = run([MSL], sh, now=20 + VS.VIL4E_FACE_S)
check("after the time the turn back is made", g["A1.3"]["face"] == list(V._pos(MSL)), g["A1.3"]["face"])

# 5. the helper alone
s5 = {}
check("wait_face with the switch off returns old", (setattr(VS, "VIL4E_FACE_ON", False) or
      VS.wait_face(t, s5, VM, FREE[1], PZ, [MSL], ents, [1.0, 2.0], 0)) == [1.0, 2.0])
VS.VIL4E_FACE_ON = True
check("wait_face never raises on a broken foe (old face back)",
      VS.wait_face(t, {}, VM, FREE[1], PZ, [{"id": "E9.9"}], ents, [1.0, 2.0], 0) == [1.0, 2.0])

# 6. owner 08.12.: his missiles only within their range; contact and a charge come first
fm = unit("E1.8", *at(eE["face"], 250), "Rom_Leves")
fm["range"] = 80.0
FAR[0] = True   # his real database range 85 m: 250 m away is out of range
LG.clear()
r6 = VS.wait_face(t, {}, VM, FREE[1], PZ, [fm, MELN], ents, [1.0, 2.0], 0)
check("his missile unit out of its range is not faced", r6 != list(V._pos(fm)), r6)
con = unit("E1.5", FREE[1]["x"] + 10, FREE[1]["z"])
r7 = VS.wait_face(t, {}, VM, FREE[1], PZ, [MSL, con], ents, [1.0, 2.0], 0)
check("an enemy in contact is faced before his missiles", r7 == list(V._pos(con)), (r7, LG[-1:]))
import twai_faceflank as FA1  # noqa: E402
cav = unit("E1.4", FREE[1]["x"] + 60, FREE[1]["z"], "Rom_Equites")
cav.update(kind="cav", moving=True, bearing=FA1.bearing(V._pos(cav), V._pos(FREE[1])))
r8 = VS.wait_face(t, {}, VM, FREE[1], PZ, [MSL, cav], ents, [1.0, 2.0], 0)
check("a charge closing in is faced before his missiles", r8 == list(V._pos(cav)), (r8, LG[-2:]))

print("RESULT %d fails of %d checks: %s" % (len(fails), 23, "OK" if not fails else ", ".join(fails)))
raise SystemExit(len(fails))
