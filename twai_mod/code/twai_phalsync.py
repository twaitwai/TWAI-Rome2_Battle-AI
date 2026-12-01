"""PHS1: the start hold keeps the phalanx ability lines (session 20261122_194728).

Cause: Commander.tick drops every ability line while the army holds for the start plan, but twai_phalanx._send had
already set its belief to "on". The bridge never switched the hoplites on, and every later toggle was inverted.
Rule: during the hold, lines with a phalanx key go out (belief = what the bridge got). A phalanx line that still has
to be dropped (hands-off unit) rolls the belief back. Other ability lines stay dropped. Switch PHS1_ON = False gives
the old drop of everything."""
import twai_phalanx as PH
import twai_startplan as SP

PHS1_ON = True


def _split(line):
    f = line[2:].split(",") if line.startswith("o=") else []
    return (f[0].strip(), f[1].strip(), f[2].strip()) if len(f) >= 3 else None


def _rollback(tac, uid, key):
    """Belief goes back to what it was before the line (like twai_phalanx.refused, but no ban)."""
    S = PH.state(tac)
    s = S.sent.get(uid)
    if s is not None and s[1] == key:
        S.belief[uid] = s[2] if s[2] is not None else "unknown"
        S.sure[uid] = False
        if s[3]:
            S.why[uid] = s[3]
        S.sent.pop(uid, None)
        PH._mirror(tac, S, uid, key)


def hold_abil(tac, abil):
    """Ability lines that may go out during the start hold. Never raises: on error everything is dropped (old way)."""
    if not PHS1_ON or not abil:
        return []
    try:
        if not SP.is_field(tac):
            return []
        S = PH.state(tac)
        ho = getattr(tac, "hands_off", None) or ()
        done = S.__dict__.setdefault("phs1_logged", set())
        keep = []
        for line in abil:
            p = _split(line)
            if p is None or p[1] != "ability" or p[2] not in S.keys:
                continue   # not a phalanx line: stays dropped
            if p[0] in ho:
                _rollback(tac, p[0], p[2])
                continue
            keep.append(line)
            if p[0] not in done:
                done.add(p[0])
                tac.log("PHS1: kept phalanx line for %s in the start hold" % p[0])
        return keep
    except Exception as e:  # noqa
        try:
            tac.log("PHS1 error: %s" % e)
            for line in abil:
                p = _split(line)
                if p and p[1] == "ability":
                    _rollback(tac, p[0], p[2])
        except Exception:  # noqa
            pass
        return []
