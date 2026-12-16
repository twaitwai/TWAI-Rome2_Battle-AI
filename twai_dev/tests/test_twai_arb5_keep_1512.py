"""test_twai_arb5_keep_1512.py - ARB5 fix 15.12.b (session 20261215_083702): a running charge whose rider is within 30 m of its
target is kept against a writer of lower value (twai_arb5rider._zone, finish and _rule_all, switch ARB5R_KEEP_ON).
Game test 08:46:06 SPG1f ended A1.35's charge at 19.4 m, 08:48:35 CH1 ended A1.29's at 26.4 m, 08:48:45 VIL1 halted A1.34 at
26.3 m. The safety writers (ESC1, SP2, SCV1, the exit and emergency classes) and the refused spear (pin gate) still win.
Start: python twai_dev\\tests\\test_twai_arb5_keep_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import sys

import twai_arb5rider as A5R
import twai_caution as CAU
import twai_cavhold as CH
import twai_jobvalue as JV
import twai_propose as PRO
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, done = [], []
T.H1_ON = False   # the stub below stands in for tac.h1
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False
CH.CH1_ON = CH.CH1B_ON = True
JV0, CAU0 = JV.value, CAU.weigh
SW0 = (PRO.ARB5_RIDER_ALL_ON, PRO.ARB5_MODE, A5R.ARB5R_HARVEST_ON, A5R.ARB5R_HOLDVAL_ON)
PRO.ARB5_MODE, PRO.ARB5_RIDER_ALL_ON = "live", True


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


EQ, GEN = ("Rom_Equites", "cav"), ("Rom_General", "cav")
TYPES = {"A1.1": GEN, "A1.2": ("Rom_Principes_Early_Allied", "inf"), "A2.4": EQ, "A2.5": EQ, "A1.4": EQ, "A1.6": EQ,
         "E1.1": GEN, "E1.17": EQ, "E1.21": ("Gre_Hoplites", "inf")}
MEN = {"A1.1": 75, "A1.2": 150, "A2.4": 60, "A2.5": 60, "A1.4": 100, "A1.6": 100, "E1.1": 55, "E1.17": 100, "E1.21": 120}


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid], "routing": False, "moving": False,
         "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None, "hidden": False,
         "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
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


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.4": "hammer_left", "A1.6": "hammer_left",
               "A2.4": "hammer_right", "A2.5": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


NEAR = (250.0, 215.0)


def scene(tick, over=None):
    pos = {"A1.1": (0, -70), "A1.2": (-60, 0), "A2.4": (250, 0), "A2.5": (270, 10), "A1.4": (-350, 0), "A1.6": (-380, 0),
           "E1.1": (250, 170), "E1.17": NEAR}
    pos.update(over or {})
    us = [unit(k, v[0], v[1]) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "pa1_field": True}


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


def att(uid, tgt, name):
    return {"name": name % uid if "%s" in name else name, "units": [uid], "task": "attack", "target": tgt, "run": True,
            "on_target_lost": "nearest"}


WAIT = CH.WAIT % "A2.4"


def restore():
    JV.value, CAU.weigh = JV0, CAU0


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


WAIT = CH.WAIT % "A2.4"
W0 = (0.0, 0.0, 1.0, 0.0)

CHARGE = att("A2.4", "E1.17", "Hammer %s")
FIN = {"wait": mv(WAIT, "A2.4", 250.0, -40.0), "spg": mv("SPG1f falls back A2.4", "A2.4", 250.0, -60.0),
       "vil": mv("VIL1 wait A2.4", "A2.4", 250.0, -50.0), "q": mv("Zebra thing A2.4", "A2.4", 250.0, -55.0),
       "esc": mv("ESC1 runs A2.4", "A2.4", 250.0, -90.0), "sp2": mv("SP2 out A2.4", "A2.4", 250.0, -80.0),
       "scv": mv("SCV1 holds A2.4", "A2.4", 250.0, 0.0), "ge": mv("Withdraw A2.4", "A2.4", 250.0, -300.0),
       "f5": mv("F5 out A2.4", "A2.4", 250.0, -100.0)}
TAB = {"CH1": W0, "hammer": (10.0, 20.0, 0.6, 5.0), "F3": (11.0, 20.0, 0.6, 5.0), "VIL1": (0.0, 0.0, 1.0, 0.0),
       "SPG1f": (0.0, 0.0, 1.0, 0.0), "Zebra": (0.0, 0.0, 1.0, 0.0), "ESC1": (0.0, 0.0, 1.0, 0.0),
       "SP2": (0.0, 0.0, 1.0, 0.0), "SCV1": (0.0, 0.0, 1.0, 0.0), "WF1": (0.0, 0.0, 1.0, 0.0)}


def two(fin2, over=None, t1=900, gap=1, e_z=20.0, tab=None, offers2=(), weigh=True, pre=None, routing=False, st2=None):
    """Tick 1: A2.4 charges E1.17 (the hammer's own group, final); tick 2 (t1 + gap): `fin2` is final. E1.17 stands e_z m
    from A2.4. Returns (the final group of tick 2, tactician, logs)."""
    logs = []
    t = tactician(logs)
    tab = dict(TAB, **(tab or {}))
    JV.value = lambda tac, st, uid, offer: tab[offer["src"]]
    CAU.weigh = lambda tac, uid, cau, now, gl=None: ((weigh.get(cau.get("src"), True) if isinstance(weigh, dict)
                                                      else weigh), 1.0, "x")
    for k, (tick, gs0) in enumerate(((t1, [copy.deepcopy(CHARGE)]), (t1 + gap, [copy.deepcopy(fin2)]))):
        pos = {"E1.17": (250.0, e_z)}
        st = scene(tick, pos)
        if routing and k == 1:
            st["by_id"]["E1.17"]["routing"] = True
        if st2 and k == 1:
            st2(st)
        t.tick, t.notes = tick, {}
        if k == 1:
            for src, g, how, tid, mates in offers2:
                A5R.offer(t, "A2.4", src, g, how, tid, tick, mates)
        PRO.resolve(t, st, gs0, t.foes(st))
    return holder(gs0, "A2.4"), t, logs


def kept(g):
    return g.get("task") == "attack" and g.get("target") == "E1.17"


print("--- A. the zone")
g, t, lg = two(FIN["wait"])
check("A1 CH1's wait does not cut a charge at 20 m (the A1.29 case, 26.4 m): the charge stays", kept(g), g)
g, t, lg = two(FIN["spg"])
check("A3 SPG1f's fall back does not cut it either (the A1.35 case, 19.4 m): the charge stays", kept(g), g)
g, t, lg = two(FIN["vil"])
check("A4 a VIL1 halt does not cut it (the A1.34 case, 26.3 m)", kept(g), g)
g, t, lg = two(FIN["q"])
check("A5 a writer outside the table does not cut it (the ? case inside the zone)", kept(g), g)
g, t, lg = two(FIN["wait"], e_z=40.0)
check("A6 at 40 m (outside ARB5R_KEEP_M) the wait wins as before", g.get("name") == WAIT, g)

print("--- B. what still wins")
for k, why in (("esc", "ESC1 escape"), ("sp2", "SP2 out ride"), ("scv", "SCV1 spear out"), ("ge", "an exit (withdraw)"), ("f5", "the F5 cycle out ride (class cycle)")):
    g, t, lg = two(FIN[k])
    check("B%s %s still wins in the zone" % ({"esc": 1, "sp2": 2, "scv": 3, "ge": 4, "f5": 9}[k], why), not kept(g), g)
g, t, lg = two(FIN["wait"], routing=True)
check("B5 the target routs: the charge is no job any more, the wait stays", not kept(g), g)
import twai_vilrider as VRL  # noqa: E402
pf0 = VRL.pin_fail
VRL.pin_fail = lambda tac, st, e: True
g, t, lg = two(FIN["wait"])
VRL.pin_fail = pf0
check("B6 the pin gate refuses the target (a spear that is not pinned): the charge is not kept", not kept(g), g)
g, t, lg = two(FIN["wait"], weigh=False)
check("B7 the KU1 threshold of the ride is no veto inside the zone (the safety rules are the list above)", kept(g), g)

print("--- C. a better writer cuts it")
g, t, lg = two(FIN["wait"], offers2=[("F3", att("A2.4", "E1.1", "F3 gang %s"), "gang", "E1.1", ())],
               tab={"hammer": (10.0, 20.0, 0.6, 5.0), "F3": (13.0, 20.0, 0.6, 5.0)})
check("C1 an offer worth 1.3 x the charge replaces it", g.get("target") == "E1.1", g)
g, t, lg = two(FIN["wait"], offers2=[("F3", att("A2.4", "E1.1", "F3 gang %s"), "gang", "E1.1", ())],
               tab={"hammer": (10.0, 20.0, 0.6, 5.0), "F3": (11.0, 20.0, 0.6, 5.0)})
check("C2 an offer worth 1.1 x does not", kept(g), g)
g, t, lg = two(FIN["wait"], tab={"hammer": (-4.0, 6.0, 0.3, 10.0)})
check("C3 a losing charge (v -4) is still kept against the wait's v 0 (the risk is sunk inside 30 m)", kept(g), g)
g, t, lg = two(FIN["wait"], tab={"CH1": (15.0, 15.0, 1.0, 0.0), "hammer": (10.0, 20.0, 0.6, 5.0)})
check("C4 a wait worth 1.5 x the charge (it protects power) does cut it", g.get("name") == WAIT, g)

print("--- D. memory, switches")
g, t, lg = two(FIN["wait"], gap=12)
check("D1 a charge last seen 12 s ago is no running charge", g.get("name") == WAIT, g)
m = t.__dict__["_arb5r"]
check("D2 finish forgets a rider whose final group is no attack (tick 2 was a wait)", "A2.4" not in m.get("fin", {}), m.get("fin"))
g, t, lg = two(CHARGE)
check("D3 the same writer keeps charging: its group runs, nothing was changed", kept(g) and g["name"] == "Hammer A2.4", g)
A5R.ARB5R_KEEP_ON = False
g, t, lg = two(FIN["wait"])
check("D4 KEEP off: the wait cuts the charge as before (the fault of the log)", g.get("name") == WAIT, g)
A5R.ARB5R_KEEP_ON = True
PRO.ARB5_RIDER_ALL_ON = True
g, t, lg = two(FIN["wait"], offers2=[("hammer", att("A2.4", "E1.1", "Hammer %s"), "hunt", "E1.1", ())])
check("D6 the writer offers another target this tick: its own offer stands, no old charge is re-offered",
      g.get("target") == "E1.1" or g.get("name") == WAIT, g)
print("--- D2. the executor sends the kept charge once")
import twai_exec as X  # noqa: E402


def ten(keep, ticks=10, t1=900):
    """Tick 1 the hammer's charge on E1.17 (20 m), ticks 2 to 10 CH1's wait is the final group; every tick the plan goes
    through the real Executor (set_plan, step, order_lines). Returns the order lines of A2.4 per tick."""
    A5R.ARB5R_KEEP_ON = keep
    t = tactician([])
    JV.value = lambda tac, st, uid, offer: TAB[offer["src"]]
    CAU.weigh = lambda tac, uid, cau, now, gl=None: (True, 1.0, "x")
    ex, out = X.Executor(), []
    for k in range(ticks):
        st = scene(t1 + k, {"E1.17": (250.0, 20.0)})
        t.tick, t.notes = t1 + k, {}
        gs = [copy.deepcopy(dict(CHARGE, cycle=False) if k == 0 else FIN["wait"])]   # cycle False: no F5 ride out (the executor's own)
        PRO.resolve(t, st, gs, t.foes(st))
        ex.set_plan({"groups": gs, "intent": "x"}, st)
        lines = ex.order_lines(st, ex.step(st))
        out.append([l for l in lines if l.startswith("o=A2.4,")])
    return out


o_on, o_off = ten(True), ten(False)
n_on = [l for ls in o_on for l in ls if ",attack," in l]
n_off = [l for ls in o_off for l in ls if ",attack," in l]
check("D7 ten ticks of a kept charge: the executor sends the attack on E1.17 for A2.4 exactly once, no other order",
      len(n_on) == 1 and sum(len(ls) for ls in o_on) == 1, o_on)
check("D8 control, KEEP off: the wait cuts the charge, the move goes out at tick 2", len(n_off) == 1
      and o_off[1] and ",move," in o_off[1][0], o_off)
A5R.ARB5R_KEEP_ON = True
restore()

print("--- E. full step guard (Tactician.step, switches on and off)")
bad = []
for sw in (True, False):
    A5R.ARB5R_KEEP_ON = sw
    lg = []
    t = tactician(lg)
    for i in range(10):
        st = scene(1900 + i, {"E1.17": (250.0, 25.0) if i % 3 else (250.0, 215.0)})
        t.tick = 1900 + i
        try:
            t.observe(st)
            t.step(st)
        except Exception as ex:  # noqa: BLE001
            bad.append((sw, repr(ex)))
            break
    bad += [(sw, x) for x in lg if "ARB5 rider" in x and "error" in x.lower()]
check("E1 full step, 10 ticks, KEEP on and off: no exception, no ARB5 rider error line", not bad, bad[:3])

PRO.ARB5_RIDER_ALL_ON, PRO.ARB5_MODE, A5R.ARB5R_HARVEST_ON, A5R.ARB5R_HOLDVAL_ON = SW0
A5R.ARB5R_KEEP_ON = True
restore()
print("RESULT arb5_keep_1512: %s (%d checks)" % ("OK" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails)),
                                                 len(done)))
sys.exit(len(fails))
