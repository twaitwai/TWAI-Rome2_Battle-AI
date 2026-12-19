"""test_twai_vil5b.py - VIL5 step 4 (points 2 to 4 of the owner game test 07.12., session 20261207_221833, village
defence): spear holders receive the charge (twai_vilsquare hook, twai_vil5.brace), VIL1 reserve and rider attacks pass
OS1's one-per-side rule (twai_oneside._skip, twai_vil5.os1_takes), a lent holder's street is quiet by REPLY1's race
(twai_vildef.threat, twai_vil5.race). Scenes: the real village map of test_twai_vil4h (roman_minor_port_b) and scene 1
of test_twai_os1. Start: python twai_dev\\tests\\test_twai_vil5b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_spearblock").SPR1_ON = False   # SPR1 pin 19.12.: measures VIL5's brace alone (SPR1 also holds against a standing enemy: test_twai_spr1 C4); spear blockers hold since SPR1 (test_twai_spr1)
import copy
import importlib
import os

import twai_oneside as OS
import twai_paths as P
import twai_relief2 as R2
import twai_tactics as T
import twai_vil5 as V5
import twai_vildef as VD
import twai_village as V
import twai_vilsquare as VS

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
HOP, SWORD, PIKE = "Gre_Hoplites", "Rom_Legionaries", "Gre_Bronze_Shield_Pike"   # DeI Rom_Hastati are spears
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_port_b")][0]
VM = V.load(KARTEN, *MAP)
PZ = VM.plaza


def unit(uid, x, z, men=150, typ=None, width=None, bearing=0.0):
    gen = uid == "A1.1"
    typ = typ or ("Ita_Noble_Cav" if gen else "Rom_Hastati")
    role = DB.role_of({"type": typ})
    return {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "inf", "x": float(x),
            "z": float(z), "bearing": bearing, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": gen, "gen_set": True, "width": width, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, pos, typ=None, men=None):
    us = [unit(k, x, z, (men or {}).get(k, 150), (typ or {}).get(k)) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, fat=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (PZ[0], PZ[1]), (300.0, -170.0)
    t.plan = {"intent": "Local plan (village, VIL1): stay.", "posture": "defend", "min_reserve": 0}
    t.roles = {"A1.1": "general"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    s = V.state(t)
    s["model"] = VM
    s["vil4e_latch"] = True
    s["mode"], s["ratio"] = "hold", 0.6
    t.verdict.level = "even"
    t.verdict.update = lambda *a, **k: t.verdict.level
    f = fat or {}
    t.fatigue.level = lambda uid, default=None: f.get(uid, 0.0)
    return t


ENT = {x["name"]: x for x in VS.entries(T.Tactician(DB), scene(1, {}), {}, VM)}
SLOT = {k: x["slot"] for k, x in ENT.items()}


def out(p, name, k):
    x = ENT[name]
    return (p[0] + x["out"][0] * k, p[1] + x["out"][1] * k)


def base():
    return {"A1.1": PZ, "A1.4": SLOT["East street"], "A1.5": SLOT["Northeast street"],
            "A1.8": SLOT["Northwest street"], "A1.7": SLOT["Southwest street"]}


def run(t, pos, n=1, t0=20, typ=None, men=None):
    for i in range(n):
        t.step(scene(t0 + i, pos, typ, men))


def boot(t, pos, typ=None):
    run(t, dict(pos, **{"E1.50": (PZ[0] + 600, PZ[1] - 400)}), 1, t0=10, typ=typ)
    by_e = {x["e"]: x for x in ENT.values()}
    for uid, e in V.state(t)["vil4e"]["hold"].items():
        pos[uid] = by_e[e]["slot"]


def groups(t):
    return {u: g for g in t.last_groups for u in g["units"]}


def holder_of(t, name):
    e = ENT[name]["e"]
    return next((u for u, x in V.state(t)["vil4e"]["hold"].items() if x == e), None)


def errors(lg):
    return [x for x in lg if "VIL5: error" in x or "VIL4h: error" in x or "VIL1 error" in x or "OS1: error" in x]


try:
    print("--- 0. switches")
    check("switches default on (VIL5_BRACE_ON, VIL5_SIDE_ON, VIL5_QUIET_ON)",
          V5.VIL5_ON and V5.VIL5_BRACE_ON and V5.VIL5_SIDE_ON and V5.VIL5_QUIET_ON)

    print("--- 1. point 2: spear holders receive the charge, swords fight as before")

    def charge(holder_typ, dist=28.0):
        lg = []
        t = tactician(lg)
        pos = base()
        typ = {k: holder_typ for k in ("A1.4", "A1.5", "A1.7", "A1.8")}
        boot(t, pos, typ)
        nw = holder_of(t, "Northwest street")
        for i, k in enumerate((dist + 12.0, dist + 6.0, dist)):   # E1.6 comes at the Northwest holder
            pos["E1.6"] = out(SLOT["Northwest street"], "Northwest street", k)
            run(t, pos, 1, t0=21 + i, typ=typ)
        return lg, t, nw, groups(t).get(nw) or {}

    lg, t, nw, g = charge(HOP)
    check("point 2: hoplites hold the Northwest street: E1.6 at 28 m (near, not touching): halt, facing it, no attack",
          g.get("name", "").endswith(" brace") and g.get("task") == "halt"
          and any("receives E1.6" in x for x in lg), (nw, g.get("name"), g.get("task")))
    check("point 2: the brace stays where it stands (no move order in VIL4e's contact band, M1) and faces E1.6",
          not g.get("to") and g.get("face")
          and V._d(tuple(g["face"]), out(SLOT["Northwest street"], "Northwest street", 28.0)) < 3.0,
          (g.get("to"), g.get("face")))
    lg, t, nw, g = charge(PIKE)
    check("point 2: pikes too", g.get("name", "").endswith(" brace"), g.get("name"))
    lg, t, nw, g = charge(SWORD)
    check("point 2: swords keep VIL4e's fight (owner: only spears brace)",
          g.get("name", "").endswith(" fight") and g.get("task") == "attack", (g.get("name"), g.get("task")))
    lg, t, nw, g = charge(HOP, dist=8.0)
    check("point 2: in contact (8 m) the spear holder fights as before", g.get("task") == "attack", g.get("name"))
    lg = []
    t = tactician(lg)
    pos = base()
    typ = {k: HOP for k in ("A1.4", "A1.5", "A1.7", "A1.8")}
    boot(t, pos, typ)
    nw = holder_of(t, "Northwest street")
    pos["E1.6"] = out(SLOT["Northwest street"], "Northwest street", 28.0)
    run(t, pos, 3, t0=21, typ=typ)   # E1.6 stands (or passes by): no charge to receive
    check("point 2: an enemy that does not come at it (standing 28 m off): VIL4e's fight as before (WS1b's closing rule)",
          (groups(t).get(nw) or {}).get("task") == "attack", (groups(t).get(nw) or {}).get("name"))
    V5.VIL5_ON = False
    lg, t, nw, g = charge(HOP)
    check("point 2: switch off: the hoplite holder charges E1.6 at 28 m (the game's A1.6 at 32 m)",
          g.get("task") == "attack", g.get("name"))
    V5.VIL5_ON = True

    print("--- 2. point 3: a VIL1 reserve attack passes OS1 (one per side unless the holder loses)")
    S1 = [unit("A1.3", -9, 52, typ=HOP, width=40.0), unit("A1.2", 0, 0, typ=PIKE, width=40.0),
          unit("A1.6", 40, 74, typ=HOP, width=40.0), unit("E1.7", -29, 49, men=200, typ=SWORD, width=40.0, bearing=90.0)]

    def os1(name):
        lg = []
        st = scene(100, {u["id"]: (u["x"], u["z"]) for u in S1}, typ={u["id"]: u["type"] for u in S1},
                   men={"E1.7": 200})
        for u in st["units"]:
            u["width"] = 40.0
        st["by_id"]["E1.7"]["bearing"] = 90.0
        t = T.Tactician(DB, log=lg.append)
        t.phase, t.phase_since, t.plan = "engage", 0, {"intent": "x", "posture": "attack"}
        t.roles = {"A1.2": "line1", "A1.3": "line1", "A1.6": "line1"}
        t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
        t.init_men = {u["id"]: u["men"] for u in st["units"]}
        t.notes, t.tick = {}, st["tick"]
        g0 = {"name": name, "units": ["A1.6"], "task": "attack", "target": "E1.7", "run": True,
              "on_target_lost": "halt"}
        gs = [copy.deepcopy(g0)]
        OS.apply(t, st, gs, t.foes(st))
        return {x: g for g in gs for x in g["units"]}["A1.6"], lg

    g6, lg = os1("VIL1 reserve A1.6 on E1.7")
    check("point 3: VIL1's reserve A1.6 on E1.7 from A1.3's side (about 20 deg): OS1 sends it to a free side or holds",
          g6.get("attack_from") in ("flank", "rear") or g6.get("name", "").startswith("OS1 holds")
          or g6.get("task") != "attack", (g6, [x for x in lg if "OS1" in x]))
    g6, lg = os1("VIL1 hold square Northwest street A1.6 fight")
    check("point 3: a VIL1 holder's own fight at its slot is not moved (VIL4e's slot task)",
          g6.get("attack_from") is None and g6.get("task") == "attack", g6)
    g6, lg = os1("Relief A1.6")
    check("point 3: an H4 relief keeps its angle (the owner's exception for the reliever)",
          g6.get("attack_from") is None and g6.get("task") == "attack", g6)
    V5.VIL5_ON = False
    g6, lg = os1("VIL1 reserve A1.6 on E1.7")
    check("point 3: switch off: OS1 skips every VIL1 group (the game's stack on E1.6)",
          g6.get("attack_from") is None and g6.get("task") == "attack", g6)
    V5.VIL5_ON = True

    print("--- 3. point 4: a holder's street is quiet unless an enemy gets there before the holder could be back")
    lg = []
    t = tactician(lg)
    sw = ENT["Southwest street"]
    far = out(sw["slot"], "Southwest street", 150.0)   # free, 110 m beyond the street's outer point
    st = scene(30, {"A1.7": sw["slot"], "E1.40": far})
    own, foes = t.own(st), t.foes(st)
    sp = __import__("twai_noretreat").speed(t, st["by_id"]["E1.40"])
    eta = 150.0 / sp
    q1 = VD.threat(t, st, sw, foes, own, 30, back_s=eta - 10.0)
    q2 = VD.threat(t, st, sw, foes, own, 30, back_s=eta + 10.0)
    q0 = VD.threat(t, st, sw, foes, own, 30)
    check("point 4: a free enemy 150 m out that needs %.0f s: the holder back %.0f s earlier: quiet; VIL4h alone "
          "(no race): not quiet" % (eta, 10.0), q1 is None and q0 is not None, (q1, q0))
    check("point 4: the holder would need 10 s more than the enemy: not quiet, the race named",
          q2 is not None and "can reach it in" in q2[1], q2)
    st = scene(31, {"A1.7": sw["slot"], "E1.40": out(sw["slot"], "Southwest street", 50.0)})
    q3 = VD.threat(t, st, sw, t.foes(st), t.own(st), 31, back_s=999.0)
    check("point 4: VIL4h's near rule stays (an enemy within 60 m of the outer point)", q3 is not None
          and "m from it" in q3[1], q3)
    V5.VIL5_ON = False
    st = scene(30, {"A1.7": sw["slot"], "E1.40": far})
    check("point 4: switch off: VIL4h's far rule (free within 200 m) as before",
          VD.threat(t, st, sw, t.foes(st), t.own(st), 30, back_s=eta - 10.0) is not None)
    V5.VIL5_ON = True

    def lend(on):
        V5.VIL5_ON = on
        lg = []
        t = tactician(lg)
        pos = base()
        boot(t, pos)
        east, swh = holder_of(t, "East street"), holder_of(t, "Southwest street")
        pos.update({"E1.9": out(SLOT["East street"], "East street", 6), "E1.40": far,
                    "E1.2": out(SLOT["Northeast street"], "Northeast street", 6),
                    "E1.6": out(SLOT["Northwest street"], "Northwest street", 6)})   # the other holders fight
        st = scene(22, pos)
        t.step(st)
        r = VD.lender(t, st, t.foes(st), R2._mem(t), set(), st["by_id"][east], st["by_id"]["E1.9"], 22)
        V5.VIL5_ON = True
        return r, swh, lg

    r_on, swh, lg = lend(True)
    r_off, _, _ = lend(False)
    check("point 4: the VIL4h lender (H4's last proposal, CMD5b prices it) lends the Southwest holder although a free "
          "enemy stands 150 m out (it cannot get there first); switch off: refused (free within 200 m)",
          r_on is not None and r_on[1]["id"] == swh and r_off is None, (r_on and r_on[1]["id"], r_off, swh))

    print("--- 4. guard: full Tactician.step, switch on and off")
    bad = []
    for on in (True, False):
        V5.VIL5_ON = on
        lg = []
        t = tactician(lg, {"A1.4": 5.0})
        pos = dict(base(), **{"E1.9": out(SLOT["East street"], "East street", 6),
                              "E1.6": out(SLOT["Northwest street"], "Northwest street", 28),
                              "E1.40": far})
        typ = {"A1.8": HOP, "A1.5": PIKE}
        run(t, pos, 12, typ=typ)
        bad += errors(lg)
    V5.VIL5_ON = True
    check("full Tactician.step, VIL5 on and off: no VIL5 / VIL4h / VIL1 / OS1 error; defaults on",
          not bad and importlib.reload(V5).VIL5_BRACE_ON, bad[:3])
except Exception as ex:  # noqa
    import traceback
    traceback.print_exc()
    fails.append("exception %s" % ex)

print("RESULT vil5b: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
raise SystemExit(len(fails))
