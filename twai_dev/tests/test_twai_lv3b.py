"""test_twai_lv3b.py - LV3b: the local planner (LV1 twai_localplan.decide, LV2 twai_localreview.review) against
Claude's field plans of the LV3a corpus (twai_dev/tools/lv3_compare.py, report twai_dev/docs/LV3_report.md).

The compare tool runs over the whole corpus without a crash; the gold start plan and the gold reviews of session
20261124_190959 agree in the key categories; the local planner has no hard mistake (spear or pike front attack,
missile unit in melee, block on pikes it loses to) over the corpus; the report is written; targeted checks of the
LV3b fixes (LV1 escort swap of spears.13, LV2 no block member as helper of spears.15, the MATCHUP parser, the
adapter's general by role); LV4 owner answers of 24.11. (helpers by free angles common.11, plain spears on a bound
rider spears.16, plain spear fronts open to foot spears.17, his general first in focus field.11). Start: python twai_dev\\tests\\test_twai_lv3b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os
import tempfile

import lv3_adapter as A
import lv3_compare as C
import lv3_situations as S
import twai_localplan as LP
import twai_localreview as LR

fails = []
num = [0]


def check(name, ok, info=""):
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


DB = C.unit_db()
RECS = A.load()
RES = C.run(RECS, DB)
ROWS = RES["rows"]


def row(s, b, p):
    return next(x for x in ROWS if x["session"] == s and x["battle"] == b and x["plan"] == p)


def sit(s, b, p):
    r = next(r for r in RECS if r["session"] == s and r["battle"] == b and r["plan"] == p)
    return A.from_corpus(r, db=DB, records=RECS), r


def att(ans):
    return {(d["unit"], d.get("target"), d.get("attack_from")) for d in ans.get("directives") or []
            if d["action"] == "attack"}


# --- 1. the tool over the whole corpus
check("compare runs over the whole corpus without a crash (204 records, 37 start plans, 167 reviews)",
      RES["n"] == 204 and len(ROWS) == 204 and not RES["errors"]
      and sum(1 for x in ROWS if x["kind"] == "start") == 37, (RES["n"], len(ROWS), RES["errors"][:3]))
gs = [x for x in ROWS if x["gold"] and x["kind"] == "start"]
check("gold start plan: block opposite, hold_off, escort set and unit, rider target, focus after his general, posture "
      "agree; focus first is his general E1.1 (LV4 field.11), Claude's E1.4 second",
      len(gs) == 1 and all(v is True for k, v in gs[0]["cats"].items() if k != "focus_first")
      and gs[0]["local"]["focus"][:2] == ["E1.1", "E1.4"] and gs[0]["det"]["focus_claude"] == "E1.4",
      gs and (gs[0]["cats"], gs[0]["local"]["focus"]))
gr = [x for x in ROWS if x["gold"] and x["kind"] == "review"]
check("gold reviews 2 to 6: same units, targets, action kind and directive presence",
      len(gr) == 5 and all(x["cats"]["units"] and x["cats"]["targets"] and x["cats"]["action"] is not False
                           and x["cats"]["directive_presence"] for x in gr), [(x["plan"], x["cats"]) for x in gr])
check("gold reviews: attack_from never in conflict (only same, or local flank where Claude gave none)",
      all(v in ("same", "local_explicit") for x in gr for v in x["det"]["from_buckets"].values()),
      [x["det"]["from_buckets"] for x in gr])
hard = [(x["session"], x["battle"], x["plan"], m) for x in ROWS for m in x["m_local"] if m[0] in C.HARD]
check("local planner: 0 hard mistakes over the corpus (front, missile in melee, block on pikes)", not hard, hard[:4])
soft = [(x["session"], x["plan"], m) for x in ROWS for m in x["m_local"] if m[0] in ("general", "escort", "chase")]
check("local planner: no far general, no stripped escort, no far chase over the corpus", not soft, soft[:4])
mc = C.mistake_counts(ROWS)
check("the same checks find Claude's mistakes (front, missile, pikes, general, escort hits)",
      all(mc[m][1] > 0 for m in ("front", "missile", "pikes", "general", "escort")), mc)

# --- 2. the mistake predicates on a synthetic situation
s3, r3 = sit("20261124_190959", 1, 3)
n = C.norm({"directives": [{"unit": "A1.3", "action": "attack", "target": "E1.2"}]}, "review")
nf = C.norm({"directives": [{"unit": "A1.3", "action": "attack", "target": "E1.2", "attack_from": "flank"}]}, "review")
nj = C.norm({"directives": [{"unit": "A1.5", "action": "attack", "target": "E1.2"}]}, "review")
check("front: foot on the pike front counts, from the flank not, a javelin rider (shoots) not",
      [m[0] for m in C.mistakes(s3, r3["why"], n, "review")].count("front") == 1
      and "front" not in [m[0] for m in C.mistakes(s3, r3["why"], nf, "review")]
      and "front" not in [m[0] for m in C.mistakes(s3, r3["why"], nj, "review")])
nm = C.norm({"directives": [{"unit": "A1.5", "action": "attack", "target": "E1.3", "attack_from": "rear"}]}, "review")
s3e = copy.deepcopy(s3)
next(u for u in s3e["own"] if u["id"] == "A1.5")["ammo"] = 0.0
check("missile: a javelin rider with ammunition charging from the rear counts, without ammunition not",
      "missile" in [m[0] for m in C.mistakes(s3, r3["why"], nm, "review")]
      and "missile" not in [m[0] for m in C.mistakes(s3e, r3["why"], nm, "review")])
ng = C.norm({"directives": [{"unit": "A1.1", "action": "attack", "target": "E1.3", "attack_from": "rear"}]}, "review")


def gen_at(d):
    sx = copy.deepcopy(s3)
    g = next(u for u in sx["own"] if u["id"] == "A1.1")
    next(e for e in sx["his"] if e["id"] == "E1.3")["pos"] = [g["pos"][0] + d, g["pos"][1]]
    return [m[0] for m in C.mistakes(sx, r3["why"], ng, "review")]


check("general: our general on a target 150 m away counts, 60 m away not",
      "general" in gen_at(150) and "general" not in gen_at(60), (gen_at(150), gen_at(60)))

# --- 3. the report
tmp = os.path.join(tempfile.mkdtemp(), "LV3_report.md")
C.write_report(RES, tmp)
txt = open(tmp, encoding="utf-8").read()
check("report written: agreement tables gold and all, mistakes local and Claude, 10 judged cases, fixes, questions",
      "| Category | Gold | All |" in txt and "| Check | Gold local | Gold Claude | All local | All Claude |" in txt
      and txt.count(" start 1 |") + txt.count(" review ") >= 10 and "## Fixes from this comparison" in txt
      and "## Open questions for the owner" in txt and len(C.JUDGE) == 10, len(C.JUDGE))
check("summary names the agreement per category and the mistake counts",
      "block_opposite gold 1/1" in C.summary(RES) and "front 0/" in C.summary(RES), C.summary(RES))

# --- 4. fix LV1 (spears.13): the plain spear unit of line 1 becomes the escort
p194, _r = sit("20261122_194728", 1, 1)
pl = LP.decide(p194)
ro = {d["unit"]: d["role"] for d in pl["roles"]}
check("LV1 fix: 194728 (Epirus 10 units): A1.8 plain spears to line 2 as escort, swordsmen A1.7 to line 1 (as Claude)",
      pl.get("escort") == "A1.8" and ro.get("A1.8") == "line2" and ro.get("A1.7") == "line1", (pl.get("escort"), ro))
p101, _r = sit("20261121_101943", 1, 1)
check("LV1 fix: 101943: the escort is the plain spear A1.8, not the hoplites A1.6 (Claude's choice there)",
      LP.decide(p101).get("escort") == "A1.8", LP.decide(p101).get("escort"))
pg, _r = sit("20261124_190959", 1, 1)
plg = LP.decide(pg)
check("LV1 fix: gold battle unchanged (plain spears already in line 2): default roles, escort A1.4",
      {d["unit"]: d["role"] for d in plg["roles"]} == pg["default_plan"]["roles"] and plg.get("escort") == "A1.4",
      plg["roles"])
pn = copy.deepcopy(p194)
pn["his"] = [e for e in pn["his"] if e.get("class") not in LP.SHOCK]
pln = LP.decide(pn)
check("LV1 fix: without his shock riders no swap and no escort",
      {d["unit"]: d["role"] for d in pln["roles"]} == pn["default_plan"]["roles"] and not pln.get("escort"),
      (pln.get("escort"), pln["roles"]))

# --- 5. fix LV2 (spears.15): no block member as helper
s200, r200 = sit("20261123_200448", 2, 3)
a200 = LR.review(s200, r200["why"])
check("LV2 fix: 200448 b2 plan 3: the hoplite block A1.2 is not sent onto the pikes E1.2; LV4 (spears.16): the plain "
      "spears A1.4 hit the general E1.1 bound in melee (as Claude)", not [d for d in a200["directives"] if d["unit"] == "A1.2"]
      and LR.plain_spear(next(u for u in s200["own"] if u["id"] == "A1.4"))
      and [d["target"] for d in a200["directives"] if d["unit"] == "A1.4"] == ["E1.1"]
      and [d.get("target") for d in r200["answer"].get("directives") or [] if d.get("unit") == "A1.4"] == ["E1.1"], a200)
s113, r113 = sit("20261119_113034", 2, 4)
a113 = LR.review(s113, r113["why"])
check("LV2 fix: 113034 b2 plan 4: A1.4 flanks the pikes E1.2, the block A1.2 stays in the block",
      ("A1.4", "E1.2", "flank") in att(a113) and not [d for d in a113["directives"] if d["unit"] == "A1.2"], a113)
s3b = copy.deepcopy(s3)
next(u for u in s3b["own"] if u["id"] == "A1.3")["block"] = True
check("LV2 fix: gold plan 3 with A1.3 as a block member: A1.3 gets no helper job",
      not [d for d in LR.review(s3b, r3["why"])["directives"] if d["unit"] == "A1.3"]
      and ("A1.3", "E1.2", "flank") in att(LR.review(s3, r3["why"])), LR.review(s3b, r3["why"]))

# --- 6. data fixes: MATCHUP rows of 10 unit armies, the general by role
mt = S.parse_matchup(["MATCHUP", "   E1.1      E1.2   ", "  A1.1 wins,y    even,n   ",
                      "  A1.10loses,n   never,y   ", "OTHER"], 0)
check("parser fix: a row without a gap after the id (\"A1.10loses,n\") is read",
      mt["table"].get("A1.10") == {"E1.1": {"result": "loses", "catch": "n"}, "E1.2": {"result": "never", "catch": "y"}}
      and len(mt["table"]) == 2, mt)
check("corpus: the 10 unit start plan of 194728 has all 10 MATCHUP rows; adapter: A1.1 (shock_cav, role general) is "
      "our general", len(p194["matchup"]["table"]) == 10
      and next(u for u in p194["own"] if u["id"] == "A1.1")["general"] is True, len(p194["matchup"]["table"]))

# --- 7. LV4 owner answers (24.11.)
def U(i, x, z, cls="melee_inf", arm="melee_foot", mw=()):
    return {"id": i, "class": cls, "arm": arm, "pos": [x, z], "men": 120, "melee_with": list(mw)}


def spread(rv, e):
    """Smallest angle (deg) between two attackers of e: own units in melee and the attackers of the answer."""
    ds = rv.taken(rv.his[e])
    return min([math.degrees(math.acos(max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1]))))
                for i, a in enumerate(ds) for b in ds[i + 1:]] or [180.0])


def gap(rv, e):
    """Smallest angle (deg) between an attacker added by the answer and any other attacker of e."""
    ds, new = rv.taken(rv.his[e]), rv.sides.get(e, [])
    k = len(ds) - len(new)
    return min([math.degrees(math.acos(max(-1.0, min(1.0, ds[i][0] * ds[j][0] + ds[i][1] * ds[j][1]))))
                for i in range(k, len(ds)) for j in range(len(ds)) if j != i] or [180.0])


own2 = [U("A1.1", 0, -150, "general", "cavalry"), U("A1.2", 0, -20, mw=["E1.2", "E1.3"]), U("A1.3", -20, 0, mw=["E1.2"]),
        U("A1.4", -45, 25), U("A1.6", 50, 40), U("A1.7", 10, 70), U("A1.8", -30, 60), U("A1.9", 5, 45)]
own2[0]["general"] = True
sit2 = {"own": own2, "his": [U("E1.2", 0, 0), U("E1.3", 20, -38, mw=["A1.2"])], "opposite": {"A1.2": "E1.2"},
        "matchup": {"table": {}}}
rv2 = LR._Review(sit2, ["Outnumbered: A1.2 fights E1.2, E1.3; free nearby: A1.4, A1.6, A1.7, A1.8, A1.9"])
a2 = rv2.answer()
on12 = sorted((d["unit"], d.get("attack_from")) for d in a2["directives"] if d.get("target") == "E1.2")
check("LV4 free angles (common.11): E1.2 fought by A1.2 (front) and A1.3 (left) gets a third and a fourth unit, one on "
      "the free flank and one in the rear, never two on one side; a further free unit gets no job on it",
      len(on12) == 2 and {f for _u, f in on12} == {"flank", "rear"} and len(rv2.taken(rv2.his["E1.2"])) == 4
      and spread(rv2, "E1.2") >= 60 and spread(rv2, "E1.3") >= 60 and rv2.open_sides(rv2.his["E1.2"]) == []
      and len(a2["directives"]) < 6, (on12, a2["intent"]))
blob = []
for x in ROWS:
    if x["kind"] != "review":
        continue
    sx, rx = sit(x["session"], x["battle"], x["plan"])
    rvx = LR._Review(sx, rx["why"])
    rvx.answer()
    for e in rvx.his:
        added = [d for d in rvx.dirs if d.get("target") == e and d["action"] == "attack"]
        won = [d for d in added if d.get("attack_from") == "rear" and LR.mounted(rvx.own[d["unit"]])]
        if len(rvx.fighting(rvx.his[e])) + len(added) >= 3 and len(won) < 2 and gap(rvx, e) < 60:
            blob.append((x["session"], x["plan"], e, round(gap(rvx, e))))
check("LV4 corpus: where the local review makes three or more attackers on one enemy, the added ones keep 60 deg from "
      "the others (no blob; the won rear charge of two riders, gold plan 6, apart)", not blob, blob[:4])
nfs = C.norm({"directives": [{"unit": "A1.3", "action": "attack", "target": "E1.3"}]}, "review")
nrs = C.norm({"directives": [{"unit": "A1.1", "action": "attack", "target": "E1.3"}]}, "review")
s3h = copy.deepcopy(s3)
next(e for e in s3h["his"] if e["id"] == "E1.3")["class"] = "spear phalanx"


def fronts(sx, nx):
    return [m[0] for m in C.mistakes(sx, r3["why"], nx, "review")].count("front")


check("LV4 front (spears.17, cavalry.20): foot on the plain spears E1.3 (spear_inf) is no mistake, our mounted general "
      "on them is; foot on a hoplite front still counts",
      next(e for e in s3["his"] if e["id"] == "E1.3")["class"] == "spear_inf" and fronts(s3, nfs) == 0
      and fronts(s3, nrs) == 1 and fronts(s3h, nfs) == 1, (fronts(s3, nfs), fronts(s3, nrs), fronts(s3h, nfs)))
fs = [x for x in ROWS if x["kind"] == "start"]
gfirst = []
for x in fs:
    gens = {e["id"] for e in sit(x["session"], x["battle"], x["plan"])[0]["his"] if e.get("general")}
    f = x["local"].get("focus") or []
    if gens & set(f) and f[0] not in gens:
        gfirst.append((x["session"], f[:2]))
check("LV4 focus (field.11): every local start plan with his general in the focus puts him first",
      not gfirst and sum(1 for x in fs if x["local"].get("focus")) >= 30, gfirst[:4])

print("LV3b: %d checks, %d fails" % (num[0], len(fails)))
raise SystemExit(len(fails))
