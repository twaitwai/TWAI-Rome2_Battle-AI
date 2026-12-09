"""test_twai_hc1.py - HC1: hammer charges (twai_hammercharge.py; hooks in twai_throwfirst, twai_spearguard, twai_tactics,
twai_cavcycle, twai_cavspear). 1. missile cavalry throws on the run-in, melee latched at 60 m (owner 05.12.); 2. committed charges
(rear cone hysteresis, chasers, F5 heading check); 3. hammer start on any foot contact or a pinned enemy, weighted
guards. Synthetic states (positions in metres, bearing 0 = facing +z). Start: python twai_dev/tests/test_twai_hc1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_hammercharge as HC
import twai_skirmcav as SK
import twai_spearguard as SPG
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, ammo=None, rng=None, men=80, bearing=0.0, routing=False, side=None):
    return {"id": uid, "side": side or uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z),
            "bearing": bearing, "men": men, "routing": routing, "moving": False, "visible": True, "ammo": ammo,
            "general": False, "width": 30.0, "hidden": False, "under_fire": False, "range": rng, "idle": False,
            "ctl": True, "spear": False}


class RoleDB:
    """Stand-in for the unit data: json role by unit id."""
    roles = {"A1.5": "missile_cav", "A1.6": "melee_cav"}

    def role_of(self, u):
        return self.roles.get(u["id"], "melee_inf")

    def get(self, typ):
        return {"missile": {"range": 85.0}} if typ in ("t_A1.5",) else {}


class Stub:
    """Minimal tactician for the SP1 side: field battle, unit data, roles, a log."""

    def __init__(self):
        self.db, self.roles, self.logs = RoleDB(), {"A1.5": "hammer_right", "A1.6": "hammer_left"}, []
        self.log = self.logs.append

    def siege_def(self):
        return False

    def siege_att(self):
        return False


FIELD = {"pa1_field": True, "phase": "battle", "caps": {"skirmish", "fire"}, "pj2_db": RoleDB()}


def scene(tick, us, field=True):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    st.update(FIELD if field else {"phase": "battle", "caps": {"fire"}, "pj2_db": RoleDB()})
    return st


def hammer(uid="A1.5", tgt="E1.2"):
    return {"name": "Hammer %s" % uid, "units": [uid], "task": "attack", "target": tgt, "run": True,
            "on_target_lost": "nearest"}


def mark(us, g, tick=1):
    """SP1 apply on one hammer group (the hook calls HC.mark)."""
    tac = Stub()
    st = scene(tick, us)
    SPG.apply(tac, st, [g], [u for u in us if u["side"] == "E"])
    return tac, g


def rider(z_foe, ammo=8):
    return [unit("A1.5", "cav", 0, 0, ammo=ammo, rng=85.0), unit("E1.2", "inf", 0, z_foe, bearing=180.0)]


class Run:
    def __init__(self, g, field=True):
        self.ex, self.g, self.field, self.lines = X.Executor(), g, field, {}
        self.ex.set_plan({"intent": "t", "groups": [g]}, scene(1, rider(200), field))

    def tick(self, t, us):
        st = scene(t, us, self.field)
        o = self.ex.step(st)
        self.lines[t] = [l for l in self.ex.order_lines(st, o) if l.startswith("o=A1.5,")]
        return o.get("A1.5")


print("--- 1. fire on the run-in, melee latched at 60 m (owner 05.12.) ---")
tac, g = mark(rider(200), hammer())
check("SP1 keeps the melee flag, HC1 lists the missile rider and logs the run-in fire (no SP1 'no throwing')",
      g.get("melee") and g.get("hc1") == ["A1.5"] and any("HC1: A1.5 charges E1.2" in x for x in tac.logs)
      and not any("SP1: A1.5" in x for x in tac.logs), (g, tac.logs))
_, gs = mark([unit("A1.6", "cav", 0, 0, ammo=8, rng=85.0), unit("E1.2", "inf", 0, 200)], hammer("A1.6"))
check("shock cavalry (role melee_cav) stays a plain melee hammer", gs.get("melee") and "hc1" not in gs, gs)
_, g0 = mark(rider(200, ammo=0), hammer())
_, gf = mark(rider(200), dict(hammer(), attack_from="rear"))
check("no ammunition, or an attack_from charge (General guard): plain melee, no hc1", g0.get("melee") and
      "hc1" not in g0 and "hc1" not in gf, (g0, gf))

r = Run(g)
o = r.tick(2, rider(200))
o3 = r.tick(3, rider(61))
check("200 and 61 m out: attack in fire mode, no skirmish line (SK1 sees a charge)", o == o3 == ("attack", "E1.2",
      "fire") and not any("skirmish,1" in l for l in r.lines[2] + r.lines[3]), (o, o3, r.lines[2]))
o = r.tick(4, rider(59))
check("59 m: melee mode, the attack goes out again", o == ("attack", "E1.2", "melee") and
      any(l.startswith("o=A1.5,attack,E1.2") for l in r.lines[4]), (o, r.lines[4]))
o = r.tick(5, rider(50))
check("latched: back at 50 m it stays melee (no flip back)", o == ("attack", "E1.2", "melee"), o)
o = r.tick(6, rider(90))
check("pulled out beyond 70 m: a new run-up throws again", o == ("attack", "E1.2", "fire"), o)
rs = Run(hammer() | {"melee": True, "hc1": ["A1.5"]})
outs = [rs.tick(t, rider(80)) for t in range(2, 13)]
check("in range at 80 m, not closing for 8 s: melee (stall fallback)", outs[0][2] == "fire" and outs[-1][2] == "melee",
      outs)
ra = Run(hammer() | {"melee": True, "hc1": ["A1.5"]})
o = ra.tick(2, rider(200, ammo=0))
check("ammunition spent: plain melee charge", o == ("attack", "E1.2", "melee"), o)
HC.HC1_ON = False
roff = Run(hammer() | {"melee": True, "hc1": ["A1.5"]})
o = roff.tick(2, rider(200))
_, goff = mark(rider(200), hammer())
HC.HC1_ON = True
rsg = Run(hammer() | {"melee": True, "hc1": ["A1.5"]}, field=False)
osg = rsg.tick(2, rider(200))
check("switch off, or a siege: melee from the start, no hc1 list (SP1 as before)", o == osg == ("attack", "E1.2",
      "melee") and "hc1" not in goff, (o, osg, goff))
check("WG1 never wedges missile cavalry (wedge off before the latch)", "missile_cav" not in __import__("twai_wedge").ROLES)

# SK1 release: a skirmishing rider is released when its hammer charge is marked
sk = Run({"name": "Plan: A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.2", "run": True,
          "keep_range_m": 70, "on_target_lost": "nearest"})
sk.tick(2, rider(200))
was = SK.active(None, "A1.5")
mark(rider(200), hammer())
check("SK1 skirmish released before the charge", was and not SK.active(None, "A1.5"), was)

print("--- 2. committed charges ---")


class H1:
    def __init__(self, lv=None):
        self.lv = lv or {}

    def score(self, uid):
        return None

    def level(self, uid):
        return self.lv.get(uid)

    def note(self, uid):
        return ""


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.5": ("AOR_44_Tarantine_Cav", "cav"),
         "E1.2": ("GAR_Gre_Armed_Citizens", "inf"), "E1.4": ("GAR_Gre_Armed_Citizens", "inf"),
         "E1.7": ("GAR_Gre_Armed_Citizens", "inf")}


def real(uid, x, z, **kw):
    u = unit(uid, TYPES[uid][1], x, z, men=100)
    u.update(type=TYPES[uid][0], general=uid == "A1.1", width=None)
    u.update(kw)
    return u


def tactician(lv=None, phase="engage"):
    t = T.Tactician(DB, log=None)
    t.logs = []
    t.log = t.logs.append
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right"}
    t.phase, t.phase_since = phase, 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(lv)
    return t


def fscene(tick, hx, hz, extra=(), ez=28.0, a2z=0.0, spear=False):
    us = [real("A1.1", 0, -120), real("A1.2", -5, a2z), real("A1.3", 5, a2z), real("A1.5", hx, hz),
          real("E1.2", -5, ez, bearing=180.0), real("E1.4", 5, ez, bearing=180.0, spear=spear)] + list(extra)
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def flank(t, tick, hx, hz, **kw):
    st = fscene(tick, hx, hz, **kw)
    fwd, lat = t.axes()
    return t.flank_order(st, st["by_id"]["A1.5"], t.foes(st), 1, fwd, lat)


def run_cone(on):
    HC.HC1_ON = on
    t = tactician()
    t.assign["A1.5"] = ("E1.4", 0)
    a = flank(t, 10, 5, 108)          # straight behind E1.4 (180 deg), 80 m
    b = flank(t, 11, 84.7, 35.0)      # 95 deg, 80 m: below the rear cone, above 110 - 25
    HC.HC1_ON = True
    return a, b


a, b = run_cone(True)
check("rear attack, then 95 deg: the attack is kept (REAR_KEEP_DEG)", a["task"] == "attack" and b["task"] == "attack",
      (a.get("task"), b.get("task")))
a, b = run_cone(False)
check("switch off: 95 deg turns the attack into a ride round (old flicker)", a["task"] == "attack" and
      b["task"] == "move", (a.get("task"), b.get("task")))
cs = []
for sp in (False, True):
    t = tactician()
    t.assign["A1.5"] = ("E1.4", 0)
    flank(t, 10, 5, 108, spear=sp)
    cs.append(flank(t, 11, 40, 0, spear=sp))   # 45 m from E1.4 at 51 deg: outside every cone but committed
check("committed (inside 60 m, closing): kept at a front angle, but never into a spear front (SP1)",
      cs[0]["task"] == "attack" and cs[1]["task"] == "move", [c.get("task") for c in cs])
t = tactician({"A1.5": 4})
t.assign["A1.5"] = ("E1.4", 0)
HC.attacked(t, "A1.5", "E1.4", 180.0, 80.0, 10)
e = flank(t, 11, 84.7, 35.0)
check("H1 level 4: no keep, the old gate decides", e["task"] == "move", e)

enemy_cav = lambda x, z, b: unit("E1.9", "cav", x, z, bearing=b)
me = unit("A1.5", "cav", 0, 0)
check("F5: enemy rider at 107 m heading away does not pull the rider out",
      not HC.closing_ok(tactician(), enemy_cav(107, 0, 90.0), me))
check("F5: enemy rider at 107 m heading at the rider, or any within 80 m, still pulls out",
      HC.closing_ok(tactician(), enemy_cav(107, 0, 270.0), me) and HC.closing_ok(tactician(), enemy_cav(70, 0, 90.0), me))
t = tactician()
st = fscene(10, 5, 60)
HC.attacked(t, "A1.5", "E1.4", 180.0, 32.0, 10)
ch = [enemy_cav(60, 60, 90.0), enemy_cav(5, 95, 180.0)]
ch[1]["id"] = "E1.8"
got = HC.chasers(t, st, st["by_id"]["A1.5"], ch, 10)
check("committed rider ignores a chaser not aiming at it, keeps one that does", [x["id"] for x in got] == ["E1.8"], got)

print("--- 3. hammer start and open rears ---")
t = tactician()
st = fscene(10, 150, -50)
fwd, lat = t.axes()
gs = t.hammer_groups(st, t.foes(st), t.with_role(st, "line1"), fwd, lat, set())
check("first foot contact: the hammer starts at once (no 20 s wait)", gs and gs[0]["name"] == "Hammer A1.5" and
      any("HC1: hammer hammer_right starts" in x for x in t.logs), (gs, t.logs))
t = tactician()
st = fscene(10, 150, -50, ez=80.0)
st["pk1_pinned"] = {"E1.4": "A1.3"}
t.hammer_groups(st, t.foes(st), t.with_role(st, "line1"), fwd, lat, set())
check("a pinned enemy without contact starts the hammer", (getattr(t, "hammer_go", {}) or {}).get("hammer_right"))
t = tactician(phase="advance")
st = fscene(10, 150, -50)
t.hammer_groups(st, t.foes(st), t.with_role(st, "line1"), fwd, lat, set())
check("advance phase: no start", not (getattr(t, "hammer_go", {}) or {}).get("hammer_right"))
t = tactician()
st = fscene(10, 0, 150, ez=60.0)
u, x = st["by_id"]["A1.5"], st["by_id"]["E1.4"]
own = [a for a in st["units"] if a["side"] == "A" and a["id"] != "A1.5"]
far = [real("E1.7", 5, 10)]           # beyond E1.4 seen from the rider (rider north, guard south)
near = [real("E1.7", 5, 100)]         # between the rider and E1.4
check("soft(): a far side guard (0.3) leaves the target unguarded, a free near side guard (1.0) guards it",
      HC.unguarded(t, st, u, x, far, own) and not HC.unguarded(t, st, u, x, near, own))
HC.HC1_ON = False
check("switch off: any guard protects (soft and SP2 rear cover)", not HC.unguarded(t, st, u, x, far, own) and
      HC.covered(st, u, x, far))
HC.HC1_ON = True
check("SP2 rear cover: a far side spear (0.3) does not cover", not HC.covered(st, u, x, far))

print("%d checks, %d failed" % (count[0], len(fails)))
raise SystemExit(len(fails))
