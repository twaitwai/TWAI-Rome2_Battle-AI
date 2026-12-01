"""test_twai_mm1.py - MM1: melee mode off when a missile rider leaves its charge (twai_meleemode.py, hook at the end of
twai_exec.Executor.order_lines; bridge call o=ID,melee,0|1 in twai_battle4f.lua). Synthetic states (positions in
metres, bearing 0 = facing +z). Start: python twai_dev/tests/test_twai_mm1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_meleemode as MM

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, ammo=None, rng=None, moving=False, men=80, width=30.0, routing=False):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": routing, "moving": moving, "visible": True, "ammo": ammo, "general": False,
            "width": width, "hidden": False, "under_fire": False, "range": rng, "idle": False, "ctl": True,
            "spear": False}


class DB:
    """Stand-in for the tactician's unit data (st["pj2_db"]): role by unit id."""
    roles = {"A1.5": "missile_cav", "A1.6": "melee_cav"}

    def role_of(self, u):
        return self.roles.get(u["id"], "melee_inf")

    def get(self, typ):
        return {"missile": {"range": 85.0}} if typ in ("t_A1.5", "t_A1.6") else {}


LOG = []
CAPS = {"skirmish", "fire", "melee"}


def scene(tick, us, caps=None, field=True):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "pa1_field": field,
          "phase": "battle", "caps": CAPS if caps is None else caps, "pj2_db": DB()}
    return st


def hammer(uid="A1.5", tgt="E1.2"):
    return {"name": "Hammer " + uid, "units": [uid], "task": "attack", "target": tgt, "run": True, "melee": True,
            "hc1": [uid], "on_target_lost": "nearest", "cycle": False}


def move(name, uid="A1.5", to=(0.0, -150.0)):
    return {"name": name, "units": [uid], "task": "move", "to": list(to), "shape": "free", "run": True,
            "positions": [{"unit": uid, "x": to[0], "z": to[1]}], "face": [to[0], to[1] + 100.0]}


def shoot(uid="A1.5", tgt="E1.2"):
    return {"name": "Plan: " + uid, "units": [uid], "task": "attack", "target": tgt, "run": True, "keep_range_m": 70,
            "on_target_lost": "nearest"}


def BASE(rz=0.0, ammo=8, foe_z=200.0):
    """Javelin cavalry A1.5 at (0, rz), its target E1.2 at (0, foe_z), an enemy cavalry E1.3 far away."""
    return [unit("A1.5", "cav", 0, rz, ammo=ammo, rng=85.0, moving=True), unit("E1.2", "inf", 0, foe_z, width=40),
            unit("E1.3", "cav", 600, 600)]


class Run:
    """Executor over ticks with a plan per tick; keeps the order lines per tick."""

    def __init__(self, caps=None, field=True):
        self.ex, self.caps, self.field, self.lines = X.Executor(), caps, field, {}
        self.ex.pj2.log = LOG.append

    def tick(self, t, groups, us):
        st = scene(t, us, self.caps, self.field)
        self.ex.set_plan({"intent": "t", "groups": groups}, st)
        o = self.ex.step(st)
        self.lines[t] = self.ex.order_lines(st, o)
        return o


def mel(lines, uid="A1.5"):
    return [l for l in lines if l.startswith("o=%s,melee," % uid)]


def mine(lines, uid="A1.5"):
    return [l for l in lines if l.startswith("o=%s," % uid)]


# --- A. HC1 hammer charge: fire on the run-in, melee at 40 m, pull out inside the hammer, then the hammer ends
del LOG[:]
r = Run()
r.tick(1, [hammer()], BASE(0.0))
check("A1 run-in 200 m: fire attack, no melee line", any(",attack,E1.2,fire" in l for l in r.lines[1])
      and not mel(r.lines[1]), r.lines[1])
r.tick(2, [hammer()], BASE(165.0))
check("A2 35 m from the target: HC1 melee attack goes out, MM1 tracks it",
      any(l == "o=A1.5,attack,E1.2,melee" for l in r.lines[2]) and "A1.5" in r.ex.mm1.on, (r.lines[2], r.ex.mm1.on))
r.tick(3, [hammer()], BASE(185.0))
check("A3 in contact inside the hammer: no melee,0", not mel(r.lines[3]), r.lines[3])
r.tick(4, [move("F5 out A1.5")], BASE(150.0))
check("A4 F5 pull out inside the hammer cycle: no melee,0", not mel(r.lines[4]) and "A1.5" in r.ex.mm1.on,
      (r.lines[4], r.ex.mm1.on))
r.tick(5, [move("Hammer wait A1.5")], BASE(100.0))
check("A5 hammer ended (wait move): exactly one melee,0 after the move line",
      mel(r.lines[5]) == ["o=A1.5,melee,0"] and mine(r.lines[5])[-1] == "o=A1.5,melee,0", r.lines[5])
r.tick(6, [move("Hammer wait A1.5")], BASE(90.0))
check("A6 next tick: no second melee,0", not mel(r.lines[6]), r.lines[6])
check("A7 log: one MM1 on and one MM1 off line",
      sum(1 for l in LOG if l.startswith("MM1: A1.5 melee mode on")) == 1
      and sum(1 for l in LOG if l.startswith("MM1: A1.5 melee mode off")) == 1, [l for l in LOG if "MM1" in l])

# --- B. SV1 evade after the charge
del LOG[:]
r = Run()
r.tick(1, [hammer()], BASE(170.0))
r.tick(2, [move("Escape SV1 A1.5", to=(0.0, -50.0))], BASE(175.0))
check("B1 SV1 evade move: one melee,0", mel(r.lines[2]) == ["o=A1.5,melee,0"], r.lines[2])
check("B2 log names the SV1 evade", any(l.startswith("MM1: A1.5 melee mode off (SV1 evade") for l in LOG), LOG)

# --- C. ammunition 0: the game keeps melee mode, nothing to send
r = Run()
r.tick(1, [hammer()], BASE(170.0))
on1 = "A1.5" in r.ex.mm1.on
r.tick(2, [move("Hammer wait A1.5")], BASE(100.0, ammo=0))
check("C1 ammunition 0 after the charge: no melee,0, record dropped", on1 and not mel(r.lines[2])
      and "A1.5" not in r.ex.mm1.on, (on1, r.lines[2], r.ex.mm1.on))
r = Run()
r.tick(1, [hammer()], BASE(170.0, ammo=0))
check("C2 ammunition 0 melee charge: not tracked", "A1.5" not in r.ex.mm1.on, r.ex.mm1.on)

# --- D. no cap melee (old pack): no line, one log line
del LOG[:]
r = Run(caps={"skirmish", "fire"})
r.tick(1, [hammer()], BASE(170.0))
r.tick(2, [move("Hammer wait A1.5")], BASE(100.0))
r.tick(3, [move("Hammer wait A1.5")], BASE(90.0))
check("D1 no cap: no melee line", not mel(r.lines[2]) and not mel(r.lines[3]), (r.lines[2], r.lines[3]))
check("D2 no cap: one log line", sum(1 for l in LOG if "no melee call" in l) == 1, LOG)

# --- E. skirmish kept on (shoot task after the charge): missile mode
r = Run()
r.tick(1, [hammer()], BASE(170.0))
r.tick(2, [shoot()], BASE(120.0))
check("E1 shoot task after the charge: skirmish,1 and one melee,0 in the same tick",
      "o=A1.5,skirmish,1" in r.lines[2] and mel(r.lines[2]) == ["o=A1.5,melee,0"], r.lines[2])
r.tick(3, [shoot()], BASE(120.0))
check("E2 SK1 fire attack next tick, no further melee line",
      any(",attack,E1.2,fire" in l for l in r.lines[3]) and not mel(r.lines[3]), r.lines[3])

# --- F. tasks that belong to the game AI or a flight: no line
for task, extra in (("release", {}), ("defend", {"to": [0.0, 0.0], "radius": 40})):
    r = Run()
    r.tick(1, [hammer()], BASE(170.0))
    g = {"name": "G " + task, "units": ["A1.5"], "task": task}
    g.update(extra)
    r.tick(2, [g], BASE(170.0))
    check("F %s task after the charge: no melee line, record dropped" % task,
          not mel(r.lines[2]) and "A1.5" not in r.ex.mm1.on, (r.lines[2], r.ex.mm1.on))

# --- G. module level: fire attack clears, siege untouched, last order popped, non rider ignored
class FakeEx:
    def __init__(self, groups):
        self.mem = {uid: {"group": g} for uid, g in groups.items()}
        self.last = {}
        self.pj2 = type("P", (), {"log": None})()


us = BASE(100.0)
mm, fx = MM.MeleeMode(), FakeEx({"A1.5": shoot()})
mm.lines(fx, scene(1, us), {"A1.5": ("attack", "E1.2", "melee")}, ["o=A1.5,attack,E1.2,melee"])
out = mm.lines(fx, scene(2, us), {"A1.5": ("attack", "E1.2", "fire")}, ["o=A1.5,attack,E1.2,fire"])
check("G1 fire attack line: record off, no extra line (the bridge clears it)", out == [] and not mm.on, (out, mm.on))

mm, fx = MM.MeleeMode(), FakeEx({"A1.5": move("Plan: line")})
mm.lines(fx, scene(1, us, field=False), {"A1.5": ("attack", "E1.2", "melee")}, ["o=A1.5,attack,E1.2,melee"])
out = mm.lines(fx, scene(2, us, field=False), {"A1.5": ("move", 0.0, -150.0, "run")}, [])
check("G2 siege (no pa1_field): nothing tracked, no line", out == [] and not mm.on, (out, mm.on))

mm, fx = MM.MeleeMode(), FakeEx({"A1.5": hammer()})
mm.lines(fx, scene(1, us), {"A1.5": ("attack", "E1.2", "melee")}, ["o=A1.5,attack,E1.2,melee"])
fx.mem["A1.5"]["group"] = {"name": "Plan: A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.2"}
fx.last["A1.5"] = ("attack", "E1.2", "melee")
out = mm.lines(fx, scene(2, us), {"A1.5": ("attack", "E1.2", None)}, [])
check("G3 attack without melee flag outside a charge: melee,0 and the last melee attack forgotten",
      out == ["o=A1.5,melee,0"] and "A1.5" not in fx.last, (out, fx.last))

us6 = [unit("A1.6", "cav", 0, 100, ammo=6, rng=85.0)] + BASE(100.0)[1:]
mm, fx = MM.MeleeMode(), FakeEx({"A1.6": move("Plan: line", uid="A1.6")})
mm.lines(fx, scene(1, us6), {"A1.6": ("attack", "E1.2", "melee")}, ["o=A1.6,attack,E1.2,melee"])
check("G4 melee cavalry with javelins (role melee_cav): not tracked", not mm.on, mm.on)

# --- H. switch off: the old lines exactly
def plain(switch):
    MM.MM1_ON = switch
    try:
        rr = Run()
        rr.tick(1, [hammer()], BASE(170.0))
        rr.tick(2, [move("Hammer wait A1.5")], BASE(100.0))
        return rr.lines[2]
    finally:
        MM.MM1_ON = True


off, on = plain(False), plain(True)
check("H1 switch off: no melee line, the other lines as with the switch on",
      not mel(off) and off == [l for l in on if not l.startswith("o=A1.5,melee,")], (off, on))

# --- I. the Lua bridge source has the call and the cap
lua = open(os.path.join(MOD_CODE, "twai_battle4f.lua"), encoding="utf-8", errors="replace").read()
kinds = [l for l in lua.splitlines() if l.startswith("local NEW_KINDS")]
check("I1 Lua: melee in NEW_KINDS (cap= line and crash guard)", len(kinds) == 1 and '"melee"' in kinds[0], kinds)
check("I2 Lua: exec branch o=ID,melee,0|1 through newcall and set_melee",
      'elseif cmd == "melee" then' in lua and 'newcall("melee", id, "set_melee"' in lua
      and "set_melee(id, uc, f[3] ~= \"0\")" in lua)

print("%d checks, %d failed" % (count[0], len(fails)))
raise SystemExit(len(fails))
