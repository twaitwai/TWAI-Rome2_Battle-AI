"""twai_briefseen.py - VIS1b: Claude's briefing lists the enemies TWAI knows but cannot see now (owner 26.11.).

Two blocks after VISIBLE ENEMIES, built from the VIS1 view (twai_enemyview.known):
- HIDDEN SHOOTERS: hidden enemies that shoot at us now, at the real position they shoot from (VIS1 rule b).
- LAST SEEN ENEMIES: ghosts at their last seen spot with the men of that moment and the age of the sighting.
Hidden enemies never seen are not listed (owner rule: TWAI never uses positions of enemies it has not seen); the
"Enemies out of sight: N" count line of the briefing stays as it is.

Each line is tac.unit_line of the VIS1 copy, built under a stand-in id ("~" + id) so that unit_line finds no
history for it: the tactician records the real position and men of hidden units every tick (poshist, hist), and
motion ("moving ... brg"), losses ("-N men/10 s"), fatigue and the H1 note would describe what the hidden unit
does now. The stand-in id is replaced by the real id afterwards. A unit's own "hidden" part is not repeated.
Never raises: any error gives no block.
"""
import twai_enemyview as VI

VIS1B_ON = True   # VIS1b: hidden shooters and last seen enemies in Claude's briefing

HEAD_SHOOT = "HIDDEN SHOOTERS (not visible, shooting at us now; position is where they shoot from):"
HEAD_GHOST = "LAST SEEN ENEMIES (out of sight now; position and men as last seen, they may have moved):"


def _line(tac, u):
    """unit_line of u without the history of its id (see the module docstring)."""
    uid = u["id"]
    stand = "~" + uid
    line = tac.unit_line(dict(u, id=stand))
    if line.startswith(stand):
        line = uid + line[len(stand):]
    return line.replace(stand, uid)


def lines(tac, st):
    """The VIS1b lines for the briefing (a leading empty line per block), [] when off or nothing to list."""
    if not (VIS1B_ON and VI.VIS1_ON) or st is None:
        return []
    try:
        now = VI._now(st)
        shoot, ghost = [], []
        for e in VI.known(tac, st):
            if e.get("kind") == "ship" or e.get("visible") is not False:
                continue
            if e.get("ghost"):
                ghost.append(e)
            elif e.get("shooting"):
                shoot.append(e)
        out = []
        if shoot:
            out += ["", HEAD_SHOOT]
            for u in sorted(shoot, key=lambda u: u["id"]):
                ln = _line(tac, u)
                out.append(ln if u.get("hidden") else ln + " | hidden")
        if ghost:
            out += ["", HEAD_GHOST]
            for g in sorted(ghost, key=lambda u: u["id"]):
                age = max(0, now - int(g.get("seen_tick", now) or 0))
                out.append(_line(tac, g) + " | last seen %d s ago" % age)
        return out
    except Exception:  # noqa: never break the briefing
        return []
