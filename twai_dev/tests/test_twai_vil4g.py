"""test_twai_vil4g.py - VIL4g (owner 07.12., game test 20261207_114542 battle B, TWAI attacks the village
roman_minor_city_c by mass on 3 gaps): "TWAI found a second way, which is good. But the nearest way did not attack."
Rebuilt from the log 12:15:46: the North group (A1.2, A1.11, A1.8) inside, the East group (A1.3, A1.7) at the East
gap's inner point (174, -175), which lies outside the ring and 57 m from the gap point, the Southwest pair (A1.6,
A1.12) stuck at the East gap on its long way round. Enemy positions estimated from the ALN1c lines.
A. VIL4G_ON: a unit at its inner point counts as through (before: a "through" move to where it stood, for minutes).
B. VIL4G_ALN_ON: ALN1c measures a gap unit's own lead, not its target's (before: a pair walking together toward a far
   target clamped each other for minutes, "target 538 m ahead of its gap group"); a unit ahead waits at most
   ALN1C_WAIT_S for its laggards.
C. VIL4G_FREE_ON: the attack's general and lurking riders on free single points off the stage column (no MX3 shift).
E. VIL4G_DEAL_ON: VIL4d deals each round of units by the walk from where they stand (A1.6 walked about 800 m round);
   VIL4G_SPEED_ON: the go wait takes each unit's json speed, not 5 m/s.
Real map, types from twai_units.json. Start: python twai_dev\\tests\\test_twai_vil4g.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import importlib
import os

import twai_alone as AL
import twai_paths as P
import twai_tactics as T
import twai_village as V
__import__("twai_genhome").GE4_MULTI_ON = False   # GE4 fix 14.12. pinned off: C1 measures the VIL1 general's own line/free
#   shape (VIL4G_FREE_ON); with the switch on VIL1 gives no general a group (twai_genhome, test_twai_ge4fix)
V.VIL4A_COL_ON = False   # VIL4a fix 09.12. pinned off: its 'at its own point' latch also ends the battle B swing; A1
#                          replays the bug with VIL4g off (the shared inner point)

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
VM = V.load(KARTEN, *[x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_city_c")][0])
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PIKE, HOP, HAST, PRIN, RID = ("Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Rom_Hastati", "Rom_Principes_Early_Allied",
                              "3c_Ala_Armoured_Steppe_Lancers")
OWN_T = {"A1.1": ("Rom_General", "cav", 47), "A1.2": (PIKE, "inf", 154), "A1.3": (HOP, "inf", 127),
         "A1.6": (HOP, "inf", 147), "A1.7": (HAST, "inf", 143), "A1.8": (HAST, "inf", 150),
         "A1.11": (HAST, "inf", 150), "A1.12": (HAST, "inf", 150), "A1.4": (RID, "cav", 120),
         "A1.10": (RID, "cav", 120)}
POS = {"A1.1": (-150, 230), "A1.2": (-90, 10), "A1.11": (-96, 7), "A1.8": (-106, -3), "A1.3": (178, -175),
       "A1.7": (175, -167), "A1.6": (167, -109), "A1.12": (163, -142), "A1.4": (260, 40), "A1.10": (280, 40)}
HIS = {"E1.1": (-130, -90), "E1.2": (110, -160), "E1.3": (120, -200), "E1.4": (100, -120), "E1.10": (-110, -170),
       "E1.11": (-60, -150), "E1.5": (-90, -200)}
WANT = {"North gap": ["A1.2", "A1.11", "A1.8"], "East gap": ["A1.3", "A1.7"], "Southwest gap": ["A1.6", "A1.12"]}
GAP = {g["name"]: g for g in VM.gaps}


def unit(uid, x, z, typ, kind, men):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, pos=None, his=None):
    us = [unit(k, x, z, OWN_T[k][0], OWN_T[k][1], OWN_T[k][2]) for k, (x, z) in (pos or POS).items()]
    us += [unit(k, x, z, PRIN, "inf", 140) for k, (x, z) in (his or HIS).items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, go=True):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (237.0, -61.0), (-124.0, -178.0)
    t.plan = {"intent": "Local plan (village, VIL1): attack by mass", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.12": "reserve", "A1.7": "line2", "A1.8": "line2", "A1.4": "hammer_left",
               "A1.10": "hammer_right"}
    t.roles.update({u: "line1" for u in ("A1.2", "A1.3", "A1.6", "A1.11")})
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    s = V.state(t)
    s["model"] = VM
    s.update({"amode": "mass", "go": go, "t0": 0 if go else None, "men": (1592, 1349), "cpm": 4.45,
              "stage_m": {"North gap": 120.0, "East gap": 40.0, "Southwest gap": 120.0},
              "aplan": {"gaps": list(WANT), "near": [g["name"] for g in VM.gaps], "want": {k: list(v) for k, v in
                                                                                         WANT.items()}}})
    return t


def groups(t):
    return {u: g for g in t.last_groups for u in g.get("units") or []}


def switches(on, free=None, aln=None):
    V.VIL4G_ON = on
    V.VIL4G_FREE_ON = on if free is None else free
    V.VIL4G_ALN_ON = on if aln is None else aln


try:
    # ---------------------------------------------------------------- A. through at the inner point
    eg = GAP["East gap"]
    check("A0 scene: the East gap's inner point lies outside the ring and over VIL1_THROUGH_M from the gap point",
          not VM.is_inside(*eg["inner"]) and V._d(eg["inner"], eg["pt"]) > V.VIL1_THROUGH_M + 30,
          (eg["inner"], V._d(eg["inner"], eg["pt"])))
    switches(False)
    lg0 = []
    t0 = tactician(lg0)
    t0.step(scene(500))
    g0 = groups(t0).get("A1.3") or {}
    check("A1 switch off: A1.3 on the East inner point keeps a 'through' move to where it stands (the battle B bug)",
          g0.get("name") == "VIL1 East gap A1.3 through" and V._d(g0.get("to") or (0, 0), POS["A1.3"]) < 10,
          (g0.get("name"), g0.get("to")))
    switches(True)
    lg1 = []
    t1 = tactician(lg1)
    t1.step(scene(500))
    g1 = groups(t1).get("A1.3") or {}
    check("A2 on: A1.3 counts as through and attacks the nearest enemy within VIL1_NEAR_FOE_M",
          g1.get("name") == "VIL1 East gap A1.3 attack" and g1.get("target") in HIS, (g1.get("name"), g1.get("target")))
    check("A3 on: logged once 'VIL4g: A1.3 at the inner point of the East gap: through'",
          sum(1 for x in lg1 if x.startswith("VIL4g: A1.3 at the inner point of the East gap")) == 1,
          [x for x in lg1 if "VIL4g" in x])
    t1.step(scene(501))
    check("A4 on: the through latch holds on the next tick (no swing back to 'through', no second log line)",
          (groups(t1).get("A1.3") or {}).get("name", "").endswith(" attack")
          and sum(1 for x in lg1 if x.startswith("VIL4g: A1.3")) == 1)
    g6 = groups(t1).get("A1.6") or {}
    check("A5 on: a unit far from its inner point (A1.6, Southwest) still goes 'through' by its gap",
          g6.get("name") == "VIL1 Southwest gap A1.6 through" and not V.state(t1)["through"].get("A1.6"),
          (g6.get("name"), V.state(t1)["through"]))

    # ---------------------------------------------------------------- B. ALN1c: its own lead, not its target's
    def clamp(pos, tick, tac=None, lg=None):
        """ALN1c's _clamp for A1.6 of the Southwest pair moving to its far target; (order or None, tac, logs)."""
        lg = [] if lg is None else lg
        tac = tac or tactician(lg)
        st = scene(tick, pos=pos)
        own = [u for u in st["units"] if u["side"] == "A"]
        foes = [u for u in st["units"] if u["side"] == "E"]
        keys = {"A1.6": ("VIL1", "Southwest gap"), "A1.12": ("VIL1", "Southwest gap")}
        q = (100.0, -160.0)   # its far target among his units (E1.2, E1.3, E1.4 within ALN1_R_M)
        u = st["by_id"]["A1.6"]
        orders = {"A1.6": ("move", q[0], q[1]), "A1.12": ("move", q[0], q[1])}
        ref = AL.gap_ref(u, q, own, keys, (1.0, 0.0), orders)
        m = AL._mem(tac, tick)
        return AL._clamp(tac, st, m, u, orders["A1.6"], {"A1.6": q}, [], own, foes, (1.0, 0.0), ref), tac, lg

    far = dict(POS, **{"A1.6": (330, -10), "A1.12": (340, -5)})   # the pair walks together, 240 m from its target
    switches(True, aln=False)
    h0, _, lb0 = clamp(far, 300)
    check("B1 ALN1c old measure: the pair walking together toward a far target is clamped (the battle B bug)",
          h0 is not None and any("target" in x and "ahead of its gap group" in x for x in lb0), (h0, lb0))
    switches(True, aln=True)
    h1, _, lb1 = clamp(far, 300)
    check("B2 VIL4g: the same pair walking together is not clamped", h1 is None, (h1, lb1))
    ahead = dict(POS, **{"A1.6": (280, -40), "A1.12": (340, -5)})   # A1.6 about 60 m ahead of its mate
    la = []
    h2, ta, _ = clamp(ahead, 300, lg=la)
    check("B3 VIL4g: a unit about 60 m ahead of its gap group at a bad local value waits (a move toward its group)",
          h2 is not None and h2[0] == "move" and h2[1] > ahead["A1.6"][0] - 1.0, h2)
    check("B4 the log names its own lead and the wait cap ('is ... m ahead of its gap group')",
          any("(VIL4g: waits at most %d s) is" % AL.ALN1C_WAIT_S in x and "ahead of its gap group" in x for x in la), la)
    mid = dict(ahead, **{"A1.6": (310, -25)})   # about 30 m ahead: under 40, over the 20 m hysteresis
    h3, _, _ = clamp(mid, 310, tac=ta, lg=la)
    check("B5 hysteresis: a waiting unit 30 m ahead (over ALN1C_BACK_M) keeps waiting", h3 is not None, h3)
    h4, _, _ = clamp(ahead, 300 + AL.ALN1C_WAIT_S + 1, tac=ta, lg=la)
    check("B6 after ALN1C_WAIT_S (%d s) it goes on, logged 'ALN1c: A1.6 waited ... (VIL4g)'" % AL.ALN1C_WAIT_S,
          h4 is None and any(x.startswith("ALN1c: A1.6 waited") and x.endswith("(VIL4g)") for x in la), (h4, la[-2:]))
    close = dict(ahead, **{"A1.12": (290, -35)})   # its mate caught up
    clamp(close, 400, tac=ta, lg=la)
    h5, _, _ = clamp(ahead, 410, tac=ta, lg=la)
    check("B7 once its mate caught up the wait resets: a new lead waits again", h5 is not None, h5)
    lgl = []
    tl = tactician(lgl)
    st = scene(300, pos=far)
    own = [u for u in st["units"] if u["side"] == "A"]
    line = [st["by_id"][x] for x in ("A1.2", "A1.11", "A1.3")]
    res = []
    for aln in (False, True):
        switches(True, aln=aln)
        res.append(AL._clamp(tl, st, AL._mem(tl, 300), st["by_id"]["A1.6"], ("move", 100.0, -160.0),
                             {"A1.6": (100.0, -160.0)}, line, own, [u for u in st["units"] if u["side"] == "E"],
                             (-1.0, 0.0), None))
    check("B8 the line 1 reference (no gap group) is the same with the switch on and off", res[0] == res[1], res)

    # ---------------------------------------------------------------- C. general and riders on free points
    def lead_groups(free):
        switches(True, free=free)
        lgc = []
        tc = tactician(lgc, go=False)
        tc.step(scene(500, pos=dict(POS, **{"A1.2": (300, 0), "A1.11": (310, 0), "A1.8": (320, 0)})))
        return groups(tc), tc

    gc0, _ = lead_groups(False)
    check("C1 switch off: the general and the lurking riders keep the line shape (MX3 shifted them 35-70 m)",
          all((gc0.get(x) or {}).get("shape") == "line" for x in ("A1.1", "A1.4", "A1.10")),
          {x: (gc0.get(x) or {}).get("shape") for x in ("A1.1", "A1.4", "A1.10")})
    gc1, tc1 = lead_groups(True)
    gen = gc1.get("A1.1") or {}
    stg = [tuple(g["to"]) for u, g in gc1.items() if g["name"].endswith(" stage")]
    check("C2 on: the general on a free single point", gen.get("shape") == "free" and gen.get("positions"), gen)
    check("C3 on: the general stands off every stage slot (VIL1_REAR_M behind the main gap's stage column)",
          stg and min(V._d(gen["to"], p) for p in stg) >= V.VIL1_REAR_M - 1.0,
          (gen.get("to"), stg))
    rd = [gc1.get(x) or {} for x in ("A1.4", "A1.10")]
    check("C4 on: both lurking riders on free single points", all(g.get("shape") == "free" for g in rd),
          [g.get("name") for g in rd])
    gl = GAP[(rd[0].get("name") and next(g["name"] for g in VM.gaps if V._d(
        V._add(g["pt"], g["out"], V.VIL1_LURK_M), rd[0]["to"]) <= V.VIL4G_RIDER_GAP_M + 1.0)) or "East gap"]
    off = [abs((g["to"][0] - gl["pt"][0]) * gl["out"][1] - (g["to"][1] - gl["pt"][1]) * gl["out"][0]) for g in rd]
    check("C5 on: the riders lurk on two spots, each at least %d m off the gap axis (the stage column)"
          % V.VIL4G_RIDER_GAP_M, V._d(rd[0]["to"], rd[1]["to"]) >= 2 * V.VIL4G_RIDER_GAP_M - 1.0
          and min(off) >= V.VIL4G_RIDER_GAP_M - 1.0, (rd[0].get("to"), rd[1].get("to"), off))

    # ---------------------------------------------------------------- E. VIL4g fix: dealing by the walk, go wait speed
    P0 = {"A1.1": (462, 15), "A1.3": (325, -56), "A1.2": (319, -33), "A1.6": (314, -12), "A1.11": (314, 20),
          "A1.8": (364, -18), "A1.7": (358, 10), "A1.12": (456, 17), "A1.4": (430, 60), "A1.10": (450, 60)}
    lge = []
    te = tactician(lge, go=False)
    se = V.state(te)
    se["stage_m"] = {"North gap": 120.0, "East gap": 40.0, "Southwest gap": 120.0}   # battle B, 12:11:59
    ste = scene(300, pos=P0)
    foot = [u for u in ste["units"] if u["side"] == "A" and V.holder_rank(te, u) is not None]
    heavy = sorted(foot, key=lambda u: (0 if V.holder_rank(te, u) <= 1 else 1, -V._power(te, u), u["id"]))
    gse = [GAP["North gap"], GAP["East gap"], GAP["Southwest gap"]]
    wd = V._deal(te, se, VM, gse, heavy)
    walk = lambda u, k: V._walk_way(VM, P0[u], GAP[k], se["stage_m"][k])
    check("E1 deal (battle B start, all foot east): the heaviest stays on the main gap, 3/2/2 like the round robin, "
          "less walk in all (logged 'VIL4g: gaps dealt')", wd["North gap"][:1] == [heavy[0]["id"]]
          and sorted(len(v) for v in wd.values()) == [2, 2, 3] and any(
              x.startswith("VIL4g: gaps dealt") and int(x.split(": ")[2].split(" m")[0]) <
              int(x.split("weight ")[1].split(" m")[0]) for x in lge), (wd, lge))
    check("E2 the walk to the far Southwest gap goes round the ring (longer than the straight line through the houses), "
          "the East gap straight",
          not V._clear(VM, P0["A1.6"], V._add(GAP["Southwest gap"]["pt"], GAP["Southwest gap"]["out"], 120.0))
          and walk("A1.6", "Southwest gap") > V._d(P0["A1.6"], V._add(GAP["Southwest gap"]["pt"],
                                                                         GAP["Southwest gap"]["out"], 120.0))
          and walk("A1.6", "East gap") < 200, (walk("A1.6", "Southwest gap"), walk("A1.6", "East gap")))
    hop = unit("A1.6", 0, 0, HOP, "inf", 100)
    check("E3 go wait speed: json speed_run (hoplites %.1f m/s), an unknown type falls back to VIL4D_WALK_MPS"
          % V._speed(te, hop), V._speed(te, hop) == 2.5 and V._speed(te, dict(hop, type="no_such_unit"))
          == V.VIL4D_WALK_MPS)

    # ---------------------------------------------------------------- D. full step guard, defaults
    errs = []
    for on in (True, False):
        switches(on)
        lgy = []
        ty = tactician(lgy, go=False)
        for tk in range(500, 532, 4):
            ty.step(scene(tk))
        errs += [x for x in lgy if "error" in x.lower()]
    check("D1 full Tactician.step over 8 ticks (stage, go, through), all switches on and off: no error line",
          not errs, errs[:3])
    importlib.reload(V)
    check("D2 defaults: VIL4G_ON and VIL4G_SPEED_ON on; VIL4G_DEAL_ON on (owner 07.12.); VIL4G_FREE_ON and VIL4G_ALN_ON off (proxies "
          "worse, owner to test)", V.VIL4G_ON is True and V.VIL4G_SPEED_ON is True and V.VIL4G_FREE_ON is False
          and V.VIL4G_ALN_ON is False and V.VIL4G_DEAL_ON is True)
    check("D3 ALN1c wait cap %d s and hysteresis %d m (chosen by us)" % (AL.ALN1C_WAIT_S, AL.ALN1C_BACK_M),
          AL.ALN1C_WAIT_S == 45 and AL.ALN1C_BACK_M == 20.0)
finally:
    importlib.reload(V)

if fails:
    print("RESULT vil4g: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil4g: OK (0 errors)")
