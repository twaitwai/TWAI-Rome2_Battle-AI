"""test_twai_cn1.py - CN1, MWD1, LSF1 (owner game test 20261221_171647): a take-over unit at its tower gets a short push,
missiles stand wide with their rank depth, missiles outside the walls in loose formation (bridge o=ID,loose = change_formation_spacing).
Start: python twai_dev\\tests\\test_twai_cn1.py"""
import _twaipath  # noqa: F401,E402
import os

import twai_crewnudge as CN
import twai_misswide as MW
import twai_missloose as LS
import twai_galdrop as GD

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Tac:
    def __init__(self):
        self.logs = []
        self.db = {"xbow": {"men": 130, "rank_depth": 3, "spacing": [1.8, 1.8]}, "nodata": {}}
        self.city = City()
        self.caps = {"loose", "drop"}
        self.units = []

    def log(self, s):
        self.logs.append(s)

    def cap(self, k):
        return k in self.caps

    def own(self, st):
        return self.units

    def eff_role(self, u):
        return "missile_inf" if u.get("kind") == "ranged" else "infantry"

    def elevated(self, u):
        return u.get("up", False)


class City:
    def is_inside(self, x, z):
        return x < 0


class SA:
    def __init__(self):
        self.tac = Tac()
        self.veh_job = {2: {"what": "wall piece", "k": 28077, "pos": (52.0, -462.0)}}
        self.sector = {"docks": [({"k": 1, "pos": (40.0, -400.0)}, None)]}


# ---------------------------------------------------------------- CN1
sa = SA()
r = {"i": 2, "since": 80}
veh = {2: {"x": 252.0, "z": -462.0}}
u = {"id": "A1.2", "x": 265.0, "z": -464.0, "moving": False, "width": 35.0}
gs = []
add = lambda g, why: gs.append(g)  # noqa: E731
got = [CN.step(sa, {"tick": t, "vehicles": veh}, u, r, add) for t in range(90, 96)]
check("1 owner test: A1.2 stands 13 m from tower 2, wide: no push in its first CN1_WAIT_S", not any(got) and not gs, got)
h = CN.step(sa, {"tick": 96, "vehicles": veh}, u, r, add)
check("2 after CN1_WAIT_S standing at the tower: a move order (no occupy) this tick", h and gs and gs[-1]["task"] == "move", gs)
p = gs[-1]["to"]
check("3 ... 12 m from the tower towards the old crew's wall piece", abs(p[0] - 240.0) < 0.2 and abs(p[1] + 462.0) < 0.2, p)
check("4 ... walk, free form (a point move for an engine crew)", gs[-1]["run"] is False and gs[-1]["free_form"], gs[-1])
check("5 ... one log line CN1", sum(1 for s in sa.tac.logs if s.startswith("CN1: ")) == 1, sa.tac.logs)
check("6 the push lasts CN1_PUSH_S ticks, the vehicle line may be missing (v= every 5 ticks)",
      CN.step(sa, {"tick": 97}, u, r, add) and CN.step(sa, {"tick": 98}, u, r, add) and not CN.step(sa, {"tick": 99}, u, r, add))
u2 = dict(u, moving=True)
r2 = {"i": 2, "since": 80}
check("7 a moving unit (still walking to the tower) gets no push",
      not any(CN.step(sa, {"tick": t, "vehicles": veh}, u2, r2, add) for t in range(100, 120)))
far = dict(u, x=330.0)
r3 = {"i": 2, "since": 80}
check("8 a unit 78 m from the tower gets no push",
      not any(CN.step(sa, {"tick": t, "vehicles": veh}, far, r3, add) for t in range(100, 120)))
r4 = {"i": 2, "since": 80}
n = sum(1 for t in range(100, 400) if CN.step(sa, {"tick": t, "vehicles": veh}, u, r4, add) and r4.get("cn1_push") == t)
check("9 at most CN1_TRIES pushes per take-over", n == CN.CN1_TRIES, n)
sa2 = SA()
sa2.veh_job = {}
gs2 = []
r5 = {"i": 2, "since": 80}
for t in range(100, 108):
    CN.step(sa2, {"tick": t, "vehicles": veh}, u, r5, lambda g, why: gs2.append(g))
check("10 no job of the old crew (missiles, MSC1): the push goes towards the nearest docking piece",
      gs2 and gs2[-1]["to"][0] < 252.0 and gs2[-1]["to"][1] > -462.0, gs2[-1:] if gs2 else gs2)
CN.CN1_ON = False
check("11 switch CN1_ON off: no push", not CN.step(SA(), {"tick": 500, "vehicles": veh}, u, {"i": 2, "cn1_near": 0}, add))
CN.CN1_ON = True

# ---------------------------------------------------------------- MWD1
sa = SA()
xb = {"id": "A1.7", "type": "xbow", "men": 129, "kind": "ranged", "x": 300.0, "z": -400.0}
g = {"name": "Missiles A1.7", "units": ["A1.7"], "task": "move", "to": [290.0, -404.0], "face": [42.0, -405.0]}
gi = {"name": "Missiles A1.8", "units": ["A1.8"], "task": "move", "to": [-20.0, -404.0], "face": [42.0, -405.0]}
ga = {"name": "Missiles A1.9", "units": ["A1.9"], "task": "attack", "target": "E1.2"}
gf = {"name": "Tower walk A1.2", "units": ["A1.2"], "task": "move", "to": [290.0, -404.0], "face": [0, 0]}
st = {"by_id": {"A1.7": xb, "A1.8": dict(xb, id="A1.8"), "A1.9": dict(xb, id="A1.9"), "A1.2": dict(xb, id="A1.2")}}
MW.widen(sa, st, [g, gi, ga, gf])
check("12 owner test: a crossbow unit of 129 men, rank depth 3, spacing 1.8 m: 77.4 m wide (3 ranks)",
      g.get("width") == 77.4, g.get("width"))
check("13 inside the walls, an attack and a non-missile group get no width",
      "width" not in gi and "width" not in ga and "width" not in gf, (gi, ga, gf))
check("14 no rank depth in the data: MWD1_RANKS ranks", MW.width(sa.tac, {"type": "nodata", "men": 120}) == 45.0,
      MW.width(sa.tac, {"type": "nodata", "men": 120}))
MW.MWD1_ON = False
g2 = dict(g)
g2.pop("width")
MW.widen(sa, st, [g2])
check("15 switch MWD1_ON off: no width", "width" not in g2)
MW.MWD1_ON = True

# ---------------------------------------------------------------- LSF1
sa = SA()
sa.tac.units = [xb, dict(xb, id="A1.8", x=-30.0), {"id": "A1.2", "kind": "inf", "x": 300.0, "z": 0.0},
                {"id": "A1.12", "kind": "cav", "x": 300.0, "z": 0.0}]
LS.step(sa, {"tick": 100})
ln = GD._mem(sa)["lines"]
check("16 owner: missiles outside the walls loose (o=ID,loose,1), inside close (0), no foot or riders",
      sorted(ln) == ["o=A1.7,loose,1", "o=A1.8,loose,0"], ln)
GD._mem(sa)["lines"] = []
LS.step(sa, {"tick": 110})
check("17 the same value is not sent again before LSF1_REPEAT_S", GD._mem(sa)["lines"] == [], GD._mem(sa)["lines"])
LS.step(sa, {"tick": 100 + LS.LSF1_REPEAT_S})
check("18 ... and again after LSF1_REPEAT_S (the call sets, it does not toggle)",
      sorted(GD._mem(sa)["lines"]) == ["o=A1.7,loose,1", "o=A1.8,loose,0"], GD._mem(sa)["lines"])
sb = SA()
sb.tac.units = sa.tac.units
sb.tac.caps = {"drop"}
LS.step(sb, {"tick": 100})
check("19 without cap loose (old bridge, or the guard switched it off): no line", GD._mem(sb)["lines"] == [])
sc = SA()
sc.veh_crew = {2: "A1.7"}
sc.tac.units = [dict(xb), dict(xb, id="A1.8", width=7.0)]
LS.step(sc, {"tick": 100})
check("19b owner 21.12.b: a missile unit with a tower (crew, or narrow) gets no loose line", GD._mem(sc)["lines"] == [],
      GD._mem(sc)["lines"])
sc.veh_crew = {}
sc.tac.units = [dict(xb), dict(xb, id="A1.8", width=66.0)]
LS.step(sc, {"tick": 101})
check("19c ... once it dropped its tower (MSC1) it gets loose 1 outside at once",
      sorted(GD._mem(sc)["lines"]) == ["o=A1.7,loose,1", "o=A1.8,loose,1"], GD._mem(sc)["lines"])

# ---------------------------------------------------------------- hooks and the bridge
src_s = open(os.path.join(MOD_CODE, "twai_siege.py"), encoding="utf-8").read()
src_e = open(os.path.join(MOD_CODE, "twai_enginelost.py"), encoding="utf-8").read()
check("20 hooks: CN1 before the occupy group, MWD1 and LSF1 before return groups, the taker within ATT_VEH_CREW_M, "
      "no crew or narrow unit as a taker, SE1 gives a game AI job SE1_GAME_STUCK_S",
      '__import__("twai_crewnudge").step(self, st, u, r, add)' in src_s
      and '__import__("twai_misswide").widen(self, st, groups)' in src_s
      and '__import__("twai_missloose").step(self, st)' in src_s
      and 'u["id"] not in self.veh_crew.values() and (u.get("width") or 99) >= EQUIP_WIDTH_M' in src_s
      and '<= ATT_VEH_CREW_M and (u.get("width") or 99) < EQUIP_WIDTH_M:' in src_s
      and 'SE1_GAME_STUCK_S if j.get("game") else SE1_STUCK_S' in src_e)
lua = open(os.path.join(MOD_CODE, "twai_battle4f.lua"), encoding="utf-8", errors="replace").read()
check("21 bridge: kind loose under the crash guard, o=ID,loose calls loose_formation, cap loose after the others",
      'NEW_KINDS[#NEW_KINDS + 1] = "loose"' in lua and 'elseif cmd == "loose" then' in lua
      and 'function() uc:change_behaviour_active("change_formation_spacing", f[3] ~= "0") end)' in lua
      and 'if not newk.loose.off then on[#on + 1] = "loose" end' in lua and 'k ~= "loose"' in lua
      and "2026-12-21f LSF1 fix" in lua)
check("21b fix 21.12.b (session 20261221_182558: a land unit has no loose_formation, the guard switched it off): the "
      "old call is gone, the first calls log is_behaviour_active", "uc:loose_formation(f[3]" not in lua
      and 'safe_call(lu, "is_behaviour_active", "change_formation_spacing")' in lua)
try:
    from lupa.lua51 import LuaRuntime
    res = LuaRuntime().execute('local s = ...; local f, e = loadstring(s); return f and "ok" or e', lua)
    check("22 lupa (Lua 5.1): the bridge compiles", res == "ok", res)
except ImportError:
    print("SKIP  22 lupa missing: compile check skipped")

print("RESULT cn1: %s (%d checks, %d failures)" % ("OK" if not fails else "FAIL", 25, len(fails)))
raise SystemExit(len(fails))
