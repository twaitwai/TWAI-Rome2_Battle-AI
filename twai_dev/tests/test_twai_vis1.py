"""test_twai_vis1.py - VIS1: TWAI uses only enemies it knows (twai_enemyview.py): visible ones, hidden shooters at their
real position, enemies seen earlier as ghosts at the last seen spot, never-seen hidden enemies not at all; a ghost is
dropped when an own unit comes within VIS1_REVEAL_M of its spot. CMD1 board, advance step, start plan frame, BO2 and
FACE1 and the CMD extensions read that view; attack targets are never ghosts. Synthetic states. Start: python test_twai_vis1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_blockswap as BO2
import twai_cmdmiss as CMI
import twai_command as CMD
import twai_enemyview as VI
import twai_exec as X
import twai_faceguard as FG
import twai_startplan as SP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (VI.VIS1_ON, CMD.CMD1_ON, T.H1_ON)
VI.VIS1_ON, CMD.CMD1_ON, T.H1_ON = True, True, False   # the regression may run this file with switches off: pinned
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": "Rom_General", "A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
         "A1.4": "Gal_Axewarriors", "E1.1": "Gre_Royal_Cav", "E1.2": "Gre_Bronze_Shield_Pike",
         "E1.3": "Syr_Greek_Levies", "E1.4": "GAR_Gre_Local_Archers", "E1.5": "Rom_Principes"}
# line 1 spans x -60..60 (centre band -40..40); enemies far in front, E1.4 archers on the right
POS = {"A1.1": (0, -80, 100), "A1.2": (-60, 0, 200), "A1.3": (0, 0, 200), "A1.4": (60, 0, 300),
       "E1.1": (-150, 200, 100), "E1.2": (0, 200, 256), "E1.3": (0, 260, 300), "E1.4": (150, 220, 132),
       "E1.5": (-60, 240, 130)}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1"}


def unit(uid, x, z, men, **kw):
    typ = TYPES[uid]
    role = DB.role_of({"type": typ})
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "ranged" if T.is_missile(role)
         else "inf", "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men,
         "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, kw=None, pos=None):
    kw, pos = kw or {}, dict(POS, **(pos or {}))
    us = [unit(k, v[0], v[1], **dict({"men": POS[k][2]}, **kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since = "advance", 0
    t.init_men = {k: v[2] for k, v in POS.items()}
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    return t


def kn(t, st):
    return {e["id"]: e for e in VI.known(t, st)}


HID = {"visible": False}
print("--- 1. memory: visible, never seen, ghosts, shooters, reveal")
logs = []
t = tactician(logs)
s1 = scene(10, {"E1.3": HID})
k = kn(t, s1)
check("1 a visible enemy is known at its real position (the state dict itself)",
      k.get("E1.2") is s1["by_id"]["E1.2"] and not k["E1.2"].get("ghost"), k.get("E1.2"))
check("2 a hidden enemy never seen is not known", "E1.3" not in k and "E1.3" not in VI.by_id(t, s1), sorted(k))
s2 = scene(11, {"E1.2": HID, "E1.3": HID})
g = kn(t, s2).get("E1.2") or {}
check("3 seen, then hidden: a ghost at the last seen spot with the last men (visible False, seen_tick)",
      g.get("ghost") is True and g.get("visible") is False and (g["x"], g["z"]) == (0.0, 200.0) and g["men"] == 256
      and g.get("seen_tick") == 10, g)
s3 = scene(20, {"E1.2": dict(HID, men=120), "E1.3": HID}, pos={"E1.2": (120, 90)})
g = kn(t, s3).get("E1.2") or {}
check("4 the ghost does not follow the hidden unit (real 120,90 with 120 men; ghost 0,200 with 256)",
      (g.get("x"), g.get("z"), g.get("men")) == (0.0, 200.0, 256), g)
check("5 a new ghost is logged once (rate limited)", sum(1 for l in logs if l.startswith("VIS1: E1.2 out of sight"))
      == 1, logs)
s4 = scene(21, {"E1.3": dict(HID, ammo=300), "E1.4": {"ammo": 1100}})
VI.known(t, s4)
s5 = scene(26, {"E1.3": dict(HID, ammo=240)}, pos={"E1.3": (10, 255)})
k = kn(t, s5)
e3 = k.get("E1.3") or {}
check("6 a hidden enemy never seen that shoots (ammo 300 -> 240) is known at its real position",
      e3.get("shooting") is True and (e3["x"], e3["z"]) == (10.0, 255.0) and not e3.get("ghost"), e3)
check("7 hidden shooter logged", any(l.startswith("VIS1: hidden E1.3 shoots (ammo 300 -> 240)") for l in logs), logs)
t7 = tactician()
VI.known(t7, scene(1, {"E1.5": dict(HID, ammo=130)}))
k7 = kn(t7, scene(6, {"E1.5": dict(HID, ammo=110, men=110)}))
check("8 an ammo drop the casualties explain (pila: ammo == men, both -20) is no shot; one artillery shot without "
      "losses (40 -> 39, 16 men) is a shot", "E1.5" not in k7 and VI._shot((40, 16), 39, 16) and not VI._shot((40, 16), 40, 16),
      k7.get("E1.5"))
s6 = scene(26 + VI.VIS1_SHOOT_HOLD_S + 1, {"E1.3": dict(HID, ammo=240)}, pos={"E1.3": (-100, 300)})
e3 = kn(t, s6).get("E1.3") or {}
check("9 the shooter stops shooting: a ghost at its last shooting spot (10,255), not at the new real one",
      e3.get("ghost") is True and (e3["x"], e3["z"]) == (10.0, 255.0), e3)
s7 = scene(40, {"E1.2": HID, "E1.3": HID}, pos={"A1.3": (0, 165)})
k = kn(t, s7)
check("10 an own unit within the reveal distance of the spot (35 m) drops the ghost, logged", "E1.2" not in k and any(
    l.startswith("VIS1: E1.2 not found at its last seen spot") for l in logs), (sorted(k), logs[-2:]))
check("11 a ghost farther than the reveal distance stays (E1.3 at 10,255, own unit 90 m off)",
      (k.get("E1.3") or {}).get("ghost") is True, k.get("E1.3"))
s8 = scene(41, {"E1.2": HID}, pos={"E1.3": (30, 250)})
e3 = kn(t, s8).get("E1.3") or {}
check("12 seen again: the real position, no ghost", e3 is s8["by_id"]["E1.3"] and not e3.get("ghost"), e3)
VI.known(t, scene(42, {"E1.3": HID}))
k = kn(t, scene(43, {"E1.3": dict(HID, men=0)}))
check("13 a ghost whose unit has no men any more is dropped; a new battle (tick back) clears the memory",
      "E1.3" not in k and "E1.4" not in kn(t, scene(5, {"E1.4": HID})), sorted(k))

print("--- 2. CMD1 board: unseen enemies out, ghosts in at the last seen spot")
t = tactician([])
t.phase = "engage"
b = CMD.update(t, scene(100, {"E1.2": HID}))
S = (b or {}).get("sectors", {})
check("14 a never-seen hidden enemy is not in the sector, its power or the hidden list",
      "E1.2" not in S["centre"]["enemy"] and S["centre"]["hidden"] == [] and "E1.2" not in
      sum((S[s]["enemy"] for s in S), []), S.get("centre"))
t = tactician([])
t.phase = "engage"
c0 = CMD.update(t, scene(200))["sectors"]["centre"]
b = CMD.update(t, scene(201, {"E1.2": HID}, pos={"E1.2": (150, 150)}))
S = b["sectors"]
check("15 a ghost counts in its last seen sector (centre) with its last seen power, listed under hidden; not on "
      "the right where the hidden unit really is", "E1.2" in S["centre"]["enemy"] and "E1.2" in S["centre"]["hidden"]
      and "E1.2" not in S["right"]["enemy"] and S["centre"]["enemy_power"] == c0["enemy_power"], (S, c0))
t = tactician([])
t.phase = "engage"
b = CMD.update(t, scene(300, {"E1.2": HID}, pos={"E1.2": (60, 15)}))
check("16 a never-seen hidden enemy next to own line 1 gives no contact", b["sectors"]["right"]["contact"] == 0,
      b["sectors"]["right"])

print("--- 3. tactician, start plan, BO2, FACE1, executor")
t = tactician([])
VI.known(t, scene(10))
s = scene(11, {k: HID for k in POS if k[0] == "E"}, pos={"E1.2": (300, 0), "E1.3": (300, 20)})
check("17 tac.foes and vis_units never hold a ghost or a hidden unit (attack pickers)",
      t.foes(s) == [] and not [u for u in VI.vis_units(t, s) if u["side"] == "E"] and VI.ghosts(t, s), VI.ghosts(t, s))
_g, warn = X.normalize_plan({"groups": [{"name": "Hit", "units": ["A1.2"], "task": "attack", "target": "E1.2"}]}, s)
check("18 the executor drops an attack on a ghost's id (target not visible)", any("not visible" in w for w in warn), warn)
t.phase, t.step_since, t.anchor = "advance", -999, (0.0, 0.0)
t.update_phase(s, [s["by_id"][k] for k in ("A1.2", "A1.3", "A1.4")], [], None, {})
check("19 advance step without a visible enemy steps towards the ghosts' centre (+z), not to the hidden units (+x)",
      t.anchor[1] > 1.0 and abs(t.anchor[0]) < 0.5 * t.anchor[1], t.anchor)
mc, fwd, _r = SP.frame(t, s)
check("20 start plan frame: forward to the known (ghost) centre, not to the hidden real one", fwd[1] > 0.9, fwd)
d = BO2.enemy_d(t, s, [s["by_id"]["A1.3"]])
check("21 BO2 enemy_d: the distance to the nearest known foot enemy (ghost E1.5 or E1.2 at 200 m), not 300 m",
      d is not None and 190.0 < d < 260.0, d)
pts = FG.seen_points(t, s)
check("22 FACE1 start face points come from the VIS1 ghosts (one memory)", len(pts) == 5 and all(z >= 200 for _x, z in
      pts), pts)

gb = VI.by_id(t, s).get("E1.2") or {}
check("23 hook-time code of a CMD extension (real state) resolves a ghost id to its last seen spot, not the hidden unit",
      (gb.get("x"), gb.get("z")) == (0.0, 200.0) and s["by_id"]["E1.2"]["x"] == 300.0 and CMI._live(t, s, "E1.2"), gb)

print("--- 4. switch off: old behaviour")
VI.VIS1_ON = False
t = tactician([])
t.phase = "engage"
st = scene(100, {"E1.2": HID})
b = CMD.update(t, st)
check("24 off: the hidden enemy counts on the board again (old CMD1)", "E1.2" in b["sectors"]["centre"]["enemy"] and
      "E1.2" in b["sectors"]["centre"]["hidden"], b["sectors"]["centre"])
check("25 off: the views are the state itself, known = every side E unit, no memory",
      VI.units(t, st) is st["units"] and VI.by_id(t, st) is st["by_id"] and len(VI.known(t, st)) == 5
      and "_vis1" not in t.__dict__, t.__dict__.get("_vis1"))

VI.VIS1_ON, CMD.CMD1_ON, T.H1_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
