"""test_twai_ms3.py - MS3 (twai_missilestick.py, hook in twai_tactics.missile_groups right after the flank-shot pick):
a flank-shot missile unit keeps its target 10 s while it is alive, not routing and in range; an earlier switch only
when enemy cavalry within 80 m closes in. Frame of test_twai_ir1.py. Synthetic scenes (types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_ms3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_missilestick as MS
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.10 velites (javelin_inf, range 90); A1.2, A1.3 principes (line 1); E1.4, E1.5, E1.9 axe warriors; E1.6 Equites
TYPES = {"A1.2": ("Rom_Principes_Early_Allied", "inf"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "A1.10": ("Rom_Velites", "inf"), "E1.4": ("Gal_Axewarriors", "inf"), "E1.5": ("Gal_Axewarriors", "inf"),
         "E1.9": ("Gal_Axewarriors", "inf"), "E1.6": ("Rom_Equites", "cav")}


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 120, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": False, "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.2": "line1", "A1.3": "line1", "A1.10": "missile"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    return t


def shot(t, st):
    """The flank-shot target of A1.10 from missile_groups (None when it has no attack group)."""
    line1 = t.with_role(st, "line1")
    fwd, lat = t.axes()
    center = T.centroid([T.pos(u) for u in line1])
    gs = t.missile_groups(st, t.foes(st), line1, center, fwd, lat, set())
    g = next((x for x in gs if "A1.10" in x.get("units", [])), {})
    return g.get("target") if g.get("task") == "attack" else None


def ms(logs):
    return [x for x in logs if x.startswith("MS3")]


OLD_ON = MS.MS3_ON
MS.MS3_ON = True
# E1.5 in melee with A1.2 (left), E1.4 with A1.3 (right); A1.10 on the left flank: first pick E1.5
P0 = {"A1.2": (-30, 0), "A1.3": (30, 0), "A1.10": (-70, 0), "E1.5": (-30, 15), "E1.4": (30, 15)}
NEAR4 = dict(P0, **{"E1.4": (-35, 18), "E1.5": (-20, 15)})   # E1.4 now the nearer one to the flank spot
logs = []
t = tactician(logs)
a = shot(t, scene(100, P0))
check("first flank shot: E1.5 (the tactician's pick)", a == "E1.5", a)
b = shot(t, scene(101, NEAR4))
check("1 s later E1.4 is nearer: MS3 keeps E1.5", b == "E1.5", b)
check("log 'MS3: A1.10 keeps target E1.5 (1 s)'", "MS3: A1.10 keeps target E1.5 (1 s)" in logs, ms(logs))
c = [shot(t, scene(k, NEAR4)) for k in range(102, 110)]
check("kept through 9 s", c == ["E1.5"] * 8, c)
check("one log line per kept switch (no repeat each tick)", len(ms(logs)) == 1, ms(logs))
d = shot(t, scene(110, NEAR4))
check("after 10 s the tactician's pick counts again: E1.4", d == "E1.4", d)
e = shot(t, scene(111, P0))
check("the new target E1.4 is kept in turn", e == "E1.4", e)
# routing and dead targets switch at once
logs = []
t = tactician(logs)
shot(t, scene(200, P0))
f = shot(t, scene(201, NEAR4, **{"E1.5": {"routing": True}}))
check("target routing: switch at once", f == "E1.4", f)
logs = []
t = tactician(logs)
shot(t, scene(210, P0))
g = shot(t, scene(211, {k: v for k, v in NEAR4.items() if k != "E1.5"}))
check("target dead (gone from the state): switch at once", g == "E1.4", g)
logs = []
t = tactician(logs)
shot(t, scene(220, P0))
h = shot(t, scene(221, NEAR4, **{"E1.5": {"visible": False}}))
check("target hidden: switch at once", h == "E1.4", h)
# out of range
logs = []
t = tactician(logs)
shot(t, scene(230, P0))
far = dict(NEAR4, **{"E1.5": (-30, 400)})
i = shot(t, scene(231, far))
check("target out of range (400 m): switch at once", i == "E1.4", i)
# threat: enemy cavalry within 80 m closing
logs = []
t = tactician(logs)
shot(t, scene(240, dict(P0, **{"E1.6": (-70, 150)})))
shot(t, scene(241, dict(NEAR4, **{"E1.6": (-70, 140)})))
j = shot(t, scene(242, dict(NEAR4, **{"E1.6": (-70, 70)})))
check("enemy rider 70 m away and closing: switch allowed", j == "E1.4", j)
logs = []
t = tactician(logs)
shot(t, scene(250, dict(P0, **{"E1.6": (-70, 70)})))
k = shot(t, scene(251, dict(NEAR4, **{"E1.6": (-70, 70)})))
check("enemy rider 70 m away standing (bearing off, not closing): target kept", k == "E1.5", k)
logs = []
t = tactician(logs)
shot(t, scene(260, dict(P0, **{"E1.6": (-70, 70)})))
l_ = shot(t, scene(261, dict(NEAR4, **{"E1.6": (-70, 70)}), **{"E1.6": {"moving": True, "bearing": 180.0}}))
check("enemy rider moving and heading at the unit: switch allowed", l_ == "E1.4", l_)
logs = []
t = tactician(logs)
shot(t, scene(270, dict(P0, **{"E1.6": (-70, 200)})))
m_ = shot(t, scene(271, dict(NEAR4, **{"E1.6": (-70, 180)})))
check("enemy rider closing but 180 m away: target kept", m_ == "E1.5", m_)
# a gap without flank shots starts afresh
logs = []
t = tactician(logs)
shot(t, scene(280, P0))
n = shot(t, scene(284, NEAR4))
check("4 s without a flank shot: the record starts afresh (E1.4)", n == "E1.4", n)
# direct API: None in, None out; error path returns the pick
logs = []
t = tactician(logs)
st = scene(290, P0)
check("keep(None) with no record: None", MS.keep(t, st, st["by_id"]["A1.10"], None, t.foes(st), 90) is None)
bad = MS.keep(t, st, {"id": "A1.10"}, st["by_id"]["E1.4"], t.foes(st), 90)
check("a broken unit record never raises, returns the pick (MS3 error line)",
      bad is st["by_id"]["E1.4"] and any("MS3 error" in x for x in logs), ms(logs))
# switch off: the tactician's pick every tick, byte identical groups
MS.MS3_ON = False
logs = []
t = tactician(logs)
o = [shot(t, scene(300, P0)), shot(t, scene(301, NEAR4))]
MS.MS3_ON = True
check("switch off: the nearest pick every tick, no MS3 line", o == ["E1.5", "E1.4"] and not ms(logs), (o, ms(logs)))
res = {}
for on in (True, False):
    MS.MS3_ON = on
    t = tactician([])
    seq = []
    for k, p in ((400, P0), (401, NEAR4), (402, NEAR4)):
        st = scene(k, p)
        line1 = t.with_role(st, "line1")
        fwd, lat = t.axes()
        seq.append(t.missile_groups(st, t.foes(st), line1, T.centroid([T.pos(u) for u in line1]), fwd, lat, set()))
    res[on] = seq
MS.MS3_ON = OLD_ON
check("on and off differ only in the kept target (same group shape)",
      [len(x) for x in res[True]] == [len(x) for x in res[False]] and res[True][0] == res[False][0]
      and res[True][1][0]["target"] == "E1.5" and res[False][1][0]["target"] == "E1.4",
      (res[True][1], res[False][1]))

print("MS3: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
