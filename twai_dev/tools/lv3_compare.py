"""lv3_compare.py - LV3b: the local planner (LV1 twai_localplan.decide, LV2 twai_localreview.review) against Claude's
field plans of the LV3a corpus (twai_dev/tests/testdata/lv3_situations.json), through lv3_adapter.from_corpus.

  run(records=None, db=None) -> results dict (per record: categories, mistakes of both sides, the two answers, the
                                LV5 profile text and its bucket)
  buckets(rows, kind, cats)  -> LV5: agreement per profile bucket {bucket: {cat: (agree, counted)}, "_n": rows}
  write_report(res, path=REPORT) -> writes the English report (agreement per category, mistakes, judged cases)
  main() -> python twai_dev\\tools\\lv3_compare.py [report path]: prints the summary and writes the report
  base_vs_claude(path)       -> LV6: base against Claude in one plans log (main: --base <plans log>)

Claude is the guide, not the truth: outside the gold session (20261124_190959) his execution and prompts were weaker.
The truth are the owner rules in twai_dev/docs/karte. The judged cases (JUDGE) cite them.

Mistake checks (the same predicate for both sides; "shooter" = missile foot or javelin rider with ammunition, which
the engine turns into a keep range shoot order for any attack: twai_tactics directive_groups and PT1 _group):
  front     an attack (task first target, directive, or a "then" target without then_from) by a non shooter without
            attack_from flank or rear: a rider on any spear or pike unit (twai_localreview.spearish, cavalry.4,
            cavalry.20), foot on a pike or phalanx unit (twai_localreview.hard_front, spears.5, spears.17). LV4 (owner
            24.11.): foot on the front of plain spears (spear_inf) is no mistake.
  missile   a shooter given a charge (attack with attack_from) or paired opposite an enemy (line melee) (missile.7,
            missile.11). A "then" part is not counted: it runs after the first target, mostly without ammunition.
  general   our general sent to attack a target more than 100 m from his place (general.2, GN2 radius).
  escort    start or full plan: he has shock riders, our general exists, a line2 or reserve foot unit that is no block
            exists, and no escort is set; directive review: the escort is sent to attack another target while a free
            shock rider of his is neither bound nor shot at in the same answer (PT1 escort, cavalry.9).
  pikes     a block (pike or hoplite phalanx) paired opposite, or sent to attack, pikes it loses to (or never beats),
            unless the same unit only holds them off (spears.5, spears.6 PK2, spears.15).
  helper    review: an own unit outnumbered (why "Outnumbered" or two enemies in melee) with an eligible free helper
            within 150 m of a bound attacker that still has a free side (LV4, common.11: twai_localreview open_sides
            and side_for, the F3 two angle rule; without positions fewer than two own units fight it) (free as
            twai_localreview.free, no general, no block member (BA1), no shooter, no escort under a free shock threat;
            a spent skirmisher only where it wins or is even, missile.11; foot on a rider only plain spears on a rider
            in melee, spears.16), no order onto any of its attackers and the helper given no other order (common.9).
  chase     an attack on a fleeing enemy (motion heuristic of twai_localreview) from more than 100 m (cavalry.8,
            gold plan 6).
Hard mistakes (test_twai_lv3b expects 0 for the local planner): front, missile, pikes.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CODE = os.path.join(ROOT, "twai_mod", "code")
for _p in (HERE, CODE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lv3_adapter as A          # noqa: E402
import twai_localplan as LP      # noqa: E402
import twai_localreview as LR    # noqa: E402
import twai_sitprofile as SPF    # noqa: E402

REPORT = os.path.join(ROOT, "twai_dev", "docs", "LV3_report.md")
GOLD_SESSION = "20261124_190959"
FAR_M = 100.0
HELP_M = 150.0
CHASE_M = 100.0
HARD = ("front", "missile", "pikes")
MISTAKES = ("front", "missile", "general", "escort", "pikes", "helper", "chase")
START_CATS = ("block_opposite", "hold_off", "escort_set", "escort_unit", "rider_targets", "focus_first", "focus_next",
              "posture")
REVIEW_CATS = ("units", "targets", "action", "attack_from", "directive_presence")
SHOCK = ("shock_cav", "melee_cav", "general", "chariot")

# Judged disagreements: (session, plan) -> (who is right, why by the owner rules). Kept in the tool so the report is
# always generated (never edit LV3_report.md by hand).
JUDGE = {
    ("20261118_080532", 1, 1): ("local", "the pikes E1.2 nobody beats get a hold_off unit (spears.6 PK2, spears.5); gold "
                                "Claude does the same, this older prompt did not"),
    ("20261121_101943", 1, 1): ("local", "the escort is the plain spear unit A1.8, not the hoplites A1.6: hoplites join "
                                "the block, plain spears guard the general (spears.13; SP3 swaps a hoplite escort)"),
    ("20261122_194728", 1, 1): ("local", "line, pairs and escort agree (fix LV1 escort swap). Claude gives the javelin "
                                "riders A1.5 a task on his shock riders E1.6; the local plan gives none without missile "
                                "foot (cavalry.4, cavalry.14). Owner 24.11.: javelin riders hunt his general when "
                                "reachable and safe (JG1, cavalry.19; the corpus has no speeds for that check)"),
    ("20261119_113034", 2, 4): ("local", "Claude sends the block member A1.2 into the flank of the pikes E1.2; BA1 moves "
                                "the whole block straight ahead onto pikes it loses to (spears.15, spears.5). A1.4 on "
                                "the flank is right on both sides"),
    ("20261123_200448", 2, 3): ("both", "before LV3b the local review sent the block A1.2 onto the pikes E1.2 "
                                "(spears.15). Owner 24.11. (spears.16): plain spears may hit a rider bound in melee, so "
                                "the local review now sends the plain spears A1.4 onto the bound general E1.1 as Claude "
                                "does; Claude's rear rider A1.5 is good too (cavalry.7)"),
    ("20261118_152811", 1, 4): ("both", "A1.3 stands idle 20 m behind the pikes E1.2 that A1.2 and A1.4 fight. Owner "
                                "24.11. (common.11): a third unit may join on a free side, so Claude's rear attack is "
                                "right. The local review now allows it too, but first sends A1.3 onto the extra "
                                "attacker E1.1, a rider bound in melee (spears.16, rule 5 order)"),
    ("20261118_152811", 3, 5): ("local", "won: Claude's intent asks for a rear charge on the bound pikes E1.2 but gives "
                                "no directive; the local review sends A1.5 and the general into their rear (cavalry.4, "
                                "gold plan 6)"),
    ("20261124_155201", 6, 4): ("local", "won: Claude sends our general 182 m after the wavering enemy general; the "
                                "local review keeps him (general.2 radius, GN2 100 m, gold plan 6 stops the chase)"),
    ("20261122_194728", 1, 8): ("local", "Claude sends the escort A1.8 onto the spears E1.3 while his general E1.1 is "
                                "free (PT1 escort); the front of plain spears is open to foot since 24.11. (spears.17), "
                                "the stripped escort stays a mistake; the local review gives no order"),
    ("20261122_231325", 1, 3): ("local", "Claude sends foot units into the fronts of the phalanxes E1.2 and E1.5 "
                                "(spears.5, spears.15, spears.17; the front of the plain spears E1.4 is allowed since "
                                "24.11.); the local review lets the engine lead"),
}


def unit_db():
    import twai_tactics as T
    return T.UnitDB(os.path.join(CODE, "twai_units.json"))


# ---------------------------------------------------------------- helpers

def _dist(a, b):
    pa, pb = (a or {}).get("pos"), (b or {}).get("pos")
    if not pa or not pb:
        return None
    return math.hypot(pa[0] - pb[0], pa[1] - pb[1])


def shooter(u):
    """Missile foot or javelin rider with ammunition (None counts as some)."""
    if not u or not u.get("missile") or u.get("general"):
        return False
    a = u.get("ammo")
    return a is None or float(a) > 0


def norm(ans, kind):
    """Answer -> {"orders": [{unit, action, target, attack_from, then, then_from}], "opposite", "escort", "roles",
    "plan" (full plan), "abilities" (ability directives)}."""
    ans = ans or {}
    orders, abil = [], []
    full = kind == "start" or "roles" in ans
    for d in ans.get("directives") or []:
        if d.get("action") == "ability":
            abil.append(d)
            continue
        orders.append({"unit": d.get("unit"), "action": d.get("action"), "target": d.get("target"),
                       "attack_from": d.get("attack_from"), "then": None, "then_from": None})
    for t in ans.get("tasks") or []:
        a = t.get("action")
        orders.append({"unit": t.get("unit"), "action": "attack" if a == "shoot" else a, "target": t.get("target"),
                       "attack_from": t.get("attack_from"), "then": t.get("then"), "then_from": t.get("then_from"),
                       "task": True})
    opp = {d["unit"]: d["enemy"] for d in ans.get("opposite") or [] if d.get("unit")} if full else None
    roles = {d["unit"]: d["role"] for d in ans.get("roles") or [] if d.get("unit")} if full else None
    return {"orders": orders, "opposite": opp, "escort": ans.get("escort") if full else None, "roles": roles,
            "plan": full, "abilities": abil}


# ---------------------------------------------------------------- mistake checks

def mistakes(sit, why, n, kind):
    """List of (check, text) for one normalised answer n on situation sit."""
    own = {u["id"]: u for u in sit.get("own") or []}
    his = {e["id"]: e for e in sit.get("his") or []}
    table = (sit.get("matchup") or {}).get("table") or {}
    rv = LR._Review(sit, list(why or []))

    def res(a, e):
        return ((table.get(a) or {}).get(e) or {}).get("result")
    out = []
    hold = {(o["unit"], o["target"]) for o in n["orders"] if o["action"] == "hold_off"}
    attacks = [o for o in n["orders"] if o["action"] == "attack"]
    # front
    for o in attacks:
        u = own.get(o["unit"])
        if u is None or shooter(u):
            continue
        bar = LR.spearish if LR.mounted(u) else LR.hard_front   # LV4: plain spear fronts are open to foot
        e = his.get(o["target"])
        if e is not None and bar(e) and o.get("attack_from") not in ("flank", "rear"):
            out.append(("front", "%s attacks the front of %s (%s)" % (u["id"], e["id"], e.get("class"))))
        t = his.get(o.get("then"))
        if t is not None and bar(t) and o.get("then_from") not in ("flank", "rear"):
            out.append(("front", "%s then attacks the front of %s (%s)" % (u["id"], t["id"], t.get("class"))))
    # missile
    for o in attacks:
        u = own.get(o["unit"])
        if u is not None and shooter(u) and o.get("attack_from") in ("flank", "rear"):
            out.append(("missile", "%s (%s, ammunition) charges %s from the %s" % (
                u["id"], u.get("class"), o["target"], o["attack_from"])))
    for a, e in sorted((n["opposite"] or {}).items()):
        if shooter(own.get(a)):
            out.append(("missile", "%s (%s) paired opposite %s in the line" % (a, own[a].get("class"), e)))
    # general
    g = next((u for u in own.values() if u.get("general")), None)
    if g is not None:
        for o in attacks:
            if o["unit"] == g["id"]:
                d = _dist(g, his.get(o["target"]))
                if d is not None and d > FAR_M:
                    out.append(("general", "our general %s sent onto %s %d m away" % (g["id"], o["target"], d)))
    # escort
    shock = [e for e in his.values() if e.get("class") in SHOCK or (e.get("general") and LR.mounted(e))]
    if n["plan"]:
        roles = n["roles"] or (sit.get("default_plan") or {}).get("roles") or {}
        spare = [u for u in own.values() if u.get("arm") in LP.FOOT_ARMS and not u.get("general")
                 and not u.get("block") and roles.get(u["id"]) in ("line2", "reserve")]
        if shock and g is not None and spare and not n["escort"]:
            out.append(("escort", "no escort against %s (spare %s)" % (
                ", ".join(e["id"] for e in shock), ", ".join(u["id"] for u in spare))))
    else:
        esc = sit.get("escort")
        shot = {o["target"] for o in attacks if shooter(own.get(o["unit"]))}
        free = [e for e in shock if not rv.bound(e) and not rv.fleeing(e) and e["id"] not in shot]
        for o in attacks:     # a hold or a move of the escort is no stripping (it may brace beside the general)
            if esc and o["unit"] == esc and free and o["target"] not in {e["id"] for e in free}:
                out.append(("escort", "escort %s sent to %s while %s is free" % (
                    esc, o["target"], ", ".join(e["id"] for e in free))))
    # pikes
    pairs = list((n["opposite"] or {}).items()) + [(o["unit"], o["target"]) for o in attacks]
    seen = set()
    for a, e in pairs:
        u, x = own.get(a), his.get(e)
        if u is None or x is None or (a, e) in seen:
            continue
        seen.add((a, e))
        if u.get("block") and x.get("pike") and res(a, e) in ("loses", "loses clearly", "never") and (a, e) not in hold:
            out.append(("pikes", "block %s on the pikes %s (%s)" % (a, e, res(a, e))))
    # helper (reviews)
    if kind == "review":
        outs = {a: list(es) for a, es, _f in rv.ev["out"] if a in own}
        for u in own.values():
            es = sorted(x for a, x in rv.melee if a == u["id"])
            if len(es) >= 2:
                outs.setdefault(u["id"], es)
        targets = {o["target"] for o in attacks}
        threat = [e for e in shock if not rv.bound(e) and not rv.fleeing(e)]
        for a, es in sorted(outs.items()):
            if targets & set(es):
                continue
            # attackers a helper can still join: not fleeing, a free side left (LV4, common.11, F3 two angles)
            es = [x for x in es if his.get(x) is not None and rv.bound(his[x]) and not rv.fleeing(his[x])
                  and rv.open_sides(his[x])]
            if not es:
                continue
            ok = []
            for h in own.values():
                if h["id"] == a or h.get("general") or h.get("block") or shooter(h) or not rv.free(h):
                    continue
                if h["id"] == sit.get("escort") and threat:
                    continue
                def held(x):     # spears.16: plain spear foot on a rider in melee
                    return LR.mounted(his[x]) and LR.plain_spear(h) and bool(rv.fighting(his[x]))
                if any((_dist(h, his[x]) or 1e9) <= HELP_M
                       and not (LR.mounted(his[x]) and not LR.mounted(h) and not held(x))
                       and res(h["id"], x) != "never"
                       and (res(h["id"], x) in LR.GOOD or not h.get("missile"))     # missile.11: spent skirmishers
                       and (((table.get(h["id"]) or {}).get(x) or {}).get("catch") != "n" or held(x))
                       and rv.side_for(his[x], h)[0] for x in es):
                    ok.append(h["id"])
            if ok and not ({o["unit"] for o in n["orders"]} >= set(ok)):
                out.append(("helper", "%s outnumbered by %s, free %s, nobody sent" % (
                    a, ", ".join(es), ", ".join(sorted(ok)))))
    # chase
    for o in attacks:
        e = his.get(o["target"])
        if e is not None and rv.fleeing(e):
            d = _dist(own.get(o["unit"]), e)
            if d is not None and d > CHASE_M:
                out.append(("chase", "%s chases the fleeing %s %d m away" % (o["unit"], e["id"], d)))
    return out


# ---------------------------------------------------------------- categories

def block_of(sit):
    """The block as LV1 picks it: a block unit of line 1, else the strongest line 1 foot."""
    roles = (sit.get("default_plan") or {}).get("roles") or {}
    line1 = [u for u in sit.get("own") or [] if u.get("arm") in LP.FOOT_ARMS and not u.get("general")
             and roles.get(u["id"]) == "line1"]
    blocks = [u for u in line1 if u.get("block")]
    if not line1:
        return None
    return max(blocks or line1, key=lambda u: (LP._strength(u), u["id"]))["id"]


def start_cats(sit, loc, cl, ln, cn):
    own = {u["id"]: u for u in sit.get("own") or []}
    b = block_of(sit)
    c = {}
    c["block_opposite"] = (ln["opposite"] or {}).get(b) == (cn["opposite"] or {}).get(b) if b else None
    hl = sorted(o["target"] for o in ln["orders"] if o["action"] == "hold_off")
    hc = sorted(o["target"] for o in cn["orders"] if o["action"] == "hold_off")
    c["hold_off"] = hl == hc
    c["escort_set"] = bool(ln["escort"]) == bool(cn["escort"])
    c["escort_unit"] = (ln["escort"] == cn["escort"]) if (ln["escort"] and cn["escort"]) else None

    def riders(n):
        r = {}
        for o in n["orders"]:
            u = own.get(o["unit"])
            if u is not None and u.get("arm") == "cavalry" and not u.get("general") and o["unit"] not in r:
                r[o["unit"]] = o["target"]
        return r
    rl, rc = riders(ln), riders(cn)
    c["rider_targets"] = rl == rc
    c["focus_first"] = (loc.get("focus") or [None])[0] == (cl.get("focus") or [None])[0]
    gen = {e["id"] for e in sit.get("his") or [] if e.get("general")}

    def nxt(f):   # LV4 (field.11): the local focus puts his general first; the first other target
        return next((x for x in f or [] if x not in gen), None)
    c["focus_next"] = nxt(loc.get("focus")) == nxt(cl.get("focus")) if (loc.get("focus") or cl.get("focus")) else None
    c["posture"] = loc.get("posture") == cl.get("posture")
    det = {"block": b, "opp_local": (ln["opposite"] or {}).get(b), "opp_claude": (cn["opposite"] or {}).get(b),
           "hold_local": hl, "hold_claude": hc, "esc_local": ln["escort"], "esc_claude": cn["escort"],
           "riders_local": rl, "riders_claude": rc, "focus_local": (loc.get("focus") or [None])[0],
           "focus_claude": (cl.get("focus") or [None])[0], "posture_local": loc.get("posture"),
           "posture_claude": cl.get("posture")}
    return c, det


def review_cats(ln, cn):
    def kinds(n):
        return {o["unit"]: o["action"] for o in n["orders"]}

    def atk(n):
        return {(o["unit"], o["target"]): o.get("attack_from") for o in n["orders"] if o["action"] == "attack"}
    kl, kc = kinds(ln), kinds(cn)
    c = {"units": set(kl) == set(kc)}
    c["targets"] = ({o["target"] for o in ln["orders"] if o["action"] == "attack"}
                    == {o["target"] for o in cn["orders"] if o["action"] == "attack"})
    common = set(kl) & set(kc)
    c["action"] = all(kl[u] == kc[u] for u in common) if common else None
    al, ac = atk(ln), atk(cn)
    both = set(al) & set(ac)
    fb = {}
    for k in both:
        a, b = al[k], ac[k]
        fb[k] = "same" if a == b else ("local_explicit" if b is None else "claude_explicit" if a is None
                                        else "conflict")
    c["attack_from"] = all(v == "same" for v in fb.values()) if fb else None
    pres = ("both" if kl and kc else "claude_only" if kc else "local_only" if kl else "none")
    c["directive_presence"] = pres in ("both", "none")
    return c, {"from_buckets": fb, "presence": pres}


# ---------------------------------------------------------------- run

def run(records=None, db=None):
    recs = records if records is not None else A.load()
    if db is None:
        db = unit_db()
    rows, errors = [], []
    for r in recs:
        kind = r.get("kind")
        try:
            sit = A.from_corpus(r, db=db, records=recs)
            why = r.get("why") or []
            loc = LP.decide(sit) if kind == "start" else LR.review(sit, why)
            cl = r.get("answer") or {}
            ln, cn = norm(loc, kind), norm(cl, kind)
            if kind == "start":
                cats, det = start_cats(sit, loc, cl, ln, cn)
            else:
                cats, det = review_cats(ln, cn)
            det["claude_full_plan"] = kind == "review" and cn["plan"]
            prof = SPF.profile(sit)      # LV5: the profile column (computed also with LV5_ON off)
            det["claude_abilities"] = [d.get("ability") for d in cn["abilities"]]
            rows.append({"session": r.get("session"), "battle": r.get("battle"), "plan": r.get("plan"),
                         "kind": kind, "gold": bool(r.get("gold")), "why": why, "cats": cats, "det": det,
                         "local": loc, "claude": cl, "profile": SPF.text(prof), "bucket": bucket(prof, kind),
                         "m_local": mistakes(sit, why, ln, kind), "m_claude": mistakes(sit, why, cn, kind)})
        except Exception as ex:  # noqa
            errors.append((r.get("session"), r.get("plan"), "%s: %s" % (type(ex).__name__, ex)))
    return {"rows": rows, "errors": errors, "n": len(recs)}


def bucket(p, kind="review"):
    """LV5: the profile bucket of a record: power word, cavalry word and, in reviews, losing or not."""
    b = "power %s, cavalry %s" % ((p.get("power") or {}).get("word") or "unknown",
                                   (p.get("cavalry") or {}).get("word") or "unknown")
    lo = SPF.losing(p) if kind == "review" and (p.get("battle") or {}).get("balance") else None
    return b + ("" if lo is None else ", losing" if lo else ", not losing")


def buckets(rows, kind, cats):
    """LV5: {bucket: {cat: (agree, counted)}} over the rows of one kind, plus "_n" rows per bucket."""
    out = {}
    for b in sorted({x.get("bucket") for x in rows if x["kind"] == kind}):
        sub = [x for x in rows if x["kind"] == kind and x.get("bucket") == b]
        out[b] = agreement(sub, kind, cats)
        out[b]["_n"] = len(sub)
    return out


def agreement(rows, kind, cats, gold_only=False):
    """{cat: (agree, counted)} over the rows of one kind."""
    out = {}
    for c in cats:
        vals = [x["cats"].get(c) for x in rows if x["kind"] == kind and (x["gold"] or not gold_only)]
        vals = [v for v in vals if v is not None]
        out[c] = (sum(1 for v in vals if v), len(vals))
    return out


def mistake_counts(rows, kind=None):
    out = {}
    for m in MISTAKES:
        out[m] = (sum(1 for x in rows if kind in (None, x["kind"]) for c, _t in x["m_local"] if c == m),
                  sum(1 for x in rows if kind in (None, x["kind"]) for c, _t in x["m_claude"] if c == m))
    return out


def summary(res):
    rows = res["rows"]
    lines = ["LV3 compare: %d records, %d compared, %d errors" % (res["n"], len(rows), len(res["errors"]))]
    for kind, cats in (("start", START_CATS), ("review", REVIEW_CATS)):
        ag, aa = agreement(rows, kind, cats, True), agreement(rows, kind, cats)
        lines.append("%s: " % kind + ", ".join("%s gold %d/%d all %d/%d" % (c, ag[c][0], ag[c][1], aa[c][0], aa[c][1])
                                               for c in cats))
    mc = mistake_counts(rows)
    lines.append("mistakes local/claude: " + ", ".join("%s %d/%d" % (m, a, b) for m, (a, b) in mc.items()))
    return "\n".join(lines)


# ---------------------------------------------------------------- report

def _short(ans):
    """One line of an answer: tasks or directives, opposite and escort."""
    parts = []
    for d in (ans.get("directives") or []):
        if d.get("action") == "move":
            parts.append("%s move (%s, %s)" % (d.get("unit"), d.get("x"), d.get("z")))
        elif d.get("action") == "ability":
            parts.append("%s %s" % (d.get("unit"), d.get("ability")))
        else:
            parts.append("%s %s %s%s" % (d.get("unit"), d.get("action"), d.get("target"),
                                         (" " + d["attack_from"]) if d.get("attack_from") else ""))
    for t in ans.get("tasks") or []:
        parts.append("%s %s %s%s" % (t.get("unit"), t.get("action"), t.get("target"),
                                     (" then %s %s" % (t.get("then"), t.get("then_from") or "")) if t.get("then") else ""))
    if ans.get("opposite"):
        parts.append("opp " + " ".join("%s-%s" % (d["unit"], d["enemy"]) for d in ans["opposite"]))
    if ans.get("escort"):
        parts.append("escort %s" % ans["escort"])
    return "; ".join(parts) or "no orders"


def write_report(res, path=REPORT):
    rows = res["rows"]
    L = ["# LV3 report: the local planner against Claude's field plans", "",
         "Generated by `twai_dev/tools/lv3_compare.py` (do not edit by hand). Corpus: %d records (%d start plans, "
         "%d reviews), gold = session %s. Claude is a guide outside the gold session; the judge is the owner rules "
         "in twai_dev/docs/karte." % (res["n"], sum(1 for x in rows if x["kind"] == "start"),
                                     sum(1 for x in rows if x["kind"] == "review"), GOLD_SESSION),
         "", "Compared without a crash: %d of %d records%s." % (
             len(rows), res["n"], "" if not res["errors"] else " (errors: %s)" % res["errors"][:3]), ""]
    for kind, cats, title in (("start", START_CATS, "Start plans (LV1 decide)"),
                              ("review", REVIEW_CATS, "Reviews (LV2 review)")):
        ag, aa = agreement(rows, kind, cats, True), agreement(rows, kind, cats)
        L += ["## Agreement: %s" % title, "", "| Category | Gold | All |", "|---|---|---|"]
        for c in cats:
            L.append("| %s | %d/%d | %d/%d |" % (c, ag[c][0], ag[c][1], aa[c][0], aa[c][1]))
        L.append("")
    rv = [x for x in rows if x["kind"] == "review"]
    pres = {}
    fb = {}
    for x in rv:
        pres[x["det"]["presence"]] = pres.get(x["det"]["presence"], 0) + 1
        for v in x["det"]["from_buckets"].values():
            fb[v] = fb.get(v, 0) + 1
    L += ["Review details: directives in both %d, none in both %d, Claude only %d (no local directive where Claude "
          "gave one), local only %d (a local directive where Claude gave none). Claude answered %d reviews with a full "
          "plan (its tasks count as directives) and ordered %d abilities (the corpus has no ability readiness, so the "
          "local review orders none). attack_from on the same unit and target: %s." % (
              pres.get("both", 0), pres.get("none", 0), pres.get("claude_only", 0), pres.get("local_only", 0),
              sum(1 for x in rv if x["det"]["claude_full_plan"]),
              sum(len(x["det"]["claude_abilities"]) for x in rv),
              ", ".join("%s %d" % (k, v) for k, v in sorted(fb.items())) or "none"),
          "", "Posture differs by design: the local plan keeps PS1 (over 1.0 attacks, owner field.3), Claude uses "
          "1.3 and 0.8 (field.2).", ""]
    L += ["## Agreement per profile bucket (LV5)", "",
          "Bucket = power word, cavalry word (twai_sitprofile: ratio own / his, \"even\" from %.1f to %.1f, \"very\" at "
          "%.1f or 1/%.1f) and, in reviews, whether the whole picture says losing (balance under %d, own losses per "
          "minute over %.0f times his, or power weak). The corpus holds about three army compositions, so most "
          "buckets are one battle type; the profile rules are mostly neutral on it (see Nachtrag_LV5)." % (
              SPF.WEAK, SPF.STRONG, SPF.VERY, SPF.VERY, SPF.LOSE_BALANCE, SPF.LOSE_RATE_X), ""]
    for kind, cats in (("start", START_CATS), ("review", REVIEW_CATS)):
        L += ["| %s bucket | n | %s |" % (kind.capitalize(), " | ".join(cats)),
              "|---|---|" + "---|" * len(cats)]
        for b, ag in buckets(rows, kind, cats).items():
            L.append("| %s | %d | %s |" % (b, ag["_n"], " | ".join("%d/%d" % ag[c] for c in cats)))
        L.append("")
    mc, mg = mistake_counts(rows), mistake_counts([x for x in rows if x["gold"]])
    L += ["## Mistakes by the owner rules (local / Claude)", "",
          "| Check | Gold local | Gold Claude | All local | All Claude |", "|---|---|---|---|---|"]
    for m in MISTAKES:
        L.append("| %s%s | %d | %d | %d | %d |" % (m, " (hard)" if m in HARD else "", mg[m][0], mg[m][1],
                                                    mc[m][0], mc[m][1]))
    L += ["", "Definitions: see the docstring of lv3_compare.py. Shooters (missile foot, javelin riders with "
          "ammunition) are never counted for a front attack: the engine turns their attack into a shoot order. The "
          "missile hits are order form slips (a javelin rider with ammunition told to attack from the rear or flank): "
          "the engine still shoots from 70 m (directive_groups, PT1), and missile.5 even asks for throwing from the "
          "rear or flank at enemies in melee, so none of them was a real melee.", ""]
    L += ["## Telling disagreements", "", "| Session, plan | Claude | Local | Judgement (owner rules) |",
          "|---|---|---|---|"]
    for (s, b, p), (who, text) in JUDGE.items():
        x = next((x for x in rows if x["session"] == s and x["battle"] == b and x["plan"] == p), None)
        if x is None:
            continue
        L.append("| %s b%d %s %d | %s | %s | %s: %s |" % (s, b, x["kind"], p, _short(x["claude"]).replace("|", "/"),
                                                           _short(x["local"]).replace("|", "/"), who, text))
    L += ["", "## Fixes from this comparison (LV3b, 2026-11-24)", ""] + ["- " + f for f in FIXES]
    L += ["", "## Owner answers built (LV4, 2026-11-24)", ""] + ["- " + a for a in ANSWERS]
    L += ["", "## Open questions for the owner", ""] + ["- " + q for q in OPEN] + [""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    return path


FIXES = [
    "LV1 decide (spears.13): with his shock riders and no plain spear unit in line 2, the plain spear unit of line 1 "
    "nearest our general swaps roles with the nearest line 2 foot unit and becomes the escort (before: the swordsmen "
    "A1.7 escorted; Claude moved a line 1 spear unit to line 2 as escort in all 14 plans of that army).",
    "LV2 review (spears.15, BA1): a block member is never a helper. Before, the review sent the hoplite block A1.2 "
    "onto pikes it loses to (2 hits of the pikes check, now 0).",
    "Data: lv3_situations.py read no MATCHUP row after \"A1.10loses\" (no gap after a 5 character id), so 15 records of "
    "10 unit armies had only the general's row; the corpus is rebuilt (only those matchups changed). lv3_adapter.py: "
    "our general is also the unit with role general (an Epirus general of class shock_cav had no general flag).",
]
ANSWERS = [
    "Javelin riders hunt his general when reachable and safe (JG1, cavalry.19): built before LV4. Since LV5 the "
    "adapter passes the briefing speeds, so decide runs the JG1 check on the corpus too; it finds no safe hunt in any "
    "start record (his general or riders catch the rider), so no rider task changed.",
    "A third or further unit joins an enemy own units already fight, one per free side (left, right, rear; the front "
    "is the binder's), F3 two angles 60 deg apart, no blob (common.11): LV2 rule 5 adds them after rule 6, the won "
    "rear charge takes only free sides; the helper check counts an enemy as joinable while it has a free side.",
    "Plain spear foot may attack an enemy rider already bound in melee (spears.16): LV2 helper; the helper check "
    "counts such spears as eligible.",
    "Foot may attack the front of plain spears (spear_inf); pike, hoplite and pike_inf fronts stay closed to foot, "
    "every spear or pike front to riders (spears.17, cavalry.20): LV2 helper and the front check. LV1 pairing never "
    "avoided plain spears (no change).",
    "His general first in the focus (field.11): LV1 decide. focus_first now compares a list that starts with him "
    "(Claude put him first in only some plans); focus_next compares the first target after him.",
    "An unreachable plan task goes back to its role (common.12): PT1 ends it; the local review gives that unit no job.",
]
OPEN = [
    "Start records 20261118_152811 battle 2 and 20261124_155201 battles 1 to 4 have no START PLAN DATA in the briefing "
    "(no lines, matchup, default roles), so the local plan has no pairs or escort there.",
]


def base_vs_claude(path):
    """LV6: agreement of the base records (source "base") with Claude's answer to the same ask (source "claude", same
    asked_tick) in one plans log. Start pairs use start_cats, review pairs review_cats. Returns {"start": {cat:
    [agree, counted]}, "review": {...}, "pairs": n, "unpaired": base records without Claude's answer}."""
    recs = []
    with open(path, encoding="utf-8") as f:
        for ln in f:
            try:
                recs.append(json.loads(ln))
            except ValueError:
                continue
    claude = {r.get("asked_tick"): r for r in recs if r.get("source") == "claude"}
    out = {"start": {}, "review": {}, "pairs": 0, "unpaired": 0}
    for b in (r for r in recs if r.get("source") == "base"):
        c = claude.get(b.get("asked_tick"))
        if c is None:
            out["unpaired"] += 1
            continue
        kind = "start" if any(str(w).startswith("Battle start") for w in b.get("why") or []) else "review"
        bn, cn = norm(b.get("answer"), kind), norm(c.get("answer"), kind)
        cats = (start_cats(b.get("situation") or {}, b.get("answer") or {}, c.get("answer") or {}, bn, cn)[0]
                if kind == "start" else review_cats(bn, cn)[0])
        out["pairs"] += 1
        for k, v in cats.items():
            if v is not None:
                a_ = out[kind].setdefault(k, [0, 0])
                a_[0] += int(bool(v))
                a_[1] += 1
    return out


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--base":   # LV6: python lv3_compare.py --base <plans log>
        res = base_vs_claude(argv[1])
        print(json.dumps(res, indent=1))
        return res
    res = run()
    print(summary(res))
    p = write_report(res, argv[0] if argv else REPORT)
    print("report: %s" % p)
    return res


if __name__ == "__main__":
    main()
