"""test_twai_cav2.py - CAV2 (game test 20261130_151845 battle 2, twai_cavrisk.py): JG1's cover counts only riders
ordered along and our general only when he rides with them; his missile cavalry is a JG1 threat; an MC1 cover attacks
only at CMD4 value >= 1.5 against his free riders within 150 m of the target; MC1 ends when the covered rider's job
ends. Scenes: the B2 start (positions of tick 51, types and men of the briefing) and a B2-like cover scene.
Start: python twai_dev\\tests\\test_twai_cav2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_cavrisk as CR
import twai_javgeneral as JG
import twai_mcavcover as MCC
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


# B2 (151845): A1.1 Molosson Agema (our general), A1.4 Tarantinoi Hippeis, A1.5 Equites Campaniae (javelin riders);
# his general E1.1 Custodes, E1.5 Equites Campaniae (missile cav), E1.6 Equites Samnitici Mercennarii.
TYPES = {"A1.1": ("Gre_Royal_Cav", "cav", 74), "A1.2": ("Gre_Bronze_Shield_Pike", "inf", 185),
         "A1.3": ("Gre_Hoplites", "inf", 144), "A1.4": ("Gre_Tarantine_Cav", "cav", 77),
         "A1.5": ("AOR_9_Campanian_Cav", "cav", 52), "A1.6": ("Gre_Hoplites", "inf", 133),
         "A1.8": ("Gre_Tarantine_Colonist_Levies", "inf", 225),
         "E1.1": ("Rom_General", "cav", 73), "E1.2": ("Rom_Hastati", "inf", 103), "E1.3": ("Rom_Principes", "inf", 87),
         "E1.4": ("Rom_Hastati", "inf", 97), "E1.5": ("AOR_9_Campanian_Cav", "cav", 75),
         "E1.6": ("MERC_Sam_Hired_Riders", "cav", 51)}
B2 = {"A1.1": (84, 404), "A1.2": (30, 325), "A1.3": (15, 325), "A1.4": (-56, 406), "A1.5": (-88, 404),
      "A1.6": (52, 325), "A1.8": (-15, 373), "E1.1": (-38, -208), "E1.2": (-20, -207), "E1.3": (-7, -209),
      "E1.4": (10, -209), "E1.5": (30, -208), "E1.6": (49, -208)}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.8": "line1",
         "A1.4": "hammer_left", "A1.5": "hammer_right"}


def unit(uid, x, z, **kw):
    typ, kind, men = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": 260.0 if uid == "A1.5" else None, "general": uid.endswith(".1"),
         "width": 40.0 if kind == "inf" else None, "hidden": False, "under_fire": False, "range": None, "idle": False,
         "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": {"skirmish", "fire"}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (-5.0, 330.0), (-5.0, -200.0)   # B2: TWAI on the hill in the north, his army 540 m south
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
    t.init_men = {k: v[2] for k, v in TYPES.items()}
    t.gabil.avail, t.gabil.known = {}, True
    return t


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


def jrun(t, st):
    """JG1 alone on the B2 start groups; True when A1.5 hunts."""
    gs = [mv("Hammer left waits", "A1.4", -56.0, 406.0), mv("Hammer right waits", "A1.5", -88.0, 404.0),
          mv("General", "A1.1", 84.0, 404.0), {"name": "Line 1", "units": ["A1.2", "A1.3", "A1.6", "A1.8"],
                                               "task": "halt"}]
    t.tick, t.notes = st["tick"], {}
    t.observe(st)
    JG.apply(t, st, gs, t.foes(st))
    return any(str(x.get("name")).startswith("JG1 ") and "A1.5" in x["units"] for x in gs)


def jlines(logs, word):
    return [x for x in logs if x.startswith("JG1: ") and word in x]


__import__("twai_cavsweep").CS1_ON = False   # the scenes test JG1 and MC1 alone (CS1 would sweep with the riders)

print("--- 1. switch, values")
check("1a: CAV2_ON on, CAV2_FREE_M 150 m, MC1 attack need = CMD4_SOLO_R 1.5", CR.CAV2_ON is True
      and CR.CAV2_FREE_M == 150.0 and abs(CR._solo_r() - 1.5) < 1e-9)
t0, _l = tactician([]), None
e15 = unit("E1.5", 0, 0)
check("1b: his missile cavalry E1.5 is a JG1 threat with CAV2 (NR.CHASE_SKIP holds without it)",
      CR.threat_rider(t0, e15) and not CR.threat_rider(t0, unit("E1.2", 0, 0)))

print("--- 2. B2 start: A1.5 614 m on E1.1, our general A1.1 stays behind")
CR.CAV2_ON = False
lo = []
to = tactician(lo)
h_old = jrun(to, scene(51, B2))
CR.CAV2_ON = True
old = jlines(lo, "A1.5 on E1.1: path direct, spot (-44, -140)")
# owner 15.12.: CMD4_GEN_R 1.5 (was 2.0): the cover ratio 1.8 with the general is over the need now, so the game rule
# hunts ("A1.5 hunts the general E1.1 (path direct, ...", need 1.5); with 2.0 it was "no hunt (A1.5 on E1.1: ..., need 2.0)"
old = old or jlines(lo, "A1.5 hunts the general E1.1 (path direct, spot (-44, -140)")
check("2a: CAV2 off (the game rule): the direct ride to the game's spot (-43, -141), caught in 44 to 45 s, and the cover "
      "counts our general A1.1 who stays 172 m behind (need 1.5, owner 15.12.; game 2.1 hunt, this scene 1.8: hunt)",
      len(old) == 1 and "catches it in 4" in old[0] and "need 1.5" in old[0], lo[-3:])
ln = []
tn = tactician(ln)
h_new = jrun(tn, scene(51, B2))
no = jlines(ln, "no hunt (A1.5 on E1.1")
r_new = float(no[0].split("cover ratio ")[1].split(" ")[0]) if no else 9.0
check("2b: CAV2 on: no hunt, the cover is A1.5 alone (no rider ordered along, the general does not ride: need 1.5, "
      "ratio %.1f)" % r_new, not h_new and len(no) == 1 and "need 1.5" in no[0] and r_new < 1.0, ln[-3:])
check("2c: the threats name his missile cavalry E1.5 (the game test line had only E1.1 and E1.6)",
      bool(no) and "E1.5 " in no[0].split("his free riders", 1)[-1], no)
check("2d: along(): nothing rides with A1.5 on E1.1 at the start", CR.along(tn, "A1.5", "E1.1") == set())

print("--- 3. riders ordered along count; our general only when he rides with them")
lg = []
tg = tactician(lg)
tg.__dict__["_gh2"] = {"tick": 50, "job": {"gid": "E1.1", "ids": ["A1.1", "A1.4"]}, "said": {}, "cool": {}}
check("3a: along(): a GH2 mass on E1.1 with A1.1 and A1.4 rides along (A1.5 itself left out)",
      CR.along(tg, "A1.5", "E1.1") == {"A1.1", "A1.4"})
tg.__dict__["_gh2"]["job"]["gid"] = "E1.9"
tg.__dict__["_mc1"] = {"cov": {"A1.5": {"cov": "A1.4", "e": "E1.6", "t0": 40, "seen": 50}}, "pull": set(), "err": False}
check("3b: along(): a mass on another general does not count, the MC1 cover A1.4 of A1.5 does",
      CR.along(tg, "A1.5", "E1.1") == {"A1.4"})
fake = [{"u": unit("A1.1", 0, 0)}, {"u": unit("A1.4", 0, 0)}]
c1, f1 = CR.cover_cands(tg, unit("A1.5", 0, 0), "E1.1", fake, ["A1.1", "A1.4"])
check("3c: cover_cands(): the general who stays behind leaves the cover and the fixed start ids, A1.4 stays",
      [x["u"]["id"] for x in c1] == ["A1.4"] and f1 == ["A1.4"], (c1, f1))
CR.CAV2_ON = False
c0, f0 = CR.cover_cands(tg, unit("A1.5", 0, 0), "E1.1", fake, ["A1.1", "A1.4"])
CR.CAV2_ON = True
check("3d: CAV2 off: cover_cands() leaves both lists as they were", c0 is fake and f0 == ["A1.1", "A1.4"])
lr = []
tr = tactician(lr)
tr.__dict__["_gh2"] = {"tick": 50, "job": {"gid": "E1.1", "ids": ["A1.1", "A1.4"]}, "said": {}, "cool": {}}
_GEN_R, CR_C4 = None, __import__("twai_cmdcav")
_GEN_R, CR_C4.CMD4_GEN_R = CR_C4.CMD4_GEN_R, 2.0   # owner 15.12.: CMD4_GEN_R 1.5; pinned to 2.0, so "need 2.0" tells
jrun(tr, scene(51, B2))                           # the general counts (the solo need is 1.5)
CR_C4.CMD4_GEN_R = _GEN_R
ride = jlines(lr, "A1.5 on E1.1: path direct")
check("3e: B2 start with a GH2 mass of A1.1 and A1.4 on E1.1: the general rides along and counts (need 2.0)",
      len(ride) == 1 and "need 2.0" in ride[0], lr[-3:])

print("--- 4. MC1: the cover ends when the covered rider's job ends")
MCC.MC1_ON = True
HUNT = {"name": "JG1 hunt A1.5 E1.1", "units": ["A1.5"], "task": "attack", "target": "E1.1", "run": True}
ESC = mv("Escape SV1 A1.5", "A1.5", -60.0, 250.0)
REST = {"name": "Line 1", "units": ["A1.2", "A1.3", "A1.6", "A1.8"], "task": "halt"}
OTH = [mv("Hammer left waits", "A1.4", -56.0, 300.0), mv("General", "A1.1", 84.0, 404.0), REST]
MPOS = dict(B2, **{"A1.5": (-50, -58), "A1.4": (-23, 124), "E1.1": (-41, -177), "E1.5": (14, -179),
                   "E1.6": (33, -179)})   # tick 121 of B2


def mrun(t, tick, pos, rider_group, **kw):
    st = scene(tick, pos, **kw)
    t.tick, t.notes = tick, {}
    gs = copy.deepcopy([rider_group] + OTH)
    MCC.apply(t, st, gs, t.foes(st))
    return {x: g for g in gs for x in g.get("units") or []}


lm = []
tm = tactician(lm)
g1 = mrun(tm, 121, MPOS, HUNT)
rec = (tm.__dict__.get("_mc1") or {}).get("cov", {}).get("A1.5") or {}
check("4a: A1.5 hunts E1.1 forward: MC1 sends A1.4 as cover and notes the job JG1",
      rec.get("cov") == "A1.4" and rec.get("job") == "JG1"
      and str(g1["A1.4"]["name"]).startswith("Cover MC1 A1.5"), (rec, lm[-3:]))
g2 = mrun(tm, 122, MPOS, ESC)
check("4b: the hunt ends (A1.5 now in Escape SV1): MC1 ends the cover 'job of A1.5 ended (JG1 -> SV1)'",
      "A1.5" not in tm.__dict__["_mc1"]["cov"] and not str(g2["A1.4"]["name"]).startswith("Cover MC1")
      and any("MC1: cover A1.4 over (CAV2: the job of A1.5 ended (JG1 -> SV1))" in x for x in lm), lm[-3:])
CR.CAV2_ON = False
lo2 = []
to2 = tactician(lo2)
mrun(to2, 121, MPOS, HUNT)
g3 = mrun(to2, 122, MPOS, ESC)
CR.CAV2_ON = True
check("4c: CAV2 off (the game test): the cover goes on after the hunt ended",
      str(g3["A1.4"]["name"]).startswith("Cover MC1 A1.5"), lo2[-3:])
check("4d: job_of(): a role default group is no job, JG1 and SV1 groups are",
      CR.job_of(OTH[0]) is None and CR.job_of(HUNT) == "JG1" and CR.job_of(ESC) == "SV1")
r0 = {"cov": "A1.4"}
CR.mark_job(r0, OTH[0])
w0 = CR.job_ended(tm, r0, "A1.5", HUNT)
w1 = CR.job_ended(tm, r0, "A1.5", ESC)
check("4e: a cover started on a role default takes the rider's first job (JG1) and ends when it ends",
      w0 is None and r0.get("job") == "JG1" and w1 is not None and "JG1 -> SV1" in w1, (r0, w0, w1))

print("--- 5. MC1: the cover attacks only at CMD4 value >= 1.5 against his free riders within 150 m")
CH1_OLD = __import__("twai_cavhold").CH1_ON
__import__("twai_cavhold").CH1_ON = False   # CH1's army hold (cover_held) let the game's cover attack through: pinned off
# tick 137 of B2: E1.1 rides on A1.5, E1.5 and E1.6 beside him; A1.4 covers 40 m behind A1.5
APOS = dict(B2, **{"A1.5": (-53, -14), "A1.4": (-40, 20), "E1.1": (-43, -80), "E1.5": (-22, -81),
                   "E1.6": (-12, -84)})


def cover_job(t, now):
    t.__dict__["_mc1"] = {"cov": {"A1.5": {"cov": "A1.4", "e": "E1.1", "t0": now - 5, "seen": now - 1, "job": "JG1"}},
                          "pull": set(), "err": False}


la = []
ta = tactician(la)
cover_job(ta, 137)
ga = mrun(ta, 137, APOS, HUNT)
cv = [x for x in la if x.startswith("CAV2: MC1 cover A1.4 does not attack E1.1")]
check("5a: E1.1 with E1.5 and E1.6 beside him: A1.4 does not attack, it keeps its cover point (move)",
      ga["A1.4"]["task"] == "move" and str(ga["A1.4"]["name"]).startswith("Cover MC1 A1.5"), (ga.get("A1.4"), la[-3:]))
check("5b: log names the value under 1.5 and his riders E1.1, E1.5, E1.6 within 150 m",
      len(cv) == 1 and "E1.1, E1.5, E1.6 within 150 m" in cv[0] and "needs 1.5" in cv[0], la[-3:])
CR.CAV2_ON = False
lb = []
tb = tactician(lb)
cover_job(tb, 137)
gb = mrun(tb, 137, APOS, HUNT)
CR.CAV2_ON = True
check("5c: CAV2 off (the game test): A1.4 attacks E1.1 into E1.5 and E1.6",
      gb["A1.4"]["task"] == "attack" and gb["A1.4"].get("target") == "E1.1", gb.get("A1.4"))
SOLO = dict(APOS, **{"E1.5": (60, -230), "E1.6": (80, -230)})
lc = []
tc = tactician(lc)
cover_job(tc, 137)
gc = mrun(tc, 137, SOLO, HUNT)
ok_line = [x for x in lc if x.startswith("CAV2: MC1 cover A1.4 attacks E1.1")]
check("5d: E1.1 alone (his riders back with his foot): A1.4 and A1.5 together reach 1.5, A1.4 attacks",
      gc["A1.4"]["task"] == "attack" and gc["A1.4"].get("target") == "E1.1" and len(ok_line) == 1, (gc.get("A1.4"), lc[-3:]))
st_in = scene(137, dict(APOS, **{"A1.4": (-40, -70)}))
b_in = st_in["by_id"]
td = tactician([])
check("5e: a cover already in melee with E1.1 (10 m) may go on attacking it (no back turned in melee: NR1, ESC1)",
      CR.attack_ok(td, st_in, b_in["A1.4"], b_in["A1.5"], b_in["E1.1"]) is True)

__import__("twai_cavhold").CH1_ON = CH1_OLD
print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
