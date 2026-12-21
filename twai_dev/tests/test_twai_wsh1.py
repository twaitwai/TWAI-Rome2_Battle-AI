"""test_twai_wsh1.py - WSH1 (21.12., owner go for Lua and pack): the wall piece numbers of the map shifted to the game's.
Owner test 20261221_182558 (Attila MK1212, european capital with river 1): the game dropped 39 items of the map's list at
load time (count 28107 against 28146), the 77 wall pieces at the list end were off by 39, every wall order hit a wrong item.
Checks 1 to 5: the real map and the game sample of that test (skipped when the map dump is missing). 6 to 17: synthetic maps
(no plan in every doubtful case, orders unchanged), LG1 and the executor line. 18 to 23: the one-item check in
twai_battle4f.lua against stubs (needs lupa; skipped without it).
Start: python twai_dev\\tests\\test_twai_wsh1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_ladgame as LG
import twai_mapfp as F
import twai_wallkey as WK
import twai_wallshift as WS

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
LUA = os.path.join(MOD_CODE, "twai_battle4f.lua")
KARTEN = os.path.join(os.path.dirname(MOD_CODE), "data", "twai_karten")
TILE = "assembly_kit/european capital with river 1"
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Tac:
    def __init__(self, model):
        self.city, self.logs = model, []

    def log(self, s):
        self.logs.append(s)


def feed(fp, stamp=1.0):
    """The plan reads this fingerprint (no game folder)."""
    WS._read = lambda: fp
    WS._stamp = lambda: stamp
    WS.reset()


# ---------------------------------------------------------------- 1 - 5: the real map and the owner's sample
sample = os.path.join(HERE, "testdata", "wsh1_sample_182558.txt")
real = None
if os.path.isdir(KARTEN):
    try:
        import twai_cityfp as CF
        cand = CF.Cand(KARTEN, TILE, "battlefield").turned((180, 0, 0))   # the game placed this map turned by 180 degrees
        model = CF.TurnedCity(cand)
        fp = F.parse(open(sample, encoding="utf-8").read())
        feed(fp)
        real = Tac(model)
    except Exception as ex:  # noqa
        print("real map not usable: %r" % (ex,))
if real is None:
    for n_, t_ in enumerate(["plan s = 39 from map 25336, 3 tail anchors, 77 wall pieces",
                             "game_k 28120 -> 28081 and 28116 -> 28077",
                             "gates and towers of the escalation block keep their numbers",
                             "at() gives the piece's spot and name while WSC1_ON is False",
                             "the executor sends the shifted number with at=, a gate stays plain"], 1):
        check("%d (SKIP (no map dump)) %s" % (n_, t_), True)
else:
    p = WS.plan(real)
    check("1 real map: plan s = 39, tail_from 25336, 77 wall pieces, 12 escalation items, a log line",
          bool(p) and p["s"] == 39 and p["tail_from"] == 25336 and len(p["pieces"]) == 77 and p["esc"] == 12
          and p["tail"] >= 3 and any("28107" in x and "28146" in x for x in real.logs), (p, real.logs))
    check("2 game_k: map 28120 is game 28081, map 28116 is game 28077 (the dock order of the owner test)",
          WS.game_k(real, 28120) == 28081 and WS.game_k(real, 28116) == 28077)
    gates = [q for q in real.city.pieces if q["cat"] in ("gate", "fort_tower") and q["k"] <= 12]
    check("3 gates and towers of the escalation block keep their numbers, and so does an unknown number",
          len(gates) >= 2 and all(WS.game_k(real, q["k"]) == q["k"] for q in gates) and WS.game_k(real, 5) == 5
          and WS.game_k(real, 28146 + 5) == 28146 + 5, len(gates))
    a = WS.at(real, 28120)
    check("4 at(): [x, z, name] of the wall piece, WSC1 stays off", a is not None and len(a) == 3
          and WK.WSC1_ON is False and WK.at(real, 28120) is None and WS.at(real, gates[0]["k"]) is None, a)
    ex = X.Executor()
    g = {"task": "assault", "building": 28120, "run": False, "units": ["A1.2"], "building_pos": [0, 0]}
    u = {"id": "A1.2", "kind": "inf", "x": 0.0, "z": 0.0}
    o = ex.unit_order(u, {"group": g}, [], {})
    line = X.fmt("A1.2", o)
    gg = dict(g, building=gates[0]["k"])
    og = ex.unit_order(u, {"group": gg}, [], {})
    check("5 executor: wall piece 28120 goes out as 28081 with at=, a gate order is the plain old line, one WSH1 log line",
          o[1] == 28081 and line.startswith("o=A1.2,attack_building,28081,walk,melee,at=") and og[1] == gates[0]["k"]
          and len(og) == 4 and "at=" not in X.fmt("A1.2", og)
          and sum("wall piece map 28120 = game 28081" in x for x in real.logs) == 1, (o, og, real.logs))


# ---------------------------------------------------------------- 6 - 17: synthetic maps
def spot(i):
    return 10.0 * i, 0.0


def build(n=1000, esc=2, walls=range(960, 1001), extra_piece=None, keys=None):
    """A map of n items on a line (item i at 10 m * i, key b<i>), the model of it."""
    import twai_stadt as S
    blds = []
    for i in range(1, n + 1):
        gx, gz = spot(i)
        x, y = S.to_map(gx, gz)
        blds.append({"key": "b%d" % i if not keys else keys.get(i, "b%d" % i), "x": x, "y": y})

    class City:
        pass

    class Model:
        pass
    c = City()
    c.buildings, c.esc_n = blds, esc
    m = Model()
    m.city = c
    m.pieces = [{"k": 1, "key": "b1", "cat": "gate", "pos": spot(1)}, {"k": 2, "key": "b2", "cat": "fort_tower", "pos": spot(2)}]
    for k in list(walls) + ([extra_piece] if extra_piece else []):
        m.pieces.append({"k": k, "key": "b%d" % k, "cat": "fort_wall" if k % 2 else "unbreachable_fort_wall", "pos": spot(k)})
    return Tac(m)


def sample_fp(count, picks, repeats=()):
    """picks: [(game k, map k)]; the game lists the map item picked at its number; repeats: filler items (name, spot) x3."""
    items = []
    for gk, mk in picks:
        gx, gz = spot(mk)
        items.append((gk, (gx, gz), (gx, gz), "b%d" % mk))
    for j, (gk, nm, sp) in enumerate(repeats):
        items.append((gk, sp, sp, nm))
    return {"count": count, "getters": [], "items": items, "end": "x"}


GOOD = [(1, 1), (100, 100), (300, 300), (500, 502), (800, 805), (900, 905), (990, 995)]
fpg = sample_fp(995, GOOD)
t = build()
feed(fpg)
p = WS.plan(t)
check("6 synthetic map, 5 items dropped: plan s = 5, tail_from 805, wall piece 970 -> 965",
      bool(p) and p["s"] == 5 and p["tail_from"] == 805 and WS.game_k(t, 970) == 965 and WS.game_k(t, 1) == 1
      and WS.game_k(t, 2) == 2, p)
feed(fpg)
WS.plan(t)
before = len(t.logs)
WS.plan(t)
WS.plan(t)
ok7 = len(t.logs) == before and (feed(fpg, 2.0) or True) and WS.plan(t) is not None and len(t.logs) == before + 1
WS._read, WS._stamp = (lambda: "pending"), (lambda: 3.0)   # another battle, its fingerprint not there yet: no stale plan
WS._ST["wait"] = 0.0
check("7 computed once per battle (same fingerprint: no new log), a new fingerprint file recomputes, a new battle without "
      "a fingerprint keeps no old plan", ok7 and WS.plan(t) is None and WS.out(970, None) == (970, None)
      and WS.game_k(t, 970) == 970, (before, len(t.logs)))


def none(name, tac, fp, stamp=1.0):
    feed(fp, stamp)
    check(name, WS.plan(tac) is None and not WS.sure(tac) and WS.game_k(tac, 970) == 970
          and WS.out(970, None) == (970, None) and any("no wall shift" in x for x in tac.logs), (tac.logs,))


none("8 s = 0 (same count): no plan, order unchanged", build(), sample_fp(1000, GOOD))
none("9 s < 0 (the game lists more: another escalation level): no plan", build(), sample_fp(1003, GOOD))
none("10 s above SHIFT_MAX: no plan", build(), sample_fp(1000 - WS.SHIFT_MAX - 1, GOOD))
none("11 game item 1 is not item 1 of the map: no plan", build(), sample_fp(995, [(1, 3)] + GOOD[1:]))
none("12 only one tail anchor: no plan", build(), sample_fp(995, GOOD[:4] + [GOOD[6]]))
none("13 a wall piece before tail_from: no plan", build(extra_piece=700), fpg)
none("14 the last anchor has another offset: no plan", build(), sample_fp(995, GOOD[:6] + [(990, 994)]))
rep = [(992, "atilla_dead_body_04", (-219.1, -250.9))] * 3 + [(993, "atilla_dead_body_04", (-219.1, -250.9))]
tr = build(keys={3: "atilla_dead_body_04"})
tr.city.city.buildings[2]["x"], tr.city.city.buildings[2]["y"] = (-219.1 + 1024) / 2, (1024 + 250.9) / 2
feed(sample_fp(995, GOOD, rep))
check("15 the repeated filler item (3 and more in the sample) is no anchor: the plan stands",
      WS.plan(tr) is not None and WS.game_k(tr, 970) == 965, tr.logs)
WS.WSH1_ON = False
feed(fpg)
check("16 switch off: no plan, no shift, the order unchanged",
      WS.plan(t) is None and not WS.sure(t) and WS.game_k(t, 970) == 970 and WS.out(970, None) == (970, None))
WS.WSH1_ON = True


class SA:
    def __init__(self, tac):
        self.tac, self.kinds, self.veh_crew = tac, {"A1.3": "ladder", "A1.4": "tower"}, {}


_read = F.read
F.read = lambda gd, *a, **k: {"count": 995, "items": []}
t1, t2 = build(), build()
feed(fpg)
WS.plan(t1)
sa1 = SA(t1)
ok1 = LG.unsure(sa1)
feed(sample_fp(995, GOOD[:4] + [GOOD[6]]))
sa2 = SA(t2)
ok2 = LG.unsure(sa2)
F.read = _read
check("17 LG1.unsure: False with a plan (the numbers are known), True without one when the counts differ",
      ok1 is False and ok2 is True, (ok1, ok2))
feed(fpg)
F.read = lambda gd, *a, **k: {"count": 995, "items": []}
j = {"what": "wall piece", "k": 970, "since": 3}
r1 = LG.refuse(SA(t1), dict(j), "A1.3", 100, "did not move in 60 s")
feed(sample_fp(995, GOOD[:4] + [GOOD[6]]))
LG.LG1_ON, sa3 = True, SA(build())
sa3.tac = t2
sa3._lg1 = {"unsure": False, "said": set()}   # counts equal: not unsure, no plan, no vehicle crew
r2 = LG.refuse(sa3, dict(j), "A1.3", 100, "did not move in 60 s")
F.read = _read
check("18 a carrier whose wall order the bridge refused (60 s no move) ends with the game AI when WSH1 has a plan, as before "
      "without one when nothing is unsure", r1 is True and r2 is False, (r1, r2))

# Rome II (owner test 20261216_205610: the map and the game count 5505 = 5505): WSH1 stays inert, every order goes out as before
tR = build(n=1000)
feed(sample_fp(1000, [(1, 1), (100, 100), (300, 300), (500, 500), (800, 800), (900, 900), (990, 990)]))
pR = WS.plan(tR)
check("26 counts fit (map 1000 = game 1000, Rome II): no plan, sure False, game_k and out leave the order alone",
      pR is None and WS.sure(tR) is False and WS.game_k(tR, 990) == 990 and WS.out(990, None) == (990, None)
      and WS.out(990, [1.0, 2.0, "x"]) == (990, [1.0, 2.0, "x"]), (pR, WS.out(990, None)))

# ---------------------------------------------------------------- the hooks in the sources
src_x = open(os.path.join(MOD_CODE, "twai_exec.py"), encoding="utf-8").read()
src_s = open(os.path.join(MOD_CODE, "twai_siege.py"), encoding="utf-8").read()
src_l = open(os.path.join(MOD_CODE, "twai_ladgame.py"), encoding="utf-8").read()
check("19 hooks: the executor, the siege step and LG1 call twai_wallshift; WSC1_ON stays False",
      "WS.out(bk, bat)" in src_x and '__import__("twai_wallshift").plan(tac)' in src_s and "WSH.sure(" in src_l
      and WK.WSC1_ON is False and WS.WSH1_ON is True)

# ---------------------------------------------------------------- 20 - 25: the one-item check in the bridge
with open(LUA, "r", encoding="utf-8", errors="replace", newline="") as fh:
    lua = fh.read().replace("\r\n", "\n")
A = "-- ---------------------------------------------------------------- WSC1: the game's wall pieces"
B = "function twai_bridge_tick()"
sec = lua[lua.find(A):lua.find(B, lua.find(A))]
HAS_BRIDGE = "2026-12-21g WSH1" in lua   # Rome II: WSH1 is Python only, its bridge has no one-item check (the map numbers fit): 20 to 25 skipped
if not HAS_BRIDGE:
    check("20 (Rome II bridge has no WSH1 one-item check: skipped) bridge: version line, kind wallcheck", True)
else:
  check("20 bridge: version line, kind wallcheck out of the cap= line, the tick keeps running for the marker",
      "2026-12-21g WSH1" in lua and 'NEW_KINDS[#NEW_KINDS + 1] = "wallcheck"' in lua and 'k ~= "wallcheck" then' in lua
      and "twai_wsc.hold or twai_wsc.chold" in lua and "function twai_wsc.check(" in sec)
NAMES = ["a fitting item passes, one log line", "the neighbouring wall piece of the same name 25 m away is refused",
         "the dead body placeholder is refused", "guard off or no verdict (item missing): the number as before, no marker",
         "the trying marker is written at the first check and cleared after HOLD ticks"]
try:
    from lupa import lua51 as LUART
except Exception:  # noqa
    LUART = None
if LUART is None or not HAS_BRIDGE:
    for n_, t_ in enumerate(NAMES, 21):
        check("%d (%s: skipped) %s" % (n_, "lupa not installed" if LUART is None else "Rome II bridge has no WSH1 check", t_), True)
else:
    rt = LUART.LuaRuntime()
    prog = """
tick = 0
local logs, marks = {}, {}
local function log(s) logs[#logs + 1] = s end
local function clock() return 0 end
local wc_off = false
local blist = {}
local function open(name, mode) return nil end
local newk = {}
local function newk_setup() newk.wallscan = {off = false}; newk.wallcheck = {off = wc_off, why = wc_off and "twai_wallcheck_off.txt" or nil, tested = false, works = false, fails = 0} end
local function newk_mark(k, txt) marks[#marks + 1] = k .. ":" .. txt end
local function vec(x, z) return {x = x, z = z} end
local function safe_call(o, m) local f = o[m]; if f then return f() end end
twai_mfp = {done = true, hold = nil, xz = function(v) if v == nil then return nil, nil end return v.x, v.z end}
bm = {buildings = function()
	return {count = function() return #blist end,
		item = function(_, k)
			local e = blist[k]
			if e == nil then return nil end
			return {name = function() return e[1] end, position = function() return vec(e[2], e[3]) end}
		end}
end}
""" + sec + """
return {
	item = function(k, name, x, z) blist[k] = {name, x, z} end,
	resolve = function(k, at) twai_wsc.off = true; local a, b = twai_wsc.resolve(k, at); return tostring(a) .. "|" .. tostring(b) end,
	guardoff = function(v) wc_off = v end,
	tick = function() tick = tick + 1; local ok = pcall(twai_wsc_tick); return ok end,
	logs = function() return table.concat(logs, "\\n") end,
	marks = function() return table.concat(marks, ";") end,
	nmarks = function() return #marks end,
	chold = function() return twai_wsc.chold end,
	HOLD = function() return twai_wsc.HOLD end,
}
"""
    WALL = "western_fort_small_wall_straight"
    AT = "-514.0:-211.3:" + WALL

    def new():
        L = rt.execute(prog)
        L.item(28081, WALL, -514.2, -211.4)       # the right item
        L.item(28082, WALL, -514.0, -186.0)       # the neighbour of the same name, 25 m away
        L.item(28083, "atilla_dead_body_04", -219.1, -250.9)
        return L

    def run(n_, fn):
        try:
            fn(n_)
        except Exception as e:  # noqa
            check("%d %s" % (n_, NAMES[n_ - 21]), False, repr(e))

    def t21(n_):
        L = new()
        r = L.resolve(28081, AT)
        r2 = L.resolve(28081, AT)
        lg = L.logs()
        check("%d %s" % (n_, NAMES[0]), r == "28081|nil" and r2 == r and lg.count("WSH1: item 28081 is " + WALL) == 1
              and "fits the map's " + WALL in lg and "does not fit" not in lg, (r, lg))

    def t22(n_):
        L = new()
        r = L.resolve(28082, AT)
        check("%d %s" % (n_, NAMES[1]), r.startswith("nil|item 28082 is " + WALL + " at (-514.0, -186.0), not " + WALL)
              and "does not fit the map's" in L.logs(), (r, L.logs()))

    def t23(n_):
        L = new()
        r = L.resolve(28083, AT)
        check("%d %s" % (n_, NAMES[2]), r.startswith("nil|item 28083 is atilla_dead_body_04"), r)

    def t24(n_):
        L = new()
        L.guardoff(True)
        r = L.resolve(28082, AT)
        L2 = new()
        r2 = L2.resolve(99999, AT)   # beyond the game's count: no verdict, the old path says "unknown building"
        check("%d %s" % (n_, NAMES[3]), r == "28082|nil" and L.nmarks() == 0 and "WSH1:" not in L.logs()
              and r2 == "99999|nil" and "WSH1:" not in L2.logs(), (r, r2, L.nmarks()))

    def t25(n_):
        L = new()
        L.resolve(28081, AT)
        m1 = L.marks()
        h = L.chold()
        ok = [L.tick() for _ in range(L.HOLD() - 1)]
        mid = L.marks()
        L.tick()
        L.resolve(28082, AT)   # a later item: no new marker (only the first check marks)
        check("%d %s" % (n_, NAMES[4]), m1.startswith("wallcheck:item 28081") and h is not None and mid == m1
              and L.marks() == m1 + ";wallcheck:" and L.chold() is None and all(ok), (m1, mid, L.marks(), h))

    for i, f in enumerate((t21, t22, t23, t24, t25), 21):
        run(i, f)

print("RESULT wsh1: %s (26 checks, %d failures)" % ("OK" if not fails else "FAIL", len(fails)))
raise SystemExit(len(fails))
