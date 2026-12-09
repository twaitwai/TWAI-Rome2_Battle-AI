"""test_twai_bk2.py - BK2 (twai_cavbreak.note_exit / _exiting / no_recharge; hooks in twai_cavexit.f5_out and
twai_spearsongen's losing rider fall back). Game test 07.12. battle C: A1.10 lost against E1.10, CX1 took it out, SPG1
held it 30 s behind the spears A1.5, and the hammer's "confronts chaser E1.10" sent the wavering rider straight back
in; E1.1 joined and it broke. BK2: BK1's rule 3 lock (15 s, no re-charge into the riders it left) also after a losing
exit, starting when the exit is over. Frames of test_twai_bk1.py (CH1 scenes) and test_twai_cx1.py (losing rider).
Start: python twai_dev\\tests\\test_twai_bk2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_cavbreak as BK
import twai_cavcycle as CC
import twai_cavhold as CH
import twai_spearring as SR
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.9 Numidian riders (8.0 m/s); E1.3 cataphracts (5.6); A1.2 principes, A1.3 hoplites (spears); A1.4, A1.6 Equites.
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Rom_Equites", "cav"), "A1.6": ("Rom_Equites", "cav"),
         "A1.9": ("Aux_Gre_Num_Cav", "cav"), "E1.2": ("3c_Ala_Noble_Steppe_Cataphracts", "cav"),
         "E1.3": ("3c_Ala_Noble_Steppe_Cataphracts", "cav"), "E1.4": ("3c_Ala_Noble_Steppe_Cataphracts", "cav"),
         "E1.7": ("Gal_Axewarriors", "inf")}
MEN = {"A1.1": 40, "A1.2": 150, "A1.3": 150, "E1.7": 150}


def unit(uid, x, z, men=None):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men if men is not None else MEN.get(uid, 100),
            "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"),
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, pos):
    us = [unit(k, v[0], v[1]) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.6": "hammer_left",
               "A1.9": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = {"A1.9": 100}
    return t


def ch_run(t, st, groups):
    gs = copy.deepcopy(groups)
    CH.apply(t, st, gs, t.foes(st))
    return next((g for g in gs if "A1.9" in (g.get("units") or ())), None) or {}


def att(uid, tgt):
    return {"name": "Hammer %s" % uid, "units": [uid], "task": "attack", "target": tgt, "run": True}


LINE = {"A1.1": (0, -70), "A1.2": (-60, 0), "A1.3": (60, 0)}
OUT = dict(LINE, **{"A1.9": (60, -40), "E1.3": (95, -40), "E1.2": (40, 165), "E1.4": (25, 160)})
HAM = [att("A1.9", "E1.3")]
OLD = (BK.BK1_ON, BK.BK2_ON, CH.CH1_ON, CH.CH1B_ON, SR.SR1_ON)
BK.BK1_ON = BK.BK2_ON = CH.CH1_ON = CH.CH1B_ON = SR.SR1_ON = True

print("--- 1. values and the exit record")
check("BK2_ON on by default, the lock is BK1's 15 s (no new threshold)", OLD[1] is True and BK.BK1_NO_S == 15)
lg = []
t = tactician(lg)
BK.note_exit(t, "A1.9", ["E1.3"], 400)
b = t._bk1["u"].get("A1.9") or {}
check("note_exit: record on, exit, enemies E1.3, no end yet", b == {"on": True, "es": ["E1.3"], "end": None,
                                                                   "exit": True}, b)
BK.note_exit(t, "A1.9", ["E1.2"], 401)
check("a second exit while the first runs adds its riders (E1.2, E1.3)", t._bk1["u"]["A1.9"]["es"] == ["E1.2", "E1.3"],
      t._bk1["u"]["A1.9"])
t._f5 = {"out": {"A1.9": {"why": "losing"}}}
check("_exiting: F5's losing out record counts", BK._exiting(t, "A1.9") is True)
t._f5 = {"out": {"A1.9": {"why": "time"}}}
check("_exiting: an F5 out record for time (cycle) does not count", BK._exiting(t, "A1.9") is False)
t._spg1 = {"fall": {"A1.9": {"sid": "A1.3"}}}
check("_exiting: SPG1's fall back counts", BK._exiting(t, "A1.9") is True)

print("--- 2. the lock starts when the exit is over (battle C: SPG1 fall back over, hammer confronts chaser)")


def lock_run(bk2=True, fav=False, target="E1.3"):
    BK.BK2_ON = bk2
    lg = []
    t = tactician(lg)
    pos = dict(OUT, **({"A1.4": (70, -40), "A1.6": (80, -50)} if fav else {}))
    ham = [att("A1.9", target)] if target != "E1.3" else HAM
    BK.note_exit(t, "A1.9", ["E1.3"], 400)
    t._spg1 = {"fall": {"A1.9": {"sid": "A1.3"}}}
    out = {400: ch_run(t, scene(400, pos), ham), 410: ch_run(t, scene(410, pos), ham)}
    out["rec410"] = dict(t._bk1["u"].get("A1.9") or {})
    t._spg1 = {"fall": {}}   # SPG1: fall back over (30 s) at 430
    for k in (430, 444, 446):
        out[k] = ch_run(t, scene(k, pos), ham)
    BK.BK2_ON = True
    return t, lg, out


t, lg, out = lock_run()
check("during the fall back (400, 410) no lock group: SPG1 leads, the record stays on",
      out[400] == HAM[0] and out[410] == HAM[0] and out["rec410"].get("on") is True and out["rec410"].get("end") is None,
      (out[400], out[410], out["rec410"]))
w = out[430]
check("fall back over at 430: the hammer attack on E1.3 becomes a CH1 wait without engage reflex",
      w.get("name") == "CH1 A1.9 waits" and w.get("task") == "move" and "engage_within_m" not in w, w)
check("logged once: 'BK2: A1.9 no re-charge into E1.3 for 15 s after its losing exit'",
      lg.count("BK2: A1.9 no re-charge into E1.3 for 15 s after its losing exit") == 1,
      [x for x in lg if x.startswith(("BK", "CH1"))])
check("still locked at 444 (14 s after the exit ended), free at 446: the attack stands, the record is gone",
      out[444].get("name") == "CH1 A1.9 waits" and out[446] == HAM[0] and "A1.9" not in t._bk1["u"],
      (out[444], out[446]))
t0, lg0, out0 = lock_run(bk2=False)
check("BK2 off: no record, the hammer attack stands at once (old behaviour), no BK2 line",
      "A1.9" not in (t0.__dict__.get("_bk1") or {}).get("u", {}) and out0[430] == HAM[0]
      and not any(x.startswith("BK2") for x in lg0), (out0[430], lg0))
tf, lgf, outf = lock_run(fav=True)
check("local ratio in its favour (A1.4, A1.6 beside it): no lock, the attack stands",
      outf[430] == HAM[0] and not any("no re-charge" in x for x in lgf), outf[430])
BK.BK1_ON = False
tb = tactician([])
BK.note_exit(tb, "A1.9", ["E1.3"], 400)
BK.BK1_ON = True
check("BK1 off: note_exit writes nothing", "_bk1" not in tb.__dict__)

print("--- 3. hooks: CX1's losing out and SPG1's fall back record the exit (full step guard)")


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


CXT = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
       "A1.3": ("Rom_Hastati_Early_Allied", "inf"), "A1.5": ("MERC_Sam_Hired_Riders", "cav"),
       "E1.1": ("Rom_General", "cav"), "E1.2": ("GAR_Gre_Armed_Citizens", "inf")}


def cxu(uid, x, z):
    typ, kind = CXT[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 100, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def step_run(bk2):
    BK.BK2_ON = bk2
    lg = []
    t = T.Tactician(DB, log=lg.append)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    lost = {"A1.5": 8, "E1.1": 1}
    t.losses = lambda uid, now, span=10: lost.get(uid, 0)
    us = [cxu("A1.2", 0, 0), cxu("A1.3", 60, -30), cxu("A1.1", 0, -60), cxu("A1.5", 100, 20), cxu("E1.1", 100, 35),
          cxu("E1.2", -50, 300)]
    us = [dict(u) for u in us]
    st = {"tick": 5, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    err = None
    try:
        t.step(st)
    except Exception as e:  # noqa: BLE001
        err = "%s: %s" % (type(e).__name__, e)
    BK.BK2_ON = True
    return t, lg, err


t, lg, err = step_run(True)
rec = ((t.__dict__.get("_bk1") or {}).get("u") or {}).get("A1.5") or {}
check("Tactician.step, losing rider A1.5 against E1.1: no exception, no BK1 error, CX1 or SPG1 takes it out and the "
      "BK2 exit record names E1.1", err is None and not any("BK1 error" in x for x in lg)
      and any(x.startswith(("CX1: A1.5", "SPG1: A1.5")) for x in lg) and rec.get("exit") and "E1.1" in rec.get("es", ()),
      (err, rec, [x for x in lg if "A1.5" in x or "error" in x][:6]))
t0, lg0, err0 = step_run(False)
check("Tactician.step with BK2 off: no exception, no exit record (old behaviour)",
      err0 is None and "A1.5" not in ((t0.__dict__.get("_bk1") or {}).get("u") or {}), err0)
check("the switch is restored after the runs", BK.BK2_ON is True and CC.F5_OUT_M == 80.0)

BK.BK1_ON, BK.BK2_ON, CH.CH1_ON, CH.CH1B_ON, SR.SR1_ON = OLD
if fails:
    print("RESULT bk2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT bk2: OK (0 errors)")
