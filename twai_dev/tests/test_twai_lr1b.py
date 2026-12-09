"""test_twai_lr1b.py - LR1b (game test 20261206_000910, battle 1): LR1 gave A1.4 a rear charge on E1.2 although FR1/FR2
found both ways round blocked, and the 60 s directive still held A1.4 after 93 s (tactics extends an attack while its
target fights, up to the start plan's 90 s). Now LR1 asks FR1's own way check (twai_flankround.ways_blocked) and picks
the next reachable option; LR1's directives end at their time. Synthetic scenes (FR2 test geometry, LV2 live scene).
Start: python twai_dev\\tests\\test_twai_lr1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import tempfile

import twai_exec as X
import twai_flankfall as FF
import twai_flankround as FR
import twai_general2 as G2
import twai_localreview as LR
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE = "Gre_Bronze_Shield_Pike"
fails = []
num = [0]


def check(name, ok, info=""):
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# --- A. FR1's way check (FR2 test geometry: E1.2 pike, E1.3 / E1.4 on its flanks, A1.3 binds the front)
def unit(uid, kind, x, z, typ=None, width=40.0, bearing=0.0, men=120):
    return {"id": uid, "side": uid[0], "type": typ or "t_" + uid, "kind": kind, "x": float(x), "z": float(z),
            "bearing": bearing, "men": men, "routing": False, "moving": False, "visible": True, "ammo": None,
            "general": False, "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": False}


def fscene(us, extra=True):
    st = {"tick": 1, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    if extra:
        st.update({"pa1_field": True, "phase": "battle", "fr1_blocks": {"E1.2": "pike"}})
    return st


def base(e4=(44, 8), mover=("A1.5", "cav", -30, 60)):
    return [unit("E1.2", "inf", 0, 0, typ=PIKE, width=60.0), unit("E1.3", "inf", -44, 8), unit("E1.4", "inf", *e4),
            unit(*mover), unit("A1.3", "inf", 0, 25, bearing=180.0)]


def fr1_order(us, how="rear"):
    FR.flush(None)
    st = fscene(us)
    ex = X.Executor()
    u, t = st["by_id"]["A1.5"], st["by_id"]["E1.2"]
    o = FR.order(ex, u, {"group": {"attack_from": how, "units": ["A1.5"]}}, t, [], st, None)
    FR.flush(None)
    return o, ex.status.get("A1.5") or ""


fr2 = FF.FR2_ON
FF.FR2_ON = False   # parity with FR1's own hold (FR2 would hand the unit another enemy)
us = base()
st = fscene(us)
wb = FR.ways_blocked(DB, st["by_id"]["A1.5"], st["by_id"]["E1.2"], st, "rear")
o, stat = fr1_order(us)
check("A1 both ways round blocked: ways_blocked names the blockers E1.3, E1.4", wb == ["E1.3", "E1.4"], wb)
check("A2 parity: FR1.order holds with 'both ways round E1.2 blocked' on the same scene",
      o and o[0] == "halt" and "both ways round E1.2 blocked" in stat, (o, stat))
st0 = fscene(us, extra=False)
check("A3 without the tick's fr1_blocks (LR1 runs before tac.step): the kind comes from the database",
      FR.ways_blocked(DB, st0["by_id"]["A1.5"], st0["by_id"]["E1.2"], st0, "flank") == ["E1.3", "E1.4"])
us1 = base(e4=(400, 300))
st1 = fscene(us1)
o1, stat1 = fr1_order(us1)
check("A4 one way open (E1.4 far away): no block, FR1 goes round (no hold)",
      FR.ways_blocked(DB, st1["by_id"]["A1.5"], st1["by_id"]["E1.2"], st1, "rear") is None
      and not (o1 and o1[0] == "halt"), (o1, stat1))
check("A5 no block target (E1.3 plain foot) and no attack_from: no verdict",
      FR.ways_blocked(DB, st["by_id"]["A1.5"], st["by_id"]["E1.3"], st, "rear") is None
      and FR.ways_blocked(DB, st["by_id"]["A1.5"], st["by_id"]["E1.2"], st, None) is None)
FR.FR1_ON = False
off = FR.ways_blocked(DB, st["by_id"]["A1.5"], st["by_id"]["E1.2"], st, "rear")
FR.FR1_ON = True
check("A6 FR1 off: no verdict (old LR1 behaviour)", off is None, off)
usc = base(mover=("A1.5", "cav", 0, -32))
stc = fscene(usc)
check("A7 already behind the block in contact: no way check (as FR1.order)",
      FR.ways_blocked(DB, stc["by_id"]["A1.5"], stc["by_id"]["E1.2"], stc, "rear") is None)
FF.FR2_ON = fr2

# --- B. LV2 live scene (20261124_190959 plan 3): A1.2 fights the pikes E1.2 and E1.3; E1.1, E1.3, E1.4 close E1.2
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("AOR_10_Greek_Colonist_Levies", "inf"),
         "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged")}
POS0 = {"A1.1": (7, -260), "A1.2": (-7, -192), "A1.3": (14, -215), "A1.4": (29, -194), "A1.5": (-31, -193),
        "E1.1": (69, 239), "E1.2": (31, 215), "E1.3": (-11, 236), "E1.4": (30, 238)}
MEN0 = {"A1.1": 75, "A1.2": 150, "A1.3": 150, "A1.4": 150, "A1.5": 75, "E1.1": 75, "E1.2": 192, "E1.3": 225, "E1.4": 132}
AMMO0 = {"A1.3": 150.0, "A1.4": 150.0, "A1.5": 375.0, "E1.2": 0.0, "E1.4": 792.0}
POS3 = {"A1.1": (1, -104), "A1.2": (-14, -25), "A1.3": (16, -55), "A1.4": (-26, -80), "A1.5": (-94, -111),
        "E1.1": (-76, 5), "E1.2": (-2, -8), "E1.3": (-26, -8), "E1.4": (-4, 22)}
MEN3 = dict(MEN0, **{"A1.5": 68, "E1.4": 109})
AMMO3 = {"A1.3": 0.0, "A1.4": 150.0, "A1.5": 81.0, "E1.2": 0.0, "E1.4": 27.0}
FIELD = {"kind": "field", "ai": "attacker", "battle_type": "land_normal",
         "text": "BATTLE TYPE FIELD BATTLE: you attack, the player defends."}


def scene(tick, pos=POS0, men=MEN0, ammo=AMMO0):
    us = []
    for uid, (typ, kind) in TYPES.items():
        us.append({"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(pos[uid][0]),
                   "z": float(pos[uid][1]), "bearing": 184.0 if uid[0] == "E" else 0.0, "men": men[uid],
                   "routing": False, "moving": False, "visible": True, "ammo": ammo.get(uid),
                   "general": uid.endswith(".1"), "width": 30.0, "hidden": False, "under_fire": False, "range": None,
                   "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None})
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


gdir = tempfile.mkdtemp(prefix="twai_lr1b_")


def commander(name):
    lg = []
    path = os.path.join(gdir, name + ".txt")
    c = G2.Commander(G2.NoBackend(), DB, gdir, lg.append, G2.NullDiag(), None, path)
    c.level = "easy"
    c.setup_done = True
    c.tac.battle = dict(FIELD)
    c.tac.gabil.avail = {}
    c.tac.gabil.known = True
    return c, lg, path


def run(c):
    for k in (1, 2, 3):
        c.tick(scene(k))
    c.tac.ask("Battle state critical: balance 63:37 (test)")
    c.tick(scene(229, POS3, MEN3, AMMO3))


cm, lg, path = commander("plans")
run(cm)
dirs = {u: (d.get("target"), d.get("attack_from")) for u, (d, _u, _t) in cm.tac.directives.items()}
line = [x for x in lg if x.startswith("LR1b: ")]
check("B1 live tick 229: A1.3 gets no flank attack on the blocked pikes E1.2, it takes E1.3 (the next reachable)",
      dirs.get("A1.3") == ("E1.3", "flank") and dirs.get("A1.5") == ("E1.1", None), dirs)
check("B2 log: 'LR1b: no flank charge for A1.3 on E1.2 (both ways round blocked by E1.1, E1.3, E1.4), now ...'",
      line == ["LR1b: no flank charge for A1.3 on E1.2 (both ways round blocked by E1.1, E1.3, E1.4), now A1.3 attack "
               "E1.3 from the flank for 90 s"], line)
rv = [x for x in lg if x.startswith("LR1: local review (")]
check("B3 the intent text never names the refused attack (the rules decided on the reachable option)",
      rv and "A1.3 hits E1.2" not in rv[0], rv)
with open(path, encoding="utf-8") as f:
    recs = [json.loads(x) for x in f if x.strip()]
r2 = recs[-1] if recs else {}
check("B4 plans log: the situation carries lr1b_no_way [A1.3, E1.2, ...], the answer no LR1b marker",
      ["A1.3", "E1.2", ["E1.1", "E1.3", "E1.4"]] in (r2.get("situation") or {}).get("lr1b_no_way", [])
      and "_lr1b" not in json.dumps(r2.get("answer")), r2.get("situation", {}).get("lr1b_no_way"))
check("B5 the applied directives carry the LR1b end marker",
      all(d.get("_lr1b") for d, _u, _t in cm.tac.directives.values()) and len(cm.tac.directives) == 3)
check("B6 no LR1 or LR1b error", not any(x.startswith(("LR1 error", "LR1b error")) for x in lg),
      [x for x in lg if "error" in x])
sit = LR.situation(cm.tac, scene(229, POS3, MEN3, AMMO3))
for x in sit["own"]:
    x.pop("directive", None)   # as at the review before the directives were applied
plain = LR.review(dict(sit, lr1b_no_way=[]), ["Battle state critical: balance 63:37 (test)"])
check("B7 pure review without the way list gives the old answer (A1.3 on E1.2 from the flank)",
      any(d["unit"] == "A1.3" and d.get("target") == "E1.2" and d.get("attack_from") == "flank"
          for d in plain["directives"]), plain["directives"])
LR.LR1B_ON = False
sit_off = LR.situation(cm.tac, scene(229, POS3, MEN3, AMMO3))
LR.LR1B_ON = True
check("B8 switch off: no way list in the situation", sit_off.get("lr1b_no_way") == [], sit_off.get("lr1b_no_way"))

# --- C. a directive ends at its time
d5, until5, t05 = cm.tac.directives["A1.5"]
s = LR._state(cm)
n0 = len(lg)
LR._lr1b_end(cm, dict(scene(int(until5), POS3, MEN3, AMMO3)), s)
check("C1 at its until tick the directive still runs", "A1.5" in cm.tac.directives and until5 - t05 == 60,
      (until5, t05))
LR.LR1B_ON = False
LR._lr1b_end(cm, dict(scene(int(until5) + 1, POS3, MEN3, AMMO3)), s)
LR.LR1B_ON = True
check("C2 switch off: no end by LR1b (tactics' own extension applies)", "A1.5" in cm.tac.directives)
claude = {"unit": "A1.4", "action": "attack", "target": "E1.3", "seconds": 60}
cm.tac.directives["A1.4"] = (claude, until5, t05)
LR._lr1b_end(cm, dict(scene(int(until5) + 1, POS3, MEN3, AMMO3)), s)
new = lg[n0:]
check("C3 one tick later LR1's directive ends with 'LR1b: A1.5 directive attack E1.1 ends at its time (60 s)'",
      "A1.5" not in cm.tac.directives and "LR1b: A1.5 directive attack E1.1 ends at its time (60 s), back to the "
      "engine" in new, new)
check("C4 a directive without the LR1b marker (Claude's) is not touched", cm.tac.directives.get("A1.4", (None,))[0] is claude)
d3, until3, t03 = cm.tac.directives["A1.3"]
LR._lr1b_end(cm, dict(scene(int(until3) - 5, POS3, MEN3, AMMO3)), s)
ren = dict(d3)
cm.tac.directives["A1.3"] = (ren, until3 + 40, t03)   # LR1 renews the same attack (set_directives keeps t0)
LR._lr1b_end(cm, dict(scene(int(until3) + 1, POS3, MEN3, AMMO3)), s)
check("C5 a renewed LR1 directive runs to its new end (snapshot taken again)", "A1.3" in cm.tac.directives)
LR._lr1b_end(cm, dict(scene(int(until3) + 41, POS3, MEN3, AMMO3)), s)
check("C6 ... and ends after it", "A1.3" not in cm.tac.directives)

# --- D. Tactician.step guard: the commander's full tick (LR1 step, then tac.step) runs on
c2, lg2, _p2 = commander("plans2")
run(c2)
u2 = c2.tac.directives["A1.5"][1]
err = None
try:
    for k in range(230, int(u2) + 4):
        c2.tick(scene(k, POS3, MEN3, AMMO3))
except Exception as ex:  # noqa
    err = "%s: %s" % (type(ex).__name__, ex)
check("D1 full ticks to the end of the 60 s directive: no exception, no LR1 / LR1b error", err is None and not any(
    x.startswith(("LR1 error", "LR1b error")) for x in lg2), err or [x for x in lg2 if "error" in x][:3])
d_a5 = c2.tac.directives.get("A1.5")
check("D2 after full ticks the 60 s LR1 directive is gone or a new review's (never older than its time)",
      d_a5 is None or (int(u2) + 3) - d_a5[2] <= 60, d_a5 and (d_a5[1], d_a5[2]))
check("D3 the end line or a new review shows in the log", any(x.startswith("LR1b: A1.5 directive") for x in lg2)
      or sum(1 for x in lg2 if x.startswith("LR1: local review (")) > 1, [x for x in lg2 if x.startswith("LR1")][-5:])

print("LR1b: %d checks, %d fails" % (num[0], len(fails)))
raise SystemExit(len(fails))
