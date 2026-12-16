"""twai_cmdgoal.py - CMD2 (Plan_CMD.md package 2): the commander's goal per army, sector and formation. MEASURE ONLY.

Called by twai_command.update (CMD1 extension point) right after tac.board is built, field battles only. It writes
board["goal"] and its own memory (tac._cmd1["cmd2"], nested in the CMD1 memory so the tactician gets no new attribute)
and nothing else: no group, role, claim or plan changes.

board["goal"] = {"army": <goal>, "main": <sector or None>, "why": <text>, "sectors": {left|centre|right: <task>},
                 "formations": {line1|line2|reserve|cavalry|missiles|general: <task>}}
CMD1b: when the board also has "elephants" and "chariots" (twai_command.CMD1B_ON) they get a task too: "fall back"
(save the army), "break <main or centre>" (attacking), else "hold" (elephants) or "wait" (chariots). The goal line
names them only when they have members.

Army goal, first rule wins:
  "save the army"       tac.verdict.lost or tac.hopeless (Z13z7 withdraw state)
  "pursue"              phase pursuit or tac.verdict.won
  "win time"            verdict level behind or critical
  "break the stand-off" posture attack and the SO1 stand-off (tac._so1["since"]) held CMD2_STANDOFF_S or more
  "attack"              posture attack
  "hold"                otherwise (posture defend)
Main effort sector: none when saving the army; else the hammer roles of living own units (only hammer_right -> right,
only hammer_left -> left); when they are ambiguous, the one side named in Claude's intent text (right,
left, centre/center); else the sector with the best ratio among cls_stable "strong" sectors with
enemies; else None.
Sector tasks: main "break"; cls_stable weak with contact "hold" ("delay" when winning time); centre with a line 1 unit
and contact "pin"; empty "watch"; else "pin" when attacking (attack, stand-off, pursue), "hold" otherwise.
Formation tasks: line1 pin / hold / fall back (save the army); line2 relieve; reserve "commit <sector>" for the
weakest weak sector with contact when it has members, else wait; cavalry "hammer <main>" when attacking with a main
sector, "cover" when it holds a missile rider and free enemy riders are in its sectors, "screen" when the enemy has
free riders and we are not attacking, else wait; missiles "support <main or centre>"; general rally (win time, save
the army) or stay safe. An empty formation gets "none".
CMD2 fix 15.12. (CMD2A_ON, game test 20261215_083702): board["arrival"] (twai_cmdarrive) entries whose own reach power is
under the KU1 bar of the army goal (twai_judge T_GOAL + KIND_OFF["line"]) times their power make the sector they lie in
"hold" ("delay" at win time), also the main sector, and the reserve task "commit <sector>" names such a sector without
contact. An arrival the sector can meet (ratio at or above the bar) changes nothing here: twai_gencover meets it.
Hysteresis: a new goal tuple becomes the published goal only after holding CMD2_HOLD_S game seconds (tick based);
the first goal is published at once. Log "CMD2: goal ..." at the first goal, on every published change and every
CMD2_LOG_S game seconds. Errors: one "CMD2 error: ..." line, never raises.
CMD2b (switch CMD2B_ON, also read by twai_command): a formation whose members are all held (board "held", see
twai_command.held_by) gets "held (<holders>)"; a stand-off with more than CMD2B_SO_CONTACT own units in contact is
"attack"; a main sector from roles or intent needs own line 1 and an enemy there (or a hammer's live target there),
else the sector with the most contact, then enemy power."""
import re
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_grouporder as GO   # ADV7c: Claude's group orders as CMD2 input (GO.ADV7_ON)

CMD2_ON = True
CMD2_LOG_S = 60          # periodic goal log every this many game seconds
CMD2_HOLD_S = 5          # a new goal tuple must hold this long before it is published
CMD2_STANDOFF_S = 25     # SO1 stand-off held this long: the attack goal becomes "break the stand-off"
CMD2B_ON = True          # CMD2b: held units on the board (also read by twai_command), stand-off only without contact,
                         # main sector only where own line 1 and an enemy stand (or the hammer's live target)
CMD2A_ON = True          # CMD2 fix 15.12.: an arrival (board["arrival"], twai_cmdarrive) stronger than the own reach power in a
                         # sector makes that sector's task defensive and a reserve commit goes there (CMD2A_ON False: as before)
CMD2B_SO_CONTACT = 1     # CMD2b: a stand-off allows at most this many own units in contact (all sectors with enemies)

SECTORS = ("left", "centre", "right")
FORMATIONS = ("line1", "line2", "reserve", "cavalry", "missiles", "general")
LARGE = ("elephants", "chariots")   # CMD1b formations, present on the board only with twai_command.CMD1B_ON


def _names(board):
    """The CMD1 formation names, then any further board formation (CMD1b: elephants, chariots) in board order."""
    return list(FORMATIONS) + [f for f in (board.get("formations") or {}) if f not in FORMATIONS]
ATTACKING = ("attack", "break the stand-off", "pursue")
WD3_BEHIND_BAL = 55.0   # WD3 fix 25.11.: "behind" with the balance at or above this gives no "win time" (None: as before)
WORDS = {"right": ("right",), "left": ("left",), "centre": ("centre", "center")}


def _mem(tac):
    host = tac.__dict__.setdefault("_cmd1", {})
    m = host.get("cmd2")
    if m is None:
        m = host["cmd2"] = {"stable": None, "cand": None, "last_log": None, "err": False}
    return m


def _verdict(tac):
    v = getattr(tac, "verdict", None)
    return (getattr(v, "level", None), bool(getattr(v, "lost", False)), bool(getattr(v, "won", False)))


def _posture(tac):
    try:
        return tac.posture()
    except Exception:
        return ((getattr(tac, "plan", None) or {}).get("posture")) or "attack"


def _contact(board):
    """CMD2b: own units in contact over the sectors with an enemy."""
    return sum((S or {}).get("contact") or 0 for S in (board or {}).get("sectors", {}).values() if (S or {}).get("enemy"))


def army_goal(tac, now, board=None):
    """(goal, why) from the verdict, the phase, the posture and the SO1 stand-off (CMD2b: and the board's contact)."""
    level, lost, won = _verdict(tac)
    post = _posture(tac)
    if lost or getattr(tac, "hopeless", False):
        return "save the army", "battle %s" % ("lost" if lost else "hopeless")
    if getattr(tac, "phase", None) == "pursuit" or won:
        return "pursue", "phase %s, state %s" % (getattr(tac, "phase", None), level)
    bal = None
    try:
        bal = (getattr(getattr(tac, "verdict", None), "hist", None) or [None])[-1][3]
    except (TypeError, IndexError):
        bal = None
    if level == "behind" and WD3_BEHIND_BAL is not None and bal is not None and bal >= WD3_BEHIND_BAL:
        pass   # WD3 fix 25.11.: behind on the trend while far ahead in power (62:38): no "win time", the plan goes on
    elif level in ("behind", "critical"):
        return "win time", "state %s" % level
    if post == "attack":
        so = tac.__dict__.get("_so1") or {}
        since = so.get("since")
        if since is not None and now - since >= CMD2_STANDOFF_S:
            c = _contact(board) if CMD2B_ON and board else 0
            if c > CMD2B_SO_CONTACT:   # CMD2b (20261124_000650 00:19:11): units fight, no stand-off
                return "attack", "posture attack, state %s, contact %d (no stand-off)" % (level, c)
            return "break the stand-off", "posture attack, stand-off %d s" % (now - since)
        return "attack", "posture attack, state %s" % level
    return "hold", "posture %s, state %s" % (post, level)


def _intent_side(tac):
    text = str((getattr(tac, "plan", None) or {}).get("intent") or "").lower()
    named = [s for s, ws in WORDS.items() if any(re.search(r"\b%s\b" % w, text) for w in ws)]
    return named[0] if len(named) == 1 else None


def main_sector(tac, board, goal):
    """(sector or None, why)."""
    if goal == "save the army":
        return None, "no main effort"
    own = set()
    for S in board["sectors"].values():
        own.update(S.get("own") or [])
    roles = getattr(tac, "roles", None) or {}
    hs = {roles.get(u) for u in own} & {"hammer_left", "hammer_right"}
    side = None
    if hs == {"hammer_right"}:
        side, why = "right", "main from roles hammer_right"
    elif hs == {"hammer_left"}:
        side, why = "left", "main from roles hammer_left"
    elif _intent_side(tac):
        side = _intent_side(tac)
        why = "main from the intent (%s)" % side
    if side and CMD2B_ON:
        return _checked(board, side, why, {u for u in own if roles.get(u) in ("hammer_left", "hammer_right")})
    if side:
        return side, why
    best = None
    for s in SECTORS:
        S = board["sectors"].get(s) or {}
        if S.get("cls_stable") == "strong" and S.get("enemy") and S.get("ratio") is not None:
            if best is None or S["ratio"] > best[1]:
                best = (s, S["ratio"])
    if best:
        return best[0], "main from the best ratio (%s %.1f)" % best
    return None, "no main effort"


def _line1_in(board, s):
    F = board["formations"].get("line1") or {}
    return any((v or {}).get("sector") == s for v in (F.get("units") or {}).values())


def _checked(board, side, why, hammers):
    """CMD2b (20261124_000650: "main right" with 0 own against 0 enemy): the side holds when own line 1 and an enemy
    stand there, or a hammer unit's target is a living enemy there. Else the sector with the most contact, then the
    most enemy power; none without any enemy."""
    secs = board["sectors"]
    where = {e: s for s in SECTORS for e in ((secs.get(s) or {}).get("enemy") or [])}
    for F in board["formations"].values():
        for uid, v in ((F or {}).get("units") or {}).items():
            if uid in hammers and where.get((v or {}).get("target")) == side:
                return side, "%s, hammer target %s" % (why, v["target"])
    if (secs.get(side) or {}).get("enemy") and _line1_in(board, side):
        return side, why
    best = max(((S.get("contact") or 0, S.get("enemy_power") or 0, s == "centre", s) for s in SECTORS
                for S in [secs.get(s) or {}] if S.get("enemy")), default=None)   # a tie: the centre
    if best is None:
        return None, "no main effort (%s: no own line and enemy there)" % why[5:]
    return best[3], "main from contact %d, enemy power %d (%s: no own line and enemy there)" % (best[0], best[1], why[5:])


def arrival_danger(board, goal):
    """{sector: [arrival ids]} of the arrivals whose own reach power is under the KU1 bar of the army goal times their
    power (T_GOAL[goal] + KIND_OFF["line"]: attack 1.2, hold 1.5, win time 1.8): the sector cannot meet them yet.
    Empty with CMD2A_ON off, without arrivals, or in the goals that fall back anyway."""
    if not CMD2A_ON or goal in ("save the army", "pursue"):
        return {}
    try:
        KU = __import__("twai_judge")
        bar = KU.T_GOAL.get(goal, KU.T_GOAL["hold"]) + KU.KIND_OFF.get("line", 0.0)
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for a in board.get("arrival") or ():
        r = a.get("ratio")
        if a.get("sector") in SECTORS and (r is None or r < bar):
            out.setdefault(a["sector"], []).append(a["id"])
    return out


def sector_tasks(board, goal, main):
    att = goal in ATTACKING
    out = {}
    danger = arrival_danger(board, goal)
    for s in SECTORS:
        S = board["sectors"].get(s) or {}
        cls, contact = S.get("cls_stable"), S.get("contact") or 0
        if s in danger:
            t = "delay" if goal == "win time" else "hold"   # CMD2 fix 15.12.: the arrival is stronger than what can meet it
        elif s == main:
            t = "break"
        elif cls == "weak" and contact:
            t = "delay" if goal == "win time" else "hold"
        elif s == "centre" and contact and _line1_in(board, s):
            t = "pin"
        elif cls == "empty":
            t = "watch"
        else:
            t = "pin" if att else "hold"
        out[s] = t
    return out


def _missile_rider(tac, st, F):
    by = VI.by_id(tac, st)
    for uid in F.get("members") or []:
        u = by.get(uid)
        try:
            if u is not None and tac.db.role_of(u) == "missile_cav":
                return True
        except Exception:
            pass
    return False


def formation_tasks(tac, st, board, goal, main):
    att = goal in ATTACKING
    forms, secs = board["formations"], board["sectors"]
    free_any = any((secs.get(s) or {}).get("free_riders") for s in SECTORS)
    out = {}
    for f in _names(board):
        F = forms.get(f) or {}
        if not F.get("members"):
            out[f] = "none"
            continue
        if f == "line1":
            t = "fall back" if goal == "save the army" else "pin" if att else "hold"
        elif f == "line2":
            t = "fall back" if goal == "save the army" else "relieve"
        elif f == "reserve":
            danger = arrival_danger(board, goal)
            weak = [s for s in SECTORS if ((secs.get(s) or {}).get("cls_stable") == "weak" and (secs.get(s) or {}).get("contact"))
                    or s in danger]   # CMD2 fix 15.12.: the reserve also commits to a sector with a stronger arrival
            weak.sort(key=lambda s: (secs[s].get("ratio") if secs[s].get("ratio") is not None else 0.0))
            t = "cover the retreat" if goal == "save the army" else ("commit " + weak[0] if weak else "wait")
        elif f == "cavalry":
            free_mine = any((secs.get(s) or {}).get("free_riders") for s in F.get("sectors") or [])
            if free_mine and _missile_rider(tac, st, F):
                t = "cover"   # orchestrator 23.11.: protect a threatened missile rider before the hammer (battle 1, A1.5)
            elif att and main:
                RP = __import__("twai_reply")   # REPLY1 (b): no hammer while its riders there are outnumbered
                t = "hammer " + main if not RP.REPLY1_ON or RP.wing_ok(tac, st, board, main) else "cover"
            elif free_any and not att:
                t = "screen"
            else:
                t = "wait"
            t = __import__("twai_cmdharass").task(tac, st, F, goal, main, t)   # CMD4e: stand-off "skirmish"
            t = __import__("twai_cmdbait").task(tac, st, board, F, goal, t)   # CMD4f: "bait <sector>" (superiority)
        elif f == "missiles":
            t = __import__("twai_cmdshoot").task(goal, main, "support " + (main or "centre"))   # CMD7c: stand-off "shoot"
        elif f in LARGE:
            t = "fall back" if goal == "save the army" else ("break " + (main or "centre")) if att                 else "hold" if f == "elephants" else "wait"
        else:
            t = "rally" if goal in ("win time", "save the army") else "stay safe"
        held = F.get("held") or []
        if CMD2B_ON and len(held) >= len(F["members"]):   # CMD2b: fully held, no claimed cover or attack
            t = "held (%s)" % ",".join(sorted({h for _, h in held}))
        out[f] = t
    return out


def compute(tac, st, board):
    """The raw goal dict of this tick."""
    now = board["tick"]
    goal, why = army_goal(tac, now, board)
    main, mwhy = main_sector(tac, board, goal)
    GRP = __import__("twai_grpcheck")   # GRP1: a moving formation task is checked where it goes and what it leaves
    if GO.ADV7_ON and GO.active(tac):   # ADV7c: Claude's group hints (main sector, sector and formation tasks)
        return GRP.gate(tac, st, board, GO.cmd2(tac, st, board, goal, why, main, mwhy))
    return GRP.gate(tac, st, board, {"army": goal, "main": main, "why": "%s; %s" % (why, mwhy),
                    "sectors": sector_tasks(board, goal, main), "formations": formation_tasks(tac, st, board, goal, main)})


def key(g):
    return (g["army"], g["main"], tuple(g["sectors"][s] for s in SECTORS), tuple(g["formations"].items()))


def goal_line(g):
    return "CMD2: goal %s main %s | %s | %s (why %s)" % (
        g["army"], g["main"] or "none", ", ".join("%s %s" % (s, g["sectors"][s]) for s in SECTORS),
        ", ".join("%s %s" % (f, t) for f, t in g["formations"].items() if not (f in LARGE and t == "none")), g["why"])


def update(tac, st, board):
    """Per field tick after CMD1. Returns the published goal or None. Never raises."""
    if not CMD2_ON:
        return None
    try:
        m = _mem(tac)
    except Exception:
        return None
    try:
        now = board["tick"]
        raw = compute(tac, st, board)
        log = False
        if m["stable"] is None:
            m["stable"], m["cand"], log = raw, None, True
        elif key(raw) == key(m["stable"]):
            m["stable"], m["cand"] = raw, None   # same tasks: keep the fresh why text
        else:
            if m["cand"] is None or m["cand"][0] != key(raw):
                m["cand"] = (key(raw), now)
            if now - m["cand"][1] >= CMD2_HOLD_S:
                m["stable"], m["cand"], log = raw, None, True
        g = m["stable"]
        if not log and m["last_log"] is not None and now - m["last_log"] >= CMD2_LOG_S:
            log = True
        if log:
            m["last_log"] = now
            tac.log(goal_line(g))
        board["goal"] = g
        return g
    except Exception as e:
        if not m.get("err"):
            m["err"] = True
            try:
                tac.log("CMD2 error: %s: %s" % (type(e).__name__, e))
            except Exception:
                pass
        return None
