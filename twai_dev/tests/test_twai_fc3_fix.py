"""test_twai_fc3_fix.py - FC3 fix 08.12. (owner: "since the command architecture I have not seen the ring any more" and
"the ring only on a CLEAR encirclement"). Full Tactician.step scenes with the CMD architecture on: the ring is checked
before the less mass gate (a stronger army that is closed in rings too, FLD7 is not called on a ring tick), it needs
his units within FC3_CLEAR_M of our foot on 3 sides (or the rear plus one side) held FC3_CLEAR_S, the ring groups are
the only groups of their units in the final orders (no line slot or leader overwrites them), switch off: no ring.
Synthetic scenes in metres (x east, z north), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_fc3_fix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_arbclaim as AC
import twai_command as CMD
import twai_convexline as CV
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
SWORD, GEN = "Gal_Shortswordsmen", "Rom_General"


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": 40.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


OWN = ["A1.%d" % k for k in range(2, 12)]   # 10 sword units, line from x -207 to 207


def own():
    return [unit(uid, SWORD, -207.0 + 46.0 * k, 0.0) for k, uid in enumerate(OWN)] + [unit("A1.1", GEN, 0, -60)]


def his(kind):
    """kind "three": left, right and front closed in; "rear": rear and front; "two": front and right; "one": front only; "far": coming."""
    es = [unit("E1.1", SWORD, 0, 45)]
    if kind in ("three", "two"):
        es += [unit("E2.%d" % k, SWORD, 257, -20 - 40 * k) for k in range(2)]
    if kind == "three":
        es += [unit("E3.%d" % k, SWORD, -257, -20 - 40 * k) for k in range(2)]
    if kind == "rear":
        es += [unit("E4.0", SWORD, 0, -45)]
    if kind == "far":
        es += [unit("E2.%d" % k, SWORD, 330, -20 - 40 * k) for k in range(2)]
        es += [unit("E3.%d" % k, SWORD, -330, -20 - 40 * k) for k in range(2)]
    return es


def tactician(logs, st):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = "hold", 0, {"intent": "x", "posture": "defend"}
    t.roles = {uid: "line1" for uid in OWN}
    t.roles["A1.1"] = "general"
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def play(kind, ticks, logs, flds=None, start=100):
    """Runs ticks seconds of the scene; returns (tactician, {tick: ring units in the final groups})."""
    st = scene(start, own() + his(kind))
    t = tactician(logs, st)
    rings = {}
    old = CV.more_mass
    if flds is not None:
        CV.more_mass = lambda tac, s, g, f, r: flds.append((s.get("tick"), r))
    try:
        for k in range(ticks):
            st = scene(start + k, own() + his(kind))
            t.tick = st["tick"]
            t.step(st)
            rings[st["tick"]] = sorted(u for g in t.last_groups if g["name"].startswith("FC3 ring") for u in g["units"])
    finally:
        CV.more_mass = old
    return t, rings


def first(rings):
    return min((k for k, v in rings.items() if v), default=None)


print("--- 1. the clear check itself")
st = scene(100, own() + his("three"))
t0 = tactician([], st)
enc = CV.encirclement(t0, st, t0.foes(st), CV.track(t0, st, {}), CV._foot_centre(t0, st)[0])
check("1a: left, right and front closed in within 40 m: clear", enc["clear"] and enc["near"] == ["front", "right", "left"],
      enc)
st = scene(100, own() + his("two"))
enc = CV.encirclement(t0, st, t0.foes(st), CV.track(t0, st, {}), CV._foot_centre(t0, st)[0])
check("1b: only front and one flank closed in: not clear", not enc["clear"] and enc["near"] == ["front", "right"], enc)
st = scene(100, own() + his("rear"))
enc = CV.encirclement(t0, st, t0.foes(st), CV.track(t0, st, {}), CV._foot_centre(t0, st)[0])
check("1c: behind the line plus the front: clear", enc["clear"] and "rear" in enc["near"], enc)
st = scene(100, own() + his("far"))
enc = CV.encirclement(t0, st, t0.foes(st), CV.track(t0, st, {}), CV._foot_centre(t0, st)[0])
check("1d: flank units 120 m beyond the wing ends (coming, not closed in): not clear", not enc["clear"], enc)
check("1e: trigger values named (40 m, 3 sides, 8 s)",
      (CV.FC3_CLEAR_M, CV.FC3_CLEAR_SIDES, CV.FC3_CLEAR_S) == (40.0, 3, 8))

print("--- 2. more mass, closed in on 3 sides: the ring under the command architecture")
check("2a: the command architecture is on (CMD1 board)", CMD.CMD1_ON)
la, fa = [], []
ta, ra = play("three", 12, la, fa)
ratio = ta._fc3.get("ratio")
f = first(ra)
check("2b: no ring in the first 8 s of the clear encirclement", f is not None and all(not ra[k] for k in range(100, 108)),
      (f, [x for x in la if "FC3" in x]))
check("2c: the ring forms after 8 s (tick 108) with all 10 foot units", f == 108 and ra[111] == sorted(OWN),
      (f, ra.get(111), [x for x in la if "FC3" in x]))
check("2d: the army has more mass (own 10, his 5 units)", ratio is None or ratio > 1.0 or not ta._fc3.get("less"),
      ratio)
check("2e: FLD7 (more_mass) is not called on a ring tick", fa and all(k < 108 for k, _r in fa), fa)
check("2f: 'FC3: ring of' logged", any(x.startswith("FC3: ring of 10 units") for x in la), [x for x in la if "FC3" in x])
gs = ta.last_groups
dup = [u for u in OWN if sum(1 for g in gs if u in g["units"]) != 1]
check("2g: every ring unit is in exactly one final group (no line slot or leader writes it again)", not dup,
      [(g["name"], g["units"]) for g in gs])
check("2h: ring groups face outward with an FC3 claim", all((AC.claim_of(ta, u) or {}).get("src") == "FC3" for u in OWN)
      and all(g.get("face") for g in gs if g["name"].startswith("FC3 ring")), [AC.claim_of(ta, u) for u in OWN])
check("2i: no 'ring ends (power ratio' line while the ring holds", not [x for x in la if "ring ends" in x],
      [x for x in la if "ring ends" in x])

print("--- 3. no ring without a clear encirclement")
lb, fb = [], []
tb, rb = play("two", 12, lb, fb)
check("3a: front and one flank closed in for 12 s: no ring", not any(rb.values()), [x for x in lb if "FC3" in x])
check("3b: ... more mass: FLD7 is called as before", len(fb) >= 10, fb)
lc = []
tc, rc = play("far", 12, lc)
check("3c: flank units coming (120 m off), not closed in: no ring", not any(rc.values()), [x for x in lc if "FC3" in x])
ld = []
td, rd = play("three", 7, ld)
check("3d: clear for 7 s only: no ring yet", not any(rd.values()), [x for x in ld if "FC3" in x])
st = scene(107, own() + his("one"))
td.tick = 107
td.step(st)
st = scene(108, own() + his("three"))
td.tick = 108
td.step(st)
check("3e: the clear time starts again after a break (no ring at tick 108)",
      not [g for g in td.last_groups if g["name"].startswith("FC3 ring")] and td._fc3.get("clear_t0") == 108,
      td._fc3.get("clear_t0"))

print("--- 4. the rear and one side, switch off")
le = []
te, re_ = play("rear", 12, le)
check("4a: closed in behind the line and in front for 8 s: ring", first(re_) == 108, [x for x in le if "FC3" in x])
lf = []
CV.FC3_ON = False
try:
    tf, rf = play("three", 12, lf)
finally:
    CV.FC3_ON = True
check("4b: switch off: no ring, no FC3 line", not any(rf.values()) and not [x for x in lf if "FC3" in x],
      [x for x in lf if "FC3" in x])

if fails:
    print("RESULT fc3_fix: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT fc3_fix: OK (0 errors)")
