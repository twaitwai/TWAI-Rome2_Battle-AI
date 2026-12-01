"""test_twai_sk1.py - SK1: missile cavalry in the game's skirmish mode with one fire attack (twai_skirmcav.py, hooks in
twai_exec), plus the PA1 fix 18.11. for missile cavalry (no detour with keep_range_m). Synthetic states (positions in
metres, bearing 0 = facing +z). Start: python twai_dev/tests/test_twai_sk1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)

import twai_exec as X
import twai_patharound as PA
import twai_skirmcav as SK

fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, ammo=None, rng=None, moving=False, men=80, width=30.0, routing=False):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": routing, "moving": moving, "visible": True, "ammo": ammo, "general": False,
            "width": width, "hidden": False, "under_fire": False, "range": rng, "idle": False, "ctl": True,
            "spear": False}


class DB:
    """Stand-in for the tactician's unit data (st["pj2_db"]): role by unit id."""
    roles = {"A1.5": "missile_cav", "A1.6": "melee_cav"}

    def role_of(self, u):
        return self.roles.get(u["id"], "melee_inf")

    def get(self, typ):
        return {"missile": {"range": 85.0}} if typ in ("t_A1.5", "t_A1.6") else {}


FIELD = {"pa1_field": True, "phase": "battle", "caps": {"skirmish", "fire"}, "pj2_db": DB()}


def scene(tick, us, extra=None):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    st.update(FIELD if extra is None else extra)
    return st


def shoot(uid="A1.5", tgt="E1.2", **kw):
    g = {"name": "Plan: " + uid, "units": [uid], "task": "attack", "target": tgt, "run": True, "keep_range_m": 70,
         "on_target_lost": "nearest"}
    g.update(kw)
    return g


class Run:
    """Executor over ticks; mk(tick) -> units, groups(tick) -> groups. Keeps the order lines per tick."""

    def __init__(self, groups, extra=None):
        self.ex, self.extra, self.groups, self.lines, self.orders = X.Executor(), extra, None, {}, {}
        self.set(groups, 1, [])

    def set(self, groups, tick, us):
        self.groups = groups
        self.ex.set_plan({"intent": "t", "groups": groups}, scene(tick, us or BASE(tick), self.extra))

    def tick(self, t, us):
        st = scene(t, us, self.extra)
        o = self.ex.step(st)
        self.orders[t], self.lines[t] = o, self.ex.order_lines(st, o)
        return o


def BASE(t, cav=None, foe=None, ammo=8):
    """Javelin cavalry A1.5 at (0, 0), its target E1.2 at (0, 200), an enemy cavalry E1.3 far away."""
    return [cav or unit("A1.5", "cav", 0, 0, ammo=ammo, rng=85.0), foe or unit("E1.2", "inf", 0, 200, width=40),
            unit("E1.3", "cav", 600, 600)]


def mine(lines, uid="A1.5"):
    return [l for l in lines if l.startswith("o=%s," % uid)]


# --- A. arm: skirmish line first, then one fire attack, then silence
r = Run([shoot()])
o1 = r.tick(1, BASE(1))
check("tick 1: skirmish line, no attack yet (keep)", o1["A1.5"] == ("keep",) and mine(r.lines[1]) == ["o=A1.5,skirmish,1"],
      (o1["A1.5"], r.lines[1]))
o2 = r.tick(2, BASE(2))
check("tick 2: one fire attack on the group's target", o2["A1.5"] == ("attack", "E1.2", "fire") and
      mine(r.lines[2]) == ["o=A1.5,attack,E1.2,fire"], (o2["A1.5"], r.lines[2]))
check("active() True while skirmishing; status names SK1", SK.active(None, "A1.5") and
      r.ex.status["A1.5"].startswith("SK1:"), r.ex.status.get("A1.5"))
# enemy charges to 40 m (kiting reflex range 70): SK1 keeps silent; off: the old evade move
near = lambda t: BASE(t, foe=unit("E1.2", "inf", 0, 40, width=40))
for t in range(3, 6):
    r.tick(t, near(t))
check("enemy within keep_range: no evade move, no line (kiting reflex suppressed)",
      all(not mine(r.lines[t]) for t in range(3, 6)) and r.orders[5]["A1.5"] == ("keep",), [r.lines[t] for t in (3, 4, 5)])
SK.SK1_ON = False
rf = Run([shoot()])
rf.tick(1, BASE(1))
of = rf.tick(2, near(2))
SK.SK1_ON = True
check("SK1 off: the old kiting evade move and no skirmish line", of["A1.5"][0] == "move" and
      not any("skirmish" in l for l in rf.lines[1] + rf.lines[2]), (of["A1.5"], rf.lines[1], rf.lines[2]))
# standing in range for 12 s: the executor's 8 s stuck resend does not fire
for t in range(6, 18):
    r.tick(t, BASE(t, foe=unit("E1.2", "inf", 0, 60, width=40)))
check("stands 12 s with the target in range: no resend", all(not mine(r.lines[t]) for t in range(6, 18)),
      [r.lines[t] for t in range(6, 18) if mine(r.lines[t])])

# --- B. re-arm: stood still 8 s with no enemy in range, target gone, new task target
r = Run([shoot()])
for t in range(1, 3):
    r.tick(t, BASE(t))
far = lambda t: BASE(t, foe=unit("E1.2", "inf", 0, 300, width=40))   # 300 m: out of its 85 m range
for t in range(3, 10):
    r.tick(t, far(t))
check("stood still 7 s out of range: still no new order", all(not mine(r.lines[t]) for t in range(3, 10)),
      [r.lines[t] for t in range(3, 10)])
for t in range(10, 13):
    r.tick(t, far(t))
sent = [t for t in range(10, 13) if mine(r.lines[t])]
check("stood still 8 s, no enemy in range: exactly one new fire attack", len(sent) == 1 and
      mine(r.lines[sent[0]]) == ["o=A1.5,attack,E1.2,fire"], [r.lines[t] for t in range(10, 13)])
rt = lambda t: BASE(t, foe=unit("E1.2", "inf", 0, 200, width=40, routing=True)) + [unit("E1.4", "inf", 50, 150)]
r.tick(13, rt(13))
r.tick(14, rt(14))
check("target routs: one fire attack on the nearest other enemy, then silence",
      mine(r.lines[13]) == ["o=A1.5,attack,E1.4,fire"] and not mine(r.lines[14]), (r.lines[13], r.lines[14]))
r.set([shoot(tgt="E1.3")], 15, BASE(15))
r.tick(15, BASE(15))
check("the group gets a new task target: one fire attack on it", mine(r.lines[15]) == ["o=A1.5,attack,E1.3,fire"],
      r.lines[15])

# --- C. hand back: ammo spent, a charge, another task (after SK1_LOSE_S), release()
r = Run([shoot()])
for t in range(1, 4):
    r.tick(t, BASE(t))
o = r.tick(4, BASE(4, ammo=0))
check("ammunition spent: skirmish off at once and the normal order again", "o=A1.5,skirmish,0" in r.lines[4] and
      o["A1.5"][0] != "keep" and not SK.active(None, "A1.5"), (o["A1.5"], r.lines[4]))
r = Run([shoot()])
for t in range(1, 4):
    r.tick(t, BASE(t))
r.set([shoot(keep_range_m=None, melee=True)], 4, BASE(4))
o = r.tick(4, BASE(4))
check("the group becomes a melee charge: skirmish off at once, the charge goes out",
      "o=A1.5,skirmish,0" in r.lines[4] and o["A1.5"] == ("attack", "E1.2", "melee"), (o["A1.5"], r.lines[4]))
r = Run([shoot()])
for t in range(1, 4):
    r.tick(t, BASE(t))
r.set([{"name": "M", "units": ["A1.5"], "task": "move", "shape": "free", "run": True, "to": [0, -100],
        "positions": [{"unit": "A1.5", "x": 0, "z": -100}]}], 4, BASE(4))
for t in range(4, 4 + SK.SK1_LOSE_S):
    r.tick(t, BASE(t))
offt = [t for t in range(4, 4 + SK.SK1_LOSE_S) if "o=A1.5,skirmish,0" in r.lines[t]]
check("another task: the move goes out at once, skirmish off only after SK1_LOSE_S s",
      r.orders[4]["A1.5"][0] == "move" and offt == [3 + SK.SK1_LOSE_S], (r.orders[4]["A1.5"], offt))
r = Run([shoot()])
for t in range(1, 4):
    r.tick(t, BASE(t))
ok = SK.release(None, "A1.5")
o = r.tick(4, BASE(4, foe=unit("E1.2", "inf", 0, 40, width=40)))
o5 = r.tick(5, BASE(5, foe=unit("E1.2", "inf", 0, 40, width=40)))
check("release(): skirmish off, inactive, the normal code commands again (kiting move)", ok and
      "o=A1.5,skirmish,0" in r.lines[4] and not SK.active(None, "A1.5") and o5["A1.5"][0] == "move",
      (ok, r.lines[4], o5["A1.5"]))

# --- D. who: role, general, R2 hopeless, caps, siege and deployment
r = Run([shoot("A1.5", keep_range_m=None), shoot("A1.6", keep_range_m=None)])
mk = lambda t: BASE(t) + [unit("A1.6", "cav", 40, 0, ammo=4, rng=85.0)]
r.tick(1, mk(1))
check("role missile_cav in a throwing attack (PJ1 fire) skirmishes; melee cav with javelins (charge) does not",
      "o=A1.5,skirmish,1" in r.lines[1] and not any(l.startswith("o=A1.6,skirmish") for l in r.lines[1]), r.lines[1])
gen = dict(unit("A1.5", "cav", 0, 0, ammo=8, rng=85.0), general=True)
r = Run([shoot(name="Hopeless cav A1.5")])
r.tick(1, BASE(1))
r2 = Run([shoot()])
r2.tick(1, BASE(1, cav=gen))
check("R2 hopeless group and the general: no SK1", not any("skirmish" in l for l in r.lines[1] + r2.lines[1]),
      (r.lines[1], r2.lines[1]))
nocap = dict(FIELD, caps={"fire"})
siege = {"phase": "battle", "caps": {"skirmish"}, "pj2_db": DB()}
dep = dict(FIELD, phase="deploy")
res = []
for ext in (nocap, siege, dep):
    rr = Run([shoot()], extra=ext)
    rr.tick(1, BASE(1))
    res.append(rr.tick(2, near(2))["A1.5"])
check("no skirmish cap, siege (no field flag), deployment: old orders (kiting move), no SK1",
      all(x[0] == "move" for x in res), res)

# --- E. PA1 fix 18.11.: missile cavalry with keep_range_m is not detoured round an own unit, a charge still is
SK.SK1_ON = False
blk = lambda t: BASE(t) + [unit("A1.3", "inf", 0, 130, width=40)]   # 70 m from E1.2
r = Run([shoot()])
o_kr = r.tick(1, blk(1))
r = Run([shoot(keep_range_m=None, melee=True)])
o_ch = r.tick(1, blk(1))
SK.SK1_ON = True
check("PA1: keep_range javelin cavalry attacks straight (fire), a melee charge goes round the own unit",
      o_kr["A1.5"] == ("attack", "E1.2", "fire") and o_ch["A1.5"][0] == "move", (o_kr["A1.5"], o_ch["A1.5"]))
r = Run([shoot()])
r.tick(1, BASE(1, cav=unit("A1.5", "cav", 0, 0, ammo=8, rng=None)))
check("no range in the state: the range from the unit data (pj2_db), SK1 arms; switches on by default",
      "o=A1.5,skirmish,1" in r.lines[1] and SK.SK1_ON is True and PA.PA1_CROSS_M == 90.0, r.lines[1])

# --- F. R2 fix 18.11.: tac.extra_lines (hopeless_cav's skirmish line) reach the bridge in field battles, once
import os  # noqa: E402
import twai_tactics as T  # noqa: E402
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
tac = T.Tactician(T.UnitDB(os.path.join(MOD_CODE, "twai_units.json")))
tac.anchor, tac.face, tac.plan = (0.0, -40.0), (0.0, 300.0), {"intent": "x", "posture": "defend"}
tac.roles, tac.phase, tac.phase_since, tac.game_dir = {"A1.2": "line1"}, "battle", 0, None
tac.gabil.avail, tac.gabil.known = {}, True
fu = lambda: [dict(unit("A1.2", "inf", 0, 0), type="Rom_Hastati_Early_Allied"),
              dict(unit("E1.1", "inf", 0, 300), type="Rom_Hastati_Early_Allied")]
tac.extra_lines.append("o=A1.2,skirmish,1")
_, ab1 = tac.step(scene(5, fu(), extra={"caps": {"skirmish"}}))
_, ab2 = tac.step(scene(6, fu(), extra={"caps": {"skirmish"}}))
check("R2 fix: an extra line goes out with the field abilities once, then it is drained",
      ab1.count("o=A1.2,skirmish,1") == 1 and "o=A1.2,skirmish,1" not in ab2 and tac.extra_lines == [], (ab1, ab2))
r = Run([shoot()])
for t in range(1, 4):
    r.tick(t, BASE(t))
r.set([{"name": "Hopeless cav A1.5", "units": ["A1.5"], "task": "move", "shape": "free", "run": True, "to": [0, -100],
        "positions": [{"unit": "A1.5", "x": 0, "z": -100}]}], 4, BASE(4))
for t in range(4, 9):
    r.tick(t, BASE(t))
check("SK1 hands a unit to R2 hopeless without a skirmish off line (R2 keeps skirmish on), never twice",
      not any("skirmish" in l for t in range(4, 9) for l in r.lines[t]) and not SK.active(None, "A1.5") and
      not any("skirmish" in l for l in tac.extra_lines), [r.lines[t] for t in range(4, 9)])

print("\n%d checks, %d failed" % (count[0], len(fails)))
raise SystemExit(len(fails))
