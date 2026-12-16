"""twai_vilcmd.py - VIL3 (owner go 06.12.): the commander, the cavalry leader and the force checks also run in
settlements (villages without walls).

Why: a village battle (campaign battle type settlement_unfortified; the campaign also says pb.seige_battle=true, so
battle_kind gives kind "siege") has no walled city model, so Tactician.step plays the field step plus the VIL1 groups
(twai_village). But the command family's field gate (twai_command.field through twai_engineposture.is_field, whose
NOT_FIELD holds "siege") was false in every village: no CMD1 board, no CMD2 goal, no leaders (CMD5 to CMD9), no cavalry
leader (CMD4 "cavalry group dissolved (no field step)"), no CH1 rider hold and no PS1 posture. VIL1's rider orders had
no force check at all (player report 0.1.5 "kamikaze attacks with its cavalry during sieges"; SCV1 fixed the walled
attack, this is the village side).

Parts:
  on(tac)       the village gate: switch on, kind "siege", twai_village.village (battle type settlement_unfortified,
                side known, no sally, no walled siege mode) and no walled city model in tac.city. A walled siege (also
                one whose city map was discarded: battle type settlement_standard), a sally, a fort battle and every
                field kind: False (their gates as before). Logs "VIL3: ..." once per battle.
  field(tac)    the command family's field gate: twai_engineposture.is_field or on(tac). Used by twai_command.field
                (CMD1 board, CMD2 goal, CMD4 to CMD9 leaders), twai_cavhold.field (CH1, CS1, IR1, LURE1, and CMD4 with it)
                and twai_engineposture.posture (PS1). Every other is_field user stays as before: DW1 keep away (it runs
                before VIL1 in the step and would take the village units), DA1, SW1 (it would halt a spear gap holder
                that fights at its gap), FR, the stand-off, under fire, TR1 and the start plan gate.
  holds(tac, uid, writer, now)  CMD8a holding (twai_cmdroute.holder, leader "village"): a unit in a VIL1 foot group
                (gap holder, missiles behind a gap, reserve, gap attack) with a live VIL1 claim is held like a
                formation member, so GN1, EL2, H2, H2b, PK1, GEN3, SPG1 and the hammer's hunt leave it. Not held:
                VIL1 riders (the force check below and the cavalry leader judge them), the general, PT1 (Claude's plan
                tasks keep priority as before).
  stays(tac, uid, now)  twai_forecast.really (PT1b): a joiner in any VIL1 group (the general at the centre, waiting
                riders and reserve too) does not come; the caller's mates still count.
  rider_go(tac, st, u, e, foes)  the force check before a VIL1 rider attack (defence: an enemy that broke into the
                ring; attack: an enemy that fights our gap foot), SCV1's rule: the mates are the own foot that pins e
                (within VIL3_PIN_M) and the own riders already striking it (within VIL3_MATE_M of e);
                twai_forecast.decide (FC_GO_R 1.2 together, FC_ALONE_R 2.0 for a lone rider: riders do not ride ahead
                alone). A rider in contact with e keeps its fight (never pulled out of melee); a go is kept for the same
                target while it lives (no turn back on the way). No go: VIL1's own fallback (the wait point between
                centre and main gap, the lurk point outside another gap). One decision per tick, rider and target.
Not changed: walled sieges (twai_siege, SCV1), FORT1 (its attack reuses VIL1's rider code, on(tac) is False there).
Switch VIL3_ON (default False since the proxy comparison, Nachtrag_VIL3) False: on False, field = is_field, holds None,
stays None, rider_go True (today's orders). Never raises
("VIL3 error: ..." once). State tac._vil3. No import of twai_tactics.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

import twai_engineposture as EP

VIL3_ON = True          # owner 07.12.: on by default ("switch it on if it works as is"); was off since the proxy village sim,
                        # 8 seeds, own/enemy lost off/on: B defence with riders 7393/7743 and 1879/1813, D attack with riders
                        # 5159/5343 and 5124/4055 (Nachtrag_VIL3)
KU_VIL3_ON = True       # KU1 fix 15.12.: the force check's forecast (who VIL3) uses the KU1 bar of the goal (twai_judge); False = FC bars
VIL3_PIN_M = 30.0       # own foot this near an enemy pins it (SCV1: twai_streets.SN_CONTACT_M)
VIL3_MATE_M = 120.0     # own riders striking the same enemy this near to it count as mates (SCV1_MATE_M)
VIL3_KEEP_S = 2         # a go is kept while VIL1 gave the same strike in the last this many steps
VIL3_SAY_S = 20         # a repeated "waits" line at most this often per rider and target (SCV1_LOG_S)
NOT_HELD = ("riders ", "general ")   # VIL1 claim reasons that CMD8a does not hold (riders: force check; the general)
FREE_WRITERS = ("PT1",)              # Claude's plan tasks keep priority over a VIL1 group (as before VIL3)


from twai_unitq import mod_get as _mod


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d
from twai_unitq import err_mem as _err_mem   # P2b B err


def _mem(tac):
    m = tac.__dict__.get("_vil3")
    if not isinstance(m, dict):
        m = tac.__dict__["_vil3"] = {"said": {}, "go": {}, "tick": {}, "err": False}
    return m


def _err(tac, e):
    _err_mem(tac, _mem(tac), "VIL3 error: %s: %s (as before VIL3)", e)


# ---------------------------------------------------------------- 1. the village gate

def on(tac):
    """True in a village battle without walls (see the module text). Never raises."""
    if not VIL3_ON:
        return False
    try:
        b = getattr(tac, "battle", None) or {}
        if b.get("kind") not in ("siege", "settlement"):   # owner 12.12.: a village is a village, kind siege or settlement
            return False
        c = getattr(tac, "city", None)
        if c is not None and getattr(c, "walled", False):
            return False
        if not _mod("twai_village").village(tac):
            return False
        m = _mem(tac)
        if "on" not in m["said"]:
            m["said"]["on"] = 0
            tac.log("VIL3: village battle (%s, kind %s, no wall): the commander board, goals, leaders, the cavalry "
                    "leader, CH1 and PS1 run as in a field battle; VIL1 groups keep priority, VIL1 riders strike only "
                    "after the force check" % (b.get("battle_type") or "?", b.get("kind")))
        return True
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False


def field(tac):
    """The command family's field gate: a field-like battle (twai_engineposture.is_field) or a village (on)."""
    return bool(EP.is_field(tac)) or on(tac)


# ---------------------------------------------------------------- 2. VIL1 foot groups are held (CMD8a)

def holds(tac, uid, writer, now):
    """twai_cmdroute.holder: why uid is held by its VIL1 foot group ("VIL1 hold North gap A1.2"), else None."""
    if not on(tac) or writer in FREE_WRITERS or uid is None:
        return None
    try:
        V = _mod("twai_village")
        c = _mod("twai_arbclaim").claim_of(tac, uid, now)
        if not c or c.get("src") != V.SRC:
            return None
        why = str(c.get("why") or "")
        if why.startswith(NOT_HELD):
            return None
        return "VIL1 " + why
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def stays(tac, uid, now):
    """twai_forecast.really (PT1b, joiners): why own unit uid does not come to a fight in a village: its VIL1 group
    keeps it (any VIL1 group, the general at the centre and waiting riders too), else None. Mates stay counted."""
    if not on(tac):
        return None
    try:
        c = _mod("twai_arbclaim").claim_of(tac, uid, now)
        if c and c.get("src") == _mod("twai_village").SRC:
            return "held VIL1 " + str(c.get("why") or "")
        return None
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


# ---------------------------------------------------------------- 3. the rider force check (SCV1 rule)

from twai_unitq import contact_m as _contact   # P2b T07 M1


def _pinners(tac, st, e):
    """Ids of own foot (kind inf, not routing, as SCV1's _foot) within VIL3_PIN_M of e: they pin it."""
    return {o["id"] for o in tac.own(st) if o.get("kind") == "inf" and not TRIP.rt(o, "T01-585", "twai_vilcmd._pinners")
            and _d(_p(o), _p(e)) <= VIL3_PIN_M}


def rider_go(tac, st, u, e, foes):
    """True: VIL1 rider u may strike e (see the module text). False: it takes VIL1's wait or lurk point."""
    if not on(tac):
        return True
    try:
        now, uid = st.get("tick") or 0, u["id"]
        m = _mem(tac)
        if _d(_p(u), _p(e)) <= _contact() * 1.4:   # in contact (VIL1's own fight distance): keeps its fight
            m["go"][uid] = (e["id"], now)
            return True
        keep = _mod("twai_gamespeed").window(tac, VIL3_KEEP_S, now)   # SPD1: the last VIL3_KEEP_S Python steps
        old = m["go"].get(uid)
        KU = _mod("twai_judge")   # KU1 fix 15.12.: a kept go is judged again after KU1_REJUDGE_S (the stamp below is not refreshed)
        jd = m.setdefault("jd", {}).get(uid)
        fresh = not KU.is_live(_mod("twai_forecast").KU_FC_ON and KU_VIL3_ON) or (
            jd is not None and jd[0] == e["id"] and 0 <= now - jd[1] < KU.KU1_REJUDGE_S)
        if old is not None and old[0] == e["id"] and 0 <= now - old[1] <= keep and fresh:   # a go on its way: kept
            if _mod("twai_scvspear").rider_no(tac, st, u, e, foes):   # SCV1 fix 15.12.: not through refused spears
                m["go"].pop(uid, None)
                return False
            m["go"][uid] = (e["id"], now)
            return True
        key = (uid, e["id"])
        got = m["tick"].get(key)
        if got is not None and got[0] == now:
            return got[1]
        m["tick"] = {k: v for k, v in m["tick"].items() if v[0] == now}
        rid = {x for x, t in m["go"].items() if t[0] == e["id"] and x != uid and 0 <= now - t[1] <= keep}
        mates = _pinners(tac, st, e) | {o["id"] for o in tac.own(st) if o["id"] in rid
                                        and _d(_p(o), _p(e)) <= VIL3_MATE_M}
        go, r = _mod("twai_forecast").decide(tac, st, u, e, foes, tac.own(st), mates=tuple(sorted(mates)),
                                             who="VIL3")
        lane = bool(go) and _mod("twai_scvspear").rider_no(tac, st, u, e, foes)   # SCV1 fix 15.12.: a spear on the ride line
        go = bool(go) and not lane
        m["tick"][key] = (now, bool(go))
        if go:
            m["go"][uid] = (e["id"], now)
            m["jd"][uid] = (e["id"], now)
            return True
        m["go"].pop(uid, None)
        if lane:   # twai_scvspear said why (its own line)
            return False
        last = m["said"].get(key)
        if last is None or now - last >= VIL3_SAY_S:
            m["said"][key] = now
            FC, KU = _mod("twai_forecast"), _mod("twai_judge")
            lv = KU.is_live(FC.KU_FC_ON and KU_VIL3_ON)   # KU1: the bars in the line are the live ones
            tac.log("VIL3: %s does not strike %s: force check ratio %.1f (alone %.1f, together %.1f needed; pinned by "
                    "%s), waits" % (uid, e["id"], r, KU.threshold(tac, "lone") if lv else FC.FC_ALONE_R,
                                    KU.threshold(tac, "rider_foot") if lv else FC.FC_GO_R,
                                    ", ".join(sorted(_pinners(tac, st, e))) or "nobody"))
        return False
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return True
