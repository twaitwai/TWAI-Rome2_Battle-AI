"""twai_retreat.py - RW1 (owner 12.11.): a unit leaves the field only with the withdraw order (white flag), never
by walking away. Session 20261112_154020 (settlement defence, hold profile from 15:51:40): Claude's move directives
marched the general and the slingers away from the fight (trace 15:51:51 A1.1 to (60, 375), 15:52:35 A1.8 to
(-55, 445)) and the endgame mode walked the general to the flee point (15:54:34-15:55:24). No withdraw was sent.

Rules:
  1. Claude's directive "withdraw": in a hold profile (settlement / city defence, twai_giveup) it is refused, the units
     fight on; otherwise the unit withdraws (tac.withdrawn, the enforced group of twai_withdraw).
  2. Safety net: a "move" directive while the battle state is critical or lost (or the battle is hopeless) whose target
     lies more than RW_AWAY_M farther from the nearest enemy than the unit stands now is a retreat request and is
     handled like 1. All other moves stay moves.
  3. Withdraws requested here are emitted every tick by withdrawn_groups (right after the directives, before the siege
     branch), also outside the hopeless mode.
  4. Endgame mode of the general: "flight" = withdraw (hold: no group, he fights on like every unit); without a target
     he stays RW_COVER_M behind his own nearest units, never at the flee point or the map edge.
  5. The general alone (general_withdraw) never withdraws in a hold profile.
  6. Prompt text: leaving the field only with the withdraw action; hold = the units fight on.
Kept (tactical, not leaving the field): R2 ride of missile cavalry, general escape 30 m, relief retreat, keep_range,
disengage. Hooks: twai_tactics (BATTLEPLAN_SCHEMA, set_directives, step, endgame_group, general_withdraw),
twai_startplan (schema, build_system_prompt), twai_general2.build_system_prompt. No import of twai_tactics.
GW1 (21.11., twai_genstay): in a field battle not lost the general's step back (rule 2) stays a move.
WD3 (25.11., twai_whiteflag): rule 2 only in a lost battle or for a breaking unit, never for LR1/LV6 moves or a
target behind the own line.
RW1g (21.12., twai_rwsiege): in a siege or settlement attack the general never withdraws alone, with the army only outside
the walls and off every capture point; Claude's withdraw there gets a plausibility check like the field's."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math

import twai_genclaude as GC   # GW3: Claude's withdraw of the general only as the last resort
import twai_genstay as GW   # GW1: the general's step back in a battle not lost stays a move
import twai_giveup as GU
import twai_whiteflag as WD   # WD3: no white flag from evade moves while the battle is not lost
import twai_rwsiege as RWS   # RW1g (owner 21.12.): the general of a siege or settlement attack, Claude's withdraw there

RETREAT_WD_ON = True     # owner 12.11.: built ON for his game test
RW_AWAY_M = 60.0         # a move whose target is this much farther from the nearest enemy = a retreat request
RW_LEVELS = ("critical", "lost")   # battle states in which such a move is a retreat request
RW_COVER_M = 45.0        # endgame without a target: this far behind the centre of the nearest own units
RW_COVER_N = 3           # ... of at most this many own units nearest to the general
RW_MARGIN_M = 50.0       # the cover spot stays this far inside the map

CLAUDE_WD_BAL = 50.0     # owner 08.12.: near our rules, not the same: Claude's withdraw in a field battle needs the own stat
CLAUDE_WD_LOSS = 30.0    # balance at or below this AND own losses (GU1 own_losses, routing half) at or above this, or
#                          one of TWAI's own lost rules true (tac.hopeless, verdict lost); else refused, the unit fights on

ACTION = "withdraw"
HOLD_NOTE = "hold (settlement or city defence): units fight on, nobody leaves the field"
PROMPT_NOTE = ("LEAVING THE FIELD: a unit leaves the field only with the withdraw action (white flag: directive action "
               "\"withdraw\", the game takes it off the field alive). Never march a unit away from the enemy with move "
               "directives to leave; in a lost battle a move away from the enemy is treated as withdraw. In "
               "settlement or city defence (hold) units fight on and do not withdraw: withdraw is refused there.")
PROMPT_SWAP = (   # twai_general2.INSTRUCTIONS: old text -> RW1 text
    ("low = withdraw towards the own side away from enemies and the map edges",
     "low = he leaves the field with the withdraw action (white flag; in a hold battle he fights on like every unit)"),
    ("Never send him into a map corner; give move directives only\nwhen you see a better escape route.",
     "Never send him into a map corner and never walk him away with\nmove directives."),
    ("move to x,z, hold,\n  release_to_engine",
     "move to x,z, hold,\n  withdraw (the unit leaves the field, white flag; refused in a hold battle), release_to_engine"),
    ("pull a unit out of a lost fight",
     "take a unit off the field with withdraw when its fight is lost (not in a hold battle)"),
)


from twai_unitq import xz_pos as _p


from twai_unitq import dist_pt as _d


def no_leave(tac):
    """True: the hold profile is active (switch on): nobody leaves the field, the general included."""
    return bool(RETREAT_WD_ON and GU.hold_profile(tac))


def claude_wd_refused(tac, st):
    """Owner 08.12.: refusal text for Claude's withdraw action in a field battle (RW1: Claude's withdraw refused: balance X,
    losses Y %), None when it may run: not a field profile (settlement, city, naval: unchanged), TWAI's own lost rules
    true, or balance and losses at the CLAUDE_WD numbers. Never raises (None)."""
    try:
        gsw = RWS.applies(tac)   # RW1g: siege or settlement attack: the check runs there too
        if (GU.profile(tac).get("kind") != "field" and not gsw) or getattr(tac, "hopeless", False):
            return None
        v = tac.verdict
        TRIP.check("T03-R3", "verdict.level lost but verdict.lost false", lambda: getattr(v, "level", None) == "lost" and not getattr(v, "lost", False), tac)
        if getattr(v, "lost", False) or getattr(v, "level", None) == "lost":
            return None
        why = RWS.facts(tac, st) if gsw else None   # RW1g: own foot inside, gate open, point held, power
        if why:
            return "RW1: Claude's withdraw refused: %s (siege or settlement attack)" % why
        ind = v.ind or v.measure(tac, st)
        bal, loss = ind["balance"], GU.own_losses(ind)
        if bal <= CLAUDE_WD_BAL and loss >= CLAUDE_WD_LOSS:
            return None
        return "RW1: Claude's withdraw refused: balance %.0f, losses %.0f %%" % (bal, loss)
    except Exception:  # noqa: BLE001
        return None


def level(tac):
    v = getattr(tac, "verdict", None)
    return getattr(v, "level", None)


def nearest_foe_m(p, foes):
    return min((_d(p, _p(e)) for e in foes), default=None)


def is_retreat(tac, u, d, foes):
    """2: a move directive in a critical or lost battle (or hopeless) that takes the unit RW_AWAY_M farther away from the
    nearest enemy."""
    if d.get("action") != "move" or d.get("x") is None or d.get("z") is None or not foes:
        return False
    if not (level(tac) in RW_LEVELS or getattr(tac, "hopeless", False)):
        return False
    now = nearest_foe_m(_p(u), foes)
    to = nearest_foe_m((float(d["x"]), float(d["z"])), foes)
    return to - now > RW_AWAY_M


def request(tac, u, why):
    """The unit withdraws from the field (bridge cap withdraw). False without the cap (it fights on)."""
    if not tac.cap("withdraw"):
        return False
    uid = u["id"]
    tac.directives.pop(uid, None)
    tac.directive_queue.pop(uid, None)
    if not hasattr(tac, "rw_why"):
        tac.rw_why = {}
    tac.rw_why[uid] = why
    if uid not in tac.withdrawn:
        tac.withdrawn.add(uid)
        tac.log("Withdraw: %s leaves the battlefield (%s, white flag)" % (uid, why))
    return True


def _refuse(tac, warn, msg):
    """P2b T02 M3: a refused Claude directive: warning line for Claude and the log line."""
    warn.append("Directive refused: " + msg)
    tac.log("Directive from Claude refused: " + msg)


def directives(tac, items, st, warn):
    """Hook Tactician.set_directives: withdraw directives and retreat moves are handled here (hold: refused, else
    withdraw); returns the other directives for the old code."""
    if not RETREAT_WD_ON:
        return items
    own = {u["id"]: u for u in tac.own(st)}
    foes = tac.foes(st)
    keep = []
    batch = {d.get("unit") for d in items if d.get("action") == ACTION}   # RW1g: the army's withdraw orders of this batch
    for d in items:
        uid = d.get("unit")
        u = own.get(uid)
        if d.get("action") == ACTION:
            if u is None:
                warn.append("Directive discarded (not an own fighting unit): %s" % d)
                continue
            why, said = "Claude: withdraw", "withdraw"
        elif u is not None and is_retreat(tac, u, d, foes) \
                and not GW.keeps_move(tac, u, d, list(own.values()), foes)                 and not WD.keeps_move(tac, u, d, list(own.values()), foes):   # GW1 general step back, WD3: stays a move
            why = "Claude: move %.0f m farther from the enemy, battle %s" % (
                nearest_foe_m((float(d["x"]), float(d["z"])), foes) - nearest_foe_m(_p(u), foes),
                level(tac) if level(tac) in RW_LEVELS else "hopeless")
            said = "move to (%.0f, %.0f) away from the enemy" % (d["x"], d["z"])
        else:
            keep.append(d)
            continue
        if d.get("action") == ACTION and RETREAT_WD_ON:
            plaus = claude_wd_refused(tac, st)   # owner 08.12.: plausibility check near TWAI's rules
            if plaus:
                warn.append("Directive refused: %s withdraw: not plausible, %s" % (
                    uid, plaus.split("refused: ", 1)[-1] if RWS.applies(tac) else "balance and losses too good"))
                tac.log(plaus)
                continue
        no = GC.withdraw_refused(tac, st, u, foes) if d.get("action") == ACTION else None   # GW3: a way to save the general exists, no withdraw
        if no:
            warn.append("Directive refused: %s: %s" % (uid, no))
            continue
        gs = RWS.gen_stays(tac, st, u, RWS.army_going(tac, st, u, batch) if RWS.applies(tac) else True)   # RW1g
        if gs:
            warn.append("Directive refused: %s %s: %s" % (uid, said, gs))
            continue
        if no_leave(tac):
            _refuse(tac, warn, "%s %s refused: %s" % (uid, said, HOLD_NOTE))
            continue
        if not request(tac, u, why):
            _refuse(tac, warn, "%s %s refused: the bridge has no withdraw call, the unit fights on" % (uid, said))
            continue
        if d.get("action") != ACTION:
            warn.append("Directive %s %s is a retreat: %s withdraws from the field instead (white flag)" % (uid, said, uid))
    return keep


def withdrawn_groups(tac, st, foes, used):
    """Hook Tactician.step (after directive_groups): the withdraw group for every unit whose withdraw was requested here
    (Claude, endgame flight), every tick, also outside the hopeless mode."""
    if not RETREAT_WD_ON:
        return []
    RWS.revoke(tac, st)   # RW1g: a withdrawn general inside the walls or on a capture point is taken back (no WF1 rout)
    out = []
    for uid, why in sorted((getattr(tac, "rw_why", None) or {}).items()):
        u = st["by_id"].get(uid)
        if u is None or u.get("side") != "A" or u["men"] <= 0 or uid in used:
            continue
        if uid not in tac.withdrawn:
            TRIP.note("T02-R6", "rw_why unit not in withdrawn", tac)
            continue
        out.append(tac.wd_group(st, u, foes, why))
        used.add(uid)
    return out


def endgame_flight(tac, st, g, foes):
    """Hook Tactician.endgame_group, mode flight: hold = None (he fights on like every unit), else the withdraw group;
    without the bridge cap None as well (no walk to the flee point)."""
    if no_leave(tac):
        tac.notes[g["id"]] = "Endgame mode: hold battle, the general fights on"
        return None
    gs = RWS.gen_stays(tac, st, g, RWS.army_going(tac, st, g) if RWS.applies(tac) else True)   # RW1g
    if gs:
        tac.notes[g["id"]] = "Endgame mode: the general stays (%s)" % gs
        return None
    if not request(tac, g, "endgame mode: flight"):
        return None
    return tac.wd_group(st, g, foes, "endgame mode: flight")


def cover_spot(tac, st, g, foes):
    """RW_COVER_M behind the centre of the RW_COVER_N own fighting units nearest to the general, away from the enemy
    (or back along the own forward axis). None without own fighting units."""
    own = [u for u in tac.own(st) if u["id"] != g["id"]]
    if not own:
        return None, []
    near = sorted(own, key=lambda u: _d(_p(u), _p(g)))[:RW_COVER_N]
    c = (sum(u["x"] for u in near) / len(near), sum(u["z"] for u in near) / len(near))
    if foes:
        fc = (sum(e["x"] for e in foes) / len(foes), sum(e["z"] for e in foes) / len(foes))
        v = (c[0] - fc[0], c[1] - fc[1])
    else:
        v = (0.0, 0.0)
    n = math.hypot(v[0], v[1])
    if n < 1.0:
        fwd = tac.axes()[0]
        v, n = (-fwd[0], -fwd[1]), math.hypot(fwd[0], fwd[1]) or 1.0
    p = (c[0] + v[0] / n * RW_COVER_M, c[1] + v[1] / n * RW_COVER_M)
    return tac.clamp_to_map(p, RW_MARGIN_M), near


def endgame_cover(tac, st, g, foes):
    """Hook Tactician.endgame_group, no target (cautious, strike): behind the own nearest units; None without own units
    (the general's usual reflexes)."""
    p, near = cover_spot(tac, st, g, foes)
    if p is None:
        return None
    p = __import__("twai_exitpoint").path_st(tac, st, g, p, "RW1")   # ARB7c: the shared way to the cover spot
    tac.notes[g["id"]] = "Endgame mode: general stays behind his own line (%s) at (%.0f, %.0f)" % (
        ", ".join(u["id"] for u in near), p[0], p[1])
    return {"name": "General endgame cover", "units": [g["id"]], "task": "move", "to": list(p), "shape": "free",
            "positions": [{"unit": g["id"], "x": p[0], "z": p[1]}], "run": True}


def adapt_schema(s):
    """Hook twai_startplan.schema: the directive action withdraw only with the switch on."""
    try:
        e = s["properties"]["directives"]["items"]["properties"]["action"]["enum"]
    except (KeyError, TypeError):
        return s
    if RETREAT_WD_ON and ACTION not in e:
        e.append(ACTION)
    elif not RETREAT_WD_ON and ACTION in e:
        e.remove(ACTION)
    return s


def adapt_prompt(text):
    """Hook build_system_prompt (twai_general2, twai_startplan): old leave-the-field texts replaced, PROMPT_NOTE
    appended. Switch off: unchanged."""
    if not RETREAT_WD_ON or not text or PROMPT_NOTE in text:
        return text
    for old, new in PROMPT_SWAP:
        text = text.replace(old, new)
    return text.rstrip("\n") + "\n\n" + PROMPT_NOTE + "\n"
