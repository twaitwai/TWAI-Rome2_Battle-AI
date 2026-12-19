"""test_twai_uf2c.py - UF2c: shield formations by distance, a waiting shield unit takes the charge (twai_shieldwait.py,
hooks in Tactician.abilities, the engage Pair, twai_linekeep._pair, twai_front2._take, twai_pairfront._late,
twai_patharound.may_engage, twai_spearblock.hold). Synthetic situations (types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_uf2c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import contextlib
import math
import os

import twai_exec as X
import twai_patharound as PA
import twai_shieldwait as UFC
import twai_spearblock as SPR
import twai_tactics as T
import twai_underfire as UF

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]

SHW = "3c_Pal_Armoured_Swordsmen"      # foot, form_shield_wall (mobile)
SCR = "3c_Gal_Heavy_Gallic_Spearmen"   # foot, form_shield_screen (static)
SW = "Gal_Shortswordsmen"              # foot, no shield formation
ARCH = "3c_Aux_Archers"
GEN = "Rom_General"                    # form_cavalry_testudo
CAV = "Rom_Equites"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


@contextlib.contextmanager
def switch(mod, name, value):
    old = getattr(mod, name)
    setattr(mod, name, value)
    try:
        yield
    finally:
        setattr(mod, name, old)


def unit(uid, typ, x, z, **kw):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) or role == "general" else "ranged" if T.is_missile(role) else "inf"
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 160, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid in ("A1.1", "E1.1"), "width": 32.0, "hidden": False, "under_fire": False,
         "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}


def tactician(logs=None, posture="defend", ai="defender"):
    t = T.Tactician(DB, log=(logs.append if logs is not None else (lambda s: None)))
    t.battle = {"kind": "field", "ai": ai, "battle_type": "land_normal"}
    t.phase, t.phase_since, t.step_since = ("hold" if posture == "defend" else "advance"), 0, 0
    t.plan = {"intent": "x", "posture": posture, "anchor": [0.0, 0.0], "face": [0.0, 300.0]}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1"}
    t.notes, t.tick = {}, 10
    t.power = lambda u: 1.0
    return t


def abil(t, st, g, uid="A1.3"):
    """The ability lines of uid after one abilities() call with group g (the unit's job)."""
    return [x for x in t.abilities(st, [g], t.foes(st)) if x.startswith("o=%s,ability" % uid)]


def standing(t, eid, x, z, tick):
    t.poshist[eid] = [(tick - 6 + k, x, z) for k in range(7)]   # history: it stands (not approaching)


HOLD = {"name": "Line 1", "units": ["A1.3"], "task": "halt"}
ATT = {"name": "Line 1", "units": ["A1.3"], "task": "attack", "target": "E1.2"}

print("--- A. the shield decision in Tactician.abilities")
t = tactician()
st = scene(50, [unit("A1.3", SHW, 0, 0, under_fire=True), unit("E1.7", ARCH, 0, 200), unit("E1.2", SW, 0, 230)])
check("A1 long march: a shield wall unit under fire with every enemy over 120 m away stays out of the shield wall "
      "(the old branch put it on)", abil(t, st, HOLD) == [], abil(t, st, HOLD))
with switch(UFC, "UF2C_ON", False):
    t0 = tactician()
    old = abil(t0, st, HOLD)
check("A2 switch off: the old branch (under fire, no foot within 45 m) puts it on at 200 m",
      old == ["o=A1.3,ability,form_shield_wall"], old)
t = tactician()
t.ability_on["A1.3"] = "form_shield_wall"
st_h = scene(50, [unit("A1.3", SHW, 0, 0, under_fire=True), unit("E1.7", ARCH, 0, 128), unit("E1.2", SW, 0, 230)])
keep = abil(t, st_h, HOLD)
t2 = tactician()
t2.ability_on["A1.3"] = "form_shield_wall"
st_f = scene(50, [unit("A1.3", SHW, 0, 0, under_fire=True), unit("E1.7", ARCH, 0, 140), unit("E1.2", SW, 0, 230)])
gone = abil(t2, st_f, HOLD)
check("A3 hysteresis: once on it stays at 128 m (UF2C_HYST_M 135) and goes off at 140 m",
      keep == [] and gone == ["o=A1.3,ability,form_shield_wall"], (keep, gone))
t = tactician(posture="attack", ai="attacker")
st = scene(50, [unit("A1.3", SHW, 0, 0), unit("E1.2", SW, 0, 100)])
check("A4 attack walk 100 m before his foot, no fire: the mobile shield wall goes on (the last 120 m)",
      abil(t, st, ATT) == ["o=A1.3,ability,form_shield_wall"], abil(tactician(posture="attack"), st, ATT))
t = tactician(posture="attack", ai="attacker")
t.ability_on["A1.3"] = "form_shield_wall"
st = scene(50, [unit("A1.3", SHW, 0, 0), unit("E1.2", SW, 0, 35)])
check("A5 attack walk 35 m before his foot (UF2C_OFF_M 40): the shield wall goes off, the charge goes without it",
      abil(t, st, ATT) == ["o=A1.3,ability,form_shield_wall"], abil(t, st, ATT))
t = tactician(posture="attack", ai="attacker")
st = scene(50, [unit("A1.3", SCR, 0, 0, under_fire=True), unit("E1.2", SW, 0, 100)])
check("A6 a static shield screen stays off on the attack walk (UF2), also under fire", abil(t, st, ATT) == [],
      abil(t, st, ATT))
t = tactician()
st = scene(50, [unit("A1.3", SHW, 0, 0), unit("E1.2", SW, 0, 100)])
t.poshist["E1.2"] = [(44 + k, 0.0, 112.0 - 2.0 * k) for k in range(7)]   # walks at it
closing = abil(t, st, HOLD)
t = tactician()
standing(t, "E1.2", 0.0, 100.0, 50)
stand = abil(t, st, HOLD)
check("A7 waiting, his foot closes at 100 m, no fire: the shield wall goes on; his foot stands at 100 m: it stays off",
      closing == ["o=A1.3,ability,form_shield_wall"] and stand == [], (closing, stand))
t = tactician()
st_u = scene(50, [unit("A1.3", SHW, 0, 0, under_fire=True), unit("E1.7", ARCH, 0, 200)])
t.abilities(st_u, [HOLD], t.foes(st_u))
far_u = UFC.unshielded(t, st_u["by_id"]["A1.3"])
t.ability_on["A1.3"] = "form_shield_wall"
t.abilities(scene(51, [unit("A1.3", SHW, 0, 0, under_fire=True), unit("E1.7", ARCH, 0, 100)]), [HOLD], [])
check("A8 UF1: a shield unit UF2c keeps off (his shooters 200 m away) counts as a unit without one under fire; "
      "within 120 m with the shield on it does not", far_u and not UFC.unshielded(t, st_u["by_id"]["A1.3"]), far_u)
t = tactician()
t.ability_on["A1.3"] = "form_shield_wall"
st_m = scene(50, [unit("A1.3", SHW, 0, 0), unit("E1.2", SW, 0, 20)])
near = abil(t, st_m, HOLD)
with switch(UFC, "UF2C_ON", False):
    t0 = tactician()
    t0.ability_on["A1.3"] = "form_shield_wall"
    old = abil(t0, st_m, HOLD)
check("A9 waiting with the shield wall on, his foot at 20 m (in melee): it stays on (absorbs the charge); off: the "
      "old 45 m drop", near == [] and old == ["o=A1.3,ability,form_shield_wall"], (near, old))
t = tactician()
st = scene(50, [unit("A1.1", GEN, 0, -40), unit("E1.2", SW, 0, 80)])
g1 = {"name": "General", "units": ["A1.1"], "task": "halt"}
rider = abil(t, st, g1, "A1.1")
t = tactician()
st2 = scene(50, [unit("A1.1", GEN, 0, -40, under_fire=True), unit("E1.7", ARCH, 0, 60)])
rider_f = abil(t, st2, g1, "A1.1")
check("A10 the general (cavalry testudo): no testudo for closing foot (riders keep the old rule), under fire at 100 m "
      "it goes on", rider == [] and rider_f == ["o=A1.1,ability,form_cavalry_testudo"], (rider, rider_f))
t = tactician()
wing = unit("A1.3", SHW, 55, 0)
gl = {"name": "Line 1", "units": ["A1.2", "A1.3", "A1.4", "A1.5"], "task": "move", "to": [0.0, 0.0],
      "shape": "line", "face": [0.0, 300.0]}
check("A11 need(): a wing unit on its slot of a 4 unit line group needs no walk (job_need gave 55 m to the centre)",
      UFC.need(t, wing, gl, scene(50, [wing])) < 1.0 < t.job_need(wing, gl, scene(50, [wing])))

print("--- B. the hold of a waiting shield unit")


def waiting(posture="defend", key="form_shield_wall", typ=SHW, e_at=60.0, e_typ=SW, **kw):
    """A tactician whose A1.3 waits with its shield formation on (mark after abilities), his unit E1.2 at e_at."""
    t = tactician(posture=posture)
    st = scene(50, [unit("A1.3", typ, 0, 0, **kw), unit("E1.2", e_typ, 0, e_at)])
    t.ability_on["A1.3"] = key
    t.abilities(st, [HOLD], t.foes(st))
    return t, st


PAIR = {"name": "Pair A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.2", "on_target_lost": "nearest",
        "run": True}
t, st = waiting()
g = UFC.fix(t, st, st["by_id"]["A1.3"], dict(PAIR))
check("B1 a waiting shield wall unit: the Pair attack on his foot 60 m away becomes a halt facing him under the same "
      "name; st['uf2c_wait'] names it", g.get("task") == "halt" and g.get("name") == "Pair A1.3"
      and g.get("face") == [0.0, 60.0] and "target" not in g and "A1.3" in (st.get("uf2c_wait") or ()), (g, st.get("uf2c_wait")))
t, st = waiting(e_at=6.0)
g = UFC.fix(t, st, st["by_id"]["A1.3"], dict(PAIR))
check("B2 the melee runs (his foot touches it, within NR_CLOSE_M): the attack goes through", g.get("task") == "attack", g)
t = tactician()
st = scene(50, [unit("A1.3", SW, 0, 0), unit("E1.2", SW, 0, 60)])
t.abilities(st, [HOLD], t.foes(st))
check("B3 a unit without a shield formation keeps its counter-charge",
      UFC.fix(t, st, st["by_id"]["A1.3"], dict(PAIR)).get("task") == "attack")
t, st = waiting(e_typ=CAV)
check("B4 an attack on his riders is not held (riders: the old rules)",
      UFC.fix(t, st, st["by_id"]["A1.3"], dict(PAIR)).get("task") == "attack")
t, st = waiting()
t.plan["posture"] = "attack"
check("B5 the army attacks (posture attack: UF1/ATR1, DEF2, DA1, SO1): the hold ends",
      UFC.fix(t, st, st["by_id"]["A1.3"], dict(PAIR)).get("task") == "attack")
t, st = waiting()
st["by_id"]["A1.3"]["routing"] = True
rt = UFC.fix(t, st, st["by_id"]["A1.3"], dict(PAIR)).get("task")
t, st = waiting()
t.retreating = {"A1.3"}
check("B6 safety wins: a routing or retreating unit is never held",
      rt == "attack" and UFC.fix(t, st, st["by_id"]["A1.3"], dict(PAIR)).get("task") == "attack")
t, st = waiting()
u = st["by_id"]["A1.3"]
far_ok = PA.may_engage(u, unit("E1.2", SW, 0, 50), st)
touch_ok = PA.may_engage(u, unit("E1.2", SW, 0, 20), st)
cav_ok = PA.may_engage(u, unit("E1.4", CAV, 0, 50), st)
check("B7 executor reflex (twai_patharound.may_engage): no engage on his foot at 50 m, engage once it touches (20 m), "
      "riders as before", far_ok is False and touch_ok is True and cav_ok is True, (far_ok, touch_ok, cav_ok))
with switch(UFC, "UF2C_ON", False):
    t, st = waiting()
    off_g = UFC.fix(t, st, st["by_id"]["A1.3"], dict(PAIR)).get("task")
    off_e = PA.may_engage(st["by_id"]["A1.3"], unit("E1.2", SW, 0, 50), {"uf2c_wait": {"A1.3"}})
check("B8 switch off: no hold, the reflex engages", off_g == "attack" and off_e is True, (off_g, off_e))
t, st = waiting()
with switch(SPR, "settlement", lambda tac, st=None: True):
    h = SPR.hold(t, st, st["by_id"]["A1.3"], st["by_id"]["E1.2"], spot=(0.0, 0.0), post="passage")
check("B9 settlement post (SPR1 hook): a waiting shield unit holds its post like SPR1's spears",
      (h or {}).get("task") == "halt", h)

print("--- C. full steps: a defending line with two shield wall units, his foot walks in")


def frun(on=True, ticks=150, touch=None):
    """Tactician.step with the executor; own units go to their orders, his foot walks at 1.5 m/s to the nearest own
    foot (touch: E1.4 walks into A1.4 instead and stops at 5 m). -> (tactician, logs, per tick {uid: (group, task)})."""
    logs = []
    with switch(UFC, "UF2C_ON", on):
        t = tactician(logs)
        ex = X.Executor()
        t.init_men = {}
        own = {"A1.1": (GEN, 0, -60), "A1.2": (SHW, -35, 0), "A1.3": (SW, 0, 0), "A1.4": (SHW, 35, 0),
               "A1.5": (SW, 70, 0)}
        his = {"E1.1": (GEN, 0, 330), "E1.2": (SW, -35, 220), "E1.3": (SW, 0, 220), "E1.4": (SW, 35, 220),
               "E1.5": (SW, 70, 220)}
        pos = {k: (v[1], v[2]) for k, v in list(own.items()) + list(his.items())}
        typ = {k: v[0] for k, v in list(own.items()) + list(his.items())}
        trace = []
        for k in range(ticks):
            tick = 10 + k
            us = [unit(i, typ[i], *pos[i]) for i in pos]
            st = scene(tick, us)
            t.init_men.update({u["id"]: u["men"] for u in us if u["id"] not in t.init_men})
            plan, _ = t.step(st, ex.status)
            if plan:
                ex.set_plan(plan, st)
            o = ex.step(st)
            gof = {x: (g["name"], g["task"]) for g in (t.last_groups or []) for x in g["units"]}
            trace.append((tick, gof, {x: (o.get(x) or ("-",))[0] for x in own}, dict(t.ability_on)))
            for uid, v in o.items():
                if uid[0] != "A" or not v or v[0] not in ("move", "attack"):
                    continue
                x, z = pos[uid]
                e = st["by_id"].get(v[1]) if v[0] == "attack" else None
                tx, tz = (e["x"], e["z"]) if e else (v[1], v[2])
                d = math.hypot(tx - x, tz - z)
                stop = T.CONTACT * 0.8 if e else 0.0
                if d > stop + 0.1:
                    s = min(d - stop, 2.0)
                    pos[uid] = (x + (tx - x) / d * s, z + (tz - z) / d * s)
            for e in his:
                if e == "E1.1":
                    continue
                x, z = pos[e]
                tgt = touch if (touch and e == "E1.4") else min(
                    (i for i in own if i != "A1.1"), key=lambda i: math.dist(pos[i], (x, z)))
                tx, tz = pos[tgt]
                d = math.hypot(tx - x, tz - z)
                stop = 5.0 if (touch and e == "E1.4") else T.CONTACT * 0.8
                if d > stop:
                    s = min(d - stop, 1.5)
                    pos[e] = (x + (tx - x) / d * s, z + (tz - z) / d * s)
        return t, logs, trace, pos


def attacked(trace, uid):
    """First tick with an attack group or executor attack for uid, else None."""
    return next((tk for tk, gof, o, _a in trace if gof.get(uid, ("", ""))[1] == "attack" or o.get(uid) == "attack"), None)


t1, l1, tr1, p1 = frun(True)
shield_on = {x for _tk, _g, _o, a in tr1 for x, kk in a.items() if kk == "form_shield_wall"}
check("C1 switch on: both shield wall units put the shield wall on before contact and never attack while his foot "
      "has not touched them; the swordsmen without one counter-charge (Pair)",
      shield_on >= {"A1.2", "A1.4"} and attacked(tr1, "A1.2") is None and attacked(tr1, "A1.4") is None
      and attacked(tr1, "A1.3") is not None, (sorted(shield_on), attacked(tr1, "A1.2"), attacked(tr1, "A1.4"),
                                              attacked(tr1, "A1.3")))
check("C2 the hold is logged under the writer's name (UF2c: ... holds instead of Pair ...), the wait once per episode",
      any("UF2c: A1.4 holds instead of Pair A1.4" in x for x in l1)
      and sum(1 for x in l1 if x.startswith("UF2c: A1.4 waits for the charge")) <= 3, [x for x in l1 if "UF2c" in x][:6])
check("C3 the held shield units keep their place: they do not walk to meet his foot (PR1's advance keeps their depth)",
      p1["A1.2"][1] < 10.0 and p1["A1.4"][1] < 10.0, (p1["A1.2"], p1["A1.4"]))
t0, l0, tr0, p0 = frun(False)
check("C4 switch off (old behaviour): the shield wall units counter-charge like the others",
      attacked(tr0, "A1.4") is not None and not any("UF2c" in x for x in l0), attacked(tr0, "A1.4"))
t2, l2, tr2, p2 = frun(True, ticks=170, touch="A1.4")
hit = attacked(tr2, "A1.4")
check("C5 his foot walks into A1.4 and the melee runs: then its attack goes through (and the reflex may engage)",
      hit is not None and any("UF2c: A1.4 melee runs" in x for x in l2), (hit, [x for x in l2 if "A1.4" in x and "UF2c" in x][:5]))

print("RESULT uf2c: %s (%d checks, %d failed)" % ("OK" if not fails else "FAIL", N[0], len(fails)))
raise SystemExit(len(fails))
