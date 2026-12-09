"""twai_blockhold.py: SB1 (owner 18.11.), in the siege defence a street blockade holds against a clear enemy superiority
instead of leaving to rescue another own unit.
- Blockade: the groups of twai_rearguard.blockades (gate block, passage holder, square, fall back line; RG1).
- Rescue: a blockade unit would attack an enemy that is in contact (tac.contacts) with another own unit (the rescued
  unit, nearest to the enemy). Not a rescue (old behaviour): the enemy fights nobody else, or the blockade unit itself.
- Rule: enemy power within SB1_NEAR_M of any blockade unit >= SB1_RATIO x (power of the blockade units + power of the
  rescued unit): the blockade unit holds. Blockade units = the RG1 group of the mover without the rescued unit. Below the
  ratio: everything as before. Power = twai_forecast.power (tac.power: cost x men share), the measure of GN1/F5.
- Hooks (twai_tactics.py, behind SB1_ON): Tactician.directive_groups, attack branch after siege_directive_check (Claude's
  attack directive is skipped for this tick, the directive stays; siege_step gives the role order, so SN3b has no Claude
  group to keep over the fall back); Tactician.siege_step, react branch of the square role (the enemy drops out of the
  candidates).
- One log line per episode (mover, rescued unit); an episode ends SB1_CLEAR_S after the last hold. Never raises.
- SB1 fix 09.12. (owner decision 09.12.): also in the village defence (switch SB1_VIL_ON). The village blockades are the
  VIL1 gap holders, or the VIL4e square entry holders (twai_vilcity roles, RG1's blockades); holds() lends the village
  model (twai_vilcity.scope); hook: Tactician.directive_groups, attack branch outside the walled siege (Claude's attack
  directive on a village holder)."""
import twai_forecast as FC
import twai_rearguard as RG
import twai_vilcity as VC   # SB1 fix 09.12.: the village defence

SB1_ON = True                 # switch SB1 (owner 18.11.: new switches default ON)
SB1_VIL_ON = True             # SB1 fix 09.12.: a village blockade (VIL1 gap or VIL4e entry holder) holds too
SB1_RATIO = 1.5               # owner 18.11.: enemy power near the blockade >= this x (blockade + rescued unit): it holds
SB1_NEAR_M = RG.RG_REAR_M     # "near the blockade": RG1's radius of an enemy near a blockade unit (80 m)
SB1_CLEAR_S = RG.RG_CLEAR_S   # an episode ends this long after the last hold (RG1's episode end, 8 s)
LBL = "SB1: "

_d = lambda a, b: ((a["x"] - b["x"]) ** 2 + (a["z"] - b["z"]) ** 2) ** 0.5   # noqa: E731


def _mem(tac):
    if getattr(tac, "_sb1", None) is None:
        tac._sb1 = {"ep": {}, "bl": None, "err": False}
    return tac._sb1


def over(enemy, own):
    """True: the enemy has the clear superiority of the rule (enemy >= SB1_RATIO x own)."""
    return enemy >= SB1_RATIO * own


def blocks(tac, st):
    """RG1's blockades of this state, computed once per state and role set (siege_assign may change roles in between)."""
    m = _mem(tac)
    key = (st.get("tick"), id(st), frozenset((getattr(tac, "siege_roles", None) or {}).items()))
    if m["bl"] is None or m["bl"][0] != key:
        m["bl"] = (key, RG.blockades(tac, st))
    return m["bl"][1]


def group_of(tac, st, u):
    """The blockade group that holds u, or None (u holds no blockade)."""
    return next((g for g in blocks(tac, st) if any(x["id"] == u["id"] for x in g)), None)


def rescued(tac, st, u, t):
    """The own unit that u would rescue by attacking t: in contact with t, not u; the nearest to t. It may stand in the
    same RG1 group (a gate block and a passage holder on one street knot are one RG1 blockade). None: no rescue (also
    when u itself is already in contact with t: it does not leave, it fights)."""
    if tac.contacts(t, [u]):
        return None
    c = [a for a in tac.contacts(t, tac.own(st)) if a["id"] != u["id"]]
    return min(c, key=lambda a: (_d(a, t), a["id"])) if c else None


def balance(tac, group, r, foes):
    """(enemy power within SB1_NEAR_M of a unit of the blockade or of the rescued unit r, own power of the blockade
    units plus r). The blockade units: u's group without r."""
    blk = [x for x in group if x["id"] != r["id"]]
    near = [e for e in foes if e.get("side") == "E" and any(_d(e, x) <= SB1_NEAR_M for x in blk + [r])]
    return FC.power(tac, near), FC.power(tac, blk + [r])


def _episode(tac, st, u, r, t, en, ow, why):
    m, now = _mem(tac), st.get("tick", 0)
    for k in [k for k, v in m["ep"].items() if now - v["seen"] > SB1_CLEAR_S]:
        m["ep"].pop(k)
    k = (u["id"], r["id"])
    if k not in m["ep"]:
        m["ep"][k] = {"since": now}
        tac.log(LBL + "%s holds the blockade at (%.0f, %.0f) instead of helping %s (enemy %.1f vs own %.1f): %s on %s" % (
            u["id"], u["x"], u["z"], r["id"], en, ow, why, t["id"]))
    m["ep"][k]["seen"] = now


def holds(tac, st, u, t, foes, why="attack"):
    """True: blockade unit u does not leave its blockade to attack t for the rescue of another own unit (SB1 rule).
    False: old behaviour (switch off, no siege defence, no blockade unit, no rescue, below the ratio, any error)."""
    if not SB1_ON:
        return False
    try:
        with VC.scope(tac, SB1_VIL_ON, st):   # SB1 fix 09.12.: a village defence lends its model (no-op in a siege)
            if u is None or t is None or not VC.defends(tac, SB1_VIL_ON):
                return False
            group = group_of(tac, st, u)
            if not group:
                return False
            r = rescued(tac, st, u, t)
            if r is None:
                return False
            en, ow = balance(tac, group, r, foes)
            if not over(en, ow):
                return False
            _episode(tac, st, u, r, t, en, ow, why)
            return True
    except Exception as ex:  # noqa
        try:
            m = _mem(tac)
            if not m["err"]:
                m["err"] = True
                tac.log(LBL + "error %r, old behaviour" % (ex,))
        except Exception:  # noqa
            pass
        return False
