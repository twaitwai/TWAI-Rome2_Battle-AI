"""twai_grouporder.py - ADV7c: Claude's group answer becomes hints for TWAI's engine, plus a "must" flag for Claude's
final word (ADV7_design.md section 3). Owner rule 01.12.: Claude advises, TWAI executes; hard safety rules go first.

Master switch ADV7_ON (default False: it swaps Claude's whole interface; the owner turns it on for a test battle). It
gates the group schema (schema), the group briefing (twai_groupbrief, ADV7b), the group prompt (twai_groupprompt,
ADV7p) and the expansion here. Only plain field battles (kind None, field, ambush; no settlement, fort or siege).
Off: schema, system prompt and briefing are byte identical to the per-unit interface.

Answer (schema): intent, keep_plan, posture, general_hunt, hammer_side, min_reserve, abilities, orders [{group, do,
target, side, units, must, seconds}], priorities, threats [{from, to}], terrain [{place, use}] (ambush battles keep
ambush_point). expand() turns it into today's plan dict before set_plan uses it, so SP.apply and PTC.take stay unchanged:
  focus from priorities (foe groups expanded to ids) plus the attack targets; opposite from the group pairs in the
  deployed order (attack and pin of a line group); general_hunt and the escort kept from the running plan unless the
  answer changes them (a threat on the general picks a plain spear escort); key_terrain from terrain; abilities become
  ability directives of the general. keep_plan true: focus, opposite, hunt and escort go straight into the start plan
  state (set_plan reads only directives and tasks then).
Hints reach CMD2 (twai_cmdgoal.compute, one line; its 5 s hysteresis stays): attack by a line group = main sector and
  task break there (checked by CMD2b _checked); hold, delay, pin = that sector's task; refuse = hold (the step back
  is ADV7w, shown "not yet executed"); cavalry attack = "hammer <sector of the target>"; missiles attack = "support
  <sector>"; elephants or chariots attack = "break <sector>"; reserve_to = "commit <side>"; relieve = CMD2's own
  "relieve". Hints act in the army goals attack, hold, break the stand-off and win time, never in save the army or
  pursue. The sector of an order is the majority CMD1 sector of its own units when the answer arrives.
must (at most ADV7C_MUST_MAX per answer, seconds 30 to 90): the old executing path, so it makes "Plan:" or "Claude:"
  groups: line attack = PT1 attack task per member on its pair; pin = PT1 hold_off; missiles = PT1 shoot; riders,
  elephants, chariots attack = directive attack; hold, refuse, delay = directive hold; reserve_to = directive move
  (reserve units only: two line 2 moves would move the whole line); hunt = directive attack per named unit (at most 3).
  Intake rules still refuse (HS1, cavalry 1.3, GW3, NR1, PT1 refuse) and emergencies win. Must units skip the ADV2 and
  ADV45 hint conversion (must_unit).
hide: FD1 (twai_forestdet) through its hint input: role "ambush" for the named units and a key_terrain "hide" point at
  a forest place of TERRAIN OPTIONS. Refused via ADV3 (ENGINE REFUSED) when FD1 is off, the place is no forest, FD1
  already had its job, the phase is engage, or no unit can hide; when FD1 does not start within ADV7C_HIDE_WAIT_S the
  roles go back and Claude hears it. anchor (ADV7t) is not built: refused via ADV3.
State tac._adv7c {"orders": {group: order}, "must": {uid: until}, "keep", "hide", "tick", "err"}. Log "ADV7c: ...",
"ADV7c error: ..." once per battle. Never raises."""
import math
import sys

ADV7_ON = True             # 01.12. owner: on (group-level Claude interface; off restores the old interface byte for byte)
ADV7C_MUST_MAX = 2         # guessed (owner question 3): must orders per answer
ADV7C_MUST_S = (30, 90)    # design: life of a must order (or until the target routs)
ADV7C_MUST_DEFAULT_S = 60  # as a directive without seconds
ADV7C_HIDE_WAIT_S = 20     # guessed: FD1 must start the detachment this soon after a hide order, else the roles go back
ADV7C_BACK_M = 35.0        # guessed: a must reserve_to stands this far behind our line 1 in that sector

FIELD = (None, "field", "ambush")
DOS = ("attack", "hold", "refuse", "pin", "delay", "reserve_to", "relieve", "hunt", "anchor", "hide")
USES = ("hold", "take", "avoid", "anchor_left", "anchor_right", "hide")
SIDES = ("left", "centre", "right")
LINE_GROUPS = ("left_wing", "centre", "right_wing", "line")
CAV_GROUPS = ("cavalry_left", "cavalry", "cavalry_right")
LARGE_GROUPS = ("elephants", "chariots")
OLD_KEYS = ("roles", "directives", "tasks", "opposite", "escort", "focus")   # a per-unit plan (default, LV1, WD3)
SECTOR_TASK = {"hold": "hold", "refuse": "hold", "delay": "delay", "pin": "pin"}
NOT_YET = "not yet executed (wing posture ADV7w)"


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _now(tac, st=None):
    return (st or {}).get("tick") or getattr(tac, "tick", None) or 0


def _mem(tac, now=None):
    m = tac.__dict__.get("_adv7c")
    if m is None or (now is not None and m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_adv7c"] = {"orders": {}, "must": {}, "keep": False, "hide": None, "tick": None,
                                      "err": False}
    if now is not None:
        m["tick"] = now
    return m


def _err(tac, e):
    try:
        m = _mem(tac)
        if not m["err"]:
            m["err"] = True
            tac.log("ADV7c error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _note(tac, key, what, text):
    """ENGINE REFUSED line of the next briefing (ADV3)."""
    try:
        _mod("twai_advtell").note(tac, key, "ADV7c", what, text)
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------- switch and schema
def on_battle(battle):
    """ADV7 acts in this battle: switch on and a plain field battle (no settlement, fort or siege; ADV7s later)."""
    if not ADV7_ON:
        return False
    try:
        kind = (battle or {}).get("kind")
        return kind in FIELD and _mod("twai_fort").prompt_kind(battle) in FIELD
    except Exception:  # noqa: BLE001
        return False


def on(tac):
    try:
        return on_battle(getattr(tac, "battle", None)) and not (tac.siege_known_def() or tac.siege_known_att())
    except Exception:  # noqa: BLE001
        return False


def schema(tac, s):
    """Hook twai_startplan.schema: the group answer schema (switch on, plain field battle), else s unchanged."""
    if not on(tac):
        return s
    try:
        SP = _mod("twai_startplan")
        st = {"type": "string"}
        p = {"intent": st, "keep_plan": {"type": "boolean"},
             "posture": {"type": "string", "enum": ["attack", "defend"]},
             "general_hunt": {"type": "string", "enum": list(SP.HUNTS)},
             "hammer_side": {"type": "string", "enum": ["left", "right", "both"]},
             "min_reserve": {"type": "integer"},
             "orders": {"type": "array", "items": {
                 "type": "object", "additionalProperties": False, "required": ["group", "do"],
                 "properties": {"group": st, "do": {"type": "string", "enum": list(DOS)}, "target": st,
                                "side": {"type": "string", "enum": list(SIDES)},
                                "units": {"type": "array", "items": st, "maxItems": 3},
                                "must": {"type": "boolean"}, "seconds": {"type": "number"}}}},
             "priorities": {"type": "array", "items": st},
             "threats": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                    "required": ["from", "to"], "properties": {"from": st, "to": st}}},
             "terrain": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                    "required": ["place", "use"],
                                                    "properties": {"place": st,
                                                                   "use": {"type": "string", "enum": list(USES)}}}}}
        names = SP.ability_names(tac)
        if names and not _mod("twai_genfind").no_general(tac):
            p["abilities"] = {"type": "array", "items": {"type": "string", "enum": names}}
        if (getattr(tac, "battle", None) or {}).get("kind") == "ambush":   # ambush battles keep it until ADV7h
            p["ambush_point"] = s["properties"].get("ambush_point") or {"type": "array", "items": {"type": "number"},
                                                                         "minItems": 2, "maxItems": 2}
        return {"type": "object", "additionalProperties": False, "required": ["intent", "keep_plan"], "properties": p}
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return s


# ---------------------------------------------------------------- groups and sectors
def is_group(plan):
    return isinstance(plan, dict) and not any(k in plan for k in OLD_KEYS)


def groups_of(tac, st):
    """(own, his) groups of the briefing Claude answered (ADV7b ask), else formed now; living units only."""
    GR = _mod("twai_groups")
    res = None
    try:
        ask = (tac.__dict__.get("_adv7b") or {}).get("ask")
        res = (((tac.__dict__.get("_adv7a") or {}).get("groups") or {}).get(ask) or {}).get("result")
    except Exception:  # noqa: BLE001
        res = None
    if res is None:
        res = GR.compute(tac, st, "adv7c %s" % _now(tac, st), keep_plan=True)
    if res is None:
        return {}, {}
    by = st.get("by_id") or {}

    def live(g):
        out = {}
        for k, v in g.items():
            ids = [x for x in v if x in by and tac.alive(by[x])]
            if ids:
                out[k] = ids
        return out
    return live(res["own"]), live(res["foe"])


def _frame(tac, st):
    try:
        return _mod("twai_groups")._frame(tac, st)
    except Exception:  # noqa: BLE001
        return None


def sector(tac, st, ids, fr=None):
    """Majority CMD1 sector of the units (own or his), None without a frame or units."""
    fr = fr or _frame(tac, st)
    by = st.get("by_id") or {}
    us = [by[x] for x in ids if x in by]
    if fr is None or not us:
        return None
    GR = _mod("twai_groups")
    n = {}
    for u in us:
        s = GR._sector(u, fr)
        n[s] = n.get(s, 0) + 1
    return max(SIDES, key=lambda s: (n.get(s, 0), s == "centre"))


def _lat(tac, st, uid, fr):
    u = (st.get("by_id") or {}).get(uid)
    return tac.lat_of(u, fr[0], fr[2]) if u and fr else 0.0


def pairs(tac, st, ids, t_ids, fr=None):
    """Own line units against his units in the deployed left-to-right order (cyclic when he has fewer)."""
    fr = fr or _frame(tac, st)
    a = sorted(ids, key=lambda x: _lat(tac, st, x, fr))
    e = sorted(t_ids, key=lambda x: _lat(tac, st, x, fr))
    if not a or not e:
        return []
    if len(e) >= len(a):
        k = (len(e) - len(a)) // 2   # the middle part of his longer line
        return list(zip(a, e[k:k + len(a)]))
    return [(x, e[min(len(e) - 1, i * len(e) // len(a))]) for i, x in enumerate(a)]


def _nearest(st, uid, t_ids):
    by = st.get("by_id") or {}
    u = by.get(uid)
    ts = [by[x] for x in t_ids if x in by]
    if u is None or not ts:
        return None
    return min(ts, key=lambda e: _d(_p(u), _p(e)))["id"]


# ---------------------------------------------------------------- expansion (set_plan hook)
def expand(tac, plan, st):
    """Hook Tactician.set_plan: a group answer becomes today's plan dict (in place). Returns warnings."""
    if not ADV7_ON or not is_group(plan) or not on(tac):
        return []
    try:
        return _expand(tac, plan, st)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return []


def _secs(o):
    s = o.get("seconds")
    s = float(s) if isinstance(s, (int, float)) and s > 0 else ADV7C_MUST_DEFAULT_S
    return max(ADV7C_MUST_S[0], min(ADV7C_MUST_S[1], s))


def _resolve(tac, st, o, own, foe, foes, warn):
    """One order -> record, or None (refused, told via ADV3)."""
    g, do, tg = str(o.get("group") or ""), o.get("do"), o.get("target")
    now = _now(tac, st)
    ownids = {u["id"] for u in tac.own(st)}
    if do not in DOS:
        return None
    if do in ("hunt", "hide") and o.get("units"):
        ids = [x for x in o["units"] if x in ownids][:3]
    else:
        ids = list(own.get(g) or ())
        if do in ("hunt", "hide"):
            ids = ids[:3]
    if not ids:
        text = "order %s %s %s: no own group or unit of that name (use the group names of YOUR GROUPS)" % (g, do, tg or "")
        warn.append(text)
        _note(tac, g or "?", do, text)
        return None
    t_ids = list(foe.get(tg) or ()) if tg else []
    if tg and not t_ids and tg in foes:
        t_ids = [tg]
    side = o.get("side") if o.get("side") in SIDES else None
    return {"group": g, "do": do, "target": tg if t_ids else None, "t_ids": t_ids, "ids": ids, "side": side,
            "sector": side or sector(tac, st, ids), "t_sector": sector(tac, st, t_ids) if t_ids else None,
            "must": bool(o.get("must")), "t0": now, "until": now + _secs(o), "status": "hint", "place": None}


def _expand(tac, plan, st):
    now = _now(tac, st)
    m = _mem(tac, now)
    SP = _mod("twai_startplan")
    sp = SP.state(tac)
    warn = []
    keep = bool(plan.get("keep_plan")) and getattr(tac, "plan", None) is not None
    own, foe = groups_of(tac, st)
    foes = {e["id"] for e in tac.foes(st)}
    fr = _frame(tac, st)
    if not keep:
        m["orders"], m["must"] = {}, {}
    m["keep"] = keep
    dirs, tasks, opp, focus, roles_set, kt, hunted = [], [], {}, [], {}, [], []
    musts = 0
    places = (tac.__dict__.get("_adv7b") or {}).get("places") or {}
    for o in plan.get("orders") or ():
        if not isinstance(o, dict):
            continue
        r = _resolve(tac, st, o, own, foe, foes, warn)
        if r is None:
            continue
        if r["must"]:
            if musts >= ADV7C_MUST_MAX:
                r["must"] = False
                warn.append("must of %s %s dropped: at most %d must orders per answer (it stays a hint)" % (
                    r["group"], r["do"], ADV7C_MUST_MAX))
            else:
                musts += 1
        g, do, sec = r["group"], r["do"], r["until"] - now
        if do == "attack" and not r["t_ids"]:
            text = "order %s attack %s: no enemy group or unit of that name" % (g, o.get("target") or "-")
            warn.append(text)
            _note(tac, g, do, text)
            continue
        if do == "attack":
            for x in r["t_ids"]:
                if x not in focus:
                    focus.append(x)
            if g in LINE_GROUPS or g in ("line2", "reserve"):
                pr = pairs(tac, st, r["ids"], r["t_ids"], fr)
                r["pairs"] = pr
                for a, e in pr:
                    opp[a] = e
                if r["must"]:
                    tasks += [{"unit": a, "action": "attack", "target": e, "seconds": sec} for a, e in pr]
            elif r["must"] and g == "missiles":
                tasks += [{"unit": a, "action": "shoot", "target": _nearest(st, a, r["t_ids"]), "seconds": sec}
                          for a in r["ids"] if _nearest(st, a, r["t_ids"])]
            elif r["must"]:
                dirs += [{"unit": a, "action": "attack", "target": _nearest(st, a, r["t_ids"]), "seconds": sec}
                         for a in r["ids"] if _nearest(st, a, r["t_ids"])]
        elif do == "pin" and r["t_ids"] and (g in LINE_GROUPS):
            pr = pairs(tac, st, r["ids"], r["t_ids"], fr)
            r["pairs"] = pr
            for a, e in pr:
                opp[a] = e
            if r["must"]:
                tasks += [{"unit": a, "action": "hold_off", "target": e, "seconds": sec} for a, e in pr]
        elif do in ("hold", "refuse", "delay", "pin"):
            if r["must"]:
                dirs += [{"unit": a, "action": "hold", "seconds": sec} for a in r["ids"]]
        elif do in ("reserve_to", "relieve"):
            r["side"] = r["side"] or r["t_sector"]
            if r["must"]:
                pt = _behind(tac, st, r["side"] or "centre", fr)
                mov = [a for a in r["ids"] if tac.roles.get(a) not in ("line1", "line2")]
                if pt is None or len(mov) < len(r["ids"]):
                    r["must"] = False
                    warn.append("must %s %s: a must move only for reserve units (line 2 follows the line); kept as a hint"
                                % (g, do))
                else:
                    dirs += [{"unit": a, "action": "move", "x": round(pt[0], 1), "z": round(pt[1], 1), "seconds": sec}
                             for a in mov]
        elif do == "hunt":
            tgt = r["t_ids"][:1]
            if not tgt:
                text = "hunt by %s: no enemy unit or group %s" % (g, o.get("target") or "-")
                warn.append(text)
                _note(tac, g, do, text)
                continue
            hunted.append(tgt[0])
            if tgt[0] == _his_general(tac, st) and not plan.get("general_hunt"):
                plan["general_hunt"] = "missiles"   # guessed: a hunt hint on E1.1 lets the missiles shoot him first
            if r["must"]:
                dirs += [{"unit": a, "action": "attack", "target": _nearest(st, a, r["t_ids"]), "seconds": sec}
                         for a in r["ids"]]
        elif do == "anchor":
            text = "anchor %s on terrain: not built yet (ADV7t), the engine picks its own flank" % g
            r["status"] = "refused: " + text
            _note(tac, g, do, text)
        elif do == "hide":
            pl = places.get(str(o.get("target") or ""))
            ok, why = hide_ok(tac, st, r["ids"], pl)
            if not ok:
                text = "hide %s: %s" % (" ".join(r["ids"]), why)
                r["status"] = "refused: " + why
                warn.append(text)
                _note(tac, g, do, text)
            else:
                r["place"], r["status"] = o.get("target"), "hint waits for the forest detachment (FD1)"
                for a in r["ids"]:
                    roles_set[a] = "ambush"
                kt.append({"name": o.get("target"), "x": round(pl[1][0], 1), "z": round(pl[1][1], 1), "use": "hide"})
                m["hide"] = {"ids": list(r["ids"]), "t0": now, "old": {a: tac.roles.get(a) for a in r["ids"]},
                             "place": o.get("target")}
        if r["must"]:
            r["status"] = "must running"
            for a in r["ids"]:
                m["must"][a] = r["until"]
        elif r["status"] == "hint":
            r["status"] = _first_status(g, do)
        m["orders"][g] = r
    for t in plan.get("terrain") or ():
        pl = places.get(str((t or {}).get("place") or ""))
        if pl is None:
            warn.append("terrain %s: no place of that name in TERRAIN OPTIONS" % (t or {}).get("place"))
            continue
        use = t.get("use")
        if use == "hide":
            continue   # hide needs units: a hide order
        kt.append({"name": t["place"], "x": round(pl[1][0], 1), "z": round(pl[1][1], 1),
                   "use": "anchor_flank" if use in ("anchor_left", "anchor_right") else use})
        if use in ("anchor_left", "anchor_right"):
            _note(tac, t["place"], use, "terrain %s %s: anchor on terrain is not built yet (ADV7t)" % (t["place"], use))
    pri = []
    for p in plan.get("priorities") or ():
        ids = foe.get(p) or ([p] if p in foes else [])
        if not ids:
            warn.append("priority %s: no enemy group or unit of that name" % p)
        pri += ids
    focus = list(dict.fromkeys(hunted + pri + focus))   # hunt targets rank 1, Claude's priorities, attack targets
    esc = _escort_from_threats(tac, st, plan.get("threats") or (), own, foe, warn)
    gen = _own_general(tac, st)
    for a in plan.get("abilities") or ():
        if gen:
            dirs.append({"unit": gen, "action": "ability", "ability": a})
    hunt = plan.get("general_hunt") or sp.get("hunt") or "none"
    plan["directives"], plan["tasks"] = dirs, tasks
    if kt:
        plan["key_terrain"] = kt
    if not keep:
        plan["opposite"] = [{"unit": a, "enemy": e} for a, e in sorted(opp.items())]
        plan["focus"] = focus
        plan["general_hunt"] = hunt
        plan["escort"] = esc if esc is not None else sp.get("escort")
        if roles_set:
            base = {r["unit"]: r["role"] for r in tac.default_plan(st)["roles"]}
            base.update(getattr(tac, "roles", None) or {})
            base.update(roles_set)
            plan["roles"] = [{"unit": u, "role": r} for u, r in sorted(base.items())]
    else:
        _keep_hints(tac, st, sp, opp, focus, plan.get("general_hunt"), esc, warn)
        if roles_set:
            tac.roles.update(roles_set)
        if kt and isinstance(tac.plan, dict):
            tac.plan["key_terrain"] = [k for k in (tac.plan.get("key_terrain") or ()) if k.get("use") != "hide"] + kt
    tac.log("ADV7c: answer %s: %s | focus %s | pairs %s | must %s" % (
        "keep" if keep else "new plan", "; ".join(_order_text(r) for r in m["orders"].values()) or "no orders",
        ", ".join(focus) or "-", ", ".join("%s-%s" % kv for kv in sorted(opp.items())) or "-",
        ", ".join(sorted(m["must"])) or "-"))
    return warn


def _keep_hints(tac, st, sp, opp, focus, hunt, esc, warn):
    """keep_plan true: the hints go straight into the start plan state (set_plan reads only directives and tasks)."""
    foes = {e["id"] for e in tac.foes(st)}
    for a, e in opp.items():
        if tac.roles.get(a) == "line1" and e in foes and e not in [v for k, v in sp["opposite"].items() if k != a]:
            sp["opposite"][a] = e
    if focus:
        sp["focus"] = [x for x in focus if x in foes]
    if hunt in _mod("twai_startplan").HUNTS:
        sp["hunt"] = hunt
    if esc:
        sp["escort"] = esc


def _his_general(tac, st):
    gens = [e for e in tac.foes(st) if tac.is_general(e)]
    g = next((e for e in gens if e["id"].endswith("1.1")), None) or (gens[0] if gens else None)
    return g["id"] if g else None


def _own_general(tac, st):
    g = next((u for u in tac.own(st) if tac.is_general(u)), None)
    return g["id"] if g else None


def _escort_from_threats(tac, st, threats, own, foe, warn):
    """A threat on our general from his riders picks the escort: a plain spear unit of line 2 or the reserve nearest
    the general (SP._no_escort rule). None = no change."""
    SP = _mod("twai_startplan")
    gen = _own_general(tac, st)
    by = st.get("by_id") or {}
    for t in threats:
        to, fr_ = str((t or {}).get("to") or ""), str((t or {}).get("from") or "")
        if not gen or (to != "general" and to != gen):
            continue
        his = foe.get(fr_) or ([fr_] if fr_ in by else [])
        if not any(tac.is_cav_unit(by[x]) for x in his if x in by):
            continue
        cands = [u for u in tac.own(st) if tac.roles.get(u["id"]) in ("line2", "reserve") and not SP._no_escort(tac, u)]
        if not cands:
            warn.append("threat %s on your general: no plain spear unit in line 2 or the reserve for an escort" % fr_)
            continue
        g = by[gen]
        return min(cands, key=lambda u: _d(_p(u), _p(g)))["id"]
    return None


def _behind(tac, st, side, fr):
    """A point ADV7C_BACK_M behind our line 1 units in that sector (their centre), None without a frame or line."""
    if fr is None:
        return None
    GR = _mod("twai_groups")
    us = [u for u in tac.own(st) if tac.roles.get(u["id"]) == "line1"]
    inside = [u for u in us if GR._sector(u, fr) == side] or us
    if not inside:
        return None
    cx = sum(u["x"] for u in inside) / len(inside)
    cz = sum(u["z"] for u in inside) / len(inside)
    return (cx - fr[1][0] * ADV7C_BACK_M, cz - fr[1][1] * ADV7C_BACK_M)


def _cmd2_takes(g, do):
    """True when cmd2 turns this order into a CMD2 input (keep in step with cmd2's branches)."""
    return ((do == "attack" and (g in LINE_GROUPS or g in CAV_GROUPS or g in LARGE_GROUPS or g == "missiles"))
            or (do in SECTOR_TASK and g in LINE_GROUPS) or (do == "reserve_to" and g == "reserve")
            or (do in ("hold", "refuse") and g in CAV_GROUPS) or do == "relieve")


def _first_status(g, do):
    """Status of a hint when the answer arrives (cmd2 replaces it for the orders it takes)."""
    if _cmd2_takes(g, do):
        return "hint waits for the engine goal (CMD2)"
    if do in ("hunt", "attack"):
        return "hint applied: target first in the focus of cavalry and missiles" if do == "hunt" else \
            "hint applied: targets in the focus of cavalry and missiles"
    return "recorded, no engine input for %s %s yet" % (g, do)


def _order_text(r):
    return "%s %s%s%s%s" % (r["group"], r["do"], (" " + r["target"]) if r.get("target") else "",
                            (" " + r["side"]) if r.get("side") and r["do"] in ("reserve_to", "relieve") else "",
                            " MUST" if r.get("must") else "")


# ---------------------------------------------------------------- must units (ADV2 / ADV45 skip)
def must_unit(tac, uid):
    """True while a must order of Claude holds this unit: ADV2 and ADV45 leave it on the old executing path."""
    if not ADV7_ON or not uid:
        return False
    try:
        m = tac.__dict__.get("_adv7c")
        u = (m or {}).get("must", {}).get(uid)
        return u is not None and _now(tac) <= u
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- hide (FD1 adapter)
def hide_ok(tac, st, ids, place):
    """(ok, why): FD1 can take Claude's hide order (its hint input: role ambush plus a key_terrain hide point)."""
    FD = sys.modules.get("twai_forestdet")
    if FD is None or not getattr(FD, "FD1_ON", False):
        return False, "forest detachment not available (FD1 off)"
    if place is None:
        return False, "no place of that name in TERRAIN OPTIONS (name a forest place F1 ...)"
    if place[0] != "forest":
        return False, "%s is no forest (hide needs a forest place)" % place[2]
    m = tac.__dict__.get("_fd1") or {}
    if m.get("job") is not None or (m.get("jobs") or 0) >= 1:
        return False, "the forest detachment already had its one job in this battle"
    if getattr(tac, "phase", None) in ("engage", "pursuit"):
        return False, "too late: the lines are in contact (the detachment starts before contact)"
    by = st.get("by_id") or {}
    if not any(FD.can_hide(tac, by[x]) for x in ids if x in by):
        return False, "none of %s can hide in forest (needs a hide attribute; never elephants, chariots, artillery, " \
                      "the general)" % " ".join(ids)
    return True, ""


def _watch_hide(tac, st):
    """The hide order waits for FD1; no job with its units within ADV7C_HIDE_WAIT_S: roles back, Claude hears it."""
    m = _mem(tac)
    h = m.get("hide")
    if not h:
        return
    fd = tac.__dict__.get("_fd1") or {}
    job = fd.get("job")
    if job is not None and set(job.get("members") or ()) & set(h["ids"]):
        h["running"] = True
        r = m["orders"].get("forest") or next((o for o in m["orders"].values() if o["do"] == "hide"), None)
        if r is not None:
            r["status"] = "hint applied: forest detachment FD1 runs"
        return
    if h.get("running"):   # FD1 finished its job (its own end sets ambush roles to reserve)
        m["hide"] = None
        return
    if _now(tac, st) - h["t0"] >= ADV7C_HIDE_WAIT_S:
        for uid, old in h["old"].items():
            if tac.roles.get(uid) == "ambush":
                tac.roles[uid] = old if old and old != "ambush" else "reserve"
        if isinstance(getattr(tac, "plan", None), dict) and tac.plan.get("key_terrain"):
            tac.plan["key_terrain"] = [k for k in tac.plan["key_terrain"] if k.get("use") != "hide"]
        text = "hide %s at %s: the forest detachment found no hidden way or wait cell (or its gates refused); the " \
               "units are back in their roles" % (" ".join(h["ids"]), h["place"])
        _note(tac, "forest", "hide", text)
        tac.log("ADV7c: " + text)
        for o in m["orders"].values():
            if o["do"] == "hide":
                o["status"] = "refused: FD1 did not start"
        m["hide"] = None


# ---------------------------------------------------------------- CMD2 input (twai_cmdgoal.compute hook)
def active(tac):
    m = tac.__dict__.get("_adv7c")
    return bool(m and (m.get("orders") or m.get("hide")))


def cmd2(tac, st, board, goal, why, main, mwhy):
    """Hook twai_cmdgoal.compute: the raw goal dict with Claude's group hints (its 5 s hysteresis follows)."""
    CG = _mod("twai_cmdgoal")
    try:
        _watch_hide(tac, st)
        m = _mem(tac)
        orders = sorted(m["orders"].values(), key=lambda r: (r["group"], r["do"]))
        live = goal not in ("save the army", "pursue")
        said = []
        if live:
            for r in orders:
                if r["do"] == "attack" and r["group"] in LINE_GROUPS and r.get("sector"):
                    roles = getattr(tac, "roles", None) or {}
                    own = {u for S in board["sectors"].values() for u in (S.get("own") or [])}
                    w0 = "main from Claude's order (%s attack %s)" % (r["group"], r["target"])
                    hm = {u for u in own if roles.get(u) in ("hammer_left", "hammer_right")}
                    s, w = CG._checked(board, r["sector"], w0, hm) if CG.CMD2B_ON else (r["sector"], w0)
                    main, mwhy = s, w
                    r["status"] = r["status"] if r["must"] else (
                        "hint applied" if s == r["sector"] else "hint not applied: %s" % w)
                    if r["status"] == "hint applied" and goal not in CG.ATTACKING:   # only the main sector moves
                        r["status"] += " (main sector only: under %s the line holds; its advance is %s)" % (goal, NOT_YET)
                    said.append("main %s" % s)
                    break
        g = {"army": goal, "main": main, "why": "%s; %s" % (why, mwhy), "sectors": CG.sector_tasks(board, goal, main),
             "formations": CG.formation_tasks(tac, st, board, goal, main)}
        if not live:
            for r in orders:
                if not r["must"] and r["status"].startswith("hint"):
                    r["status"] = "hint waits (army goal %s)" % goal
            return g
        F = g["formations"]
        phase = getattr(tac, "phase", None)
        for r in orders:
            do, grp = r["do"], r["group"]
            if r["status"].startswith("refused"):
                continue
            st_ = None
            if do in SECTOR_TASK and grp in LINE_GROUPS and r.get("sector"):
                s = r["sector"]
                if s != main:
                    g["sectors"][s] = SECTOR_TASK[do]
                    said.append("%s %s" % (s, SECTOR_TASK[do]))
                    st_ = "hint applied" + ("; the step back is " + NOT_YET if do == "refuse" else "")
                    if do in ("hold", "refuse") and phase not in ("advance", "engage"):
                        st_ = "recorded, " + NOT_YET
                else:
                    st_ = "hint not applied: %s is the main sector (attack wins)" % s
            elif do == "attack" and grp in CAV_GROUPS and r.get("t_sector"):
                st_ = _form(F, "cavalry", "hammer " + r["t_sector"], said)
            elif do == "attack" and grp == "missiles" and r.get("t_sector"):
                st_ = _form(F, "missiles", "support " + r["t_sector"], said)
            elif do == "attack" and grp in LARGE_GROUPS and r.get("t_sector"):
                st_ = _form(F, grp, "break " + r["t_sector"], said)
            elif do == "reserve_to" and grp == "reserve" and (r.get("side") or r.get("sector")):
                st_ = _form(F, "reserve", "commit " + (r.get("side") or r["sector"]), said)
            elif do in ("hold", "refuse") and grp in CAV_GROUPS:
                st_ = _form(F, "cavalry", "wait", said)
            elif do == "relieve":
                st_ = "hint applied: line 2 relieves by itself (CMD2 relieve)"
            if st_ and not r["must"]:
                r["status"] = st_
        if said:
            g["why"] += "; ADV7c: Claude %s" % ", ".join(said)
        return g
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return {"army": goal, "main": main, "why": "%s; %s" % (why, mwhy), "sectors": CG.sector_tasks(board, goal, main),
                "formations": CG.formation_tasks(tac, st, board, goal, main)}


def _form(F, f, task, said):
    if f not in F or F[f] == "none":
        return "hint not applied: no %s on the board" % f
    if str(F[f]).startswith("held"):
        return "hint not applied: %s %s" % (f, F[f])
    F[f] = task
    said.append("%s %s" % (f, task))
    return "hint applied"


# ---------------------------------------------------------------- briefing support (ADV7b)
def status(tac, group):
    """Order and status of an own group for the review line, or None."""
    m = tac.__dict__.get("_adv7c")
    r = ((m or {}).get("orders") or {}).get(group)
    if not r:
        return None
    st = r["status"]
    if r["must"] and _now(tac) > r["until"]:
        st = "must ended"
    elif r["must"] and st == "must running" and not _must_live(tac, r["ids"]):
        st = "must not running (refused at intake or ended early; see ENGINE REFUSED / WARNING)"
    return "%s: %s" % (_order_text(r).split(" ", 1)[1], st)


def _must_live(tac, ids):
    """A must order still has a living directive or PT1 task (not a refused lock) for one of its units."""
    dirs = getattr(tac, "directives", None) or {}
    tasks = (tac.__dict__.get("pt1") or {}).get("tasks") or {}
    return any(x in dirs or ((tasks.get(x) or {}).get("group") and (tasks.get(x) or {}).get("kind") in
                             ("attack", "shoot", "hold_off") and (tasks.get(x) or {}).get("status") not in
                             ("done", "failed")) for x in ids)


def keep_flag(tac):
    """ADV7a freeze input: False after a new plan (keep_plan false), so the next ask re-forms the groups."""
    return bool((tac.__dict__.get("_adv7c") or {}).get("keep", False))
