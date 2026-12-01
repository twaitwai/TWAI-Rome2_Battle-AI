"""test_twai_pj1.py - PJ1: pila and javelins are thrown before the charge (twai_throwfirst.py, hook in
twai_exec.Executor.step). Synthetic states: kind and ammo as the bridge reports them, no unit keys in the logic.
Start: python twai_dev/tests/test_twai_pj1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)

import twai_exec as X
import twai_throwfirst as TF

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


KINDS = {"A1.2": "inf", "A1.3": "inf", "A1.4": "cav", "A1.5": "cav", "A1.6": "ranged", "A1.7": "inf",
         "E1.1": "inf", "E1.2": "inf"}


def unit(uid, x, z, ammo=None):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": KINDS[uid], "x": float(x), "z": float(z),
            "bearing": 0.0, "men": 120, "routing": False, "moving": False, "visible": True, "ammo": ammo,
            "general": False, "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": False}


def scene(tick, ammo):
    pos = {"A1.2": (0, 0), "A1.3": (30, 0), "A1.4": (40, 30), "A1.5": (60, 0), "A1.6": (0, -30), "A1.7": (-30, 0),
           "E1.1": (0, 60), "E1.2": (30, 60)}
    us = [unit(k, x, z, ammo.get(k)) for k, (x, z) in pos.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


AMMO = {"A1.2": 120.0, "A1.3": 0.0, "A1.4": 300.0, "A1.5": 300.0, "A1.6": 900.0, "A1.7": None}
PLAN = {"intent": "x", "groups": [
    {"name": "Pila", "units": ["A1.2"], "task": "attack", "target": "E1.1", "cycle": False},
    {"name": "Swords", "units": ["A1.3"], "task": "attack", "target": "E1.1"},
    {"name": "Jav cav", "units": ["A1.4"], "task": "attack", "target": "E1.2", "cycle": False},
    {"name": "Jav cav kiting", "units": ["A1.5"], "task": "attack", "target": "E1.2", "keep_range_m": 80},
    {"name": "Archers", "units": ["A1.6"], "task": "attack", "target": "E1.1"},
    {"name": "Unknown ammo", "units": ["A1.7"], "task": "attack", "target": "E1.1"}]}


def run(on, ticks):
    """ticks: list of ammo dicts; returns (executor, list of order lines per tick)."""
    TF.PJ1_ON = on
    ex = X.Executor()
    st = scene(1, ticks[0])
    ex.set_plan(PLAN, st)
    out = []
    for i, am in enumerate(ticks):
        st = scene(1 + i, am)
        orders = ex.step(st)
        out.append(ex.order_lines(st, orders))
    return ex, out


def lines_of(lines, uid):
    return [l for l in lines if l.startswith("o=%s," % uid)]


# --- 1. switch on, first tick: throwers in fire mode, others unchanged
spent = dict(AMMO, **{"A1.2": 0.0, "A1.4": 0.0})
ex, out = run(True, [AMMO, AMMO, spent, spent, spent])
t0 = out[0]
check("pila foot with ammo attacks in fire mode", lines_of(t0, "A1.2") == ["o=A1.2,attack,E1.1,fire"], t0)
check("melee foot without ammo keeps the plain attack", lines_of(t0, "A1.3") == ["o=A1.3,attack,E1.1"], t0)
check("javelin cavalry with ammo throws first (fire, not melee)",
      lines_of(t0, "A1.4") == ["o=A1.4,attack,E1.2,fire"], t0)
check("archers keep fire mode", lines_of(t0, "A1.6") == ["o=A1.6,attack,E1.1,fire"], t0)
check("unknown ammo (None) keeps the plain attack", lines_of(t0, "A1.7") == ["o=A1.7,attack,E1.1"], t0)
k5 = lines_of(t0, "A1.5")
check("kiting javelin cavalry (keep_range_m) is not changed by PJ1", all(",melee" not in l for l in k5), k5)

# --- 2. while ammo lasts: no resend
check("no resend while ammo lasts", not lines_of(out[1], "A1.2") and not lines_of(out[1], "A1.4"), out[1])

# --- 3. ammo spent: one melee resend, then nothing
check("pila foot gets one melee attack when ammo is spent", lines_of(out[2], "A1.2") == ["o=A1.2,attack,E1.1,melee"],
      out[2])
check("javelin cavalry gets one melee attack when ammo is spent",
      lines_of(out[2], "A1.4") == ["o=A1.4,attack,E1.2,melee"], out[2])
check("melee resend only once", not lines_of(out[3], "A1.2") and not lines_of(out[4], "A1.2"), out[3:])
check("plain melee foot never gets a melee switch", all(not lines_of(o, "A1.3") for o in out[1:]), out)
check("status shows the switch", "javelins spent" in ex.status.get("A1.2", ""), ex.status.get("A1.2"))

# --- 4. switch off: executor modes as before PJ1
ex_off, out_off = run(False, [AMMO, AMMO, spent])
check("off: pila foot plain attack", lines_of(out_off[0], "A1.2") == ["o=A1.2,attack,E1.1"], out_off[0])
check("off: javelin cavalry rides in (melee)", lines_of(out_off[0], "A1.4") == ["o=A1.4,attack,E1.2,melee"],
      out_off[0])
check("off: no resend when ammo is spent", not lines_of(out_off[2], "A1.2"), out_off[2])

# --- 5. ThrowFirst unit checks
tf = TF.ThrowFirst()
check("adjust leaves move orders alone", tf.adjust(unit("A1.2", 0, 0, 50.0), {}, ("move", 1, 2, "run", 0)) ==
      ("move", 1, 2, "run", 0))
check("explicit melee group (charge) is left alone",
      tf.adjust(unit("A1.2", 0, 0, 50.0), {"melee": True}, ("attack", "E1.1", None)) == ("attack", "E1.1", None))
check("ranged kind never touched",
      tf.adjust(unit("A1.6", 0, 0, 0.0), {}, ("attack", "E1.1", "fire")) == ("attack", "E1.1", "fire"))
check("engage reflex attack also throws first",
      tf.adjust(unit("A1.3", 0, 0, 10.0), {"task": "move"}, ("attack", "E1.2", None)) == ("attack", "E1.2", "fire"))
# --- 6. Fix 17.11.: melee fallback when the ammo stalls above 0
def fb_state(tick, ux, uz, ammo, rng=85.0):
    st = scene(tick, {"A1.2": ammo})
    st["by_id"]["A1.2"].update({"x": float(ux), "z": float(uz), "range": rng})
    return st


import twai_pilanow as PN  # noqa: E402
PN.PJ2_ON = False   # PJ2 replaces this 8 s rule by its 12 s rule (checked in test_twai_pj2.py)
tf = TF.ThrowFirst()
st = fb_state(1, 0, 30, 15.0)   # 30 m from E1.1 at (0, 60): in range, not in contact
modes = []
for k in range(12):
    st = fb_state(1 + k, 0, 30, 15.0)
    modes.append(tf.adjust(st["by_id"]["A1.2"], {}, ("attack", "E1.1", None), st, X.CYCLE_CONTACT)[2])
check("stalled ammo in range: fire for 8 s, then melee and it sticks",
      modes[:9] == ["fire"] * 9 and modes[9:] == ["melee"] * 3, modes)
tf = TF.ThrowFirst()
far = [tf.adjust(fb_state(1 + k, 0, -200, 15.0)["by_id"]["A1.2"], {}, ("attack", "E1.1", None),
                 fb_state(1 + k, 0, -200, 15.0), X.CYCLE_CONTACT)[2] for k in range(15)]
check("approach out of throwing range never counts as stalled", far == ["fire"] * 15, far)
tf = TF.ThrowFirst()
stc = fb_state(1, 0, 45, 15.0)   # 15 m from E1.1: melee contact
check("melee contact with ammo left: charge at once",
      tf.adjust(stc["by_id"]["A1.2"], {}, ("attack", "E1.1", None), stc, X.CYCLE_CONTACT)[2] == "melee")

PN.PJ2_ON = True
import importlib  # noqa: E402
importlib.reload(TF)
check("switch PJ1_ON default is True", TF.PJ1_ON is True)

print("%d FAIL" % len(fails))
raise SystemExit(len(fails))
