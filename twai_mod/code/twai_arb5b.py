"""twai_arb5b.py - ARB5b: special tasks and rescues become live ARB5 jobs, ranked by the commander's goal (06.12.2026).

Owner decision 06.12. (plan accepted): 1. no rule sends orders by itself, every rule proposes a job, special tasks too;
2. the commander (CMD2 goal, board["goal"]["army"]) sets the ranking by situation, the fixed class numbers of
twai_arbclaim.CLASSES stay the base value; 3. whoever takes a unit out of its formation asks its leader (CMD5 loan
book, CMD8a twai_cmdroute), the leader refuses when its formation would break; 4. a unit keeps its job a minimum time
(ARB7b twai_commit.family_rule, unchanged). Extends the ARB5 resolver (twai_propose), no second resolver.

1. Job groups (`note`): the ARB1 claim writers hand the group they build to note() where they write their claim:
   PT1 ("Plan: <uid>", twai_plantask._groups), GE1 and GE2 (the general's escape, fight and last resort groups and the
   helper groups, twai_genescape and twai_genfight), GE3 (twai_genguard._move), SPG1 and SPG1f (twai_spearsongen._put).
   A copy waits in the resolver memory (tac._arb5["b5"]) for this tick only. The PT1 escort is a lock without an order
   of its own: its job is GE4's escort group (twai_genpos.escort_job, only while GE4 needs the escort).
2. Family (`job`, `live`): a claim candidate of FAMILY gets its writer's group of this tick as value and group and is
   executed like ARB5_LIVE_FAM families (premise, same in effect). Without a group of this tick it stays as today
   ("no job group", today's group stays): a claim whose writer did not act this tick is a hold, not a job.
3. Rank (`choose`, read by twai_propose.decide only when a FAMILY claim is among the candidates; other decisions keep
   today's rank): today's sort key with the class priority replaced by TIER_BASE[tier] + GOAL_SHIFT[goal][tier] + the
   class priority (SIT1 eff_new). The closed reflex list stays first (owner A2); holder, urgency and today's group
   break ties as before. Tiers (owner 06.12.): emergency, melee, relief, formation, special, free (`tier`).
4. Rule (`rule`, registered in the resolver): a FAMILY emergency job that leaves a melee ARB3 holds drops out
   (twai_meleeclaim.veto, the existing ARB3 rule; no log of its own there). Verdict (`verdict`): a special task asks
   the unit's leader before it runs (`ask`): CMD8a's holdings (cores, CMD4e, CS1 sweep, missile tiers, CMD6b and
   CMD9a books; a CMD5 loan unless the writer is a CMD5 taker such as PT1) and CMD5's line 1 rule (a line 1 member
   with an enemy in front, twai_cmdhelp._front_busy). A refusal keeps today's group.
Logs "ARB5b: t=.. <uid> goal <goal>: '<new>' (...) over '<old>' (...)", "ARB5b: t=.. <uid> <src> job leaves the melee
ARB3 holds", "ARB5b: t=.. <uid> <src> task refused by its leader <leader> (<why>)" (each per unit per ARB5B_SAY_S),
"ARB5b summary" (Commander.close through twai_propose.summary), "ARB5b error" (once). State: tac._arb5["b5"] (the
resolver memory, written through twai_propose._meta). Field only (the resolver slot). Never raises.
Switch ARB5B_ON False: note() records nothing, the resolver hooks return at once: today's resolver exactly.
"""
from twai_unitq import log as _ulog   # P2b T17 M1
import copy
import sys

ARB5B_ON = True          # owner 06.12. (plan accepted): special tasks and rescues are live resolver jobs
ARB5B_SAY_S = 10         # one ARB5b line per unit and kind per this many seconds (as ARB5_SAY_S)

# ARB1 claim writers whose claim gets a job group (src -> tier of its claim)
FAMILY = {"PT1": "special", "SPG1": "special", "GE1": "emergency", "GE2": "emergency", "GE3": "emergency",
          "SPG1f": "emergency"}
# owner 06.12. base ranking: 1 emergency (save the general, rout escape), 2 bound in melee, 3 help a losing friend,
# 4 the formation's job, 5 special task, 6 free unit. The gap of 200 is larger than any class priority (0 to 115).
TIER_BASE = {"emergency": 1000, "melee": 800, "relief": 600, "formation": 400, "special": 200, "free": 0,
             "caution": 300}   # caution (CAU1, W2.3): only a CAU1 offer is in it; not in TIERS (the 6 owner tiers)
TIERS = ("emergency", "melee", "relief", "formation", "special", "free")
# writer -> tier where its class says something else (guessed for the owner: see Nachtrag_ARB5b)
TIER_SRC = {"H4": "relief", "SU1": "relief",             # SU1 is class emergency 90, the owner puts help at 3
            "pair": "formation", "CMD4": "formation", "CS1": "formation",   # line 1 target, cavalry leader point
            "GE4": "free"}                                # GE4 escort (safety): the PT1 escort's own job
TIER_CLS = {"exit": "emergency", "emergency": "emergency", "melee": "melee", "directive": "formation",
            "task": "special"}                            # every other class: free
LINE1_GROUPS = ("Line 1",)   # a "line" group of line 1 is its formation's job; Line 2 and reserve slots are free
# CMD2 goal -> {tier: shift}; goals not named here shift nothing
GOAL_SHIFT = {
    "save the army": {"special": 500},        # owner 06.12.: escort (and spears on his general) before relief
    "break the stand-off": {"formation": 200},  # owner 06.12.: the formation's job is raised
    "attack": {}, "hold": {}, "win time": {}, "pursue": {},
}
CMD5_LINE1_WHY = "line 1 with an enemy in front"   # CMD5 lender rule 2.2 (twai_cmdhelp.lendable), read as the ask


from twai_unitq import mod_get as _mod


def _new(now):
    return {"t": now, "jobs": {}, "said": {}, "err": False,
            "n": {"notes": 0, "groups": 0, "nogroup": 0, "rank": 0, "veto": 0, "refused": 0, "exec": 0},
            "exec": {}, "ref": {}}


def _mem(tac, now):
    """tac._arb5["b5"] (created on first use through twai_propose._meta: a new battle empties it)."""
    m = _mod("twai_propose")._meta(tac, now)
    b = m.get("b5")
    if b is None:
        b = m["b5"] = _new(now)
    return b


def _err(tac, where, e):
    m = tac.__dict__.get("_arb5") or {}
    b = m.get("b5")
    if b is not None and b.get("err"):
        return
    if b is not None:
        b["err"] = True
    try:
        tac.log("ARB5b error: %s %s: %s (today's resolver decides)" % (where, type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _say(tac, b, key, now, text):
    last = b["said"].get(key)
    if last is not None and now is not None and now - last < ARB5B_SAY_S:
        return
    b["said"][key] = now
    _ulog(tac, text)   # P2b T17 M1


def on(tac=None):
    """ARB5b acts: the switch and the ARB5 resolver not off."""
    return bool(ARB5B_ON) and _mod("twai_propose").mode() != "off"


# ---------------------------------------------------------------- 1. job groups of the writers

def note(tac, uid, src, group, now):
    """Writer hook: the group src builds for uid in this tick (where it writes its claim). A deep copy waits in the
    resolver memory for this tick. Off, a siege or no group: nothing. Never raises."""
    if not ARB5B_ON or tac is None or uid is None or not isinstance(group, dict) or now is None:
        return
    try:
        if not on(tac) or not _mod("twai_arbclaim").field(tac):
            return
        b = _mem(tac, now)
        if b["t"] != now:   # a new tick: last tick's groups are no jobs any more
            b["t"], b["jobs"] = now, {}
        b["jobs"].setdefault(uid, {})[src] = copy.deepcopy(group)
        b["n"]["notes"] += 1
    except Exception as e:  # noqa: BLE001
        _err(tac, "note", e)


def notes(tac, groups, src, now):
    """note() for every unit of every group in groups (helper groups of one writer)."""
    for g in groups or ():
        for uid in (g or {}).get("units") or ():
            note(tac, uid, src, g, now)


def _value(g):
    """The job tuple of a group for the resolver's premise and same-in-effect checks."""
    if g.get("task") == "attack" and g.get("target"):
        return ("attack", g["target"])
    if g.get("task") == "move" and g.get("to"):
        return ("move", float(g["to"][0]), float(g["to"][1]))
    return (g.get("task") or "job",)


def _task(tac, uid):
    return (((tac.__dict__.get("pt1") or {}).get("tasks")) or {}).get(uid) or {}


def job(tac, st, foes, uid, cand, now):
    """twai_propose._resolve hook (claim candidate): a FAMILY claim gets the group its writer built for uid this tick
    (cand["group"], cand["value"]); a PT1 escort lock gets GE4's escort group. Nothing else changes. Never raises."""
    if not ARB5B_ON or cand is None or cand.get("src") not in FAMILY:
        return
    try:
        b = _mem(tac, now)
        g = (b["jobs"].get(uid) or {}).get(cand["src"]) if b["t"] == now else None
        if g is None and cand["src"] == "PT1" and _task(tac, uid).get("kind") == "escort":
            g = _mod("twai_genpos").escort_job(tac, st, foes or [], uid)   # GE4: the escort's real order, if needed
        if not g:
            b["n"]["nogroup"] += 1
            return
        cand["group"], cand["value"] = copy.deepcopy(g), _value(g)
        b["n"]["groups"] += 1
    except Exception as e:  # noqa: BLE001
        _err(tac, "job", e)


def mine(c):
    """A FAMILY claim candidate (its writer is one of the special task or rescue writers)."""
    return c is not None and c.get("kind") == "claim" and c.get("src") in FAMILY


def live(c):
    """twai_propose._verdict hook: True when c is a FAMILY claim and ARB5b is on (its family runs live)."""
    return bool(ARB5B_ON) and mine(c)


# ---------------------------------------------------------------- 3. the goal rank

def tier(c):
    """The owner's rank class of a candidate (TIERS): the writer table, a line 1 slot, then the class."""
    src = c.get("src")
    if c.get("cau") is not None:   # CAU1 offer (only exists with CAU1_ON)
        return "caution"
    if c.get("kind") == "claim" and src in FAMILY:
        return FAMILY[src]
    if src in TIER_SRC:
        return TIER_SRC[src]
    if src == "line" and str(c.get("label") or "").startswith(LINE1_GROUPS):
        return "formation"
    return TIER_CLS.get(c.get("cls"), "free")


def goal(tac):
    """The CMD2 army goal of this tick (board["goal"]["army"]), None without a board (siege, CMD1 off)."""
    try:
        return ((getattr(tac, "board", None) or {}).get("goal") or {}).get("army")
    except Exception:  # noqa: BLE001
        return None


def score(c, eff, gl):
    t = tier(c)
    extra = _mod("twai_caution").shift(gl, t) if t in ("caution", "formation") else 0   # CAU1 columns (0 with it off)
    return TIER_BASE.get(t, 0) + (GOAL_SHIFT.get(gl) or {}).get(t, 0) + extra + eff


def key(c, rk, gl):
    """twai_propose._rank's key with the class priority replaced by the goal score (reflex first as before)."""
    return (rk[0], score(c, rk[1], gl)) + tuple(rk[2:])


def active(cands):
    """twai_propose.decide hook: the goal rank decides (switch on and a FAMILY claim among the candidates)."""
    if not ARB5B_ON:
        return False
    if any(mine(c) for c in cands or ()):
        return True
    return bool(_mod("twai_caution").CAU1_ON) and any(c.get("cau") is not None for c in cands or ())   # CAU1 offer


def choose(tac, uid, dim, cands, now, rank):
    """twai_propose.decide hook: the winner by the goal rank; a line when it differs from today's rank. rank(c) is
    twai_propose._rank for this unit. On an error: today's rank."""
    try:
        gl = goal(tac)
        new = max(cands, key=lambda c: key(c, rank(c), gl))
        old = max(cands, key=rank)
        if new is not old:
            b = _mem(tac, now)
            b["n"]["rank"] += 1
            _say(tac, b, ("rank", uid), now, "ARB5b: t=%s %s goal %s: '%s' (%s %s %d) over '%s' (%s %s %d)" % (
                now, uid, gl or "none", new.get("label"), new.get("src"), tier(new), score(new, rank(new)[1], gl),
                old.get("label"), old.get("src"), tier(old), score(old, rank(old)[1], gl)))
        return new
    except Exception as e:  # noqa: BLE001
        _err(tac, "choose", e)
        return max(cands, key=rank)


# ---------------------------------------------------------------- 4. the rule and the leader ask

def rule(tac, uid, dim, cands, now):
    """Resolver family rule: a FAMILY emergency job that leaves a melee ARB3 holds drops out (twai_meleeclaim.veto,
    an emergency takes a held unit only for a job that keeps the melee). Never empties the list. Never raises."""
    try:
        if not ARB5B_ON or dim != "job" or not any(mine(c) for c in cands or ()):
            return cands
        MCL = _mod("twai_meleeclaim")
        out = []
        for c in cands:
            if mine(c) and FAMILY[c["src"]] == "emergency" and MCL.veto(tac, uid, "emergency", c["src"], now,
                                                                         c.get("group"), log=False):
                b = _mem(tac, now)
                b["n"]["veto"] += 1
                _say(tac, b, ("veto", uid), now, "ARB5b: t=%s %s %s job leaves the melee ARB3 holds: the stay wins" % (
                    now, uid, c["src"]))
                continue
            out.append(c)
        return out or cands
    except Exception as e:  # noqa: BLE001
        _err(tac, "rule", e)
        return cands


def ask(tac, st, uid, src, now):
    """Owner rule 3, the leader ask of a special task: (leader, why) when the unit's leader keeps it, else None.
    CMD8a's holdings in its own order (twai_cmdroute: CMD5 loan unless src is a CMD5 taker, core, CMD4e, CS1 sweep,
    missile tiers, CMD6b and CMD9a books; logged there as "CMD8: <src> yields ..."), then CMD5's line 1 rule."""
    CR, H = _mod("twai_cmdroute"), _mod("twai_cmdhelp")
    got = None
    if getattr(CR, "CMD8A_ON", False) and src in CR.WRITERS and _mod("twai_arbclaim").field(tac):
        got = (None if src in H.TAKERS else CR._loan(tac, uid, src, now)) or CR._core(tac, uid, src, now) \
            or CR._cmd4e(tac, uid, now) or CR._sweep(tac, uid, now) or CR._missiles(tac, uid, now) \
            or CR._books(tac, uid, src, now)
        if got:
            CR._say(tac, CR._mem(tac, now), src, uid, got[0], got[1], now)
    if not got and getattr(H, "CMD5A_ON", False):
        u = (st.get("by_id") or {}).get(uid)
        f = H._members(getattr(tac, "board", None) or {}).get(uid, (None, None))[0]
        if f == "line1" and u is not None and H._front_busy(tac, st, u):
            got = ("line 1", "CMD5: %s" % CMD5_LINE1_WHY)
    return got


def verdict(tac, st, uid, win, now):
    """twai_propose._verdict hook for a FAMILY winner whose job can run: None (it runs) or why today's group stays
    (a special task its leader refuses). Counts the jobs that run. On an error: today's group stays."""
    try:
        b = _mem(tac, now)
        if tier(win) == "special":
            got = ask(tac, st, uid, win["src"], now)
            if got:
                b["n"]["refused"] += 1
                b["ref"][got[0]] = b["ref"].get(got[0], 0) + 1
                _say(tac, b, ("ask", uid), now, "ARB5b: t=%s %s %s task refused by its leader %s (%s)" % (
                    now, uid, win["src"], got[0], got[1]))
                return "leader %s refuses (%s)" % got
        b["n"]["exec"] += 1
        b["exec"][win["src"]] = b["exec"].get(win["src"], 0) + 1
        return None
    except Exception as e:  # noqa: BLE001
        _err(tac, "verdict", e)
        return "ARB5b error (today's group stays)"


def summary(tac):
    """twai_propose.summary hook (Commander.close): one "ARB5b summary" line when ARB5b noted anything. Never raises."""
    try:
        b = (tac.__dict__.get("_arb5") or {}).get("b5")
        if not ARB5B_ON or not b:
            return
        n = b["n"]
        tac.log("ARB5b summary t=%s (%s): notes %d, job groups %d, no job group %d, goal rank changed %d winners, "
                "melee vetoes %d, leader refusals %d%s, jobs that run %d%s" % (
                    (tac.__dict__.get("_arb5") or {}).get("tick"), _mod("twai_propose").mode(), n["notes"],
                    n["groups"], n["nogroup"], n["rank"], n["veto"], n["refused"],
                    (" (%s)" % ", ".join("%s %d" % kv for kv in sorted(b["ref"].items()))) if b["ref"] else "",
                    n["exec"], (" (%s)" % ", ".join("%s %d" % kv for kv in sorted(b["exec"].items())))
                    if b["exec"] else ""))
    except Exception as e:  # noqa: BLE001
        _err(tac, "summary", e)


try:   # register the melee rule in ARB5's resolver (twai_propose has no import of this module at load)
    _mod("twai_propose").register("ARB5b", rule)
except Exception:  # noqa: BLE001
    pass
