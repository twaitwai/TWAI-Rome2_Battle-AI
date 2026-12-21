"""test_twai_morx.py - MORX: morale numbers relative to the load order (twai_morx.py, twai_moralemem.py, twai_combatstate.py,
twai_gangpower.py, twai_groundfx.py, twai_whiteflag.py, twai_lostcheck.py). Synthetic load orders (halved morale values,
a mod with other _kv_morale row names, a low base morale), DeI defaults unchanged, MORX_ON off = old behaviour.
Start: python twai_dev\\tests\\test_twai_morx.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import json
import os
import shutil
import tempfile
import time

import twai_combatstate as CS
import twai_gangpower as GP
import twai_groundfx as GX
import twai_lostcheck as LC
import twai_moralemem as MM
import twai_morx as MX
import twai_tactics as T
import twai_whiteflag as WF

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TMP = tempfile.mkdtemp(prefix="twai_morx_")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def close(a, b, eps=1e-9):
    return a is not None and b is not None and abs(a - b) <= eps


class FakeDB:
    """A unit database with n units whose morale values run from lo to hi."""

    def __init__(self, lo, hi, n=100):
        self.data = {"u%d" % i: {"morale": lo + (hi - lo) * i / float(n - 1)} for i in range(n)}


# ---------------------------------------------------------------- (f) weights follow the morale values
print("-- (f) weights per morale point")
REF = MX._ref_spread()                 # the reference p10..p90 spread of the game (DeI 22, Attila 24); FakeDB spread = 0.8 * (hi - lo)
dei = FakeDB(20.0, 20.0 + REF / 0.8)
half = FakeDB(10.0, 10.0 + REF / 1.6)
dbl = FakeDB(40.0, 40.0 + REF / 0.4)
check("MORX_ON defaults to True; a DeI-like spread (22) gives factor exactly 1.0", MX.MORX_ON is True and MX.w_factor(dei) == 1.0,
      MX.spread(dei))
check("half the morale values give twice the weight per point, double the values half", close(MX.w_factor(half), 2.0, 0.05)
      and close(MX.w_factor(dbl), 0.5, 0.05), (MX.w_factor(half), MX.w_factor(dbl)))
MX.MORX_ON = False
off_f = MX.w_factor(half)
MX.MORX_ON = True
check("a spread within 25 % of the reference, missing data, few units and MORX off (halved values) give 1.0",
      MX.w_factor(FakeDB(25.0, 25.0 + 1.2 * REF / 0.8)) == 1.0 and MX.w_factor(object()) == 1.0 and MX.w_factor(FakeDB(1.0, 2.0, 10)) == 1.0
      and off_f == 1.0, off_f)
check("extreme spreads are clamped to 0.25 .. 4.0", MX.w_factor(FakeDB(10.0, 10.5)) == 4.0 and MX.w_factor(FakeDB(0.0, 400.0)) == 0.25,
      (MX.w_factor(FakeDB(10.0, 10.5)), MX.w_factor(FakeDB(0.0, 400.0))))
check("real unit data of this PC: factor 1.0 (the shipped defaults stay)", MX.w_factor(DB) == 1.0 or not MX.unit_values(DB),
      (MX.spread(DB), MX.w_factor(DB)))


def tac_for(data):
    t = T.Tactician(DB)
    t.db = T.UnitDB.__new__(T.UnitDB)
    t.db.__dict__.update(DB.__dict__)
    t.db.data = data
    return t


def scaled(data, k):
    out = copy.deepcopy(data)
    for d in out.values():
        if isinstance(d, dict) and isinstance(d.get("morale"), (int, float)):
            d["morale"] = d["morale"] * k
    return out


TYPES = {"A1.2": ("Rom_Hastati_Early_Allied", "inf"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "E1.1": ("Aux_Ita_Socii_Extraordinarii", "inf")}
real = [k for k, d in DB.data.items() if isinstance(d, dict) and d.get("morale") is not None]
SP = MX.spread(DB)
ref_data = scaled(DB.data, REF / SP if SP else 1.0)   # the shipped data at exactly the reference spread
ta, te = tac_for(ref_data), tac_for(scaled(ref_data, 0.5))
ua, ue = {"id": "A1.2", "side": "A", "type": real[0], "men": 100}, {"id": "E1.1", "side": "E", "type": real[len(real) // 2], "men": 100}
e1, e2 = GP.edge(ta, ua, ue), GP.edge(te, ua, ue)
MX.MORX_ON = False
e2_off = GP.edge(te, ua, ue)
MX.MORX_ON = True
dm = ((ta.db.get(ua["type"]).get("morale") or 0) - (ta.db.get(ue["type"]).get("morale") or 0))
check("GP edge: a mod with half the morale values has the same morale effect as DeI; MORX off it had half (old behaviour)",
      abs(dm) > 1e-9 and close(e1, e2, 1e-6) and close(e2_off, e1 - GP.GP_MORALE_W * dm / 2.0, 1e-6), (e1, e2, e2_off, dm))
gp1 = GX._stat_points(ta, ua, {"stat_morale": 1.2}, ue, {})
gp2 = GX._stat_points(te, ua, {"stat_morale": 1.2}, ue, {})
check("groundfx morale points: the same for the halved mod with MORX on", close(gp1, gp2, 1e-6), (gp1, gp2))
check("twai_strength stays untouched: MORALE_W is an exponent on a morale ratio, scale free",
      close((te.db.get(ua["type"]).get("morale")) / (te.db.get(ue["type"]).get("morale")),
            ta.db.get(ua["type"]).get("morale") / ta.db.get(ue["type"]).get("morale")), "")

# ---------------------------------------------------------------- (d) MOR2 scale of the load order
print("-- (d) MOR2 span and keys")
check("DeI band 21 gives min span 5.0 (the old constant); a band of 10.5 gives 2.5; no band: 5.0",
      MX.min_span(21.0) == 5.0 and MX.min_span(10.5) == 2.5 and MX.min_span(None) == 5.0, (MX.min_span(21.0), MX.min_span(10.5)))
check("memory weight ramps: 0 at the min span, 1 from 30 DeI points, 1 for the weakest DeI unit (31)",
      MX.span_weight(5.0, 21.0) == 0.0 and MX.span_weight(30.0, 21.0) == 1.0 and MX.span_weight(31.0, 21.0) == 1.0
      and 0.0 < MX.span_weight(10.0, 21.0) < 1.0, "")
UMS = {"ums_broken_threshold_lower": -50.0, "ums_broken_threshold_upper": -4.0, "ums_wavering_threshold_lower": -3.0,
       "ums_wavering_threshold_upper": 7.0, "ums_shaken_threshold_lower": 8.0, "ums_shaken_threshold_upper": 16.0,
       "ums_steady_threshold_lower": 17.0, "ums_steady_threshold_upper": 0.69}
check("band: DeI rows give 21; rows without a steady key fall back to the unit morale spread; nothing gives None",
      MX.band(UMS, -4.0) == 21.0 and MX.band({}, -4.0, dei) == MX.spread(dei) and MX.band({}, -4.0) is None, "")
OTHER = {"mod_broken_threshold_upper": -2.0, "mod_broken_threshold_lower": -40.0, "mod_rout_limit": -1.0,
         "mod_steady_threshold_lower": 10.0, "morale_base": 3.0}
ATT = {"broken_finish_base_timeout": 20.0, "enemy_controls_land_rout_remaining_time": 13.0, "routing_unit_effect_distance_flank": 40.0,
       "shatter_after_rout_count": 7.0, "morale_base": 7.0}
check("find_break_key: another mod's broken upper threshold is found; timers, counts and distances are not",
      MX.find_break_key(OTHER) == "mod_broken_threshold_upper" and MX.find_break_key(ATT) is None
      and MX.find_break_key({"x_rout_threshold": 2.0}) == "x_rout_threshold" and MX.find_steady_key(OTHER) == "mod_steady_threshold_lower", "")

TYPES = {"A1.2": ("Rom_Hastati_Early_Allied", "inf"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "E1.1": ("Aux_Ita_Socii_Extraordinarii", "inf")}
POS = {"A1.2": (0, 0), "A1.3": (30, 0), "E1.1": (0, 200)}


def unit(uid, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(POS[uid][0]), "z": float(POS[uid][1]),
         "bearing": 0.0, "men": 100, "routing": False, "moving": False, "visible": True, "ammo": None,
         "general": False, "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False,
         "ctl": True, "spear": False}
    u.update(kw)
    return u


class Fat:
    def level(self, uid, default=None):
        return 0.0


NOW, FAT_FILE, MTIME = [time.mktime((2026, 12, 21, 20, 0, 0, 0, 0, -1))], os.path.join(TMP, "fat.json"), [10 ** 15]
MM.clock, MM.FILE_OVERRIDE, MM.TRUTH_OVERRIDE, MM.UMS_OVERRIDE = lambda: NOW[0], FAT_FILE, os.path.join(TMP, "truth.jsonl"), UMS
OLD_CFG = os.environ.get("TWAI_CONFIG")
CFG = os.path.join(TMP, "cfg.json")
with open(CFG, "w", encoding="utf-8") as f:
    f.write(json.dumps({"game_dir": "x"}) + "\n")
os.environ["TWAI_CONFIG"] = CFG


def fat_file(morale, flags):
    out = []
    for k, uid in enumerate(("A1.2", "A1.3", "E1.1")):
        e = {"ptr": "0x%x" % (0x100 * (k + 1)), "alive": 100, "x": POS[uid][0], "z": POS[uid][1], "pts": 0,
             "level": 0, "morale": morale[k]}
        if flags[k] is not None:
            e["rflag"] = flags[k]
        out.append(e)
    with open(FAT_FILE, "w", encoding="utf-8") as f:
        json.dump({"ver": 1, "time": NOW[0], "status": "ok", "units": out}, f)
    MTIME[0] += 10 ** 9
    os.utime(FAT_FILE, ns=(MTIME[0], MTIME[0]))


def run(plan, log=None, t=None):
    """plan: [(ticks, (m A1.2, m A1.3, m E1.1), (flags), {uid: unit kw})]; returns the tactician and the H1 scores."""
    t = t or T.Tactician(DB, log=(log.append if log is not None else None))
    t.fatigue = Fat()
    k, out = 0, []
    for n, mor, flags, kw in plan:
        for _ in range(n):
            k += 1
            NOW[0] += 1.0
            fat_file(mor, flags)
            us = [unit(uid, **kw.get(uid, {})) for uid in ("A1.2", "A1.3", "E1.1")]
            CS.update(t, {"tick": k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us},
                          "buildings": {}})
            out.append({uid: (t.h1.score(uid), t.h1.score_off(uid)) for uid in ("A1.2", "A1.3", "E1.1")})
    return t, out


def est_of(plan):
    MM.MOR1_ON = False
    try:
        return run(plan)[1]
    finally:
        MM.MOR1_ON = True


def same_scores():
    plan = [(3, (85, 38, 60), NOF, {}), (3, (18, -4, 60), NOF, FIRE)]
    on = [{k: v[0] for k, v in x.items()} for x in run(plan)[1]]
    MX.MORX_ON = False
    off = [{k: v[0] for k, v in x.items()} for x in run(plan)[1]]
    MX.MORX_ON = True
    return on == off


FIRE = {"A1.2": {"under_fire": True}, "A1.3": {"under_fire": True}}
NOF = (0, 0, 0)

# low base morale mod: DeI thresholds, calm baseline 6 (span 10), falling to the broken threshold under fire
LOW = [(3, (6, 38, 60), NOF, {}), (3, (-4, 38, 60), NOF, FIRE)]
est = est_of(LOW)[-1]["A1.2"][0]
t_on, s_on = run(LOW)
MX.MORX_ON = False
t_off, s_off = run(LOW)
MX.MORX_ON = True
w_on = MM.MOR1_WEIGHT * MX.span_weight(10.0, 21.0)
check("low base mod (baseline 6, span 10): the memory share is %.2f instead of %.2f, the score stays near the estimate" % (w_on, MM.MOR1_WEIGHT),
      abs(s_on[-1]["A1.2"][0] - (w_on * 100 + (1 - w_on) * est)) <= 1.0 and s_off[-1]["A1.2"][0] == int(round(0.75 * 100 + 0.25 * est))
      and s_on[-1]["A1.2"][0] < s_off[-1]["A1.2"][0], (s_on[-1], s_off[-1], est))
check("DeI baselines (85 and 38, spans 89 and 42): MORX on and off give the same scores",
      same_scores(), "")

# the baseline is frozen after BASE_N calm readings
FZ = [(MX.BASE_N + 2, (40, 38, 60), NOF, {}), (3, (60, 38, 60), NOF, {})]
t_fz, _ = run(FZ)
MX.MORX_ON = False
t_fo, _ = run(FZ)
MX.MORX_ON = True
check("baseline: a higher calm reading after %d calm readings does not raise it (MORX off: it does)" % MX.BASE_N,
      t_fz.mor1.base.get("A1.2") == 40 and t_fo.mor1.base.get("A1.2") == 60, (t_fz.mor1.base, t_fo.mor1.base))

# another mod's key names
MM.UMS_OVERRIDE = dict(OTHER)
lg = []
t_o, s_o = run([(3, (30, 38, 60), NOF, {}), (3, (-2, 38, 60), NOF, FIRE)], lg)
mk = [x for x in lg if x.startswith("MORX:")]
check("other mod: the broken threshold is found by words and the key is logged once",
      len(mk) == 1 and "mod_broken_threshold_upper" in mk[0] and t_o.mor1.broken(t_o) == -2.0, (mk, lg))
check("other mod: band = steady - broken = 12, min span 2.86; the memory value is used (score above the estimate)",
      t_o.mor1._band(t_o) == 12.0 and close(t_o.mor1._min_span(t_o), 12.0 * 5.0 / 21.0, 1e-5) and s_o[-1]["A1.2"][0] > est_of([(3, (30, 38, 60), NOF, {}), (3, (-2, 38, 60), NOF, FIRE)])[-1]["A1.2"][0], "")
MM.UMS_OVERRIDE = dict(ATT)
lg = []
t_n, s_n = run([(3, (30, 38, 60), NOF, {}), (3, (-2, 38, 60), NOF, FIRE)], lg)
check("no broken threshold row at all: one MOR2 line, MOR2 off (the score is the estimate)",
      len([x for x in lg if x.startswith("MOR2: no ")]) == 1 and not [x for x in lg if x.startswith("MORX:")]
      and s_n[-1]["A1.2"][0] == est_of([(3, (30, 38, 60), NOF, {}), (3, (-2, 38, 60), NOF, FIRE)])[-1]["A1.2"][0], lg)
MM.UMS_OVERRIDE = UMS

# ---------------------------------------------------------------- (e) the game's rout signal for off-map rules
print("-- (e) score_off")
SHATTER = [(3, (85, 38, 60), NOF, {}), (3, (85, -4, 60), NOF, FIRE)]          # A1.3 reads 0 %: blended score high
t_e, s_e = run(SHATTER)
est_a13 = est_of(SHATTER)[-1]["A1.3"][0]
sc, off = s_e[-1]["A1.3"]
check("memory morale at the broken threshold, no rout signal: the score is high, score_off is the pure estimate",
      sc >= 75 and off == est_a13 and off < 70, (sc, off, est_a13))
u13 = unit("A1.3", under_fire=True)
bk = WF.breaking(t_e, u13)
MX.MORX_ON = False
t_x, _ = run(SHATTER)
bk_off = WF.breaking(t_x, u13)
MX.MORX_ON = True
check("white flag (twai_whiteflag.breaking): a memory-only break score does not send the unit off the map; MORX off it did",
      bk is False and bk_off is True, (bk, bk_off))
mine = [u for u in (unit("A1.2", under_fire=True), u13)]
bad_on = [u for u in mine if (t_e.h1.level(u["id"]) or 0) >= LC.LOST1_WAVER_LEVEL or (MX.score_off(t_e, u["id"]) or 0) >= LC.LOST1_WAVER_SCORE]
check("LOST1 sign 6 reads score_off: the shattered-by-memory unit is not counted wavering", not bad_on, bad_on)
t_f, s_f = run([(3, (85, 38, 60), NOF, {}), (3, (85, -4, 60), (0, 2, 0), FIRE)])
check("memory rout flag set (game signal): score_off equals the blended score and the white flag rule fires",
      s_f[-1]["A1.3"][0] == s_f[-1]["A1.3"][1] and s_f[-1]["A1.3"][0] >= 75 and WF.breaking(t_f, u13) is True, s_f[-1])
t_r, s_r = run([(3, (85, 38, 60), NOF, {}), (3, (85, -40, 60), (0, 2, 0), {"A1.3": {"routing": True}})])
check("routing unit: score 100 and score_off 100; without a memory reading score_off equals the score",
      s_r[-1]["A1.3"] == (100, 100) and all(a == b for a, b in est_of([(3, (85, 38, 60), NOF, {})])[-1].values()), s_r[-1])
check("MX.score_off with MORX off or an H1 without score_off gives the plain score",
      (setattr(MX, "MORX_ON", False), MX.score_off(t_e, "A1.3") == t_e.h1.score("A1.3"), setattr(MX, "MORX_ON", True))[1], "")
check("memory morale, no switch off: gangpower power still uses the blended score (estimates only get lower)",
      GP._brk(t_e, "A1.3") == 1.0 - t_e.h1.score("A1.3") / 200.0, "")

MM.clock, MM.FILE_OVERRIDE, MM.TRUTH_OVERRIDE, MM.UMS_OVERRIDE = time.time, None, None, None
shutil.rmtree(TMP, ignore_errors=True)
if OLD_CFG is None:
    os.environ.pop("TWAI_CONFIG", None)
else:
    os.environ["TWAI_CONFIG"] = OLD_CFG
print("RESULT morx: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
raise SystemExit(len(fails))
