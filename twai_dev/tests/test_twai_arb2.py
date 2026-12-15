"""test_twai_arb2.py - ARB2: the last writers F3, F5, FA1, SV1 and MS1 ask the claim registry (twai_arbclaim.py) before
they give a unit a new job. Switches twai_cavcycle.F5_ARB_ON, twai_faceflank.FA1_ARB_ON, twai_mcover.MS1_ARB_ON,
twai_gangup.F3_ARB2_ON (SV1: twai_skirmevade.SV1_ARB_ON of ARB1e, unchanged). Scenes of test_twai_f5, f3, fa1, lc2 and
arb1e; claims of other modules are written by hand (GE1, GE3, H2, MS1, Claude). Each module yields a unit held by a
higher class and takes a free one; an F3 gang rider in melee is not pulled out by F5 (one owner, no ping-pong); the
switches off restore the old behaviour. Start: python twai_dev\\tests\\test_twai_arb2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_pursuit2 as _P2PIN   # noqa: E402
_P2PIN.PU2_PLAYER_HOPELESS_ON = False   # PU2 fix 14.12.: this file expects riders that chase routers; the gate itself is tested in test_twai_pu2_hopeless.py
import copy
import os

import twai_arbclaim as ACL
import twai_arbiter as ARB
import twai_cavcycle as CC
import twai_escortleash as ML
import twai_faceflank as FFL
import twai_gangup as GU
import twai_mcover as MC
import twai_meleecav as MCV
import twai_missiletarget as MTP
import twai_ridertable as RT
import twai_skirmevade as SV
import twai_tactics as T
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # as test_twai_f3
__import__("twai_skirmintent").SV2_CAV_RING = False   # as test_twai_sv1: SV1's own forecast rules

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULT = (CC.F5_ARB_ON, FFL.FA1_ARB_ON, MC.MS1_ARB_ON, GU.F3_ARB2_ON, GU.F3_ARB_ON, SV.SV1_ARB_ON)
T.H1_ON, T.F3_ON, T.F5_ON = False, True, True
ACL.ARB1_ON = True
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, kind, x, z, men=100, **kw):
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, us, **kw):
    st = {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    st.update(kw)
    return st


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


def tactician(logs=None, roles=None, phase="engage", anchor=(0.0, -40.0), face=(0.0, 300.0)):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = anchor, face
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(roles or {})
    t.phase, t.phase_since = phase, 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def by_unit(gs):
    return {x: g for g in gs for x in g["units"]}


def cl(t, uid):
    return ACL.claim_of(t, uid) or {}


def atk(uid, target, name="Hammer", **kw):
    g = {"name": "%s %s" % (name, uid), "units": [uid], "task": "attack", "target": target, "run": True,
         "on_target_lost": "nearest"}
    g.update(kw)
    return g


check("switches on by default: F5_ARB_ON, FA1_ARB_ON, MS1_ARB_ON, F3_ARB2_ON (F3_ARB_ON, SV1_ARB_ON stay on); "
      "OWNERS gives FA1 the class safety (60)", DEFAULT == (True,) * 6 and ACL.cls_of("FA1") == ("safety", 60, 8)
      and ARB.owner_of("FA1 x") == ("FA1", "safety"), (DEFAULT, ACL.cls_of("FA1")))

# --- 1. F5 (scene of test_twai_f5 section 2: a rider 15 s in contact pulls out) -------------------------------------
SAM, CIT = ("MERC_Sam_Hired_Riders", "cav"), ("GAR_Gre_Armed_Citizens", "inf")
F5_ROLES = {"A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right"}
F5_US = [unit("A1.2", "Rom_Hastati_Early_Allied", "inf", 0, 0), unit("A1.3", "Rom_Principes_Early_Allied", "inf", 60, -30),
         unit("A1.5", *SAM, 100, 20), unit("E1.2", *CIT, 100, 35)]
F5_GRP = [atk("A1.5", "E1.2")]


def f5(t, tick, us=F5_US, groups=F5_GRP):
    st = scene(tick, us)
    t.notes = {}
    gs = copy.deepcopy(groups)
    CC.apply(t, st, gs, t.foes(st))
    return by_unit(gs)


def f5_run(held, ticks=16):
    logs = []
    t = tactician(logs, F5_ROLES)
    for k in range(ticks):
        if held and k % 5 == 0:
            ACL.write(t, "A1.5", "GE1", "General GE1 help", k)   # GE1 keeps its emergency claim fresh
        g = f5(t, k)
    return t, g, logs


t, g, logs = f5_run(False)
c = cl(t, "A1.5")
check("F5 free rider: after 15 s in contact 'F5 out A1.5', claim src F5, class cycle, prio 40",
      g["A1.5"]["name"] == "F5 out A1.5" and (c.get("src"), c.get("cls"), c.get("prio")) == ("F5", "cycle", 40), (g, c))
p = t._f5["out"]["A1.5"]["to"]
f5(t, 16, [dict(u, x=p[0], z=p[1]) if u["id"] == "A1.5" else u for u in F5_US])
check("F5 rides in again at the out point: no move this tick, F5's claim released", cl(t, "A1.5") == {}, cl(t, "A1.5"))
RT_ON, RT.F5T1_ON = RT.F5T1_ON, False   # F5T1 pinned off: these checks test ARB2's refusal path (F5T1 does not try)
t, g, logs = f5_run(True)
check("F5 held rider (GE1 emergency 90 > cycle 40): keeps its attack, no pull out, GE1's claim stays, refusal logged",
      g["A1.5"]["name"] == "Hammer A1.5" and "A1.5" not in t._f5["out"] and cl(t, "A1.5").get("src") == "GE1"
      and g["A1.5"].get("cycle") is False and any(x.startswith("ARB1: A1.5 GE1 -> F5 refused") for x in logs),
      (g, t._f5["out"], cl(t, "A1.5"), [x for x in logs if "ARB1" in x]))
CC.F5_ARB_ON = False
t, g, logs = f5_run(True)
CC.F5_ARB_ON = True
check("F5 switch off: the held rider is pulled out as before", g["A1.5"]["name"] == "F5 out A1.5", g)
RT.F5T1_ON = RT_ON

# --- 2. F3 pursuit and angle rule (scenes of test_twai_f3) ----------------------------------------------------------
F3_ROLES = {"A1.5": "hammer_right", "A1.6": "hammer_right"}
ROUT = dict(routing=True, men=40)
GREEK = "GAR_Gre_Armed_Citizens"


def f3(t, tick, us, groups):
    st = scene(tick, us)
    t.tick, t.notes = tick, {}
    gs = copy.deepcopy(groups)
    GU.apply(t, st, gs, t.foes(st))
    return by_unit(gs)


def pur(uid, target):
    return {"name": "Pursuit %s" % uid, "units": [uid], "task": "attack", "target": target, "run": True,
            "pursue": True, "on_target_lost": "halt"}


PUR_US = [unit("A1.5", *SAM, 100, 100), unit("A1.6", *SAM, 130, 100), unit("E1.2", GREEK, "inf", 110, 200, **ROUT),
          unit("E1.3", GREEK, "inf", 200, 230, **ROUT)]
g = f3(tactician(None, F3_ROLES), 1, PUR_US, [pur("A1.5", "E1.2"), pur("A1.6", "E1.2")])
logs = []
t = tactician(logs, F3_ROLES)
ACL.write(t, "A1.6", "GE1", "General GE1 help", 1)
h = f3(t, 1, PUR_US, [pur("A1.5", "E1.2"), pur("A1.6", "E1.2")])
check("F3 pursuit: a free extra pursuer takes the second router; one held by GE1 keeps its pursuit of E1.2 (logged)",
      g["A1.6"]["target"] == "E1.3" and h["A1.6"]["name"] == "Pursuit A1.6" and h["A1.6"]["target"] == "E1.2"
      and any(x.startswith("ARB1: A1.6 GE1 -> F3 refused") for x in logs), (g, h, logs))

E4 = unit("E1.4", "3c_Arm_Azat_Guard", "inf", 0, 200, bearing=180.0)
ANG_US = [unit("A1.5", *SAM, -10, 100), unit("A1.6", *SAM, 20, 110), E4, unit("E1.3", GREEK, "inf", 300, 300)]
ANG_GRP = [atk("A1.5", "E1.4"), atk("A1.6", "E1.4")]


def angles(held):
    t = tactician(None, F3_ROLES)
    if held:
        ACL.write(t, "A1.5", "H2", "H2 side job", 1)
    return f3(t, 1, ANG_US, ANG_GRP)


g = angles(False)
check("F3 angle rule, free: the nearer A1.6 keeps its attack, A1.5 comes from a flank or the rear (as test_twai_f3)",
      g["A1.6"].get("attack_from") is None and g["A1.5"].get("attack_from") in ("flank", "rear"), g)
g = angles(True)
check("F3 angle rule, A1.5 held by H2 (shape 50, equal waits): A1.5 not re-aimed, its angle counts, so A1.6 moves",
      g["A1.5"]["name"] == "Hammer A1.5" and g["A1.5"].get("attack_from") is None
      and (g["A1.6"].get("attack_from") in ("flank", "rear") or g["A1.6"]["name"].startswith("F3 side")), g)
GU.F3_ARB2_ON = False
g = angles(True)
GU.F3_ARB2_ON = True
check("F3 switch F3_ARB2_ON off: the held A1.5 is re-aimed as before", g["A1.5"].get("attack_from") in ("flank", "rear"), g)


# --- 3. FA1 (scene of test_twai_fa1 A1: shock cavalry charges in from the right) -------------------------------------
class Tac:
    def __init__(self):
        self.db, self.h1, self.logs = DB, H1(), []

    def log(self, text):
        self.logs.append(text)


HOLD = [{"name": "others", "units": ["A1.2"], "task": "halt"}]


def cav_right(tick):
    return [unit("A1.2", "3c_Ala_Alani_Swordsmen", "inf", 0, 0, men=120, width=40.0),
            unit("E1.3", "3c_Ala_Armoured_Steppe_Lancers", "cav", 110 - 10 * tick, 0, men=120, width=40.0)]


def fa1(tac, ticks, claim=None):
    out = None
    for k in ticks:
        if claim and k == claim[2]:
            ACL.write(tac, "A1.2", claim[0], claim[1], k)
        st = scene(k, cav_right(k))
        out = dict(FFL.apply(tac, st, HOLD, [u for u in st["units"] if u["side"] == "E"]))
    return (out.get("A1.2") or (None, None))[1], tac


f, tac = fa1(Tac(), (1, 2))
check("FA1 free holder: turns to the charging lancers", f == "E1.3", f)
f, tac = fa1(Tac(), (1, 2), ("GE1", "General GE1 help", 1))
check("FA1 holder with an emergency claim (GE1 90 > safety 60): no turn, no refusal line (only a candidate)",
      f is None and not any("-> FA1 refused" in x for x in tac.logs), (f, tac.logs))
f, tac = fa1(Tac(), (1, 2, 3), ("Claude", "Claude: hold the hill", 3))
check("FA1 running turn: a Claude directive claim (80) appears, the turn ends, logged 'ARB1: A1.2 Claude -> FA1 refused'",
      f is None and "A1.2" not in tac._fa1["cur"] and any(x.startswith("ARB1: A1.2 Claude -> FA1 refused") for x in tac.logs),
      (f, tac._fa1["cur"], tac.logs))
f1, _t = fa1(Tac(), (1, 2), ("MS1", "MS1 escort of A1.8", 1))
f2, _t = fa1(Tac(), (1, 2), ("H2", "H2 fill", 1))
check("FA1 equal (MS1 safety 60) or lower (H2 shape 50) claim: still turns in place, writes no claim",
      f1 == "E1.3" and f2 == "E1.3" and cl(_t, "A1.2").get("src") == "H2", (f1, f2, cl(_t, "A1.2")))
FFL.FA1_ARB_ON = False
f, tac = fa1(Tac(), (1, 2), ("GE1", "General GE1 help", 1))
FFL.FA1_ARB_ON = True
check("FA1 switch off: the held holder turns as before", f == "E1.3", f)

# --- 4. MS1 (scene of test_twai_lc2 section 5: javelins A1.8 ahead, free enemy cavalry E1.3) -------------------------
SWORD, SPEAR, CAV, GEN, JAV = ("Gal_Shortswordsmen", "inf"), ("Rom_Hastati", "inf"), ("Gal_Medium_Cav", "cav"), \
    ("Rom_General", "cav"), ("Gal_Karian_Skirmishers", "ranged")
MS_ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "line1", "A1.6": "line2", "A1.8": "missile",
            "A1.9": "line2"}


def ms_units(threat=True):
    us = [unit("A1.1", *GEN, 0, -80), unit("A1.2", *SWORD, 220, 0, men=150), unit("A1.3", *SWORD, 0, 0, men=150),
          unit("A1.5", *SPEAR, 100, 0, men=150), unit("A1.6", *SWORD, 230, -60, men=150),
          unit("A1.9", *SWORD, 260, -50, men=150), unit("A1.8", *JAV, 300, 50, men=150),
          unit("E1.1", *SWORD, 0, 400, men=150)]
    return us + ([unit("E1.3", *CAV, 300, 300, men=150)] if threat else [])


def line(name, uids, z=0.0):
    return {"name": name, "units": list(uids), "task": "move", "to": [0, z], "shape": "line", "face": [0, 300],
            "run": False, "engage_within_m": 40.0}


def ms(t, tick, threat=True):
    st = scene(tick, ms_units(threat))
    t.notes, t.tick = {}, tick
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    gs = [line("Line 1", ["A1.2", "A1.3", "A1.5"]), line("Line 2", ["A1.6", "A1.9"], -60),
          {"name": "Missiles A1.8", "units": ["A1.8"], "task": "halt"}]
    ml1, ML.ML1_ON = ML.ML1_ON, False   # pinned as test_twai_lc2 (the escort goes ahead while E1.3 is free)
    mtp, MTP.MTP1_ON = MTP.MTP1_ON, False   # MTP1 (owner 06.12.) keeps A1.8 covered near own foot without a threat
    try:
        MC.cover_groups(t, st, gs, t.foes(st))
    finally:
        ML.ML1_ON, MTP.MTP1_ON = ml1, mtp
    return {u: g["name"] for g in gs for u in g["units"]}


def ms_tac(logs=None):
    t = tactician(logs, MS_ROLES, anchor=(0.0, 0.0))
    t.front_ref = None
    return t


t = ms_tac()
o = ms(t, 60)
c9, c8 = cl(t, "A1.9"), cl(t, "A1.8")
check("MS1 free: the nearest line 2 unit A1.9 escorts A1.8, claim src MS1, class safety, why 'MS1 escort of A1.8'",
      o["A1.9"] == "Escort of A1.8" and (c9.get("src"), c9.get("cls"), c9.get("why")) == ("MS1", "safety", "MS1 escort of A1.8"),
      (o, c9))
check("MS1 free: the missiles are taken too (wait or covered) with an MS1 claim",
      o["A1.8"].startswith(("Missiles wait", "Missiles covered")) and c8.get("src") == "MS1", (o, c8))
o = ms(t, 61, threat=False)
check("MS1 threat gone: the escort goes back, MS1's claims of A1.9 and A1.8 released",
      o["A1.9"] == "Line 2" and cl(t, "A1.9") == {} and cl(t, "A1.8") == {}, (o, ACL.registry(t)))
t = ms_tac()
ACL.write(t, "A1.9", "GE3", "guard on E1.3", 60)
o = ms(t, 60)
check("MS1 escort candidate A1.9 held by GE3 (emergency): skipped, A1.6 escorts, GE3's claim stays",
      o["A1.9"] == "Line 2" and o["A1.6"] == "Escort of A1.8" and cl(t, "A1.9").get("src") == "GE3", (o, ACL.registry(t)))
logs = []
t = ms_tac(logs)
ACL.write(t, "A1.8", "Claude", "Claude: shoot the camp", 60)
o = ms(t, 60)
check("MS1 missiles held by a Claude directive (80): keep their group, refusal logged",
      o["A1.8"] == "Missiles A1.8" and cl(t, "A1.8").get("src") == "Claude"
      and any(x.startswith("ARB1: A1.8 Claude -> MS1 refused") for x in logs), (o, logs))
t = ms_tac()
o0 = ms(t, 60)
ACL.write(t, "A1.9", "GE1", "General GE1 help", 61)
o = ms(t, 61)
check("MS1 kept escort A1.9 taken by a higher claim (GE1): let go, the next candidate A1.6 escorts",
      o0["A1.9"] == "Escort of A1.8" and o["A1.9"] == "Line 2" and o["A1.6"] == "Escort of A1.8"
      and t.mc_escort.get("A1.8") == "A1.6" and cl(t, "A1.9").get("src") == "GE1", (o0, o, t.mc_escort))
MC.MS1_ARB_ON = False
t = ms_tac()
ACL.write(t, "A1.8", "Claude", "Claude: shoot the camp", 60)
o = ms(t, 60)
MC.MS1_ARB_ON = True
check("MS1 switch off: the held missiles are moved as before", o["A1.8"].startswith(("Missiles wait", "Missiles covered")), o)

# --- 5. SV1 (ARB1e, unchanged; scene of test_twai_arb1e: the general E1.1 charges the javelin riders A1.5) -----------
SV_T = {"A1.1": ("Rom_General", "cav"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
        "A1.4": ("Rom_Hastati_Early_Allied", "inf"), "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav")}


def sv_units():
    raw = (("A1.5", 6, 103, 55, 202.0), ("E1.1", 57, 129, 75, None), ("A1.1", 52, -192, 75, None),
           ("A1.3", 16, -117, 150, 150.0), ("A1.4", 55, -155, 150, 150.0))
    return [unit(i, *SV_T[i], x, z, men=m, ammo=a, moving=True) for i, x, z, m, a in raw]


SV_WAIT = {"name": "Hammer right waits", "units": ["A1.5"], "task": "move", "to": [96.0, -130.0], "shape": "line",
           "face": [96.0, 170.0], "run": False, "engage_within_m": 60}


def sv(claim=None):
    logs = []
    t = tactician(logs, {"A1.1": "general", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_right"}, "advance",
                  (5.0, -100.0), (0.0, 255.0))
    if claim:
        ACL.write(t, "A1.5", claim[0], claim[1], 99)
    st = scene(100, sv_units(), caps={"skirmish", "fire"}, pa1_field=True)
    t.tick, t.notes = 100, {}
    dx, dz = 6 - 57.0, 103 - 129.0
    n = (dx * dx + dz * dz) ** 0.5
    t.poshist["E1.1"] = [(100 - s, 57.0 - dx / n * 8.0 * s, 129.0 - dz / n * 8.0 * s) for s in range(3, -1, -1)]
    gs = [copy.deepcopy(SV_WAIT), {"name": "Line", "units": ["A1.3"], "task": "halt"}]
    SV.apply(t, st, gs, t.foes(st))
    return by_unit(gs)["A1.5"]["name"], t


n1, t1 = sv()
n2, t2 = sv(("GE1", "General GE1 help"))
check("SV1 free rider evades with its claim (safety); one held by GE1 (emergency) keeps its group",
      n1.startswith("Escape SV1") and cl(t1, "A1.5").get("why") == "SV1 evades E1.1"
      and n2 == SV_WAIT["name"] and cl(t2, "A1.5").get("src") == "GE1", (n1, n2, cl(t1, "A1.5")))

# --- 6. no ping-pong: an F3 gang rider in melee and F5's 15 s pull out (scene of test_twai_arb1d, weak riders) -------
ALANI, LEG = ("3c_Ala_Alani_Riders", "cav"), ("Rom_Legionaries", "inf")
GANG_ROLES = {"A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right", "A1.6": "hammer_right", "A1.7": "hammer_right"}
OWN_FOOT = [unit("A1.2", "Rom_Hastati_Early_Allied", "inf", -100, 0), unit("A1.3", "Rom_Hastati_Early_Allied", "inf", -60, 0)]
FAR = unit("E1.3", GREEK, "inf", -300, 400)
E12 = unit("E1.2", *LEG, 200, 250, men=160 if GU.GP.GP2_ON else 60)


def riders(pos):
    return [unit(x, *ALANI, p[0], p[1]) for x, p in zip(("A1.5", "A1.6", "A1.7"), pos)]


START = [(150, 100), (170, 100), (190, 100)]
MELEE = [(195, 240), (205, 240), (200, 236)]


def gang_run(ticks=24):
    """Every tick: fresh Hammer groups, then F3 (GNG.apply) and F5 (CC.apply) as in Tactician.step. Returns the final
    group names per tick, the tactician and its log."""
    logs = []
    t = tactician(logs, GANG_ROLES)
    names = []
    for k in range(1, ticks + 1):
        us = OWN_FOOT + riders(START if k == 1 else MELEE) + [E12, FAR]
        st = scene(k, us)
        t.tick, t.notes = k, {}
        gs = [atk(x, "E1.3") for x in ("A1.5", "A1.6", "A1.7")]
        GU.apply(t, st, gs, t.foes(st))
        CC.apply(t, st, gs, t.foes(st))
        names.append({x: g["name"] for g in gs for x in g["units"] if x.startswith("A1.") and x not in ("A1.2", "A1.3")})
    return names, t, logs


MCAV1 = MCV.MCAV1_ON
MCV.MCAV1_ON = False   # MCAV1 (owner 29.11.): the Alani riders are melee_cav and no longer ride out; this scene tests F5's 15 s pull out
names, t, logs = gang_run()
owners ={x: {ARB.owner_of(n[x])[0] for n in names[1:]} for x in ("A1.5", "A1.6", "A1.7")}
check("no ping-pong: the gang riders in melee keep one owner (F3) every tick for 23 s, F5 never pulls them out",
      all(o == {"F3"} for o in owners.values()) and not any("pulls out" in x for x in logs)
      and all(cl(t, x).get("src") == "F3" for x in ("A1.5", "A1.6", "A1.7")), (owners, [x for x in logs if "F5" in x]))
check("F5's refusals are logged at most once per 10 s per rider ('ARB1: A1.5 F3 -> F5 refused')",
      0 < len([x for x in logs if x.startswith("ARB1: A1.5 F3 -> F5 refused")]) <= 3,
      [x for x in logs if "-> F5 refused" in x])
CC.F5_ARB_ON = False
names, t, logs = gang_run()
CC.F5_ARB_ON = True
check("F5 switch off: as before, F5 pulls a gang rider out while F3 still claims it (two writers on one unit)",
      any(n.get(x, "").startswith("F5 out") for n in names for x in ("A1.5", "A1.6", "A1.7"))
      and any("pulls out" in x for x in logs), names[-1])
MCV.MCAV1_ON = MCAV1

print("%d checks, %d failed" % (count[0], len(fails)))
raise SystemExit(len(fails))
