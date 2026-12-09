"""twai_advtell.py - ADV3: Claude learns what the engine refused, and engine-held units are not offered as free.

Why: game test 20261201_000321. LH1b refused six Claude directives for A1.7 ("line closed, free enemy E1.11") in plans
4 and 5, but the refusal only went to the general log: Claude never heard it and repeated it. The asks "idle" and
"Outnumbered ... free nearby" offered A1.7 while LH1 held it in the closed line. Owner rule 01.12.: Claude advises,
TWAI does what it can.
(a) Refusals: note(tac, uid, kind, target, text) records one engine refusal per (unit, kind, target); the newest text
    wins. Sources: LH1b (twai_lhdirect._refuse), CH1 on a running Claude group (twai_cavhold), GW3 on Claude's
    attack for the general (twai_genclaude.attack), and the set_plan notes "Directive refused" / "Directive rejected"
    (twai_retreat, GW3 withdraw, cannot catch, siege checks) via after_plan. PT1 intake refusals are not taken: they
    reach the briefing already as PT1 "WARNING:" lines.
    brief_lines: one line per refusal, "ENGINE REFUSED: <text>. Do not repeat it; the engine handles it.", at most
    ADV3_MAX_LINES (the rest waits for the next briefing). A shown refusal stays pending until Claude's valid answer
    to that briefing arrives (after_plan): a failed call shows it again. Once answered, a key is not told again in
    this battle, unless the answer names the unit in a directive or task (re-armed: Claude repeated it).
(b) held(tac, uid, now): True while LH1's line is closed and the unit is a member (LH1 memory of the last
    ADV3_HELD_S steps, twai_gamespeed.window). Such a unit is left out of the "idle" ask and the "free nearby" list
    of the outnumbered ask. Its unit line keeps an "IDLE for" part (a stuck LH1 attack, spieltest3 check 9) and gets
    HELD_TEXT next to it; a held unit that is not idle gets no extra text.
(c) CLT1 frame kind (twai_framer, switch twai_framer.FRAME_MODE, independent of ADV3_ON): frame_note(tac, text)
    keeps ONE army frame line in tac._clt["tell"] (newest text wins; None drops a line no briefing showed yet).
    brief_lines puts "ENGINE CHANGES SINCE YOUR PLAN: <text>." first, inside the same ADV3_MAX_LINES budget (the
    refusals get the rest). Shown, it stays pending until Claude's valid answer (after_plan), as the refusals do.
Hooks: twai_tactics (observe_idle, handle_idle, unit_line, briefing), twai_general2.Commander.collect (after_plan),
twai_lhdirect, twai_cavhold, twai_genclaude (note), twai_framer.detect (frame_note). State tac._adv3 (CLT1: content of
tac._clt, owned by twai_framer). Switch ADV3_ON (off: the old texts). Never raises.
"""
import sys

import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

ADV3_ON = True          # owner rule 01.12.: Claude hears what the engine refused; held units are not offered as free
ADV3_MAX_LINES = 6      # refusal lines per briefing
ADV3_HELD_S = 2         # LH1 memory of the last this many steps still counts (SPD1 window; idle checks run first)
WARN_HEADS = ("Directive refused", "Directive rejected")
TAIL = ". Do not repeat it; the engine handles it."
HELD_TEXT = "held in the closed line (LH1), not free for directives"
FRAME_HEAD = "ENGINE CHANGES SINCE YOUR PLAN: "   # CLT1: the army frame line (twai_framer)


def _now(tac):
    return getattr(tac, "tick", None) or 0


def _mem(tac):
    now = _now(tac)
    m = tac.__dict__.get("_adv3")
    if m is None or now < m["tick"]:   # a new battle
        m = tac.__dict__["_adv3"] = {"tick": now, "pending": {}, "sent": set(), "shown": set()}
    m["tick"] = now
    return m


def _err(tac, e):
    try:
        tac.log("ADV3 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa
        pass


def note(tac, uid, kind, target, text):
    """An engine refusal of Claude's directive or task for uid. Never raises."""
    if not ADV3_ON:
        return
    try:
        m, key = _mem(tac), (uid, kind, target)
        if key not in m["sent"]:
            m["pending"][key] = text
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def frame_note(tac, text):
    """CLT1 (twai_framer.detect): the army frame line, newest text wins; None drops a line no briefing showed yet."""
    try:
        c = tac.__dict__.get("_clt")
        if c is None:
            return
        t = c.get("tell")
        if text:
            c["tell"] = {"text": str(text), "shown": bool(t and t.get("shown"))}
        elif t and not t.get("shown"):
            c["tell"] = None
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _frame_lines(tac):
    """CLT1: the pending frame line (marked shown: it stays until Claude's valid answer)."""
    try:
        c = tac.__dict__.get("_clt")
        t = c.get("tell") if c else None
        if not t:
            return []
        t["shown"] = True
        return [FRAME_HEAD + t["text"].rstrip(".") + "."]
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return []


def after_plan(tac, plan, warn):
    """Commander hook after Tactician.set_plan: re-arm the units the plan names, take the directive refusals."""
    try:   # CLT1: a shown frame line is answered (twai_framer.baseline then takes Claude's new frame)
        c = tac.__dict__.get("_clt")
        if c and c.get("tell") and c["tell"].get("shown"):
            c["tell"] = None
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
    if not ADV3_ON:
        return
    try:
        m = _mem(tac)
        for k in m["shown"]:   # the briefing that showed them got a valid answer: told
            m["pending"].pop(k, None)
            if k[0] != "warn":
                m["sent"].add(k)
        m["shown"] = set()
        named = {d.get("unit") for k in ("directives", "tasks") for d in (plan or {}).get(k) or () if isinstance(d, dict)}
        m["sent"] = {k for k in m["sent"] if k[0] not in named}
        for w in warn or ():
            w = str(w)
            if w.startswith(WARN_HEADS):
                body = w.split(":", 1)[1].strip() if ":" in w else w
                m["pending"][("warn", w, None)] = body
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def brief_lines(tac, st):
    """Briefing lines: the CLT1 frame line first, then "ENGINE REFUSED: ..." of the refusals not told yet (cleared by
    the answer, after_plan), together at most ADV3_MAX_LINES."""
    out = _frame_lines(tac)
    if not ADV3_ON:
        return out
    try:
        m = _mem(tac)
        keys = sorted(m["pending"], key=lambda k: tuple(str(x) for x in k))[:max(0, ADV3_MAX_LINES - len(out))]
        m["shown"] = set(keys)
        return out + ["ENGINE REFUSED: " + m["pending"][k].rstrip(".") + TAIL for k in keys]
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return out


def held(tac, uid, now=None):
    """True while LH1 holds uid in its closed line (switch off: False). Never raises."""
    if not ADV3_ON:
        return False
    try:
        LH = sys.modules.get("twai_lineintact")
        if LH is None or not LH.LH1_ON:
            return False
        m = tac.__dict__.get("_lh1")
        now = _now(tac) if now is None else now
        return bool(m and m.get("closed") and uid in (m.get("members") or ()) and m.get("tick") is not None
                    and 0 <= now - m["tick"] <= SPD.window(tac, ADV3_HELD_S, now))
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False


def held_text(tac, uid):
    """The unit line part for a held unit, else None."""
    return HELD_TEXT if held(tac, uid) else None
