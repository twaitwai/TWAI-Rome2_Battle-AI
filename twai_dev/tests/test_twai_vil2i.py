"""test_twai_vil2i.py - VIL2i: a second village map check at the battle start (twai_vilrecheck). Replay of session
20261206_185149 Consentia (testdata/vil2d_deployments.json: the AI attacks, the deployment pick ties) with the real
minor maps of the map dump. At the battle start the player's garrison stands in the gaps and streets of
roman_minor_city_a (= greek_minor_city_c layout), points that lie in houses of barbarian_minor_city_c and
egyptian_minor_city_c: the recheck on these final positions picks the true layout. The region memory and the resume
save are temporary files, twai_battlemap.battle_setup is replaced: the real save is never read.
Needs the map dump (twai_karten); without it the replay checks pass empty.
Start: python twai_dev\\tests\\test_twai_vil2i.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import shutil
import tempfile
import time

import twai_battlemap as BM
import twai_giveup as GU
import twai_paths as P
import twai_tactics as T
import twai_terrain as TT
import twai_village as V
import twai_vilheight as VH
import twai_vilmove as VM
import twai_vilrecheck as VR

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULTS = (VR.VIL2I_ON, V.VIL2E_ON, V.VIL2D_ON, V.VIL2D_RESUME, V.VIL1B_FILE)
REAL_LOADER, REAL_REFINE, REAL_SETUP = V._loader, VH.refine, BM.battle_setup
TMP = tempfile.mkdtemp(prefix="twai_vil2i_")
V.VIL1B_FILE = os.path.join(TMP, "_villages.json")        # absolute: os.path.join(karten, it) gives this temp file
V.VIL2D_RESUME = os.path.join(TMP, "resume")             # never the real resume save
MEM = V.VIL1B_FILE
DATA = json.load(open(os.path.join(HERE, "testdata", "vil2d_deployments.json"), encoding="utf-8"))
REGION = "test_region_consentia"
CONS = "20261206_185149_consentia"
fails = []
N = [0]
CALLS = {"loader": 0, "live": None}


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, x, z, typ, kind, men):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 90.0 if uid[0] == "A" else 270.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def replay():
    """(state, defenders, attackers) of Consentia; the defenders (side E) are the player's garrison."""
    us = [unit(r[0], r[4], r[5], r[1], r[2], r[3]) for r in DATA[CONS]["units"]]
    st = {"tick": 6, "phase": "deploy", "buildings": {}, "units": us, "by_id": {u["id"]: u for u in us}}
    return st, [V._pos(u) for u in us if u["side"] == "E"], [V._pos(u) for u in us if u["side"] == "A"]


def tactician():
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified", "text": "x"}
    t.game_dir = TMP
    GU.profile(t)
    return t, logs


def write_mem(d):
    with open(MEM, "w", encoding="utf-8") as f:
        json.dump(d, f)


def read_mem():
    try:
        return json.load(open(MEM, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def scene(fam=None, region=REGION):
    """A tactician whose first pick (deployment) is the Consentia pick (empty region memory), the loader counted as
    started."""
    write_mem({})
    st, d, a = replay()
    t, logs = tactician()
    s = V.state(t)
    s["load"] = V.choose(REAL, d, a, region, MEM, V.defender_block(t, d), fam)
    s["tries"] = 1
    return t, logs, st, s


def place(st, pts, alt=None):
    """The garrison (side E) stands at pts at the battle start (unit heights alt + k when alt is given)."""
    st = dict(st, phase="battle", tick=24)
    st["units"] = [dict(u) for u in st["units"]]
    st["by_id"] = {u["id"]: u for u in st["units"]}
    es = [u for u in st["units"] if u["side"] == "E"]
    for u, p in zip(es, pts):
        u["x"], u["z"] = p
    if alt is not None:
        for k, u in enumerate(st["units"]):
            u["alt"] = alt + k
    return st


def settle(t, st, s, wait=15.0):
    """Step the hook until VIL2i is done (its thread finished and applied) or wait seconds passed."""
    t0 = time.time()
    while time.time() - t0 < wait:
        VR.step(t, st, s)
        if VR._st(t)["done"]:
            return True
        time.sleep(0.02)
    return False


def lines(logs):
    return [x for x in logs if x.startswith("VIL2i")]


def counting_loader(*a, **k):
    CALLS["loader"] += 1
    return REAL_LOADER(*a, **k)


def capturing_refine(r, models, live, *a, **k):
    CALLS["live"] = live
    return REAL_REFINE(r, models, live, *a, **k)


try:
    KARTEN = P.data_path(P.game_dir(), "twai_karten")
    REAL = [V.load(KARTEN, tl, sz) for tl, sz in V.minor_maps(KARTEN)]
except Exception:  # noqa
    REAL = []
BY = {m.tile.split("/")[-1]: m for m in REAL}
TT.newest_map = lambda game_dir, now=None, pattern="*_terrain.json": None   # no city or terrain map of this battle
BM.battle_setup = lambda path: {"folder": "main_emperor", "share": (0.34, 0.54), "type": "settlement_unfortified"}
V._loader, VH.refine = counting_loader, capturing_refine


def grid(ok):
    out = []
    x = -150.0
    while x <= 300.0:
        z = -400.0
        while z <= 150.0:
            if ok(x, z):
                out.append((x, z))
            z += 5.0
        x += 5.0
    return out


def spaced(pts, centre, n, gap=15.0, taken=()):
    sel = list(taken)
    for p in sorted(pts, key=lambda q: V._d(q, centre)):
        if len(sel) - len(taken) >= n:
            break
        if all(V._d(p, q) >= gap for q in sel):
            sel.append(p)
    return sel[len(taken):]


try:
    # ------------------------------------------------------------ 1. switch
    check("default: VIL2I_ON on", DEFAULTS[0] is True)
    V.VIL2E_ON, V.VIL2D_ON = False, True
    st0, d0, a0 = replay()
    if REAL:
        RA, BC, EC, GC = (BY["roman_minor_city_a"], BY["barbarian_minor_city_c"], BY["egyptian_minor_city_c"],
                          BY["greek_minor_city_c"])
        LAY = V.layout(RA)
        cen = V._mean(d0)
        gaps = [(round(g["inner"][0], 1), round(g["inner"][1], 1)) for g in RA.gaps
                if BC.in_house(*g["inner"]) or EC.in_house(*g["inner"])]
        street = grid(lambda x, z: RA.is_inside(x, z) and not RA.in_house(x, z) and BC.in_house(x, z)
                      and EC.in_house(x, z))
        FIN = gaps + spaced(street, cen, len(d0) - len(gaps), taken=gaps)
        eg = grid(lambda x, z: EC.in_house(x, z) and not BC.in_house(x, z) and not GC.in_house(x, z)
                  and GC.is_inside(x, z) and BC.is_inside(x, z))
        NAR = spaced(eg, cen, 4) + d0[4:]
    else:
        RA = BC = EC = GC = LAY = None
        gaps, FIN, NAR = [], d0, d0
    check("final positions: the garrison in the gaps and streets of roman_minor_city_a (inside its ring, no house), "
          "15 m apart; 4 gap points lie in barbarian c or egyptian c houses, every street point in both",
          not REAL or (len(FIN) == len(d0) and len(gaps) == 4
                       and all(RA.is_inside(*p) and not RA.in_house(*p) for p in FIN)
                       and all(V._d(p, q) >= 15.0 for i, p in enumerate(FIN) for q in FIN[i + 1:])
                       and all(BC.in_house(*p) and EC.in_house(*p) for p in FIN[4:])), (gaps, FIN))

    # ------------------------------------------------------------ 2. undecided at the deployment, picked at the start
    write_mem({})
    t, logs, st, s = scene()
    check("deployment pick of Consentia (VIL2e off): undecided, no map", not REAL or s["load"]["model"] is None,
          s["load"].get("text"))
    CALLS["loader"] = 0
    stb = place(st, FIN, alt=100.0)
    ok = settle(t, stb, s)
    m = V.model(t, stb, s)
    check("battle start, garrison in the true layout's gaps: the recheck picks the roman a / greek c layout and "
          "twai_village.model returns it", not REAL or (ok and m is not None and V.layout(m) == LAY),
          (ok, m and V._short(m), s["load"].get("text")))
    check("the late pick is marked: ld['late'] == 'battle start', sure 'battle start' (the recheck itself was sure)",
          not REAL or (s["load"].get("late") == "battle start" and s["load"].get("sure") == "battle start"),
          (s["load"].get("late"), s["load"].get("sure")))
    ln = lines(logs)
    check("one 'VIL2i:' line naming the picked map and 'the village groups start now'",
          not REAL or (len(ln) == 1 and "village map picked greek_minor_city_c" in ln[0]
                       and "start now" in ln[0]), ln)
    check("VIL2g got the unit heights of the battle start (x, z, alt of the final positions)",
          not REAL or (CALLS["live"] is not None and len(CALLS["live"]) == len(stb["units"])
                       and (FIN[0][0], FIN[0][1]) in [(p[0], p[1]) for p in CALLS["live"]]
                       and min(p[2] for p in CALLS["live"]) == 100.0), CALLS["live"] and CALLS["live"][:2])
    check("a sure recheck pick is remembered for the region as a deployment pick (VIL1b)",
          not REAL or (read_mem().get(REGION) or {}).get("tile", "").endswith("greek_minor_city_c"), read_mem())

    # ------------------------------------------------------------ 3. runs once
    for k in range(5):
        VR.step(t, place(st, d0), s)
    check("runs once: one recheck thread, later ticks with other positions change nothing",
          CALLS["loader"] == (1 if REAL else CALLS["loader"]) and len(lines(logs)) == (1 if REAL else len(lines(logs)))
          and (not REAL or V.layout(s["load"]["model"]) == LAY), (CALLS["loader"], lines(logs)))

    # ------------------------------------------------------------ 4. a chosen map is never re-picked
    write_mem({})
    t, logs, st, s = scene(fam="roman")
    before = s["load"].get("model")
    CALLS["loader"] = 0
    settle(t, place(st, NAR), s, wait=1.0)
    check("a map chosen at the deployment (VIL2e roman: roman a) is never re-picked: no thread, no line, same map",
          not REAL or (before is RA and s["load"]["model"] is RA and CALLS["loader"] == 0 and not lines(logs)
                       and VR._st(t)["done"] and not VR._st(t)["run"]), (before, CALLS["loader"], lines(logs)))
    V.VIL2E_ON = False

    # ------------------------------------------------------------ 5. no map on the final positions
    write_mem({})
    t, logs, st, s = scene()
    n0 = len((s["load"].get("vil2f") or {}).get("cands", []))
    settle(t, place(st, d0), s)
    ln = lines(logs)
    check("final positions as at the deployment: still no map, one 'still no village map' line, VIL2f keeps its 3 "
          "candidates", not REAL or (s["load"]["model"] is None and len(ln) == 1 and "still no village map" in ln[0]
                                     and n0 == 3 and len(s["load"]["vil2f"]["cands"]) == 3), (ln, n0))
    t, logs, st, s = scene()
    settle(t, place(st, NAR), s)
    cn = sorted(V._short(c["model"]) for c in s["load"]["vil2f"]["cands"])
    ln = lines(logs)
    check("four units in egyptian c houses at the start: no map, VIL2f keeps only barbarian c and greek c and runs on",
          not REAL or (s["load"]["model"] is None and cn == ["barbarian_minor_city_c minor_c",
                                                             "greek_minor_city_c minor_c"]
                       and "VIL2f keeps 2 layouts" in ln[0] and not VM._st(t)["done"]), (cn, ln))

    # ------------------------------------------------------------ 6. timing cases
    t, logs, st, s = scene()
    ld = s["load"]
    s["load"] = "running"                                  # the first pick still runs at the battle start
    VR.step(t, place(st, FIN), s)
    snap = VR._st(t)["snap"]
    VR.step(t, place(st, d0), s)
    s["load"] = ld                                         # the first pick ends later without a map
    ok = settle(t, place(st, d0), s)
    check("the first pick still runs at the battle start: the snapshot of that tick is kept, the recheck runs after it",
          not REAL or (ok and snap is not None and snap[0][:4] == FIN[:4] and s["load"]["model"] is not None
                       and V.layout(s["load"]["model"]) == LAY), (ok, snap and snap[0][:4]))
    t, logs, st, s = scene()
    s["load"], s["tries"] = None, 0
    CALLS["loader"] = 0
    VR.step(t, place(st, FIN), s)
    check("the first pick has not started at the battle start (no deployment phase): no recheck, it runs on these "
          "positions anyway", VR._st(t)["done"] and CALLS["loader"] == 0 and not lines(logs), lines(logs))
    t, logs, st, s = scene()
    stb = place(st, FIN)
    VR.step(t, stb, s)                                     # snapshot
    VR.step(t, stb, s)                                     # thread start
    t0 = time.time()
    while VR._st(t)["res"] is None and time.time() - t0 < 15.0:
        time.sleep(0.02)
    s["load"]["model"] = EC                                # VIL2f picked meanwhile
    VR.step(t, stb, s)
    ln = lines(logs)
    check("VIL2f picked meanwhile: its map stays, the recheck is dropped with one line",
          not REAL or (s["load"]["model"] is EC and len(ln) == 1 and "chosen meanwhile" in ln[0]
                       and s["load"].get("late") is None), ln)

    # ------------------------------------------------------------ 7. switch off and error guard
    VR.VIL2I_ON = False
    t, logs, st, s = scene()
    CALLS["loader"] = 0
    for k in range(3):
        VR.step(t, place(st, FIN), s)
    check("switch off: no state, no thread, no map, no line (old behaviour)",
          "_vil2i" not in t.__dict__ and CALLS["loader"] == 0 and (not REAL or s["load"]["model"] is None)
          and not lines(logs), lines(logs))
    VR.VIL2I_ON = True
    t, logs, st, s = scene()
    VR.step(t, {"tick": 24, "phase": "battle"}, s)
    check("error guard: a broken state logs 'VIL2i error' once, never raises, the check ends",
          not REAL or (len(lines(logs)) == 1 and lines(logs)[0].startswith("VIL2i error") and VR._st(t)["done"]),
          lines(logs))

    # ------------------------------------------------------------ 8. full Tactician.step (KNOWN_FIXES guard)
    got = {}
    for on in (True, False):
        VR.VIL2I_ON = on
        write_mem({})
        st, d, a = replay()
        tf, lf = tactician()
        tf.gabil.avail, tf.gabil.known = {}, True
        n_ex = 0
        started = None
        for tick in range(6, 40):
            if tick == 23:                                   # the player places his garrison at the end of deployment
                for u, p in zip([u for u in st["units"] if u["side"] == "E"], FIN):
                    u["x"], u["z"] = p
            if tick == 8:                                    # the SO1 check starts the first pick in the deployment
                V.so1_evidence(tf, dict(st, tick=tick, phase="deploy"), time.time())
            ex, _ab = tf.step(dict(st, tick=tick, phase="deploy" if tick < 24 else "battle"))
            n_ex += 1 if ex else 0
            if tick == 23:
                started = V.state(tf).get("tries")
            for _i in range(1500):                         # the loader and the recheck run in threads
                g = VR._st(tf)
                if not isinstance(V.state(tf).get("load"), str) and not (g["run"] and g["res"] is None):
                    break
                time.sleep(0.01)
        m = V.state(tf).get("model")
        got[on] = (tf.battle.get("kind"), m and V.layout(m) == LAY, n_ex, started,
                   [g["name"] for g in (tf.last_groups or []) if g["name"].startswith("VIL1")],
                   [x for x in lf if x.startswith(("VIL2i", "VIL1 error", "VIL2f"))])
    check("full step, switch on: first pick in the deployment, the battle start recheck picks the true layout, orders "
          "go out, the VIL1 gap groups run, one VIL2i line, no error",
          not REAL or (got[True][0] == "siege" and got[True][1] and got[True][2] >= 1 and got[True][3]
                       and got[True][4] and len([x for x in got[True][5] if x.startswith("VIL2i")]) == 1
                       and not any("error" in x for x in got[True][5])), got[True])
    check("full step, switch off: no map, orders go out, no VIL1 groups, no VIL2i line (as before)",
          got[False][0] == "siege" and not got[False][1] and got[False][2] >= 1 and not got[False][4]
          and not [x for x in got[False][5] if x.startswith("VIL2i") or "error" in x], got[False])
finally:
    BM.battle_setup = REAL_SETUP
    V._loader, VH.refine = REAL_LOADER, REAL_REFINE
    VR.VIL2I_ON, V.VIL2E_ON, V.VIL2D_ON, V.VIL2D_RESUME, V.VIL1B_FILE = DEFAULTS
    shutil.rmtree(TMP, ignore_errors=True)
print("RESULT %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
