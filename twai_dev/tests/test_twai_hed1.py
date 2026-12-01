"""test_twai_hed1.py - HED1: a defending army facing clearly more enemy cavalry takes FC3's convex line, and FC3's ring
when his riders come from several sides (twai_cavring.py, hook in twai_convexline._apply).
Full Tactician.step scenes (frame of test_twai_fc3.py): defender with a whole-army ratio above FC3's gate but a CH1b
cavalry ratio under 0.72 -> convex; his riders left and right (or left and rear) -> ring; attacker -> none; line 1 in
contact -> no reform; hysteresis 1.2 / 1 sector for 20 s; switch off; errors. Synthetic scenes in metres (x east,
z north), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_hed1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_cavhold as CH
import twai_cavring as HED
import twai_convexline as CV
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
HED.HED1_ON = True   # this test checks the module itself (a regression run may have switched it off)
SWORD, GEN, CAV = "Gal_Shortswordsmen", "Rom_General", "Car_Cav"
FRONT = [(0.0, 420.0), (-60.0, 420.0)]        # his riders in front of our line, beside his foot
SIDES = [(-250.0, -20.0), (250.0, -20.0)]     # his riders beyond both wing ends
LEFT_REAR = [(-250.0, -20.0), (0.0, -260.0)]  # his riders beyond the left wing and behind us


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


def scene(tick, riders, men=150, contact=False, foot=0):
    """Own: 7 line 1 swordsmen, 6 line 2 swordsmen, the general and one rider. His: 2 foot far ahead, 1 rider in front
    plus the riders given (men each). contact: his foot E1.2 stands 15 m in front of A1.5. foot: more foot of his
    (keeps the whole-army ratio under DA1's attack value when his riders shrink)."""
    us = [unit("A1.%d" % (k + 2), SWORD, -138.0 + 46.0 * k, 0.0) for k in range(7)]
    us += [unit("A1.1", GEN, 0, -60), unit("A1.9", CAV, 60, -60)]
    us += [unit("A1.%d" % (10 + k), SWORD, -100.0 + 50.0 * k, -50.0) for k in range(6)]
    his = [unit("E1.2", SWORD, 0.0, 15.0) if contact else unit("E1.2", SWORD, -75.0, 450.0),
           unit("E1.3", SWORD, -25.0, 450.0), unit("E1.10", CAV, 60.0, 420.0, men)]
    his += [unit("E1.%d" % (20 + k), SWORD, 25.0 + 50.0 * k, 450.0) for k in range(foot)]
    his += [unit("E1.%d" % (11 + k), CAV, x, z, men) for k, (x, z) in enumerate(riders)]
    units = us + his
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def tactician(logs, st, ai="defender", posture="defend"):
    t = T.Tactician(DB, log=logs.append)
    own = [u["id"] for u in st["units"] if u["side"] == "A"]
    t.phase, t.phase_since, t.plan = "hold", 0, {"intent": "x", "posture": posture}
    t.roles = {uid: ("line2" if int(uid.split(".")[1]) >= 10 else "line1") for uid in own}
    t.roles["A1.1"], t.roles["A1.9"] = "general", "hammer_right"
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    t.battle = {"ai": ai, "kind": "field"}
    return t


def run(st, t):
    t.tick = st["tick"]
    t.step(st)
    return t.last_groups


def hed(t):
    return (t.__dict__.get("_hed1") or {}).get("mode")


def n_log(lg, start):
    return sum(1 for x in lg if x.startswith(start))


MORE = 3   # his extra foot in the hysteresis scenes


def men_for(lo, hi):
    """His rider men count that puts his cavalry at lo..hi times ours (fresh tactician per probe)."""
    for men in range(150, 20, -2):
        st = scene(1, FRONT, men, foot=MORE)
        k = HED.cav_factor(tactician([], st), st)[0]
        if lo < k < hi:
            return men, k
    return None, None


print("--- 1. defender, whole-army ratio above FC3's gate, his cavalry far stronger: convex line")
lg = []
st = scene(100, FRONT)
t = tactician(lg, st)
gr = run(st, t)
pr, cr = CV.power_ratio(t, st), CH.army_ratio(t, st)
check("1a: whole-army ratio >= 1.1 (FC3 alone stays shut) and CH1b cavalry ratio <= 0.72",
      pr is not None and pr >= 1.1 and cr <= 1.0 / HED.HED1_CONVEX_R, (pr, cr))
arc = [g for g in gr if g["name"].startswith("Line 1 FC3 ")]
check("1b: HED1 convex opens FC3: FC3 mode convex, the 7 line units on the arc",
      hed(t) == "convex" and t._fc3.get("mode") == "convex" and len(arc) == 7, (hed(t), t._fc3.get("mode"), len(arc)))
check("1c: one 'HED1: convex line' log with the factor and the reason",
      n_log(lg, "HED1: convex line: his cavalry") == 1 and any("battle defender" in x for x in lg if "HED1" in x),
      [x for x in lg if "HED1" in x])
check("1d: no HED1 sectors for riders in front", t._hed1.get("sectors") == [], t._hed1.get("sectors"))
for k in range(1, 4):
    run(scene(100 + k, FRONT), t)
check("1e: stable over 3 more ticks, still one HED1 log line", hed(t) == "convex" and n_log(lg, "HED1:") == 1,
      [x for x in lg if "HED1" in x])
HED.HED1_ON = False
l0 = []
st = scene(100, FRONT)
t0 = tactician(l0, st)
gr0 = run(st, t0)
HED.HED1_ON = True
check("1f: switch off: FC3 stays shut (no FC3 groups, no HED1 line)",
      t0._fc3.get("mode") is None and not [g for g in gr0 if g["name"].startswith(("Line 1 FC3", "FC3 "))]
      and not [x for x in l0 if "HED1" in x], (t0._fc3.get("mode"), [x for x in l0 if "HED1" in x or "FC3" in x]))

print("--- 2. his riders on several sides: ring")
lr = []
st = scene(100, SIDES)
tr = tactician(lr, st)
gr = run(st, tr)
check("2a: riders left and right: HED1 ring, FC3 mode ring",
      hed(tr) == "ring" and tr._fc3.get("mode") == "ring", (hed(tr), tr._fc3.get("mode"), tr._hed1.get("sectors")))
check("2b: one 'HED1: ring' log naming both sides", n_log(lr, "HED1: ring: his riders on 2 sides (right, left)") == 1,
      [x for x in lr if "HED1" in x])
check("2c: FC3 ring groups written and the 'FC3: ring of' log",
      any(g["name"].startswith("FC3 ring") for g in gr) and n_log(lr, "FC3: ring of") == 1,
      ([g["name"] for g in gr], [x for x in lr if "FC3" in x]))
l2 = []
st = scene(100, LEFT_REAR)
t2 = tactician(l2, st)
run(st, t2)
check("2d: riders left and behind: ring (sectors left and rear)",
      hed(t2) == "ring" and t2._hed1.get("sectors") == ["rear", "left"], (hed(t2), t2._hed1.get("sectors")))

print("--- 3. attacker and posture")
la = []
st = scene(100, SIDES)
ta = tactician(la, st, ai="attacker", posture="attack")
run(st, ta)
check("3a: attacker with posture attack: no HED1 mode, no FC3 ring, no HED1 log",
      hed(ta) is None and ta._fc3.get("mode") is None and not [x for x in la if "HED1" in x],
      (hed(ta), ta._fc3.get("mode"), [x for x in la if "HED1" in x]))
lb = []
st = scene(100, FRONT)
tb = tactician(lb, st, ai="attacker", posture="hold")
run(st, tb)
check("3b: attacker holding (posture hold): convex", hed(tb) == "convex" and any("posture hold" in x for x in lb),
      (hed(tb), [x for x in lb if "HED1" in x]))
lc = []
st = scene(100, FRONT)
tc = tactician(lc, st, ai="defender", posture="attack")
gc = run(st, tc)
check("3c: defender with posture attack: HED1 convex, but FC3 bends no line while attacking and FLD7 stays off",
      hed(tc) == "convex" and tc._fc3.get("mode") is None and not [x for x in lc if x.startswith("FLD7")]
      and not [g for g in gc if g["name"].startswith("Line 1 FC3")], (hed(tc), tc._fc3.get("mode"),
                                                                        [x for x in lc if "FLD7" in x or "FC3" in x]))

print("--- 4. line 1 in melee with his foot: no reform")
ld = []
st = scene(100, SIDES, contact=True)
td = tactician(ld, st)
run(st, td)
check("4a: contact from the start: no HED1 mode, one 'in contact' line",
      hed(td) is None and n_log(ld, "HED1: line 1 in contact with his foot, no reform") == 1,
      (hed(td), [x for x in ld if "HED1" in x]))
le = []
st = scene(100, FRONT)
te = tactician(le, st)
run(st, te)
run(scene(101, SIDES, contact=True), te)
check("4b: convex, then contact while his riders reach both sides: convex kept, no ring",
      hed(te) == "convex" and n_log(le, "HED1: ring") == 0 and n_log(le, "HED1: line 1 in contact") == 1,
      (hed(te), [x for x in le if "HED1" in x]))
run(scene(102, SIDES), te)
check("4c: contact over: the ring comes", hed(te) == "ring", (hed(te), [x for x in le if "HED1" in x]))

print("--- 5. hysteresis 1.2 / 1 sector for 20 s")
men_mid, k_mid = men_for(HED.HED1_LEAVE_R + 0.03, HED.HED1_CONVEX_R - 0.03)
men_low, k_low = men_for(0.0, HED.HED1_LEAVE_R - 0.05)
check("5a: probe: rider sizes for a factor inside the band and under the leave value", men_mid and men_low,
      (men_mid, k_mid, men_low, k_low))
lh = []
st = scene(10, FRONT)
th = tactician(lh, st)
run(st, th)
for k in range(1, 26):
    run(scene(10 + k, FRONT, men_mid, foot=MORE), th)
check("5b: factor %.2f inside 1.2..1.4 for 25 s: convex kept" % (k_mid or 0), hed(th) == "convex",
      (hed(th), th._hed1.get("factor")))
for k in range(26, 45):
    run(scene(10 + k, FRONT, men_low, foot=MORE), th)
check("5c: factor under 1.2 for 18 s: still convex", hed(th) == "convex", (hed(th), th._hed1.get("factor")))
for k in range(45, 48):
    run(scene(10 + k, FRONT, men_low, foot=MORE), th)
check("5d: under 1.2 for 20 s: HED1 ends with one 'HED1: ends' log",
      hed(th) is None and n_log(lh, "HED1: ends") == 1, (hed(th), [x for x in lh if "HED1" in x]))
lg5 = []
st = scene(60, SIDES)
tg = tactician(lg5, st)
run(st, tg)
for k in range(1, 11):
    run(scene(60 + k, FRONT), tg)
run(scene(71, SIDES), tg)
for k in range(12, 30):
    run(scene(60 + k, FRONT), tg)
check("5e: ring, riders back to one side for 10 s, both sides again, then one side 18 s: ring kept",
      hed(tg) == "ring", (hed(tg), [x for x in lg5 if "HED1" in x]))
for k in range(30, 34):
    run(scene(60 + k, FRONT), tg)
check("5f: one side for 20 s: back to convex with one 'ring ends, convex line' log",
      hed(tg) == "convex" and n_log(lg5, "HED1: ring ends, convex line") == 1, (hed(tg), [x for x in lg5 if "HED1" in x]))

print("--- 6. no riders of his, errors")
ln = []
st = scene(100, [])
for u in st["units"]:
    if u["id"] == "E1.10":
        u["routing"] = True
tn = tactician(ln, st)
run(st, tn)
check("6a: no free riders of his: no HED1 mode", hed(tn) is None and tn._hed1.get("factor") == 0.0,
      (hed(tn), tn._hed1.get("factor")))
lx = []
tx = tactician(lx, scene(100, FRONT))
tx.axes = None   # breaks the sector frame
ok = HED.mode(tx, scene(100, FRONT)) is None and HED.mode(tx, scene(101, FRONT)) is None
ok2 = HED.ring(None, {"ring": False}) == {"ring": False}
check("6b: an error never raises, mode None, one 'HED1 error' line ever",
      ok and ok2 and n_log(lx, "HED1 error") == 1, lx)

if fails:
    print("RESULT hed1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT hed1: OK (0 errors)")
