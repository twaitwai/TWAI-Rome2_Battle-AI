"""twai_cavrisk.py - CAV2 (game test 20261130_151845 battle 2): no cavalry suicide by a false cover.

Why: battle 2 start: JG1 sent the javelin rider A1.5 614 m on his general E1.1 with "cover ratio 2.1 (need 2.0)",
counting our general A1.1, who stayed behind (the GH2-era fixed cover ids kept him in), while NR.CHASE_SKIP dropped
his missile cavalry E1.5 from the threats. MC1 sent A1.4 400 m as cover; after A1.5 evaded MC1 kept the job and
attacked E1.1; A1.4 met E1.1, E1.5 and E1.6 alone and routed. Owner rules: the power ratio of the units that really
take part decides; never a risky move with a bad ratio.

Rules (switch CAV2_ON; hooks in twai_javgeneral and twai_mcavcover, each a few lines):
1. JG1 cover: only own riders ordered along count (along()): the MC1 cover of this rider, the riders of a GH2 mass or
   a DD2 strike on the same general, other JG1 hunts on him. Our general counts only when he is one of them (he rides
   with them); a running hunt's start cover ids count only while they still ride along (no general who stays behind).
2. JG1 threats: his missile cavalry is a threat too (threat_rider): it is scored with its melee stats
   (twai_cmdcav.value, full gangpower) and it runs a rider down like any rider. NR.CHASE_SKIP still holds elsewhere.
3. MC1 cover attack (attack_ok): only when the CMD4 value (twai_cmdcav.value) of the cover plus the covered rider
   (GEN4 drops an evading one; only when within CAV2_FREE_M of the target) against all his free riders within
   CAV2_FREE_M of the target is at least CMD4_SOLO_R (1.5). Else the cover keeps its cover point. A cover already in
   melee with the target keeps its attack (no back turned in melee: NR1 and ESC1 decide).
4. MC1 end (job_ended): the cover started on a rider in a job (a group whose owner is no role default) ends when the
   rider's job ends (its group owner changes, e.g. the JG1 hunt became "Escape SV1"); a cover started on a role
   default takes the rider's first job.
Logs "CAV2: ..." once per change. Never raises (on an error the old behaviour). No import of twai_tactics.
Values chosen by us (owner: decisions left to us); the owner may change them.
"""
import math
import sys

CAV2_ON = True        # CAV2 (game test 151845 B2): new switch on (the owner turns it off if his game test shows a problem)
CAV2_FREE_M = 150.0   # chosen by us (finding 3): his free riders this close to the cover's target take part
ROLE_CLS = ("role", "other")   # group classes that are no job (role defaults, unknown names)


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _say(tac, key, text):
    m = tac.__dict__.setdefault("_cav2", {})
    if m.get(key) != text:
        m[key] = text
        tac.log(text)


def _solo_r():
    try:
        return float(_mod("twai_cmdcav").CMD4_SOLO_R)
    except Exception:  # noqa: BLE001
        return 1.5


# ---------------------------------------------------------------- 1. JG1 cover: riders ordered along
def along(tac, uid, gid):
    """Ids of own units ordered along with rider uid on his general gid (see the module text)."""
    out = set()
    try:
        d = tac.__dict__
        rec = ((d.get("_mc1") or {}).get("cov") or {}).get(uid)
        if rec and rec.get("cov"):
            out.add(rec["cov"])
        job = (d.get("_gh2") or {}).get("job")
        if job and job.get("gid") == gid:
            out |= set(job.get("ids") or ())
        job = (d.get("_dd2") or {}).get("job")
        if job and job.get("gen") and job.get("tgt") == gid:
            out |= set(job.get("ids") or ())
        for rid, h in ((d.get("_jg1") or {}).get("hunts") or {}).items():
            if h.get("gid") == gid:
                out.add(rid)
    except Exception:  # noqa: BLE001
        pass
    out.discard(uid)
    return out


def cover_cands(tac, u, gid, cands, fixed):
    """JG1 _cover hook: (cands, fixed) cut to the riders ordered along. cands [{"u": unit, ...}], fixed ids or None."""
    if not CAV2_ON:
        return cands, fixed
    ok = along(tac, u["id"], gid)
    out = [x for x in cands if x["u"]["id"] in ok]
    if fixed is not None:
        fixed = [i for i in fixed if i in ok]
    return out, fixed


# ---------------------------------------------------------------- 2. JG1 threats: his missile cavalry too
def threat_rider(tac, e):
    """True when CAV2 keeps an enemy rider of a NR.CHASE_SKIP role in JG1's threats (his missile cavalry)."""
    if not CAV2_ON:
        return False
    try:
        return tac.db.role_of(e) == "missile_cav"
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- 3. MC1 cover attack only at the CMD4 value
def attack_ok(tac, st, cov, rider, e):
    """True when the MC1 cover cov may attack his rider e (see the module text)."""
    if not CAV2_ON or cov is None or e is None:
        return True
    try:
        CH, CC = _mod("twai_cavhold"), _mod("twai_cmdcav")
        if _d(_p(cov), _p(e)) <= float(getattr(sys.modules.get("twai_tactics"), "CONTACT", 25.0)):
            return True   # in melee with it: no back turned
        ctx = CH.Ctx(tac, st)
        his = [x for x in ctx.free if _d(_p(x), _p(e)) <= CAV2_FREE_M]
        if not any(x["id"] == e["id"] for x in his):
            his.append(e)
        ours = [cov] + ([rider] if rider is not None and _d(_p(rider), _p(e)) <= CAV2_FREE_M else [])
        r, need = float(CC.value(ctx, ours, his)), _solo_r()
        names = ", ".join(sorted(x["id"] for x in his))
        ids = ", ".join(x["id"] for x in ours)
        if r >= need:
            _say(tac, ("atk", cov["id"]), "CAV2: MC1 cover %s attacks %s (value %.2f of %s against %s within %d m, "
                 "needs %.1f)" % (cov["id"], e["id"], r, ids, names, CAV2_FREE_M, need))
            return True
        _say(tac, ("atk", cov["id"]), "CAV2: MC1 cover %s does not attack %s (value %.2f of %s against %s within %d m, "
             "needs %.1f): keeps its cover point" % (cov["id"], e["id"], r, ids, names, CAV2_FREE_M, need))
        return False
    except Exception as ex:  # noqa: BLE001
        _say(tac, ("err",), "CAV2 error: %s: %s" % (type(ex).__name__, ex))
        return True


# ---------------------------------------------------------------- 4. MC1 ends with the covered rider's job
def job_of(g):
    """The owner of a job group (no role default), or None."""
    try:
        own, cls = _mod("twai_arbiter").owner_of(str((g or {}).get("name") or ""))
        return None if not g or cls in ROLE_CLS else own
    except Exception:  # noqa: BLE001
        return None


def mark_job(rec, g):
    """MC1 start hook: notes the covered rider's job in the cover record."""
    if CAV2_ON and rec is not None:
        rec["job"] = job_of(g)


def job_ended(tac, rec, rid, g):
    """MC1 running hook: the end reason when the covered rider's job ended, else None."""
    if not CAV2_ON or not rec:
        return None
    now = job_of(g)
    if not rec.get("job"):
        rec["job"] = now   # a cover started on a role default takes the rider's first job
        return None
    if now == rec["job"]:
        return None
    return "CAV2: the job of %s ended (%s -> %s)" % (rid, rec["job"], now or "role")
