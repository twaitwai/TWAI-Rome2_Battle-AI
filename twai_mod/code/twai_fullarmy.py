"""twai_fullarmy.py - ARMY1 (owner rule, game test 20261130_151845 battle 2): TWAI knows his full army.

Why: battle 2 started with only E1.2 in sight. PS1/F1 (twai_posture.ratio), DEF2, CS1 and CH1b used the VIS1 view,
which leaves out units never seen: PS1 logged a power ratio of 10.65 while FLD7 (all his units) had 1.45 in the same
tick, and the cavalry went out against an army it could not see. Owner: TWAI may know the whole enemy army, all units
and types, also the hidden ones and the reinforcements still to come. Positions for targeting stay visible only.

His full power = tac.power (type and men, never a position) of every alive, not routing side E land unit in
st["units"] (the bridge writes both armies every tick, hidden units with visible=false) plus the prebattle gap:
his army's unit count in twai_prebattle.txt minus the distinct side E units seen in the state so far, times the
mean power of his units now (reinforcements still to come count before they arrive). The prebattle count is read
once per battle, only from a fresh file (FRESH_S) whose battle type and player faction fit tac.battle; a test or
caller may put it into tac.battle["his_units"].

Users (one line each, switch ARMY1_ON; off = the old visible view everywhere):
- twai_posture.ratio: PS1, F1, DA1, DEF2, SW1, spear wait, terrain attack.
- twai_cavhold.Ctx.army (CH1b army ratio, CS1 modes): his hidden riders count (blind copies placed at our
  reference point: their hidden positions are never used).
- twai_cavsweep._apply (CS1): his never seen riders keep the sweep from ending ("enemy riders left").
- twai_detailstrike.plan (DD2) and twai_genmass._army_ok (GH2): "the army needs them" against his full power.
- twai_javgeneral.check (JG1) and twai_genmass.plan (GH2): his hidden riders count as his general's help, assumed at
  his general's spot (the worst case; their own positions are never used).
- Tactician.briefing: one line "His full army: N units, power P, M not seen yet".
Never raises (errors: the visible view). No import of twai_tactics.
"""
import os
import sys
import time

ARMY1_ON = True          # owner 17.11.: new switches on (he turns it off if his game test shows a problem)
ARMY1_ALL_ON = True      # fix 16.12.: the army-wide one-shot checks (users of all_his) count his hidden units too
PREBATTLE = "twai_prebattle.txt"
FRESH_S = 1800           # the prebattle file counts only this fresh (as twai_tactics.battle_kind)


from twai_unitq import mod_get as _mod


def _mem(tac):
    return tac.__dict__.setdefault("_army1", {"ids": set(), "pb": "unread", "snap": None})


def _land_e(u):
    return u.get("side") == "E" and u.get("kind") != "ship"


from twai_unitq import alive_plain as _alive


from twai_unitq import power_nonneg as _pw


# ---------------------------------------------------------------- prebattle count
def his_count(tac):
    """Unit count of his army in the prebattle file of this battle, or None (custom battle, stale or other file)."""
    b = getattr(tac, "battle", None)
    if not isinstance(b, dict):
        return None
    if b.get("his_units") is not None:
        return int(b["his_units"])
    m = _mem(tac)
    if m["pb"] == "unread":
        m["pb"] = _read_count(tac, b)
    return m["pb"]


def _read_count(tac, b):
    gd = getattr(tac, "game_dir", None)
    if not gd:
        return None
    p = os.path.join(gd, PREBATTLE)
    try:
        if time.time() - os.path.getmtime(p) > FRESH_S:
            return None
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            kv = dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l)
    except (OSError, ValueError):
        return None
    if kv.get("pb.battle_type") != (b.get("campaign_type") or b.get("battle_type")):
        return None
    pl = kv.get("player_faction")
    role = "attacker" if pl and kv.get("attacker.faction") == pl else (
        "defender" if pl and kv.get("defender.faction") == pl else None)
    try:
        return int(kv.get(role + ".units")) if role else None
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- the snapshot of a tick
def see(tac, st):
    """Snapshot of his full army for this state (cached per state): {"tick", "units", "power", "seen", "hidden",
    "gap", "gap_power", "total"}; None when off or without a state."""
    if not ARMY1_ON or not st:
        return None
    try:
        m = _mem(tac)
        s = m["snap"]
        if s is not None and s["key"] == (st.get("tick"), id(st)):
            return s
        his = [u for u in st.get("units") or () if _land_e(u)]
        m["ids"] |= {u["id"] for u in his}
        alive = [u for u in his if _alive(u)]
        power = sum(_pw(tac, u) for u in alive)
        hidden = [u for u in alive if u.get("visible") is False]
        n = his_count(tac)
        gap = max(0, n - len(m["ids"])) if n else 0
        mean = power / len(alive) if alive else 0.0
        s = m["snap"] = {"key": (st.get("tick"), id(st)), "tick": st.get("tick"), "units": len(alive) + gap,
                         "power": power, "seen": len(alive) - len(hidden), "hidden": len(hidden), "gap": gap,
                         "gap_power": gap * mean, "total": power + gap * mean}
        return s
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def _err(tac, e):
    m = _mem(tac)
    if not m.get("err"):
        m["err"] = True
        try:
            tac.log("ARMY1 error: %s: %s (visible view)" % (type(e).__name__, e))
        except Exception:  # noqa
            pass


def his_power(tac, st):
    """His full power (see the module text), None when off or nothing known."""
    s = see(tac, st)
    return s["total"] if s else None


def all_his(st, seen):
    """Owner rule 16.12.: TWAI always knows how many units he has and which, only not WHERE a hidden one stands. Every
    alive, not routing side E land unit of st; seen (the caller's visible view) when off or empty. For army-wide sums
    of men and power only: never use x, z or bearing of these units."""
    if not (ARMY1_ON and ARMY1_ALL_ON):
        return seen
    return [u for u in (st or {}).get("units") or () if _land_e(u) and _alive(u) and not u.get("routing")] or seen


def total(tac, his, pw, st=None):
    """His power for an "army needs them" check: the full power of st (or of the last snapshot), never less than the
    sum of pw over the units the caller knows. Off: that sum."""
    seen = sum(pw(e) for e in his)
    if not ARMY1_ON:
        return seen
    s = see(tac, st) if st is not None else _mem(tac)["snap"]
    return max(seen, s["total"]) if s else seen


# ---------------------------------------------------------------- hidden riders (types and men, no positions)
def hidden_riders(tac, st, at, is_rider, known=()):
    """Blind copies of his alive hidden riders (not in known ids) placed at `at` (x, z): their hidden positions are
    never used. [] when off. Refreshes the snapshot of st."""
    if not ARMY1_ON or not st or at is None:
        return []
    see(tac, st)   # the snapshot of this state for total() without a state (GH2 _army_ok)
    try:
        ids = {e["id"] for e in known}
        out = []
        for u in st.get("units") or ():
            if not _land_e(u) or not _alive(u) or u.get("visible") is not False or u["id"] in ids:
                continue
            if is_rider(u):
                out.append(dict(u, x=float(at[0]), z=float(at[1]), vx=0.0, vz=0.0, blind=True))
        return out
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return []


# ---------------------------------------------------------------- briefing
def brief_line(tac, st):
    """One line for Claude's briefing, or None when off or nothing known."""
    s = see(tac, st)
    if not s or not s["units"]:
        return None
    unseen = s["hidden"] + s["gap"]
    return "His full army (types and men of all his units, positions only of those in sight): %d units, power %d, " \
           "%d not seen yet%s." % (s["units"], round(s["total"]), unseen,
                                   " (%d still to come)" % s["gap"] if s["gap"] else "")
