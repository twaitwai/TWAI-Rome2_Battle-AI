"""test_twai_gen3c.py - GEN3c (fix 05.12., game test 20261205_live2139): a GEN3 rear strike that has hit is not ended
for a free rider whose eta to the target exceeds the strike time left plus GEN3C_MARGIN_S (twai_genrear._hit_keep).
Switch off gives today. Start: python twai_dev\\tests\\test_twai_gen3c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_tactics as T
import twai_genplus as GNP
import twai_genrear as GR3

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
GNP.GN1_ON = False      # GN1 (pinned pikes, one strike) stays out of the step checks, as in test_twai_h5
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("Rom_Equites", "cav"), "A1.6": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.7": ("Rom_Hastati_Early_Allied", "inf"),
         "E1.1": ("3c_Ala_Armoured_Steppe_Lancers", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.3": ("Aux_Ita_Socii_Extraordinarii", "inf"), "E1.4": ("Gre_Hoplites", "inf")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, scores=None, levels=None, lost=None):
        self.scores, self.levels, self.lost = scores or {}, levels or {}, lost or {}

    def score(self, uid):
        return self.scores.get(uid)

    def level(self, uid):
        return self.levels.get(uid)

    def facts(self, uid):
        return {"lost": self.lost[uid]} if uid in self.lost else {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(scores=None, levels=None, lost=None, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "cav"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(scores if scores is not None else {"E1.2": 20}, levels, lost)
    return t


def base(gen=(0, -70), rider=None, extra=(), gmen=100, bind=True):
    """General behind the line, A1.2 binds the pikes E1.2 at the front (facing the own line), A1.3 on the right."""
    us = [unit("A1.1", gen[0], gen[1], gmen), unit("A1.2", 0, 0 if bind else -80), unit("A1.3", 70, 0),
          unit("A1.4", 0, -60), unit("E1.2", 0, 22)]
    if rider is not None:
        us.append(unit("E1.1", rider[0], rider[1]))
    return us + list(extra)


def call(t, tick, us):
    st = scene(tick, us)
    t.observe(st)
    g = st["by_id"]["A1.1"]
    return GR3.target(t, st, g, t.foes(st), t.own(st)), st


def tid(r):
    return r["id"] if isinstance(r, dict) else ("PASS" if r is GR3.PASS else r)


def started(logs=None, on=True):
    """GEN3 job on E1.2 at tick 10, impact at tick 11 (the general at the rear of E1.2)."""
    GR3.GEN3C_ON = on
    t = tactician(logs=logs)
    call(t, 10, base())
    r, _st = call(t, 11, base(gen=(0, 46)))
    return t, r


class Fake:
    def __init__(self):
        self.lines = []
        self.gen3 = {"said": {}}

    def log(self, x):
        self.lines.append(x)


G, X, E = {"id": "A1.1"}, {"id": "E1.2"}, {"id": "E1.1"}
FAR = (60, 120)   # free rider, eta about 20 s to E1.2 (beyond 9 s left + 3 s)

# ---- constants and docstring
check("switch GEN3C_ON default True, margin GEN3C_MARGIN_S 3 s", GR3.GEN3C_ON is True and GR3.GEN3C_MARGIN_S == 3.0,
      (GR3.GEN3C_ON, GR3.GEN3C_MARGIN_S))
doc = GR3.__doc__ or ""
check("module docstring keeps the owner rules (c), (b), (a) and names GEN3c",
      "(c) The general" in doc and "(b) The target" in doc and "(a) Time" in doc and "GEN3c" in doc, doc[:80])

# ---- the main case: hit, rider far (eta beyond strike left + margin)
logs = []
t, r = started(logs)
check("setup: impact at tick 11 (job hit set, target E1.2)", tid(r) == "E1.2" and GR3.job(t)["hit"] == 11,
      (tid(r), GR3.job(t)))
r, _st = call(t, 12, base(gen=(0, 46), rider=FAR))
check("on: hit strike, free rider about 20 s away: he stays on E1.2 (job kept, gen_strike kept)",
      tid(r) == "E1.2" and GR3.job(t) is not None and t.gen_strike and t.gen_strike[0] == "E1.2", (tid(r), logs[-2:]))
g3c = [x for x in logs if x.startswith("GEN3c:")]
check("log: 'GEN3c: A1.1 stays on E1.2 after the impact (E1.1 N s away, N s strike left)'",
      len(g3c) == 1 and "A1.1 stays on E1.2 after the impact (E1.1 " in g3c[0] and "s strike left)" in g3c[0], g3c)
check("no 'ends the rear strike' line on the far rider", not any("ends the rear strike" in x for x in logs), logs[-3:])
r, _st = call(t, 13, base(gen=(0, 46), rider=FAR))
check("next tick: still on E1.2, the GEN3c line not repeated within GEN3_SAY_S",
      tid(r) == "E1.2" and len([x for x in logs if x.startswith("GEN3c:")]) == 1, logs[-2:])
for k in range(14, 12 + GR3.GEN3_STRIKE_S):
    r, _st = call(t, k, base(gen=(0, 46), rider=FAR))
check("the %d s strike still ends on time (None, '%d s strike over')" % (GR3.GEN3_STRIKE_S, GR3.GEN3_STRIKE_S),
      r is None and GR3.job(t) is None and any("%d s strike over" % GR3.GEN3_STRIKE_S in x for x in logs), logs[-2:])

# ---- switch off: today's end
logs = []
t, r = started(logs, on=False)
r, _st = call(t, 12, base(gen=(0, 46), rider=FAR))
check("off: the same far rider ends the hit strike (None, 'ends the rear strike on E1.2 (E1.1 free')",
      r is None and t.gen_strike is None and any("ends the rear strike on E1.2 (E1.1 free" in x for x in logs)
      and not any(x.startswith("GEN3c:") for x in logs), logs[-2:])
GR3.GEN3C_ON = True

# ---- today's rule stays: near rider, rider on him, no hit yet
logs = []
t, r = started(logs)
r, _st = call(t, 12, base(gen=(0, 46), rider=(-42, 28)))
check("on: hit strike, free rider close (eta within strike left + margin): ends as today",
      r is None and any("ends the rear strike on E1.2 (E1.1 free" in x for x in logs), (tid(r), logs[-2:]))
logs = []
t, r = started(logs)
r, _st = call(t, 12, base(gen=(0, 46), rider=(15, 50)))
check("on: an enemy rider on him (in contact): ends 'is on him' as today",
      r is None and any("E1.1 is on him" in x for x in logs), (tid(r), logs[-2:]))
logs = []
t = tactician(logs=logs)
call(t, 10, base())
r, _st = call(t, 11, base(gen=(0, -60), rider=FAR))
check("on: no impact yet (riding in), far rider catches him: ends as today, no GEN3c line",
      r is None and any("ends the rear strike on E1.2 (E1.1 free" in x for x in logs)
      and not any(x.startswith("GEN3c:") for x in logs), (tid(r), logs[-2:]))

# ---- _hit_keep edges
f = Fake()
j = {"tid": "E1.2", "hit": 11}
check("_hit_keep: eta None (speed unknown) is no keep", GR3._hit_keep(f, G, X, j, E, None, 9, 12) is False)
check("_hit_keep: no rider is no keep", GR3._hit_keep(f, G, X, j, None, 30.0, 9, 12) is False)
check("_hit_keep: eta exactly strike left + margin is no keep, a little more keeps",
      GR3._hit_keep(f, G, X, j, E, 9 + GR3.GEN3C_MARGIN_S, 9, 12) is False
      and GR3._hit_keep(f, G, X, j, E, 9 + GR3.GEN3C_MARGIN_S + 0.5, 9, 12) is True, f.lines)
check("_hit_keep: no hit yet is no keep", GR3._hit_keep(f, G, X, {"tid": "E1.2", "hit": None}, E, 60.0, 10, 12)
      is False)
GR3.GEN3C_ON = False
check("_hit_keep: switch off is no keep", GR3._hit_keep(f, G, X, j, E, 60.0, 9, 12) is False)
GR3.GEN3C_ON = True

# ---- a rider in melee is no threat (today already: is_free_cav, 35 m contact, wider than NR.touching 25 m)
t = tactician()
st = scene(10, base(gen=(0, 46), rider=(100, 40), extra=[unit("A1.5", 100, 10)]))
t.observe(st)
e1 = st["by_id"]["E1.1"]
check("rider 30 m from own A1.5 (beyond NR.touching 25 m, within contacts 35 m) is not free for the timing",
      not t.is_free_cav(e1, t.own(st)), e1)

# ---- not a field battle: unchanged (GEN3 passes)
t = tactician()
t.siege_def = lambda: True
t.siege_att = lambda: False
r, _st = call(t, 10, base())
check("siege (no field battle): GEN3 target() is PASS, no job", r is GR3.PASS and GR3.job(t) is None, tid(r))

# ---- full step guards (Tactician.step). GE3 (the owner's keep-away from faster riders) is off here. In this scene the
# old evade rule acts before GEN3 for the 20 s rider, so on and off give the same group; a safe far rider keeps GEN3.
import twai_genguard as GG  # noqa: E402
GG.GE3_ON = False


def run_step(on, rp):
    GR3.GEN3C_ON = on
    lg, err = [], None
    tt = tactician(logs=lg)
    try:
        tt.step(scene(10, base()))
        tt.step(scene(11, base(gen=(0, 46))))
        tt.step(scene(12, base(gen=(0, 46), rider=rp)))
    except Exception as ex:  # noqa: BLE001
        err = "%s: %s" % (type(ex).__name__, ex)
    return err, lg, {x: g for g in tt.last_groups for x in g["units"]}.get("A1.1") or {}


e_on, l_on, g_on = run_step(True, FAR)
e_off, l_off, g_off = run_step(False, FAR)
check("step guard (20 s rider): no exception, no GEN3 error, on and off give the same general group",
      e_on is None and e_off is None and not any("GEN3: error" in x for x in l_on + l_off)
      and g_on.get("name") == g_off.get("name"), (e_on, e_off, g_on.get("name"), g_off.get("name")))
e_on, l_on, g_on = run_step(True, (100, 160))
check("step (on), safe far rider after the impact: the general's group stays the GEN3 attack on E1.2",
      e_on is None and g_on.get("name") == "General GEN3 rear strike" and g_on.get("target") == "E1.2",
      (e_on, g_on.get("name"), l_on[-2:]))
GR3.GEN3C_ON = True
GG.GE3_ON = True

if fails:
    print("RESULT gen3c: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT gen3c: OK (0 errors)")
