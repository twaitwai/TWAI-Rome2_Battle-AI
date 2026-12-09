"""test_twai_hc1c.py - HC1c (fix after the game test 05.12. evening): shock riders charge in time (twai_hammercommit.py,
hook in Tactician.step; HC1 HC_MELEE_M 60 m, owner 05.12.). a. a rider in contact keeps no hammer move, it attacks the
enemy it touches (safety, cycle and withdraw jobs kept); b. a shock rider with javelins stops throwing and charges from
HC_MELEE_M (u["sp1_charge"], PJ1 melee mode). Real unit json: Gre_Tarantine_Cav = shock_cav with javelins,
AOR_9_Campanian_Cav = missile_cav, Gre_Hoplites = spear. Start: python twai_dev/tests/test_twai_hc1c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_exec as X
import twai_hammercharge as HC
import twai_hammercommit as HCC
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
SHOCK, MISSILE, HOPLITE, PLAIN = "Gre_Tarantine_Cav", "AOR_9_Campanian_Cav", "Gre_Hoplites", "GAR_Gre_Armed_Citizens"
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class H1:
    def level(self, uid):
        return 0

    def score(self, uid):
        return 0

    def note(self, uid):
        return ""

    def facts(self, uid):
        return {}

    def update(self, tac, st):
        pass


def real(uid, x, z, typ, kind, **kw):
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": 100, "routing": False, "moving": False, "visible": True, "ammo": None, "general": False,
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def tactician():
    t = T.Tactician(DB, log=None)
    t.logs = []
    t.log = t.logs.append
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_right"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def scene(us, tick=11, field=True):
    st = {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    if field:
        st["pa1_field"] = True
    return st


def arc(uid="A1.4", name=None):
    return {"name": name or "Hammer %s" % uid, "units": [uid], "task": "move", "to": [200.0, -400.0], "shape": "free",
            "positions": [{"unit": uid, "x": 200.0, "z": -400.0}], "face": [0.0, 30.0], "run": True}


def base(rider_at=(6.0, 34.0), extra=()):
    """A1.2 near the hoplites E1.5 (bearing 180, faces the own army -z); the shock rider A1.4 rides an arc. Default:
    the rider 7 m from E1.5 at its rear flank (124 deg off its facing, melee evidence: an enemy within NR_CLOSE_M)."""
    us = [real("A1.1", 0, -150, "Rom_General", "cav", general=True), real("A1.2", -30, 0, PLAIN, "inf"),
          real("A1.4", rider_at[0], rider_at[1], SHOCK, "cav", ammo=300.0),
          real("E1.5", 0, 30, HOPLITE, "inf", bearing=180.0)]
    return us + list(extra)


def run(groups, us, setup=None, field=True, tick=11):
    t = tactician()
    t.assign["A1.4"] = ("E1.5", 0)
    if setup:
        setup(t)
    st = scene(us, tick, field)
    gs = copy.deepcopy(groups)
    HCC.late(t, st, gs, t.foes(st))
    return gs, t, st


def gof(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or [])), None)


def stay(t):
    t.notes["A1.4"] = HCC.F5_STAY + ", enemy cavalry E1.1 within 40 m"


# --- a. a rider in contact attacks --------------------------------------------------------------------------------------
gs, t, st = run([arc()], base())
g = gof(gs, "A1.4")
check("a1 hammer arc, rider 7 m at the rear flank of its target E1.5: attack on E1.5 (name kept), note, 'HC1c:' log",
      g["task"] == "attack" and g["target"] == "E1.5" and g["name"] == "Hammer A1.4"
      and t.notes.get("A1.4", "").startswith("HC1c:") and any(x.startswith("HC1c: A1.4 touches E1.5") for x in t.logs),
      (g, t.logs))
gsn, _, _ = run([arc()], base(rider_at=(0.0, -60.0)))
gsp, _, _ = run([arc()], base(rider_at=(20.0, 40.0)))
gss, _, _ = run([arc()], base(rider_at=(20.0, 40.0)), setup=stay)
check("a2 no contact, or only passing at 22 m (no melee evidence): the arc stays; the same with F5 'stays': attack",
      gof(gsn, "A1.4")["task"] == "move" and gof(gsp, "A1.4")["task"] == "move"
      and gof(gss, "A1.4")["task"] == "attack", (gof(gsn, "A1.4"), gof(gsp, "A1.4"), gof(gss, "A1.4")))
gsh, _, _ = run([arc()], base(rider_at=(0.0, 24.0)))
pike = [dict(u, type="Gre_Foot_Companions") if u["id"] == "E1.5" else u for u in base(rider_at=(7.0, 29.0))]
gsk, _, _ = run([arc()], pike, setup=stay)
check("a3 touching only a spear front (hoplites, 0 deg) or a pike front (82 deg, F5 stay): the move stays (HC1b, D1)",
      gof(gsh, "A1.4")["task"] == "move" and gof(gsk, "A1.4")["task"] == "move", (gof(gsh, "A1.4"), gof(gsk, "A1.4")))
ecav = real("E1.1", 12, 30, SHOCK, "cav", bearing=180.0)
gs, _, _ = run([arc()], base(extra=[ecav]), setup=lambda t: t.assign.pop("A1.4"))
check("a4 touches the hoplites' flank and enemy cavalry, no hammer target: attacks the cavalry (no back turned)",
      gof(gs, "A1.4").get("target") == "E1.1", gof(gs, "A1.4"))
side = real("E1.6", -6, 22, PLAIN, "inf", bearing=180.0)
gs, _, _ = run([arc()], base(rider_at=(0.0, 24.0), extra=[side]))
check("a5 in the hoplites' front (its target) and beside plain foot: attacks the plain foot, never the spear front",
      gof(gs, "A1.4").get("target") == "E1.6", gof(gs, "A1.4"))
kept = []
for name in ("CS1 hunt A1.4", "F5 out A1.4", "Cav group A1.4", "SR1 out A1.4", "PIKE1 out A1.4", "Guard general A1.4"):
    gs, _, _ = run([arc(name=name)], base(), setup=stay)
    kept.append(gof(gs, "A1.4")["task"])
check("a6 safety, cycle, withdraw and GE3 box jobs keep their move in contact, F5 stay or not (CS1, F5 out, CMD4, SR1, "
      "PIKE1, Guard general)", kept == ["move"] * 6, kept)
gs0, _, _ = run([arc(name="Hunt A1.4")], base())
gs1, _, _ = run([arc(name="Hunt A1.4")], base(), setup=stay)
check("a7 a role move other than the hammer: kept, converted only when F5 says 'stays in the melee'",
      gof(gs0, "A1.4")["task"] == "move" and gof(gs1, "A1.4")["task"] == "attack", (gof(gs0, "A1.4"), gof(gs1, "A1.4")))
lure = lambda t: t.chase.__setitem__("A1.4", ("lure", "E1.5", 99))   # noqa: E731
gsl, _, _ = run([arc()], base(), setup=lure)
gsl2, _, _ = run([arc()], base(), setup=lambda t: (lure(t), stay(t)))
check("a8 hammer chaser lure kept (pulls the chaser onto the spears), unless F5 says stay",
      gof(gsl, "A1.4")["task"] == "move" and gof(gsl2, "A1.4")["task"] == "attack", (gof(gsl, "A1.4"), gof(gsl2, "A1.4")))
us = base()
us[0].update(x=6.0, z=36.0)
gs, _, _ = run([arc(uid="A1.1", name="Hammer A1.1"), {"name": "General", "units": ["A1.1"], "task": "move"}], us)
check("a9 the general in contact keeps his move", all(g["task"] == "move" for g in gs), gs)
gs, _, _ = run([arc()], [u if u["id"] != "E1.5" else dict(u, ghost=True, visible=False) for u in base()])
check("a10 a VIS1 ghost at contact range is no contact", gof(gs, "A1.4")["task"] == "move", gof(gs, "A1.4"))
two = dict(arc(), units=["A1.4", "A1.5"], positions=[{"unit": "A1.4", "x": 1, "z": 1}, {"unit": "A1.5", "x": 2, "z": 2}])
gs, _, _ = run([two], base(extra=[real("A1.5", 0, -120, MISSILE, "cav", ammo=10.0)]))
g4, g5 = gof(gs, "A1.4"), gof(gs, "A1.5")
check("a11 two riders in one hammer move: the touching one splits off with the attack, the other keeps the move",
      g4["task"] == "attack" and g5["task"] == "move" and g5["units"] == ["A1.5"]
      and [p["unit"] for p in g5["positions"]] == ["A1.5"], gs)
HCC.HC1C_ON = False
gso, _, _ = run([arc()], base())
HCC.HC1C_ON = True
gsf, _, _ = run([arc()], base(), field=False)
check("a12 switch HC1C_ON off, or no field battle: the move stays (today's behaviour)",
      gof(gso, "A1.4")["task"] == "move" and gof(gsf, "A1.4")["task"] == "move", (gso, gsf))


# --- b. shock riders charge from HC_MELEE_M -----------------------------------------------------------------------------
def atk(uid="A1.4", tgt="E1.5", **kw):
    g = {"name": "Hammer %s" % uid, "units": [uid], "task": "attack", "target": tgt, "run": True,
         "on_target_lost": "nearest"}
    g.update(kw)
    return g


def mark(t, z, tick, uid="A1.4", typ=SHOCK, g=None, ammo=300.0):
    us = [real(uid, 0, 30 - z, typ, "cav", ammo=ammo), real("E1.5", 0, 30, HOPLITE, "inf", bearing=180.0)]
    st = scene(us, tick)
    HCC.late(t, st, [g or atk(uid)], t.foes(st))
    return bool(st["by_id"][uid].get("sp1_charge"))


check("b1 owner 05.12.: HC_MELEE_M is 60 m (was 40 m)", HC.HC_MELEE_M == 60.0, HC.HC_MELEE_M)
t = tactician()
seq = [mark(t, z, k) for k, z in ((1, 61.0), (2, 59.0), (3, 65.0), (4, 89.0), (5, 95.0), (6, 70.0))]
check("b2 shock rider: throws at 61 m, charge mark at 59 m, latched at 65 and 89 m, beyond 89 m a new run-up throws",
      seq == [False, True, True, True, False, False], seq)
check("b3 log 'HC1c: A1.4 stops throwing and charges E1.5 at 59 m'",
      any(x.startswith("HC1c: A1.4 stops throwing and charges E1.5 at 59 m") for x in t.logs), t.logs)
t = tactician()
res = [mark(t, 50.0, 1, uid="A1.5", typ=MISSILE), mark(t, 50.0, 1, ammo=0.0),
       mark(t, 50.0, 1, g=atk(keep_range_m=80.0)), mark(t, 50.0, 1, g=dict(atk(), task="move")),
       mark(t, 50.0, 1, g=atk(melee=True)), mark(t, 50.0, 1, g=dict(atk(), name="Guard general A1.4"))]
check("b4 no mark: missile rider (HC1 decides), no ammunition, kiting group, no attack, SP1 charge, GEN4 guard job",
      res == [False] * 6, res)
HCC.HC1C_SHOCK_ON = False
off = mark(tactician(), 50.0, 1)
HCC.HC1C_SHOCK_ON = True
t = tactician()
us = [real("A1.4", 0, -20, SHOCK, "cav", ammo=300.0), real("E1.5", 0, 30, HOPLITE, "inf", bearing=180.0)]
st = scene(us, 1, field=False)
HCC.late(t, st, [atk()], t.foes(st))
check("b5 switch HC1C_SHOCK_ON off, or no field battle: no charge mark (PJ1 throws until contact as before)",
      not off and not st["by_id"]["A1.4"].get("sp1_charge"), (off, st["by_id"]["A1.4"]))


def exec_mode(z, marked):
    ex = X.Executor()
    us = [real("A1.4", 0, 30 - z, SHOCK, "cav", ammo=300.0, range=80.0), real("E1.5", 0, 30, HOPLITE, "inf",
                                                                             bearing=180.0)]
    st = scene(us, 2)
    st.update({"caps": {"fire"}})
    ex.set_plan({"intent": "t", "groups": [atk()]}, st)
    if marked:
        st["by_id"]["A1.4"]["sp1_charge"] = True
    return (ex.step(st).get("A1.4") or (None, None, None))[2]


modes = [exec_mode(75.0, False), exec_mode(55.0, True)]
check("b6 executor (PJ1): unmarked shock rider at 75 m throws (fire), marked at 55 m charges (melee)",
      modes == ["fire", "melee"], modes)

# --- full step guards -----------------------------------------------------------------------------------------------
def full(us, tick=11):
    t = tactician()
    t.assign["A1.4"] = ("E1.5", 0)
    st = scene(us, tick, field=False)
    t.observe(st)
    plan, _ = t.step(st, {})
    return (plan or {}).get("groups") or t.last_groups, t, st


def plain(us):
    return [dict(u, type=PLAIN) if u["id"] == "E1.5" else u for u in us]


gs, t, st = full(plain(base(rider_at=(-5.0, 24.0))))
g = gof(gs, "A1.4")
check("guard 1 full Tactician.step: the rider 8 m in the front of plain foot E1.5 (no spear) attacks it, charge mark",
      g is not None and g["task"] == "attack" and g["target"] == "E1.5" and st["by_id"]["A1.4"].get("sp1_charge"),
      (g, t.notes.get("A1.4"), [x for x in t.logs if "A1.4" in x][-5:]))
HCC.HC1C_ON = HCC.HC1C_SHOCK_ON = False
gs_off, t_off, st_off = full(plain(base(rider_at=(-5.0, 24.0))))
HCC.HC1C_ON = HCC.HC1C_SHOCK_ON = True
g = gof(gs_off, "A1.4")
check("guard 2 the same step with both switches off: today's hammer move in contact, no mark, no 'HC1c:' line",
      g is not None and g["task"] == "move" and not st_off["by_id"]["A1.4"].get("sp1_charge")
      and not any(x.startswith("HC1c") for x in t_off.logs), (g, [x for x in t_off.logs if "HC1c" in x]))
gs, t, st = full(base(rider_at=(-12.0, 14.0)))
g = gof(gs, "A1.4")
check("guard 3 full step: the rider 20 m in the hoplites' spear front (37 deg) keeps the HC1b ride round (no attack)",
      g is not None and g["task"] == "move" and not any(x.startswith("HC1c: A1.4 touches") for x in t.logs),
      (g, [x for x in t.logs if "A1.4" in x][-4:]))
gs, t, st = full(base(rider_at=(0.0, 82.0)))
g = gof(gs, "A1.4")
check("guard 4 full step: a hammer charge from behind at 52 m keeps SP1's melee flag, no extra 'HC1c:' line",
      g is not None and g["task"] == "attack" and g.get("melee") and not any(x.startswith("HC1c") for x in t.logs),
      (g, [x for x in t.logs if "HC1c" in x]))

print("%d checks, %d failed" % (count[0], len(fails)))
raise SystemExit(len(fails))
