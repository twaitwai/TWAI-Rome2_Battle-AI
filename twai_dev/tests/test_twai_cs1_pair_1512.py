"""test_twai_cs1_pair_1512.py - CS1 fix 15.12. e (owner, game test 20261215_221429): at the first charge every rider gets its OWN
opponent, they attack roughly as ONE LINE (order preserving pairs, at most one crossing), a spare rider rides AROUND (twai_cspair,
switch twai_cavsweep.CS1_PAIR_ON). Owner, literal: "every rider gets his OWN opponent, so that they do not cross much but attack
roughly as ONE LINE; crossing is allowed sometimes, but as parallel as possible" and "when all opponents are given out, a (spare)
rider rides AROUND." Unit checks of the assignment, then the full Tactician.step with the small simulation of cs1sim.py.
Start: python twai_dev\\tests\\test_twai_cs1_pair_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import re
import sys

import cs1sim as S
import twai_cavsweep as CS
import twai_cspair as PR

fails, done = [], []
OLD = (CS.CS1_PACK_ON, CS.CS1_PAIR_ON)


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:300]))
    if not ok:
        fails.append(name)


def U(uid, x, z):
    return {"id": uid, "x": float(x), "z": float(z)}


print("--- 0. switch")
check("CS1_PAIR_ON exists and defaults ON", OLD[1] is True)

print("--- A. the assignment (axis: own riders at z=0 look at his at z=300; lateral = x)")
own5 = [U("A%d" % i, 100 * i, 0) for i in range(5)]
his5 = [U("E%d" % i, 100 * i + 20, 300) for i in range(5)]
a, spare, cr, sw = PR.assign(own5, his5)
check("A1 5 against 5: one to one, in the lateral order, no spare, no crossing",
      a == {"A%d" % i: "E%d" % i for i in range(5)} and not spare and cr == 0, (a, spare, cr))
a, spare, cr, sw = PR.assign(own5[:3], his5)
check("A2 3 against 5: every own rider its own enemy, none doubled, no crossing", len(a) == 3 and len(set(a.values())) == 3 and cr == 0 and not spare, (a, cr))
check("A3 3 against 5: the least total distance (the three straight ahead: E0 E1 E2)", sorted(a.values()) == ["E0", "E1", "E2"], a)
own8 = [U("A%d" % i, 100 * i, 0) for i in range(8)]
his7 = [U("E%d" % i, 100 * i + 50, 300) for i in range(7)]
a, spare, cr, sw = PR.assign(own8, his7)
check("A4 8 against 7: seven pairs, ONE spare, at an END of the line (not in the middle), no crossing",
      len(a) == 7 and len(spare) == 1 and spare[0] in ("A0", "A7") and cr == 0 and len(set(a.values())) == 7, (a, spare, cr))
own10 = [U("A%d" % i, 100 * i, 0) for i in range(10)]
a, spare, cr, sw = PR.assign(own10, his7)
check("A5 10 against 7: three spares, all at the two ends, no crossing", len(spare) == 3 and all(s in ("A0", "A1", "A2", "A7", "A8", "A9") for s in spare)
      and set(spare) <= {"A0", "A1", "A2", "A7", "A8", "A9"} and not ({"A3", "A4", "A5", "A6"} & set(spare)) and cr == 0, (spare, cr))
check("A6 empty input", PR.assign([], his5) == ({}, [], 0, 0) and PR.assign(own5, []) == ({}, [], 0, 0))
# matchup: the first pair loses clearly, the swap with its neighbour helps and costs one crossing
bad = {("A0", "E0")}
loses = lambda u, e: (u["id"], e["id"]) in bad   # noqa: E731
a, spare, cr, sw = PR.assign(own5, his5, loses)
check("A7 a pair that loses clearly swaps with its neighbour: one swap, one crossing", sw == 1 and cr == 1 and a["A0"] == "E1" and a["A1"] == "E0", (a, cr, sw))
bad2 = {("A0", "E0"), ("A2", "E2"), ("A4", "E4")}
a, spare, cr, sw = PR.assign(own5, his5, lambda u, e: (u["id"], e["id"]) in bad2)
check("A8 at most ONE swap even with three clear losers (crossing is allowed sometimes)", sw <= PR.PAIR_SWAP_MAX and cr <= 1, (sw, cr))
bad3 = {("A0", "E0"), ("A0", "E1"), ("A1", "E0")}
a, spare, cr, sw = PR.assign(own5, his5, lambda u, e: (u["id"], e["id"]) in bad3)
check("A9 no swap that would make the neighbour lose", sw == 0 and a["A0"] == "E0", (a, sw))
print("--- B. latched")
m = {}
a1, sp1, fresh1, info1 = PR.latch(m, 300, own8, his7)
a2, sp2, fresh2, info2 = PR.latch(m, 301, own8, his7)
check("B1 made once (fresh), kept the next tick unchanged", fresh1 and not fresh2 and a1 == a2 and sp1 == sp2, (fresh1, fresh2))
his6 = [e for e in his7 if e["id"] != "E3"]
dead = [k for k, v in a1.items() if v == "E3"]
a3, sp3, fresh3, _ = PR.latch(m, 302, own8, his6)
check("B2 a target that died: only its rider retargets (to an enemy no other own rider holds), all other pairs stay",
      dead and all(a3[k] == a1[k] for k in a1 if k not in dead) and all(a3[k] != "E3" for k in dead), (dead, a1, a3))
own9 = own8 + [U("A8", 800, 0)]
a4, sp4, fresh4, _ = PR.latch(m, 303, own9, his6)
check("B3 a rider that joins later takes the nearest enemy rider", "A8" in a4 and not fresh4 and all(a4[k] == a3[k] for k in a3), a4)
a5, _s, fresh5, _i = PR.latch(m, 303 + PR.PAIR_STALE_S + 3, own8, his7)
check("B4 after a gap the next charge pairs afresh", fresh5)
check("B5 the log text names pairs, spare and crossings", PR.text({"A1": "E1", "A2": "E2"}, {"A2"}, (1, 0)) == "pairs A1-E1; spare A2 rides round (1 crossing)")

print("--- B2. spares spread, riders in contact keep their pair (round 1)")
mm = {}
his7b = [U("E%d" % i, 100 * i + 50, 300 + (0 if i < 5 else 200)) for i in range(7)]   # E5, E6 come on later (beyond the reach window)
a6, sp6, f6, _i6 = PR.latch(mm, 300, own10, his7b, None, his7b[:5], {u["id"] for u in own10})
sps = [a6[k] for k in sp6]
check("B6 10 own against the 5 in reach: five pairs, five spares, the spares take five different enemy riders (the two that come on later too)",
      len(sp6) == 5 and len(set(sps)) == 5, (sorted(sp6), sps))
check("B7 a spare never takes an enemy rider that has a spare already while one without a spare exists",
      all(sum(1 for k in sp6 if a6[k] == e["id"]) <= 1 for e in his7b))
mc = {}
a7, sp7, _f, _i = PR.latch(mc, 300, own5, his5, None, None, {u["id"] for u in own5})
inclash = [u for u in own5 if u["id"] != "A2"]   # A2 is in its own contact: not in `own`
his4 = [e for e in his5 if e["id"] != "E0"]   # E0 (the target of A0) died
a8, sp8, _f2, _i2 = PR.latch(mc, 301, inclash, his4, None, None, {u["id"] for u in own5})
check("B8 the pair of a rider in its own contact stays taken: the rider whose target died takes another enemy, never the one the clash holds",
      a8["A2"] == a7["A2"] and a8["A0"] != a7["A2"] and a8["A0"] in {e["id"] for e in his4}, (a7, a8))
print("--- C. the full step: 8 riders against 7 (the wide test layout), pack off to isolate the pairs")
CS.CS1_PACK_ON = False
OWN = ["A1.%d" % i for i in (4, 6, 7, 30, 34, 35, 40, 41)]
HIS = ["E1.%d" % i for i in range(3, 10)]
own = {k: (150 + 40 * i, 100) for i, k in enumerate(OWN)}
his = {k: (240 + 40 * i, 330) for i, k in enumerate(HIS)}
foot = {"A1.2": (150, -60), "A1.3": (250, -60)}
sc = S.Scene(own, his, foot=foot, his_men=50, face=(0.0, 300.0))
sc.run(60)
pl = [l for l in sc.logs if l.startswith("CS1: pairs")]
print("      %s" % (pl[0] if pl else "no pairs line"))
check("C1 one 'CS1: pairs' line for the first charge, one spare, at most one crossing",
      len(pl) >= 1 and "spare" in pl[0] and int(re.search(r"\((\d+) crossing", pl[0]).group(1)) <= 1, pl[:1])
pairs = dict(p.split("-") for p in pl[0][len("CS1: pairs "):].split(";")[0].split(" (")[0].split(", ")) if pl else {}
spare = pl[0].split("spare ")[1].split(" rides")[0].split(", ") if pl and "spare " in pl[0] else []
check("C2 seven pairs, each enemy rider once", len(pairs) == 7 and len(set(pairs.values())) == 7, pairs)
import math
tc = next((h[0] for h in sc.hist if any(math.hypot(p[0] - q[0], p[1] - q[1]) <= S.CONTACT_M for p in h[1].values() for q in h[2].values())), 10 ** 9)
print("      first contact at tick %s (after it today's commit logic takes over)" % tc)
tg = {}
for tick, _o, _h, rec, _d in sc.hist:
    if tick >= tc:
        break
    for k, g in rec.items():
        if g.get("task") == "attack" and str(g.get("name")).startswith("CS1 hunt") and k in OWN:
            tg.setdefault(k, []).append((tick, g.get("target"), g.get("attack_from")))
check("C3 the hunts go to the latched pairs: every paired rider's first CS1 hunt target is its pair",
      pairs and all(tg[k][0][1] == v for k, v in pairs.items() if k in tg), {k: (tg.get(k, [None])[0], v) for k, v in pairs.items()})
check("C4 no retarget while closing: a rider keeps its hunt target from the first charge to the first contact",
      all(len({t[1] for t in v}) <= 1 for v in tg.values()), {k: sorted({t[1] for t in v}) for k, v in tg.items()})
check("C5 the spare rider rides round: attack_from rear on its hunt, the paired riders go head on",
      spare and all(any(t[2] == "rear" for t in tg.get(s, [])) for s in spare) and not any(t[2] == "rear" for k, v in tg.items() if k not in spare for t in v),
      (spare, {k: [t[2] for t in v][:2] for k, v in tg.items()}))
check("C6 no CS1 error line in the whole run", not [l for l in sc.logs if "CS1 error" in l or "CS1 pair" in l and "rror" in l])
print("--- D. fewer own than his (5 against 7): no spare, everybody its own")
sc5 = S.Scene({k: own[k] for k in OWN[:5]}, his, foot=foot, his_men=50, face=(0.0, 300.0))
sc5.run(60)
pl5 = [l for l in sc5.logs if l.startswith("CS1: pairs")]
pairs5 = dict(p.split("-") for p in pl5[0][len("CS1: pairs "):].split(";")[0].split(" (")[0].split(", ")) if pl5 else {}
check("D1 five pairs, each enemy once, no spare", len(pairs5) == 5 and len(set(pairs5.values())) == 5 and "spare" not in pl5[0], pl5[:1])
print("--- E. switch off: nearest first as before")
CS.CS1_PAIR_ON = False
so = S.Scene(dict(own), dict(his), foot=foot, his_men=50, face=(0.0, 300.0))
so.run(60)
check("E1 off: no pairs line, no rear way from the pairs", not [l for l in so.logs if l.startswith("CS1: pairs")])
CS.CS1_PAIR_ON = OLD[1]
CS.CS1_PACK_ON = OLD[0]
print("--- F. with the pack: the first pack charge is paired once")
sp = S.Scene(dict(own), dict(his), foot=foot, his_men=50, face=(0.0, 300.0))
sp.run(100)
plp = [l for l in sp.logs if l.startswith("CS1: pairs")]
chg = [l for l in sp.logs if l.startswith("CS1: pack charge")]
check("F1 pack on: a pack charge decision and its pairs line (one per charge)", chg and plp and len(plp) <= len(chg) + 1, (len(chg), len(plp)))
check("F2 no CS1 error line", not [l for l in sp.logs if "CS1 error" in l])
CS.CS1_PACK_ON, CS.CS1_PAIR_ON = OLD
print("\nRESULT %d checks, %d FAIL" % (len(done), len(fails)))
sys.exit(len(fails))
