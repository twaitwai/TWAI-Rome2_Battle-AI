"""test_twai_vil2f.py - VIL2f: village map proof by movement (twai_vilmove). Units follow the streets: a layout on which
units clearly walk through houses is wrong. Replay of session 20261206_185149 Consentia (testdata/vil2d_deployments.json:
the AI attacks, five maps in three layouts tie 3.51 to 3.40) with the real minor maps of the map dump. The region
memory and the resume save are temporary files, twai_battlemap.battle_setup is replaced: the real save is never read.
Needs the map dump (twai_karten); without it the replay checks pass empty.
Start: python twai_dev\\tests\\test_twai_vil2f.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import shutil
import tempfile
import time

import twai_battlefield as BF
import twai_battlemap as BM
import twai_giveup as GU
import twai_paths as P
import twai_tactics as T
import twai_terrain as TT
import twai_village as V
import twai_vilmove as VM

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULTS = (VM.VIL2F_ON, V.VIL2E_ON, V.VIL2D_ON, V.VIL2D_RESUME, V.VIL1B_FILE)
TMP = tempfile.mkdtemp(prefix="twai_vil2f_")
V.VIL1B_FILE = os.path.join(TMP, "_villages.json")        # absolute: os.path.join(karten, it) gives this temp file
V.VIL2D_RESUME = os.path.join(TMP, "resume")             # never the real resume save
MEM = V.VIL1B_FILE
PB = os.path.join(TMP, BM.PREBATTLE)
DATA = json.load(open(os.path.join(HERE, "testdata", "vil2d_deployments.json"), encoding="utf-8"))
REAL_SETUP = BM.battle_setup
REGION = "test_region_consentia"
fails = []
N = [0]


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
    """A tactician whose loader result is the Consentia pick (VIL2e family fam), (tac, logs, st, state)."""
    st, d, a = replay()
    t, logs = tactician()
    s = V.state(t)
    s["load"] = V.choose(REAL, d, a, region, MEM, V.defender_block(t, d), fam)
    return t, logs, st, s


def deep_pt(m, others, need=None):
    """A point at least need metres inside a house of m and in no house of the other models."""
    need = need if need is not None else VM.VIL2F_DEEP_M + 3.0
    for x0, x1, z0, z1, _poly in m.houses:
        x = x0
        while x <= x1:
            z = z0
            while z <= z1:
                if VM.depth(m, (x, z)) >= need and not any(o.in_house(x, z) for o in others):
                    return (x, z)
                z += 2.0
            x += 2.0
    return None


def graze_pt(m, others):
    """A point inside a house of m but less than VIL2F_DEEP_M from its outline, in no house of the others."""
    for x0, x1, z0, z1, poly in m.houses:
        for k in range(len(poly)):
            a, b = poly[k], poly[(k + 1) % len(poly)]
            mx, mz = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
            cx, cz = (x0 + x1) / 2.0, (z0 + z1) / 2.0
            L = max(1e-6, ((cx - mx) ** 2 + (cz - mz) ** 2) ** 0.5)
            p = (mx + (cx - mx) * 3.0 / L, mz + (cz - mz) * 3.0 / L)
            if m.in_house(*p) and VM.depth(m, p) < VM.VIL2F_DEEP_M and not any(o.in_house(*p) for o in others):
                return p
    return None


def run(t, st, s, ticks, at=None, t0=30, routing=()):
    """Step the hook for ticks ticks from t0: the units of at stand at their point from the second tick on."""
    st = dict(st, phase="battle")
    for k in range(ticks):
        st["tick"] = t0 + k
        for u in st["units"]:
            if k >= 1 and at and u["id"] in at:
                u["x"], u["z"] = at[u["id"]]
            u["routing"] = u["id"] in routing
        VM.step(t, st, s)
    return st


try:
    KARTEN = P.data_path(P.game_dir(), "twai_karten")
    REAL = [V.load(KARTEN, tl, sz) for tl, sz in V.minor_maps(KARTEN)]
except Exception:  # noqa
    REAL = []
BY = {m.tile.split("/")[-1]: m for m in REAL}
TT.newest_map = lambda game_dir, now=None, pattern="*_terrain.json": None   # no city or terrain map of this battle
BM.battle_setup = lambda path: {"folder": "main_emperor", "share": (0.34, 0.54), "type": "settlement_unfortified"}
CONS = "20261206_185149_consentia"

try:
    # ------------------------------------------------------------ 1. switch and guessed values
    check("defaults: VIL2F_ON on, DEEP 8 m, 3 ticks, 2 units or 6 solo ticks, 120 s, moved 10 m",
          DEFAULTS[0] is True and (VM.VIL2F_DEEP_M, VM.VIL2F_TICKS, VM.VIL2F_UNITS, VM.VIL2F_SOLO_TICKS,
                                   VM.VIL2F_MAX_S, VM.VIL2F_MOVED_M) == (8.0, 3, 2, 6, 120.0, 10.0))
    V.VIL2E_ON, V.VIL2D_ON = False, True

    # ------------------------------------------------------------ 2. candidates of the Consentia tie
    t, logs, st, s = scene()
    vf = s["load"].get("vil2f") or {}
    cn = sorted(V._short(c["model"]) for c in vf.get("cands", []))
    check("Consentia tie (VIL2e off): no map, three candidate layouts (barbarian c, greek c = roman a, egyptian c = "
          "persian a); roman_minor_city_b (2.93, breaks the rules) is none",
          not REAL or (s["load"]["model"] is None and len(cn) == 3
                       and cn == ["barbarian_minor_city_c minor_c", "egyptian_minor_city_c minor_c",
                                  "greek_minor_city_c minor_c"]), cn)
    check("the candidates carry the region and the memory file", not REAL or (vf.get("region"), vf.get("mem")) == (
        REGION, MEM), vf)
    t2, _l2, _s2, s2 = scene(fam="roman")
    cn2 = [V._short(c["model"]) for c in (s2["load"].get("vil2f") or {}).get("cands", [])]
    check("VIL2e family roman: the pick is roman_minor_city_a and only roman layouts are candidates (a layout VIL2e "
          "excluded never comes back)",
          not REAL or (V._short(s2["load"]["model"]) == "roman_minor_city_a minor_a" and cn2 == [
              "roman_minor_city_a minor_a"]), (cn2, s2["load"]["text"]))

    if REAL:
        A, B, C = BY["barbarian_minor_city_c"], BY["greek_minor_city_c"], BY["egyptian_minor_city_c"]
        pa, pb = deep_pt(A, [B, C]), deep_pt(B, [A, C])
        ga = graze_pt(A, [B, C])
    else:
        A = B = C = pa = pb = ga = None
    check("depth: a point deep in a barbarian c house (>= 11 m) lies in no house of the other two layouts; a graze "
          "point is in a house but less than 8 m deep",
          not REAL or (pa and pb and ga and VM.depth(A, pa) >= 11.0 and VM.depth(B, pa) == 0.0
                       and A.in_house(*ga) and VM.depth(A, ga) < 8.0), (pa, pb, ga))
    E = [u["id"] for u in st["units"] if u["side"] == "E"]

    # ------------------------------------------------------------ 3. what counts as a clear walk
    if REAL:
        t, logs, st, s = scene()
        run(t, st, s, 4, {E[0]: pa})
        g = t._vil2f
        check("one unit 3 ticks deep in a barbarian c house: a clear walk, but alone not yet enough (2 units or 6 ticks)",
              E[0] in g["walkers"].get(V.layout(A), ()) and not g["dropped"], (g["walkers"], g["dropped"]))
        t, logs, st, s = scene()
        run(t, st, s, 4, {E[0]: pa, E[1]: (pa[0] + 1.0, pa[1])})
        check("two units 3 ticks deep in a barbarian c house drop that layout (log VIL2f:), the tie of two stays",
              V.layout(A) in t._vil2f["dropped"] and s["load"]["model"] is None
              and any(x.startswith("VIL2f: layout of barbarian_minor_city_c") for x in logs), logs)
        t, logs, st, s = scene()
        run(t, st, s, 7, {E[0]: pa})
        check("one unit 6 ticks deep in a house drops the layout on its own", V.layout(A) in t._vil2f["dropped"],
              t._vil2f["solo"])
        t, logs, st, s = scene()
        run(t, st, s, 10, {E[0]: ga, E[1]: ga})
        check("units only grazing a house edge (inside, less than 8 m deep) never count, 9 ticks",
              not t._vil2f["walkers"] and not t._vil2f["dropped"], t._vil2f["walkers"])
        t, logs, st, s = scene()
        st = dict(st, phase="battle")
        home = {u: V._pos(st["by_id"][u]) for u in E[:2]}
        for k in range(10):
            st["tick"] = 30 + k
            for uid in E[:2]:
                p = pa if k % 2 else (home[uid][0] + 30.0, home[uid][1])
                st["by_id"][uid]["x"], st["by_id"][uid]["z"] = p
            VM.step(t, st, s)
        check("in a house one tick only, out the next (five times): never counts", not t._vil2f["walkers"],
              t._vil2f["walkers"])
        t, logs, st, s = scene()
        run(t, st, s, 10, {E[0]: pa, E[1]: pa}, routing=(E[0], E[1]))
        check("routing units deep in a house never count", not t._vil2f["walkers"], t._vil2f["walkers"])
        t, logs, st, s = scene()
        for uid in E[:2]:
            st["by_id"][uid]["x"], st["by_id"][uid]["z"] = pa
        run(t, st, s, 10)
        check("units that did not move since the first check (their deployment spot) never count",
              not t._vil2f["walkers"], t._vil2f["walkers"])

        # ------------------------------------------------------------ 4. tie resolved
        write_mem({"other_region": {"tile": "x/y", "size": "minor"}})
        t, logs, st, s = scene()
        run(t, st, s, 4, {E[0]: pa, E[1]: pa, E[2]: pb, E[3]: pb})
        m = V.model(t, st, s)
        check("barbarian c and greek c dropped: the tie resolves to egyptian c (sure movement), the village groups "
              "start (model() gives it), log 'VIL2f: village map'",
              m is C and s["load"]["sure"] == "movement"
              and any(x.startswith("VIL2f: village map egyptian_minor_city_c") and "start now" in x for x in logs), logs)
        mem = read_mem()
        check("the resolved map is remembered for the region as VIL1b does, other regions kept",
              mem.get(REGION, {}).get("tile") == C.tile and "other_region" in mem, mem)
        check("after the decision the check stops (no further logs, no further counting)",
              t._vil2f["done"] and len([x for x in logs if x.startswith("VIL2f")]) == 3, logs)
        write_mem({})
        t, logs, st, s = scene()
        foe = st["by_id"]["A1.2"]
        e4 = st["by_id"][E[4]]
        foe["x"], foe["z"] = e4["x"] + 20.0, e4["z"]
        run(t, st, s, 4, {E[0]: pa, E[1]: pa, E[2]: pb, E[3]: pb})
        check("units already in contact when the tie resolves: no late start (no map), only logged and remembered",
              s["load"]["model"] is None and any("do not start late" in x for x in logs)
              and read_mem().get(REGION, {}).get("tile") == C.tile, logs)
        write_mem({})
        t, logs, st, s = scene()
        run(t, st, s, 125, None)
        check("no clear walk in 120 s: the check stops with one log line, no map",
              t._vil2f["done"] and s["load"]["model"] is None
              and any(x.startswith("VIL2f: 3 layouts still tied after 120 s") for x in logs), logs)

        # ------------------------------------------------------------ 5. a chosen map (VIL2e) with a clear walk
        V.VIL2E_ON = True
        R = BY["roman_minor_city_a"]
        pr = deep_pt(R, [])
        write_mem({REGION: {"tile": R.tile, "size": R.size, "seen": "x"}, "other_region": {"tile": "x/y", "size": "s"}})
        t, logs, st, s = scene(fam="roman")
        chosen = s["load"]["model"]
        run(t, st, s, 4, {E[0]: pr, E[1]: pr})
        check("chosen map roman a with a clear house walk: kept for this battle (no switch), logged once 'looks wrong'",
              chosen is R and s["load"]["model"] is R and V.model(t, st, s) is R
              and len([x for x in logs if x.startswith("VIL2f: map roman_minor_city_a minor_a looks wrong")]) == 1, logs)
        mem = read_mem()
        check("its region memory is dropped (the next battle picks again), other regions kept",
              REGION not in mem and "other_region" in mem and any("region memory of %s dropped" % REGION in x
                                                                  for x in logs), mem)
        write_mem({REGION: {"tile": A.tile, "size": A.size, "seen": "x"}})
        t, logs, st, s = scene(fam="roman")
        run(t, st, s, 4, {E[0]: pr, E[1]: pr})
        check("a region memory that names another map is kept", read_mem().get(REGION, {}).get("tile") == A.tile,
              read_mem())
        V.VIL2E_ON = False

        # ------------------------------------------------------------ 6. switch off
        VM.VIL2F_ON = False
        write_mem({})
        t, logs, st, s = scene()
        run(t, st, s, 8, {E[0]: pa, E[1]: pa, E[2]: pb, E[3]: pb})
        check("switch off: no candidates, no counting, no map, no log (old behaviour)",
              s["load"].get("vil2f") is None and "_vil2f" not in t.__dict__ and s["load"]["model"] is None
              and not [x for x in logs if x.startswith("VIL2f")] and read_mem() == {}, logs)
        VM.VIL2F_ON = True

        # ------------------------------------------------------------ 7. full Tactician.step (KNOWN_FIXES guard)
        got = {}
        for on in (True, False):
            VM.VIL2F_ON = on
            write_mem({})
            st, d, a = replay()
            tf, lf = tactician()
            tf.gabil.avail, tf.gabil.known = {}, True
            n_ex = 0
            for tick in range(6, 40):
                if tick >= 28:
                    for uid, p in ((E[0], pa), (E[1], pa), (E[2], pb), (E[3], pb)):
                        st["by_id"][uid]["x"], st["by_id"][uid]["z"] = p
                ex, _ab = tf.step(dict(st, tick=tick, phase="deploy" if tick < 24 else "battle"))
                n_ex += 1 if ex else 0
                for _i in range(300):
                    if not isinstance(V.state(tf).get("load"), str):
                        break
                    time.sleep(0.01)
            got[on] = (tf.battle.get("kind"), V.state(tf).get("model"), n_ex,
                       [g["name"] for g in (tf.last_groups or []) if g["name"].startswith("VIL1")],
                       [x for x in lf if x.startswith(("VIL2f", "VIL1 error"))])
        check("full step, switch on: the Consentia village resolves to egyptian c by movement, orders go out, the VIL1 "
              "gap groups run, no error",
              got[True][0] == "siege" and got[True][1] is C and got[True][2] >= 1 and got[True][3]
              and not any("error" in x for x in got[True][4]), got[True])
        check("full step, switch off: no map, orders go out, no VIL1 groups, no VIL2f line (as before)",
              got[False][0] == "siege" and got[False][1] is None and got[False][2] >= 1 and not got[False][3]
              and not got[False][4], got[False])
finally:
    BM.battle_setup = REAL_SETUP
    VM.VIL2F_ON, V.VIL2E_ON, V.VIL2D_ON, V.VIL2D_RESUME, V.VIL1B_FILE = DEFAULTS
    shutil.rmtree(TMP, ignore_errors=True)
print("RESULT %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
