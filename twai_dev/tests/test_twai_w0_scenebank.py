"""test_twai_w0_scenebank.py - W0.3: the metric functions of twai_dev/tools/twai_scenebank.py on hand-made records
(no sim run, no Commander). Start: python twai_dev\\tests\\test_twai_w0_scenebank.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)

import twai_scenebank as SB

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def make(n, pos=None, men=None, orders=None, grp=None, own=None, phase="engage", fired=None, ufire=None,
         rout=None, hopeless=None, t0=1):
    """n records; every argument is a function of the record index i (or None for empty)."""
    f = lambda fn, empty: [fn(i) if fn else empty for i in range(n)]   # noqa: E731
    return {"t": [t0 + i for i in range(n)], "pos": f(pos, {}), "men": f(men, {}), "rout": f(rout, []),
            "ord": f(orders, {}), "grp": f(grp, {}), "own": f(own, {}),
            "phase": [phase if isinstance(phase, str) else phase(i) for i in range(n)],
            "fired": f(fired, []), "ufire": f(ufire, []), "hopeless": f(hopeless, False)}


META = {"ai": ["A1", "A2", "A3", "A4"], "en": ["E1", "E2"],
        "cls": {"A1": "general", "A2": "main", "A3": "rider", "A4": "ranged", "E1": "main", "E2": "ranged"},
        "start": {"A1": 100, "A2": 200, "A3": 100, "A4": 150, "E1": 200, "E2": 150},
        "rng": {"A1": 0, "A2": 0, "A3": 0, "A4": 150, "E1": 0, "E2": 150}, "ammo": {"E2": 10, "A4": 10},
        "owner_cls": {"Withdraw": "exit"}}

# contact: A2 walks from x=-100 to the enemy E1 at x=0 (1 m per record, a record = 1 s); within 20 m at x=-20
walk = make(100, pos=lambda i: {"A2": [-100 + i, 0], "E1": [0, 0], "E2": [0, 300]},
            men=lambda i: {"A1": 100, "A2": 200, "A3": 100, "A4": 150, "E1": 200, "E2": 150})
c, na = SB.contact_s(walk, META)
far = make(10, pos=lambda i: {"A2": [-500, 0], "E1": [0, 0]})
c2, na2 = SB.contact_s(far, META)
check("contact_s: first record within 20 m (second 81); no contact is n/a with a reason",
      c == 81 and na is None and c2 is None and "no contact" in na2, (c, na, c2, na2))

# withdrawals and hopeless relative to contact + 120 s
applied = [[50, "A2", "withdraw"], [300, "A3", "rout"], [90, "E1", "withdraw"], [60, "A4", "attack"]]
w, _ = SB.wd_early(walk, META, applied)
long = make(400, pos=lambda i: {"A2": [-100 + min(i, 100), 0], "E1": [0, 0]})
w2, _ = SB.wd_early(long, META, applied)
check("wd_early: own withdraw/rout orders up to the horizon only (contact 81 + 120 = 201: the order at 300 is outside)",
      w == 1 and w2 == 1, (w, w2))
h = make(400, pos=lambda i: {"A2": [-100 + min(i, 100), 0], "E1": [0, 0]}, hopeless=lambda i: i >= 150)
h2 = make(400, pos=lambda i: {"A2": [-100 + min(i, 100), 0], "E1": [0, 0]}, hopeless=lambda i: i >= 300)
check("hopeless_early: set at 150 is inside contact + 120, set at 300 is outside",
      SB.hopeless_early(h, META)[0] == 1 and SB.hopeless_early(h2, META)[0] == 0)

# T6: the AI stands under fire, loses men, then A2 reaches E1 (melee within 12 m) at record 60
def men_t6(i):
    return {"A1": 100, "A2": 200 - min(i, 40), "A3": 100, "A4": 150, "E1": 200, "E2": 150}


t6 = make(100, pos=lambda i: {"A2": [-12 + max(0, 60 - i) * 0 + (0 if i >= 60 else -50), 0], "E1": [0, 0],
                              "E2": [0, 120]}, men=men_t6, ufire=lambda i: ["A2"] if i < 60 else [])
r = SB.react_idx(t6, META)
lost, _ = SB.t6_loss_men(t6, META)
sec, _ = SB.t6_react_s(t6, META)
check("react_idx / t6_loss_men / t6_react_s: melee arrives at record 60, 40 men lost, 61 s", (r, lost, sec) == (60, 40, 61),
      (r, lost, sec))

# evade: A2 under fire from the enemy shooter E2 gets a move order that ends 60 m farther away
ev = make(30, pos=lambda i: {"A2": [0, 0], "E1": [0, 500], "E2": [0, 100]},
          men=lambda i: {"A1": 100, "A2": 200, "A3": 100, "A4": 150, "E1": 200, "E2": 150},
          orders=lambda i: {"A2": ["move", 0, -60, None]} if i >= 3 else {"A2": ["halt", None, None]},
          ufire=lambda i: ["A2"] if i >= 2 else [])
r = SB.react_idx(ev, META)
check("react_idx: an evade needs sustained fire (3 of 6 records) and a NEW order back (given at record 3)", r == 4, r)
old_order = make(30, pos=lambda i: {"A2": [0, 0], "E1": [0, 500], "E2": [0, 100]},
                 orders=lambda i: {"A2": ["move", 0, -60, None]}, ufire=lambda i: ["A2"])
check("react_idx: a move back that was already the start order (formation) is no evade",
      SB.react_idx(old_order, META) is None)
nofire = make(30, pos=lambda i: {"A2": [0, 0], "E1": [0, 500], "E2": [0, 100]},
              orders=lambda i: {"A2": ["move", 0, -60, None]})
check("react_idx: a move back without fire is no evade", SB.react_idx(nofire, META) is None)

# main-line melee share
ml = make(20, pos=lambda i: {"A2": [0, 0], "E1": [5, 0], "E2": [0, 300]})
share, _ = SB.mainline_melee(ml, META)
ms = make(20, pos=lambda i: {"A2": [0, 0], "E2": [5, 0], "E1": [0, 300]})
check("mainline_melee: 20 s next to a foot enemy = share 1.0, next to a missile enemy = 0.0",
      share == 1.0 and SB.mainline_melee(ms, META)[0] == 0.0, share)

# general: strike, evade, lost
gen = make(40, pos=lambda i: {"A1": [0, 0], "E1": [20, 0], "E2": [0, 100]}, phase=lambda i: "form" if i < 10 else "engage",
           orders=lambda i: {"A1": ["attack", "E1", None]} if i < 20 else {"A1": ["move", 0, -80, None]},
           ufire=lambda i: ["A1"] if i >= 20 else [])
check("gen_melee_s: engage seconds with an attack order on an enemy within 40 m", SB.gen_melee_s(gen, META)[0] == 10,
      SB.gen_melee_s(gen, META))
check("gen_evade_s: engage seconds under fire with a move 80 m away from the shooter", SB.gen_evade_s(gen, META)[0] == 20,
      SB.gen_evade_s(gen, META))
nogen = {"ai": ["A2"], "en": [], "cls": {"A2": "main"}, "start": {"A2": 1}, "rng": {}, "ammo": {}}
check("general metrics: n/a without a general", SB.gen_melee_s(gen, nogen)[0] is None and SB.gen_lost(gen, nogen)[0] is None)
dead = make(5, pos=lambda i: {"A1": [0, 0]} if i < 3 else {}, men=lambda i: {"A1": 100 if i < 3 else 0})
fled = make(5, pos=lambda i: {"A1": [0, 0]}, men=lambda i: {"A1": 60}, rout=lambda i: ["A1"])
check("gen_lost: a general with 0 men, or a routing one, at the end",
      SB.gen_lost(dead, META)[0] == 1 and SB.gen_lost(fled, META)[0] == 1)

# riders: idle (no task) and combat
rid = make(30, pos=lambda i: {"A3": [0, 0], "E1": [0, 300]}, orders=lambda i: {"A3": ["halt", None, None]} if i < 20 else {
    "A3": ["attack", "E1", None]})
chase = make(10, pos=lambda i: {"A3": [0, 0], "E1": [0, 300]}, orders=lambda i: {"A3": ["move", 0, 50, None]})
check("rider_idle_s: halt orders count, an attack order or a move not arrived does not",
      SB.rider_idle_s(rid, META)[0] == 20 and SB.rider_idle_s(chase, META)[0] == 0, SB.rider_idle_s(rid, META))
rc = make(30, pos=lambda i: {"A3": [0, 0], "E1": [8 if i < 10 else 300, 0]}, fired=lambda i: ["A3"] if 10 <= i < 15 else [])
check("rider_combat_s: seconds in melee reach plus seconds firing", SB.rider_combat_s(rc, META)[0] == 15,
      SB.rider_combat_s(rc, META))

# halt seconds before contact (village): A2 stands for 30 s, then walks
hv = make(80, pos=lambda i: {"A2": [-200 + max(0, i - 30) * 2.0, 0], "E1": [0, 0]})
hs, _ = SB.halt_s(hv, {**META, "ai": ["A2"]})
check("halt_s: seconds standing before the first contact, mean over the AI units", hs == 30.0, hs)
hw = make(80, pos=lambda i: {"A2": [-200 + i * 2.0, 0], "E1": [0, 0]})
check("halt_s: a unit that never stands before contact has 0 halt seconds", SB.halt_s(hw, {**META, "ai": ["A2"]})[0] == 0.0,
      SB.halt_s(hw, {**META, "ai": ["A2"]}))

# losses
lm = make(3, men=lambda i: {"A1": 100, "A2": 100, "A3": 100, "A4": 150, "E1": 150, "E2": 100})
check("loss_own_men / loss_en_men / loss_ratio", (SB.loss_own_men(lm, META)[0], SB.loss_en_men(lm, META)[0]) == (100, 100)
      and SB.loss_ratio(lm, META)[0] == 1.0, (SB.loss_own_men(lm, META), SB.loss_en_men(lm, META)))
lz = make(3, men=lambda i: {"A1": 100, "A2": 200, "A3": 100, "A4": 150, "E1": 200, "E2": 150})
check("loss_ratio: n/a without enemy losses", SB.loss_ratio(lz, META)[0] is None)

# ARB0 owners: A2 changes owner every 2 s between three owners; A3 sits on one; exit owners are skipped
owners = ["P", "Q", "R"]
ow = make(30, own=lambda i: {"A2": owners[(i // 2) % 3], "A3": "P"})
bad, total = SB.owner_unit_seconds(ow, META)
check("owner_unit_seconds: the unit with 3 owners in 10 s is counted, the steady one is not", bad == 26 and total == 60,
      (bad, total))
two = make(30, own=lambda i: {"A2": ["P", "Q"][(i // 2) % 2]})
check("owner_unit_seconds: a unit with only 2 owners is not counted", SB.owner_unit_seconds(two, META) == (0, 30),
      SB.owner_unit_seconds(two, META))
ex = make(30, own=lambda i: {"A2": "Withdraw"})
check("owner metrics: owners of class exit are skipped, n/a without ARB0 data",
      SB.owner_unit_seconds(ex, META) == (0, 0) and SB.owner3_s(make(5), META)[0] is None)

# others, errors, UNK1, ARB0c, PS1
oth = make(10, pos=lambda i: {"A2": [0, 0]}, grp=lambda i: {"A2": "others"}, phase=lambda i: "engage" if i >= 4 else "form")
check("others_s: unit-seconds in the group others during engage only", SB.others_s(oth, META)[0] == 6)
logs = [[1, "ARB0 error: boom"], [2, "ARB0c error: x"], [3, "VIL4d: mode hold"], [4, "Plan error in a sentence"],
        [5, "the ARB0 error mid line"], [6, "UNK1: side A: 4 of 9 units without unit data"],
        [7, "ARB0c summary t=600: 590 field ticks, ms p95/max total 31/80, tac 20/60"], [8, "PS1: power ratio 0.76 (x)"]]
check("err_lines: '<ID> error' at the line start only", SB.err_lines(logs)[0] == 3, SB.err_lines(logs))
check("unk1_line yes/no, arb0c_p95_ms parsed (n/a without the line), ps1_ratio parsed",
      SB.unk1_line(logs)[0] == "yes" and SB.unk1_line([[1, "x"]])[0] == "no" and SB.arb0c_p95_ms(logs)[0] == 31.0
      and SB.arb0c_p95_ms([[1, "x"]])[0] is None and SB.ps1_ratio(logs)[0] == 0.76)

# the whole measure() on one raw record, and the catalogue
raw = {"rec": walk, "meta": META, "logs": logs, "applied": [], "tick_exc": ["t=3 ValueError: x"]}
m = SB.measure(raw)
check("measure(): one entry per catalogue metric, tick_exc counted",
      set(m) == set(SB.METRIC_KEYS) and m["tick_exc"][0] == 1 and m["contact_s"][0] == 81, sorted(set(SB.METRIC_KEYS) ^ set(m)))
check("scene list: 7 scenes, all with a text", len(SB.SCENE_NAMES) == 7 and all(s in SB.SCENE_TEXT for s in SB.SCENE_NAMES))
roots = SB.parse_roots(["a=C:/x/one,C:/x/twai_v016", "b=/y/two"])
check("parse_roots: label=path and the twai_v016 folder name label", [r[0] for r in roots] == ["a", "v016", "b"], roots)

if fails:
    print("RESULT w0_scenebank: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT w0_scenebank: OK (0 errors)")
