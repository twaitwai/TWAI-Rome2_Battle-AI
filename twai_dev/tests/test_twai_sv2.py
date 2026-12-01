"""test_twai_sv2.py - SV2: skirmish follows the intent, hammer abort on enemy cavalry, evade target and re-sprint
(twai_skirmintent.py, used by twai_skirmevade.apply; SK1 hook in twai_skirmcav._order). Owner rules 19.11. S1 to S5,
C1, C2, C8, C9 (Entscheidungen_MissileCav.md). Synthetic states (positions in metres, types from twai_units.json).
Start: python twai_dev/tests/test_twai_sv2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_exec as X
import twai_skirmevade as SV
import twai_skirmintent as IN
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


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "A1.4": ("Rom_Hastati_Early_Allied", "inf"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.6": ("Rom_Hastati_Early_Allied", "inf"), "A1.7": ("Rom_Principes_Early_Allied", "inf"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Light_Cav", "cav"), "E1.3": ("GAR_Gre_Armed_Citizens", "inf")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": True, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(logs, reserve=(20, -230)):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (5.0, -100.0), (0.0, 255.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.3": "line1", "A1.7": "line1", "A1.4": "line2", "A1.5": "hammer_right",
               "A1.6": "reserve"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def scene(tick, us, phase="battle"):
    return {"tick": tick, "phase": phase, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": {"skirmish", "fire", "melee"}, "pa1_field": True}


def own_rest(reserve=(20, -230)):
    return [unit("A1.1", 52, -192, 75), unit("A1.3", 16, -117, 150), unit("A1.7", -60, -117, 150),
            unit("A1.4", 55, -155, 150), unit("A1.6", reserve[0], reserve[1], 150)]


def rider(x=250, z=40, ammo=202.0):
    return unit("A1.5", x, z, men=55, ammo=ammo)


def towards(e_now, target, speed, secs=3):
    """Position history of an enemy that rides at target with speed m/s: [(dt ago, x, z)]."""
    dx, dz = target[0] - e_now[0], target[1] - e_now[1]
    n = (dx * dx + dz * dz) ** 0.5
    return [(s, e_now[0] - dx / n * speed * s, e_now[1] - dz / n * speed * s) for s in range(secs, -1, -1)]


def step(t, tick, us, groups, hist=None):
    """One SV.apply pass on a copy of groups. Returns (st, {uid: group})."""
    st = scene(tick, us)
    t.tick, t.notes = tick, {}
    for uid, h in (hist or {}).items():
        t.poshist[uid] = [(tick - a, x, z) for a, x, z in h]
    gs = copy.deepcopy(groups)
    SV.apply(t, st, gs, t.foes(st))
    return st, {x: g for g in gs for x in g["units"]}


def ham(face=True):
    g = {"name": "Hammer A1.5", "units": ["A1.5"], "task": "move", "to": [300.0, 150.0], "shape": "free",
         "positions": [{"unit": "A1.5", "x": 300.0, "z": 150.0}], "run": True}
    if face:
        g["face"] = [40.0, 180.0]
    return g


def grp(name, task="attack", **kw):
    g = {"name": name, "units": ["A1.5"], "task": task, "run": True}
    g.update(kw)
    return g


WAIT = {"name": "Hammer right waits", "units": ["A1.5"], "task": "move", "to": [96.0, -130.0], "shape": "line",
        "face": [96.0, 170.0], "run": False, "engage_within_m": 60}
FOOT = unit("E1.3", 0, 60)          # the enemy foot line in front of the own line
fwd, lat = tactician([]).axes()


def fl(p, c=(-22.0, -117.0)):
    """(forward, lateral) of point p seen from the own line centre."""
    return T.dot((p[0] - c[0], p[1] - c[1]), fwd), T.dot((p[0] - c[0], p[1] - c[1]), lat)


# --- 1. Contact task definition (S5, C1, C8, C9)
check("switch SV2_ON is on by default (owner 17.11.)", IN.SV2_ON is True)
tac = tactician([])
u5 = rider()
tac.__dict__["gn1"] = {"job": {"kind": "cav", "foe": "E1.1", "for": "A1.5", "lost": None}}
pos = [ham(), grp("F5 out A1.5", "move", to=[0, 0]), grp("F5 counter A1.5", target="E1.1"),
       grp("F3 gang A1.5", target="E1.1"), grp("FE1 hunt A1.5", target="E1.1"), grp("Pursuit A1.5", target="E1.3",
       pursue=True), grp("Guard general GE1 A1.5", target="E1.1"), grp("Plan: A1.5", "move", to=[0, 0])]
got = [IN.contact_task(tac, {}, u5, g) for g in pos]
check("contact tasks: hammer approach leg, F5 out (C8), F5 counter, F3 gang, FE1 hunt, Pursuit, Guard general, GN1 mate",
      all(got), got)
tac.__dict__["gn1"] = None
tac.chase["A1.5"] = ("lure", "E1.3", 999)
neg = [ham(face=False), grp("Hammer A1.5", "move", to=[0, 0], engage_within_m=40), WAIT,
       grp("Reserve", "move", to=[20, -230]), grp("Plan: A1.5", target="E1.3", keep_range_m=70)]
got = [IN.contact_task(tac, {}, u5, g) for g in neg]
check("no contact: hammer lure back to the spears, all targets guarded, hammer wait, move with the army, shoot task",
      not any(got), got)
c9 = IN.contact_task(tac, {}, rider(ammo=0.0), WAIT)
tac.chase.pop("A1.5")

# --- 2. Hammer approach leg: skirmish off at once, no SV1 evade on the leg (SollIst conflict 2)
us = [rider(), FOOT, unit("E1.1", 600, 600, men=75)] + own_rest()
st, gof = step(tac, 100, us, [ham()])
check("hammer approach leg: out of the skirmish list, in st['sv2_contact'], the leg stays",
      "A1.5" not in st["sv1_skirm"] and "A1.5" in st["sv2_contact"] and gof["A1.5"]["name"] == "Hammer A1.5",
      (st["sv1_skirm"], st.get("sv2_contact"), gof["A1.5"]["name"]))
tl = tactician([])
st, gof = step(tl, 100, us, [ham(face=False), grp("x", "halt", units=["A1.4"])])
tl.chase["A1.5"] = ("lure", "E1.3", 999)
ok = []
for k, g in enumerate((ham(face=False), WAIT, grp("Reserve", "move", to=[20.0, -230.0]))):
    st, gof = step(tl, 110 + 10 * k, us, [g])
    ok.append("A1.5" in st["sv1_skirm"])
check("skirmish on while riding back to the own line (lure), waiting, moving with the army", all(ok), ok)
efoot = (250.0, 85.0)
us_f = [rider(), unit("E1.3", *efoot), unit("E1.1", 600, 600, men=75)] + own_rest()
st, gof = step(tactician([]), 100, us_f, [ham()], {"E1.3": towards(efoot, (250, 40), 5.0)})
check("enemy foot runs at the rider on its hammer leg: no SV1 evade (contact task)",
      gof["A1.5"]["name"] == "Hammer A1.5", gof["A1.5"]["name"])


class Run:
    """Executor with SV.apply's st keys set by hand."""

    def __init__(self, groups, us_):
        self.ex, self.us = X.Executor(), us_
        self.ex.set_plan({"intent": "t", "groups": groups}, self.st(1, set(), set()))

    def st(self, tick, skirm, contact):
        s = scene(tick, copy.deepcopy(self.us))
        s["pj2_db"], s["sv1_skirm"], s["sv2_contact"] = DB, skirm, contact
        return s

    def lines(self, tick, groups, skirm, contact):
        s = self.st(tick, skirm, contact)
        if groups is not None:
            self.ex.set_plan({"intent": "t", "groups": groups}, s)
        return [l for l in self.ex.order_lines(s, self.ex.step(s)) if l.startswith("o=A1.5,")]


r = Run([WAIT], [rider(), unit("E1.3", 0, 400), unit("E1.1", 600, 600, men=75)])
on = r.lines(1, None, {"A1.5"}, set()) + r.lines(2, None, {"A1.5"}, set())
off = r.lines(3, [ham()], set(), {"A1.5"})
check("SK1: skirmish on while waiting, off at once on the first tick of the hammer approach leg",
      "o=A1.5,skirmish,1" in on and "o=A1.5,skirmish,0" in off, (on, off))

# --- 3. C2: enemy cavalry on the hammer approach: abort, round the own line to the reserve
r5 = (250.0, 40.0)
e11 = (290.0, 90.0)
us_c = [rider(), FOOT, unit("E1.1", *e11, men=75)] + own_rest()
hist = {"E1.1": towards(e11, r5, 8.0)}
pre = T.matchup(DB, u5, "missile_cav", us_c[2], DB.role_of(us_c[2]))
logs = []
ta = tactician(logs)
st, gof = step(ta, 100, us_c, [ham()], hist)
g = gof["A1.5"]
check("abort: Escape SV2 at a run instead of the hammer leg, logged 'SV2: A1.5 hammer aborted' (matchup %.1f)" % pre,
      pre <= 0 and g["name"] == "Escape SV2 A1.5" and g["run"] is True
      and any(l.startswith("SV2: A1.5 hammer aborted") for l in logs), (pre, g, logs))
leg1 = g["to"]
f1, l1 = fl(leg1)
rec = ta._sv1["ev"]["A1.5"]
check("abort leg 1 behind the own line and beyond its end, away from E1.1; destination the reserve A1.6",
      f1 < -20 and l1 > 60 and (leg1[0] - r5[0]) * (e11[0] - r5[0]) + (leg1[1] - r5[1]) * (e11[1] - r5[1]) < 0
      and rec.get("kind") == "abort" and T.dist(rec["to"], (20, -230)) <= 40.0, (leg1, f1, l1, rec))
ok = []
for k in range(1, 4):   # flank_order rebuilds the hammer leg every tick; the rider rides on toward leg 1
    us_k = [rider(250 - 20 * k, 40 - 40 * k), FOOT, unit("E1.1", 290 - 15 * k, 90 - 35 * k, men=75)] + own_rest()
    st, gof = step(ta, 100 + k, us_k, [ham()], {"E1.1": towards((290 - 15 * k, 90 - 35 * k), (250 - 20 * k, 40 - 40 * k),
                                                                  8.0)})
    ok.append((gof["A1.5"]["name"], "A1.5" in st["sv1_skirm"], "A1.5" in st["sv2_contact"]))
check("abort holds over the rebuilt hammer legs, skirmish on again after SV1_SKIRM_S, no contact rider",
      all(n == "Escape SV2 A1.5" and not c for n, _s, c in ok) and ok[-1][1], ok)
us_b = [rider(110, -175), FOOT, unit("E1.1", 230, -60, men=75)] + own_rest()
st, gof = step(ta, 104, us_b, [ham()])
check("leg 2: behind the own line the rider rides straight to the reserve",
      T.dist(gof["A1.5"]["to"], rec["to"]) <= 5.0, (gof["A1.5"]["to"], rec["to"]))
mm = Run([grp("Hammer A1.5", target="E1.3", melee=True, hc1=["A1.5"], on_target_lost="nearest", cycle=False)],
         [rider(0, 175), unit("E1.3", 0, 200), unit("E1.1", 600, 600, men=75)])
m1 = mm.lines(1, None, set(), {"A1.5"})
m2 = mm.lines(2, [gof["A1.5"]], {"A1.5"}, set())
check("MM1: melee on in the hammer charge, the abort group is no charge: o=A1.5,melee,0",
      any(",attack,E1.3,melee" in l for l in m1) and "o=A1.5,melee,0" in m2, (m1, m2))


def mm_leg(sv2):
    """MM1 lines when the rider rides a hammer approach leg after a melee charge (SV2 on or off)."""
    IN.SV2_ON = sv2
    try:
        rr = Run([grp("Hammer A1.5", target="E1.3", melee=True, hc1=["A1.5"], on_target_lost="nearest", cycle=False)],
                 [rider(0, 175), unit("E1.3", 0, 200), unit("E1.1", 600, 600, men=75)])
        rr.lines(1, None, set(), {"A1.5"})
        return rr.lines(2, [ham()], set(), {"A1.5"} if sv2 else set())
    finally:
        IN.SV2_ON = True


leg_on, leg_off = mm_leg(True), mm_leg(False)
check("fix 19.11.: MM1 keeps melee on during a hammer approach leg between two blows (st['sv2_contact']); "
      "SV2 off: melee off as before", "o=A1.5,melee,0" not in leg_on and "o=A1.5,melee,0" in leg_off,
      (leg_on, leg_off))
tf = tactician([])
stf = dict(scene(100, us_c), pj2_db=DB)
lead = SV.f5_skip(tf, stf, u5, ham())
IN.SV2_ON = False
old = SV.f5_skip(tf, stf, u5, ham())
IN.SV2_ON = True
check("fix 19.11.: F5 leads a rider on a hammer approach leg (contact task), not in an abort, SV2 off: skipped",
      lead is False and SV.f5_skip(ta, stf, u5, ham()) is True and old is True and SV.f5_skip(tf, stf, u5, WAIT),
      (lead, old))
far = [rider(30, -250), FOOT, unit("E1.1", 400, 300, men=75)] + own_rest()
names = []
for k in range(5, 5 + IN.SV2_CALM_S + 3):
    st, gof = step(ta, 100 + k, far, [ham()])
    names.append(gof["A1.5"]["name"])
check("hammer re-try only when E1.1 is gone (%d s calm), then the hammer leg and skirmish off again" % IN.SV2_CALM_S,
      names[0] == "Escape SV2 A1.5" and names[-1] == "Hammer A1.5" and "A1.5" in st["sv2_contact"]
      and any(l.startswith("SV2: A1.5 hammer re-try") for l in logs), (names, [l for l in logs if "SV2" in l]))

# --- 4. No abort when the hammer rule confronts or the enemy rider is its own target
us_l = [rider(), FOOT, unit("E1.2", *e11, men=40)] + own_rest()
pre = T.matchup(DB, u5, "missile_cav", us_l[2], DB.role_of(us_l[2]))
logs = []
st, gof = step(tactician(logs), 100, us_l, [ham()], {"E1.2": towards(e11, r5, 8.0)})
check("no abort when the matchup confronts (Gre_Light_Cav, matchup %.2f > 0): the hammer leg stays" % pre,
      pre > 0 and gof["A1.5"]["name"] == "Hammer A1.5" and any("keeps the hammer" in l for l in logs), (pre, logs))
to = tactician([])
to.assign["A1.5"] = ("E1.1", 90)
st, gof = step(to, 100, us_c, [ham()], hist)
check("no abort when the enemy rider is the hammer's own target", gof["A1.5"]["name"] == "Hammer A1.5",
      gof["A1.5"]["name"])
tlu = tactician([])
tlu.chase["A1.5"] = ("lure", "E1.1", 999)
st, gof = step(tlu, 100, us_c, [ham(face=False)], hist)
check("abort also on the hammer's lure back to the spears (tac.chase 'lure' on E1.1): Escape SV2",
      gof["A1.5"]["name"] == "Escape SV2 A1.5", gof["A1.5"]["name"])

# --- 5. S4 evade target and re-sprint, S3 foot, S2 run (S6 odds off: these scenes test the evade itself)
EO = __import__("twai_evadeodds")
EO.SV2_ODDS_ON = False
re = (-150.0, -170.0)
er = (-90.0, -140.0)
us_r = [rider(*re), unit("E1.1", *er, men=75), FOOT] + own_rest(reserve=(-200, -260))
st, gof = step(tactician([]), 100, us_r, [WAIT], {"E1.1": towards(er, re, 8.0)})
g = gof["A1.5"]
check("evade: the spears lie toward the enemy, so the rider runs to the reserve (not just away)",
      g["name"] == "Escape SV1 A1.5" and T.dist(g["to"], (-200, -260)) <= 40.0, g)
task = grp("Claude: A1.5", "move", to=[400.0, 200.0])
st, gof = step(tactician([]), 100, [rider(), unit("E1.1", 190, 0, men=75), FOOT] + own_rest(), [task],
               {"E1.1": towards((190, 0), r5, 8.0)})
t2 = gof["A1.5"]["to"]
check("evade: own line and reserve lie toward the enemy, the rider runs toward its task side (safe way)",
      gof["A1.5"]["name"] == "Escape SV1 A1.5" and t2[0] > 250 and t2[1] > 40, gof["A1.5"])
logs = []
tr = tactician(logs)
e0 = (57.0, 129.0)
st, gof = step(tr, 100, [rider(6, 103), unit("E1.1", *e0, men=75), FOOT] + own_rest(), [WAIT],
               {"E1.1": towards(e0, (6, 103), 8.0)})
p0 = tuple(gof["A1.5"]["to"])
sp = T.norm(16.0 - p0[0], -117.0 - p0[1])   # E1.1 comes on over the same line: the spear point stays
e1 = (16.0 + 30.0 * sp[0], -117.0 + 30.0 * sp[1])
st, gof = step(tr, 101, [rider(*p0), unit("E1.1", *e1, men=75), FOOT] + own_rest(), [WAIT],
               {"E1.1": towards(e1, p0, 8.0)})
p1 = gof["A1.5"]["to"]
check("re-sprint: at its point with E1.1 still closing in, the rider runs %d m on, away from it (logged SV2:)"
      % IN.SV2_SPRINT_M, 30.0 <= T.dist(p1, p0) <= 50.0 and (p1[0] - p0[0]) * (e1[0] - p0[0]) + (p1[1] - p0[1])
      * (e1[1] - p0[1]) < 0 and any(l.startswith("SV2: A1.5 re-sprints") for l in logs), (p0, p1, logs))
fz = (6.0, 145.0)
st, gof = step(tactician([]), 100, [rider(6, 103), unit("E1.3", *fz), unit("E1.1", 600, 600, men=75)] + own_rest(),
               [WAIT], {"E1.3": towards(fz, (6, 103), 4.0)})
check("S3: enemy foot 42 m away closing in: evade before contact, at a run (S2)",
      gof["A1.5"]["name"] == "Escape SV1 A1.5" and gof["A1.5"]["run"] is True, gof["A1.5"])
st, gof = step(tactician([]), 100, [rider(ammo=0.0), FOOT, unit("E1.1", *e11, men=75)] + own_rest(), [ham()], hist)
check("ammunition 0 (C9, contact task '%s'): no skirmish, no abort, the hammer leg stays (melee cavalry)" % c9,
      c9 == "ammunition spent" and "A1.5" not in st["sv1_skirm"] and gof["A1.5"]["name"] == "Hammer A1.5",
      (st["sv1_skirm"], gof["A1.5"]["name"]))
f5o = grp("F5 out A1.5", "move", to=[200.0, -20.0], face=[290.0, 90.0])
st, gof = step(tactician([]), 100, us_c, [f5o], hist)
check("F5 out (C8 pull out to form up again) stays a contact task: no evade, no skirmish",
      gof["A1.5"]["name"] == "F5 out A1.5" and "A1.5" not in st["sv1_skirm"] and "A1.5" in st["sv2_contact"],
      (gof["A1.5"]["name"], st["sv1_skirm"]))

EO.SV2_ODDS_ON = True

# --- 6. Switch off: SV1 as before
IN.SV2_ON = False
st, gof = step(tactician([]), 100, us, [ham()])
a = "A1.5" in st["sv1_skirm"] and "sv2_contact" not in st
st, gof = step(tactician([]), 100, us_c, [ham()], hist)
b = gof["A1.5"]["name"]
st, gof = step(tactician([]), 100, us_f, [ham()], {"E1.3": towards(efoot, (250, 40), 5.0)})
c = gof["A1.5"]["name"]
IN.SV2_ON = True
check("switch off: approach leg skirmishes, SV1 evades enemy cavalry and foot on hammer legs (no abort)",
      a and b == "Escape SV1 A1.5" and c == "Escape SV1 A1.5", (a, b, c))

print("%d checks, %d failed" % (count[0], len(fails)))
raise SystemExit(len(fails))
