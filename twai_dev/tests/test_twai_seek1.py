"""test_twai_seek1.py - SEEK1: the attacker searches hidden enemies (twai_seek.py): only as the attacker of a field
battle, only when no visible fighting enemy is left; riders first, pairs after 300 s, single units after 600 s;
last seen spots (VIS1 ghosts) first, lanes without overlap, covered cells grow; never the position of an unseen enemy;
a weak single find is struck at once, a strong group gets contact at range + 30 m (min 80), the army gathers, then
attacks visible targets only. Synthetic states. Start: python test_twai_seek1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os

import twai_arbclaim as AC
import twai_enemyview as VI
import twai_seek as SK
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (VI.VIS1_ON, SK.SEEK1_ON)
VI.VIS1_ON, SK.SEEK1_ON = True, True   # the regression may run this file with switches off: pinned
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": "Rom_General", "A1.2": "Rom_Hastati", "A1.3": "Rom_Principes", "A1.4": "Rom_Velites",
         "A1.5": "Rom_Equites", "A1.6": "Rom_Equites", "A1.7": "Rom_Hastati", "A1.8": "Rom_Hastati",
         "E1.1": "Gre_Royal_Cav", "E1.2": "Syr_Greek_Levies", "E1.3": "GAR_Gre_Local_Archers", "E1.4": "Syr_Greek_Levies"}
MEN = {"A1.1": 100, "A1.2": 200, "A1.3": 200, "A1.4": 175, "A1.5": 100, "A1.6": 100, "A1.7": 200, "A1.8": 200,
       "E1.1": 100, "E1.2": 300, "E1.3": 175, "E1.4": 300}
POS = {"A1.1": (0, -80), "A1.2": (-60, 0), "A1.3": (0, 0), "A1.4": (0, -40), "A1.5": (-200, 0), "A1.6": (200, 0),
       "A1.7": (60, 0), "A1.8": (120, 0),
       "E1.1": (-300, 600), "E1.2": (100, 700), "E1.3": (300, 650), "E1.4": (0, 1000)}
SEEN = {"E1.4": {"visible": True}}   # E1.4 is seen at tick 5 and dead from then on (SEEK1 needs one enemy seen)


def unit(uid, x, z, **kw):
    typ = TYPES[uid]
    role = DB.role_of({"type": typ})
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "ranged" if T.is_missile(role)
         else "inf", "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid],
         "routing": False, "moving": False, "visible": uid[0] == "A", "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, kw=None):
    kw = kw or {}
    us = [unit(k, v[0], v[1], **dict({"men": 0} if k == "E1.4" and k not in kw else {}, **kw.get(k, {})))
          for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(ai="attacker", logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else (lambda s: None)))
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.7": "line1", "A1.8": "line1",
               "A1.4": "missile", "A1.5": "hammer", "A1.6": "hammer"}
    t.phase, t.phase_since = "advance", 0
    t.init_men = dict(MEN)
    t.battle = {"kind": "field", "ai": ai} if ai else None
    t.gabil.avail, t.gabil.known = {}, True
    return t


def base(st):
    return [{"name": "others", "units": [u["id"] for u in st["units"] if u["side"] == "A"], "task": "halt"}]


def run(t, st, groups=None):
    groups = base(st) if groups is None else groups
    SK.apply(t, st, groups, t.foes(st))
    return groups


def seek(groups):
    return [g for g in groups if str(g.get("name", "")).startswith("SEEK1 ")]


def gof(groups, uid):
    return next((g for g in groups if uid in (g.get("units") or [])), None)


def move(pos, groups, step=60.0):
    """Moves the units of the SEEK1 groups up to step metres towards their order (the executor in short)."""
    for g in seek(groups):
        if g.get("task") != "move":
            continue
        tp = {p["unit"]: (p["x"], p["z"]) for p in g.get("positions") or []}
        for uid in g["units"]:
            to = tp.get(uid) or g.get("to")
            x, z = pos[uid]
            d = math.hypot(to[0] - x, to[1] - z)
            k = min(1.0, step / d) if d > 1e-6 else 0.0
            pos[uid] = (x + (to[0] - x) * k, z + (to[1] - z) * k)


def d2(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def search_run(ticks, pos, t, kw=None, t0=10, moving=True, seen=True):
    out = None
    if seen and "_seek1" not in t.__dict__:
        run(t, scene(t0 - 5, pos, SEEN))
    for tick in range(t0, t0 + ticks):
        st = scene(tick, pos, kw)
        out = run(t, st)
        if moving:
            move(pos, out)
    return out


print("--- 1. when SEEK1 runs at all")
quiet = []
for ai in ("defender", None):
    t = tactician(ai)
    g = search_run(30, dict(POS), t)
    quiet.append(not seek(g) and SK.state(t) == "idle")
check("1 defender or unknown battle: no search", all(quiet), quiet)
t = tactician()
g = search_run(30, dict(POS), t, kw={"E1.2": {"visible": True}})
check("2 a visible fighting enemy is left: normal behaviour, no SEEK1 group", not seek(g) and SK.state(t) == "idle",
      [x["name"] for x in seek(g)])
t = tactician()
gnever = search_run(30, dict(POS), t, seen=False)
never = not seek(gnever) and SK.state(t) == "idle"
logs = []
t = tactician(logs=logs)
g15 = search_run(5, dict(POS), t)
g = search_run(10, dict(POS), t, t0=15)
check("3 army never seen: no search (old advance); one seen and gone, the rest hidden: the search starts after "
      "SEEK1_START_S, not before", never and not seek(g15) and SK.state(t) == "search"
      and any(x.startswith("SEEK1: start") for x in logs), (never, SK.state(t), [x for x in logs if "SEEK1" in x][:2]))

print("--- 2. searchers, lanes, coverage")
tms = SK.teams(t)
check("4 riders first: the teams are the two riders alone, the foot and the general in the body",
      sorted(x["units"] for x in tms) == [["A1.5"], ["A1.6"]] and gof(g, "A1.2")["name"] == "SEEK1 body"
      and gof(g, "A1.1")["name"] == "SEEK1 general", (tms, [(x["name"], x["units"]) for x in seek(g)]))
bands = [x["band"] for x in tms]
inlane = all(isinstance(x["target"], int) and SK.band_of(t, x["target"], x["n"]) == x["band"] for x in tms)
check("5 one lane per team, each target in its own lane", len(set(bands)) == len(bands) and inlane,
      [(x["units"], x["band"], x["target"]) for x in tms])
logs = []
t = tactician(logs=logs)
pos = dict(POS)
search_run(15, pos, t)
c1 = len(SK.covered(t))
search_run(30, pos, t, t0=25)
c2 = len(SK.covered(t))
check("6 covered cells grow while the riders comb their lanes", c2 > c1 + 5, (c1, c2))

pos = dict(POS)
t = tactician()
search_run(12, pos, t, moving=False)
g = search_run(2, pos, t, t0=320, moving=False)
tms = SK.teams(t)
pairs = [x["units"] for x in tms if len(x["units"]) == 2]
vel = [x["units"] for x in tms if "A1.4" in x["units"]]
check("7 after 300 s without a find: pairs of foot search too, the velites with a melee foot unit",
      len(pairs) >= 2 and vel and len(vel[0]) == 2 and all(TYPES[u] != "Rom_Velites" for u in vel[0] if u != "A1.4")
      and all(len(x["units"]) <= 2 for x in tms), tms)
g = search_run(2, pos, t, t0=620, moving=False)
tms = SK.teams(t)
singles = [x["units"] for x in tms if len(x["units"]) == 1 and x["units"][0] in ("A1.2", "A1.3", "A1.7", "A1.8")]
vel = [x["units"] for x in tms if "A1.4" in x["units"]]
check("8 after 600 s: single foot units, the missile unit still walks with a melee unit; never the general",
      len(singles) >= 2 and vel and len(vel[0]) == 2 and not any("A1.1" in x["units"] for x in tms)
      and gof(g, "A1.1")["name"] == "SEEK1 general", (tms, gof(g, "A1.1")))

print("--- 3. last seen spot first, unseen positions never used")
logs = []
t = tactician(logs=logs)
pos = dict(POS)
run(t, scene(5, pos, {"E1.1": {"visible": True}}))   # E1.1 seen once at (-300, 600), then out of sight
g = search_run(12, pos, t, moving=False)
gs = [x for x in seek(g) if x.get("to") and d2(x["to"], POS["E1.1"]) < 10]
check("9 the last seen spot of E1.1 is searched first: the nearer rider A1.5 runs there",
      len(gs) == 1 and gs[0]["units"] == ["A1.5"] and gs[0]["run"] is True, [(x["name"], x.get("to")) for x in seek(g)])
pos[("A1.5")] = (-290, 590)
g = search_run(2, pos, t, t0=22, moving=False)
check("10 spot reached, nothing there (VIS1 drops the ghost): A1.5 goes back to its lane",
      not VI.ghosts(t, scene(23, pos)) and isinstance(SK.teams(t)[0]["target"], int)
      and d2(gof(g, "A1.5")["to"], POS["E1.1"]) > 10, (SK.teams(t), gof(g, "A1.5")))


def trace(epos):
    tt = tactician()
    p = dict(POS, **epos)
    out = []
    run(tt, scene(5, p, SEEN))
    for tick in range(10, 50):
        gg = run(tt, scene(tick, p))
        out.append(json.dumps(seek(gg), sort_keys=True))
        move(p, gg)
    return out, tt


ta, t1 = trace({})
tb, t2 = trace({"E1.2": (-450, 200), "E1.3": (400, -250)})
check("11 never-seen enemies elsewhere: the SEEK1 orders are the same tick by tick (no unseen position used)",
      ta == tb and SK.state(t1) == "search", next((i for i, (x, y) in enumerate(zip(ta, tb)) if x != y), None))
tos = [g2["to"] for s in tb for g2 in json.loads(s) if g2.get("to")]
check("12 no searcher heads to the hidden E1.3 before it is seen", all(d2(x, (400, -250)) > 120 for x in tos),
      min(d2(x, (400, -250)) for x in tos))

print("--- 4. finds: strike, contact, gather, attack")
logs = []
t = tactician(logs=logs)
pos = dict(POS)
search_run(12, pos, t, moving=False)
pos["E1.3"] = (-200, 120)
g = run(t, scene(30, pos, {"E1.3": {"visible": True}}))
st_ = gof(g, "A1.5")
check("13 a single weak unit found (archers before A1.5): strike at once, the other rider searches on",
      SK.state(t) == "strike" and st_["task"] == "attack" and st_["target"] == "E1.3"
      and gof(g, "A1.6")["name"].startswith("SEEK1 search") and any("SEEK1: strike" in x for x in logs),
      (SK.state(t), st_, gof(g, "A1.6")))
logs = []
t = tactician(logs=logs)
pos = dict(POS, **{"A1.5": (-600, 300)})
search_run(12, pos, t, moving=False)
pos["E1.1"] = (-600, 450)
g = run(t, scene(30, pos, {"E1.1": {"visible": True}}))
check("14 a single strong unit (royal riders before a lone rider): contact, no strike",
      SK.state(t) == "contact" and gof(g, "A1.5")["name"] == "SEEK1 contact A1.5", (SK.state(t), gof(g, "A1.5")))

logs = []
t = tactician(logs=logs)
pos = dict(POS)
search_run(12, pos, t, moving=False)
pos.update({"A1.6": (300, 400), "E1.1": (250, 650), "E1.2": (300, 640), "E1.3": (350, 650)})
VIS = {"E1.1": {"visible": True}, "E1.2": {"visible": True}, "E1.3": {"visible": True}}
grp = base(scene(30, pos, VIS)) + []
grp[0]["units"].remove("A1.8")
grp.append({"name": "Pair A1.8", "units": ["A1.8"], "task": "attack", "target": "E1.2", "run": True})
g = run(t, scene(30, pos, VIS), grp)
cg = gof(g, "A1.6")
D = max(80.0, (DB.get("GAR_Gre_Local_Archers").get("missile") or {}).get("range", 0) + 30)
dist_c = min(d2(cg["to"], pos[e]) for e in ("E1.1", "E1.2", "E1.3"))
check("15 a group found: A1.6 keeps contact at his longest range + 30 m (archers 155 -> 185 m)",
      SK.state(t) == "contact" and cg["name"] == "SEEK1 contact A1.6" and abs(dist_c - D) < 6, (cg, dist_c, D))
gat = [x for x in seek(g) if x["name"] in ("SEEK1 gather", "SEEK1 general")]
check("16 the army gathers behind the contact unit, an engine attack (Pair A1.8) is pulled back to the gather",
      gat and gof(g, "A1.8")["name"] == "SEEK1 gather" and not any(x.get("task") == "attack" for x in seek(g)),
      [(x["name"], x["units"], x["task"]) for x in g])
pos["A1.6"] = (cg["to"][0], cg["to"][1])
run(t, scene(31, pos, VIS))
pos["E1.1"] = (pos["E1.1"][0], pos["E1.1"][1] - 0.0)
pos["E1.1"] = (pos["A1.6"][0], pos["A1.6"][1] + D + 20)   # his rider closes in from straight ahead ...
run(t, scene(32, pos, VIS))
pos["E1.1"] = (pos["A1.6"][0], pos["A1.6"][1] + D - 10)   # ... and keeps coming
g = run(t, scene(33, pos, VIS))
cg = gof(g, "A1.6")
check("17 his rider charges the contact unit: it runs off beyond contact distance",
      cg["name"] == "SEEK1 contact A1.6" and cg["run"] is True and d2(cg["to"], pos["E1.1"]) > D + 50
      and any("evades" in x for x in logs), (cg, d2(cg["to"], pos["E1.1"])))
pos["E1.1"] = (250, 650)
hid = {"E1.1": {"visible": False}, "E1.2": {"visible": False}, "E1.3": {"visible": False}}
g = run(t, scene(34, pos, hid))
check("18 the found group goes out of sight: still tracked at its last seen spots, contact kept, no new search",
      SK.state(t) == "contact" and gof(g, "A1.6")["name"] == "SEEK1 contact A1.6", (SK.state(t), gof(g, "A1.6")))
contact_held = not AC.may_take(t, "A1.6", "F3", 35)   # the contact unit's task claim holds (check 23)
for uid in ("A1.1", "A1.2", "A1.3", "A1.4", "A1.5", "A1.7", "A1.8"):
    pos[uid] = (pos["A1.6"][0] + (hash(uid) % 7 - 3) * 15.0, pos["A1.6"][1] - 60.0)
g = run(t, scene(35, pos, VIS))
att = [x for x in seek(g) if x.get("task") == "attack"]
check("19 gathered (2/3 of the power within 150 m of the contact unit): all attack together",
      SK.state(t) == "attack" and len(att) >= 5 and any("gathered" in x for x in logs),
      (SK.state(t), [(x["name"], x.get("target")) for x in seek(g)]))
check("20 attacks only on visible enemies, at most 2 per enemy while another has fewer, the general not sent",
      all(x["target"] in VIS for x in att) and not any("A1.1" in x["units"] for x in att)
      and max(sum(1 for x in att if x["target"] == e) for e in VIS) <= 3, [(x["units"], x["target"]) for x in att])
g = run(t, scene(36, pos, {"E1.1": {"visible": True}, "E1.2": {"visible": False}, "E1.3": {"visible": False}}))
att = [x for x in seek(g) if x.get("task") == "attack"]
check("21 two of them out of sight again: every SEEK1 attack goes to the visible E1.1, none to a ghost",
      att and all(x["target"] == "E1.1" for x in att), [(x["units"], x["target"]) for x in att])
g = run(t, scene(37, pos, hid))
check("22 only ghosts left: the army walks to their spot (SEEK1 advance), no attack order",
      SK.state(t) == "attack" and any(x["name"] == "SEEK1 advance" for x in seek(g))
      and not any(x.get("task") == "attack" for x in seek(g)), [(x["name"], x["task"]) for x in seek(g)])

print("--- 5. pursuit, switch, hook")
t = tactician()
pos = dict(POS, **{"E1.2": (-150, 150)})
kwr = {"E1.2": {"visible": True, "routing": True}}
search_run(12, pos, t, kw=kwr, moving=False)
grp = base(scene(22, pos, kwr))
grp[0]["units"].remove("A1.5")
grp.append({"name": "Pursuit A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.2", "run": True})
g = run(t, scene(22, pos, kwr), grp)
free = AC.may_take(t, "A1.6", "F3", 23)
check("23 a rider chasing a router keeps its pursuit, the search runs with the others; a searcher's claim is calm (F3 "
      "may take it next step), the contact unit's is not", SK.state(t) == "search" and gof(g, "A1.5")["name"] ==
      "Pursuit A1.5" and gof(g, "A1.6")["name"].startswith("SEEK1 search") and free and contact_held,
      ([(x["name"], x["units"]) for x in g], free, contact_held))


def full(on, ticks=25):
    SK.SEEK1_ON = on
    lg = []
    tt = tactician(logs=lg)
    p = dict(POS)
    names = set()
    tt.step(scene(5, p, SEEN), {})
    for tick in range(10, 10 + ticks):
        tt.step(scene(tick, p), {})
        names |= {x["name"] for x in tt.last_groups}
    SK.SEEK1_ON = True
    return names, lg, tt


n_off, l_off, t_off = full(False)
check("24 switch off: Tactician.step has no SEEK1 group, no SEEK1 log, no SEEK1 memory",
      not any(x.startswith("SEEK1") for x in n_off) and not any("SEEK1" in x for x in l_off)
      and "_seek1" not in t_off.__dict__, sorted(n_off))
n_on, l_on, t_on = full(True)
check("25 switch on: the hook in Tactician.step gives the final plan SEEK1 search groups (riders comb)",
      "SEEK1 search A1.5" in n_on and "SEEK1 search A1.6" in n_on and not any("SEEK1 error" in x for x in l_on),
      (sorted(n_on), [x for x in l_on if "SEEK1" in x][:3]))

VI.VIS1_ON, SK.SEEK1_ON = SAVE
if fails:
    print("RESULT seek1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT seek1: OK (25 checks)")
