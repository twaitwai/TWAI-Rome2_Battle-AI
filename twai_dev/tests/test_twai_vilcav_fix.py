"""test_twai_vilcav_fix.py - SCV1 fix, SN4b fix, GE3 FX1 fix, SP2 fix, EL2 fix 09.12. (owner, session 20261209_103058,
the AI attacks the village roman_minor_city_c): in a settlement no frontal rider or elephant charge into spears.
1. SCV1 (twai_siegecav.gen_no, gen_out; SCV1_GEN_ON): the general rides no street strike at a braced spear target or by a
   way through a spear front; in melee with a spear front he is pulled out (GEN4 F6 point), not kept.
2. SN4b (twai_cavapproach.way_blocked; CA_SET_ON): no way round through the front or a filled street: the rider holds.
3. GE3 FX1 (twai_advhint.box_free / set_hold, twai_gen4.guard_fire, twai_genguard._why_not; FX1_SET_ON): the guard box
   gives a javelin rider a fire job on spears, skips spears for riders without javelins and for elephants; GE3 releases.
   SP2 (twai_cavspear.no_recharge; SP2_SET_ON): no recharge into the spears SP2 pulled the rider out of.
4. EL2 (twai_elshock.set_skip; EL2_SET_ON): no charge at braced spears under gang strength 1.0.
Field battles unchanged, every switch off = old behaviour. Part F is the full-step guard (Tactician.step in a village).
Real map roman_minor_port_b (minor_b), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_vilcav_fix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys
import types

import twai_advhint as ADH
import twai_cavapproach as CA
import twai_cavspear as CSP
import twai_elshock as ELS
import twai_gen4 as G4
import twai_genguard as GG
import twai_paths as P
import twai_siegecav as SC
import twai_streets as S
import twai_tactics as T
import twai_village as V

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
UNITS = os.path.join(MOD_CODE, "twai_units.json")
KARTEN = P.data_path(P.game_dir(), "twai_karten")
if not os.path.exists(UNITS) or not os.path.isdir(KARTEN):
    print("SKIP  (no twai_units.json or no twai_karten)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
VM = V.load(KARTEN, "settlement_roman_ports/roman_minor_port_b", "minor_b")
fails, N = [], [0]
# fixture types (test data only): spear/pike block, general, shock rider, elephant, sword foot
HOP, GEN, LAN, ELE, SWO, HAST = ("GAR_Gre_Garrisoned_Hoplites", "Gre_Royal_Cav", "3c_Ala_Armoured_Steppe_Lancers",
                                 "3c_Sas_Armoured_Indian_War_Elephants", "MERC_Ita_Mercenary_Swordsmen", "Rom_Hastati")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


def unit(uid, x, z, typ, kind, men=150, b=0.0, ammo=None, width=None):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": float(b),
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": ammo, "general": uid == "A1.1",
            "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def mkst(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, kind="siege"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (237.0, -61.0), (-124.0, -178.0)
    t.plan = {"intent": "Local plan (village, VIL1): attack by mass", "posture": "attack"}
    t.roles = {}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": kind, "ai": "attacker", "battle_type": "settlement_unfortified" if kind == "siege" else "land"}
    t.gabil.avail = {}
    t.gabil.known = True
    if kind == "siege":
        s = V.state(t)
        s["model"] = VM
        s.update({"amode": "mass", "go": True, "t0": 0, "men": (1592, 1349), "cpm": 4.45})
    return t


def bearing(d):
    return math.degrees(math.atan2(d[0], d[1]))


# a street of the village (edge with a 2 point line): its middle, its direction
ST = next(e for e in S.edges(VM) if e.get("kind") == "street" and len(e.get("line") or []) == 2
          and 25.0 <= (e.get("width") or 0) <= 40.0 and math.dist(e["line"][0], e["line"][1]) > 60.0)
A0, B0 = tuple(ST["line"][0]), tuple(ST["line"][1])
L0 = math.dist(A0, B0)
DIR = ((B0[0] - A0[0]) / L0, (B0[1] - A0[1]) / L0)
MID = ((A0[0] + B0[0]) / 2, (A0[1] + B0[1]) / 2)
FRONT = (MID[0] + DIR[0] * 45, MID[1] + DIR[1] * 45)      # 45 m in front of a block that faces along the street
B = bearing(DIR)


class Avenue:
    """A fake settlement map: one straight 60 m wide street along x (no open area)."""
    streets = [{"id": 1, "kind": "street", "line": [(-300.0, 0.0), (300.0, 0.0)], "width": 60.0, "a": 0, "b": 1,
                "len": 600.0, "pt": (0.0, 0.0)}]
    links = []

    def node_at(self, x, z, near_m=None):
        return None

    def is_inside(self, x, z):
        return True


class Plaza:
    """A fake settlement map: one big open area (every point is in a node outline)."""
    streets, links = [], []

    def node_at(self, x, z, near_m=None):
        return 0

    def is_inside(self, x, z):
        return True


SW = dict(SC=SC.SCV1_GEN_ON, CA=CA.CA_SET_ON, FX=ADH.FX1_SET_ON, SP=CSP.SP2_SET_ON, EL=ELS.EL2_SET_ON)


def switches(on):
    SC.SCV1_GEN_ON = CA.CA_SET_ON = ADH.FX1_SET_ON = CSP.SP2_SET_ON = ELS.EL2_SET_ON = on


try:
    switches(True)
    # ------------------------------------------------------------ 1. SCV1: the general
    print("--- 1. SCV1 fix: the general and spear fronts")
    logs = []
    t = tactician(logs)
    tv = S._TacView(t, VM)
    g = unit("A1.1", FRONT[0] + DIR[0] * 150, FRONT[1] + DIR[1] * 150, GEN, "cav")
    e = unit("E1.1", MID[0], MID[1], HOP, "inf", b=B, width=30.0)
    sw = unit("E1.2", MID[0], MID[1], SWO, "inf", b=B)
    st = mkst(100, [g, e])
    check("SCV1 1a: the general's target is a spear block braced in the street (the target counts): no ride",
          "braced" in (SC.gen_no(tv, st, g, e, [FRONT], [e]) or ""), SC.gen_no(tv, st, g, e, [FRONT], [e]))
    r = unit("A1.4", g["x"], g["z"], LAN, "cav")
    check("SCV1 1b: another rider on the same ride is not filtered (SN4b decides its final approach)",
          SC.gen_no(tv, st, r, e, [FRONT], [e]) is None)
    he = dict(e, id="E1.3", x=MID[0] + DIR[0] * 0.5, z=MID[1] + DIR[1] * 0.5)   # a spear block beside a sword target
    sw = dict(sw, x=MID[0] - DIR[0] * 60, z=MID[1] - DIR[1] * 60)
    why = SC.gen_no(tv, st, g, sw, [(g["x"], g["z"]), FRONT, (sw["x"], sw["z"])], [he, sw])
    check("SCV1 1c: a sword target, but his way crosses the front of the standing spears E1.3: no ride",
          "front of the spears E1.3" in (why or ""), why)
    tf = tactician([], kind="field")
    fld = SC.gen_no(S._TacView(tf, VM), st, g, e, [FRONT], [e])
    SC.SCV1_GEN_ON = False
    check("SCV1 1d: field battle and SCV1_GEN_ON off: the general's ride is not filtered (old behaviour)",
          fld is None and SC.gen_no(tv, st, g, e, [FRONT], [e]) is None, fld)
    SC.SCV1_GEN_ON = True
    sp = types.SimpleNamespace(walker=types.SimpleNamespace(rec={"A1.1": {"knots": [FRONT], "k": 1}}), plan={})
    gs = dict(g, x=FRONT[0], z=FRONT[1])
    n0 = len(logs)
    res = SC.strike(sp, None, tv, mkst(101, [gs, e]), gs, e, sp.walker.rec["A1.1"], lambda *a: None, "Cavalry A1.1",
                    45.0, True, [e])
    check("SCV1 1e: strike guard: the general at the end of his way before the spears ends his ride ('gone', log)",
          res == "gone" and "A1.1" not in sp.walker.rec and any("SCV1: general A1.1 ends his ride at E1.1" in s
                                                                  for s in logs[n0:]), (res, logs[n0:]))
    gm = dict(g, x=MID[0] + DIR[0] * 15, z=MID[1] + DIR[1] * 15)       # in melee in the front of E1.1
    out = SC.gen_out(t, mkst(102, [gm, e]), gm, [e])
    check("SCV1 1f: the general in melee with a spear front gets a pull out point (GEN4 F6), not the melee keep",
          out is not None and out[1] == "E1.1" and math.dist(out[0], MID) > 60.0, out)
    SC.SCV1_GEN_ON = False
    check("SCV1 1g: switch off: he is kept in the melee as before", SC.gen_out(t, mkst(103, [gm, e]), gm, [e]) is None)
    SC.SCV1_GEN_ON = True

    # ------------------------------------------------------------ 2. SN4b: final approach
    print("--- 2. SN4b fix: final approach")
    rr = unit("A1.4", FRONT[0], FRONT[1], LAN, "cav")
    ew = unit("E1.1", 0, 0, HOP, "inf", b=90.0, width=45.0)         # a 45 m block in a 60 m street, facing along it
    rw = unit("A1.4", 45, 0, LAN, "cav")
    w, out = {"knots": [], "k": 0}, []
    n0 = len(logs)
    res = CA.final(S._TacView(t, Avenue()), mkst(110, [rw, ew]), rw, ew, w, lambda o, why: out.append(o),
                   "Cavalry A1.4")
    check("SN4b 2a: the 45 m spear block fills its 60 m street: the rider holds (no ride round, log SN4b)",
          res == "walk" and out and out[-1]["task"] in ("halt", "move") and not any(o["task"] == "attack" for o in out)
          and any(s.startswith("SN4b: A1.4 final approach to E1.1") and "fills its street" in s for s in logs[n0:]),
          (res, out, logs[n0:]))
    pz = types.SimpleNamespace(battle={"kind": "siege"}, city=Plaza())
    eo = unit("E1.5", 0, 0, HOP, "inf", b=0.0, width=20.0)
    check("SN4b 2b: open area, rider 18 m in the front: the way round passes the front: blocked",
          "passes its front" in (CA.way_blocked(pz, eo, (0.0, 18.0), CA.side_pt(eo, (0.0, 18.0)), CA.rear_pt(eo)) or ""))
    check("SN4b 2c: open area, rider 56 m in the front (sn4b scene): the way round stays free",
          CA.way_blocked(pz, eo, (0.0, 56.0), CA.side_pt(eo, (0.0, 56.0)), CA.rear_pt(eo)) is None)
    w, out = {"knots": [], "k": 0}, []
    n0 = len(logs)
    tfv = S._TacView(tf, VM)
    CA.final(tfv, mkst(111, [rr, e]), rr, e, w, lambda o, why: out.append(o), "Cavalry A1.4")
    fld = [s for s in logs[n0:] if "SN4b:" in s]
    CA.CA_SET_ON = False
    w, out = {"knots": [], "k": 0}, []
    n0 = len(logs)
    res = CA.final(S._TacView(t, Avenue()), mkst(112, [rw, ew]), rw, ew, w, lambda o, why: out.append(o),
                   "Cavalry A1.4")
    check("SN4b 2d: field kind and CA_SET_ON off: no SN4b fix line; off: it rides round as before",
          not fld and not any("SN4b:" in s for s in logs[n0:]) and out and out[-1]["task"] == "move" and any(
              "goes to its rear point" in s for s in logs[n0:]), (fld, out, logs[n0:]))
    CA.CA_SET_ON = True

    # ------------------------------------------------------------ 3. GE3 FX1 guard box, GEN4 fire, GE3 release, SP2
    print("--- 3. GE3 FX1 fix and SP2 fix")
    jr = unit("A1.4", FRONT[0], FRONT[1], LAN, "cav", ammo=360.0)    # shock rider with javelins
    mr = unit("A1.5", FRONT[0], FRONT[1], LAN, "cav", ammo=0.0)      # shock rider, javelins spent
    el = unit("A1.9", FRONT[0], FRONT[1], ELE, "other")
    sw = unit("E1.2", MID[0] - DIR[0] * 60, MID[1] - DIR[1] * 60, SWO, "inf", b=B)
    st = mkst(120, [g, jr, mr, el, e, sw])
    check("FX1 3a: settlement: a rider without javelins and an elephant skip the spear threat, keep the sword threat",
          [x["id"] for x in ADH.box_free(t, mr, [e, sw])] == ["E1.2"] and
          [x["id"] for x in ADH.box_free(t, el, [e, sw])] == ["E1.2"])
    gr = [{"name": "Guard general A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.1", "run": True}]
    G4.guard_fire(t, st, gr)
    check("FX1 3b: a rider with javelins keeps the spear threat, GEN4 guard_fire makes it a fire job (keep range)",
          [x["id"] for x in ADH.box_free(t, jr, [e])] == ["E1.1"] and gr[0].get("keep_range_m")
          and not gr[0].get("melee"), gr)
    gr = [{"name": "Guard general A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.1", "run": True}]
    G4.guard_fire(tf, st, gr)
    check("FX1 3c: field: the shock rider's guard job stays an attack, an elephant keeps spears (field unchanged)",
          "keep_range_m" not in gr[0] and [x["id"] for x in ADH.box_free(tf, el, [e])] == ["E1.1"])
    ADH.FX1_SET_ON = False
    gr = [{"name": "Guard general A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.1", "run": True}]
    G4.guard_fire(t, st, gr)
    check("FX1 3d: FX1_SET_ON off: settlement box as before (elephant keeps spears, no fire job for a shock rider)",
          [x["id"] for x in ADH.box_free(t, el, [e])] == ["E1.1"] and "keep_range_m" not in gr[0])
    ADH.FX1_SET_ON = True
    t.ge3 = {}
    em = dict(e, x=FRONT[0] + 5, z=FRONT[1])                             # E1.1 in melee with A1.5
    why, melee = GG._why_not(t, mkst(121, [g, mr, em]), [em], g, "A1.5", {"eid": "E1.1", "since": 100}, 121)
    why0, _ = GG._why_not(tf, mkst(121, [g, mr, em]), [em], g, "A1.5", {"eid": "E1.1", "since": 100}, 121)
    check("GE3 3e: settlement: a GE3 guard in melee with spears is released (before the GE6 hold); field: not",
          why == "a spear or pike unit in a settlement (FX1)" and melee is False and why0 != why, (why, why0))
    # SP2: A1.5 (no javelins) and A1.4 (javelins) were pulled out of E1.1 at tick 130
    CSP._set_mark(t, "A1.5", [e], 130)
    CSP._set_mark(t, "A1.4", [e], 130)
    grp = [{"name": "Guard general GE3 A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.1", "run": True},
           {"name": "Guard general GE3 A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.1", "run": True}]
    st = mkst(140, [g, jr, mr, e])
    n0 = len(logs)
    CSP.no_recharge(t, st, grp, 140)
    hold = [x for x in grp if x["name"] == "SP2 hold A1.5"]
    fire = [x for x in grp if x["units"] == ["A1.4"]]
    check("SP2 3f: no recharge: the rider without javelins holds, the javelin rider fires at E1.1 (log SP2)",
          hold and hold[0]["task"] == "halt" and not any(x["task"] == "attack" and "A1.5" in x["units"] for x in grp)
          and any("SP2: A1.5 does not recharge E1.1" in s for s in logs[n0:]) and fire and fire[0].get("keep_range_m"),
          (grp, logs[n0:]))
    eb = dict(e, x=FRONT[0] + DIR[0] * 40, z=FRONT[1] + DIR[1] * 40)    # the rider now stands behind E1.1
    grp = [{"name": "Flank A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.1", "run": True}]
    CSP.no_recharge(t, mkst(141, [g, mr, eb]), grp, 141)
    check("SP2 3g: from the rear the charge stays (not a recharge into the front)", grp[0]["task"] == "attack"
          and len(grp) == 1, grp)
    grp = [{"name": "Flank A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.1", "run": True}]
    CSP._set_mark(tf, "A1.5", [e], 130)
    CSP.no_recharge(tf, mkst(140, [g, mr, e]), grp, 140)
    CSP.SP2_SET_ON = False
    grp2 = [{"name": "Flank A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.1", "run": True}]
    CSP.no_recharge(t, mkst(142, [g, mr, e]), grp2, 142)
    check("SP2 3h: field and SP2_SET_ON off: the recharge stays (old behaviour)",
          grp[0]["task"] == "attack" and len(grp) == 1 and grp2[0]["task"] == "attack" and len(grp2) == 1, (grp, grp2))
    CSP.SP2_SET_ON = True

    # ------------------------------------------------------------ 4. EL2 gang strength gate
    print("--- 4. EL2 fix: elephants and braced spears")
    st = mkst(150, [el, e])
    n0 = len(logs)
    check("EL2 4a: settlement, braced spears, gang strength 0.73: no charge (log EL2)",
          ELS.set_skip(t, st, el, e, [], [e], 0.73) and any("EL2: A1.9 does not charge E1.1" in s for s in logs[n0:]))
    check("EL2 4b: the charge stays at gang strength 1.2, on a moving spear unit and on sword foot",
          not ELS.set_skip(t, st, el, e, [], [e], 1.2) and not ELS.set_skip(t, st, el, dict(e, moving=True), [], [e], 0.73)
          and not ELS.set_skip(t, st, el, sw, [], [sw], 0.5))
    fld = ELS.set_skip(tf, st, el, e, [], [e], 0.73)
    ELS.EL2_SET_ON = False
    check("EL2 4c: field and EL2_SET_ON off: the charge stays (old behaviour)",
          not fld and not ELS.set_skip(t, st, el, e, [], [e], 0.73))
    ELS.EL2_SET_ON = True

    # ------------------------------------------------------------ F. full-step guard (Tactician.step in the village)
    print("--- F. full-step guard: Tactician.step, guard box at the general in a village")

    def full(on):
        switches(on)
        lg = []
        tt = tactician(lg)
        gp = (MID[0] + DIR[0] * 20, MID[1] + DIR[1] * 20)    # the general 20 m in front of E1.1 (a threat in the box)
        bad = []
        for tk in range(200, 212, 2):
            us = [unit("A1.1", gp[0], gp[1], GEN, "cav"),
                  unit("A1.4", gp[0] + DIR[1] * 60, gp[1] - DIR[0] * 60, LAN, "cav", ammo=360.0),
                  unit("A1.9", gp[0] - DIR[1] * 60, gp[1] + DIR[0] * 60, ELE, "other"),
                  unit("E1.1", MID[0], MID[1], HOP, "inf", b=B, width=30.0)]
            tt.phase = "engage"
            tt.step(mkst(tk, us), {})
            for x in (tt.last_groups if hasattr(tt, "last_groups") else []) or []:
                if x.get("task") == "attack" and x.get("target") == "E1.1" and not x.get("keep_range_m") and \
                        set(x.get("units") or ()) & {"A1.4", "A1.9"} and str(x.get("name", "")).startswith("Guard"):
                    bad.append((tk, x["name"]))
        boxed = [s for s in lg if s.startswith("General guard:") and ("A1.4" in s or "A1.9" in s)]
        errs = [s for s in lg if "error" in s.lower()]
        return bad, boxed, errs, lg

    bad1, box1, err1, lg1 = full(True)
    bad0, box0, err0, lg0 = full(False)
    check("F1: switches on: no guard box charge of the javelin rider or the elephant on the spears E1.1",
          not bad1 and not any("A1.9 attacks E1.1" in s for s in box1), (bad1, box1))
    check("F2: switches off (control): the old box sends the elephant at the spears E1.1 (the fault the fix ends)",
          any("A1.9 attacks E1.1" in s for s in box0), box0[:4])
    check("F3: no error line in the full steps (on and off)", not err1 and not err0, (err1[:2], err0[:2]))
finally:
    SC.SCV1_GEN_ON, CA.CA_SET_ON, ADH.FX1_SET_ON = SW["SC"], SW["CA"], SW["FX"]
    CSP.SP2_SET_ON, ELS.EL2_SET_ON = SW["SP"], SW["EL"]

print("%d checks, %d FAIL" % (N[0], len(fails)))
print("RESULT vilcav_fix: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
