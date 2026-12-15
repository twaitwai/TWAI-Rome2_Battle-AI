"""LND1 fix 13.12. (owner test only): the beach slot probe.

Owner 13.12.: in the battle of session 20261212_203343 (the player attacks the port village greek_minor_port_a from the
water) his ships landed by themselves after one order on a beach hologram; the slot points were logged by the ship watch
(SHIP_landing.md section 8). Same battle again: right at the battle start every own (AI) ship gets one plain move order
exactly onto one of those slot points, and no other TWAI line for it, so we see whether a script move onto a real slot
starts the engine landing.

On only while twai_slotprobe_on.txt is in the game or the exchange folder. Log prefix "SLOT probe:". Never raises.
"""
import math
import os

SLOT_PROBE_FILE = "twai_slotprobe_on.txt"
# the slot points of the player's landings in 20261212_203343 (ordered position of his ships before the flip)
SLOTS = [(38.8, 908.1), (39.2, 814.4), (50.6, 752.6), (50.4, 703.4)]
SLOT_PROBE_S = 240          # chosen: the probe keeps the ships this long after its first order
SLOT_RESEND_S = 20          # chosen: a ship that moved less than SLOT_STILL_M in this long gets the order once more
SLOT_STILL_M = 10.0
SLOT_RESEND_N = 2
SLOT_LOG_S = 10             # one position line per ship this often
SLOT_FAR_M = 2500.0         # a slot farther than this from every own ship = another map: the probe stays off


def _on(cmd):
    dirs = [getattr(cmd, "dir", None), os.path.join(os.environ.get("APPDATA", ""), "The Creative Assembly", "Rome2", "twai")]
    return any(d and os.path.isfile(os.path.join(d, SLOT_PROBE_FILE)) for d in dirs)


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _line(uid, p):
    return "o=%s,move,%.1f,%.1f,run" % (uid, p[0], p[1])


def apply(cmd, st, out):
    """Last step of Commander.tick: while the probe runs, every probe ship has exactly its slot move line (sent at the
    start and at most SLOT_RESEND_N more times), every other line for it is dropped. Returns out."""
    try:
        tac = cmd.tac
        s = tac.__dict__.get("_slotp")
        if s is None:
            if st.get("phase") == "deploy" or st["tick"] % 5:
                return out
            if not _on(cmd):
                return out
            ships = [u for u in st["units"] if u.get("side") == "A" and u.get("kind") == "ship" and u.get("men", 1) > 0]
            if not ships:
                return out
            if min(_d((u["x"], u["z"]), p) for u in ships for p in SLOTS) > SLOT_FAR_M:
                tac._slotp = {"off": True}
                tac.log("SLOT probe: off, the slots are not on this map (closest own ship over %.0f m away)" % SLOT_FAR_M)
                return out
            free, job = list(SLOTS), {}
            for u in sorted(ships, key=lambda u: u["id"]):
                if not free:
                    break
                p = min(free, key=lambda q: _d((u["x"], u["z"]), q))
                free.remove(p)
                job[u["id"]] = {"slot": p, "t0": st["tick"], "sent": st["tick"], "n": 0, "at": (u["x"], u["z"]),
                                "log": st["tick"], "done": False}
                tac.log("SLOT probe: %s at (%.0f, %.0f) gets one move onto the player's slot (%.1f, %.1f), %.0f m"
                        % (u["id"], u["x"], u["z"], p[0], p[1], _d((u["x"], u["z"]), p)))
            s = tac._slotp = {"off": False, "job": job, "first": True}
        if s.get("off"):
            return out
        by = {u["id"]: u for u in st["units"]}
        keep = []
        add = []
        for uid, j in s["job"].items():
            if j["done"]:
                continue
            u = by.get(uid)
            age = st["tick"] - j["t0"]
            if u is None or u.get("men", 1) <= 0:
                j["done"] = True
                tac.log("SLOT probe: %s is gone (t+%d s)" % (uid, age))
                continue
            here = (u["x"], u["z"])
            if u.get("kind") != "ship":
                j["done"] = True
                tac.log("SLOT probe: %s LANDED at (%.0f, %.0f) t+%d s, %.0f m from the slot (%.1f, %.1f)"
                        % (uid, here[0], here[1], age, _d(here, j["slot"]), j["slot"][0], j["slot"][1]))
                continue
            if age > SLOT_PROBE_S:
                j["done"] = True
                tac.log("SLOT probe: %s did not land in %d s: at (%.0f, %.0f), %.0f m from the slot; back to TWAI"
                        % (uid, SLOT_PROBE_S, here[0], here[1], _d(here, j["slot"])))
                continue
            keep.append(uid)
            if s["first"]:
                add.append(_line(uid, j["slot"]))
            elif (st["tick"] - j["sent"] >= SLOT_RESEND_S and _d(here, j["at"]) < SLOT_STILL_M
                  and j["n"] < SLOT_RESEND_N):
                j["n"] += 1
                add.append(_line(uid, j["slot"]))
                tac.log("SLOT probe: %s stands still %.0f m from the slot: the same move once more (%d)"
                        % (uid, _d(here, j["slot"]), j["n"]))
            if st["tick"] - j["sent"] >= SLOT_RESEND_S:
                j["sent"], j["at"] = st["tick"], here
            if st["tick"] - j["log"] >= SLOT_LOG_S:
                j["log"] = st["tick"]
                tac.log("SLOT probe: %s t+%d s at (%.0f, %.0f), %.0f m from the slot, moving %s"
                        % (uid, age, here[0], here[1], _d(here, j["slot"]), u.get("moving")))
        s["first"] = False
        if keep:
            out = [l for l in out if l[2:].split(",", 1)[0] not in keep] + add
        return out
    except Exception as e:  # noqa: BLE001
        try:
            cmd.tac.log("SLOT probe error: %r" % (e,))
        except Exception:  # noqa: BLE001
            pass
        return out
