"""test_twai_se2.py - SE2: one unit pushes each gallery to a ladder or tower wall piece as cover and goes with that
assault (twai_gallery.py, switch twai_gallery.SE2_ON, hook in twai_siege.SiegeAttack.step at the gallery_step call).
Scene on greek_port_a as in test_twai_se1.py: tower crews A1.2 (vehicle 1, wall piece 62) and A1.3 (vehicle 2, wall
piece 21) push slowly, ram crew A1.4 (vehicle 4), gallery vehicle 5 without a crew, waiting foot A1.5, A1.8, A1.9.
Switch off: the old behaviour (gallery_step, ATT_GAL_ON False). Needs the maps (TWAI_GAME with twai_karten) and
twai_units.json. Start: python twai_dev\\tests\\test_twai_se2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_towerwalk as _TW  # noqa: E402
_TW.TW1_ON = False   # TW1 (21.12.) sends waiting melee behind the towers; this scene checks the waiting groups
import math
import os

import twai_enginelost as SE
import twai_gallery as GAL
import twai_paths as P
import twai_siege as SG
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json"))
              if os.path.exists(p)), None)
if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  no twai_karten in %s or no twai_units.json" % KARTEN)
    raise SystemExit(1)
import twai_stadt as S  # noqa: E402

DB = T.UnitDB(UNITS)
bru = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
SPEAR, GROUND = "Rom_Hastati", 2.4
GATE_K = 65
P62, P21 = (-164.0, 18.0), (-144.0, 68.0)
A12, A13 = (-207.0, 57.0), (-180.0, 100.0)
A14, V4 = (-324.0, 125.0), (-320.0, 122.0)
G5 = (-230.0, 140.0)
ON5 = (G5[0] + 1.0, G5[1])       # a crew on the gallery stands at its v= point
S5, S8, S9 = (-270.0, 160.0), (-340.0, 200.0), (-350.0, 215.0)
START = {"A1.2": A12, "A1.3": A13}   # start of the tower crews (scene 7 starts them farther out: a long scene)


def toward(a, b, v, t):
    L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
    s = max(0.0, min(L, v * t))
    return (a[0] + (b[0] - a[0]) * s / L, a[1] + (b[1] - a[1]) * s / L)


def un(uid, x, z, men=144, width=30.0, kind="inf", typ=SPEAR, moving=False):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": moving, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": width, "idle": not moving, "alt": GROUND, "bearing": 0.0,
            "general": uid == "A1.1"}


def towers(t):
    """The tower crews push slowly (0.25 m/s) towards wall pieces 62 and 21."""
    return toward(START["A1.2"], P62, 0.25, t), toward(START["A1.3"], P21, 0.25, t)


def army(t, a15=S5, m15=False, a18=S8, extra=()):
    q2, q3 = towers(t)
    return [un("A1.1", -423, 338, 48, 21.0, "cav", "Rom_General"), un("A1.2", q2[0], q2[1], 144, 7.0),
            un("A1.3", q3[0], q3[1], 144, 7.0), un("A1.4", A14[0], A14[1], 120, 9.0),
            un("A1.5", a15[0], a15[1], moving=m15), un("A1.8", a18[0], a18[1]), un("A1.9", S9[0], S9[1]),
            un("E1.1", 136, 37, 60, 21.0, "cav", "Rom_General")] + list(extra)


def vehs(t, g5=G5, extra=None):
    q2, q3 = towers(t)
    out = {1: {"x": q2[0] + 7.0, "z": q2[1] - 7.0}, 2: {"x": q3[0] + 6.0, "z": q3[1] - 6.0},
           4: {"x": V4[0], "z": V4[1]}}
    if g5 is not None:
        out[5] = {"x": g5[0], "z": g5[1]}
    out.update(extra or {})
    return out


def mk(units, tick, veh, h=0.9):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units],
          "vehicles": {i: dict(v) for i, v in veh.items()},
          "buildings": {GATE_K: {"health": h, "owner": 1.0}}, "caps": {"zone", "skirmish", "planner", "teleport"}}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def fresh(on=True, pieces=True, extra=(), xveh=None):
    """A SiegeAttack in the assault: A1.2 crew of vehicle 1 (wall piece 62), A1.3 crew of vehicle 2 (wall piece 21)."""
    GAL.SE2_ON = on
    log = []
    ta = T.Tactician(DB, log=log.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    ta.city, ta.city_ok, ta.place_fn = bru, True, bru.place_of
    ta.step(mk(army(0, extra=extra), 1, vehs(0, extra=xveh)))
    sa = ta.siege_attack
    sa.step(mk(army(0, extra=extra), 2, vehs(0, extra=xveh)), [], set())
    sa.phase, sa.phase_t = "assault", 2
    sa.veh_crew, sa.veh_kind = {1: "A1.2", 2: "A1.3"}, {1: "tower", 2: "tower"}
    sa.kinds = {"A1.2": "tower", "A1.3": "tower", "A1.4": "ram"}
    sa.jobs = {}
    if pieces:
        sa.jobs = {"A1.2": {"what": "wall piece", "k": 62, "pos": P62, "since": 3, "start_d": 230.0},
                   "A1.3": {"what": "wall piece", "k": 21, "pos": P21, "since": 3, "start_d": 200.0}}
    else:
        sa.no_equip |= {"A1.2", "A1.3"}
    return ta, sa, log


def run(sa, t, veh, units):
    st = mk(units, t, veh)
    gr = sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())
    return {x: g for g in gr for x in g["units"]}


def se2(log, word=""):
    return [s for s in log if s.startswith("SE2:") and word in s]


def staged(g, uid):
    x = g.get(uid) or {}
    return x.get("name", "").startswith("Stage foot") and x.get("task") == "move"


def occ5(g):
    return sorted(x for x, gg in g.items() if gg.get("task") == "occupy" and gg.get("vehicle") == 5)


def to_push(sa):
    """Pick (tick 3), walk to the gallery (4-12), stand on it (13), settle, first push tick. Returns (t, groups)."""
    g = run(sa, 3, vehs(3), army(3))
    for t in range(4, 13):
        g = run(sa, t, vehs(t), army(t, toward(S5, ON5, 5.0, t - 3), True))
    for t in range(13, 14 + GAL.SE2_SETTLE_S):
        g = run(sa, t, vehs(t), army(t, ON5))
    return t, g


print("--- 1. one gallery, ladder and tower wall pieces: one unit takes it, pushes it there, holds it, goes up")
ta, sa, log = fresh(True)
g = run(sa, 3, vehs(3), army(3))
m = getattr(sa, "se2", {"cls": {}, "gal": {}})
check("vehicle 5 (no crew, never moved) is a gallery; the tower and ram vehicles 1, 2, 4 are not",
      sa.veh_kind.get(5) == "gallery" and 5 in m["gal"] and not any(m["cls"].get(i) for i in (1, 2, 4)),
      (sa.veh_kind, m["cls"]))
check("exactly one unit, the nearest waiting A1.5, gets the occupy order for vehicle 5", occ5(g) == ["A1.5"], occ5(g))
check("no escort: no Escort group, no other gallery group, A1.8 and A1.9 wait at the staging line",
      not any("Escort" in gg.get("name", "") for gg in g.values()) and staged(g, "A1.8") and staged(g, "A1.9"),
      sorted((x, gg.get("name")) for x, gg in g.items()))
check("log 'SE2: A1.5 goes to take the gallery (vehicle 5) ... wall piece 21 (one unit, no escort)'",
      any("A1.5 goes to take the gallery (vehicle 5)" in s and "wall piece 21" in s for s in se2(log)), se2(log))
for t in range(4, 13):
    g = run(sa, t, vehs(t), army(t, toward(S5, ON5, 5.0, t - 3), True))
check("walking to it: the occupy order stays, nobody else", occ5(g) == ["A1.5"] and m["gal"][5]["state"] == "take",
      (occ5(g), m["gal"][5]["state"]))
g = run(sa, 13, vehs(13), army(13, ON5))
check("standing on it (1 m from the v= point): 'holds the gallery', no order (keep), no occupy again",
      g["A1.5"]["task"] == "keep" and m["gal"][5]["state"] == "settle" and se2(log, "A1.5 holds the gallery"),
      (g.get("A1.5"), se2(log)[-2:]))
ks = []
for t in range(14, 13 + GAL.SE2_SETTLE_S):
    g = run(sa, t, vehs(t), army(t, ON5))
    ks.append(g["A1.5"]["task"])
check("no order while it settles (%d s, as the game script waits)" % GAL.SE2_SETTLE_S, set(ks) == {"keep"}, ks)
t = 13 + GAL.SE2_SETTLE_S
g = run(sa, t, vehs(t), army(t, ON5))
out = m["gal"][5].get("out")
x = g.get("A1.5") or {}
check("then a point move to %.0f m outside wall piece 21 (walk, free form), one group only" % SG.ATT_GAL_OUT_M,
      x.get("task") == "move" and out and math.hypot(x["to"][0] - out[0], x["to"][1] - out[1]) < 0.5
      and abs(math.hypot(out[0] - P21[0], out[1] - P21[1]) - SG.ATT_GAL_OUT_M) < 1.0 and x.get("run") is False
      and m["gal"][5]["k"] == 21, (x, out))
tp, tasks, p = t, [], ON5
for t in range(tp + 1, tp + 60):
    p = toward(ON5, out, 3.0, t - tp)
    g = run(sa, t, vehs(t, (p[0] + 0.5, p[1] + 0.5)), army(t, p, True))
    tasks.append(g["A1.5"]["task"])
    if m["gal"][5]["state"] == "wall":
        break
check("pushing at 3 m/s: the move order every tick, no release on the way", tasks[:-1] and set(tasks[:-1]) == {"move"}
      and not [s for s in log if "back to the staging line" in s], (tasks, se2(log)[-3:]))
check("at wall piece 21: 'stays there as cover', no order (keep)", m["gal"][5]["state"] == "wall"
      and g["A1.5"]["task"] == "keep" and se2(log, "at wall piece 21"), (m["gal"][5]["state"], g.get("A1.5")))
for t in range(t + 1, t + 21):
    g = run(sa, t, vehs(t, (p[0] + 0.5, p[1] + 0.5)), army(t, p))
check("20 s at the wall, no tower docked there yet: it still holds the gallery as cover (not Stage foot)",
      g["A1.5"]["task"] == "keep" and m["gal"][5]["uid"] == "A1.5", g.get("A1.5"))
to = SG.walk_point(bru, P21[0], P21[1]) if SG.has_walkway(bru) else P21
sa.docked[21] = {"pos": P21, "to": to, "since": t, "by": "A1.3", "sent": 0}
t += 1
g = run(sa, t, vehs(t, (p[0] + 0.5, p[1] + 0.5)), army(t, p))
check("our tower docks at wall piece 21: A1.5 leaves the gallery there and goes up with that assault (Follow)",
      (sa.follow.get("A1.5") or {}).get("k") == 21 and g["A1.5"]["name"].startswith("Follow")
      and se2(log, "goes up with the assault"), (sa.follow.get("A1.5"), g.get("A1.5"), se2(log)[-2:]))
o = []
for t in range(t + 1, t + 11):
    g = run(sa, t, vehs(t, (p[0] + 0.5, p[1] + 0.5)), army(t, p))
    o += occ5(g)
check("the gallery stays at the wall as cover: no new crew for it", not o and m["gal"][5]["state"] == "done", o)

print("--- 2. no ladder or tower wall piece: nobody takes the gallery")
ta, sa, log = fresh(True, pieces=False)
o = []
for t in range(3, 9):
    g = run(sa, t, vehs(t), army(t))
    o += occ5(g)
check("no wall piece job and nothing docked: no occupy order, log 'no ladder or tower wall piece', A1.5 waits",
      not o and se2(log, "no ladder or tower wall piece") and staged(g, "A1.5"), (o, se2(log), g.get("A1.5")))

print("--- 3. gallery destroyed on the way: the crew goes back to the staging line (SE1)")
ta, sa, log = fresh(True)
t, g = to_push(sa)
p = toward(ON5, sa.se2["gal"][5]["out"], 3.0, 3)
for t in range(t + 1, t + 4):
    g = run(sa, t, vehs(t, (p[0] + 0.5, p[1] + 0.5)), army(t, p))
for t in range(t + 1, t + SE.SE1_GONE_S + 2):
    g = run(sa, t, vehs(t, None), army(t, p))
check("vehicle 5 gone from the state for SE1_GONE_S: SE1 drop ('A1.5 lost its gallery (vehicle 5 gone ... back to the "
      "staging line'), A1.5 in no_reocc and no_equip", any("SE1: A1.5 lost its gallery (vehicle 5 gone" in s
                                                           and "back to the staging line" in s for s in log)
      and "A1.5" in sa.no_reocc and "A1.5" in sa.no_equip and se2(log, "A1.5 lost its gallery"),
      [s for s in log if "A1.5" in s][-3:])
o = []
for t in range(t + 1, t + 11):
    g = run(sa, t, vehs(t, None), army(t, p))
    o += occ5(g)
check("A1.5 goes to the staging line, the gallery gets no new crew", staged(g, "A1.5") and not o
      and sa.se2["gal"][5]["state"] == "done" and staged(g, "A1.8"), (g.get("A1.5"), o))

print("--- 4. gallery stuck on the way: released after SE1_STUCK_S out of melee")
ta, sa, log = fresh(True)
t, g = to_push(sa)
t0 = t
for t in range(t + 1, t0 + SE.SE1_STUCK_S - 1):
    g = run(sa, t, vehs(t, ON5), army(t, ON5))
ok1 = g["A1.5"]["task"] == "move" and sa.se2["gal"][5]["uid"] == "A1.5"
for t in range(t + 1, t + 4):
    g = run(sa, t, vehs(t, ON5), army(t, ON5))
check("%d s standing: still pushing; %d s: 'stands N s with its gallery, gallery destroyed or stuck (vehicle 5 still "
      "in the state', back to the staging line" % (SE.SE1_STUCK_S - 2, SE.SE1_STUCK_S), ok1 and any(
          "A1.5 stands" in s and "gallery destroyed or stuck (vehicle 5 still in the state" in s for s in log)
      and staged(g, "A1.5") and "A1.5" in sa.no_reocc, (ok1, g.get("A1.5"), [s for s in log if "A1.5" in s][-2:]))

print("--- 5. switch off: the old behaviour; towers and ram the same with the switch on and off")
ton, son, lon = fresh(True)
tof, sof, lof = fresh(False)
same, o_off, diff = True, [], []
for t in range(3, 25):
    gn = run(son, t, vehs(t), army(t))
    gf = run(sof, t, vehs(t), army(t))
    o_off += occ5(gf)
    for x in ("A1.2", "A1.3", "A1.4"):
        a, b = gn.get(x) or {}, gf.get(x) or {}
        ka = (a.get("name"), a.get("task"), a.get("building"), a.get("vehicle"), a.get("to"))
        kb = (b.get("name"), b.get("task"), b.get("building"), b.get("vehicle"), b.get("to"))
        if ka != kb:
            same = False
            diff.append((t, x, ka, kb))
check("SE2_ON False: no occupy for vehicle 5, no SE2 line, vehicle 5 no gallery, A1.5 waits (gallery_step is off)",
      not o_off and not se2(lof) and sof.veh_kind.get(5) is None and staged(gf, "A1.5"), (o_off, se2(lof)[:2]))
check("tower crews A1.2, A1.3 and ram crew A1.4: the same groups with the switch on and off (22 ticks)", same,
      diff[:3])
GAL.SE2_ON = True

print("--- 6. a wide ladder crew's vehicle and an SE1 wreck are no galleries")
V6, V7 = (-280.0, 60.0), (-300.0, 240.0)
ta, sa, log = fresh(True, extra=[un("A1.6", V6[0] + 14.0, V6[1], 120, 13.0)],
                    xveh={6: {"x": V6[0], "z": V6[1]}, 7: {"x": V7[0], "z": V7[1]}})
sa.kinds["A1.6"] = "ladder"
SE._mem(sa)["dead"][7] = V7
run(sa, 3, vehs(3, extra={6: {"x": V6[0], "z": V6[1]}, 7: {"x": V7[0], "z": V7[1]}}),
    army(3, extra=[un("A1.6", V6[0] + 14.0, V6[1], 120, 13.0)]))
check("vehicle 6 (ladder crew 13 m wide, 14 m off) and vehicle 7 (SE1 wreck) are no galleries, vehicle 5 is",
      sa.se2["cls"].get(6) is False and sa.se2["cls"].get(7) is False and sa.se2["cls"].get(5) is True,
      sa.se2["cls"])
sa.veh_kind[5] = "ram"        # update_vehicles or a test found a crew of another kind for it
g = run(sa, 4, vehs(4, extra={6: {"x": V6[0], "z": V6[1]}, 7: {"x": V7[0], "z": V7[1]}}),
        army(4, extra=[un("A1.6", V6[0] + 14.0, V6[1], 120, 13.0)]))
check("vehicle 5 shows another kind later: 'no gallery after all', its crew A1.5 gets no occupy order any more",
      sa.se2["gal"][5]["state"] == "done" and not occ5(g) and se2(log, "vehicle 5 is no gallery after all"),
      (occ5(g), se2(log)[-2:]))

print("--- 7. a crew that does not take it: one retry with another unit, never a third")
START.update({"A1.2": (-260.0, 30.0), "A1.3": (-200.0, 200.0)})   # their jobs last the whole scene
ta, sa, log = fresh(True)
seen, many = [], False
for t in range(3, 3 + 2 * (SG.ATT_REOCC_MAX_S + 2) + 4):
    g = run(sa, t, vehs(t), army(t))
    o = occ5(g)
    many = many or len(o) > 1
    if o and (not seen or seen[-1] != o[0]):
        seen.append(o[0])
check("A1.5 fails in %d s ('did not take the gallery'), then exactly one other unit (A1.8) tries"
      % SG.ATT_REOCC_MAX_S, seen[:2] == ["A1.5", "A1.8"] and not many and se2(log, "A1.5 did not take the gallery"),
      (seen, se2(log)[-3:]))
check("after %d crews: the gallery stays unused, no third unit" % GAL.SE2_TRIES, len(seen) == 2
      and sa.se2["gal"][5]["state"] == "done" and se2(log, "stays unused"), (seen, sa.se2["gal"][5]["state"]))

START.update({"A1.2": A12, "A1.3": A13})

print("--- 8. the crew left its gallery on the way: it occupies it once more")
ta, sa, log = fresh(True)
t, g = to_push(sa)
p = toward(ON5, sa.se2["gal"][5]["out"], 3.0, 3)
for t in range(t + 1, t + 4):
    g = run(sa, t, vehs(t, (p[0] + 0.5, p[1] + 0.5)), army(t, p))
q = toward(ON5, sa.se2["gal"][5]["out"], 3.0, 13)
for t in range(t + 1, t + GAL.SE2_LEFT_S + 2):
    g = run(sa, t, vehs(t, (p[0] + 0.5, p[1] + 0.5)), army(t, q))
check("%.0f m from it for %d s: 'left its gallery ... takes it again' and the occupy order for vehicle 5"
      % (math.hypot(q[0] - p[0], q[1] - p[1]), GAL.SE2_LEFT_S), occ5(g) == ["A1.5"]
      and se2(log, "A1.5 left its gallery"), (g.get("A1.5"), se2(log)[-2:]))

print("--- 9. a 30 m wide crew 15 m off the v= point (G13v), v= lines every 5 s: no false 'left its gallery'")
START.update({"A1.2": (-260.0, 30.0), "A1.3": (-200.0, 200.0)})
ta, sa, log = fresh(True)
L5 = math.hypot(S5[0] - G5[0], S5[1] - G5[1])
OFF = (G5[0] + 15.0 * (S5[0] - G5[0]) / L5, G5[1] + 15.0 * (S5[1] - G5[1]) / L5)
run(sa, 3, vehs(3), army(3))
for t in range(4, 13):
    run(sa, t, vehs(t), army(t, toward(S5, OFF, 5.0, t - 3), True))
for t in range(13, 14 + GAL.SE2_SETTLE_S):
    g = run(sa, t, vehs(t), army(t, OFF))
out, tp, st9 = sa.se2["gal"][5].get("out") or OFF, t, []
for t in range(tp + 1, tp + 150):
    c = toward(OFF, out, 1.5, t - tp)
    r = toward(OFF, out, 1.5, 5 * ((t - tp) // 5))          # the v= point of the last refresh
    g = run(sa, t, vehs(t, (G5[0] + r[0] - OFF[0], G5[1] + r[1] - OFF[1])), army(t, c, t - tp < 80))
    st9.append(sa.se2["gal"][5]["state"])
    if st9[-1] == "wall":
        break
check("it holds the gallery 15 m off, pushes it with a lagging v= point and reaches wall piece 21, no 'left its gallery'",
      se2(log, "A1.5 holds the gallery") and se2(log, "A1.5 pushes the gallery") and st9 and st9[-1] == "wall"
      and not se2(log, "left its gallery") and not [s for s in log if "back to the staging line" in s],
      (st9[-1:], se2(log)[-3:]))
START.update({"A1.2": A12, "A1.3": A13})

if fails:
    print("RESULT se2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT se2: OK (0 errors)")
