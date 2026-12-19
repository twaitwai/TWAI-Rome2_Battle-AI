"""twai_anchorpace.py - AP1: the line anchor waits when it is more than AP1_LEAD_M ahead of the line (2026-11-22).

Why: game test 20261122_133832, owner: "in both battles the spears ran ahead of the whole army". In the advance phase
Tactician.update_phase moved the anchor ADVANCE_STEP 40 m every STEP_MAX_WAIT 20 s even when the line was not formed
(2 m/s against the block's 1.1 m/s). CO1 logged "would be 74 s ahead" rising to "188 s". Every slot built on the
anchor (missile slot anchor + 35 m, line 2 anchor - 50 m, the MS1 escort place) lay ahead with it.

Rule: no anchor step while the anchor lies more than AP1_LEAD_M ahead (along fwd) of the line reference. Reference:
CO1's reference unit, the rearmost line 1 foot unit (no cavalry, no missile foot, not routing, not withdrawn) that CO1's
stuck rule does not leave out (tac._co1["stuck"], fix 21.11.), nor GATHER1b's late part that has not joined the main
army yet (twai_gather.apart, GT-ATT-1812). No reference (no line 1 foot unit): the old rule.
A held anchor still turns its facing to the enemy (update_phase does that with step 0). After AP1_MAX_HOLD_S of
holding the anchor steps once anyway (safety: a reference that never arrives must not stop the advance).
A Claude plan anchor (set_plan) is never changed: AP1 only shortens the step. Field battles only (twai_linekeep.gate:
no siege, not the deployment, not hopeless). Never raises: on an error the step stays as it was.
Log once per hold: "AP1: anchor 62 m ahead of the line (reference A1.3): waits for the line".
Hook: twai_tactics.Tactician.update_phase right after `step = min(ADVANCE_STEP, ahead - ADVANCE_STOP)`.
The module gets tac as an argument (no import of twai_tactics at load time: no cycle).
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import twai_linekeep as LK

AP1_ON = True            # owner: new switches on; False = the engine exactly as before
AP1_LEAD_M = 40.0        # guessed: the anchor waits while it is more than this ahead of the line reference
AP1_MAX_HOLD_S = 60      # guessed: after this long a held anchor steps once anyway (no endless hold)
AP1_GAP_S = 30           # no step check for longer than this (STEP_MAX_WAIT 20 s plus slack): the old hold is over


from twai_linekeep import is_missile_unit as _missile   # P2b T05 M1


def line_ref(tac, st):
    """(progress along fwd, uid) of the line reference, or None without a line 1 foot unit. See the module text.
    Also used by ML1 (twai_escortleash) as the front of the own line."""
    fwd = LK.axes(tac)[0]
    wd = getattr(tac, "withdrawn", None) or ()
    ref = [u for u in tac.with_role(st, "line1") if LK.foot(tac, u) and not _missile(tac, u)
           and not TRIP.rt(u, "T01-008", "twai_anchorpace.line_ref") and u["id"] not in wd]
    if not ref:
        return None
    stuck = set((tac.__dict__.get("_co1") or {}).get("stuck") or ())
    stuck |= LK._mod("twai_gather").apart(tac, st)   # GATHER1b (own switch): a late part far away is no reference
    base = [u for u in ref if u["id"] not in stuck] or ref
    u = min(base, key=lambda a: (LK.dot(LK.p_(a), fwd), a["id"]))
    return LK.dot(LK.p_(u), fwd), u["id"]


def limit(tac, st, step):
    """The anchor step for this update_phase call: 0 while the anchor is too far ahead of the line, else step."""
    if not AP1_ON:
        return step
    try:
        return _limit(tac, st, step)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "AP1", e)
        return step


def _limit(tac, st, step):
    if not LK.gate(tac, st) or tac.anchor is None:
        return step
    now = st.get("tick") or 0
    m = LK.memory(tac, "_ap1")
    if m.get("tick") is not None and now < m["tick"]:   # a new battle
        m.clear()
    if now - (m.get("tick") if m.get("tick") is not None else now) > AP1_GAP_S:
        m["since"] = None   # no step check for a while (phase change): a new hold starts
    m["tick"] = now
    ref = line_ref(tac, st)
    if ref is None:
        m["since"] = None
        return step
    fwd = LK.axes(tac)[0]
    lead = LK.dot(tac.anchor, fwd) - ref[0]
    if lead <= AP1_LEAD_M:
        m["since"] = None
        return step
    if m.get("since") is None:
        m["since"] = now
        tac.log("AP1: anchor %d m ahead of the line (reference %s): waits for the line" % (round(lead), ref[1]))
    if now - m["since"] >= AP1_MAX_HOLD_S:
        m["since"] = None
        tac.log("AP1: anchor held %d s, %d m ahead of the line (reference %s): steps anyway" % (
            AP1_MAX_HOLD_S, round(lead), ref[1]))
        return step
    return 0.0
