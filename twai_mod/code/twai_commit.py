"""twai_commit.py - ARB7b: commitment, the first live resolver family (rebuild package 14).

Why: ARCHITECTURE_TARGET 2.3 rule 5 and 6, section 12 A5, CRITIC_1 S9, CRITIC_2 (commitment replaces MX2 and the ARB1
hold column in the same package). Owner 04.12.: everything on and live; the premise rule (owner, binding): the hold
protects a job only against COMPETITORS. When the job's own premise breaks or its owning module stops or re-checks
it, the job ends in the same tick; the hold never blocks the owner's own stop.

Rules (one pass per field tick on the final groups, inside ARB5's resolver slot, twai_propose.resolve):
1. Holder: every own unit has one, the owner of its final group (twai_arbiter.group_owner, FX3 tags first) with the
   tick it took the unit. A change of the job by the same owner is never blocked (the owner's own decision).
2. Commitment against competitors: a holder of a class MX2 held (twai_arbhold.HELD: safety, shape, cycle, skirmish)
   keeps the unit ARB7B_HOLD_S by its level (S 20, F 10, U 8 s; owner A5 start values; reflex level R: ARB7B_HOLD_R_S,
   MX2's 8 s of today) against a new owner of an equal or lower class; without the holder module's memory as proof
   (ADAPTERS) the window stays MX2's 8 s (an owner that drops one member looks like a competitor take). MX2's exemptions stay unchanged (the same
   constants and twai_arbhold.free_take): attack jobs, units in melee contact, escapes, the ALWAYS list, a return
   into the pike wall and the classes exit, melee, emergency, directive, task always take. A higher class or a valid
   reflex (twai_propose.REFLEX with the job dimension) breaks the hold. A challenger of the same class needs urgency
   above 0 and at least ARB7B_CHALLENGE (1.2) times the holder's (native proposals carry urgency, groups have 0).
   Back only into the holder's group of this tick when it still runs with another live unit (MX2), or, when the
   holder module's own memory still has the unit (ADAPTERS: CMD4, JG1, DD2, GH5, EL3, MX1, PR2), into a copy of last
   tick's job (move, halt, keep). Without that evidence a one-unit job that is gone is never re-created (MX2).
3. Live job against role defaults (A5, example 2; also in melee): a role default (or unknown group) arriving while the
   holder's memory proves the job runs without a fresh order (KEEP_ROLE: DD2, whose striker in melee stays in the
   job's ids) does not take the unit: it goes back into the holder's group of this tick, else into a copy of last
   tick's job. In melee contact only an attack job on a contact enemy is kept (melee is held only by the ARB3 claim).
   Every other writer (CX1's losing exit, the F5 cycle) takes it as before. Otherwise a role default is a release.
4. Premise rule (before any hold or keep, same tick): no hold when the unit routs; a unit named by the job (target,
   partner, protectee: ids in the group name or target) is dead, gone or routing (pursuit jobs may chase routers);
   a partner of last tick's job routs, died or flees (exit, emergency or escape job); guard jobs whose general is dead
   or routing; skirmish and shooting jobs of a missile unit without ammunition; an MS1 covered missile unit whose screen ("Escort of")
   is pulled away; an elephant whose EL3 backup is lost or taken; rear and flank jobs (ANVIL) whose target no other
   own unit binds; the holder module's memory no longer has the unit (its own stop or re-check: GH6 -> JG1 _end,
   EL3, MX1, DD2 _stop, GH5 mates, CMD4 member).
5. Ties: holder first, then urgency, then the formation leader (CMD1 board owner of the sector), then a fixed source
   order (tie_key); every tie is logged once.
6. Live only: the ARB0 meter counts the groups after this pass (twai_arbiter.Meter.update is deferred to here), CMD6b
   settle runs again when a line 1 unit changed, MX2 (twai_arbhold.apply) is replaced, and the ARB1 hold column gives
   way to the commitment hold for writers of held classes at level S, F or U whose memory proves their jobs
   (claim_hold, ADAPTERS: EL3 safety 8 -> 10 s, JG1 skirmish 5 -> 10 s; every other writer keeps its column value).
Modes ARB7B_MODE: "off" (today: MX2, the ARB1 column, no pass), "shadow" (MX2 and the column as today, this pass logs
"ARB7b shadow: ..." and changes nothing), "live". ARB5 "off" skips the slot and so ARB7b (MX2 then runs as today).
Logs "ARB7b: ..." (once per unit, pair and hold), "ARB7b error" (once). State tac._arb7b. Never raises. No import of
twai_tactics.
"""
import copy
import re
import sys

ARB7B_MODE = "live"        # owner 04.12.: everything on and live ("off" | "shadow" | "live")
MODES = ("off", "shadow", "live")
ARB7B_HOLD_S = {"S": 20, "F": 10, "U": 8}   # owner A5 start values, tuned later from the game logs
ARB7B_HOLD_R_S = 8         # chosen: reflex-level holders of a held class keep MX2's 8 s of today (owner question)
ARB7B_CHALLENGE = 1.2      # owner A5: a same-class challenger needs this times the holder's urgency
ARB7B_KEEP = 400           # said keys kept before the oldest are dropped

# rule 4 data (owner names of twai_arbiter.OWNERS / FX3 tags)
GUARD = ("GE4", "guard", "GE1", "GE2", "GE3", "GW2")            # escort jobs of our general
SHOOT = ("JG1", "SV1", "SV2", "MC1", "VIS1ds", "missiles")       # jobs that need ammunition
ANVIL = ("PR2", "GEN3", "hammer")    # rear and flank strikes on a fought enemy: the target must be bound
PURSUIT = ("F3", "pursuit", "FE1")                               # jobs that chase routing enemies on purpose
FLEE_OWNERS = ("ESC1", "escape", "SV1", "SV2")                   # a partner in these jobs flees
KEEP_ROLE = ("DD1",)       # rule 3: owners whose memory proves the job runs without a fresh order (DD2 melee fighters)
SCREENED = ("Missiles covered", "Missiles wait")                 # MS1 jobs of a missile unit behind its screen
SCREEN = "Escort of %s"                                          # the screen's group (twai_mcover)
BACKUP = "EL3 backup %s"                                         # the elephant's backup group (twai_elescort.NAME)
FLEE_CLASSES = ("exit", "emergency")
SRC_ORDER = ("Claude", "PT1", "DD1", "GH2", "SEEK1", "VIS1c", "VIS1e", "SPG1", "CMD4", "CS1", "GE4", "EL3", "H4",
             "LF2", "SP3", "CH1", "MC1", "MX1", "PR2", "PK1", "H2", "H2b", "F3", "BF1", "GEN3", "FE1", "GN1", "FLD7",
             "F5", "SP2", "EL2", "E1", "H5", "JG1")   # fixed source order, the last tie step (chosen)
_ID = re.compile(r"\b[AE]\d+\.\d+\b")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def mode():
    """The acting mode: ARB7B_MODE, unknown values "off"."""
    return ARB7B_MODE if ARB7B_MODE in MODES else "off"


def replaces(st):
    """True when the live commitment runs this tick (live, ARB5's slot runs, field battle): MX2 and the ARB0 meter's
    own call step aside. Never raises."""
    try:
        return mode() == "live" and bool(_mod("twai_propose").on(st))
    except Exception:  # noqa: BLE001
        return False


def hold_for(level):
    """Commitment hold in seconds of a holder level (S, F, U; R: ARB7B_HOLD_R_S)."""
    if level == "R":
        return ARB7B_HOLD_R_S
    return ARB7B_HOLD_S.get(level, ARB7B_HOLD_S["F"])


def claim_hold(tac, cls, src, hold):
    """twai_arbclaim.write: the hold of a claim without its own end. Live: writers of a held class at level S, F or U
    get the commitment hold; everything else keeps the class column value. Never raises."""
    try:
        if mode() != "live" or _mod("twai_propose").mode() == "off" or cls not in _mod("twai_arbhold").HELD:
            return hold
        if not isinstance(hold, (int, float)) or hold <= 0 or src not in ADAPTERS:
            return hold   # only owners whose memory proves the job get the A5 time (premise rule)
        lv = _mod("twai_arbiter").level_of(src)
        if lv not in ARB7B_HOLD_S:
            return hold
        return ARB7B_HOLD_S[lv]
    except Exception:  # noqa: BLE001
        return hold


def _log(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


def _meta(tac, now):
    m = tac.__dict__.get("_arb7b")
    if not isinstance(m, dict) or (now is not None and m.get("tick") is not None and now < m["tick"]):
        m = tac.__dict__["_arb7b"] = {"tick": None, "own": {}, "said": {}, "err": False,
                                      "n": {"back": 0, "keep": 0, "premise": 0, "tie": 0, "settle": 0},
                                      "events": []}
    m["tick"] = now
    return m


def _say(tac, m, key, now, text):
    if key in m["said"]:
        return
    m["said"][key] = now
    if len(m["said"]) > ARB7B_KEEP:
        m["said"] = {k: t for k, t in m["said"].items() if now - t < 60}
    _log(tac, text)


# ---------------------------------------------------------------- holder memory of the owning modules (rule 4)

def _jg1(tac, uid, now, h):
    return uid in ((tac.__dict__.get("_jg1") or {}).get("hunts") or {})


def _cmd4(tac, uid, now, h):
    return bool(_mod("twai_cmdcav").member(tac, uid, now))


def _dd2(tac, uid, now, h):
    if not str(h.get("name") or "").endswith(" DD2"):
        return None   # a DD1 strike of its own (no memory read here)
    job = (tac.__dict__.get("_dd2") or {}).get("job")
    return bool(job) and uid in (job.get("ids") or ())


def _gh5(tac, uid, now, h):
    return uid in ((tac.__dict__.get("_gh5") or {}).get("mates") or {})


def _el3(tac, uid, now, h):
    jobs = (tac.__dict__.get("_el3") or {}).get("jobs") or {}
    return any(isinstance(j, dict) and j.get("b") == uid for j in jobs.values())


def _mx1(tac, uid, now, h):
    return uid in ((tac.__dict__.get("_mx1") or {}).get("jobs") or {})


def _pr2(tac, uid, now, h):
    return uid in ((tac.__dict__.get("_pr2") or {}).get("job") or {})


ADAPTERS = {"JG1": _jg1, "CMD4": _cmd4, "DD1": _dd2, "GH5": _gh5, "EL3": _el3, "MX1": _mx1, "PR2": _pr2}


def job_live(tac, uid, owner, now, h=None):
    """True: the owning module's memory still has uid in its job; False: it ended it (own stop); None: unknown."""
    fn = ADAPTERS.get(owner) or _mod("twai_ridehold").adapter(owner)   # CPP1: CS1's proof (not in ADAPTERS)
    if fn is None:
        return None
    try:
        return fn(tac, uid, now, h or {})
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- premise (rule 4)

def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")


def gof_name(gof, name):
    """Units whose first group has this name."""
    return [x for x, g in gof.items() if str(g.get("name") or "") == name]


def _ids(g, name):
    """{name's unit id} when group g is named name (the backup still in its elephant's group), else empty."""
    s = str((g or {}).get("name") or "")
    return set(_ID.findall(name)) if s == name else set()


def premise(tac, st, u, h, groups, foes):
    """None when the held job's own premise still stands, else the reason it broke (pure)."""
    by = st.get("by_id") or {}
    uid = u["id"]
    if not _alive(u):
        return "%s routs" % uid
    owner = h.get("owner")
    named = set(_ID.findall(str(h.get("name") or "")))
    if h.get("target"):
        named.add(str(h["target"]))
    for x in sorted(named - {uid}):
        v = by.get(x)
        if v is None or (v.get("men") or 0) <= 0:
            return "%s gone" % x
        if v.get("routing") and not (v.get("side") != "A" and owner in PURSUIT):
            return "%s routs" % x
    gof = {}
    for g in groups or ():
        for i in g.get("units") or ():
            gof.setdefault(i, g)
    ARB = _mod("twai_arbiter")
    for x in sorted(h.get("members") or ()):
        v = by.get(x)
        if not _alive(v):
            return "partner %s routs or died" % x
        g = gof.get(x)
        if g is not None:
            o, c = ARB.group_owner(g)
            if o in FLEE_OWNERS or c in FLEE_CLASSES:
                return "partner %s flees (%s)" % (x, g.get("name"))
    if owner in GUARD or str(h.get("name") or "").startswith("Guard general"):
        gens = [v for v in by.values() if v.get("side") == "A" and v.get("general")]
        if not any(_alive(v) for v in gens):
            return "our general dead or routing"
    if (h.get("cls") == "skirmish" or owner in SHOOT) and (u.get("range") or 0) > 0:
        a = u.get("ammo")
        try:
            if a is not None and float(a) <= 0:
                return "no ammunition"
        except (TypeError, ValueError):
            pass
    if str(h.get("name") or "").startswith(SCREENED):
        scr = gof_name(gof, SCREEN % uid)
        if not any(_alive(by.get(x)) for x in scr):
            return "screen of %s pulled away" % uid
    el = ((tac.__dict__.get("_el3") or {}).get("jobs") or {}).get(uid)
    if isinstance(el, dict) and owner in ("EL2", "E1"):
        b = el.get("b")
        if el.get("lost") is not None or (b and (not _alive(by.get(b)) or uid not in
                                                 _ids(gof.get(b), BACKUP % uid))):
            return "backup %s of the elephant lost" % (b or "-")
    if owner in ANVIL and h.get("target"):
        e = by.get(str(h["target"]))
        mates = set(h.get("members") or ()) | {uid}
        others = [v for v in by.values() if v.get("side") == "A" and v["id"] not in mates and _alive(v)]
        try:
            if e is not None and not tac.contacts(e, others):
                return "no anvil on %s" % e["id"]
        except Exception:  # noqa: BLE001
            return "no anvil on %s" % e["id"]
    return None


# ---------------------------------------------------------------- ties (rule 6)

def leader(tac, uid):
    """The formation leader for ties: the owner most members of uid's CMD1 formation in its sector have (tac.board),
    or None."""
    try:
        b = getattr(tac, "board", None)
        for F in ((b.get("formations") or {}).values() if isinstance(b, dict) else ()):
            me = (F.get("units") or {}).get(uid)
            if not me:
                continue
            n = {}
            for x in F["units"].values():
                if x.get("sector") == me.get("sector") and x.get("owner"):
                    n[x["owner"]] = n.get(x["owner"], 0) + 1
            return max(sorted(n), key=lambda k: n[k]) if n else None
    except Exception:  # noqa: BLE001
        pass
    return None


def tie_key(c, holder, lead):
    """Sort key of one candidate (higher wins): holder first, urgency, formation leader, fixed source order."""
    src = c.get("src")
    order = SRC_ORDER.index(src) if src in SRC_ORDER else len(SRC_ORDER)
    return (1 if src == holder else 0, float(c.get("urgency") or 0.0), 1 if lead and src == lead else 0, -order)


def _urgency(tac, uid, src):
    try:
        r = (((tac.__dict__.get("_prop") or {}).get(uid) or {}).get("job") or {}).get(src)
        return float((r or {}).get("urgency") or 0.0)
    except Exception:  # noqa: BLE001
        return 0.0


# ---------------------------------------------------------------- the pass

def apply(tac, st, groups, foes):
    """ARB5 resolver slot (twai_propose.resolve): the commitment pass. Live changes groups in place; shadow logs only.
    Never raises."""
    md = mode()
    if md == "off":
        return
    try:
        _apply(tac, st, groups, foes, md == "live")
    except Exception as e:  # noqa: BLE001
        m = tac.__dict__.get("_arb7b") or {}
        if not m.get("err"):
            m["err"] = True
            _log(tac, "ARB7b error: %s: %s (groups of this tick unchanged from here)" % (type(e).__name__, e))
    if md == "live":
        _late_meter(tac, st, groups)


def _late_meter(tac, st, groups):
    """Live: the ARB0 meter (its Tactician.step call stepped aside) counts the groups after the commitment."""
    try:
        ARB = _mod("twai_arbiter")
        if ARB.ARB0_ON:
            ARB.meter(tac).update(tac, st, groups, late=True)
    except Exception as e:  # noqa: BLE001
        _log(tac, "ARB7b error: meter %s" % e)


def _refresh(h, g, uid, now):
    h["name"] = str(g.get("name") or "")
    h["task"] = g.get("task")
    h["target"] = g.get("target")
    h["members"] = sorted(x for x in (g.get("units") or ()) if x != uid)
    h["copy"] = copy.deepcopy(g)
    h["seen"] = now


def _new(tac, uid, g, own, cls, now):
    PRO = _mod("twai_propose")
    try:
        lv = PRO.cls_of(own, g.get("name"))[2]
    except Exception:  # noqa: BLE001
        lv = _mod("twai_arbiter").level_of(g.get("name")) or "F"
    prio = _mod("twai_arbclaim").CLASSES.get(cls, (0, 0))[0]
    return {"owner": own, "cls": cls, "prio": prio, "level": lv, "since": now}


def _home(groups, cur, name):
    return next((g for g in groups if g is not cur and str(g.get("name") or "") == name), None)


def _others_live(g, uid, by):
    return any(_alive(by.get(x)) for x in (g.get("units") or ()) if x != uid)


def _move(groups, uid, cur, home, h):
    """Moves uid from cur into home (a group of this tick) or into a copy of last tick's job."""
    cur["units"] = [x for x in cur.get("units") or () if x != uid]
    if cur.get("positions"):
        cur["positions"] = [p for p in cur["positions"] if p.get("unit") != uid]
    if not cur["units"]:
        groups.remove(cur)
    if home is not None:
        home["units"] = list(home.get("units") or ()) + [uid]
        return home
    g = copy.deepcopy(h["copy"])
    g["units"] = [uid]
    if g.get("positions"):
        g["positions"] = [p for p in g["positions"] if p.get("unit") == uid]
    groups.append(g)
    return g


def decide(tac, st, u, h, cur, groups, foes, now):
    """("back"|"keep"|"free"|"end", reason, home) for unit u whose final group cur has another owner than h."""
    uid = u["id"]
    by = st.get("by_id") or {}
    ARB, AH, PRO = _mod("twai_arbiter"), _mod("twai_arbhold"), _mod("twai_propose")
    name = str(cur.get("name") or "")
    o, c = ARB.group_owner(cur)
    live = job_live(tac, uid, h["owner"], now, h)
    if c in AH.RELEASE:   # rule 3: a role default (or unknown group)
        if not live or h["owner"] not in KEEP_ROLE:
            return "free", "role default (release)", None
        why = premise(tac, st, u, h, groups, foes)
        if why:
            return "end", why, None
        home = _home(groups, cur, h["name"])
        try:
            touch = {e["id"] for e in tac.contacts(u, foes)}
        except Exception:  # noqa: BLE001
            touch = set()
        if touch and not (h.get("task") == "attack" and h.get("target") in touch):
            return "free", "in melee, the job would pull it out", None
        if home is None and not h.get("copy"):
            return "free", "no job to keep", None
        return "keep", "live job against the role default", home
    if h["cls"] not in AH.HELD:
        return "free", "holder class %s not held" % h["cls"], None
    hold = hold_for(h.get("level"))
    if live is not True:   # premise rule: without the owner's memory as proof the window stays MX2's of today
        hold = min(hold, AH.MX2_HOLD_S)
    if now - h["since"] >= hold:
        return "free", "hold over", None
    if h.get("task") not in AH.HOLD_TASKS:
        return "free", "attack job (never held)", None
    if "job" in PRO.REFLEX.get(o, ()):
        return "free", "valid reflex %s" % o, None
    held = {"owner": h["owner"], "cls": h["cls"], "name": h["name"]}
    if _mod("twai_ridehold").charged(tac, st, u):   # CPP1: an enemy rider charging breaks every rider hold
        return "free", "enemy rider charging (CPP1)", None
    if AH.free_take(tac, st, uid, o, c, name, held, foes):
        return "free", "MX2 exemption", None
    if live is False:
        return "end", "%s ended its job (own stop)" % h["owner"], None
    why = premise(tac, st, u, h, groups, foes)
    if why:
        return "end", why, None
    home = _home(groups, cur, h["name"])
    if home is not None and home.get("task") in AH.HOLD_TASKS and _others_live(home, uid, by):
        res = ("back", "%d s of %d s" % (now - h["since"], hold), home)
    elif live is True and (h.get("copy") or {}).get("task") in AH.HOLD_TASKS and home is None:
        res = ("back", "%d s of %d s, %s still has it" % (now - h["since"], hold, h["owner"]), None)
    else:
        return "free", "job gone", None
    cp = _mod("twai_arbclaim").CLASSES.get(c, (0, 0))[0]
    if cp == h["prio"]:   # rule 2 and 6: a challenger of the same class
        hu, cu = _urgency(tac, uid, h["owner"]), _urgency(tac, uid, o)
        if cu > 0 and cu >= ARB7B_CHALLENGE * hu:
            return "free", "urgency %.2f >= %.1f x %.2f" % (cu, ARB7B_CHALLENGE, hu), None
        lead = leader(tac, uid)
        cands = [{"src": h["owner"], "urgency": hu}, {"src": o, "urgency": cu}]
        win = max(cands, key=lambda x: tie_key(x, h["owner"], lead))
        if win["src"] != h["owner"]:
            return "free", "tie to %s" % o, None
        m = tac.__dict__.get("_arb7b") or {}
        key = (uid, "tie", h["owner"], o, h["since"])
        if key not in m.get("said", {}):
            m["n"]["tie"] = m["n"].get("tie", 0) + 1
        _say(tac, m, key, now, "ARB7b: tie %s %s vs %s (%s, urgency %.1f vs %.1f): holder first" % (
            uid, h["owner"], o, h["cls"], hu, cu))
    return res


def _apply(tac, st, groups, foes, live):
    now = st["tick"]
    m = _meta(tac, now)
    own = m["own"]
    by = st.get("by_id") or {}
    ARB, AH = _mod("twai_arbiter"), _mod("twai_arbhold")
    changed = []
    for uid, (_i, g) in sorted(AH._first(groups).items()):
        u = by.get(uid)
        if u is None or u.get("side") != "A":
            continue
        o, c = ARB.group_owner(g)
        h = own.get(uid)
        if h is not None and o != h["owner"]:
            verdict, why, home = decide(tac, st, u, h, g, groups, foes, now)
            if verdict in ("back", "keep"):
                if live:
                    _move(groups, uid, g, home, h)
                    changed.append(uid)
                    m["n"][verdict] += 1
                    m["events"] = (m["events"] + [(now, uid, verdict, h["name"], h.get("target"))])[-200:]
                key = (uid, verdict, h["owner"], o, h["since"])
                if verdict == "back":
                    text = "%s stays with %s (%s holds, %s): %s waits" % (uid, h["owner"], h["name"], why, o)
                else:
                    text = "%s keeps its live job %s against the role default (%s)" % (uid, h["name"], g.get("name"))
                _say(tac, m, key, now, ("ARB7b: " if live else "ARB7b shadow: would: ") + text)
                continue
            if verdict == "end":
                m["n"]["premise"] += 1
                _say(tac, m, (uid, "end", h["owner"], h["since"]), now,
                     "ARB7b: %s leaves %s at once (%s): %s takes it" % (uid, h["name"], why, o))
        if h is None or o != h["owner"]:
            h = own[uid] = _new(tac, uid, g, o, c, now)
        _refresh(h, g, uid, now)
    for uid in [x for x in own if x not in by]:
        own.pop(uid, None)
    if changed and live:
        _resettle(tac, st, groups, foes, changed, m)


def _resettle(tac, st, groups, foes, changed, m):
    """CMD6b settle again after the resolver when a line 1 unit changed (CRITIC_2: the resolver can undo CMD6b)."""
    try:
        CMD, LD = _mod("twai_command"), _mod("twai_cmdlead")
        if not (CMD.CMD1_ON and LD.CMD6B_ON):
            return
        line = {u["id"] for u in _mod("twai_pairfront").line_units(tac, st)}
        if line & set(changed):
            LD.settle(tac, st, groups, foes)
            m["n"]["settle"] += 1
    except Exception as e:  # noqa: BLE001
        _log(tac, "ARB7b error: settle %s" % e)


def family_rule(tac, uid, dim, cands, now):
    """ARB5 family rule (GOLIVE1, ARB5 live): a unit the commitment kept or moved back this tick goes only to a reflex
    job (twai_propose.REFLEX, job dimension); other challengers of the held job drop out. Never raises."""
    try:
        if dim != "job" or mode() != "live":
            return cands
        m = tac.__dict__.get("_arb7b") or {}
        if m.get("tick") != now or not any(e[0] == now and e[1] == uid for e in m.get("events") or ()):
            return cands
        PRO = _mod("twai_propose")
        return [c for c in cands if c.get("kind") == "final" or "job" in PRO.REFLEX.get(c.get("src"), ())]
    except Exception:  # noqa: BLE001
        return cands


try:   # GOLIVE1: register the commitment's family rule in ARB5's resolver (twai_propose has no import of this module)
    _mod("twai_propose").register("ARB7b", family_rule)
except Exception:  # noqa: BLE001
    pass
