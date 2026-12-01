"""test_twai_sle1.py - SLE1 (twai_slingele.py): slingers prefer free enemy elephants within sling range. Hooks:
twai_startplan.missile_focus_m (sling_m), twai_tactics.missile_groups (prime, engage pool, prefer after MS3).
Frame of test_twai_z24.py. Synthetic scenes (types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_sle1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_slingele as SLE
import twai_startplan as SP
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


# A1.10 Numidian slingers (sling 165 m), A1.8 auxiliary archers (arrow), A1.9 velites (javelin);
# A1.2, A1.3 principes (line 1); E1.4, E1.5 axe warriors; E1.7 Indian war elephants
TYPES = {"A1.2": ("Rom_Principes_Early_Allied", "inf"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "A1.10": ("3c_Num_Numidian_Slingers", "ranged"), "A1.8": ("3c_Aux_Archers", "ranged"),
         "A1.9": ("Rom_Velites", "inf"), "E1.4": ("Gal_Axewarriors", "inf"), "E1.5": ("Gal_Axewarriors", "inf"),
         "E1.7": ("3c_Sas_Indian_War_Elephants", "other")}


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 120, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": False, "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}
    u.update(kw)
    return u


def scene(tick, pos, **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "vehicles": {}, "caps": None, "last_seq": None}


def tactician(logs, phase="engage", shooter="A1.10"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.2": "line1", "A1.3": "line1", shooter: "missile"}
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    return t


def shot(t, st, uid="A1.10"):
    """The attack target of uid from missile_groups (None when it has no attack group)."""
    line1 = t.with_role(st, "line1")
    fwd, lat = t.axes()
    center = T.centroid([T.pos(u) for u in line1])
    gs = t.missile_groups(st, t.foes(st), line1, center, fwd, lat, set())
    g = next((x for x in gs if uid in x.get("units", [])), {})
    return g.get("target") if g.get("task") == "attack" else None


def sle(logs):
    return [x for x in logs if x.startswith("SLE1")]


OLD = SLE.SLE1_ON
SLE.SLE1_ON = True
# E1.5 in melee with A1.2, E1.4 with A1.3; the elephant E1.7 free 130 m in front of the sling on the left flank
P0 = {"A1.2": (-30, 0), "A1.3": (30, 0), "A1.10": (-70, 0), "E1.5": (-30, 15), "E1.4": (30, 15), "E1.7": (-70, 130)}
NOELE = {k: v for k, v in P0.items() if k != "E1.7"}

print("--- 1. sling_m: the metres bonus in missile_focus_m")
logs = []
t = tactician(logs)
st = scene(10, P0)
by = st["by_id"]
foes = t.foes(st)
check("no prime cache yet: no bonus (direct EL6 style calls unchanged)", SLE.sling_m(t, by["A1.10"], by["E1.7"], foes) == 0.0)
SLE.prime(t, st)
check("sling on a free elephant within range: SLE1_ELE_M", SLE.sling_m(t, by["A1.10"], by["E1.7"], foes) == SLE.SLE1_ELE_M)
check("missile_focus_m carries the bonus", SP.missile_focus_m(t, by["A1.10"], by["E1.7"], foes) >= SLE.SLE1_ELE_M)
check("archers: no bonus", SLE.sling_m(t, dict(by["A1.10"], type=TYPES["A1.8"][0]), by["E1.7"], foes) == 0.0)
check("javelins: no bonus", SLE.sling_m(t, dict(by["A1.10"], type=TYPES["A1.9"][0]), by["E1.7"], foes) == 0.0)
check("sling on axe warriors (no elephant): no bonus", SLE.sling_m(t, by["A1.10"], by["E1.5"], foes) == 0.0)
check("sling without ammunition: no bonus", SLE.sling_m(t, dict(by["A1.10"], ammo=0), by["E1.7"], foes) == 0.0)
far = dict(by["E1.7"], z=200.0)
check("elephant 200 m away (sling range 165): no bonus", SLE.sling_m(t, by["A1.10"], far, foes) == 0.0)
st_m = scene(11, dict(P0, **{"E1.7": (-30, 20)}))
SLE.prime(t, st_m)
check("elephant in melee with own A1.2: no bonus", SLE.sling_m(t, st_m["by_id"]["A1.10"], st_m["by_id"]["E1.7"],
                                                                 t.foes(st_m)) == 0.0)

print("--- 2. engage pool")
SLE.prime(t, st)
pool = [by["E1.5"], by["E1.4"]]
check("sling: the free elephant joins the engage pool", [e["id"] for e in SLE.pool(t, st, by["A1.10"], pool, foes, 165)]
      == ["E1.5", "E1.4", "E1.7"])
check("archers: the engage pool unchanged", SLE.pool(t, st, dict(by["A1.10"], type=TYPES["A1.8"][0]), pool, foes, 152)
      is pool)

print("--- 3. missile_groups in engage")
logs = []
t = tactician(logs)
a = shot(t, scene(100, P0))
check("sling with foes in melee and a free elephant at 130 m: shoots the elephant", a == "E1.7", a)
check("log 'SLE1: A1.10 slings at elephant E1.7'", "SLE1: A1.10 slings at elephant E1.7" in logs, sle(logs))
shot(t, scene(101, P0))
check("one log line per target change (no repeat each tick)", len(sle(logs)) == 1, sle(logs))
logs = []
t = tactician(logs)
b = shot(t, scene(200, NOELE))
c = shot(t, scene(201, P0))
check("MS3 keeps E1.5 for 10 s, but a free elephant in range takes over at once", (b, c) == ("E1.5", "E1.7"), (b, c))
logs = []
t = tactician(logs)
d = shot(t, scene(300, dict(P0, **{"E1.7": (-30, 20)})))
check("elephant in melee with own line: no priority (the engine pick E1.5 or the elephant by distance only)",
      d != "E1.7" or not sle(logs), (d, sle(logs)))
logs = []
t = tactician(logs, shooter="A1.8")
e = shot(t, scene(400, dict(P0, **{"A1.8": (-70, 0)})), "A1.8")
check("archers in the same scene: no SLE1 (no elephant switch, no log)", e != "E1.7" and not sle(logs), (e, sle(logs)))

print("--- 4. relieve (CMD7a tier 1) stays above, None stays None")
logs = []
t = tactician(logs)
st = scene(500, P0)
SLE.prime(t, st)
t.__dict__["_cmd1"] = {"cmd7": {"pt": {"A1.10": (500, "E1.5")}, "units": {"A1.10": {"tier": 1}}}}
r = SLE.prefer(t, st, st["by_id"]["A1.10"], st["by_id"]["E1.5"], t.foes(st), 165)
check("CMD7a chose tier 1 this tick: the relieve target stays", r["id"] == "E1.5", r["id"])
t.__dict__["_cmd1"]["cmd7"]["units"]["A1.10"]["tier"] = 3
r = SLE.prefer(t, st, st["by_id"]["A1.10"], st["by_id"]["E1.5"], t.foes(st), 165)
check("CMD7a tier 3 (main front): the free elephant goes first", r["id"] == "E1.7", r["id"])
check("no pick (CMD7a walk or threat): stays None", SLE.prefer(t, st, st["by_id"]["A1.10"], None, t.foes(st), 165) is None)

print("--- 5. before engage (pref)")
PRE = {"A1.2": (-30, 0), "A1.3": (30, 0), "A1.10": (-70, 0), "E1.5": (-70, 60), "E1.7": (-70, 125)}
logs = []
t = tactician(logs, phase="advance")
f = shot(t, scene(600, PRE))
SLE.SLE1_ON = False
g = shot(tactician([], phase="advance"), scene(600, PRE))
SLE.SLE1_ON = True
check("before engage: the sling picks the elephant at 125 m over the axemen at 60 m; switch off: the axemen",
      (f, g) == ("E1.7", "E1.5"), (f, g))

print("--- 6. full step through Tactician.step, switch on and off")


def full(on):
    SLE.SLE1_ON = on
    logs = []
    t = tactician(logs)
    tgt = None
    for k in range(3):
        plan, _ab = t.step(scene(700 + k, P0))
        for gr in (plan or {}).get("groups") or ():
            if "A1.10" in gr.get("units", []) and gr.get("task") == "attack" and tgt is None:
                tgt = gr.get("target")   # the first shot (later ticks: CMD7a's friendly fire guard may move it)
    SLE.SLE1_ON = True
    return tgt, sle(logs)


on_t, on_l = full(True)
off_t, off_l = full(False)
check("Tactician.step, switch on: the sling attacks the free elephant (SLE1 log)", on_t == "E1.7" and on_l, (on_t, on_l))
check("Tactician.step, switch off: not the elephant, no SLE1 line", off_t != "E1.7" and not off_l, (off_t, off_l))
SLE.SLE1_ON = False
t = tactician([])
st = scene(800, P0)
SLE.prime(t, st)
check("switch off: sling_m 0, pool and prefer unchanged",
      SLE.sling_m(t, st["by_id"]["A1.10"], st["by_id"]["E1.7"], t.foes(st)) == 0.0
      and SLE.prefer(t, st, st["by_id"]["A1.10"], st["by_id"]["E1.5"], t.foes(st), 165)["id"] == "E1.5")
SLE.SLE1_ON = OLD

print("SLE1: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
