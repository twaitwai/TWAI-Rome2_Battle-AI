"""test_twai_vrider.py - VRIDER (owner game test 20261217_220713, battle 1, village nordic_city_b, rider A1.13): a village rider
keeps a committed charge (HC1 definition: an attack on a target within HC_COMMIT_M 60 m, not moving away, not a pike front) until
contact plus the melee time (8 s, 5 s on a spear or pike through twai_cavspear.melee_s), against the VIL1 rider slot, the rear
guard, CMD4 re-targets and FE1 re-picks; only a real emergency (routing, H1 level 4+, URGENT_LOSS) or the groups of the classes exit,
melee, emergency, directive end it. DG1 starts no withdraw of a committed rider. The rear guard keeps its own attack.
Part A is the full Tactician.step guard in a village defence (the competing writer is stubbed at the place of the SN5a gate in
twai_vilcity.finish, the later writers run for real: ARB5 rider rule 7 c, ARB0 meter). Map: nordic_city_b (Attila) else
roman_minor_city_c. Start: python twai_dev\\tests\\test_twai_vrider.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys
import types

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_cavdefence as CD  # noqa: E402
import twai_disengage as DG  # noqa: E402
import twai_disengage2 as D2  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_proxyfight as PF  # noqa: E402
import twai_rearguard as RG  # noqa: E402
import twai_streetcav as SC  # noqa: E402
import twai_streets as STR  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_vil5 as V5  # noqa: E402
import twai_village as V  # noqa: E402
import twai_vilcity as VC  # noqa: E402
import twai_vrider as VR  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


NORDIC = any(x[0].endswith("nordic_city_b") for x in V.minor_maps(PF.KARTEN))
MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("nordic_city_b" if NORDIC else "roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
P = VM.plaza
AR, HO, RI, SPEAR = "3c_Aux_Archers", "Gre_Hoplites", "Rom_Equites", "Rom_Hastati"
RID, TG = "A1.13", "E1.15"
OGATE = CD.gate


def world(rival=None, spear=False, start=-95.0):
    """A village defence (hold mode), the rider RID 45 m from the lone enemy TG; returns (tactician, log, rider, enemy, own, his)."""
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.anchor, t.face = tuple(P), (P[0], P[1] + 400)
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.gabil.avail, t.gabil.known = {}, True
    s = V.state(t)
    s["model"], s["mode"], s["ratio"] = VM, "hold", 0.6
    own = [PF.un("A1.1", "Rom_General", P[0], P[1] + 20, men=100, kind="cav")]
    for i, (dx, dz) in enumerate([(-30, 0), (30, 0), (0, -40), (60, -40)]):
        own.append(PF.un("A1.%d" % (i + 2), HO, P[0] + dx, P[1] + dz, men=160, kind="inf"))
    rid = PF.un(RID, RI, P[0] - 60, P[1] + start, men=80, kind="cav")
    his = [PF.un(TG, SPEAR if spear else AR, P[0] - 60, P[1] - 140, men=100, kind="inf" if spear else "ranged"),
           PF.un("E1.16", AR, P[0] + 250, P[1] - 150, men=100)]
    if spear:
        his[0]["spear"] = True
    t.roles = {"A1.1": "general", RID: "hammer_left"}
    t.roles.update({u["id"]: "line1" for u in own[1:]})
    return t, lg, rid, his[0], own, his


def run(on=True, rival="VIL1 riders A1.13", t0=3, n=22, spear=False, pre=None, hooks=None, start=-95.0, rkind="move",
        speed=7.0, away=False, flipper=False, late=None):
    """Full Tactician.step ticks 101..100+n. Ticks before 100+t0 the rider charges the enemy (a FE1 style attack group), from there
    a rival writer takes the rider (rkind move: a slot point, attack: the other enemy E1.16). Returns a dict of the run."""
    VR.VRIDER_ON = on
    t, lg, r, e, own, his = world(spear=spear, start=start)
    if pre:
        pre(t)

    def gate(tac, st, foes, groups, used):
        groups = OGATE(tac, st, foes, groups, used)
        if late:
            late(tac, st)   # runs after SC.groups and RG.groups of this tick, before VRIDER
        grp = {"name": "FE1 hunt %s" % RID, "units": [RID], "task": "attack", "target": TG, "run": True,
               "on_target_lost": "halt", "cycle": False}
        if st["tick"] >= 100 + t0 and not (flipper and st["tick"] % 2 == 0):   # flipper: the rival writes on odd ticks only
            k = st["tick"]
            grp = {"name": rival, "units": [RID], "task": "move", "to": [P[0] + 170 + 40 * (k % 5), P[1] - 300 - 45 * (k % 3)],
                   "run": True} if rkind == "move" else {"name": rival, "units": [RID], "task": "attack", "target": "E1.16",
                                                          "run": True, "on_target_lost": "halt"}
        out = [dict(g, units=[x for x in g["units"] if x != RID]) for g in groups]
        return [g for g in out if g["units"]] + [grp]

    CD.gate = gate
    hist = []
    try:
        for k in range(1, n + 1):
            st = PF.mkst([u for u in own if u["id"] != RID] + [r] + his, 100 + k)
            if hooks:
                hooks(t, st, k)
            t.step(st, {})
            gg = [g for g in t.last_groups if RID in (g.get("units") or ())]
            d = math.hypot(r["x"] - e["x"], r["z"] - e["z"])
            hist.append((100 + k, round(d), gg[0]["name"] if gg else None, gg[0].get("task") if gg else None,
                         gg[0].get("target") if gg else None))
            for g in gg:
                to = (e["x"], e["z"]) if g.get("task") == "attack" and g.get("target") == TG else \
                    tuple(g["to"]) if g.get("to") else None
                if away and g.get("task") == "attack":
                    to = (e["x"], e["z"] + 400.0)   # the rider turns away from the target while "attacking"
                if to:
                    dd = math.hypot(to[0] - r["x"], to[1] - r["z"])
                    if dd > 1.0:
                        v = min(speed, dd)
                        r["x"] += (to[0] - r["x"]) * v / dd
                        r["z"] += (to[1] - r["z"]) * v / dd
    finally:
        CD.gate = OGATE
        VR.VRIDER_ON = True
    return {"hist": hist, "log": lg, "t": t, "r": r}


def at(h, tick):
    return next(x for x in h["hist"] if x[0] == tick)


def atk(x):
    return x[3] == "attack" and x[4] == TG


def contact_tick(h):
    return next((x[0] for x in h["hist"] if x[1] <= 25), None)


print("--- A. full Tactician.step in a village defence (nordic_city_b or roman_minor_city_c)")
off, on = run(False), run(True)
check("A1 scene: the rider charges the lone enemy from 45 m; control (switch off): the VIL1 slot takes it at 31 m, before contact (the owner's 'ended at 31.0 m')",
      atk(at(on, 101)) and atk(at(on, 102)) and atk(at(off, 102)) and at(on, 101)[1] == 45 and at(off, 103)[1] == 31
      and not atk(at(off, 103)) and at(off, 103)[2].startswith("VIL1"), (at(on, 101), at(off, 103)))
c = contact_tick(on)
check("A3 on: the attack is kept against the slot at 31 m and on every tick to contact (%s)" % c,
      c is not None and all(atk(at(on, k)) for k in range(103, c + 1)), [at(on, k) for k in range(103, (c or 110) + 1)])
inside = [k for k in range(101, 123) if atk(at(on, k)) and at(on, k)[1] <= 25]
check("A4 on: the rider stays 8 s in contact (8 ticks of attack at 25 m or less), then the route goes on",
      len(inside) == 8 and not atk(at(on, c + 8)) and at(on, c + 8)[2].startswith("VIL1"), (inside, at(on, c + 8)))
VR.VRIDER_A5R_ON = False
a5 = run(True)
VR.VRIDER_A5R_ON = True
check("A6 on: the ARB5 rider rule 7 c (30 m) does not hold the charge beyond the melee time",
      not any(atk(at(on, k)) for k in range(c + 8, c + 12)), [at(on, k) for k in range(c + 8, c + 12)])
check("A7 VRIDER_A5R_ON off: the old rule 7 c keeps the charge after the melee time (never ends); on: no new commit during the rest (%d s)" % VR.VRIDER_REST_S,
      atk(at(a5, c + 8)) and atk(at(a5, c + 11)) and all(not atk(at(on, k)) for k in range(c + 8, c + 11)), [at(a5, k) for k in (c + 8, c + 11)])
for nm, rv, rk in (("the rear guard route move", "Rear guard cav A1.13", "move"), ("a CMD4 re-target on E1.16", "CMD4 rear A1.13", "attack")):
    r_on, r_off = run(True, rival=rv, rkind=rk), run(False, rival=rv, rkind=rk)
    check("A9 %s at 31 m: off takes the rider, on keeps the charge to contact" % nm,
          not atk(at(r_off, 103)) and all(atk(at(r_on, k)) for k in range(103, contact_tick(r_on) + 1)), (at(r_off, 103), at(r_on, 103)))
sp_on = run(True, spear=True)
cs = contact_tick(sp_on)
sp_in = [k for k in range(101, 123) if atk(at(sp_on, k)) and at(sp_on, k)[1] <= 25]
check("A10 spear target: 5 s in contact (SP2 through twai_cavspear.melee_s), then released", len(sp_in) == 5 and not atk(at(sp_on, cs + 5)), (sp_in, at(sp_on, cs + 5)))
alt = run(True, rival="VIL1 riders A1.13", t0=3, n=14, flipper=True)
alt_off = run(False, rival="VIL1 riders A1.13", t0=3, n=14, flipper=True)
flip = lambda h: [x for x in h["log"] if "A1.13" in x and x.startswith("ARB0") and ("flips" in x or "ping-pong" in x or "different orders" in x)]  # noqa: E731
check("A11 no ARB0 owner or move flip line for the rider on (rival writes every second tick); the control (off) logs them "
      "(the ARB0b sent-order line needs the executor: the Commander step, not run here)",
      not flip(alt) and len(flip(alt_off)) >= 1, (flip(alt)[:1], flip(alt_off)[:1]))

print("--- A. emergencies and exceptions")


def hook_level(lv):
    box = {"k": 0}

    def h(t, st, k):
        box["k"] = k
        if getattr(t, "h1", None) is not None and not getattr(t.h1, "_vr_patched", False):   # the real H1 object exists after step 1
            t.h1.level = lambda uid: lv if uid == RID and box["k"] >= 3 else 0
            t.h1._vr_patched = True
    return h


h4 = run(True, hooks=hook_level(4))
h3 = run(True, hooks=hook_level(3))
check("B1 H1 level 4 (about to break) ends the commit: the slot takes the rider at 31 m; level 3 does not",
      not atk(at(h4, 103)) and atk(at(h3, 103)), (at(h4, 103), at(h3, 103)))


def hook_loss(n):
    def h(t, st, k):
        t.losses = lambda uid, now, n=n, k=k: n if uid == RID and k >= 3 else 0
    return h


hl = run(True, hooks=hook_loss(T.URGENT_LOSS))
hs = run(True, hooks=hook_loss(T.URGENT_LOSS - 1))
check("B2 URGENT_LOSS men lost in 10 s end the commit, one man less does not", not atk(at(hl, 103)) and atk(at(hs, 103)), (at(hl, 103), at(hs, 103)))
rt = run(True, hooks=lambda t, st, k: st["by_id"][RID].update(routing=True) if k >= 3 else None)
ye = run(True, rival="CX1 exit A1.13")
sc = run(True, late=lambda t, st: SC._mem(t)["rec"].update({RID: {"ph": "fight"}}) if st["tick"] == 103 else None)
check("B3 no commit for a routing rider, for a group of the class emergency (CX1 exit), or for a rider with a street ride record "
      "(twai_streetcav fight/out phase, its own melee clock)",
      not atk(at(rt, 104)) and not atk(at(ye, 103)) and at(ye, 103)[2] == "CX1 exit A1.13" and not atk(at(sc, 103)), (at(rt, 104), at(ye, 103), at(sc, 103)))
far = run(True, start=-30.0, t0=2)   # 110 m from the enemy: the attack is no committed charge
aw = run(True, away=True, t0=3)
kept = lambda h: [x for x in h["log"] if "VRIDER: A1.13 keeps" in x]  # noqa: E731
check("B4 VRIDER keeps nothing outside HC_COMMIT_M (60 m) and nothing while the distance grows on the attack order",
      not kept(far) and at(far, 102)[1] > 60 and not kept(aw) and at(aw, 103)[1] < 60 and kept(on), (at(far, 102), [at(aw, k) for k in (102, 103)]))
VR.VRIDER_ON = True

print("--- B. DG1 (twai_disengage): a lost man is no emergency during a committed charge")
D2.DG1B_ON = False
V5.VIL5_ON = False
DB = PF.DB
TAC = T.Tactician(DB, log=lambda s: None)


def unit(uid, x, z, men=100, kind="cav"):
    return {"id": uid, "side": uid[0], "type": "x", "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0, "men": men,
            "routing": False, "moving": True, "visible": True, "ammo": None, "general": False, "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True}


def dg_run(vr_on, emergency=False):
    """A rider with a started charge (twai_vrider record) 20 m from E1.13 loses one man and gets a move away; returns the repeat ticks."""
    VR.VRIDER_DG1_ON = vr_on
    tac = T.Tactician(DB, log=lambda s: None)
    if emergency:
        tac.losses = lambda uid, now: T.URGENT_LOSS
    com = types.SimpleNamespace(ex=X.Executor(), tac=tac, log=[].append, _dis_t={}, _dis_n={}, _dis_prev={})
    reps = []
    for k in range(8):
        now = 200 + k
        us = [unit(RID, 0, 0, 80 - (1 if k >= 2 else 0)), unit("E1.13", 0, 20)]
        st = {"tick": now, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
        if k == 0:
            VR.start(tac, st, RID, "E1.13", {"name": "Rear guard cav A1.13", "task": "attack", "target": "E1.13"})
        else:
            VR._mem(tac)["rec"][RID]["seen"] = now   # twai_vilcity.finish (VR.keep) refreshes the record every tick
        o = ("move", 0.0, -120.0, "run", 300.0, None)
        if k == 0:
            com.ex.last[RID] = o
            com.ex.sent[RID] = now
        lines = G2.Commander.disengage(com, st, [X.fmt(RID, o)] if k == 0 else [])
        if any(l.startswith("o=%s," % RID) for l in lines):
            reps.append(now)
    VR.VRIDER_DG1_ON = True
    return reps, tac


r_off, _ = dg_run(False)
r_on, tac_on = dg_run(True)
r_em, _ = dg_run(True, emergency=True)
check("C1 control (VRIDER_DG1_ON off): DG1 repeats the pull out after one man lost (the owner's log 'DG1: withdraw ... lost 1 men in 4 s')",
      len(r_off) >= 1, r_off)
check("C2 on: a committed rider gets no DG1 repeat after one man lost; a real emergency (URGENT_LOSS in 10 s) ends the commit and DG1 repeats again",
      r_on == [] and len(r_em) >= 1, (r_on, r_em))

print("--- C. rear guard (twai_rearguard.cavalry): attack kept, no attack/route flip")


def rg_run(on, ticks=4):
    """The intruder E1.1 (cavalry kind) 60 m from rider A1.13; the rider's angle to its front turns from behind (180 deg) to the side
    on tick 1: without the keep the rear guard writes a ride round (a move), with it the attack stays."""
    VR.VRIDER_RG_ON = on
    VR.VRIDER_ON = True
    t, lg, r, e, own, his = world()
    t.siege_roles = {}
    en = PF.un("E1.1", RI, P[0], P[1], men=100, kind="cav")
    en["bearing"] = 0.0
    old = SC.plan_route
    SC.plan_route = lambda *a, **k: ({"knots": [], "names": "n1"}, None)
    res = []
    try:
        for k in range(ticks):
            r["x"], r["z"] = (P[0], P[1] - 60.0) if k < 1 else (P[0] + 52.0, P[1] + 30.0)   # k0: behind (bearing 0 faces +z), k1: its side
            st = PF.mkst(own + [r, en], 300 + k)
            with VC.scope(t, True, st):
                m = RG._mem(t)
                out, taken = {}, set()
                RG.cavalry(t, st, m, st["by_id"]["E1.1"], {"b": "A1.2", "said": set()}, [st["by_id"][RID]], [st["by_id"]["E1.1"]], taken, out)
            res.append(out.get(RID, {}).get("task"))
            rec = VR._mem(t)["rec"].get(RID)
            if rec:
                rec["seen"] = 300 + k   # VR.keep refreshes the record every tick
    finally:
        SC.plan_route = old
        VR.VRIDER_RG_ON = True
    return res


res_on, res_off = rg_run(True), rg_run(False)
check("D1 control (VRIDER_RG_ON off): the rear guard attacks from behind on tick 0, then rides round (move) on tick 1: the flip; "
      "on: it keeps its attack on the next ticks (no route move on the same rider)",
      res_off[0] == "attack" and res_off[1] == "move" and res_on[:3] == ["attack"] * 3, (res_off, res_on))

print("--- D. melee time and the street rider")
spear_t = {"id": "E1.9", "spear": True, "men": 100}
plain_t = {"id": "E1.8", "men": 100}
VR.VRIDER_SPEAR_ON = False
off8 = VR.sc_melee_s(None, {}, spear_t, 8)
VR.VRIDER_SPEAR_ON = True
check("E1 the melee time is 8 s, 5 s on a spear or pike target (twai_cavspear.melee_s, SP2_CONTACT_S); the street rider takes it from "
      "VR.sc_melee_s (switch off: 8 s on a spear, the old behaviour)",
      VR.melee_s(None, {}, plain_t) == 8 and VR.melee_s(None, {}, spear_t) == 5 and VR.sc_melee_s(None, {}, spear_t, 8) == 5 and off8 == 8)


def street_pull(spear):
    """twai_streetcav._rider in the fight phase after 5 s of contact: does it pull out (phase out)?"""
    t, lg, r, e, own, his = world()
    e["spear"] = spear
    r["x"], r["z"] = e["x"], e["z"] - 10.0
    st = PF.mkst(own + [r, e], 500)
    t.city = VM
    m = SC._mem(t)
    rec = {"ph": "fight", "tid": TG, "hit": 495, "cyc": 1, "knots": [(P[0], P[1] - 300.0), (P[0], P[1] - 200.0)], "men0": 80,
           "k": 2, "t": 480, "out": None, "out_t": 0}
    m["rec"][RID] = rec
    old = (SC.pinners, SC.free_cav, SC.SC2.stop, SC.MCV.stays)
    SC.pinners, SC.free_cav, SC.SC2.stop, SC.MCV.stays = (lambda *a: [1]), (lambda *a: False), (lambda *a, **k: False), (lambda *a: False)
    try:
        SC._rider(t, st, m, st["by_id"][RID], rec, [st["by_id"][RID]], [st["by_id"][TG]])
    except Exception as ex:  # noqa
        return "error %r" % (ex,)
    finally:
        SC.pinners, SC.free_cav, SC.SC2.stop, SC.MCV.stays = old
        t.city = None
    return rec["ph"]


check("E2 street rider, 5 s of contact: pulls out against a spear target, keeps fighting a plain one",
      street_pull(True) == "out" and street_pull(False) == "fight", (street_pull(True), street_pull(False)))

print("--- E. lurk place: the plugged knots of the last fight stay (CD_PLUG_KEEP_ON)")


def plug_run(keep):
    CD.CD_PLUG_KEEP_ON = keep
    fake = types.SimpleNamespace(nodes={1: {"c": (0.0, 0.0)}, 2: {"c": (100.0, 0.0)}}, plaza=(50.0, 50.0), is_inside=lambda x, z: True)
    t = types.SimpleNamespace(own=lambda st: [{"id": "A1.2"}])
    old = (CD.STR.edges, CD.STR.locate, CD.STR.path, SC.own_plugs, SC.pinners)
    CD.STR.edges, CD.STR.locate = (lambda c: []), (lambda c, p: ("n", 2))
    CD.STR.path = lambda c, src, N, plugs=(), x=None: (50.0, []) if not plugs else None
    SC.own_plugs, SC.pinners = (lambda tac, own, c, v: {"e1"}), (lambda tac, own, e: ["A1.2"])
    fight = {"id": "E1.4", "x": 100.0, "z": 0.0}
    sizes = []
    try:
        for tick, en in ((600, [fight]), (610, []), (640, [])):
            sizes.append(len(CD.plugged_nodes(t, {"tick": tick}, fake, en)))
    finally:
        CD.STR.edges, CD.STR.locate, CD.STR.path, SC.own_plugs, SC.pinners = old
        CD.CD_PLUG_KEEP_ON = True
    return sizes


pk0, pk = plug_run(False), plug_run(True)
check("F1 off: the plugged set is gone as soon as the fight is (the slot flips back to the plateau); on: it stays CD_PLUG_KEEP_S (30) s, then ends",
      pk0[0] > 0 and pk0[1] == 0 and pk[0] > 0 and pk[1] == pk[0] and pk[2] == 0, (pk0, pk))

print("--- F. switches, defaults, field battles")
tf = T.Tactician(PF.DB, log=lambda s: None)
VR.VRIDER_ON = False
off_id = VR.keep(tf, {"tick": 1}, [], [{"a": 1}], set()) == [{"a": 1}]
VR.VRIDER_ON = True
check("G1 defaults: all VRIDER switches and CD_PLUG_KEEP_ON are True; no record or hold outside a village step (field battle); keep is the "
      "identity with no record or the switch off; no VRIDER error line in the full-step runs",
      all(getattr(VR, n) is True for n in ("VRIDER_ON", "VRIDER_RG_ON", "VRIDER_DG1_ON", "VRIDER_A5R_ON", "VRIDER_SPEAR_ON"))
      and CD.CD_PLUG_KEEP_ON is True and VR.holds(tf, {"tick": 1, "by_id": {}}, RID) is False and VR.released(tf, RID, TG, 1) is False
      and VR.keep(tf, {"tick": 1, "by_id": {}, "units": []}, [], [], set()) == [] and off_id
      and not any("VRIDER: error" in x for x in on["log"] + off["log"] + sp_on["log"]))
print("RESULT vrider: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
