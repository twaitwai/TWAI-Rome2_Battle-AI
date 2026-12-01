"""test_twai_terr1.py - TERR1: terrain position advice from the heights (twai_position.py).
Synthetic height fields on a game grid of 200 x 200 samples of 5 m (a hill, a valley, a uniform slope, flat ground,
a hill to the side) with the live unit heights matching it (so the map passes the TERR1 fit check), plus scenes with
live heights only, a map that does not fit, an unseen enemy, no enemy seen and other battle kinds.
Start: python twai_dev\\tests\\test_twai_terr1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import time

import twai_mapfiles as M
import twai_position as TP
import twai_tactics as T
import twai_terrainmap as TM

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("Rom_Principes_Early_Allied", "inf"), "A1.6": ("Gre_Royal_Cav", "cav"),
         "A1.7": ("3c_Aux_Archers", "ranged"), "A1.8": ("3c_Aux_Archers", "ranged")}
for k in range(1, 9):
    TYPES["E1.%d" % k] = ("Gre_Bronze_Shield_Pike", "inf")
FIELD = {"kind": "field", "ai": "defender", "battle_type": "land_normal", "text": "Field battle (test)."}
EFF = {"stat": {}, "move": {}, "enum": {0: ["forest"], 1: ["grass"], 6: ["deep_water"]}, "from": {}, "packs": [],
       "height": {"melee_height_damage_modifier_max_coefficient": 0.1, "melee_height_damage_modifier_max_difference": 1.0,
                  "relative_melee_height_delta_divisor": 0.04, "missile_height_damage_modifier_max_coefficient": 0.1,
                  "missile_height_damage_modifier_max_difference": 20.0}}
N, CELL = 200, 5.0   # x = -500 + 5 ix, z = 500 - 5 iy


def game(fh):
    hv, wv, gv = [], [], []
    for iy in range(N):
        for ix in range(N):
            hv.append(fh(-500 + CELL * (ix + 0.5), 500 - CELL * (iy + 0.5)))
            wv.append(-1000.0)
            gv.append(1)
    tile = M.TileTerrain(M.Grid(N, N, hv), M.Grid(N, N, wv), M.Grid(N, N, gv, 1.0), None, CELL)
    return tile, {"x0": -500.0, "z0": 500.0, "rot": 0.0, "cell": CELL, "dh": 0.0}


def unit(uid, x, z, fh, men=150, visible=True, dalt=0.0):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 180.0 if uid[0] == "E" else 0.0, "men": men, "routing": False, "moving": False,
            "visible": visible, "ammo": None, "general": uid.endswith(".1"), "width": 30.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False,
            "alt": fh(x, z) + dalt, "ability": None}


def army(fh, ez=250.0, ex=0.0, emen=450, enemy=True, dalt=0.0):
    own = [unit("A1.1", 0, -330, fh, dalt=dalt), unit("A1.6", 150, -280, fh, dalt=dalt),
           unit("A1.7", -20, -300, fh, dalt=dalt), unit("A1.8", 20, -300, fh, dalt=dalt)]
    own += [unit("A1.%d" % (k + 2), -75 + 50 * k, -250, fh, dalt=dalt) for k in range(4)]
    his = [unit("E1.%d" % (k + 1), ex - 140 + 40 * k, ez, fh, men=emen) for k in range(8)] if enemy else []
    return own + his


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


def tactician(logs, g=None, battle=FIELD):
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(battle)
    t.gabil.avail = {}
    t.gabil.known = True
    t._tr1_eff = EFF
    if g is not None:
        t.tr1_game = g
    return t


def run(fh, us, g=True, battle=FIELD):
    logs = []
    t = tactician(logs, game(fh) if g else None, battle)
    st = scene(1, us)
    TM.update(t, st)
    return t, st, logs


def ang(a, b):
    d = abs(math.degrees(math.atan2(a[0], a[1]) - math.atan2(b[0], b[1]))) % 360
    return min(d, 360 - d)


def face_off(dp, his):
    c = T.centroid(T.pos(e) for e in his if e.get("visible") is not False)
    f = (dp["face"][0] - dp["anchor"][0], dp["face"][1] - dp["anchor"][1])
    return ang(f, (c[0] - dp["anchor"][0], c[1] - dp["anchor"][1]))


def terr1(logs):
    return [s for s in logs if s.startswith("TERR1")]


def hill(x, z):
    return 15.0 * math.exp(-((x ** 2 + (z + 120.0) ** 2) / 90.0 ** 2))   # hill top at (0, -120)


def valley(x, z):
    return 10.0 * min(1.0, abs(x) / 150.0)                                # valley floor along x = 0


def slope(x, z):
    return -0.05 * z                                                      # falls 5 m per 100 m towards him (+z)


def flat(x, z):
    return 0.0


def side_hill(x, z):
    return 16.0 * math.exp(-(((x - 350.0) ** 2 + (z + 250.0) ** 2) / 55.0 ** 2))   # hill top at (350, -250)


check("switches TERR1_ON and TERR1_PLAN_ON default on", TP.TERR1_ON is True and TP.TERR1_PLAN_ON is True)

# --- 1. hill: defend, the line takes the hill facing the visible enemy
us = army(hill)
tac, st, logs = run(hill, us)
t0 = time.time()
dp = tac.default_plan(st)
dt = time.time() - t0
a = tac.__dict__.get("_terr1") or {}
best = a.get("best") or {}
his = [u for u in us if u["side"] == "E"]
check("hill: map source passes the fit check against the live heights", "checked against" in (a.get("src") or ""),
      a.get("src"))
check("hill: posture defend, best position on the hill (within 60 m of the top), under 3 s",
      dp["posture"] == "defend" and best and T.dist(best["pos"], (0.0, -120.0)) < 60.0 and best["rise"] > 5.0
      and dt < 3.0,
      (dp["posture"], best.get("pos"), best.get("rise"), "%.2f s" % dt))
check("hill: the plan stands on the hill (TR1 took it, TERR1 agrees and does not move it again)",
      T.dist(dp["anchor"], (0.0, -120.0)) < 60.0 and T.dist(dp["anchor"], best["pos"]) < 60.0, (dp["anchor"], terr1(logs)))
check("hill: the face points at his visible centre (FACE1 within 40 deg)", face_off(dp, his) < 5.0, face_off(dp, his))
for _k in range(3):
    tac.default_plan(st)
check("hill: one TERR1 log line over four default plans, with score and reason",
      len(terr1(logs)) == 1 and "score" in terr1(logs)[0] and "over the approach" in terr1(logs)[0], terr1(logs))
anc, fw = TP.plan_anchor(tac, st, (0.0, -220.0), (0.0, 1.0), "attack", dp["roles"])
check("hill: attack posture keeps the anchor (no hold phase), logs advice only",
      anc == (0.0, -220.0) and any("no hold phase" in s for s in terr1(logs)), terr1(logs)[-1:])
anc, fw = TP.plan_anchor(tac, st, (0.0, -220.0), (0.0, 1.0), "defend", dp["roles"])
check("hill: defend, an anchor below the hill moves onto it, the face at his centre",
      T.dist(anc, (0.0, -120.0)) < 60.0 and ang(fw, (0.0 - anc[0], 250.0 - anc[1])) < 1.0
      and "plan anchor" in terr1(logs)[-1], (anc, fw, terr1(logs)[-1:]))
txt = tac.briefing(st, ["Battle start"])
check("hill: Claude's start briefing has the TERRAIN ADVICE block with best, alternative, reach and flanks",
      "TERRAIN ADVICE" in txt and "best position (" in txt and "alternative (" in txt and "reachable in" in txt
      and "flank anchors" in txt and "over the approach" in txt, txt[txt.find("TERRAIN ADVICE"):][:400])
check("hill: missiles gain from the height (share of missile units in the score)", best.get("mis", 0) > 0,
      best.get("mis"))

# --- 2. valley: the line does not stay in the valley (an anchor on the valley floor moves out)
us = army(valley)
tac, st, logs = run(valley, us)
dp = tac.default_plan(st)
anc, fw = TP.plan_anchor(tac, st, (0.0, -220.0), (0.0, 1.0), "defend", dp["roles"])
a = tac.__dict__.get("_terr1") or {}
best = a.get("best") or {}
cur = a.get("cur") or {}
check("valley: the valley floor is scored as a valley, the best spot is not", cur.get("valley") is True
      and best and not best["valley"] and abs(best["pos"][0]) >= 100.0, (cur.get("valley"), best.get("pos")))
check("valley: the plan leaves the valley floor", abs(anc[0]) >= 100.0 and abs(dp["anchor"][0]) >= 100.0,
      (anc, dp["anchor"]))

# --- 3. uniform slope: no spot is better, the plan stays; the advice names the downslope
us = army(slope)
tac, st, logs = run(slope, us)
TP.TERR1_ON = False
dp_off = tac.default_plan(st)
TP.TERR1_ON = True
dp = tac.default_plan(st)
best = (tac.__dict__.get("_terr1") or {}).get("best") or {}
check("slope: not clearly better, the plan keeps the anchor", dp["anchor"] == dp_off["anchor"]
      and any("not clearly better" in s for s in terr1(logs)), (dp["anchor"], dp_off["anchor"], terr1(logs)))
check("slope: the advice names the ground falling towards the enemy", best and best["fall"] is not None
      and best["fall"] > 2.0, best.get("fall"))

# --- 4. flat ground: nothing to gain, the plan stays
us = army(flat)
tac, st, logs = run(flat, us)
TP.TERR1_ON = False
dp_off = tac.default_plan(st)
TP.TERR1_ON = True
dp = tac.default_plan(st)
check("flat: the plan anchor and face stay as without TERR1", dp["anchor"] == dp_off["anchor"]
      and dp["face"] == dp_off["face"], (dp["anchor"], dp_off["anchor"]))

# --- 5. reach: a hill 350 m to the side (beyond TR1's 250 m) is taken only when he is far enough away
us = army(side_hill, ez=450.0)
tac, st, logs = run(side_hill, us)
dp_far = tac.default_plan(st)
check("reach: enemy far, the line walks onto the side hill", T.dist(dp_far["anchor"], (350.0, -250.0)) < 80.0,
      (dp_far["anchor"], terr1(logs)))
us = army(side_hill, ez=0.0)
tac, st, logs = run(side_hill, us)
dp_near = tac.default_plan(st)
a = tac.__dict__.get("_terr1") or {}
check("reach: enemy near, no pick and no plan anchor on the side hill (out of reach before contact)",
      T.dist(dp_near["anchor"], (350.0, -250.0)) > 100.0 and all(
          T.dist(s_["pos"], (350.0, -250.0)) > 100.0 for s_ in [a.get("best")] + (a.get("alts") or []) if s_),
      (dp_near["anchor"], terr1(logs)))

# --- 6. unseen enemy: hidden units on the hill do not change anything (no position, no height)
us = army(hill)
hid = [unit("E1.%d" % k, x, -120.0, hill, visible=False, dalt=30.0) for k, x in ((7, -20.0), (8, 20.0))]
us = [u for u in us if u["id"] not in ("E1.7", "E1.8")]
tac, st, logs = run(hill, us)
dp_a = tac.default_plan(st)
tac2, st2, logs2 = run(hill, us + hid)
dp_b = tac2.default_plan(st2)
check("unseen enemy: identical plan and advice with hidden units standing on the hill",
      dp_a["anchor"] == dp_b["anchor"] and dp_a["face"] == dp_b["face"] and T.dist(dp_b["anchor"], (0.0, -120.0)) < 60
      and tac2.tr1.live.n == tac.tr1.live.n, (dp_a["anchor"], dp_b["anchor"], tac2.tr1.live.n, tac.tr1.live.n))

# --- 7. no enemy seen: the deployment bearing, contact time a guess, face along the bearing
us = army(hill, enemy=False)
tac, st, logs = run(hill, us)
dp = tac.default_plan(st)
txt = "\n".join(TP.brief_lines(tac, st))
anc, fw = TP.plan_anchor(tac, st, (0.0, -220.0), (0.0, 1.0), "defend", dp["roles"])
check("no enemy seen: advice with a guessed contact time; in a defence the hill, face along the bearing (+z)",
      "contact time a guess" in txt and T.dist(anc, (0.0, -120.0)) < 60.0 and ang(fw, (0.0, 1.0)) < 1.0,
      (txt[:300], anc, fw))

# --- 8. live heights only: candidates only where units stood
us = army(hill)
tac, st, logs = run(hill, us, g=False)
tac.default_plan(st)
a = tac.__dict__.get("_terr1") or {}
cells = tac.tr1.live.samples()
picks = [s for s in [a.get("best")] + (a.get("alts") or []) if s]
check("live only: source named, every pick within the live height radius of a sampled cell",
      "live unit heights" in (a.get("src") or "") and all(
          min(T.dist(s["pos"], (x, z)) for x, z, _h in cells) <= TM.LIVE_R_M for s in picks),
      (a.get("src"), [s["pos"] for s in picks]))

# --- 9. a map that does not fit the live heights is not used
us = army(hill, dalt=30.0)
tac, st, logs = run(hill, us)
tac.default_plan(st)
a = tac.__dict__.get("_terr1") or {}
check("map fit check: 30 m off, the map is not used (live heights only)", "not used" in (a.get("src") or "")
      and "rms" in (a.get("src") or ""), a.get("src"))

# --- 10. switches (side hill scene: TR1 does not reach it, TERR1 does)
us = army(side_hill, ez=450.0)
tac, st, logs = run(side_hill, us)
TP.TERR1_PLAN_ON = False
dp = tac.default_plan(st)
txt = "\n".join(TP.brief_lines(tac, st))
TP.TERR1_PLAN_ON = True
check("TERR1_PLAN_ON off: the plan keeps its anchor, the briefing still advises the side hill",
      T.dist(dp["anchor"], (350.0, -250.0)) > 150.0 and "best position (3" in txt or "best position (4" in txt, (dp["anchor"], txt[:300]))
tac, st, logs = run(side_hill, us)
TP.TERR1_ON = False
dp = tac.default_plan(st)
txt = tac.briefing(st, ["Battle start"])
TP.TERR1_ON = True
check("TERR1_ON off: old plan, no TERR1 log, no TERRAIN ADVICE",
      T.dist(dp["anchor"], (350.0, -250.0)) > 150.0 and not terr1(logs) and "TERRAIN ADVICE" not in txt
      and "_terr1" not in tac.__dict__, (dp["anchor"], terr1(logs)))

# --- 11. other battle kinds: no advice
bad = []
for b in ({"kind": "ambush", "ai": "defender", "battle_type": "land_ambush", "text": "Ambush (test)."},
          {"kind": "field", "ai": "defender", "battle_type": "land_bridge", "text": "Bridge (test)."}):
    tac, st, logs = run(side_hill, us, battle=b)
    dp = tac.default_plan(st)
    if terr1(logs) or TP.brief_lines(tac, st) or T.dist(dp["anchor"], (350.0, -250.0)) < 150.0:
        bad.append((b["battle_type"], dp["anchor"], terr1(logs)))
check("ambush and bridge battles: no TERR1 advice, plan unchanged", not bad, bad)

# --- 12. the prompt line for Claude
with open(os.path.join(MOD_CODE, "rules_common.md"), "rb") as fh_:
    raw = fh_.read()
check("rules_common.md explains TERRAIN ADVICE and keeps one line ending (CRLF or LF)",
      b"TERRAIN ADVICE" in raw and raw.count(b"\r\n") in (0, raw.count(b"\n")))

print("TERR1: %d failures" % len(fails))
raise SystemExit(len(fails))
