"""twai_armycensus.py - MULTI1a: army census log, arrivals per army key and side (02.12.2026). Log only.

Why: design twai_dev/docs/MULTIARMY_DESIGN.md (sections 1, 3, 9). The Lua bridge numbers every army of the AI alliance
A1, A2, ... and of the player alliance E1, E2, ... (id prefix before the dot). Same-faction reinforcements were seen
once folded into A1 (session 20261202_003728: "army A1 grew from 12 to 26"); no log ever had an A2 or E2 id. Whether
an allied faction arrives as A2 is unconfirmed. This module logs what the game does, so one owner game settles it.

update(tac, st) (Tactician.observe hook beside LATE1, every tick, cheap):
- deployment: the armies are only remembered (base).
- first battle tick: one start line with every army key, its living units, its general and, for the main armies A1
  and E1, the unit count in twai_prebattle.txt (attacker.units / defender.units by tac.battle["ai"]).
- later: new unit ids are collected per army key and logged once per arrival event (after MULTI1A_QUIET_S without
  more new ids of that key): "MULTI1: army A2 appeared at t=23 s: 8 units around (x, z), general A2.1 (type), ..."
  or "MULTI1: army A1 grew from 12 to 26 at t=41 s (14 new units around (x, z), no general), ...".
- class by MULTI1_WING (design section 3): "auto": a new key A2+ is a "wing candidate", growth of a known key is a
  "merge"; "merge": everything is a merge. Player side (E2+): "helper candidate" (design section 7, HELP1).
summary(tac) (Commander.close): flushes pending arrivals, one line per battle.
Player side positions: the centroid uses visible units only (fog of war), hidden ones are counted.
Changes nothing: reads st, writes only tac._multi1a and the log. Never raises. Switch MULTI1A_ON.
"""
import os
import time

MULTI1A_ON = True          # owner 17.11.: new switches on (log only)
MULTI1_WING = "auto"       # design section 3: "auto" = a new army key A2+ is a wing, "merge" = today's behaviour
#                            (later MULTI1 packages import it from this module)
MULTI1A_QUIET_S = 3        # chosen: an arrival event ends after this many seconds without a new id of that army key
PB_MAX_AGE_S = 1800.0      # same freshness limit as the other twai_prebattle.txt readers


def state(tac):
    s = tac.__dict__.get("_multi1a")
    if s is None:
        s = tac._multi1a = {"init": False, "seen": set(), "keys": set(), "prev": {}, "pend": {}, "events": [],
                            "start": {}, "pb": None, "tick": None}
    return s


def _key(uid):
    return str(uid).rpartition(".")[0]


def _alive(st):
    return [u for u in (st or {}).get("units") or [] if u.get("kind") != "ship" and (u.get("men") or 0) > 0]


def _counts(us):
    out = {}
    for u in us:
        k = _key(u.get("id", ""))
        if k:
            out[k] = out.get(k, 0) + 1
    return out


def _where(us):
    """'around (x, z)' from the visible units (fog of war on the player side), hidden ones counted."""
    vis = [u for u in us if u.get("visible") is not False]
    hid = len(us) - len(vis)
    if not vis:
        return "position unseen (%d hidden)" % hid
    txt = "around (%d, %d)" % (round(sum(u["x"] for u in vis) / len(vis)), round(sum(u["z"] for u in vis) / len(vis)))
    return txt + (" (%d hidden)" % hid if hid else "")


def _general(tac, us):
    for u in sorted(us, key=lambda u: str(u.get("id"))):
        try:
            g = tac.is_general(u)
        except Exception:  # noqa: BLE001
            g = bool(u.get("general"))
        if g:
            return "general %s (%s)" % (u.get("id"), u.get("type", "?"))
    return "no general"


def _prebattle(tac):
    """{key: value} of twai_prebattle.txt (fresh only, read once per battle), {} without a file."""
    s = state(tac)
    if s["pb"] is None:
        s["pb"] = {}
        d = getattr(getattr(tac, "gabil", None), "dir", None)
        if not d:
            try:
                import twai_paths
                d = twai_paths.game_dir()
            except Exception:  # noqa: BLE001
                d = None
        try:
            p = os.path.join(d, "twai_prebattle.txt")
            if time.time() - os.path.getmtime(p) <= PB_MAX_AGE_S:
                with open(p, "r", encoding="utf-8", errors="replace") as f:
                    s["pb"] = dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l)
        except (OSError, TypeError, ValueError):
            pass
    return s["pb"]


def _pb_text(tac, side):
    """'prebattle defender.units=12' for the main army of a side, or 'prebattle: none'."""
    ai = (getattr(tac, "battle", None) or {}).get("ai")
    if ai not in ("attacker", "defender"):
        return "prebattle: role unknown"
    role = ai if side == "A" else ("defender" if ai == "attacker" else "attacker")
    n = _prebattle(tac).get(role + ".units")
    return "prebattle %s.units=%s" % (role, n) if n not in (None, "") else "prebattle: none"


def _klass(key):
    if key[:1] == "E":
        return "merge" if key == "E1" else "helper candidate"
    if key == "A1" or MULTI1_WING != "auto":
        return "merge"
    return "wing candidate"


def update(tac, st):
    if not MULTI1A_ON:
        return
    try:
        _update(tac, st)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _err(tac, e):
    try:
        tac.log("MULTI1 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _update(tac, st):
    s = state(tac)
    now = st.get("tick") or 0
    s["tick"] = now
    us = _alive(st)
    cnt = _counts(us)
    ids = {u["id"] for u in us}
    if st.get("phase") == "deploy" or not s["init"]:
        s["seen"] |= ids
        s["keys"] |= set(cnt)
        s["prev"] = cnt
        s["us"] = us
        if st.get("phase") != "deploy":
            s["init"] = True
            s["start"] = dict(cnt)
            _start_line(tac, s, us, now)
        return
    new = [u for u in us if u["id"] not in s["seen"]]
    for u in new:
        k = _key(u["id"])
        p = s["pend"].get(k)
        if p is None:
            p = s["pend"][k] = {"t": now, "before": s["prev"].get(k, 0), "known": k in s["keys"], "ids": []}
        p["ids"].append(u["id"])
        p["last"] = now
    s["seen"] |= ids
    for k, p in sorted(s["pend"].items()):
        if now - p["last"] >= MULTI1A_QUIET_S:
            _flush(tac, s, k, us, cnt)
    s["keys"] |= set(cnt)
    s["prev"] = cnt
    s["us"] = us


def _main_text(tac, s, side):
    main = side + "1"
    return "main army %s has %d (%s)" % (main, s["prev"].get(main, 0), _pb_text(tac, side))


def _flush(tac, s, k, us, cnt):
    p = s["pend"].pop(k)
    side = k[:1]
    arr = [u for u in us if u["id"] in set(p["ids"])]
    if not arr:   # all gone again before the event ended: still one line, no position
        arr_txt, gen = "position unknown (already gone)", "no general"
    else:
        arr_txt, gen = _where(arr), _general(tac, arr)
    kl = _klass(k)
    after = cnt.get(k, 0)
    if not p["known"]:
        line = "MULTI1: army %s appeared at t=%s s: %d units %s, %s, %s; class %s" % (
            k, p["t"], len(p["ids"]), arr_txt, gen, _main_text(tac, s, side), kl)
    else:
        line = "MULTI1: army %s grew from %d to %d at t=%s s (%d new units %s, %s), %s; class %s" % (
            k, p["before"], after, p["t"], len(p["ids"]), arr_txt, gen, _pb_text(tac, side) if k == side + "1"
            else _main_text(tac, s, side), kl)
    s["events"].append({"key": k, "t": p["t"], "n": len(p["ids"]), "before": p["before"], "after": after,
                        "new": not p["known"], "class": kl})
    tac.log(line)


def _start_line(tac, s, us, now):
    parts = []
    for k in sorted(s["start"], key=lambda k: (k[:1] != "A", k)):
        mine = [u for u in us if _key(u["id"]) == k]
        txt = "%s %d (%s" % (k, len(mine), _general(tac, mine))
        if k in ("A1", "E1"):
            pb = _pb_text(tac, k[:1])
            txt += ", " + pb
            try:
                n = int(float(pb.split("=", 1)[1]))
                if len(mine) > n:
                    txt += ", %d above it: folded in?" % (len(mine) - n)
            except (IndexError, ValueError):
                pass
        else:
            txt += ", class " + _klass(k)
        parts.append(txt + ")")
    tac.log("MULTI1: start t=%s s: %s" % (now, "; ".join(parts) or "no units"))


def summary(tac):
    """Commander.close (end of the battle): pending arrivals are logged, then one summary line."""
    if not MULTI1A_ON:
        return
    try:
        s = tac.__dict__.get("_multi1a")
        if not s or not s["init"]:
            return
        for k in sorted(s["pend"]):
            _flush(tac, s, k, s.get("us") or [], s["prev"])
        ev = s["events"]
        armies = ", ".join("%s %d->%d" % (k, s["start"].get(k, 0), s["prev"].get(k, 0))
                           for k in sorted(s["keys"], key=lambda k: (k[:1] != "A", k)))
        evt = "; ".join("%s %s +%d at %s s (%s)" % (e["key"], "appeared" if e["new"] else "grew", e["n"], e["t"],
                                                     e["class"]) for e in ev) or "no arrivals"
        tac.log("MULTI1 summary t=%s s: armies %s; %d arrival events: %s" % (s.get("tick"), armies, len(ev), evt))
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
