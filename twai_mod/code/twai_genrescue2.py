"""twai_genrescue2.py: GE5 (owner 21.11., game test 20261121_142115 battle 2: the general A1.1 ended with "GE2:
counter-charges E1.5 (alone)"), switch GE5_ON. Field only (GE2 gate). Never raises. Shared helpers for three hooks.
1 Rescue before a lonely counter-charge (group, helpers; hook in twai_genfight._fight and help_groups). Where GE2 would
  counter-charge a chaser ALONE (no helpers, not in contact), GE3's rescue is asked first (twai_genguard._spear_pick,
  _cav_pick, _resc_fail): free spears first, else a meeting with own cavalry. Owner 21.11.: "back, best to free spears,
  else own cavalry; both ride to the middle or where there is no fight, and fight together against the enemy that
  attacks the general." No rescue: the old counter-charge stays. The plan lives in the GE2 job (j["ge5"]) and is
  checked every tick with GE3's fail rules. Names stay under the GE2 prefix (twai_arbiter.OWNERS: emergency).
2 Spears as guards (order, escort; hooks in twai_genguard._spear_pick and twai_genpos._escort_id). Owner 21.11.
  evening: the guards and the escort are spears, never pikes, but pikes within GE5_PIKE_NEAR_M of the general support
  him. Spears are plain spears and hoplites (karte spears.1, spears.2); pikes are units with twai_pikes.pike true.
  order: spears and hoplites first, then pikes within GE5_PIKE_NEAR_M (nearest first), no other pikes.
  escort: a pike escort (Claude's choice) is replaced by the nearest free spear or hoplite unit; none: the old escort.
3 SP3 (owner 21.11. night): plain spears (json role spear_inf, no pike, not label "spear phalanx") go against cavalry;
  hoplites (twai_pikes.label "spear phalanx") are slow and, like pikes, strong only frontally as a block. Switch SP3_ON.
  escort: a hoplite or pike escort is replaced by the nearest free plain spear unit, else by other free foot (not
  hoplites, pikes, missiles, elephants); none at all: the old escort. order: plain spears, then hoplites only when no plain
  spear unit is in the list, then pikes within GE5_PIKE_NEAR_M. wing_guards: against free enemy cavalry the nearest plain
  spear unit of line 1 or 2 stands 20 m behind the end of line 1 on that side ("Spear guard SP3 <uid>", claim class
  safety), while the cavalry is within SP3_SIDE_M of that end; at most one unit per side.
No import of twai_tactics."""
import math

import twai_genescape as GE

GE5_ON = True            # GE5 (owner 21.11.): rescue before a lonely counter-charge, spears (not pikes) as guards
GE5_PIKE_NEAR_M = 15.0   # a pike unit counts as a guard only this close to the general
SP3_ON = True            # SP3 (owner 21.11. night): plain spears against cavalry, hoplites and pikes as a block
SP3_WING_ON = True       # SP3b (owner 22.11.): on with the twai_wingguard redesign (8 seeds own alive 5.25 against 5.12 off); old body: SP3B_ON off
SP3_SIDE_M = 300.0       # the wing guard stays while enemy cavalry is within this of the end of line 1
SP3_BACK_M = 20.0        # it stands this far behind the end of line 1
SP3_NAME = "Spear guard SP3 %s"
RESCUE_G = "General GE2 rescue to spears %s"
MEET_G = "General GE2 rescue meets %s"
RIDER_G = "Guard general GE2 rescue %s"


def _d(a, b):
    return math.hypot(float(a["x"]) - float(b["x"]), float(a["z"]) - float(b["z"]))


def _GG():
    import twai_genguard as GG
    return GG


def _err(tac, ex):
    msg = "%s: %s" % (type(ex).__name__, ex)
    try:
        seen = tac.__dict__.setdefault("_ge5_err", set())
        if msg not in seen:
            seen.add(msg)
            tac.log("GE5 error: %s" % msg)
    except Exception:  # noqa
        pass


# ---------------------------------------------------------------- 2. spears, not pikes
def is_pike(tac, a):
    import twai_pikes as PK
    return bool(PK.pike(tac.db, a["type"]))


def label(tac, a):
    """"hoplites" for the pike_inf role without pike weapon (twai_pikes.label: spear phalanx), else "spears"."""
    try:
        import twai_pikes as PK
        return "hoplites" if PK.label(tac.db, tac.db.get(a["type"]) or {}) == "spear phalanx" else "spears"
    except Exception:  # noqa
        return "spears"


def is_hoplite(tac, a):
    try:
        import twai_pikes as PK
        return PK.label(tac.db, tac.db.get(a["type"]) or {}) == "spear phalanx"
    except Exception:  # noqa
        return False


def plain(tac, a):
    """SP3: a plain spear unit: spear role, no pike, no hoplite."""
    d = tac.db.get(a["type"]) or {}
    return GE._T(tac).is_spear(d, tac.db.role_of(a)) and not is_pike(tac, a) and not is_hoplite(tac, a)


def order(tac, g, units):
    """Guard candidates in GE5 order: spears and hoplites first (nearest to the general first), then pikes within
    GE5_PIKE_NEAR_M; other pikes dropped. SP3: plain spears first, hoplites only when no plain spear unit is in the
    list, then pikes within GE5_PIKE_NEAR_M. On an error: the nearest-first order of GE3."""
    try:
        pk = [a for a in units if is_pike(tac, a) and _d(a, g) <= GE5_PIKE_NEAR_M]
        if SP3_ON:
            sp = [a for a in units if plain(tac, a)]
            hop = [] if sp else [a for a in units if is_hoplite(tac, a) and not is_pike(tac, a)]
            return sorted(sp, key=lambda u: _d(u, g)) + sorted(hop, key=lambda u: _d(u, g)) \
                + sorted(pk, key=lambda u: _d(u, g))
        sp = [a for a in units if not is_pike(tac, a)]
        return sorted(sp, key=lambda u: _d(u, g)) + sorted(pk, key=lambda u: _d(u, g))
    except Exception as ex:  # noqa
        _err(tac, ex)
        return sorted(units, key=lambda u: _d(u, g))


def escort(tac, st, uid, g=None):
    """The unit that guards the general: uid, or when uid is a pike unit (SP3: a hoplite or pike unit) the nearest free
    spear unit (SP3: plain spears, else other foot), once per choice logged. None st: uid."""
    try:
        if not (GE5_ON or SP3_ON) or st is None or not uid:
            return uid
        u = st["by_id"].get(uid)
        if u is None or not (is_pike(tac, u) or (SP3_ON and is_hoplite(tac, u))):
            return uid
        g = g or next((x for x in tac.own(st) if tac.is_general(x)), None)
        if g is None:
            return uid
        m = tac.__dict__.setdefault("_ge5", {"esc": {}})
        keep = m["esc"].get(uid)
        foes = tac.foes(st)
        off = set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "retreating", None) or {})
        off |= set((getattr(tac, "relief", None) or {}).values())
        T = GE._T(tac)

        def base(a):
            return (a["id"] not in (uid, g["id"]) and GE._alive(a) and a.get("side") == "A" and a.get("kind") != "ship"
                    and not GE._cav(tac, a) and not tac.is_general(a) and a["id"] not in off
                    and not tac.contacts(a, foes))
        if SP3_ON:
            what = "pikes" if is_pike(tac, u) else "hoplites"
            c = [a for a in tac.own(st) if base(a) and plain(tac, a)]
            tag = "spears"
            if not c:                                  # no plain spears: other free foot (not hoplites, pikes, missiles)
                tag = "foot"
                c = [a for a in tac.own(st) if base(a) and not T.is_missile(tac.db.role_of(a))
                     and tac.db.role_of(a) not in ("elephant", "ship") and not is_pike(tac, a)
                     and not is_hoplite(tac, a)]
        else:
            what, tag = "pikes", None
            c = [a for a in tac.own(st) if base(a) and T.is_spear(tac.db.get(a["type"]) or {}, tac.db.role_of(a))
                 and not is_pike(tac, a)]
        if not c:
            m["esc"].pop(uid, None)
            return uid
        a = next((x for x in c if x["id"] == keep), None) or min(c, key=lambda x: _d(x, g))
        if m["esc"].get(uid) != a["id"]:
            m["esc"][uid] = a["id"]
            if SP3_ON:
                tac.log("SP3: escort %s is %s: %s (%s) guards the general instead" % (uid, what, a["id"], tag))
            else:
                tac.log("GE5: escort %s is pikes: %s (%s) guards the general instead" % (uid, a["id"], label(tac, a)))
        return a["id"]
    except Exception as ex:  # noqa
        _err(tac, ex)
        return uid


# ---------------------------------------------------------------- 3. SP3 wing guard against cavalry
def _hold_name(groups, uid):
    g = next((x for x in groups if uid in (x.get("units") or [])), None)
    return str((g or {}).get("name") or "")


def _side(s_):
    return "right" if s_ > 0 else "left"


def wing_guards(tac, st, groups, foes, used):
    """Hook at the end of twai_genpos.apply. Against free enemy cavalry the nearest plain spear unit of line 2 or the reserve (free:
    no melee, no directive, no plan task, claim allows safety) stands SP3_BACK_M behind the end of line 1 on the
    cavalry's side, facing it (no such unit: a plain spear unit that already is the outermost line 1 unit there guards in place), while the cavalry is within SP3_SIDE_M of that end. At most one unit per side. Writes a
    safety claim (twai_arbclaim.take). Field only. Never raises."""
    try:
        if not SP3_ON or not SP3_WING_ON or not GE.field(tac) or getattr(tac, "hopeless", False):
            return
        import twai_wingguard as WG
        if WG.SP3B_ON:                         # SP3b (owner 22.11.): back to back, strikes only by the owner rule
            return WG.apply(tac, st, groups, foes, used)
        import twai_arbclaim as ACL
        now = st["tick"]
        m = tac.__dict__.get("_sp3")
        if not isinstance(m, dict) or now < m.get("tick", now):
            m = tac.__dict__["_sp3"] = {"tick": now, "side": {}}
        m["tick"] = now
        fwd, lat = tac.axes()
        ln = [u for u in tac.with_role(st, "line1") if tac.alive(u)]
        own = tac.own(st)
        cav = [e for e in foes if not e.get("routing") and tac.is_free_cav(e, own)] if ln else []
        if not cav:
            for s_, uid in list(m["side"].items()):
                tac.log("SP3: %s released from the %s end of the line (no free cavalry)" % (uid, _side(s_)))
            m["side"].clear()
            return
        lt = [u["x"] * lat[0] + u["z"] * lat[1] for u in ln]
        half = [0.5 * float(u.get("width") or 0.0) for u in ln]
        mid = sum(lt) / len(lt)
        taken = set()
        for s_ in (-1, 1):
            k = max(range(len(ln)), key=lambda i: s_ * lt[i])
            L = lt[k] + s_ * half[k]
            f = ln[k]["x"] * fwd[0] + ln[k]["z"] * fwd[1]
            end = (fwd[0] * f + lat[0] * L, fwd[1] * f + lat[1] * L)
            near = [e for e in cav if s_ * (e["x"] * lat[0] + e["z"] * lat[1] - mid) > 0
                    and math.hypot(e["x"] - end[0], e["z"] - end[1]) <= SP3_SIDE_M]
            keep = m["side"].get(s_)
            if not near:
                if keep is not None:
                    tac.log("SP3: %s released from the %s end of the line (no cavalry within %d m)"
                            % (keep, _side(s_), SP3_SIDE_M))
                    m["side"].pop(s_, None)
                continue
            e0 = min(near, key=lambda e: math.hypot(e["x"] - end[0], e["z"] - end[1]))

            def free(a, roles):
                hn = _hold_name(groups, a["id"])
                return (a["id"] not in taken and GE._alive(a) and a.get("kind") != "ship" and plain(tac, a)
                        and tac.roles.get(a["id"]) in roles and not tac.contacts(a, foes)
                        and not hn.startswith(("Claude:", "Plan:", "Guard general", "General"))
                        and ACL.may_take(tac, a["id"], "SP3", now))
            c = [x for x in own if free(x, ("line2", "reserve"))]      # line 1 stays in the line (owner 21.11.)
            if c:
                a = next((x for x in c if x["id"] == keep), None) or min(
                    c, key=lambda x: math.hypot(x["x"] - e0["x"], x["z"] - e0["z"]))   # the kept guard stays
            elif free(ln[k], ("line1",)):                              # the outermost line 1 unit is plain spears: in place
                a = ln[k]
                taken.add(a["id"])
                if keep != a["id"]:
                    m["side"][s_] = a["id"]
                    tac.log("SP3: %s guards the %s end in the line against %s" % (a["id"], _side(s_), e0["id"]))
                continue
            else:
                m["side"].pop(s_, None)
                continue
            taken.add(a["id"])
            p = tac.clamp_to_map((end[0] - fwd[0] * SP3_BACK_M, end[1] - fwd[1] * SP3_BACK_M))
            grp = {"name": SP3_NAME % a["id"], "units": [a["id"]], "task": "move", "to": [p[0], p[1]], "shape": "free",
                   "positions": [{"unit": a["id"], "x": p[0], "z": p[1]}], "face": [e0["x"], e0["z"]], "run": True}
            ACL.take(tac, groups, a["id"], grp, "SP3", "spear guard against %s" % e0["id"], now)
            used.add(a["id"])
            tac.notes[a["id"]] = "SP3: spear guard at the %s end of the line against %s" % (_side(s_), e0["id"])
            if keep != a["id"]:
                m["side"][s_] = a["id"]
                tac.log("SP3: %s guards the %s end of the line against cavalry %s (%.0f m)" % (
                    a["id"], _side(s_), e0["id"], math.hypot(e0["x"] - end[0], e0["z"] - end[1])))
    except Exception as ex:  # noqa
        _err(tac, ex)


# ---------------------------------------------------------------- 1. rescue before a lonely counter-charge
def _text(tac, st, g, c, r, p, tt):
    if r["kind"] == "sp":
        return "to free spears %s (%.0f, %.0f), %s needs %.0f s, he %.0f s with turn %.1f s" % (
            r["uid"], p[0], p[1], c["id"], tt[1], tt[0], tt[3])
    return "meets %s at (%.0f, %.0f) (%s), both against %s" % (r["uid"], p[0], p[1], r.get("how", ""), c["id"])


def _alone(tac, st, g, c, foes):
    """GE2 would counter-charge alone: the solo forecast reaches GE1_SOLO_R, or no free own unit reaches the chaser
    within FC_WINDOW_S (twai_genfight._helpers would call nobody)."""
    FX = __import__("twai_genfight")
    FC = FX._m()[0]
    own = tac.own(st)
    if FX.ratio(tac, st, g, c, foes, own) >= FX._solo_r():
        return True
    for m in FC._free_own(tac, st, g, foes, own, c):
        if tac.is_general(m) or m.get("kind") == "ship":
            continue
        t = FC.eta(tac, m, c, foes)
        if t is not None and t <= FC.FC_WINDOW_S:
            return False
    return True


def _plan(tac, st, g, c, foes, dangers, now):
    """A new rescue (dict with kind, uid, t0, join, p, text) or None: free spears first, else own cavalry."""
    GG = _GG()
    a, p, tt = GG._spear_pick(tac, st, [], foes, g, c, dangers,
                                  __import__("twai_genfight").GE1_SAFE_S, GE._T(tac).GENERAL_ALONE_M)   # as GE1's foot choice: his time + margin <= its time
    if a is not None:
        r = {"kind": "sp", "uid": a["id"], "eid": c["id"], "t0": now, "join": False, "p": p}
        r["text"] = _text(tac, st, g, c, r, p, tt)
        return r
    a = GG._cav_pick(tac, st, [], foes, g, now)
    if a is not None and _d(a, g) > GE._T(tac).GENERAL_ALONE_M:   # the nearest is too far: all are (GE1's reach)
        a = None
    if a is not None:
        p, how = GG._meet(tac, st, foes, g, a)
        r = {"kind": "cav", "uid": a["id"], "eid": c["id"], "t0": now, "join": False, "p": p, "how": how}
        r["text"] = _text(tac, st, g, c, r, p, None)
        return r
    return None


def _join(tac, r, g, c, a):
    """The chaser within GE3_JOIN_M of the general or the rider: both attack it (once, logged)."""
    if not r["join"] and min(_d(c, g), _d(c, a)) <= _GG().GE3_JOIN_M:
        r["join"] = True
        tac.log("GE5: rescue %s attacks %s with the general" % (a["id"], c["id"]))


def group(tac, st, g, c, foes, j, now):
    """The general's group of a rescue instead of the lonely counter-charge, or None (the old counter-charge).
    Called by twai_genfight._fight when he would counter-charge alone. Never raises."""
    try:
        if not GE5_ON:
            return None
        GG = _GG()
        dangers = GG._dangers(tac, st, g, foes, now)
        if not any(x["id"] == c["id"] for x, _ in dangers):
            dangers.append((c, None))
        r = j.get("ge5")
        if r is not None and r.get("eid") != c["id"]:
            r = j["ge5"] = None
        if r is not None:
            a = st["by_id"].get(r["uid"])
            why = ("%d s" % GG.GE3_RESCUE_S) if r["kind"] == "cav" and now - r["t0"] > GG.GE3_RESCUE_S \
                else GG._resc_fail(tac, st, [], foes, g, a, c, r, dangers)
            if why:
                tac.log("GE5: rescue of general %s by %s over (%s)" % (g["id"], r["uid"], why))
                r = j["ge5"] = None
        if r is None:
            if j.get("ge5_no") or not _alone(tac, st, g, c, foes):   # a new plan only at the decision, for a lonely charge
                j["ge5_no"] = True                # decided: a counter-charge never turns back into a ride (GE2 3c)
                return None
            r = _plan(tac, st, g, c, foes, dangers, now)
            if r is None:
                j["ge5_no"] = True
                return None
            j["ge5"] = r
            tac.log("GE5: general %s rescue instead of a counter-charge alone: %s" % (g["id"], r["text"]))
        a = st["by_id"][r["uid"]]
        if r["kind"] == "sp":
            p = GE._point(tac, a, c, g)
            nm, note = RESCUE_G % a["id"], "GE5: rides to free spears %s, away from %s" % (a["id"], c["id"])
        else:
            _join(tac, r, g, c, a)
            r["p"] = p = GG._meet(tac, st, foes, g, a)[0]
            nm, note = MEET_G % a["id"], "GE5: meets %s, both against %s" % (a["id"], c["id"])
            if r["join"]:
                tac.notes[g["id"]] = "GE5: attacks %s together with %s" % (c["id"], a["id"])
                return {"name": nm, "units": [g["id"]], "task": "attack", "target": c["id"], "run": True,
                        "on_target_lost": "halt", "cycle": False, "ge1": True}
        tac.notes[g["id"]] = note
        return {"name": nm, "units": [g["id"]], "task": "move", "to": [p[0], p[1]], "shape": "free",
                "positions": [{"unit": g["id"], "x": p[0], "z": p[1]}], "run": True, "ge1": True}
    except Exception as ex:  # a running battle must not stop because of one rule
        _err(tac, ex)
        return None


def helpers(tac, st, foes, used, j, c):
    """Hook in twai_genfight.help_groups: the rescue unit's group (free spears attack the chaser once it is within
    GE1_HELP_M; cavalry rides to the meeting point, then attacks). [] without a running rescue."""
    try:
        r = j.get("ge5") if GE5_ON else None
        if r is None:
            return []
        if j["helpers"]:                           # helpers were called after all: the old fight
            j["ge5"] = None
            return []
        a = st["by_id"].get(r["uid"])
        if not GE._alive(a) or a["id"] in used:
            return []
        if r["kind"] == "sp":
            if _d(a, c) > GE.GE1_HELP_M or any(e["id"] != c["id"] for e in
                                               GE._mods()[0].touching(a, foes)):
                return []
            grp = {"name": RIDER_G % a["id"], "units": [a["id"]], "task": "attack", "target": c["id"], "run": True,
                   "on_target_lost": "halt"}
        elif (_join(tac, r, next((x for x in tac.own(st) if tac.is_general(x)), a), c, a) or r["join"]):
            grp = {"name": RIDER_G % a["id"], "units": [a["id"]], "task": "attack", "target": c["id"], "run": True,
                   "on_target_lost": "halt"}
        else:
            p = r["p"]
            grp = {"name": RIDER_G % a["id"], "units": [a["id"]], "task": "move", "to": [p[0], p[1]],
                   "shape": "free", "positions": [{"unit": a["id"], "x": p[0], "z": p[1]}], "run": True}
        used.add(a["id"])
        tac.notes[a["id"]] = "GE5: rescues the general from %s" % c["id"]
        return [grp]
    except Exception as ex:  # noqa
        _err(tac, ex)
        return []
