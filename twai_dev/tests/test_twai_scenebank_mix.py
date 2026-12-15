"""test_twai_scenebank_mix.py - the army mix scenes and the 14.12. metrics of twai_dev/tools/twai_scenebank.py: the metric
functions on hand-made records, the mix specs (unit keys exist, power balance), and every mix scene built and run for a
short horizon in its own process. A test of a measuring tool, no game code. Start: python twai_dev\\tests\\test_twai_scenebank_mix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import subprocess
import sys
import tempfile

import twai_scenebank as SB
import twai_tactics as T

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def make(n, pos=None, men=None, orders=None, phase="engage", fired=None, rout=None, hopeless=None):
    f = lambda fn, empty: [fn(i) if fn else empty for i in range(n)]   # noqa: E731
    return {"t": [1 + i for i in range(n)], "pos": f(pos, {}), "men": f(men, {}), "rout": f(rout, []),
            "ord": f(orders, {}), "grp": f(None, {}), "own": f(None, {}), "phase": [phase] * n,
            "fired": f(fired, []), "ufire": f(None, []), "hopeless": f(hopeless, False)}


META = {"ai": ["A1", "A2", "A3"], "en": ["E1", "E2"],
        "cls": {"A1": "general", "A2": "rider", "A3": "main", "E1": "main", "E2": "ranged"},
        "start": {"A1": 100, "A2": 100, "A3": 200, "E1": 200, "E2": 100},
        "rng": {}, "ammo": {}}

# --- churn: A2 changes its target every 2 s for 20 s (10 changes in 20 rider-seconds = 5 per 10 s)
ch = make(20, pos=lambda i: {"A2": [0, i], "E1": [500, 0]},
          orders=lambda i: {"A2": ["attack", "E%d" % (i // 2 % 2 + 1), None]})
v, na = SB.churn_rider(ch, META)
check("churn_rider: a changed attack target counts (about 5 per rider per 10 s)", v is not None and 4.0 <= v <= 5.5, (v, na))
calm = make(20, pos=lambda i: {"A2": [0, i], "E1": [500, 0]}, orders=lambda i: {"A2": ["attack", "E1", None]})
check("churn_rider: one steady order is 0 per 10 s", SB.churn_rider(calm, META)[0] == 0.0)
check("churn_rider: n/a without a rider", SB.churn_rider(calm, dict(META, cls={"A1": "general", "A2": "main"}))[0] is None)

# --- ride-through: A2 rides along x at 5 m/s, passes E1 standing at (50, 0) at distance 5 m
ride = make(30, pos=lambda i: {"A2": [i * 5 - 40, 5], "E1": [50, 0]}, orders=lambda i: {"A2": ["move", 200, 5, True]})
n, _ = SB.ridethrough_n(ride, META)
check("ridethrough_n: a moving rider within 12 m of an enemy without an attack order is one episode", n == 1, n)
att = make(30, pos=lambda i: {"A2": [i * 5 - 40, 5], "E1": [50, 0]},
           orders=lambda i: {"A2": ["attack", "E1", None]})
check("ridethrough_n: an attack order on that enemy is no ride-through", SB.ridethrough_n(att, META)[0] == 0)
firing = make(30, pos=lambda i: {"A2": [i * 5 - 40, 5], "E1": [50, 0]}, orders=lambda i: {"A2": ["move", 200, 5, True]},
              fired=lambda i: ["A2"])
check("ridethrough_n: a firing rider is not counted", SB.ridethrough_n(firing, META)[0] == 0)
stand = make(30, pos=lambda i: {"A2": [50, 5], "E1": [50, 0]}, orders=lambda i: {"A2": ["move", 200, 5, True]})
check("ridethrough_n: a standing rider is not counted", SB.ridethrough_n(stand, META)[0] == 0)

# --- head-on: A3 walks into E1 (arrives at record 20), stays
ho = make(40, pos=lambda i: {"A3": [-20 + min(i, 20), 0], "E1": [0, 0], "E2": [0, 300], "A2": [0, 100]})
first, _ = SB.head_on_first_s(ho, META)
secs, _ = SB.head_on_s(ho, META)
check("head_on_first_s / head_on_s: main foot against main foot within 12 m from record 9", first is not None and 8 <= first <= 12 and
      secs >= 25, (first, secs))
check("melee_us_ai and melee_us_en count the same pair", SB.melee_us_ai(ho, META)[0] == SB.melee_us_en(ho, META)[0] > 0)
check("head_on_first_s: n/a when a side has no main line", SB.head_on_first_s(ho, dict(META, cls={"A1": "general", "A3": "ranged",
      "E1": "main"}))[0] is None)

# --- quit: the withdraw order at tick 50 and the hopeless flag at 80; the AI lost 50 of 400 men by tick 50
men = lambda i: {"A1": 100, "A2": 100, "A3": 200 - min(i, 50), "E1": 200 - min(i, 40), "E2": 100}   # noqa: E731
q = make(100, pos=lambda i: {"A3": [0, 0], "E1": [500, 0]}, men=men, hopeless=lambda i: i >= 80)
applied = [[50, "A3", "withdraw"], [60, "E1", "withdraw"], [70, "A2", "rout"]]
check("wd_first_s and wd_units: AI orders only", SB.wd_first_s(q, META, applied)[0] == 50 and SB.wd_units(q, META, applied)[0] == 2,
      (SB.wd_first_s(q, META, applied), SB.wd_units(q, META, applied)))
check("hopeless_s: first flagged record", SB.hopeless_s(q, META)[0] == 81, SB.hopeless_s(q, META))
own, _ = SB.quit_loss_own_pct(q, META, applied)
en, _ = SB.quit_loss_en_pct(q, META, applied)
check("quit_loss_*_pct: percent of the start men at the first withdraw order", own is not None and abs(own - 100.0 * 49 / 400) < 0.5
      and en is not None and abs(en - 100.0 * 40 / 300) < 0.5, (own, en))
check("quit_loss: n/a when the AI never quits", SB.quit_loss_own_pct(make(10, men=men), META, [])[0] is None)
check("loss_own_pct and loss_en_pct on the last record", abs(SB.loss_own_pct(q, META)[0] - 100.0 * 50 / 400) < 0.5
      and abs(SB.loss_en_pct(q, META)[0] - 100.0 * 40 / 300) < 0.5)

# --- dead time: contact at record 0 (A3 at 10 m of E1), then the AI steps back to 100 m and nobody fires
dead = make(60, pos=lambda i: {"A3": [0, 10 if i < 5 else 100], "E1": [0, 0]}, men=men)
check("dead_s: standing off within 200 m with nobody firing counts, the melee does not",
      40 <= SB.dead_s(dead, META)[0] <= 55, SB.dead_s(dead, META))
check("dead_s: n/a without contact", SB.dead_s(make(5, pos=lambda i: {"A3": [0, 900], "E1": [0, 0]}), META)[0] is None)

# --- the catalogue and the scene lists
raw = {"rec": q, "meta": META, "logs": [], "applied": applied, "tick_exc": []}
m = SB.measure(raw)
check("measure(): every catalogue metric is a number or (None, reason)", set(m) == set(SB.METRIC_KEYS) and all(
      (v[0] is None and v[1]) or isinstance(v[0], (int, float, str)) for v in m.values()),
      [k for k, v in m.items() if not ((v[0] is None and v[1]) or isinstance(v[0], (int, float, str)))])
check("scene lists: old 7 unchanged, 9 mix scenes, all with a text, ALL_SCENES is the sum",
      len(SB.SCENE_NAMES) == 7 and len(SB.MIX_SCENES) == 9 and SB.ALL_SCENES == SB.SCENE_NAMES + SB.MIX_SCENES
      and all(s in SB.SCENE_TEXT for s in SB.ALL_SCENES) and set(SB.MIX_SCENES) == set(SB.MIX_SCENE_DEF))

# --- the mix specs: every key exists in the unit data, the roles are the intended ones, the stats power is balanced
DB = T.UnitDB(os.path.join(_twaipath.MOD_CODE, "twai_units.json"))
keys = {s[1] for s in SB.ROMAN} | {s[1] for sp in SB.MIXES.values() for s in sp}
check("every unit key of the mix specs is in the unit data", all(DB.get(k) for k in keys), [k for k in keys if not DB.get(k)])


def share(spec, roles):
    body = [s for s in spec if s[0] != "gen"]
    return sum(1 for s in body if (DB.get(s[1]).get("role") in roles)) / float(len(body))


riders = ("shock_cav", "missile_cav")
check("mix_cav has half riders incl. missile riders, horse archers mostly missile cavalry",
      abs(share(SB.MIXES["cav"], riders) - 0.5) < 0.01 and any(DB.get(s[1])["role"] == "missile_cav" for s in SB.MIXES["cav"])
      and share(SB.MIXES["horse_archers"], ("missile_cav",)) > 0.6, (share(SB.MIXES["cav"], riders)))
check("swords mostly melee_inf, spears mostly spear or pike, missile mostly foot missiles",
      share(SB.MIXES["swords"], ("melee_inf",)) > 0.6 and share(SB.MIXES["spears"], ("spear_inf", "pike_inf")) > 0.6
      and share(SB.MIXES["missile"], ("missile_inf", "javelin_inf")) > 0.6)
pr = SB.spec_power(SB.ROMAN, db=DB)
bad = []
for name, (mix, ai_mix, role, beh) in SB.MIX_SCENE_DEF.items():
    pm = SB.spec_power(SB.MIXES[mix], SB.MIX_MEN[name], DB)
    ratio = pm / pr if ai_mix else pr / pm   # AI power over player power
    want = 0.97 if role == "defender" else 1.06
    if abs(ratio - want) > 0.04 or len(SB.MIX_MEN[name]) != len(SB.MIXES[mix]):
        bad.append((name, round(ratio, 3)))
check("both sides are about equal in stats power (AI attacks 1.06, AI defends 0.97, within 0.04)", not bad, bad)

# --- every mix scene builds and runs 30 ticks in its own process; the raw record gives numbers
tmp = tempfile.mkdtemp(prefix="twai_sbmix_")
env = dict(os.environ, PYTHONHASHSEED="0")
env.pop("TWAI_GAME", None)
tool = os.path.join(_twaipath.TOOLS if hasattr(_twaipath, "TOOLS") else os.path.dirname(SB.__file__), "twai_scenebank.py")
root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(SB.__file__))))
bad = []
for sc in SB.MIX_SCENES:
    out = os.path.join(tmp, sc + ".json")
    p = subprocess.run([sys.executable, tool, "--one", sc, "--tree", root, "--ticks", "30", "--raw-out", out], env=env,
                       capture_output=True, text=True)
    if p.returncode != 0 or not os.path.exists(out):
        bad.append((sc, (p.stderr or "")[-200:]))
        continue
    raw = json.load(open(out))
    mm = SB.measure(raw)
    if (len(raw["rec"]["t"]) != 30 or raw["meta"]["scene"] != sc or raw["tick_exc"] or set(mm) != set(SB.METRIC_KEYS)
            or not isinstance(mm["loss_own_pct"][0], (int, float))):
        bad.append((sc, "bad record", raw["tick_exc"][:1]))
check("each of the 9 mix scenes builds, runs 30 ticks without exception and measures", not bad, bad)

print("RESULT scenebank_mix: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
