"""twai_cmdstay.py - CMD4c: the cavalry leader keeps the general on a member in melee (no fall back for him).

CMD4 extension (twai_cmdcav, the cavalry leader: the cavalry formation plus the mounted general as one group).
Game test 20261206_000910 battle 2 (00:40:11): the missile rider A1.5 was in melee with E1.1, the general A1.1 charged
E1.1 with the group (CMD4 charge, mode gen). The hammer took A1.5 ("core A1.5 under Hammer A1.5"), the group fell back
and sent the general to his slot; CMD8 made GN1, GEN3 and SU1 yield him to that fall back, GN2 refused SU1 and GN1
150 m from his place. A1.5 went from 75 to 19 men and routed.

Rule (hook in twai_cmdcav._apply before the fall back of the core-evades path and of any dissolve reason except the CS1
sweep; switch CMD4C_ON):
- the group is in screen or charge, mode gen, the general is its general and CMD4 may take him this tick
  (twai_cmdcav.general: plain slot or GEN_TAKE group, no GE1/GE2 job, not worn, not wavering, no exit or emergency
  claim, not in melee with foot, the CMD4b hold carries him);
- a member other than the general (the group's ids, its core, the mate of a running stay) is alive, not routing and in
  melee with an enemy rider e (twai_cavhold._touch over ctx.fight);
- the general helps on e: e is the group's charge target or an answered rider, or e is within CMD4C_HELP_M of him;
- real danger still wins: no enemy outside the melee within GENERAL_ESC_CONTACT_M of him, no GE2 threat
  (twai_genfight.threats) outside the melee;
- the group value (twai_cmdcav.value) of the general plus the members in melee with e against e, the other enemies
  touching those members and the free enemy riders within CMD4_CLASH_M of the mate or the general reaches the keep
  value of a running CMD4 group with the general, CMD4_GEN_R minus CMD4_KEEP_D (1.2 since owner 15.12., was 1.7): the group is already running.
  Under CMD4_GEN_R the CMD4b hold does not carry him next tick: GE1/GE2/SU1/GN1 may take him as in CMD4b's band;
  when none does, the stay's order wins (CMD4 writes after general_groups).
Then the group does not fall back: it stays in charge on e in mode gen with only the general as member (ids, the mate
under its own writer is no member: CH1 and CMD8 do not hold it for CMD4), its ratio and answered riders are e and the
enemies counted; the general attacks e (group "Cav group <gen> stays with <mate> on <e>"). Next tick the CMD4b hold
keeps him out of GE1/GE2/SU1/GN1 while the ratio holds CMD4_GEN_R (1.5 since owner 15.12.; as for any holding group), so GN2 is not asked and CMD8
yields to a real CMD4 charge. The CMD3 request of the mate counts as answered by the general's target (CMD3's rule).
The stay ends when the melee ends, the mate or e routs or dies, the general is in danger or the ratio drops: then
CMD4's own path of this tick runs (today's fall back with its ESC1 test of his way).
The ratio fall back (ratio under the keep value in a running group) is not changed.
Log "CMD4c: A1.1 stays with A1.5 in melee with E1.1 (no fall back for the general), ratio 2.30" once per case,
"CMD4c: A1.1 stay with A1.5 ends (<why>)" once when a stay ends. State tac._cmd4c. Never raises ("CMD4c error" once).
"""
import math
import sys

CMD4C_ON = True          # owner 06.12. (game test 20261206_000910): the general does not leave a friend in melee
CMD4C_DANGER_ALL_ON = True   # owner 15.12.: a free enemy rider near the general is real danger even when the ratio counts him
CMD4C_HELP_M = 80.0      # guessed: the general helps on the member's enemy when it is his group's target or this close


from twai_unitq import mod_get as _mod


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d
from twai_unitq import mem_tick as _mem_tick   # P2b B mem


def _mem(tac, now):
    return _mem_tick(tac, "_cmd4c", now, lambda: {"tick": None, "case": None, "said": None, "err": False})


def _end(tac, s, why):
    if s.get("case") is not None and why:
        tac.log("CMD4c: %s stay with %s ends (%s)" % (s["case"][0], s["case"][1], why))
    s["case"], s["said"] = None, None


def _case(ctx, m, gu, s):
    """(mate, e, mates, enemies, why): the member in melee with an enemy rider the general helps on, else why not."""
    tac, CH = ctx.tac, _mod("twai_cavhold")
    old = s.get("case") if s.get("case") and s["case"][0] == gu["id"] else None
    ids = [old[1]] if old else []
    ids += [x for x in list(m.get("ids") or ()) + [m.get("core")] if x and x != gu["id"] and x not in ids]
    riders = [e for e in ctx.fight if CH.rider(tac, e)]
    for uid in ids:
        u = ctx.by.get(uid)
        if u is None or u.get("routing") or (u.get("men") or 0) <= 0:
            continue
        es = CH._touch(u, riders)
        if not es:
            continue
        helped = [e for e in es if (old and old[2] == e["id"]) or e["id"] == m.get("tgt")
                  or e["id"] in (m.get("ans") or ()) or _d(_p(gu), _p(e)) <= CMD4C_HELP_M]
        if not helped:
            continue
        e = min(helped, key=lambda f: (not (old and old[2] == f["id"]), f["id"] != m.get("tgt"),
                                       _d(_p(gu), _p(f)), f["id"]))
        mates = [x for x in (ctx.by.get(i) for i in ids) if x is not None and not x.get("routing")
                 and any(f["id"] == e["id"] for f in CH._touch(x, riders))]
        foes = {e["id"]: e}
        for x in mates:
            for f in CH._touch(x, ctx.fight):
                foes.setdefault(f["id"], f)
        clash = float(_mod("twai_cmdcav").CMD4_CLASH_M)
        for f in ctx.free:
            if f["id"] not in foes and min(_d(_p(f), _p(u)), _d(_p(f), _p(gu))) <= clash:
                foes[f["id"]] = f
        return u, e, mates, list(foes.values()), None
    return None, None, [], [], "melee over" if old else None


def _danger(ctx, gu, cover, fight=()):
    """Why the general must not stay (an enemy outside the melee at him or a GE2 threat), else None."""
    tac, st = ctx.tac, ctx.st
    GE = _mod("twai_genescape")
    reach = float(GE._T(tac).GENERAL_ESC_CONTACT_M)
    near = [e for e in ctx.enemy if e["id"] not in cover and not e.get("routing") and (e.get("men") or 0) > 0
            and _d(_p(e), _p(gu)) < reach]
    if not near and CMD4C_DANGER_ALL_ON:
        # the ratio counts these riders (cover), but a free one (no own unit bound to him) within reach of the general
        # is a fresh blow on his flank: the general's safety comes first. The enemy he helps on (fight) and one at
        # melee distance of him (twai_noretreat.NR_CLOSE_M) are the fight itself.
        CH = _mod("twai_cavhold")
        free = {f["id"] for f in ctx.free}
        close = float(_mod("twai_noretreat").NR_CLOSE_M)
        near = [e for e in ctx.enemy if e["id"] in free and e["id"] not in fight and not e.get("routing")
                and (e.get("men") or 0) > 0 and CH.rider(ctx.tac, e) and close < _d(_p(e), _p(gu)) < reach]
    if near:
        return "%s at him" % near[0]["id"]
    foes = [e for e in ctx.enemy if not e.get("routing")]
    th = [e for e in _mod("twai_genfight").threats(tac, st, gu, foes) if e["id"] not in cover]
    return "%s comes at him" % th[0]["id"] if th else None


def stay(ctx, groups, m, core, gu, gg, dissolve, now):
    """twai_cmdcav._apply hook: True when the group stays in charge round the general helping a member in melee (its
    orders are given), False when CMD4's own path runs. Never raises."""
    if not CMD4C_ON:
        return False
    tac = ctx.tac
    s = None
    try:
        s = _mem(tac, now)
        C4 = _mod("twai_cmdcav")
        falls = m["state"] in C4.ACTIVE and ((dissolve and dissolve != "CS1 sweep runs")
                                             or _mod("twai_gen4").core_evades(ctx, core))
        if not falls:
            _end(tac, s, "the group goes on" if m["state"] in C4.ACTIVE else "the group holds")
            return False
        if gu is None or m.get("mode") != "gen" or m.get("gen") != gu["id"] or not isinstance(gg, dict):
            _end(tac, s, "a safety rule or another job has him" if gu is not None else "he is not mounted or gone")
            return False
        mate, e, mates, foes, why = _case(ctx, m, gu, s)
        if mate is None:
            _end(tac, s, why or "no member in melee")
            return False
        cover = {f["id"] for f in foes}
        why = _danger(ctx, gu, cover, (e["id"],))
        if why:
            _end(tac, s, why)
            return False
        r = C4.value(ctx, [gu] + mates, foes)
        need = C4.CMD4_GEN_R - C4.CMD4_KEEP_D   # the group runs: CMD4's keep value with the general
        if r < need:
            _end(tac, s, "ratio %s under %.1f" % (C4._r(r), need))
            return False
        if m["state"] != "charge":
            C4._set(tac, m, now, "charge", None)
        m.update(mode="gen", gen=gu["id"], tgt=e["id"], ids=[gu["id"]], core=None, r=r, ans=sorted(cover))
        s["case"] = (gu["id"], mate["id"], e["id"])
        if s.get("said") != s["case"]:
            s["said"] = s["case"]
            tac.log("CMD4c: %s stays with %s in melee with %s (no fall back for the general), ratio %s" % (
                gu["id"], mate["id"], e["id"], C4._r(r)))
        C4._put(groups, {gu["id"]: C4._attack(tac, ctx.st, gu, e, "stays with %s on" % mate["id"], melee=True)})
        ctx.st[C4.ENGAGED] = [e["id"]]
        return True
    except Exception as ex:  # noqa: BLE001
        if s is not None and not s.get("err"):
            s["err"] = True
            tac.log("CMD4c error: %s: %s" % (type(ex).__name__, ex))
        return False
