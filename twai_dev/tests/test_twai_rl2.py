"""test_twai_rl2.py - RL2: relief for an encircled phalanx (twai_encircle.py, switch RL2_ON, hooks in twai_front2b).
Synthetic scenes (metres, bearing 0 = facing +z, types from twai_units.json): the own pike A1.2 at (0, 0) fights E1.2
at its front (0, 15) and is hit in the rear by E1.7 (0, -15). Losses by hand in tac.hist mark melee as the NR1 rule
does. A = line 2 relieves, B = refused line 1 then the next one, C = a late pass undid the pick, D = LH1 line closed,
E = riders, P = the phalanx is never moved, S = switch off and end to end. Start: python test_twai_rl2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_encircle as EN
import twai_front2 as F2
import twai_front2b as F2B
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULT_ON = EN.RL2_ON
T.FRONT2_ON = True
fails = []
N = [0]

PIKE, SWORD, SPEAR, CAV = "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen", "Rom_Hastati_Early_Allied", "Gal_Medium_Cav"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, bearing="side"):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing == "side" else bearing, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": None, "general": False, "width": 40.0,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False,
            "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": [dict(u) for u in units], "by_id": {}, "buildings": {}}


def fix(st):
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def tactician(roles, st, logs):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = "engage", 0, {"intent": "x", "posture": "attack", "min_reserve": 1}, \
        dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), (0.0, 0.0)
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick, t.h1 = {}, st["tick"], None
    return t


def hurt(t, st, melee=("A1.2",)):
    for uid in melee:
        m = st["by_id"][uid]["men"]
        t.hist[uid] = [(st["tick"] - 10, m + 4), (st["tick"], m)]


def attack(uid, eid, name=None, **kw):
    g = {"name": name or "Pair %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
         "on_target_lost": "nearest"}
    g.update(kw)
    return g


def line(name, uids, to=(0, -40)):
    return {"name": name, "units": list(uids), "task": "move", "to": list(to), "shape": "line", "face": [0, 300]}


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


def ticks(t, units, groups_fn, t0=10, t1=13, lh1=None, before=None):
    """F2.apply on fresh groups per tick (the tactician rebuilds them); returns the groups by unit of the last tick."""
    out = None
    for k in range(t0, t1 + 1):
        st = fix(scene(k, units))
        hurt(t, st)
        if lh1 is not None:
            t._lh1 = {"tick": k - 1, "closed": lh1, "members": set()}
        t.last_groups = None   # no final groups of the last tick unless the scene sets them
        if before:
            before(t, k)
        groups = groups_fn()
        F2.apply(t, st, groups, t.foes(st))
        out = gof(groups)
    return out


def rl2(logs, text=""):
    return [x for x in logs if x.startswith("RL2") and text in x]


BASE = [unit("A1.2", PIKE, 0, 0), unit("E1.2", SWORD, 0, 15), unit("E1.7", SWORD, 0, -15, bearing=0.0)]
ROLES = {"A1.2": "line1", "A1.7": "line2"}
G_A = lambda: [attack("A1.2", "E1.2"), line("Line 2", ["A1.7"])]   # noqa: E731

print("--- A. pike hit in the rear, A1.7 free in line 2")
us = BASE + [unit("A1.7", SWORD, 30, -70)]
logs = []
t = tactician(ROLES, fix(scene(10, us)), logs)
o12 = ticks(t, us, G_A, 10, 12)
check("A1 before %d s: no RL2 line (H2b's flank fill may already act)" % EN.RL2_REAR_S, not rl2(logs), rl2(logs))
o = ticks(t, us, G_A, 13, 13)
g = o["A1.7"]
check("A2 after %d s: A1.7 attacks E1.7 in 'H2b relieve A1.7'" % EN.RL2_REAR_S,
      g["name"] == "H2b relieve A1.7" and g["task"] == "attack" and g["target"] == "E1.7", g)
check("A3 logged 'RL2: A1.2 encircled by E1.7 (rear) for 3 s: A1.7 attacks it'",
      "RL2: A1.2 encircled by E1.7 (rear) for 3 s: A1.7 attacks it" in logs, rl2(logs))
check("P1 the phalanx keeps its own group (Pair A1.2 on E1.2), no RL2 group for it",
      o["A1.2"]["name"] == "Pair A1.2" and o["A1.2"]["target"] == "E1.2", o["A1.2"])
check("A4 H2b's flank fill does not take a second unit for E1.7 (one attacker per encircler)",
      sum(1 for x in o.values() if x.get("target") == "E1.7" and x["task"] == "attack") == 1, o)
us_f = [unit("A1.2", PIKE, 0, 0), unit("E1.2", SWORD, 0, 15), unit("E1.7", SWORD, 20, 0, bearing=270.0),
        unit("A1.7", SWORD, 30, -70)]
lg = []
t = tactician(ROLES, fix(scene(10, us_f)), lg)
o = ticks(t, us_f, G_A)
check("A5 a hit in the right flank is named 'flank'", any("encircled by E1.7 (flank)" in x for x in lg), rl2(lg))

print("--- B. a refused line 1 unit, then the next candidate (cavalry encircler)")
usb = [unit("A1.2", PIKE, 0, 0), unit("E1.2", SWORD, 0, 15), unit("E1.7", CAV, 0, -15, bearing=0.0),
       unit("A1.8", SWORD, 0, -45), unit("A1.9", SPEAR, 20, -45), unit("A1.10", SPEAR, -25, -45)]
RB = {"A1.2": "line1", "A1.8": "line1", "A1.9": "line1", "A1.10": "line1"}
GB = lambda: [attack("A1.2", "E1.2"), line("Line 1", ["A1.8", "A1.9", "A1.10"])]   # noqa: E731
logs = []
t = tactician(RB, fix(scene(10, usb)), logs)
o = ticks(t, usb, GB)
check("B1 A1.8 (swords, 30 m) is refused by LC2 against cavalry, logged once in 4 s (no re-picks)",
      len(rl2(logs, "A1.8 refused by LC2, next candidate")) == 1, rl2(logs))
check("B2 the next candidate A1.9 (spears, 36 m) attacks E1.7", o["A1.9"]["name"] == "H2b relieve A1.9"
      and o["A1.9"]["target"] == "E1.7" and o["A1.8"]["name"] == "Line 1", (o["A1.8"], o["A1.9"]))

print("--- C. a late pass undid the pick (SW1), the next candidate is taken")


def sw1_undo(t, k):
    if k == 14:
        t.last_groups = [{"name": "SW1 wait A1.9", "units": ["A1.9"], "task": "halt"}, attack("A1.2", "E1.2")]
        t.notes["A1.9"] = "SW1: takes the charge standing"


o = ticks(t, usb, GB, 14, 14, before=sw1_undo)
check("C1 logged 'RL2: A1.9 refused by SW1, next candidate'", "RL2: A1.9 refused by SW1, next candidate" in logs,
      rl2(logs))
check("C2 A1.10 (spears, 39 m) takes E1.7, A1.9 and A1.8 are skipped for %d s" % EN.RL2_SKIP_S,
      o["A1.10"]["name"] == "H2b relieve A1.10" and o["A1.9"]["name"] == "Line 1" and o["A1.8"]["name"] == "Line 1",
      (o["A1.8"], o["A1.9"], o["A1.10"]))
o = ticks(t, usb, GB, 15, 15)
check("C3 next tick the reliever of the last tick stays first: A1.10 again",
      o["A1.10"]["name"] == "H2b relieve A1.10", o["A1.10"])


def lc1_undo(t, k):
    t.last_groups = [line("Line 1", ["A1.8", "A1.9", "A1.10"]), attack("A1.2", "E1.2")]
    t.notes["A1.10"] = "LC1: back into the line"


o = ticks(t, usb, GB, 25, 25, before=lc1_undo)
check("C4 LC1 sent A1.10 back; after %d s the skip of A1.9 ran out: A1.9 is taken again, A1.10 refused by LC1"
      % EN.RL2_SKIP_S, o["A1.9"]["name"] == "H2b relieve A1.9" and o["A1.10"]["name"] == "Line 1"
      and "RL2: A1.10 refused by LC1, next candidate" in logs, (o["A1.9"], o["A1.10"], rl2(logs)))

print("--- D. LH1: line 1 only after the line dissolved")
usd = BASE + [unit("A1.7", SWORD, 20, -40)]
RD = {"A1.2": "line1", "A1.7": "line1"}
GD = lambda: [attack("A1.2", "E1.2"), line("Line 1", ["A1.7"])]   # noqa: E731
logs = []
t = tactician(RD, fix(scene(10, usd)), logs)
o = ticks(t, usd, GD, lh1=True)
check("D1 line closed (tac._lh1): no line 1 reliever, A1.7 stays in Line 1 (H2b's fill refused by LH1 too)",
      o["A1.7"]["name"] == "Line 1" and not any(x.get("target") == "E1.7" for x in o.values()), o)
logs = []
t = tactician(RD, fix(scene(10, usd)), logs)
o = ticks(t, usd, GD, lh1=False)
check("D2 line dissolved: line 1 A1.7 (32 m, within LC1's 40 m) attacks E1.7",
      o["A1.7"]["task"] == "attack" and o["A1.7"]["target"] == "E1.7", o["A1.7"])
logs = []
t = tactician(RD, fix(scene(10, usd)), logs)
o = ticks(t, usd, GD, lh1=True, before=lambda t, k: t._lh1.update(tick=k - 50))
check("D3 stale LH1 memory counts as not closed: A1.7 relieves", o["A1.7"]["target"] == "E1.7", o["A1.7"])

print("--- E. riders")
use = BASE + [unit("A1.11", CAV, 60, -60), unit("A1.7", SWORD, 30, -70)]
RE = {"A1.2": "line1", "A1.7": "line2", "A1.11": "cavalry"}
GE = lambda: [attack("A1.2", "E1.2"), line("Withdraw A1.7", ["A1.7"]),   # noqa: E731
              {"name": "Cavalry right", "units": ["A1.11"], "task": "move", "to": [60, -60], "face": [0, 300]}]
logs = []
t = tactician(RE, fix(scene(10, use)), logs)
o = ticks(t, use, GE)
g = o["A1.11"]
check("E1 no foot free (A1.7 withdraws): the free rider A1.11 hits E1.7 from the rear",
      g["name"] == "H2b relieve A1.11" and g["target"] == "E1.7" and g.get("attack_from") == "rear"
      and o["A1.7"]["name"] == "Withdraw A1.7", (g, o["A1.7"]))
use2 = use + [unit("E1.9", CAV, 60, -30)]
GE2 = lambda: [attack("A1.2", "E1.2"), line("Withdraw A1.7", ["A1.7"]),   # noqa: E731
               attack("A1.11", "E1.9", name="Hammer A1.11")]
logs = []
t = tactician(RE, fix(scene(10, use2)), logs)
o = ticks(t, use2, GE2)
check("E2 a rider charging the enemy rider E1.9 30 m away is bound: not taken", o["A1.11"]["name"] == "Hammer A1.11"
      and o["A1.11"]["target"] == "E1.9", o["A1.11"])

print("--- P. the phalanx itself")
usp = BASE + [unit("A1.3", PIKE, 30, -60)]
RP = {"A1.2": "line1", "A1.3": "line2"}
logs = []
t = tactician(RP, fix(scene(10, usp)), logs)
o = ticks(t, usp, lambda: [attack("A1.2", "E1.2"), line("Line 2", ["A1.3"])])
check("P2 a free pike (phalanx key) is no reliever, the encircled pike keeps its pair",
      not any(x["name"].startswith("H2b relieve") for x in o.values()) and o["A1.2"]["name"] == "Pair A1.2", o)
usn = [dict(BASE[0], bearing=None)] + BASE[1:] + [unit("A1.7", SWORD, 30, -70)]
logs = []
t = tactician(ROLES, fix(scene(10, usn)), logs)
o = ticks(t, usn, G_A)
check("P3 a phalanx without a bearing is never encircled (no RL2 line)", not rl2(logs, "encircled"), rl2(logs))

print("--- S. switch off and end to end")


def run_b(on, stub=False):
    EN.RL2_ON = on
    saved = (EN.relieve, EN.fill_ok, EN.picked)
    if stub:   # the code before RL2: no relief, no fill gate
        EN.relieve, EN.fill_ok, EN.picked = (lambda c, m=None: None), (lambda c, u, e, g=None: True), \
            (lambda c, u, e: None)
    lg = []
    usg = [unit("A1.2", PIKE, 0, 0), unit("E1.2", SWORD, 0, 15), unit("E1.7", SWORD, 0, -15, bearing=0.0),
           unit("A1.8", SWORD, 0, -67)]
    tt = tactician({"A1.2": "line1", "A1.8": "line1"}, fix(scene(10, usg)), lg)
    oo = ticks(tt, usg, lambda: [attack("A1.2", "E1.2"), line("Line 1", ["A1.8"])])
    EN.relieve, EN.fill_ok, EN.picked = saved
    EN.RL2_ON = DEFAULT_ON
    return oo, lg, tt


o_off, l_off, t_off = run_b(False)
o_old, l_old, _t = run_b(False, stub=True)
o_on, l_on, _t = run_b(True)
check("S1 switch off: H2b picks A1.8 (52 m) as before, groups equal to the code without RL2, same log",
      o_off["A1.8"]["name"] == "H2b flank A1.8" and o_off == o_old and l_off == l_old, (o_off["A1.8"], o_old["A1.8"]))
check("S2 switch off: no RL2 memory, no RL2 log line", "_rl2" not in t_off.__dict__ and not rl2(l_off), rl2(l_off))
check("S3 switch on: A1.8 (52 m) refused by LC2 once, it stays in Line 1",
      o_on["A1.8"]["name"] == "Line 1" and len(rl2(l_on, "A1.8 refused by LC2")) == 1, (o_on["A1.8"], rl2(l_on)))
check("S4 default switch RL2_ON is True", DEFAULT_ON is True)

# end to end: Tactician.step with every late pass (LC1, PKW1, LH1, CO1, SW1, CS1, CH1)
use2e = [unit("A1.1", "Rom_General", 0, -120, 100), unit("A1.2", PIKE, 0, 0), unit("A1.7", SWORD, 30, -70),
         unit("E1.2", SWORD, 0, 15), unit("E1.7", SWORD, 0, -15, bearing=0.0)]
logs = []
st = fix(scene(10, use2e))
t = tactician({"A1.1": "general", "A1.2": "line1", "A1.7": "line2"}, st, logs)
for k in range(10, 15):
    st = fix(scene(k, use2e))
    hurt(t, st)
    t.step(st)
g = gof(t.last_groups or []).get("A1.7") or {}
gp = gof(t.last_groups or []).get("A1.2") or {}
check("S5 Tactician.step: A1.7 still attacks E1.7 after all late passes, the pike is not sent elsewhere",
      g.get("task") == "attack" and g.get("target") == "E1.7" and gp.get("target") in (None, "E1.2", "E1.7"),
      (g, gp, rl2(logs)))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
