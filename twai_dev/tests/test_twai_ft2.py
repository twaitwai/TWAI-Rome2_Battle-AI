"""test_twai_ft2.py - FT2: twai_fatigue.py calibrated to the DeI fatigue table (DeI_kv_fatigue).
Run: python twai_dev\\tests\\test_twai_ft2.py   (exit code = number of fails)
Expectations are computed from F.DEI_KV and F.SIM_HZ, so a later change of SIM_HZ moves them along.
"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys
import twai_fatigue as F

FAILS = 0


def check(name, ok, info=""):
    global FAILS
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        FAILS += 1


class DB:
    def get(self, key):
        return DATA.get(key)


class Tac:
    db = DB()


DATA = {
    "inf": {"speed_walk": 4.0, "speed_run": 8.0, "category": "inf_melee", "class": "inf_mel", "attributes": []},
    "inf_res": {"speed_walk": 4.0, "speed_run": 8.0, "category": "inf_melee", "attributes": ["fatigue_res"]},
    "cav": {"speed_walk": 6.0, "speed_run": 14.0, "category": "cavalry", "class": "cav_shk", "attributes": []},
    "lcav": {"speed_walk": 6.0, "speed_run": 14.0, "category": "cavalry", "class": "cav_mis", "attributes": []},
    "art": {"speed_walk": 2.0, "speed_run": 3.0, "category": "artillery", "class": "art_fld", "attributes": []},
}
TAC = Tac()


def unit(uid, typ, x, z=0.0, side="A"):
    return {"id": uid, "side": side, "kind": "inf", "type": typ, "x": x, "z": z,
            "men": 100, "routing": False, "visible": True, "hidden": False}


def first_second(mk, label_level, limit=3000):
    """Seconds until unit A1.1 reaches label_level (0..5), or None."""
    f = F.Fatigue()
    for s in range(limit + 1):
        f.update(TAC, {"tick": s, "phase": "battle", "units": mk(s)})
        if f.level("A1.1") >= label_level:
            return s
    return None


def dei_secs(key, threshold):
    """Seconds the DeI table needs from fresh to a threshold (DeI points) at SIM_HZ."""
    return threshold / (F.DEI_KV[key] * F.SIM_HZ)


run = lambda s: [unit("A1.1", "inf", 8.0 * s)]
melee = lambda s: [unit("A1.1", "inf", 0.0), unit("E1.1", "inf", 0.0, 15.0, side="E")]

# --- 1 table values (source: DeI_kv_fatigue) ---------------------------------------------
check("DeI rates in the table", F.DEI_KV["idle"] == -25 and F.DEI_KV["walking"] == 3 and F.DEI_KV["running"] == 15
      and F.DEI_KV["combat"] == 20 and F.DEI_KV["charging"] == 30 and F.DEI_KV["running_cavalry_light"] == 11)
check("exhausted threshold 90000 = level 5", F.DEI_EXHAUSTED == 90000 and F.level_of(100.0) == 5.0)
check("DeI tired 54000 maps to label tired", F.label_of(F.level_of(54000 * 100.0 / F.DEI_EXHAUSTED)) == "tired")
check("running rate per second from the table", abs(F.dei_rate("running") - 15 * F.SIM_HZ / 900) < 1e-9)

# --- 2 running foot: not tired before the DeI rate allows -------------------------------------
t_w = first_second(run, 2.0)
t_t = first_second(run, 3.0)
check("running foot winded at the DeI time (+-2 s)", t_w is not None and abs(t_w - dei_secs("running", 36000)) <= 2, t_w)
check("running foot tired at the DeI time (+-2 s)", t_t is not None and abs(t_t - dei_secs("running", 54000)) <= 2, t_t)
check("running foot not winded within 120 s (old model: 44 s)", t_w is not None and t_w > 120, t_w)

# --- 3 melee and walking ---------------------------------------------------------------------
t_m = first_second(melee, 3.0)
check("melee tired at the DeI combat time (+-2 s)", t_m is not None and abs(t_m - dei_secs("combat", 54000)) <= 2, t_m)
f = F.Fatigue()
for s in range(541):
    f.update(TAC, {"tick": s, "phase": "battle", "units": [unit("A1.1", "inf", 4.0 * s)]})
check("9 min walking stays below active (DeI: active after 10 min)", f.level("A1.1") < 1.0, f.level("A1.1"))
check("9 min walking costs the DeI walking rate", abs(f.level("A1.1") - 540 * F.dei_rate("walking") / 20) < 0.01)

# --- 4 idle recovery -------------------------------------------------------------------------
f = F.Fatigue()
f.update(TAC, {"tick": 0, "phase": "battle", "units": [unit("A1.1", "inf", 0.0)]})
f.mem["A1.1"].pts = 100.0
for s in range(1, 200):
    f.update(TAC, {"tick": s, "phase": "battle", "units": [unit("A1.1", "inf", 0.0)]})
want = max(0.0, 100.0 + 199 * F.dei_rate("idle")) / 20
check("199 s idle recovers at the DeI idle rate", abs(f.level("A1.1") - want) < 0.01, (f.level("A1.1"), want))
for s in range(200, 400):
    f.update(TAC, {"tick": s, "phase": "battle", "units": [unit("A1.1", "inf", 0.0)]})
check("exhausted to fresh within 400 s idle (DeI 360 s)", f.level("A1.1") == 0.0)

# --- 5 fatigue_res, cavalry, artillery -------------------------------------------------------
check("fatigue_res running = (15-5)/15 of normal", abs(F.dei_rate("running", True) / F.dei_rate("running") - 10 / 15) < 1e-9)
f = F.Fatigue()
f.update(TAC, {"tick": 0, "phase": "battle", "units": [unit("A1.1", "inf_res", 0.0)]})
f.mem["A1.1"].pts = 40.0
for s in range(1, 61):
    f.update(TAC, {"tick": s, "phase": "battle", "units": [unit("A1.1", "inf_res", 4.0 * s)]})
check("fatigue_res unit recovers while walking (3-5 < 0)", f.level("A1.1") < 2.0, f.level("A1.1"))
check("run key: shock cavalry", F.run_key(DATA["cav"]) == "running_cavalry")
check("run key: missile cavalry is light", F.run_key(DATA["lcav"]) == "running_cavalry_light")
check("run key: foot and unknown", F.run_key(DATA["inf"]) == "running" and F.run_key(None) == "running")
f = F.Fatigue()
for s in range(61):
    f.update(TAC, {"tick": s, "phase": "battle", "units": [unit("A1.1", "lcav", 14.0 * s), unit("A1.2", "cav", 14.0 * s, 50.0)]})
check("light cavalry tires 11/15 of shock cavalry", abs(f.level("A1.1") / f.level("A1.2") - 11 / 15) < 0.01)
f = F.Fatigue()
for s in range(61):
    f.update(TAC, {"tick": s, "phase": "battle", "units": [unit("A1.1", "art", 1.0 * s)]})
check("artillery walking uses walking_artillery", abs(f.level("A1.1") - 60 * F.dei_rate("walking_artillery") / 20) < 0.01)

# --- 6 SIM_HZ is the one scale knob -----------------------------------------------------------
old_hz = F.SIM_HZ
F.SIM_HZ = 5.0
t_w5 = first_second(run, 2.0)
F.SIM_HZ = old_hz
check("half SIM_HZ doubles the time to winded", t_w5 is not None and abs(t_w5 - 2 * t_w) <= 3, (t_w5, t_w))

# --- 7 table equals the DeI pack dump (skipped when the dump is missing) ------------------------
dump = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
pk = "___divide_et_impera_010_part1.pack"
if os.path.isdir(os.path.join(dump, "twai_packdump", pk)):
    from twai_dbmerge import DB as DumpDB
    kv = {r["key"]: r["value"] for r in DumpDB(os.path.join(dump, "twai_packdump"), [pk],
                                               os.path.join(dump, "schema_rom2.ron")).rows("_kv_fatigue")}
    check("DEI_KV equals DeI_kv_fatigue in the dump", all(kv.get(k) == v for k, v in F.DEI_KV.items())
          and kv.get("threshold_exhausted") == F.DEI_EXHAUSTED, kv)
else:
    print("SKIP dump check (no twai_packdump)")

print("%d FAIL" % FAILS if FAILS else "ALL PASS (FT2)")
sys.exit(FAILS)
