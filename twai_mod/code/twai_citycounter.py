"""twai_citycounter.py - CTY1b (owner 06.12.): active defence in a walled city when it is sensible.

The city board (CTY1, twai_citycmd) picks one counter-attack goal at a time; the EXISTING owners execute it, there is
no new attack rule:
- the siege reserve (siege role "reserve", also the LATE1s late reserve at the main square): the board lends it, and its
  reserve reaction in Tactician.siege_step (the old react attack, run, "on_target_lost" halt) takes the board's target,
  also beyond its 150 m reach; once the walls are lost the fall back override (Z13z9) leaves a lent unit that attack;
- SN3a street cavalry (twai_streetcav.targets): a pinned board target is tried first (rear strike over the streets).
SN5b sorties stay as they are (with SD1 only the W1a general hunt outside); SD1 stays the last order writer.

Chance, per enemy front inside the walls on the ground (twai_streets.fronts):
- enemy: the front's units, enemy helpers within FC_HELP_M of them, and every other enemy not in melee that reaches the
  front centre within CTY1B_WINDOW_S on the straight line (the shortest way: it counts him early);
- own: own units in contact with the front, plus lenders by street arrival time (twai_streets.path over the street net
  at json speed_run) within CTY1B_WINDOW_S, nearest first, at most CTY1B_MAX_LEND, until the ratio is met;
- cut off: no helper and no comer; worn: the front lost at least SL_LOSS_MAX of its men;
- go: ratio >= CTY1B_CUT_R (1.5) when cut off or worn, else >= CTY1B_WIN_R (1.8, SN5b's win ratio); the best ratio wins.
Lenders: own foot with the siege role reserve, inside on the ground, not the general, not on a sally, withdrawn or under
a Claude directive, not in melee elsewhere, at least SC_MEN_MIN of its men, fatigue under SC_TIRED, not resting after a
counter, and never a member of an RG1 blockade that would be under SB1 pressure without it (enemy >= 1.5 x the rest).
Keep: a running counter-attack goes on while its target lives inside on the ground, the ratio with the lent units
stays >= CTY1B_KEEP_R (1.2, FC_GO_R), and at most CTY1B_MAX_S; a lent unit that lost CTY1B_LOSS of its men since the
loan goes back. After the end the units and the target rest SC_RETRY_S.
Hooks (behind CTY1B_ON): twai_tactics siege_step reserve reaction (react), fallback_override loop (keeps),
twai_streetcav.targets (prefer); twai_citycmd EXTENSIONS (view: board["counter"], goal "counter-attack"). Log prefix
"CTY1b:". Memory tac._cty1b. Never raises (old behaviour on any error). No import of twai_tactics (no cycle).

CTY1c (owner rule B 06.12., switch CTY1C_ON, acts only while CTY1B_ON): "no back and forth, but also not stubbornly the
wrong thing".
- Go: every enemy that reaches the front within CTY1C_GO_WINDOW_S (40 s, owner value) counts as a comer (the keep check
  keeps FC_WINDOW_S 25 s); the go ratios stay 1.5 (cut off or worn) and 1.8. Gap: a go needs 1.5/1.8, the end needs a
  ratio under 1.2 (FC_GO_R), never just under the go value.
- Abort before contact: while no lent unit touches the front yet, a keep ratio under 1.2 (comers count) ends the
  counter-attack at once, logged as "abort before contact"; after contact the CTY1b keep rules stay.
- Hold: a go holds at least CTY1C_MIN_HOLD_S (ARB7b hold of the commander level S): the soft ends "target left the
  streets" and "target off the street net" wait for it; target gone, losses, the 90 s cap and the abort do not.
- Target routs or dies: the lent units within CTY1C_NEAR_M of another enemy inside attack it when its front passes the
  go ratio (40 s window, 1.5/1.8; a new go, rested targets excluded); the others halt and re-form where they stand for
  CTY1C_REFORM_S (halt group "CTY1c re-form A1.x"), then go back to their posts as the reserve reaction always did. No
  pursuit: routing enemies are no targets of the reserve reaction.
- After any end the units and the target rest CTY1B_REST_S (30 s) as before: no new go on the same target before.
Hooks: CTY1b's siege_step reserve reaction place (reform, a few lines more) and keeps (the re-form halt survives the
fall back override). Log prefix "CTY1c:" (one line per go, abort, retarget and re-form).
CTY1 fix 09.12. (owner decision 09.12.): the counter-attack choice also in the village defence (switch CTY1B_VIL_ON,
acts only with CTY1B_ON): the lenders are VIL1's reserve foot (twai_vilcity roles "reserve"), the fronts those of the
village board; the executor is the lent unit's VIL1 reserve group (twai_vilcity.counter, the reserve reaction's place)."""
import twai_blockhold as SB
import twai_command as CMD
import twai_commit as CM
import twai_forecast as FC
import twai_rearguard as RG
import twai_sally as SL
import twai_streetcav as SC
import twai_streets as STR
import twai_vilcity as VC   # CTY1 fix 09.12.: the village defence

CTY1B_ON = False                    # switch CTY1b. OFF (owner: "only better"): in the proxy bait scenes S7/S8 (a worn
                                    # intruder, fresh enemies 26 s away) it loses 43 and 50 own men more (test_twai_cty1b C)
CTY1B_VIL_ON = True                 # CTY1 fix 09.12.: the choice in the village defence too (only with CTY1B_ON)
CTY1B_WINDOW_S = FC.FC_WINDOW_S     # 25 s: the forecast window, for own lenders by street and enemy comers
CTY1B_WIN_R = SL.SL_WIN_RATIO       # 1.8: weaker than what we bring (SN5b's win ratio)
CTY1B_CUT_R = CMD.CMD1_STRONG       # 1.5: a cut off or worn front (CMD1 "strong")
CTY1B_KEEP_R = FC.FC_GO_R           # 1.2: a running counter-attack goes on while the ratio stays at least this
CTY1B_LOSS = SL.SL_LOSS_MAX         # 0.3: worn front (men lost); a lent unit that lost this much since the loan goes back
CTY1B_MAX_LEND = SL.SL_MAX_RIDERS   # 3 lent units at most
CTY1B_MAX_S = SC.SC_MAX_RIDE_S      # 90 s at most per counter-attack
CTY1B_REST_S = SC.SC_RETRY_S        # 30 s rest for the units and the target after a counter-attack
LBL = "CTY1b: "
CTY1C_ON = True                     # switch CTY1c (only acts while CTY1B_ON; CTY1b stays off by default)
CTY1C_GO_WINDOW_S = 40              # owner 06.12.: a go counts every enemy that reaches the front within this
CTY1C_NEAR_M = 40.0                 # guess: after the target routs, another enemy this near a lent unit is attacked
CTY1C_REFORM_S = 5                  # guess: else the lent unit halts and re-forms this long before it goes back
CTY1C_MIN_HOLD_S = CM.ARB7B_HOLD_S["S"]   # 20 s: a go holds at least ARB7b's hold of the commander level (S)
LBL_C = "CTY1c: "

pos, dist = STR.pos, STR.dist


def _mem(tac):
    m = getattr(tac, "_cty1b", None)
    if m is None:
        m = {"cur": None, "key": None, "rest": {}, "err": False, "bl": None, "reform": {}}
        tac._cty1b = m
    return m


def _err(tac, ex):
    m = _mem(tac)
    if not m["err"]:
        m["err"] = True
        tac.log(LBL + "error %s: %s, old behaviour" % (type(ex).__name__, ex))


def _power(tac, us):
    return sum(float(tac.power(u)) for u in us)


def _alive(u):
    return u is not None and u.get("men", 0) > 0 and not u.get("routing")


def _ground_in(tac, u):
    return _alive(u) and tac.city.is_inside(u["x"], u["z"]) is True and tac.elevated(u) is not True


def _share(tac, us):
    return sum(u["men"] for u in us) / float(max(1, sum(max(u["men"], tac.init_men.get(u["id"], 0)) for u in us)))


def _street_s(tac, u, fr):
    """Street arrival time of u at front fr (street net way at json speed_run), None off the net."""
    c = tac.city
    src = SC._src(c, pos(u))[1]
    if not src:
        return None
    k = fr["key"]
    ends = [k[1]] if k[0] == "n" else ([fr["edge"]["a"], fr["edge"]["b"]] if fr.get("edge") else [])
    best = None
    for n in ends:
        r = STR.path(c, src, n)
        if r is not None:
            L = r[0] + dist(tuple(c.nodes[n]["c"]), fr["c"])
            best = L if best is None else min(best, L)
    return None if best is None else best / max(0.5, STR.Spread.speed(tac, u))


def _blocks(tac, st):
    m = _mem(tac)
    key = (st.get("tick"), id(st))
    if m.get("bl") is None or m["bl"][0] != key:
        m["bl"] = (key, RG.blockades(tac, st))
    return m["bl"][1]


def _blocked(tac, st, u, foes_in):
    """True: u holds an RG1 blockade that would be under SB1 pressure without it."""
    for g in _blocks(tac, st):
        if not any(x["id"] == u["id"] for x in g):
            continue
        rest = [x for x in g if x["id"] != u["id"]]
        near = [e for e in foes_in if any(dist(pos(e), pos(x)) <= SB.SB1_NEAR_M for x in g)]
        return bool(near) and SB.over(_power(tac, near), _power(tac, rest))
    return False


def lendable(tac, st, u, foes_in, now, m):
    """Own foot the board may lend (see the module text)."""
    sr = getattr(tac, "siege_roles", None) or {}
    uid = u["id"]
    if (sr.get(uid) or ("",))[0] != "reserve" or u.get("kind") in ("cav", "ship") or tac.is_general(u):
        return False
    if not _ground_in(tac, u) or uid in (getattr(tac, "sally", None) or ()) or uid in (getattr(tac, "withdrawn", None) or ()):
        return False
    if m["rest"].get(uid, -1) > now:
        return False
    d = (getattr(tac, "directives", None) or {}).get(uid)
    if d and len(d) > 1 and d[1] is not None and d[1] >= now:
        return False
    if u["men"] < SC.SC_MEN_MIN * max(u["men"], tac.init_men.get(uid, 0)):
        return False
    fat = getattr(tac, "fatigue", None)
    lv = fat.level(uid) if fat is not None else None
    if lv is not None and lv >= SC.SC_TIRED:
        return False
    if tac.contacts(u, foes_in):
        return False                      # in melee: it fights there (in contact with this front it counts as own anyway)
    return not _blocked(tac, st, u, foes_in)


def _enemy(tac, st, fr, foes_in, own, now, window=CTY1B_WINDOW_S):
    """(enemy units of the front fight, helpers, comers within window seconds)."""
    ids = {e["id"] for e in fr["foes"]}
    helpers = [e for e in foes_in if e["id"] not in ids and any(dist(pos(e), pos(f)) <= FC.FC_HELP_M for f in fr["foes"])]
    hid = ids | {e["id"] for e in helpers}
    come = []
    for e in st["units"]:
        if e["side"] != "E" or e.get("kind") == "ship" or e.get("visible") is False or e["id"] in hid \
                or not _alive(e) or tac.contacts(e, own):
            continue
        v = STR.Spread.speed(tac, e)
        if dist(pos(e), fr["c"]) / max(0.5, v) <= window:
            come.append(e)
    return list(fr["foes"]), helpers, come


def assess(tac, st, fr, foes_in, own, now, m, cur=None, go=None):
    """The chance at front fr: dict with ratio, need, lent units, why; None without a lender.
    go (default: no running counter-attack): the go rule (CTY1c: 40 s comers window; need 1.5/1.8), else the keep rule
    (25 s, 1.2). cur: the running counter-attack, its lent units are kept (no new lenders)."""
    go = cur is None if go is None else go
    win = CTY1C_GO_WINDOW_S if (go and CTY1C_ON) else CTY1B_WINDOW_S
    front, helpers, come = _enemy(tac, st, fr, foes_in, own, now, win)
    if not front:
        return None
    ep = _power(tac, front + helpers + come)
    here = [u for u in own if any(tac.contacts(e, [u]) for e in front)]
    hid = {u["id"] for u in here}
    keep = set((cur or {}).get("lent", ()))
    cut = not helpers and not come
    worn = _share(tac, front) <= 1.0 - CTY1B_LOSS
    need = (CTY1B_CUT_R if (cut or worn) else CTY1B_WIN_R) if go else CTY1B_KEEP_R
    here = [u for u in here if u["id"] not in keep]
    op, lent = _power(tac, here), []
    if cur is not None:   # a running counter-attack keeps its lent units (no new ones): those still fit
        for u in own:
            if u["id"] in keep and u["men"] >= (1.0 - CTY1B_LOSS) * cur["men0"].get(u["id"], u["men"]) \
                    and not _blocked(tac, st, u, foes_in):
                lent.append((0.0, u))
                op += _power(tac, [u])
    else:
        cand = []
        for u in own:
            if u["id"] in hid or not lendable(tac, st, u, foes_in, now, m):
                continue
            t = _street_s(tac, u, fr)
            if t is not None and t <= CTY1B_WINDOW_S:
                cand.append((t, u))
        cand.sort(key=lambda x: (x[0], x[1]["id"]))
        for t, u in cand:
            if len(lent) >= CTY1B_MAX_LEND or (lent and op / max(1e-6, ep) >= need):
                break
            lent.append((t, u))
            op += _power(tac, [u])
    r = op / max(1e-6, ep)
    why = "cut off" if cut else ("worn" if worn else "weaker")
    return {"front": sorted(e["id"] for e in front), "key": fr["key"], "c": fr["c"], "name": SC.place(tac.city, fr["c"]),
            "ep": ep, "op": op, "r": r, "need": need, "why": why, "here": sorted(hid - keep),
            "lent": [u["id"] for _t, u in lent], "eta": {u["id"]: t for t, u in lent},
            "enemy": sorted(e["id"] for e in front + helpers + come)}


def _target(tac, front_ids, foes_in, own, lent_units):
    fs = [e for e in foes_in if e["id"] in front_ids]
    if not fs:
        return None
    ref = lent_units[0] if lent_units else None
    return min(fs, key=lambda e: (0 if tac.contacts(e, own) else 1, _share(tac, [e]),
                                  dist(pos(e), pos(ref)) if ref else 0.0, e["id"]))


def _end(tac, m, now, why, reform=False):
    cur = m["cur"]
    m["cur"] = None
    for uid in cur["lent"]:
        m["rest"][uid] = now + CTY1B_REST_S
        if reform:
            m["reform"][uid] = now + CTY1C_REFORM_S   # CTY1c: halt and re-form before the way back
    m["rest"]["T" + cur["target"]] = now + CTY1B_REST_S
    tac.log(LBL + "counter-attack at %s on %s ends (%s), %s back to their owners" % (
        cur["name"], cur["target"], why, ", ".join(cur["lent"]) or "nobody"))
    if reform and cur["lent"]:
        tac.log(LBL_C + "%s halt and re-form %d s where they stand, then back to their posts (no pursuit)" % (
            ", ".join(cur["lent"]), CTY1C_REFORM_S))


def _c_on():
    return CTY1C_ON and CTY1B_ON


def _next(tac, st, m, foes_in, own, now):
    """CTY1c: the target routed or died. A lent unit within CTY1C_NEAR_M of another enemy inside attacks it when that
    enemy's front passes the go rule (40 s window, 1.5/1.8). True: the counter-attack goes on with the new target."""
    cur, by = m["cur"], st["by_id"]
    lent = [by[x] for x in cur["lent"] if x in by and _alive(by[x])]
    best = None
    for e in foes_in:
        if e["id"] == cur["target"] or m["rest"].get("T" + e["id"], -1) > now:
            continue
        near = [u for u in lent if dist(pos(u), pos(e)) <= CTY1C_NEAR_M]
        if near:
            k = (min(dist(pos(u), pos(e)) for u in near), e["id"])
            if best is None or k < best[0]:
                best = (k, e, near)
    if best is None:
        return False
    (d, _i), e, near = best
    fr = next((f for f in STR.fronts(tac.city, foes_in).values() if any(x["id"] == e["id"] for x in f["foes"])), None)
    a = assess(tac, st, fr, foes_in, own, now, m, dict(cur, lent=[u["id"] for u in near]), go=True) if fr else None
    if a is None or not a["lent"] or a["r"] < a["need"]:
        tac.log(LBL_C + "%s routs; %s %.0f m away is no go: ratio %.1f under %.1f (enemy %s within %d s)" % (
            cur["target"], e["id"], d, a["r"] if a else 0.0, a["need"] if a else CTY1B_WIN_R,
            "+".join(a["enemy"]) if a else "?", CTY1C_GO_WINDOW_S))
        return False
    drop = [x for x in cur["lent"] if x not in a["lent"]]
    for uid in drop:
        m["rest"][uid] = now + CTY1B_REST_S
        m["reform"][uid] = now + CTY1C_REFORM_S
    m["rest"]["T" + cur["target"]] = now + CTY1B_REST_S
    old = cur["target"]
    cur.update(target=e["id"], lent=a["lent"], r=a["r"], front=a["front"], key=a["key"], c=a["c"], name=a["name"],
               why=a["why"], need=a["need"], go_t=now)
    tac.log(LBL_C + "%s routs; %s attack %s %.0f m away (%s): own %.0f vs enemy %s = %.0f, ratio %.1f (need %.1f)%s" % (
        old, "+".join(a["lent"]), e["id"], d, a["why"], a["op"], "+".join(a["enemy"]), a["ep"], a["r"], a["need"],
        ("; %s halt and re-form, then back" % ", ".join(drop)) if drop else ""))
    return True


def _touch(tac, st, cur, fr):
    """True: a lent unit is in melee with the front."""
    by = st["by_id"]
    return any(tac.contacts(by[x], fr["foes"]) for x in cur["lent"] if x in by)


def _keep(tac, st, m, foes_in, own, now):
    cur = m["cur"]
    t = st["by_id"].get(cur["target"])
    held = _c_on() and now - cur.get("go_t", cur["since"]) < CTY1C_MIN_HOLD_S   # CTY1c: the minimum hold of a go
    if t is None or not _ground_in(tac, t) or t.get("visible") is False:
        gone = t is None or not _alive(t)
        if gone and _c_on() and _next(tac, st, m, foes_in, own, now):
            return None
        if not gone and held:
            return None
        return _end(tac, m, now, "target routs or is gone" if gone else "target left the streets",
                    reform=gone and _c_on())
    if now - cur["since"] > CTY1B_MAX_S:
        return _end(tac, m, now, "%d s over" % CTY1B_MAX_S)
    frs = STR.fronts(tac.city, foes_in)
    fr = next((f for f in frs.values() if any(e["id"] == cur["target"] for e in f["foes"])), None)
    if fr is None:
        return None if held else _end(tac, m, now, "target off the street net")
    a = assess(tac, st, fr, foes_in, own, now, m, cur)
    if a is None or not a["lent"]:
        return _end(tac, m, now, "no lent unit left: losses, gone or its blockade under pressure")
    if a["r"] < CTY1B_KEEP_R:
        if _c_on() and not _touch(tac, st, cur, fr):
            tac.log(LBL_C + "abort before contact on %s: ratio %.2f under %.1f (enemy %s within %d s)" % (
                cur["target"], a["r"], CTY1B_KEEP_R, "+".join(a["enemy"]), CTY1B_WINDOW_S))
            return _end(tac, m, now, "abort before contact, ratio %.2f under %.1f" % (a["r"], CTY1B_KEEP_R))
        return _end(tac, m, now, "ratio %.1f under %.1f" % (a["r"], CTY1B_KEEP_R))
    gone = [x for x in cur["lent"] if x not in a["lent"]]
    if gone:
        for uid in gone:
            m["rest"][uid] = now + CTY1B_REST_S
        tac.log(LBL + "%s leaves the counter-attack on %s (losses, gone or its blockade under pressure)" % (
            ", ".join(gone), cur["target"]))
    cur.update(lent=a["lent"], r=a["r"], front=a["front"], key=a["key"], c=a["c"])


def _plan(tac, st):
    m = _mem(tac)
    key = (st.get("tick"), id(st))
    if m["key"] == key:
        return m["cur"]
    m["key"] = key
    now = st.get("tick", 0)
    if not VC.defends(tac, CTY1B_VIL_ON) or getattr(tac, "city", None) is None:   # CTY1 fix 09.12.: village too
        m["cur"] = None
        return None
    foes_in = SC.live(tac, st)
    own = tac.own(st)
    if m["cur"] is not None:
        _keep(tac, st, m, foes_in, own, now)
        return m["cur"]
    best = None
    for fr in STR.fronts(tac.city, foes_in).values():
        if all(m["rest"].get("T" + e["id"], -1) > now for e in fr["foes"]):
            continue
        a = assess(tac, st, fr, foes_in, own, now, m)
        if a is None or not a["lent"] or a["r"] < a["need"]:
            continue
        if best is None or (a["r"], -len(a["lent"])) > (best["r"], -len(best["lent"])):
            best = a
    if best is None:
        return None
    by = st["by_id"]
    t = _target(tac, best["front"], foes_in, own, [by[x] for x in best["lent"]])
    if t is None:
        return None
    best.update(target=t["id"], since=now, go_t=now, men0={x: by[x]["men"] for x in best["lent"]})
    m["cur"] = best
    tac.log(LBL + "counter-attack at %s on %s (%s): own %s%s = %.0f vs enemy %s = %.0f, ratio %.1f (need %.1f); "
            "executed by the reserve reaction%s" % (
                best["name"], t["id"], best["why"], ("+".join(best["here"]) + " in contact, ") if best["here"] else "",
                "lent " + ", ".join("%s (%.0f s)" % (x, best["eta"][x]) for x in best["lent"]), best["op"],
                "+".join(best["enemy"]), best["ep"], best["r"], best["need"],
                " and SN3a street cavalry" if t["id"] in {e["id"] for e, _p in SC.targets(tac, st, own)} else ""))
    return m["cur"]


def current(tac, st):
    """The running counter-attack of this tick or None (computed once per tick). Never raises."""
    if not CTY1B_ON:
        return None
    try:
        return _plan(tac, st)
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return None


def react(tac, st, u, r, cand, inside_foes):
    """Hook, Tactician.siege_step reserve reaction: a lent reserve takes the board's target. Else cand unchanged."""
    if not CTY1B_ON or r != "reserve":
        return cand
    cur = current(tac, st)
    if not cur or u["id"] not in cur["lent"]:
        return cand
    t = next((e for e in inside_foes if e["id"] == cur["target"]), None)
    if t is None:
        return cand
    tac.notes[u["id"]] = "CTY1b: lent to the counter-attack on %s at %s" % (t["id"], cur["name"])
    return [t]


def reform(tac, st, u, cand):
    """Hook, Tactician.siege_step reserve reaction (CTY1c): a unit whose target routed halts and re-forms where it stands
    for CTY1C_REFORM_S, unless an enemy comes within CTY1C_NEAR_M (then the old reaction fights it). The halt group or
    None (old behaviour)."""
    if not _c_on():
        return None
    try:
        until = _mem(tac)["reform"].get(u["id"])
        if until is None or st.get("tick", 0) >= until:
            return None
        if any(dist(pos(e), pos(u)) <= CTY1C_NEAR_M for e in cand or ()):
            return None
        tac.notes[u["id"]] = "CTY1c: target routed, halts and re-forms before the way back"
        return {"name": "CTY1c re-form %s" % u["id"], "units": [u["id"]], "task": "halt"}
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return None


def keeps(tac, st, uid, groups):
    """Hook, Tactician.fallback_override loop: True = the lent unit keeps its counter-attack (no fall back order);
    CTY1c: also a unit that halts to re-form (its "CTY1c re-form" group)."""
    if not CTY1B_ON:
        return False
    try:
        if _c_on() and any(g.get("name") == "CTY1c re-form %s" % uid for g in groups):
            return True
        cur = current(tac, st)
        if not cur or uid not in cur["lent"]:
            return False
        return any(uid in (g.get("units") or ()) and g.get("task") == "attack" and g.get("target") == cur["target"]
                   for g in groups)
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return False


def prefer(tac, st, tg):
    """Hook, twai_streetcav.targets: the pinned board target first; the list unchanged otherwise."""
    if not CTY1B_ON:
        return tg
    try:
        cur = current(tac, st)
        if not cur:
            return tg
        first = [x for x in tg if x[0]["id"] == cur["target"]]
        return first + [x for x in tg if x[0]["id"] != cur["target"]] if first else tg
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return tg


def view(tac, st, board):
    """CTY1 extension: board["counter"] and the goal "counter-attack" while one runs. It only reads what the hooks
    computed this tick, so the CTY1 board never starts or keeps a counter-attack itself (CTY1 stays measure only)."""
    m = getattr(tac, "_cty1b", None)
    if not CTY1B_ON or not m or m.get("key") != (st.get("tick"), id(st)) or not m.get("cur"):
        return
    cur = m["cur"]
    board["counter"] = {k: cur[k] for k in ("name", "target", "lent", "r", "why", "since")}
    board["goal"] = {"goal": "counter-attack", "sector": cur["name"],
                     "why": "%s on %s, lent %s, ratio %.1f" % (cur["why"], cur["target"], "+".join(cur["lent"]), cur["r"])}
