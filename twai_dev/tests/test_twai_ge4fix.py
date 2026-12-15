"""test_twai_ge4fix.py - GE4 fix 14.12. (owner decision 14.12., game test 20261214_185420 battle 1, village attack):
every own general is distributed over a line, a detachment or a gap group (twai_genhome.py, switch GE4_MULTI_ON) and
runs the normal general behaviour for it. The bug: VIL1 gave every general ONE rear point behind the main gap, MX3 pushed
it back, the generals stood 400 to 900 m from all own troops and died; VIL1 took them out of general_groups, so GE4,
GE1 escape, GE3 and CS1 cover never ran for them.
A. village attack (real map roman_minor_city_c, two generals, gap foot far apart): VIL1 gives no group or claim to a
   general, general_groups leads him, replay through Tactician.step AND Executor.set_plan (MX3): the final ordered point
   of each general is within 120 m of his own foot (switch off: the bug is reproduced).
B. field, two generals: strongest behind the line 1 centre, the other behind line 2, GN2 home per general, GE4 slot,
   CS1 cover point, GE3 guards per general, hysteresis, reassignment, one general unchanged, switch off.
C. KF1 names. Synthetic scenes, types from twai_units.json. Start: python twai_dev\\tests\\test_twai_ge4fix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import importlib
import math
import os

import twai_arbclaim as ACL
import twai_cavhold as CH
import twai_cavsweep as CS
import twai_exec as X
import twai_genguard as GG
import twai_genhome as GH
import twai_genradius as GR
import twai_paths as P
import twai_tactics as T
import twai_village as V

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
VM = V.load(KARTEN, *[x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_city_c")][0])
fails = []
COUNT = [0]


def check(name, ok, info=""):
    COUNT[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def dd(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def unit(uid, x, z, typ, kind, men, gen=False):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": gen, "width": None, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or [])), None) or {}


# ======================================================================== A. village attack
PIKE, HOP, HAST, PRIN, RID, GEN = ("Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Rom_Hastati",
                                   "Rom_Principes_Early_Allied", "3c_Ala_Armoured_Steppe_Lancers", "Rom_General")
VOWN = {"A1.1": (GEN, "cav", 47), "A2.1": (GEN, "cav", 40), "A1.2": (PIKE, "inf", 154), "A1.3": (HOP, "inf", 127),
        "A1.6": (HOP, "inf", 147), "A1.7": (HAST, "inf", 143), "A1.8": (HAST, "inf", 150),
        "A1.11": (HAST, "inf", 150), "A1.12": (HAST, "inf", 150), "A1.4": (RID, "cav", 120),
        "A1.10": (RID, "cav", 120)}
VPOS = {"A1.1": (-150, 230), "A2.1": (230, 60), "A1.2": (-90, 10), "A1.11": (-96, 7), "A1.8": (-106, -3),
        "A1.3": (178, -175), "A1.7": (175, -167), "A1.6": (167, -109), "A1.12": (163, -142), "A1.4": (260, 40),
        "A1.10": (280, 40)}
VHIS = {"E1.1": (-130, -90), "E1.2": (110, -160), "E1.3": (120, -200), "E1.4": (100, -120), "E1.10": (-110, -170),
        "E1.11": (-60, -150), "E1.5": (-90, -200)}
WANT = {"North gap": ["A1.2", "A1.11", "A1.8"], "East gap": ["A1.3", "A1.7"], "Southwest gap": ["A1.6", "A1.12"]}
FOOT = ["A1.2", "A1.3", "A1.6", "A1.7", "A1.8", "A1.11", "A1.12"]


def vscene(tick, shift=0.0, gens=("A1.1", "A2.1"), pos=None, extra=None):
    pos = dict(VPOS, **(pos or {}))
    us = [unit(k, pos[k][0] + (shift if k in FOOT else 0.0), pos[k][1], *VOWN[k], gen=k in gens)
          for k in pos if k in VOWN and (k not in ("A1.1", "A2.1") or k in gens)]
    us += [unit(k, x, z, PRIN, "inf", 140) for k, (x, z) in VHIS.items()]
    us += [unit(k, x, z, "Gre_Light_Cav", "cav", 100) for k, (x, z) in (extra or {}).items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def vtac(logs, gens=("A1.1", "A2.1"), phase="advance"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (237.0, -61.0), (-124.0, -178.0)
    t.plan = {"intent": "Local plan (village, VIL1): attack by mass", "posture": "attack"}
    t.roles = {"A1.12": "reserve", "A1.7": "line2", "A1.8": "line2", "A1.4": "hammer_left", "A1.10": "hammer_right"}
    t.roles.update({g: "general" for g in gens})
    t.roles.update({u: "line1" for u in ("A1.2", "A1.3", "A1.6", "A1.11")})
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail, t.gabil.known = {}, True
    s = V.state(t)
    s["model"] = VM
    s.update({"amode": "mass", "go": True, "t0": 0, "men": (1592, 1349), "cpm": 4.45,
              "stage_m": {"North gap": 120.0, "East gap": 40.0, "Southwest gap": 120.0},
              "aplan": {"gaps": list(WANT), "near": [g["name"] for g in VM.gaps],
                        "want": {k: list(v) for k, v in WANT.items()}}})
    return t


def vreplay(on, ticks=range(500, 524, 2), gens=("A1.1", "A2.1"), phase="advance", pos=None, extra=None, skip=()):
    """Tactician.step AND the executor (MX3 resolve_overlaps) over several ticks. Returns rows per tick per general."""
    GH.GE4_MULTI_ON = on
    logs = []
    t = vtac(logs, gens, phase)
    rows = []
    orig = V._attack
    for i, tk in enumerate(ticks):
        st = vscene(tk, shift=2.0 * i, gens=gens, pos=pos, extra=extra)
        V._attack = (lambda *a, **k: []) if i in skip else orig   # VIL1 skips its attack step (open, no foot)
        t.step(st)
        V._attack = orig
        ex = X.Executor()
        ex.set_plan({"intent": "t", "groups": copy.deepcopy(t.last_groups)}, st)
        row = {"tick": tk, "st": st, "home": copy.deepcopy(GH.assign(t, st)) if on else {}}
        for gid in gens:
            gr = [g for g in ex.groups if gid in g["units"]]
            row[gid] = {"name": [g["name"] for g in gr], "final": (ex.mem.get(gid) or {}).get("home"),
                        "to": [g.get("to") for g in gr], "shape": [g.get("shape") for g in gr]}
        rows.append(row)
    return t, logs, rows


def near_foot(st, p, ids):
    return min(dd(p, (st["by_id"][i]["x"], st["by_id"][i]["z"])) for i in ids)


try:
    print("--- A. village attack, two generals, gap foot far apart")
    t_on, lg_on, r_on = vreplay(True)
    t_off, lg_off, r_off = vreplay(False)
    last = r_on[-1]
    names_on = {gid: {n for r in r_on for n in r[gid]["name"]} for gid in ("A1.1", "A2.1")}
    check("A1 on: VIL1 gives no group to a general (general_groups leads him: group 'General')",
          all(n == {"General"} for n in names_on.values()), names_on)
    check("A2 on: no VIL1 claim on a general (ARB5 S task 70 no longer beats CS1 cover) and general_groups ran for "
          "both (notes are the general behaviour)",
          all((ACL.claim_of(t_on, g) or {}).get("src") != "VIL1" and str(t_on.notes.get(g) or "").startswith("General")
              for g in ("A1.1", "A2.1")), {g: (ACL.claim_of(t_on, g), t_on.notes.get(g)) for g in ("A1.1", "A2.1")})
    hm = last["home"]
    check("A4 on: the strongest general has the main gap, the other the East gap, homes 100 m or more apart (no army key)",
          set(hm) == {"A1.1", "A2.1"} and hm["A1.1"]["kind"] == "gap" and hm["A1.1"]["key"] == "North gap"
          and hm["A2.1"]["key"] == "East gap" and dd(hm["A1.1"]["pt"], hm["A2.1"]["pt"]) >= 100.0,
          {k: (v["key"], v["ids"], v["pt"]) for k, v in hm.items()})
    ok = True
    info = []
    for r in r_on:
        for gid in ("A1.1", "A2.1"):
            h = r["home"].get(gid)
            fin = r[gid]["final"]
            d = near_foot(r["st"], fin, h["ids"]) if h and fin else 9999
            info.append((r["tick"], gid, r[gid]["name"], round(d)))
            ok = ok and d <= 120.0
    check("A5 REPLAY on (Tactician.step + Executor/MX3, 12 ticks): the final ordered point of every general is within "
          "120 m of the foot of his own home group", ok, info[:6])
    far = []
    for r in r_off:
        for gid in ("A1.1", "A2.1"):
            fin = r[gid]["final"]
            far.append(near_foot(r["st"], fin, ["A1.3", "A1.7", "A1.6", "A1.12"]) if fin else 0)
    check("A6 REPLAY off: today's code reproduces the bug (a general ends 200+ m from the East gap foot)",
          max(far) > 200.0 and all("VIL1 general" in n for r in r_off for n in r["A2.1"]["name"]), (max(far), r_off[0]["A2.1"]))
    check("A7 on: the final ordered point is the free home point (no MX3 shift: slot = group point)",
          all(r[g]["shape"] == ["free"] and dd(r[g]["final"], r[g]["to"][0]) < 1.0 for r in r_on for g in ("A1.1", "A2.1")),
          [(r["A1.1"]["shape"], r["A1.1"]["final"], r["A1.1"]["to"]) for r in r_on[:1]])
    keys = [(r["home"]["A1.1"]["key"], r["home"]["A2.1"]["key"]) for r in r_on]
    seq = [tuple(r[g]["name"]) for r in r_on for g in ("A1.1", "A2.1")]
    arb = [x for x in lg_on if "ARB0b" in x or "flip" in x.lower()]
    check("A9 on: 12 ticks, no target flip between the two generals (homes constant, one group name, no ARB0b line)",
          len(set(keys)) == 1 and len(set(seq)) == 1 and not arb, (set(keys), set(seq), arb[:2]))
    check("A10 on: no error line over the run; log only on change: one 'GE4 fix:' home line per general",
          not [x for x in lg_on if "error" in x.lower()]
          and len([x for x in lg_on if x.startswith("GE4 fix:") and "home" in x]) == 2,
          [x for x in lg_on if x.startswith("GE4 fix:") or "error" in x.lower()][:4])
    # a VIL1 tick without gap groups (open / no foot) must not flip the homes between gap and line
    t_sk, lg_sk, r_sk = vreplay(True, ticks=range(500, 520, 2), skip=(3, 4))
    ksk = {tuple(sorted((g, h["key"]) for g, h in r["home"].items())) for r in r_sk}
    check("A10b on: two ticks without VIL1 gap groups: the homes stay the gap homes (no line flip), no extra log line",
          len(ksk) == 1 and len([x for x in lg_sk if x.startswith("GE4 fix:")]) == 2,
          (ksk, [x for x in lg_sk if x.startswith("GE4 fix:")]))
    # engage phase, riders at both generals: no churn (shared general_rescue / gen_strike / gen_cool state)
    ext = {"E1.6": (-150.0, 140.0), "E1.7": (300.0, 60.0)}
    t_en, lg_en, r_en = vreplay(True, ticks=range(500, 524, 2), phase="engage", extra=ext)
    seqs = {g: [(tuple(r[g]["name"]), r[g]["final"]) for r in r_en] for g in ("A1.1", "A2.1")}
    chg = {g: sum(1 for a, b in zip(sq, sq[1:]) if a[0] != b[0]) for g, sq in seqs.items()}
    check("A10c on: 12 engage ticks with enemy riders at both generals: at most 2 job changes per general, no ARB0b "
          "line, no error line", all(c <= 2 for c in chg.values())
          and not [x for x in lg_en if "ARB0b" in x or "error" in x.lower()], (chg, [r["A2.1"]["name"] for r in r_en][:6]))
    # GE3 guards in a village attack: an enemy rider on A2.1 beside his East gap foot
    t_vg, lg_vg, r_vg = vreplay(True, ticks=range(500, 508, 2), phase="engage", pos={"A2.1": (190.0, -150.0)},
                                extra={"E1.9": (200.0, -150.0)})
    gv = [g for g in t_vg.last_groups if str(g.get("name") or "").startswith("Guard general") and g.get("target") == "E1.9"]
    check("A10d on: village attack, enemy rider on A2.1: GE3 gives him guards from his own gap group (Guard general "
          "<uid> on E1.9); his home stays the East gap while guards leave the gap group (hold time)",
          len(gv) >= 1 and all(g["units"][0] in WANT["East gap"] + WANT["Southwest gap"] for g in gv)
          and {r["home"]["A2.1"]["key"] for r in r_vg} == {"East gap"},
          ([g["name"] for g in t_vg.last_groups][:12], [x for x in lg_vg if "GE3" in x][:3],
           [r["home"]["A2.1"]["key"] for r in r_vg]))
    t1, lg1, r1 = vreplay(True, ticks=range(500, 508, 2), gens=("A1.1",))
    check("A11 on: ONE general in a village attack also gets his home (the old single point was the bug) and stays "
          "within 120 m of his own foot", all(r["home"].get("A1.1") and near_foot(r["st"], r["A1.1"]["final"],
          r["home"]["A1.1"]["ids"]) <= 120.0 for r in r1), [(r["home"].get("A1.1") or {}).get("key") for r in r1])
    # switch off = today's VIL1 rear point (main gap pt + out * (stage 40 + REAR 80)), shape line
    GH.GE4_MULTI_ON = False
    gofft = holder(t_off.last_groups, "A1.1")
    exp = [V._add(g["pt"], g["out"], V.VIL1_STAGE_M + V.VIL1_REAR_M) for g in VM.gaps]
    check("A12 off: today's VIL1 rear point exactly (gap point + out x (VIL1_STAGE_M + VIL1_REAR_M)), shape line",
          gofft.get("name") == "VIL1 general A1.1" and gofft.get("shape") == "line"
          and min(dd(gofft["to"], e) for e in exp) < 2.0, gofft)
    check("A13 off: GH.assign is empty and GH.vil_skip is False", GH.assign(t_off, r_off[-1]["st"]) == {}
          and not GH.vil_skip(t_off, r_off[-1]["st"], {"id": "A1.1"}))
finally:
    GH.GE4_MULTI_ON = True
    importlib.reload(V)

# ======================================================================== B. field, two generals
FT = {"A1.1": (GEN, "cav", 60), "A2.1": (GEN, "cav", 40), "A1.2": (PRIN, "inf", 150), "A1.3": (HAST, "inf", 150),
      "A1.4": (HOP, "inf", 150), "A1.5": (PRIN, "inf", 150), "A1.6": (HAST, "inf", 150), "A1.7": (HOP, "inf", 150),
      "A1.8": (HAST, "inf", 150), "E1.4": ("Syr_Greek_Levies", "inf", 150), "E1.5": ("Gre_Light_Cav", "cav", 100)}
FPOS = {"A1.1": (0, -150), "A2.1": (60, -160), "A1.2": (-60, -100), "A1.3": (0, -100), "A1.4": (60, -100),
        "A1.5": (-60, -140), "A1.6": (60, -140), "A1.7": (0, -190), "A1.8": (80, -195),
        "E1.4": (0, 300), "E1.5": (300, 300)}


def fscene(tick, pos=None, men=None, gens=("A1.1", "A2.1")):
    pos = pos or FPOS
    us = []
    for k, (x, z) in pos.items():
        typ, kind, m = FT[k]
        us.append(unit(k, x, z, typ, kind, (men or {}).get(k, m), gen=k in gens))
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def ftac(logs, gens=("A1.1", "A2.1")):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -150.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {g: "general" for g in gens}
    t.roles.update({"A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.6": "line2",
                    "A1.7": "reserve", "A1.8": "reserve"})
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    T.H1_ON = False
    return t


def cen(st, ids):
    us = [st["by_id"][i] for i in ids]
    return (sum(u["x"] for u in us) / len(us), sum(u["z"] for u in us) / len(us))


try:
    print("--- B. field, two generals")
    GH.GE4_MULTI_ON = True
    lg = []
    t = ftac(lg)
    st = fscene(10)
    t.step(st)
    hm = GH.assign(t, st)
    back = T.GENERAL_BACK
    c1, c2 = cen(st, ["A1.2", "A1.3", "A1.4"]), cen(st, ["A1.5", "A1.6"])
    check("B1 field: the strongest general (A1.1) takes line 1, A2.1 takes line 2 (CMD1 board order line1, line2)",
          hm.get("A1.1", {}).get("key") == "line1" and hm.get("A2.1", {}).get("key") == "line2",
          {k: v["key"] for k, v in hm.items()})
    check("B2 field: A1.1 home = centre of line 1 minus GENERAL_BACK along the facing; A2.1 behind line 2",
          dd(hm["A1.1"]["pt"], (c1[0], c1[1] - back)) < 1.0 and dd(hm["A2.1"]["pt"], (c2[0], c2[1] - back)) < 1.0,
          (hm["A1.1"]["pt"], (c1[0], c1[1] - back), hm["A2.1"]["pt"], (c2[0], c2[1] - back)))
    g1, g2 = holder(t.last_groups, "A1.1"), holder(t.last_groups, "A2.1")
    check("B3 field: Tactician.step: both generals get their own spot (GE4 slot per general, 30 m or more apart)",
          g1.get("name") == "General" and g2.get("name") == "General" and dd(g1["to"], g2["to"]) >= 30.0
          and dd(g1["to"], hm["A1.1"]["pt"]) < 30.0 and dd(g2["to"], hm["A2.1"]["pt"]) < 30.0, (g1, g2))
    check("B4 field: GN2 home per general (twai_genradius.home with g), the old home without g",
          dd(GR.home(t, st, st["by_id"]["A1.1"]), hm["A1.1"]["pt"]) < 0.01
          and dd(GR.home(t, st, st["by_id"]["A2.1"]), hm["A2.1"]["pt"]) < 0.01
          and dd(GR.home(t, st), (c1[0], c1[1] - back)) < 1.0)
    # CS1 cover point per general (mode A cover from another engine group)
    gs = [{"name": "Hammer", "units": ["A1.1"], "task": "move", "to": [0.0, 100.0], "shape": "free",
           "positions": [{"unit": "A1.1", "x": 0.0, "z": 100.0}]},
          {"name": "Hammer", "units": ["A2.1"], "task": "move", "to": [0.0, 100.0], "shape": "free",
           "positions": [{"unit": "A2.1", "x": 0.0, "z": 100.0}]}]
    ctx = CH.Ctx(t, st)
    try:
        m = {"u": {}, "said": {}}
        covers = [CS._cover(ctx, m, st["by_id"][g], gg) for g, gg in (("A1.1", gs[0]), ("A2.1", gs[1]))]
        ok = all(c is not None and c["name"].startswith("CS1 cover") for c in covers)
        pts = [tuple(c["to"]) for c in covers] if ok else []
        check("B5 CS1 cover: each general covers behind his own home (two different points, A1.1 behind line 1)",
              ok and dd(pts[0], hm["A1.1"]["pt"]) < 1.0 and dd(pts[1], hm["A2.1"]["pt"]) < 1.0, covers)
    except Exception as ex:  # noqa
        check("B5 CS1 cover: each general covers behind his own home", False, "%s: %s" % (type(ex).__name__, ex))
    # GE3 guards per general: an enemy rider on A2.1, own units near him take the guard job
    pos = dict(FPOS, **{"E1.5": (65, -150)})
    lg3 = []
    t3 = ftac(lg3)
    for tk in range(20, 24):
        t3.step(fscene(tk, pos))
    gg = t3.last_groups
    guards = [g for g in gg if str(g.get("name") or "").startswith("Guard general") and g.get("target") == "E1.5"]
    gu = [g["units"][0] for g in guards]
    st3 = fscene(23, pos)
    near2 = [u for u in gu if dd((st3["by_id"][u]["x"], st3["by_id"][u]["z"]), (60, -160)) < 220]
    check("B6 GE3 guards per general: the general A2.1 (enemy rider in melee range) gets guard units from his own "
          "group or nearest units (job group 'Guard general <uid>' on E1.5)", len(near2) >= 1,
          ([g["name"] for g in gg][:12], [x for x in lg3 if "GE3" in x][:3]))
    GH.GE4_MULTI_ON = False   # B7: switch off
    lg3b = []
    t3b = ftac(lg3b)
    for tk in range(20, 24):
        t3b.step(fscene(tk, pos))
    check("B7 switch off: no extra guard box for A2.1 (the old first-general box only), GH.assign empty",
          not any("GE4 fix" in x for x in lg3b) and GH.assign(t3b, fscene(23, pos)) == {},
          [x for x in lg3b if "GE4 fix" in x][:2])
    GH.GE4_MULTI_ON = True

    # hysteresis and reassignment
    lgh = []
    th = ftac(lgh)
    keys = []
    for k in range(10):   # power ranking swaps at tick 15 (A2.1 becomes the stronger one): homes must not flip
        men = {"A1.1": 60, "A2.1": 40} if k < 5 else {"A1.1": 30, "A2.1": 150}
        s = fscene(30 + k * 2, men=men)
        th.step(s)
        keys.append(tuple(sorted((g, h["key"]) for g, h in GH.assign(th, s).items())))
    check("B8 hysteresis: the power ranking of the generals swaps, the homes stay (no flip under 20 s)",
          len(set(keys)) == 1 and keys[0] == (("A1.1", "line1"), ("A2.1", "line2")), set(keys))
    s_die = fscene(60, men={"A1.5": 0, "A1.6": 0})   # line 2 dead
    th.step(s_die)
    h2 = GH.assign(th, s_die)
    check("B9 reassignment when the home group dies: A2.1 takes the reserve, the log names it",
          h2.get("A2.1", {}).get("key") == "reserve" and any("A2.1 home reserve" in x for x in lgh),
          {k: v["key"] for k, v in h2.items()})
    s_set = fscene(70, gens=("A1.1",))
    s_set["units"] = [u for u in s_set["units"] if u["id"] != "A2.1"]
    s_set["by_id"] = {u["id"]: u for u in s_set["units"]}
    th.step(s_set)
    check("B10 one general left in the field: GH.assign is empty (today's code runs)", GH.assign(th, s_set) == {})
    # single general, switch on vs off: identical groups
    outs = []
    for on in (True, False):
        GH.GE4_MULTI_ON = on
        ls = []
        ts = ftac(ls, gens=("A1.1",))
        sc = fscene(40, gens=("A1.1",))
        sc["units"] = [u for u in sc["units"] if u["id"] != "A2.1"]
        sc["by_id"] = {u["id"]: u for u in sc["units"]}
        ts.step(sc)
        outs.append(copy.deepcopy(ts.last_groups))
    GH.GE4_MULTI_ON = True
    check("B11 field with ONE general: the groups are identical with the switch on and off", outs[0] == outs[1],
          [(a, b) for a, b in zip(outs[0], outs[1]) if a != b][:1])
    # two generals, one line only: sectors, centre first
    only1 = {k: v for k, v in FPOS.items() if k not in ("A1.5", "A1.6", "A1.7", "A1.8")}
    lgo = []
    to = ftac(lgo)
    to.roles = {"A1.1": "general", "A2.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1"}
    so = fscene(80, only1)
    to.step(so)
    ho = GH.assign(to, so)
    check("B12 only line 1: the strongest general takes the centre sector, the other the stronger wing",
          ho and ho["A1.1"]["key"] == "line1c" and ho["A2.1"]["key"] in ("line1l", "line1r"),
          {k: v["key"] for k, v in ho.items()})
finally:
    GH.GE4_MULTI_ON = True
    importlib.reload(V)

# ======================================================================== C. defaults and names
print("--- C. defaults, names")
import subprocess  # noqa: E402
import sys  # noqa: E402
DEF = GH.GE4_MULTI_ON is True and GH.GE4H_HOLD_S == 20
r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_twai_kf1_names.py")],
                   capture_output=True, text=True)
ONE = sum(1 for f in os.listdir(MOD_CODE) if f.endswith(".py")
          and '"ge4h"' in open(os.path.join(MOD_CODE, f), encoding="utf-8").read())
check("C1 defaults on (GE4_MULTI_ON, hold 20 s); KF1 names clean; the state attribute ge4h is written by one module",
      DEF and r.returncode == 0 and ONE == 1, (DEF, ONE, (r.stdout or "")[-300:]))

print("%d checks, %d failed" % (COUNT[0], len(fails)))
raise SystemExit(len(fails))
