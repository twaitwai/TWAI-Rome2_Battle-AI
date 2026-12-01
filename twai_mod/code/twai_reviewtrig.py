"""twai_reviewtrig.py - C0r: extra event triggers for an early Claude review in the battle (levels normal and hard).

What already existed (twai_tactics.want_claude, CLAUDE_OBJECTIVES on): a timed review every OBJ_REVIEW_S (240 s) at both
levels, and immediate questions for fundamental events (OBJ_REASONS): battle start, enemy reinforcements, two first line
units lost, own general routed or fallen, battle state critical/lost/won (twai_verdict), endgame, city/terrain map.
Model by level: twai_startplan.MODEL (normal sonnet, hard opus). Level easy runs without Claude.

New here, each with its own cooldown and only at levels normal and hard:
  flank   2+ own units at H1 level 5 (broken) on one side of the army (left or right of the centre line)
  swing   the men weighted mean H1 break score of the enemy army moved by SWING_PTS or more within SWING_S
  losses  the own army lost more than LOSS_SHARE of its men within LOSS_S
A trigger asks Claude with a "Battle state change: ..." reason (an OBJ_REASONS prefix). It replaces the next timed
review: the trigger gives one credit, and the next pure timed review ("Review ...") is skipped and spends the credit.
So the number of Claude calls per battle does not rise. Hard emergencies (general fallen) stay in twai_tactics and
never touch the credit. At most TRIG_MAX triggers per battle; none closer than GAP_S to the last question.

State is kept on the Commander (cmd.c0r), so each battle starts clean. No import of twai_tactics or twai_general2.
"""
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

C0R_ON = True                # C0r (owner wish 17.11.): extra review triggers sharing the review budget

LEVELS = ("normal", "hard")  # level easy has no Claude
GAP_S = 60                   # no trigger closer than this to the last Claude question
COOLDOWN_S = 180             # per trigger kind
TRIG_MAX = 3                 # triggers per battle (all kinds)
FLANK_UNITS = 2              # own units broken (H1 level 5) on one side
CENTER_M = 40.0              # lateral dead zone around the army centre line (unit counts for no side)
SWING_PTS = 20.0             # enemy break score swing (points of the 0..100 score) ...
SWING_S = 45                 # ... within this many seconds
LOSS_SHARE = 0.25            # own men lost share ...
LOSS_S = 60                  # ... within this many seconds
LOSS_MIN_MEN = 100           # the own army must have had at least this many men LOSS_S ago
HIST_S = 120                 # history length (seconds)
REASON = "Battle state change: "


class _State:
    def __init__(self):
        self.side = {}       # own uid -> "left" / "right" / None, remembered while the unit was not broken
        self.men = []        # [(tick, own men total)]
        self.foe = []        # [(tick, weighted mean enemy break score)]
        self.last = {}       # trigger kind -> tick of the last trigger
        self.count = 0       # triggers this battle
        self.credit = 0      # timed reviews still to skip
        self.flank_seen = {"left": set(), "right": set()}


def state(cmd):
    s = getattr(cmd, "c0r", None)
    if s is None:
        s = _State()
        cmd.c0r = s
    return s


def active(cmd):
    return C0R_ON and getattr(cmd, "level", None) in LEVELS and not getattr(cmd, "no_claude", False)


def _own_all(st):
    return [u for u in st.get("units", []) if u.get("side") == "A" and u.get("kind") != "ship"]


def _foe_all(st):
    return [u for u in VI.units(None, st) if u.get("side") == "E" and u.get("kind") != "ship"]


def _trim(hist, now):
    while hist and now - hist[0][0] > HIST_S:
        hist.pop(0)


def _ago(hist, now, span):
    """Value of the newest record at least span seconds old, else None."""
    old = [v for t, v in hist if now - t >= span]
    return old[-1] if old else None


def _lat(tac):
    try:
        return tac.axes()[1]
    except Exception:  # noqa
        return (1.0, 0.0)


def side_of(tac, u, centre):
    lat = _lat(tac)
    off = (u["x"] - centre[0]) * lat[0] + (u["z"] - centre[1]) * lat[1]
    if abs(off) < CENTER_M:
        return None
    return "right" if off > 0 else "left"


# ---- the three checks: each returns (reason text, commit on firing) or None --------------------------------
def check_flank(tac, st, s):
    h1 = getattr(tac, "h1", None)
    if h1 is None:
        return None
    if callable(getattr(tac, "siege_def", None)) and (tac.siege_def() or tac.siege_att()):
        return None          # wall and streets have no left and right flank
    own = _own_all(st)
    whole = [u for u in own if u.get("men", 0) > 0 and h1.level(u["id"]) != 5 and not u.get("routing")]
    if whole:
        centre = (sum(u["x"] for u in whole) / len(whole), sum(u["z"] for u in whole) / len(whole))
        for u in whole:
            s.side[u["id"]] = side_of(tac, u, centre)
    broken = {"left": [], "right": []}
    for u in own:
        if h1.level(u["id"]) == 5 and s.side.get(u["id"]) in broken:
            broken[s.side[u["id"]]].append(u["id"])
    for sd in ("left", "right"):
        ids = sorted(broken[sd])
        if len(ids) >= FLANK_UNITS and not set(ids) <= s.flank_seen[sd]:
            return ("%s flank collapsing (%s broken)" % (sd, ", ".join(ids[:6])),
                    lambda: s.flank_seen[sd].update(ids))
    return None


def enemy_mean(h1, st):
    tot = wsum = 0.0
    for u in _foe_all(st):
        sc = h1.score(u["id"])
        if sc is None:
            continue
        w = max(u.get("men", 0), 1)
        tot += sc * w
        wsum += w
    return tot / wsum if wsum else None


def check_swing(tac, st, s, now):
    h1 = getattr(tac, "h1", None)
    if h1 is None:
        return None
    m = enemy_mean(h1, st)
    if m is None:
        return None
    s.foe.append((now, m))
    _trim(s.foe, now)
    old = [v for t, v in s.foe if now - t <= SWING_S]
    if not old:
        return None
    lo, hi = min(old), max(old)
    if m - lo >= SWING_PTS:
        return ("enemy army wavering (break score %d, was %d)" % (round(m), round(lo)),
                lambda: setattr(s, "foe", [(now, m)]))
    if hi - m >= SWING_PTS:
        return ("enemy army recovering (break score %d, was %d)" % (round(m), round(hi)),
                lambda: setattr(s, "foe", [(now, m)]))
    return None


def check_losses(tac, st, s, now):
    men = sum(max(u.get("men", 0), 0) for u in _own_all(st))
    s.men.append((now, men))
    _trim(s.men, now)
    old = _ago(s.men, now, LOSS_S)
    if old is None or old < LOSS_MIN_MEN:
        return None
    if old - men > LOSS_SHARE * old:
        return ("own army lost %d of %d men in %d s" % (old - men, old, LOSS_S),
                lambda: setattr(s, "men", [(now, men)]))
    return None


# ---- hooks ----------------------------------------------------------------------------
def observe(cmd, st):
    """Every tick (Commander.tick, before the Claude gate): histories, and one trigger when allowed."""
    if not active(cmd):
        return None
    tac, s, now = cmd.tac, state(cmd), st.get("tick")
    if now is None:
        return None
    hits = []
    for kind, fn in (("flank", lambda: check_flank(tac, st, s)), ("swing", lambda: check_swing(tac, st, s, now)),
                     ("losses", lambda: check_losses(tac, st, s, now))):
        try:
            r = fn()
        except Exception as e:  # noqa
            _log(cmd, "C0r: %s check failed (%s: %s)" % (kind, type(e).__name__, e))
            r = None
        if r:
            hits.append((kind, r))
    if not hits or getattr(tac, "phase", None) == "deploy":
        return None
    last_ask = getattr(tac, "last_ask", None)
    if last_ask is None or now - last_ask < GAP_S or s.count >= TRIG_MAX:
        return None
    if getattr(cmd, "pending", None) is not None or getattr(cmd, "map_gate", None) == "wait":
        return None
    for kind, (r, commit) in hits:
        if now - s.last.get(kind, -10 ** 9) < COOLDOWN_S:
            continue
        commit()
        s.last[kind] = now
        s.count += 1
        s.credit += 1
        tac.ask(REASON + r)
        _log(cmd, "C0r: early review (%s): %s; replaces the next timed review (%d/%d)" % (kind, r, s.count, TRIG_MAX))
        return kind
    return None


def timed_only(why):
    return bool(why) and all(str(w).startswith("Review") for w in why)


def keep(cmd, st, why):
    """After want_claude said yes: False when this is a pure timed review that an earlier trigger already replaced."""
    if not active(cmd):
        return True
    s = state(cmd)
    if s.credit <= 0 or not timed_only(why):
        return True
    s.credit -= 1
    cmd.tac.asked(st["tick"], st)
    _log(cmd, "C0r: timed review skipped, an early review took its place (%s)" % "; ".join(str(w) for w in why))
    return False


def _log(cmd, text):
    lg = getattr(cmd, "log", None)
    if callable(lg):
        lg(text)
