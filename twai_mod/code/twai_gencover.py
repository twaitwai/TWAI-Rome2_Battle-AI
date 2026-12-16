"""twai_gencover.py - help for a general under attack (the CMD3 fix of 15.12., no own ID): his CMD3 request becomes a job.

Why: game test 20261215_083702 (village battle, A2.1 the mounted general of A2): "CMD3: request A2.1 (lost 2 men/10 s,
E1.32,E1.33) general right, harm 120 s", the nearest offer was A1.6 at 65 s, and nothing acted: CMD3 (twai_cmdboard)
only measures. Three own spears 170 to 190 m away marched on to their VIL1 slots, the riders did not come because
CS1 was off ("superiority lost: with general 1.63", bar 2.0 or 2.5) while the KU1 shadow said go at 1.30 several times.
The general fought alone until 47 of 100 men were left.

What (switch CMD3G_ON, one hook: twai_genescape.help_groups, the place where the foot unit of a GE1 ride is sent):
1. The request: every CMD3 request (tac.board["msgs"]["requests"], the commander board) of an own general, and a GE2
   fight job (twai_genescape.job with "ge2": the chaser and the enemies in contact with him). Kept CMD3G hold (the
   ARB7b hold of twai_commit.hold_for("F")) seconds after it ended so a one tick gap does not call the helpers back.
2. The helpers: own units that are no general, alive, not in contact, lendable (twai_cmdhelp.lendable: the loan book,
   covers, cores, pikes, line 1 with an enemy in front, the reserve minimum, CMD5a gate), whose ride time to the nearest
   attacker (twai_forecast.eta, speed_run of the unit json) is within the harm time of the request (harm_s, CMD3's own
   measure; unknown: CMD5_HARM_S). Sorted by ride time, taken until the STR1 power of the general and the helpers is
   the forecast solo ratio (twai_genfight._solo_r) of the attackers' power, else all in the window.
3. Riders are OFFERED to the ARB5 rider owner (twai_arb5rider.offer, src "CMD3" in its JOB_SRCS, kind "cover"), the
   best job wins: twai_jobvalue adds the value of the general at risk to the target's value (attack on an enemy in
   melee with our general). FIX D: the offer is weighed by KU1 (twai_judge threshold of the goal and the kind
   rider_rider, 1.30 at goal attack) in the resolver, NOT by the CS1 superiority bar (CS1_SOLO_R 2.0, with the general
   2.5): the sweep may be off and his riders on our general are hunted all the same. No second rule, one place.
4. Foot is not owned by ARB5: its units get an attack group "Guard general CMD3 <uid>" on the nearest attacker
   (the same shape as the GE2 helpers; a helper keeps its target while it stays an attacker of the general), in the group emission of twai_genescape.help_groups, before the lines and
   VIL1 take their units (used). Not out of an own melee (as GE2's _helper_ok).
5. Every request (CMD3G_ALL_ON, game test 20261215_083702, A1.8 a missile unit lost 163 men to 30 with 41 offers and no
   answer): a request of a unit that is no general and is not answered after CMD5_IDLE_S s (and every one we took, until
   the board solves it: twai_cmdboard msgs "held" keeps it open while the unit is hit) goes the same way: helpers by ride
   time within the harm time, riders offered through ARB5 (src CMD3), foot "Help CMD3 <uid>" groups (class "other": the
   "Guard general" class is the general's emergency). The foot path runs where GE is on (the hook is twai_genescape.help_groups).
6. An arrival (CMD1A_MEET_ON, board["arrival"] of twai_cmdarrive): when the own reach power against it is at least the KU1
   bar (twai_judge threshold "line" of the goal) and it is within ARRIVE_APART_M of an own unit or behind / beside our
   line, the nearest free units (same filter as above, ride time within CMD5_HARM_S plus its march time) meet it until their
   power is bar x its power, else nobody; foot "Meet arrival CMD1 <uid>", riders offered through ARB5. A stronger arrival
   is the CMD2 goal's (twai_cmdgoal hold) and LF2's (flank or rear threat), not this module's.
Log "CMD3 fix: general A2.1 under attack (E1.32,E1.33): helpers A1.6 rider 12 s, A2.2 foot 28 s (KU1 rider_rider T 1.30,
not CS1 2.0)" once per set of helpers. State tac._cmd3g. Never raises ("CMD3 fix error: ..." once). No import of
twai_tactics.
"""
import twai_arb5rider as AR   # the rider owner: offer(tac, uid, src, group, kind, tid, now, mates)
import twai_genescape as GE
import twai_unitq as UQ
from twai_unitq import dist_xz as _d
from twai_unitq import mod_or_none as _mod

CMD3G_ON = True
CMD3G_ALL_ON = True        # CMD3 fix 15.12. (session 20261215_083702): every unanswered request gets an answer, not only a general's
SRC = "CMD3"               # the source of the rider offers (twai_arb5rider.JOB_SRCS)
NAME = "Guard general CMD3 %s"
CMD1A_MEET_ON = True       # CMD1 fix 15.12. (game test 20261215_083702): the nearest free units meet an arrival they can beat
NAME_ARR = "Meet arrival CMD1 %s"
NAME_UNIT = "Help CMD3 %s"   # a unit that is no general: "Guard general" would be the emergency class of the general
MELEE_FOOT = ("melee_inf", "spear_inf")   # foot that fights the attackers (no pike front, no missile foot, no beasts)


def _mem(tac, now):
    m = tac.__dict__.get("_cmd3g")
    if not isinstance(m, dict) or (m.get("t") is not None and now < m["t"]):   # a new battle
        m = tac.__dict__["_cmd3g"] = {"t": None, "keep": {}, "said": {}, "tgt": {}, "err": set()}
    m["t"] = now
    return m


def _err(tac, m, ex):
    UQ.err_msg(tac, m["err"] if isinstance(m, dict) else set(), "CMD3 fix error: %s", ex)


def _alive_foe(e):
    return e is not None and (e.get("men") or 0) > 0 and not e.get("routing")


def requests(tac, st, now, m):
    """[{unit, enemies, harm, src}] of the own generals under attack this tick (+ the kept ones)."""
    by = st.get("by_id") or {}
    out = {}
    msgs = ((getattr(tac, "board", None) or {}).get("msgs") or {})
    board_units = set()
    for r in list(msgs.get("requests") or ()) + (list(msgs.get("held") or ()) if CMD3G_ALL_ON else []):
        g = by.get(r.get("unit"))
        if g is None or not UQ.alive(g) or g.get("side") != "A":
            continue
        board_units.add(g["id"])
        if tac.is_general(g):
            if not r.get("held"):
                out[g["id"]] = {"unit": g["id"], "enemies": list(r.get("enemies") or ()), "harm": r.get("harm_s"),
                                "src": "CMD3"}
        elif CMD3G_ALL_ON and (g["id"] in m["keep"] or (
                not r.get("answered") and (r.get("age") or 0) >= _mod("twai_cmdhelp").CMD5_IDLE_S)):
            # every request: an unanswered one after the CMD5a idle time, then until the board solves it (our own
            # helpers make it "answered", so an answered held request we took stays ours)
            out[g["id"]] = {"unit": g["id"], "enemies": list(r.get("enemies") or ()), "harm": r.get("harm_s"),
                            "src": "CMD3"}
    j = GE.job(tac, now) if GE.on(tac) else None
    if j is not None and j.get("ge2"):
        g, c = by.get(j.get("gen")), by.get(j.get("chaser"))
        if g is not None and UQ.alive(g) and _alive_foe(c) and g["id"] not in out:
            NR = _mod("twai_noretreat")
            en = [c["id"]] + [e["id"] for e in NR.touching(g, [x for x in tac.foes(st) if x["id"] != c["id"]])]
            out[g["id"]] = {"unit": g["id"], "enemies": en, "harm": None, "src": "GE2"}
    hold = _mod("twai_commit").hold_for("F")
    for gid, r in out.items():
        m["keep"][gid] = dict(r, seen=now)
    for gid in [k for k, v in m["keep"].items() if k not in out]:   # a gap: the last request counts for the hold time
        v = m["keep"][gid]
        gone = CMD3G_ALL_ON and gid not in board_units and not tac.is_general(by.get(gid) or {})   # solved on the board
        if now - v["seen"] > hold or not UQ.alive(by.get(gid)) or gone:
            m["keep"].pop(gid)
        else:
            out[gid] = v
    return list(out.values())


def _power(tac, us):
    STR = _mod("twai_strength")
    return sum(STR.unit_value(tac, u) for u in us)


def helpers(tac, st, foes, used, req, g, attackers, now):
    """[(eta, unit, kind)] sorted by ride time: who may come, and enough of them (the solo ratio), else all in the window."""
    FC, CH, NR, LK = _mod("twai_forecast"), _mod("twai_cmdhelp"), _mod("twai_noretreat"), _mod("twai_linekeep")
    window = float(req["harm"]) if req.get("harm") is not None else float(CH.CMD5_HARM_S)
    board = getattr(tac, "board", None) or {}
    cm = tac.__dict__.get("_cmd5")
    cands = []
    for u in tac.own(st):
        if u["id"] == g["id"] or tac.is_general(u) or not UQ.alive(u) or u.get("kind") == "ship" or u["id"] in used:
            continue
        rider = UQ.is_cav(tac, u)
        role = tac.db.role_of(u)
        if not rider and role not in MELEE_FOOT:
            continue
        if NR.touching(u, foes) or (cm is not None and CH.CMD5A_ON and CH.lendable(tac, st, u, board, cm, now)):
            continue
        near = min(attackers, key=lambda e: _d(u, e))
        if not LK.may_side(tac, st, u, near):   # LC2: a line 1 unit only within LC1_NEAR_M of the job (else LC1 sends it back)
            continue
        eta = FC.eta(tac, u, near, foes)
        if eta is not None and eta <= window:
            cands.append((eta, u, "rider" if rider else "foot"))
    cands.sort(key=lambda c: (c[0], c[1]["id"]))
    need = _mod("twai_genfight")._solo_r() * max(1e-6, _power(tac, attackers))
    have, out = _power(tac, [g]), []
    for c in cands:
        if have >= need:
            break
        out.append(c)
        have += _power(tac, [c[1]])
    return out


def arrival_helpers(tac, st, foes, used, a, attackers, now, bar):
    """[(eta, unit, kind)] of the units that meet arrival a: free (not in contact, lendable, may_side), whose ride time to
    its nearest unit is within CMD5_HARM_S plus the time the arrival needs to reach our nearest unit (its distance over its
    slowest speed_run), at most twai_cmdreach.REACH_ZERO_S, nearest first, until their STR1 power is bar x the arrival's power.
    Fewer than that: nobody (no units fed in piecemeal)."""
    FC, CH, NR, LK, RC = (_mod("twai_forecast"), _mod("twai_cmdhelp"), _mod("twai_noretreat"), _mod("twai_linekeep"),
                          _mod("twai_cmdreach"))
    sp = [(tac.db.get(e.get("type")) or {}).get("speed_run") for e in attackers]
    sp = min([x for x in sp if x] or [0.0])
    window = float(CH.CMD5_HARM_S)
    if sp:   # the harm time of an unknown loss plus the time the arrival needs to reach our nearest unit
        window = min(float(RC.REACH_ZERO_S), window + float(a.get("dist") or 0) / sp)
    board = getattr(tac, "board", None) or {}
    cm = tac.__dict__.get("_cmd5")
    cands = []
    for u in tac.own(st):
        if tac.is_general(u) or not UQ.alive(u) or u.get("kind") == "ship" or u["id"] in used:
            continue
        rider = UQ.is_cav(tac, u)
        if not rider and tac.db.role_of(u) not in MELEE_FOOT:
            continue
        if NR.touching(u, foes) or (cm is not None and CH.CMD5A_ON and CH.lendable(tac, st, u, board, cm, now)):
            continue
        near = min(attackers, key=lambda e: _d(u, e))
        if not LK.may_side(tac, st, u, near):
            continue
        eta = FC.eta(tac, u, near, foes)
        if eta is not None and eta <= window:
            cands.append((eta, u, "rider" if rider else "foot"))
    cands.sort(key=lambda c: (c[0], c[1]["id"]))
    need, have, out = bar * max(1e-6, _power(tac, attackers)), 0.0, []
    for c in cands:
        out.append(c)
        have += _power(tac, [c[1]])
        if have >= need:
            return out
    return []


def arrivals(tac, st, foes, used, now, m):
    """Foot groups of this tick that meet an arrival (riders are offered to the ARB5 rider owner). Only an arrival the
    own reach power beats by the KU1 bar of the goal (twai_judge threshold "line") and that is near: within
    ARRIVE_APART_M of an own unit, or behind or beside our line. Never a unit of the loans or the lines it must keep."""
    out, by = [], st.get("by_id") or {}
    KU = _mod("twai_judge")
    bar = KU.threshold(tac, "line")
    RA = _mod("twai_cmdarrive")
    for a in (getattr(tac, "board", None) or {}).get("arrival") or ():
        if a.get("ratio") is None or a["ratio"] < bar or bar == float("inf"):
            continue
        if a.get("why") == "apart" and (a.get("dist") or 0) > RA.ARRIVE_APART_M:
            continue
        attackers = [by[e] for e in a.get("units") or () if _alive_foe(by.get(e))]
        if not attackers:
            continue
        hs = arrival_helpers(tac, st, foes, used, a, attackers, now, bar)
        riders = [u["id"] for _, u, k in hs if k == "rider"]
        for eta, u, kind in hs:
            tgt = next((x for x in attackers if x["id"] == m["tgt"].get(u["id"])), None) \
                or min(attackers, key=lambda e: _d(u, e))
            m["tgt"][u["id"]] = tgt["id"]
            grp = {"name": NAME_ARR % u["id"], "units": [u["id"]], "task": "attack", "target": tgt["id"], "run": True,
                   "on_target_lost": "halt"}
            if kind == "rider":
                AR.offer(tac, u["id"], SRC, grp, "cover", tgt["id"], now, riders)
            else:
                used.add(u["id"])
                tac.notes[u["id"]] = "CMD1 fix: meets arrival %s (%s)" % (a["id"], tgt["id"])
                out.append(grp)
        sig = (a["id"], tuple(sorted(u["id"] for _, u, _k in hs)))
        if hs and m["said"].get(a["id"]) != sig:
            m["said"][a["id"]] = sig
            tac.log("CMD3 fix: arrival %s (%d units, %d m, power %d) met by %s (own reach %d, bar %.2f)" % (
                a["id"], len(attackers), a.get("dist") or 0, a.get("power") or 0,
                ", ".join("%s %s %.0f s" % (u["id"], k, eta) for eta, u, k in hs), a.get("reach_power") or 0, bar))
    return out


def groups(tac, st, foes, used):
    """twai_genescape.help_groups hook: the foot groups of this tick, the rider offers written. Never raises."""
    if not CMD3G_ON:
        return []
    m = None
    try:
        now = st["tick"]
        m = _mem(tac, now)
        out, by = [], st.get("by_id") or {}
        for req in requests(tac, st, now, m):
            g = by.get(req["unit"])
            attackers = [by[e] for e in req["enemies"] if _alive_foe(by.get(e))]
            if g is None or not attackers:
                continue
            gen = tac.is_general(g)
            word, name = ("general", NAME) if gen else ("unit", NAME_UNIT)
            hs = helpers(tac, st, foes, used, req, g, attackers, now)
            riders = [u["id"] for _, u, k in hs if k == "rider"]
            for eta, u, kind in hs:
                tgt = next((a for a in attackers if a["id"] == m["tgt"].get(u["id"])), None) \
                    or min(attackers, key=lambda e: _d(u, e))   # one target per helper while it stays an attacker
                m["tgt"][u["id"]] = tgt["id"]
                grp = {"name": name % u["id"], "units": [u["id"]], "task": "attack", "target": tgt["id"], "run": True,
                       "on_target_lost": "halt"}
                if kind == "rider":
                    AR.offer(tac, u["id"], SRC, grp, "cover", tgt["id"], now, riders)
                else:
                    used.add(u["id"])
                    tac.notes[u["id"]] = "CMD3 fix: covers the %s %s against %s" % (word, g["id"], tgt["id"])
                    out.append(grp)
            sig = (g["id"], tuple(sorted(u["id"] for _, u, _k in hs)))
            if hs and m["said"].get(g["id"]) != sig:
                m["said"][g["id"]] = sig
                KU = _mod("twai_judge")
                tac.log("CMD3 fix: %s %s under attack (%s, %s): helpers %s (KU1 rider_rider T %.2f, not CS1 %.1f)" % (
                    word, g["id"], ",".join(a["id"] for a in attackers), req["src"],
                    ", ".join("%s %s %.0f s" % (u["id"], k, eta) for eta, u, k in hs),
                    KU.threshold(tac, "rider_rider"), _mod("twai_cavsweep").CS1_SOLO_R))
        out += _mod("twai_cavspears").groups(tac, st, foes, used, now)   # CS1 fix 16.12.: free spears support the rider fight
        if CMD1A_MEET_ON:
            out += arrivals(tac, st, foes, used, now, m)   # CMD1 fix 15.12.: the free units meet an arrival they can beat
        return out
    except Exception as ex:  # noqa: BLE001
        _err(tac, m, ex)
        return []
