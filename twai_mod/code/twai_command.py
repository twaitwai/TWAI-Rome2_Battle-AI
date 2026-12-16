"""twai_command.py - CMD1: sectors and formations on a shared board (tac.board), measure only (Plan_CMD.md section 6).

Per field tick (siege and sea battles: nothing) the module builds
    tac.board = {"tick": t, "sectors": {"left"|"centre"|"right": {...}}, "formations": {name: {...}}}
and writes compact "CMD1:" log lines. It never changes groups, orders, claims, roles or any other tactician state: it
only writes tac.board and its own memory tac.__dict__["_cmd1"]. It never raises ("CMD1 error: ..." once per battle).

Sectors: lateral coordinate s = (position - tac.anchor) . lat (tac.axes(); +lat is the right when looking along the
facing). The centre band is the middle third of the lateral span of the living line 1 units, at least CMD1_CENTRE_HALF
metres either side of its middle; with fewer than two line 1 units it is CMD1_CENTRE_HALF either side of the anchor. s
left of the band = "left", right of it = "right". Enemies use the same frame. Per sector: own ids and enemy ids
(living, not routing; enemies routing listed separately), own and enemy power (tac.power), ratio own/enemy, class
("strong" ratio >= 1.5, "weak" <= 0.67, else "even"; "empty" without a living enemy there; own 0 against an enemy =
"weak"), own units in contact (centre distance under twai_tactics.CONTACT to a living enemy), free enemy riders
(cavalry not within CONTACT of an own unit, with the nearest own unit and its distance), own men lost in the last
CMD1_LOSS_S seconds.

Formations (each own living unit in exactly one, first rule wins): "general" (the general and role guard), "cavalry"
(role hammer_left / hammer_right and any other own cavalry; elephants are not cavalry), "missiles" (role missile and
missile foot), "line1", "line2", "reserve" by role. CMD1b (switch CMD1B_ON, owner 23.11.): "elephants" (unit role
elephant) and "chariots" (unit role chariot, from the variant json via tac.db.role_of) come right after "general" and
win over any plan role (hammer, line1, line2, reserve, missile); missile riders (missile_cav) stay in "cavalry". Units with role ambush (foot) or no role are in no formation. Per
member: sector, men, contact, owner (twai_arbiter.owner_of of the first group that lists it, as ARB0 counts) and its
target if the group has one. Per formation: sectors covered, members in contact, power.

Hysteresis: "cls" is the raw class of this tick, "cls_stable" follows it only after the new class held CMD1_CLS_HOLD_S
game seconds (tick based); later packages read cls_stable. VIS1 (owner 26.11., twai_enemyview.VIS1_ON): only known enemies
count: visible ones and hidden shooters at their real position, enemies seen earlier at their last seen spot (ghosts,
last seen men); never-seen hidden enemies not at all. "hidden" lists the known ones not visible now (shooters, ghosts).
The extensions get the same known view (st units and by_id). VIS1 off: every enemy with men counts, as before.
Log: one line per sector every CMD1_LOG_S game seconds and at once when its cls_stable changes ("(was even)"); one line
per non-empty formation every CMD1_FORM_LOG_S game seconds and at once when a unit joins or leaves it.

CMD1 fix 15.12. (game test 20261215_083702): "own_power" stays the plain sum, "reach_power" counts a unit that is not in contact
by its ride time to the fight of the sector (twai_cmdreach, CMD1R_ON), "ratio" and "cls" come from it; board["arrival"] lists
enemy groups of 3 or more away from the army (twai_cmdarrive, CMD1A_ON), their units count in the sector of the nearest
own unit.

Extension points: after the board is built, update() calls twai_cmdgoal.update(tac, st, board) (CMD2, commander goal)
and then twai_cmdboard.update(tac, st, board) (CMD3, board messages) when these modules exist. They are imported lazily
once per process; a missing module is no error, an error inside one is logged as "CMD1 error" like any other.

Hook: Tactician.step right after the ARB0 meter (CMD.update(self, st, groups)), switch CMD1_ON."""
import importlib
import math
import sys

import twai_enemyview as VI   # VIS1: known enemies only
import twai_reply as RP   # REPLY1: a rider in melee counts free when he wins that fight soon
import twai_cmdreach as RC   # CMD1 fix 15.12.: own sector power by reach (CMD1R_ON)
import twai_cmdarrive as RA   # CMD1 fix 15.12.: arrival enemy groups, board["arrival"] (CMD1A_ON)

CMD1_ON = True
CMD1B_ON = True           # CMD1b: own formations for elephants and chariots (off = formations exactly as CMD1)
CMD1_LOG_S = 30           # periodic sector log every this many game seconds (orchestrator 23.11.: log volume)
CMD1_FORM_LOG_S = 60      # periodic formation log every this many game seconds (and on a membership change)
CMD1_CLS_HOLD_S = 5       # a new ratio class becomes the stable class after holding this many game seconds
CMD1_LOSS_S = 30          # losses window
CMD1_CENTRE_HALF = 40.0   # minimum half-width of the centre band (m)
CMD1_STRONG = 1.5
CMD1_WEAK = 0.67
SECTORS = ("left", "centre", "right")
FORMATIONS = ("line1", "line2", "reserve", "cavalry", "missiles", "general")
FORMATIONS_B = ("line1", "line2", "reserve", "cavalry", "elephants", "chariots", "missiles", "general")
EXTENSIONS = ("twai_cmdgoal", "twai_cmdboard", "twai_bindfirst",   # BF1: board["tasks"] (bind and flank)
              "twai_cmdhelp",   # CMD5a: board["loans"], the loan book (after CMD3 msgs and BF1 tasks)
              "twai_cmdassign",   # CMD5b: swap log and re-route decisions (after the loan book of this tick)
              "twai_cmdmiss",   # CMD7a: board["missiles"], the missile leader's focus (after the goal, tasks and loans)
              "twai_cmdskirm",   # CMD7b: board["skirm"], skirmish slots before contact (after CMD7a)
              "twai_cmdeleph",   # CMD9a: board["large"]["elephants"], the elephant leader's commit sector
              "twai_cmdelpre",   # ELP1: board["large"]["elephants_pre"], the elephant leader before contact
              "twai_cmdchar",   # CMD9b: board["large"]["chariots"], the chariot leader's commit sector
              "twai_cmdbig",   # CMD5c: board["big"], large help and lost battle (asks of the last CMD6a snapshot)
              "twai_cmdline")   # CMD6a: board["lines"], the line leaders' focus (after the goal, tasks and loans)
_EXT = {}                 # module name -> module or None (missing), imported once


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


def _T(tac):
    """The tactician module (CONTACT, is_missile), without a circular import."""
    return sys.modules.get(type(tac).__module__)


def _mem(tac):
    m = tac.__dict__.get("_cmd1")
    if m is None:
        m = {"hist": {}, "stable": {}, "cand": {}, "was": {}, "members": {}, "last_log": None, "last_form": None,
             "err": False}
        tac.__dict__["_cmd1"] = m
    return m


def field(tac):
    """False in a siege (known or detected) and in a sea battle; a village without walls counts (VIL3)."""
    try:
        import twai_vilcmd as VC   # VIL3: is_field or a village battle (VC.VIL3_ON)
        if not VC.field(tac):
            return False
        return not (callable(getattr(tac, "siege_def", None)) and (tac.siege_def() or tac.siege_att()))
    except Exception:  # noqa: BLE001
        return False


def ratio_class(own, his):
    if his <= 0:
        return "empty"
    r = own / his
    if r >= CMD1_STRONG:
        return "strong"
    if r <= CMD1_WEAK:
        return "weak"
    return "even"


def centre_band(tac, st, anchor, lat):
    """(low, high) lateral limits of the centre band."""
    ss = sorted(_lat(_p(u), anchor, lat) for u in tac.own(st) if tac.roles.get(u["id"]) == "line1")
    if len(ss) < 2:
        mid, half = 0.0, CMD1_CENTRE_HALF
    else:
        mid, half = (ss[0] + ss[-1]) / 2.0, max(CMD1_CENTRE_HALF, (ss[-1] - ss[0]) / 6.0)
    return mid - half, mid + half


from twai_unitq import lat_of as _lat   # P2b T15 M6


def sector_of(p, anchor, lat, band):
    s = _lat(p, anchor, lat)
    return "left" if s < band[0] else "right" if s > band[1] else "centre"


def _owners(groups):
    """uid -> (owner, group) of the first group that lists the unit (ARB0 rule)."""
    import twai_arbiter as ARB
    out = {}
    for g in groups or []:
        if not isinstance(g, dict):
            continue
        for uid in g.get("units") or []:
            if uid not in out:
                out[uid] = (ARB.owner_of(str(g.get("name") or ""))[0], g)
    return out


# CMD2b: group name prefix -> holder (the writers' own group names, as in twai_arbiter.OWNERS)
HOLDS = (("CH1 ", "CH1"), ("Guard general GE4", "GE4"), ("Spear guard SP3b", "SP3b"), ("Spear guard SP3", "SP3"),
         ("BF1 ", "BF1"))


def _cmd2b():
    G = _ext("twai_cmdgoal")
    return bool(G is not None and getattr(G, "CMD2B_ON", False))


def held_by(tac, uid, g):
    """CMD2b: who holds own unit uid this tick, or None. Group name of its writer (CH1 wait or break off, GE4 escort,
    SP3b guard, BF1), the GE4 slot of the general, the FL1 wait note, the BF1 unit set, a CMD5 loan."""
    name = str((g or {}).get("name") or "")
    for pre, who in HOLDS:
        if name.startswith(pre):
            return who
    note = str((getattr(tac, "notes", None) or {}).get(uid) or "")
    GP = sys.modules.get("twai_genpos")
    if name == "General" and "(GE4)" in note and getattr(GP, "GE4_ON", False):   # GE4 rewrote the slot
        return "GE4"
    if "(FL1)" in note:
        return "FL1"
    if uid in ((tac.__dict__.get("_bf1") or {}).get("units") or ()):
        return "BF1"
    if uid in ((tac.__dict__.get("_cmd5") or {}).get("loans") or ()):
        return "CMD5"
    return None


def _rider(tac, u, T):
    """Cavalry (riders, chariots, the general's horse); elephants are not riders here."""
    return T.is_cav(tac.db.role_of(u)) or u.get("kind") == "cav"


def formations():
    """The formation names of this switch state (CMD1b adds elephants and chariots)."""
    return FORMATIONS_B if CMD1B_ON else FORMATIONS


def _large(tac, u):
    """CMD1b: "elephants" or "chariots" by the unit role from the variant json, else None."""
    try:
        r = tac.db.role_of(u)
    except Exception:
        return None
    return {"elephant": "elephants", "chariot": "chariots"}.get(r)


def _formation(tac, u, T):
    role = tac.roles.get(u["id"])
    if role in ("general", "guard") or tac.is_general(u):
        return "general"
    if CMD1B_ON:
        big = _large(tac, u)
        if big:
            return big
    if role in ("hammer_left", "hammer_right") or _rider(tac, u, T):
        return "cavalry"
    if role == "missile" or T.is_missile(tac.db.role_of(u)):
        return "missiles"
    if role in ("line1", "line2", "reserve"):
        return role
    return None


def build(tac, st, groups=None):
    """The board dict of this tick (also updates the men history)."""
    T = _T(tac)
    contact = getattr(T, "CONTACT", 25.0)
    now = st["tick"]
    mem = _mem(tac)
    fwd, lat = tac.axes()
    anchor = tuple(tac.anchor)
    band = centre_band(tac, st, anchor, lat)
    land = [u for u in st["units"] if u.get("kind") != "ship"]
    own_all = [u for u in land if u["side"] == "A"]
    own = [u for u in own_all if tac.alive(u)]
    his_all = [e for e in land if e["side"] == "E" and e["men"] > 0]
    if VI.VIS1_ON:   # VIS1: only known enemies (visible, hidden shooters, ghosts at the last seen spot)
        his_all = [e for e in VI.known(tac, st) if e.get("kind") != "ship" and e["men"] > 0]
    his = [e for e in his_all if not e["routing"]]
    sec = {u["id"]: sector_of(_p(u), anchor, lat, band) for u in own_all + his_all}
    in_contact = {u["id"] for u in own if any(_d(_p(u), _p(e)) < contact for e in his)}
    arrival = RA.update(tac, own, his, sec, now, ratio_class, contact)   # CMD1 fix 15.12.: arrival groups count in the nearest own sector
    # losses: men history per own unit (dead and routing units too)
    loss = {s: 0 for s in SECTORS}
    for u in own_all:
        h = [x for x in mem["hist"].get(u["id"], []) if now - x[0] <= CMD1_LOSS_S] + [(now, u["men"])]
        mem["hist"][u["id"]] = h
        loss[sec[u["id"]]] += max(0, h[0][1] - h[-1][1])
    sectors = {}
    for s in SECTORS:
        mine = [u for u in own if sec[u["id"]] == s]
        foes = [e for e in his if sec[e["id"]] == s]
        op, hp = sum(tac.power(u) for u in mine), sum(tac.power(e) for e in foes)
        rp, far = RC.sector(tac, mine, foes, in_contact, contact)   # CMD1 fix 15.12.: ratio and class by reach (twai_cmdreach)
        free = []
        for e in foes:
            if not _rider(tac, e, T) or (any(_d(_p(e), _p(u)) < contact for u in own) and not (
                    RP.REPLY1_ON and RP.free_at(tac, st, e, own) <= RP.REPLY1_BOARD_S)):   # REPLY1 (a): wins soon
                continue
            near = min(own, key=lambda u: _d(_p(e), _p(u)), default=None)
            free.append({"id": e["id"], "near": near["id"] if near else None,
                         "dist": round(_d(_p(e), _p(near))) if near else None})
        sectors[s] = {"own": [u["id"] for u in mine], "enemy": [e["id"] for e in foes],
                      "routing": [e["id"] for e in his_all if e["routing"] and sec[e["id"]] == s],
                      "hidden": [e["id"] for e in foes if e.get("visible") is False],
                      "own_power": round(op), "enemy_power": round(hp), "reach_power": round(rp), "far": far,
                      "ratio": round(rp / hp, 2) if hp > 0 else None, "cls": ratio_class(rp, hp),
                      "contact": sum(1 for u in mine if u["id"] in in_contact), "free_riders": free, "lost": loss[s]}
        sectors[s]["cls_stable"] = _stable(mem, s, sectors[s]["cls"], now)
    owners = _owners(groups)
    hold = _cmd2b()
    forms = {f: {"members": [], "units": {}, "sectors": [], "contact": 0, "power": 0} for f in formations()}
    for u in own:
        f = _formation(tac, u, T)
        if f is None:
            continue
        o, g = owners.get(u["id"], (None, None))
        F = forms[f]
        F["members"].append(u["id"])
        F["units"][u["id"]] = {"sector": sec[u["id"]], "men": u["men"], "contact": u["id"] in in_contact,
                               "owner": o, "target": (g or {}).get("target")}
        if hold:   # CMD2b: held members, e.g. [["A1.5", "CH1"]]
            h = held_by(tac, u["id"], g)
            F.setdefault("held", [])
            if h:
                F["units"][u["id"]]["held"] = h
                F["held"].append([u["id"], h])
        if sec[u["id"]] not in F["sectors"]:
            F["sectors"].append(sec[u["id"]])
        F["contact"] += u["id"] in in_contact
        F["power"] += tac.power(u)
    for F in forms.values():
        F["power"] = round(F["power"])
        F["sectors"] = [s for s in SECTORS if s in F["sectors"]]
    return {"tick": now, "band": [round(band[0]), round(band[1])], "sectors": sectors, "formations": forms,
            "arrival": arrival}


def _stable(mem, s, raw, now):
    """Hysteresis: the stable class follows the raw class only after CMD1_CLS_HOLD_S seconds (tick based).
    mem["was"][s] holds the old stable class on the tick it changes."""
    old = mem["stable"].get(s)
    mem["was"].pop(s, None)
    if old is None or raw == old:
        mem["stable"][s] = raw
        mem["cand"].pop(s, None)
        return raw
    c = mem["cand"].get(s)
    if c is None or c[0] != raw:
        c = mem["cand"][s] = (raw, now)
    if now - c[1] >= CMD1_CLS_HOLD_S:
        mem["stable"][s], mem["was"][s] = raw, old
        mem["cand"].pop(s, None)
        return raw
    return old


def sector_line(name, S):
    free = ", ".join("%s (%s %s m)" % (r["id"], r["near"], r["dist"]) for r in S["free_riders"])
    cls = S["cls_stable"] + ("" if S["cls"] == S["cls_stable"] else " (now %s)" % S["cls"])
    return "CMD1: %s own %d (%s) %d vs %d (%s) %d %s, contact %d%s%s, lost %d men/%d s" % (
        name, len(S["own"]), ",".join(S["own"]), S["own_power"], len(S["enemy"]), ",".join(S["enemy"]),
        S["enemy_power"], cls, S["contact"], RC.line_part(S) + ((", free enemy riders " + free) if free else ""),
        (", routing " + ",".join(S["routing"])) if S["routing"] else "", S["lost"], CMD1_LOSS_S)


def formation_line(name, F):
    parts = []
    for uid in F["members"]:
        m = F["units"][uid]
        parts.append("%s %s %s%s%s" % (uid, m["sector"][0].upper(), m["owner"] or "-",
                                       (">" + str(m["target"])) if m["target"] else "", "*" if m["contact"] else ""))
    held = F.get("held")   # CMD2b: only with the switch on and a held member
    return "CMD1: %s %d [%s] sectors %s, contact %d, power %d%s" % (
        name, len(F["members"]), ", ".join(parts), ",".join(F["sectors"]) or "-", F["contact"], F["power"],
        ", held %d/%d (%s)" % (len(held), len(F["members"]), ", ".join("%s %s" % (h, u) for u, h in held))
        if held else "")


def _log(tac, board, mem):
    now = board["tick"]
    for line in RA.take_lines(tac):   # CMD1 fix 15.12.: the arrival lines
        tac.log("CMD1: " + line)
    full = mem["last_log"] is None or now - mem["last_log"] >= CMD1_LOG_S
    for s in SECTORS:
        was = mem["was"].get(s)
        if full or was:
            tac.log(sector_line(s, board["sectors"][s]) + (" (was %s)" % was if was else ""))
    if full:
        mem["last_log"] = now
    form_full = mem["last_form"] is None or now - mem["last_form"] >= CMD1_FORM_LOG_S
    for f in board["formations"]:
        F = board["formations"][f]
        members = tuple(sorted(F["members"]))
        changed = f in mem["members"] and mem["members"][f] != members
        if changed or (form_full and members):
            tac.log(formation_line(f, F))
        mem["members"][f] = members
    if form_full:
        mem["last_form"] = now


def _ext(name):
    if name not in _EXT:
        try:
            _EXT[name] = importlib.import_module(name)
        except ModuleNotFoundError as e:
            if e.name != name:
                raise
            _EXT[name] = None
    return _EXT[name]


def update(tac, st, groups=None):
    """One tick: tac.board, CMD1 log lines, then the CMD2/CMD3 extension points. Never raises."""
    if not CMD1_ON:
        return None
    try:
        if not field(tac) or tac.anchor is None or getattr(tac, "face", None) is None:
            return None
        board = build(tac, st, getattr(tac, "last_groups", None) if groups is None else groups)
        tac.board = board
        mem = _mem(tac)
        _log(tac, board, mem)
        if VI.VIS1_ON:   # VIS1: the extensions read the known view (board enemy ids resolve to ghosts, not hidden units)
            st = dict(st, units=VI.units(tac, st), by_id=VI.by_id(tac, st))
        for name in EXTENSIONS:
            mod = _ext(name)
            if mod is not None and hasattr(mod, "update"):
                mod.update(tac, st, board)
        return board
    except Exception as e:  # noqa: BLE001
        try:
            mem = _mem(tac)
            if not mem["err"]:
                mem["err"] = True
                tac.log("CMD1 error: %s" % e)
        except Exception:  # noqa: BLE001
            pass
        return None
