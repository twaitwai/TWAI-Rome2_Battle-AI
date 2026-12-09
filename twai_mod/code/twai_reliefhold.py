"""twai_reliefhold.py - H4c: a live H4 relief (a CMD5 loan) holds its reliever (game test 20261206_000910, battle 1).

Owner rule 06.12.: no free-standing new rule; the existing parts hold the loan. Battle 1 (defence): the only line 2
unit A1.8 (spears, 225 men) relieved nobody in time while the hoplites A1.6 lost about 100 men. H4 chose A1.8 for A1.6
at 00:19:37 (CMD5 loan); SP3b took it the same tick as a wing guard; SW1 halted it at 00:19:53 to take the charge of
the general rider E1.1, still 77 m away and walking; LR1's directive "A1.8 attack E1.7" (the same relief) ended the
H4 job at 00:20:02 ("the reliever has another order", the loan ended and rested 10 s); NR1c froze the directive's
march at 00:20:12 (E1.1 29 m beside it, slowly closing).

The ask is the loan book (twai_cmdhelp._live: the writers' stores read live, CMD5 ends count, so its 60 s cap, a lost
contact or a routed loser free the unit at once). A writer may not take uid while
  - uid is the helper of a live H4 loan (src "H4") and
  - uid's group is the relief: an attack on the loan's enemy or on another enemy in contact with the loser and
  - there is no emergency:
      the reliever routs;
      a live ARB1 claim of class exit or emergency from another source (the general in danger by the GE rules);
      a charge that hits the reliever itself: a free enemy (not one of the relief's enemies, not pinned by another
      own unit, not a shooter by NR1 CHASE_SKIP) in contact with it (T.CONTACT), or closing at SW1_CLOSE_MS or more
      and at it within SW1B_ETA_S (twai_spearwait values; closing speed from tac.poshist over the SW1 window).
Askers (hooks of one to three lines in their modules):
  SW1 (twai_spearwait._unit, before SW1b): no standing brace; the relief attack stays, riders stay gated for the
    executor (st["sw1_wait"]).
  SP3b (twai_wingguard._one free): the wing guard does not take the reliever.
  NR1c (twai_noretreat.chase_hold, chase): no chase hold on the relief march (a PA1 path round move included).
  H4 (twai_relief2._run_jobs, same): the job does not end when the reliever's other order is Claude's attack on the
    relief's enemy (an LR1 directive too, its flank approach included); no second group, the hand-over check runs on.
  CMD5 (twai_cmdhelp._end_why, same_take): Claude's directive or a PT1 task on the relief's enemy is no take.
Not hooked, they ask already: EL2, GN1, H2, H2b, PK1 (CMD8a twai_cmdroute._loan refuses a live loan of another
writer); the GE4 escort (skips units in used, runs after H4); MX1 (takes only idle line 2 groups, never a relief).
Logs "H4c: A1.8 stays on its relief of A1.6 (SW1 take refused: loan)" once per writer and unit per H4C_SAY_S;
"H4c: A1.8 keeps its relief of A1.6: Claude's attack on E1.7 is the same relief" once per job.
State tac._h4c. No import at load (lazy sys.modules lookups). Never raises ("H4c error" once). Switch H4C_ON False:
every function answers no (today's behaviour)."""
import math
import sys

H4C_ON = True              # owner 17.11.: new switches on
H4C_SAY_S = 10             # as CMD5_REFUSE_GAP_S: one refusal line per writer and unit per this many s
H4C_TAKERS = ("Claude", "PT1")   # board owners whose attack on the relief's enemy is the same relief (S level)
INF = float("inf")


def _mod(name):
    try:
        return sys.modules.get(name) or __import__(name)
    except ImportError:
        return None


def _p(u):
    return float(u["x"]), float(u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")


def _mem(tac, now):
    m = tac.__dict__.get("_h4c")
    if not isinstance(m, dict) or (m.get("tick") is not None and now is not None and now < m["tick"]):
        m = tac.__dict__["_h4c"] = {"tick": None, "said": {}, "kept": set(), "err": False}   # new battle
    if now is not None:
        m["tick"] = now
    return m


def _err(tac, e):
    try:
        m = _mem(tac, None)
        if m.get("err"):
            return
        m["err"] = True
        tac.log("H4c error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------- the loan and the relief
def loan(tac, uid):
    """(loser, enemy) of the live H4 loan whose helper is uid (CMD5 book, its ends counted), else None."""
    H, m5 = _mod("twai_cmdhelp"), tac.__dict__.get("_cmd5")
    if not H4C_ON or uid is None or H is None or not getattr(H, "CMD5A_ON", False) or not isinstance(m5, dict):
        return None
    rec = H._live(tac, m5).get(uid)
    return (rec[1], rec[2]) if rec is not None and rec[0] == "H4" else None


def relief_ids(loser, threat, foes):
    """The relief's enemies: the loan's enemy and every enemy in contact with the loser (NR1 touching)."""
    ids = {threat} if threat else set()
    if loser is not None:
        ids |= {e["id"] for e in _mod("twai_noretreat").touching(loser, foes)}
    return ids


def is_relief(g, ids):
    return isinstance(g, dict) and g.get("task") == "attack" and g.get("target") in ids


def _closing(tac, e, here, now):
    """Closing speed of e towards here (m/s) from tac.poshist over the SW1 window; without history a moving enemy
    heading at here counts as SW1 does (twai_spearwait.closing)."""
    SW = _mod("twai_spearwait")
    ph = ((getattr(tac, "poshist", None) or {}).get(e["id"])) or []
    if now is not None:
        win = _mod("twai_gamespeed").window(tac, 3, now)
        old = [p for p in ph if 1 <= now - p[0] <= win]
        if old:
            p = old[0]
            return (_d((p[1], p[2]), here) - _d(_p(e), here)) / float(now - p[0])
    b = e.get("bearing")
    if e.get("moving") and b is not None and SW._off(float(b), SW._bearing(_p(e), here)) < SW.SW1_HEAD_DEG:
        return SW.SW1_CLOSE_MS * 2
    return 0.0


def emergency(tac, u, own, foes, ids, now):
    """Why the reliever u must answer something else now (rout, GE claim, a charge that hits it), or None."""
    if not _alive(u):
        return "it routs"
    ACL = _mod("twai_arbclaim")
    c = ACL.claim_of(tac, u["id"], now) if ACL is not None else None
    if c and c.get("cls") in ("exit", "emergency") and c.get("src") != "H4":
        return "%s claim, %s" % (c.get("src"), c.get("cls"))
    NR, SW = _mod("twai_noretreat"), _mod("twai_spearwait")
    here = _p(u)
    for e in foes:
        if e["id"] in ids or not _alive(e):
            continue
        try:
            if tac.db.role_of(e) in NR.CHASE_SKIP:
                continue                      # shooters do not run a unit down (NR1c)
        except Exception:  # noqa: BLE001
            pass
        if any(o["id"] != u["id"] and NR.touching(o, [e]) for o in own):
            continue                          # pinned by another own unit: it charges nobody
        if NR.touching(u, [e]):
            return "%s in contact" % e["id"]
        d, v = _d(here, _p(e)), _closing(tac, e, here, now)
        if v >= SW.SW1_CLOSE_MS and d / v <= SW.SW1B_ETA_S:
            return "%s charges it (%.0f m, %.1f m/s)" % (e["id"], d, v)
    return None


# ---------------------------------------------------------------- hooks
def holds(tac, u, writer, own, foes, g=None, groups=None, now=None):
    """Hook (SW1, SP3b, NR1c): the loser's id when writer may not take own unit u (a live H4 loan, u's group is the
    relief, no emergency), else None. g: u's group; None: the first group of groups (else tac.last_groups, the final
    groups of this tick) that lists u. Logs the refusal. Never raises."""
    if not H4C_ON or u is None:
        return None
    try:
        uid = u["id"]
        ln = loan(tac, uid)
        if ln is None:
            return None
        if g is None:
            gs = groups if groups is not None else (getattr(tac, "last_groups", None) or [])
            g = next((x for x in gs if isinstance(x, dict) and uid in (x.get("units") or ())), None)
        loser = next((o for o in own if o["id"] == ln[0]), None)
        ids = relief_ids(loser, ln[1], foes)
        if not is_relief(g, ids) or emergency(tac, u, own, foes, ids, now) is not None:
            return None
        m = _mem(tac, now)
        key, t = (writer, uid), (now if now is not None else 0)
        if t - m["said"].get(key, -INF) >= H4C_SAY_S:
            m["said"][key] = t
            tac.log("H4c: %s stays on its relief of %s (%s take refused: loan)" % (uid, ln[0], writer))
        return ln[0]
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def chase(tac, u, own, foes, now, ch):
    """Hook (NR1c twai_noretreat.chase_hold): the chasers ch, or [] when u holds its relief (no chase hold, no march
    stop; asked only when NR1c would hold). Never raises."""
    return [] if ch and holds(tac, u, "NR1c", own, foes, now=now) else ch


def _directive_on(tac, uid, ids):
    d = ((getattr(tac, "directives", None) or {}).get(uid) or (None,))[0]
    return d["target"] if isinstance(d, dict) and d.get("action") == "attack" and d.get("target") in ids else None


def same(tac, st, job, loser, near):
    """Hook (H4 _run_jobs): True when the reliever is used this tick by the same relief: Claude's directive attacks the
    relief's enemy or another enemy in contact with the loser. Logs once per job. Never raises."""
    if not H4C_ON:
        return False
    try:
        rid = job.get("rel")
        tgt = _directive_on(tac, rid, {job.get("foe")} | {e["id"] for e in near or ()})
        if tgt is None:
            return False
        m = _mem(tac, st.get("tick"))
        k = (rid, loser, job.get("t0"))
        if k not in m["kept"]:
            m["kept"].add(k)
            tac.log("H4c: %s keeps its relief of %s: Claude's attack on %s is the same relief" % (rid, loser, tgt))
        return True
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False


def same_take(tac, rec, ent, by):
    """Hook (CMD5 _end_why): True when the board owner of an H4 loan's helper (Claude, PT1) attacks the loan's enemy
    or another enemy in contact with the loan's unit: no take, the loan stays. Never raises."""
    if not H4C_ON or rec.get("src") != "H4" or (ent or {}).get("owner") not in H4C_TAKERS:
        return False
    try:
        foes = [x for x in by.values() if x.get("side") != "A" and _alive(x)]
        ids = relief_ids(by.get(rec.get("to")), rec.get("threat"), foes)
        if ent.get("target") in ids:
            return True
        return ent.get("owner") == "Claude" and _directive_on(tac, rec.get("unit"), ids) is not None
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False
