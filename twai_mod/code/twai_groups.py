"""twai_groups.py - ADV7a: group model for the group-level Claude interface (ADV7_design.md section 1), measure only.

Pure: reads the tactician (roles, board, start plan state, CMD4 / CMD5 / PKW1 memories) and writes only its own memory
tac._adv7a. No hook in the tactician: the later ADV7b briefing (and the tests) call compute(tac, st, ask, keep_plan).
Never calls twai_command.build or update (build moves the CMD1 loss window and the class hysteresis), nor
twai_startplan._escort / line_order / state (they write hysteresis, the line order or tac.sp).

Own groups (each living own unit in exactly one group, first rule wins):
  general (CMD1 formation general: general and guard, plus the start plan escort), elephants, chariots (CMD1b),
  ambush (role ambush, AM1), cavalry_left / cavalry_right or cavalry (CMD1 formation cavalry: hammer_left,
  hammer_right, other riders by side; missile riders stay here), missiles (missile foot and artillery), line2,
  reserve, and line 1 by CMD1 sector: left_wing, centre, right_wing; the PKW1 block (twai_pikewall.block_ids, line 2
  or reserve members of the wall too) always in centre, never split; at most
  ADV7A_LINE_MAX line 1 units form one group "line". Units without a formation join line 1 by sector.
His groups (left and right as seen from our army): foe_general (his general and his units within ADV7A_GEN_NEAR_M),
  foe_front2 (TWO1 second side), foe_riders (FC1 clusters; foe_riders_1, _2 when split), foe_missiles, foe_reserve
  (more than ADV7A_RESERVE_M behind his line: LA1 line centre, else the centre of his rest), foe_left, foe_centre,
  foe_right (CMD1 sectors).
Freeze: own membership is kept per ask in tac._adv7a["groups"][ask]; with keep_plan the last membership carries over and
  units only leave (dead, routed). Re-formed at keep_plan false, when a group is empty or a new own unit has no group.
  His groups are formed anew at every ask. Status per own unit: "now helping X" (CMD5a loan) and "ahead" (further
  ahead than CO1's lead); membership stays.
Key units (at most ADV7A_KEY_MAX): generals, elephants, chariots, artillery, near break (H1 score at
  twai_breakuse.HAMMER_BONUS_AT or more), isolated (twai_detail2.clusters with twai_detail.DD_GAP_M), hidden shooters.
Group matchup: grade = power weighted mean of twai_elstrength.score over all member pairs, graded with
  twai_startplan.VERDICT_WIN and twai_elstrength.grade5 (EL6_ON); "never" pairs listed; ratio = sum of
  twai_gangpower.strength times flank_u (as twai_elstrength.gang); time = twai_detailstrike.t_fight (DD2, an estimate).
  Cavalry rows: against foe_riders (superior at twai_cavhold.CH1_ARMY_R) and foe_missiles (can catch).
Tipping (at most ADV7A_TIP_MAX): board sectors in contact; class change, open CMD3 requests, then the ratio farthest
  from even. H1 slope is not used (no score history without a hook).
Log "ADV7a:" lines per compute call. Switch ADV7A_ON (computes only)."""
import math
import sys

ADV7A_ON = True
ADV7A_LINE_MAX = 2          # orchestrator 01.12. (owner question 5): fewer than 3 line 1 units = one group "line", no wings
ADV7A_GEN_NEAR_M = 40.0     # design: his units this close to his general join foe_general
ADV7A_RESERVE_M = 40.0      # design (SP.start_text LINES rule): his foot this far behind his line is foe_reserve
ADV7A_KEY_MAX = 8           # design: key units at most
ADV7A_TIP_MAX = 3           # design: tipping pairs at most

OWN_ORDER = ("left_wing", "line", "centre", "right_wing", "line2", "reserve", "cavalry_left", "cavalry",
             "cavalry_right", "missiles", "general", "elephants", "chariots", "ambush")
SECTOR_GROUP = {"left": "left_wing", "centre": "centre", "right": "right_wing"}
FOE_SECTOR = {"left": "foe_left", "centre": "foe_centre", "right": "foe_right"}


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _T(tac):
    return sys.modules.get(type(tac).__module__) or _mod("twai_tactics")


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _mem(tac):
    m = tac.__dict__.get("_adv7a")
    if m is None:
        m = tac.__dict__["_adv7a"] = {"groups": {}, "last": None, "err": False}
    return m


def _frame(tac, st):
    """(anchor, fwd, lat, band): the CMD1 sector frame; the band of the board when there is one (no CMD1 build)."""
    CM = _mod("twai_command")
    fwd, lat = tac.axes()
    anchor = tuple(tac.anchor)
    b = getattr(tac, "board", None)
    band = tuple(b["band"]) if isinstance(b, dict) and b.get("band") else CM.centre_band(tac, st, anchor, lat)
    return anchor, fwd, lat, band


def _sector(u, fr):
    return _mod("twai_command").sector_of(_p(u), fr[0], fr[2], fr[3])


# ---------------------------------------------------------------- own groups
def own_groups(tac, st, fr=None):
    """name -> [ids] of the living own units (empty groups left out), formed now."""
    CM, T = _mod("twai_command"), _T(tac)
    fr = fr or _frame(tac, st)
    own = tac.own(st)
    sp = getattr(tac, "sp", None) or {}
    esc = sp.get("escort")
    block = _mod("twai_pikewall").block_ids(tac, st)
    out = {k: [] for k in OWN_ORDER}
    line, cav = [], []
    for u in sorted(own, key=lambda u: u["id"]):
        f = CM._formation(tac, u, T)
        role = tac.roles.get(u["id"])
        if f == "general" or (u["id"] == esc and role in ("line2", "reserve")):
            out["general"].append(u["id"])
        elif f in ("elephants", "chariots"):
            out[f].append(u["id"])
        elif role == "ambush":
            out["ambush"].append(u["id"])
        elif f == "cavalry":
            cav.append(u)
        elif f == "missiles" or (f in ("line2", "reserve") and u["id"] not in block):   # the block stays in line 1
            out[f].append(u["id"])
        else:
            line.append(u)
    side = {}
    for u in cav:
        r = tac.roles.get(u["id"])
        side[u["id"]] = "left" if r == "hammer_left" else "right" if r == "hammer_right" else (
            "left" if tac.lat_of(u, fr[0], fr[2]) < 0 else "right")
    if len(set(side.values())) == 2:
        for u in cav:
            out["cavalry_" + side[u["id"]]].append(u["id"])
    else:
        out["cavalry"] = [u["id"] for u in cav]
    line.sort(key=lambda u: tac.lat_of(u, fr[0], fr[2]))
    if len(line) <= ADV7A_LINE_MAX:
        out["line"] = [u["id"] for u in line]
    else:
        for u in line:
            s = "centre" if u["id"] in block else _sector(u, fr)
            out[SECTOR_GROUP[s]].append(u["id"])
    return {k: v for k, v in out.items() if v}


# ---------------------------------------------------------------- his groups
def _his_line_ref(tac, st, rest, line1):
    """His line centre: LA1 line fit through his foot near our line 1, else the centre of `rest`."""
    LA = _mod("twai_linealign")
    try:
        fit = LA.enemy_line(LA.enemy_foot(tac, st, line1, rest)) if line1 else None
    except Exception:  # noqa: BLE001
        fit = None
    if fit:
        return fit[0]
    return (sum(u["x"] for u in rest) / len(rest), sum(u["z"] for u in rest) / len(rest))


def foe_groups(tac, st, fr=None):
    """name -> [ids] of his living, known (tac.foes) units, formed now."""
    CM, T = _mod("twai_command"), _T(tac)
    fr = fr or _frame(tac, st)
    foes = sorted(tac.foes(st), key=lambda e: e["id"])
    left = list(foes)
    out = {}

    def take(name, units):
        ids = {u["id"] for u in units}
        if ids:
            out[name] = sorted(ids, key=lambda i: (len(i), i))
            left[:] = [u for u in left if u["id"] not in ids]

    gens = [e for e in foes if tac.is_general(e)]
    gen = next((e for e in gens if e["id"].endswith("1.1")), None) or (gens[0] if gens else None)
    if gen is not None:
        take("foe_general", [e for e in foes if _d(_p(e), _p(gen)) <= ADV7A_GEN_NEAR_M])
    TWO = _mod("twai_twofront")
    own = tac.own(st)
    if TWO.TWO1_ON and own and left:
        sides, _ = TWO.sides(tac, TWO.known(left))
        if len(sides) >= 2 and TWO.two_sides(TWO._centre(own), TWO._centre(sides[0]), TWO._centre(sides[1]))[0]:
            take("foe_front2", sides[1])
    riders = [e for e in left if CM._rider(tac, e, T)]
    cls = _mod("twai_frontface").clusters(riders)
    if len(cls) == 1:
        take("foe_riders", cls[0])
    else:
        cls.sort(key=lambda c: (-sum(tac.power(e) for e in c), min(e["id"] for e in c)))
        for i, c in enumerate(cls):
            take("foe_riders_%d" % (i + 1), c)
    take("foe_missiles", [e for e in left if T.is_missile(tac.db.role_of(e))])
    if left:
        ref = _his_line_ref(tac, st, left, tac.with_role(st, "line1"))
        take("foe_reserve", [e for e in left if _dot((e["x"] - ref[0], e["z"] - ref[1]), fr[1]) > ADV7A_RESERVE_M])
    for s, name in FOE_SECTOR.items():
        take(name, [e for e in left if _sector(e, fr) == s])
    return out


# ---------------------------------------------------------------- freeze per ask
def _alive_ids(tac, st):
    return {u["id"] for u in tac.own(st)}


def freeze(tac, st, ask, keep_plan=True, fr=None):
    """Own membership of this ask (kept in tac._adv7a["groups"][ask]); with keep_plan the last membership carries
    over, units only leave. -> (groups, re-formed yes/no)."""
    m = _mem(tac)
    alive = _alive_ids(tac, st)
    last = m["groups"].get(m["last"]) if m["last"] is not None else None
    if last is not None and (st.get("tick") or 0) < (last.get("tick") or 0):   # new battle: time went backwards
        m["groups"], m["last"], last = {}, None, None
    if keep_plan and last is not None:
        kept = {k: [x for x in v if x in alive] for k, v in last["own"].items()}
        held = {x for v in kept.values() for x in v}
        if all(kept.values()) and alive <= held:
            m["groups"][ask] = {"tick": st.get("tick"), "own": kept, "formed": last["formed"]}
            m["last"] = ask
            return kept, False
    g = own_groups(tac, st, fr)
    m["groups"][ask] = {"tick": st.get("tick"), "own": g, "formed": st.get("tick")}
    m["last"] = ask
    return g, True


def status(tac, st, groups):
    """uid -> note for own units the engine moved without changing membership: "now helping X", "ahead"."""
    out = {}
    b = getattr(tac, "board", None)
    loans = (b.get("loans") if isinstance(b, dict) else None) or (tac.__dict__.get("_cmd5") or {}).get("loans") or {}
    for uid, rec in loans.items():
        if rec.get("to"):
            out[uid] = "now helping %s" % rec["to"]
    CO, LK = _mod("twai_formation"), _mod("twai_linekeep")
    try:
        s, v, _f = CO.reference(tac, st, getattr(tac, "last_groups", None) or [], tac.foes(st))
    except Exception:  # noqa: BLE001
        s, v = None, None
    if s is not None and v:
        fwd, lead = LK.axes(tac)[0], CO.CO1_AHEAD_S * v
        line = {x for k in ("left_wing", "centre", "right_wing", "line", "line2") for x in groups.get(k, ())}
        for u in tac.own(st):
            if u["id"] in line and u["id"] not in out and _dot(_p(u), fwd) - s > lead:
                out[u["id"]] = "ahead"
    return out


# ---------------------------------------------------------------- matchups
def matchup(tac, ours, his):
    """Group matchup of own units against his units (lists of unit dicts), or None when one side is empty."""
    if not ours or not his:
        return None
    SP, ES, GP, DS = _mod("twai_startplan"), _mod("twai_elstrength"), _mod("twai_gangpower"), _mod("twai_detailstrike")
    tw = ts = 0.0
    never, catch = [], False
    for a in ours:
        for e in his:
            w = max(1e-6, tac.power(a) * tac.power(e))
            tw += w
            ts += w * ES.score(tac, a, e)
            v, k = SP.verdict(tac, a, e)
            if v == "never":
                never.append("%s-%s" % (a["id"], e["id"]))
            catch = catch or k == "y"
    s = ts / tw
    v = "wins" if s > SP.VERDICT_WIN else "loses" if s < -SP.VERDICT_WIN else "even"
    if ES.EL6_ON:
        v = ES.grade5(v, s)
    r = sum(GP.strength(tac, u, his[0], his[1:]) for u in ours) * GP.flank_u(tac, ours, his)
    first = "he" if r > 1.0 else "we" if r < 1.0 else None
    t = DS.t_fight(r if r >= 1.0 else 1.0 / max(1e-6, r))
    return {"grade": v, "score": round(s, 1), "never": never, "catch": catch, "ratio": round(r, 2),
            "first": first, "t_s": round(t)}


def _units(st, ids):
    by = st.get("by_id") or {}
    return [by[x] for x in ids if x in by and (by[x].get("men") or 0) > 0 and not by[x].get("routing")]


def matchups(tac, st, own, foe):
    """Rows {own, foe, ...matchup} for the meeting pairs: line groups against his sector groups, cavalry groups
    against his riders (superior) and his missiles (catch)."""
    rows = []

    def add(o, fs, extra=None):
        his = [u for f in fs for u in _units(st, foe.get(f, ()))]
        r = matchup(tac, _units(st, own.get(o, ())), his)
        if r is not None:
            r.update({"own": o, "foe": "+".join(f for f in fs if foe.get(f))})
            r.update(extra(r) if extra else {})
            rows.append(r)
    for s in ("left", "centre", "right"):
        add(SECTOR_GROUP[s], [FOE_SECTOR[s]])
    add("line", [FOE_SECTOR[s] for s in ("left", "centre", "right")])
    CH = _mod("twai_cavhold")
    for c in ("cavalry_left", "cavalry", "cavalry_right"):
        for f in sorted(k for k in foe if k.startswith("foe_riders")):
            add(c, [f], lambda r: {"superior": r["ratio"] >= CH.CH1_ARMY_R})
        add(c, ["foe_missiles"])
    return rows


# ---------------------------------------------------------------- key units and tipping
def key_units(tac, st):
    """[(uid, why)] at most ADV7A_KEY_MAX, both sides, in the design's order."""
    BU, D2, DT = _mod("twai_breakuse"), _mod("twai_detail2"), _mod("twai_detail")
    own, foes = tac.own(st), tac.foes(st)
    alle = own + foes
    out, seen = [], set()

    def put(u, why):
        if u["id"] not in seen and len(out) < ADV7A_KEY_MAX:
            seen.add(u["id"])
            out.append((u["id"], why))
    for u in alle:
        if tac.is_general(u):
            put(u, "general")
    for kind in ("elephant", "chariot", "artillery"):
        for u in alle:
            if tac.db.role_of(u) == kind:
                put(u, kind)
    for u in alle:
        sc = BU.score(tac, u)
        if sc is not None and sc >= BU.HAMMER_BONUS_AT:
            put(u, "near break (%d)" % sc)
    for side in (own, foes):
        cls = D2.clusters(side, DT.DD_GAP_M)
        if len(cls) > 1:
            for c in cls:
                if len(c) == 1:
                    put(c[0], "isolated")
    T = _T(tac)
    for e in foes:
        if (e.get("visible") is False or e.get("hidden")) and T.is_missile(tac.db.role_of(e)):
            put(e, "hidden shooter")
    return out


def tipping(tac, st, own, rows):
    """At most ADV7A_TIP_MAX sector pairs where the fight may tip: from the board (class change, open CMD3 requests,
    the ratio farthest from even). [] without a board."""
    b = getattr(tac, "board", None)
    if not isinstance(b, dict) or not b.get("sectors"):
        return []
    DS = _mod("twai_detailstrike")
    reqs = ((b.get("msgs") or {}).get("requests") or [])
    out = []
    for s, S in b["sectors"].items():
        r = S.get("ratio")
        if not S.get("contact") or not r:
            continue
        rq = [q for q in reqs if q.get("sector") == s and not q.get("answered")]
        g = SECTOR_GROUP.get(s) if SECTOR_GROUP.get(s) in own else ("line" if "line" in own else None)
        first = "he" if r > 1.0 else "we" if r < 1.0 else None
        t = round(DS.t_fight(r if r >= 1.0 else 1.0 / r))
        harm = [q["harm_s"] for q in rq if q.get("harm_s")]
        if first == "we" and harm:
            t = round(min([t] + harm))
        out.append({"sector": s, "own": g, "foe": FOE_SECTOR[s], "ratio": r, "cls": S.get("cls"),
                    "was": S.get("cls_stable") if S.get("cls_stable") != S.get("cls") else None,
                    "lost": S.get("lost"), "requests": [q.get("unit") for q in rq], "first": first, "t_s": t})
    out.sort(key=lambda x: (x["was"] is None, not x["requests"], -abs(math.log(max(1e-6, x["ratio"])))))
    return out[:ADV7A_TIP_MAX]


# ---------------------------------------------------------------- entry
def _line(groups, notes=None):
    notes = notes or {}
    return "; ".join("%s %s" % (k, " ".join(x + ("(%s)" % notes[x] if x in notes else "") for x in v))
                     for k, v in groups.items())


def compute(tac, st, ask, keep_plan=True):
    """The group model of this ask: {ask, tick, own, foe, formed, status, key, matchups, tipping}; None when off, not
    a field battle or without a frame. Logs "ADV7a:" lines. Never raises."""
    if not ADV7A_ON:
        return None
    m = None
    try:
        m = _mem(tac)
        if not _mod("twai_command").field(tac) or tac.anchor is None or getattr(tac, "face", None) is None:
            return None
        fr = _frame(tac, st)
        own, formed = freeze(tac, st, ask, keep_plan, fr)
        foe = foe_groups(tac, st, fr)
        notes = status(tac, st, own)
        rows = matchups(tac, st, own, foe)
        res = {"ask": ask, "tick": st.get("tick"), "own": own, "foe": foe, "formed": formed, "status": notes,
               "key": key_units(tac, st), "matchups": rows, "tipping": tipping(tac, st, own, rows)}
        m["groups"][ask]["result"] = res
        tac.log("ADV7a: ask %s groups %s: %s | his %s" % (ask, "formed" if formed else "kept", _line(own, notes),
                                                           _line(foe)))
        tac.log("ADV7a: key %s; matchups %s; tipping %s" % (
            ", ".join("%s %s" % k for k in res["key"]) or "none",
            "; ".join("%s vs %s %s r%.2f" % (r["own"], r["foe"], r["grade"], r["ratio"]) for r in rows) or "none",
            "; ".join("%s r%.2f" % (x["sector"], x["ratio"]) for x in res["tipping"]) or "none"))
        return res
    except Exception as e:  # noqa: BLE001
        try:
            if m is not None and not m["err"]:
                m["err"] = True
                tac.log("ADV7a error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass
        return None
