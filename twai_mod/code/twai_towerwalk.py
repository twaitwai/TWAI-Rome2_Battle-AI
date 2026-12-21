"""twai_towerwalk.py - TW1 (owner 21.12., game test 20261221_152207): melee foot walks behind the towers and ladders, so
it climbs as soon as one docks.

Cause: the followers of a tower (Z13v, twai_siege.update_follow) are picked only once it docked; the army waited at the
staging line the whole time and ran 300 m after it. Owner: "die Armee soll etwas früher loslaufen um gleich mit
hochrennen zu können ... vor allem Nahkämpfer sollen früher los, Reiter können ja warten wie bisher bis das Tor offen ist".

TW1, siege attack, phase assault or breach, no gate open: for every live tower or ladder on its way to a wall piece (a
wall piece job of its crew, also one with the game AI, LG1), up to TW1_UNITS waiting melee foot units (no missiles, no
riders) walk TW1_BEHIND_M behind it, side by side TW1_SIDE_M apart. When it docks, update_follow (it runs before TW1 in
the same tick) takes the nearest free units, these, as its followers: the existing climb rules lead them up. As
GQ1c forward for the gates (twai_gatequeue.forward), the same idea for the walls.
Switch TW1_ON. State sa._tw1 (unit -> vehicle). Log "TW1:". Hook in twai_siege.step after the followers. Never raises.
"""
import math

TW1_ON = True
TW1_UNITS = 3          # as twai_siege.ATT_FOLLOW_UNITS: the followers of one docked tower
TW1_BEHIND_M = 50.0    # owner 21.12.: 50 m behind the engine
TW1_SIDE_M = 14.0      # guessed: side by side, about one unit width apart
LBL = "TW1: "


def _carriers(sa, rest):
    """XB1 21.12.: crews, carriers and narrow units (they carry equipment) never walk behind a tower."""
    try:
        import twai_siege as S
        eq = S.EQUIP_WIDTH_M
    except Exception:  # noqa
        eq = 10.0
    out = set((getattr(sa, "veh_crew", None) or {}).values()) | set(getattr(sa, "jobs", None) or {})
    return out | {u["id"] for u in rest if (u.get("width") or 99) < eq}


def _targets(sa, st):
    """{vehicle i: (x, z, wall piece point)} of live towers and ladders with a wall piece job not docked yet."""
    veh = st.get("vehicles") or {}
    out = {}
    for i, crew in (getattr(sa, "veh_crew", None) or {}).items():
        v = veh.get(i)
        j = (getattr(sa, "jobs", None) or {}).get(crew) or (getattr(sa, "veh_job", None) or {}).get(i)
        if v is None or not j or j.get("what") != "wall piece" or j.get("docked") or j.get("gallery"):
            continue
        if sa.veh_kind.get(i) in ("ram", "gallery") or j.get("k") in (getattr(sa, "docked", None) or {}):
            continue
        out[i] = (v["x"], v["z"], tuple(j["pos"]))
    return out


def step(sa, st, rest, add):
    """Move groups for the walkers among rest (waiting foot). Never raises."""
    if not TW1_ON or getattr(sa, "phase", None) not in ("assault", "breach") or getattr(sa, "open_gates", None):
        return
    try:
        import twai_misscrew as MC
        tac = sa.tac
        m = sa.__dict__.setdefault("_tw1", {})
        tg = _targets(sa, st)
        by = {u["id"]: u for u in rest}
        for uid in list(m):
            if m[uid] not in tg or uid not in by:
                m.pop(uid)
        busy = set(getattr(sa, "follow", {}) or {}) | set(getattr(sa, "no_follow", ()) or ()) | set(
            getattr(sa, "reocc", {}) or {}) | set(getattr(tac, "hands_off", ()) or ())
        busy |= _carriers(sa, rest)   # XB1 21.12.: A1.3/A1.4 held towers 2/3 and walked behind tower 1 with them
        for uid in [x for x in m if x in busy]:
            m.pop(uid)
        burn = (getattr(sa, "burn", None) or {}).get("units") or ()
        free = [u for u in rest if u["id"] not in m and u["id"] not in busy and u["id"] not in burn and MC.melee(tac, u)]
        for i, (x, z, w) in sorted(tg.items()):
            have = [uid for uid, k in m.items() if k == i]
            free.sort(key=lambda u: math.hypot(u["x"] - x, u["z"] - z))
            while len(have) < TW1_UNITS and free:
                u = free.pop(0)
                m[u["id"]] = i
                have.append(u["id"])
                tac.log(LBL + "%s walks behind the %s (vehicle %d) to wall piece %d, up as soon as it docks" % (
                    u["id"], sa.veh_kind.get(i) or "tower", i, (sa.jobs.get(sa.veh_crew.get(i)) or {}).get("k", -1)))
        for i, (x, z, w) in tg.items():
            have = sorted(uid for uid, k in m.items() if k == i)
            dx, dz = x - w[0], z - w[1]
            ln = math.hypot(dx, dz) or 1.0
            bx, bz = x + dx / ln * TW1_BEHIND_M, z + dz / ln * TW1_BEHIND_M
            for n, uid in enumerate(have):
                off = (n - (len(have) - 1) / 2.0) * TW1_SIDE_M
                p = (round(bx - dz / ln * off, 1), round(bz + dx / ln * off, 1))
                add({"name": "Tower walk %s" % uid, "units": [uid], "task": "move", "to": list(p), "shape": "free",
                     "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "run": False, "free_form": True},
                    "walks behind vehicle %d to climb when it docks (TW1)" % i)
    except Exception as ex:  # noqa
        try:
            sa.tac.log(LBL + "error %r, no walkers" % (ex,))
        except Exception:  # noqa
            pass
