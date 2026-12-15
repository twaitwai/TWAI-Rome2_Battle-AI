"""twai_hopeless_cav.py - package R2 (owner 11.11. 10:12): in a hopeless battle missile cavalry does not rout at once.
It turns skirmish mode on, keeps shooting at enemies in range (attack in fire mode with keep_range_m, so it backs off),
and rides towards the map edge when nothing is in range. It routs (the tactician's withdraw group = o=ID,rout, R1) when:
it is in melee, its ammunition is gone, it is near the map edge, it is stuck, or after HC_MAX_S.
Hook: twai_tactics.Tactician.hopeless_groups, switch HOPELESS_CAV_ON. No import of twai_tactics (no cycle)."""
import math

HC_EDGE_ABS_M = 950.0     # near the map edge: |x| or |z| this large (routers left the field near 1020 in 20261111_023630)
HC_KEEP_K = 0.8           # keep this share of the own range to the target
HC_RANGE_K = 0.95         # shoot at enemies within this share of the own range
HC_LEG_M = 120.0          # a ride towards the edge goes this far per order
HC_STUCK_S = 15           # moved less than HC_STUCK_M in this long while riding (not shooting): rout
HC_STUCK_M = 10.0
HC_MAX_S = 180            # at the latest this long after the battle turned hopeless: rout


from twai_unitq import dist_pt as _d


from twai_unitq import xz_pos as _p
from twai_unitq import db_range   # owner 12.12.: the database range counts first


class HopelessCav:
    def __init__(self):
        self.mem = {}        # uid -> {"t0", "chk", "p", "mode"}
        self.skirm = set()   # skirmish line sent

    def group(self, tac, st, u, foes, contacts):
        """Group for a missile cavalry unit in the hopeless mode, or None = rout now (the caller withdraws it)."""
        uid, now = u["id"], st["tick"]
        r = self.mem.setdefault(uid, {"t0": now, "chk": now, "p": _p(u), "mode": None})
        rng = float(db_range(tac.db, u) or u.get("range") or 0.0)
        ammo = u.get("ammo")
        why = None
        if contacts:
            why = "in melee"
        elif ammo is not None and ammo <= 0:
            why = "no ammunition"
        elif rng <= 0:
            why = "no missile range"
        elif max(abs(u["x"]), abs(u["z"])) >= HC_EDGE_ABS_M:
            why = "at the map edge"
        elif now - r["t0"] >= HC_MAX_S:
            why = "after %d s" % HC_MAX_S
        if why is None and now - r["chk"] >= HC_STUCK_S:
            if r["mode"] == "ride" and _d(_p(u), r["p"]) < HC_STUCK_M:
                why = "stuck (%.0f m in %d s)" % (_d(_p(u), r["p"]), now - r["chk"])
            r.update(chk=now, p=_p(u))
        if why is not None:
            tac.log("Hopeless: missile cavalry %s routs (%s)" % (uid, why))
            self.mem.pop(uid, None)
            return None
        if tac.cap("skirmish") and uid not in self.skirm:
            self.skirm.add(uid)
            tac.extra_lines.append("o=%s,skirmish,1" % uid)
            tac.log("Hopeless: missile cavalry %s skirmishes and shoots on its way to the map edge (owner rule)" % uid)
        live = [e for e in foes if not e.get("routing") and e.get("kind") != "ship" and e.get("visible") is not False]
        near = [e for e in live if _d(_p(e), _p(u)) <= rng * HC_RANGE_K]
        if near:
            e = min(near, key=lambda f: _d(_p(f), _p(u)))
            if r["mode"] != "shoot":
                r.update(mode="shoot", chk=now, p=_p(u))
            tac.notes[uid] = "battle hopeless: shoots at %s while it falls back to the map edge" % e["id"]
            return {"name": "Hopeless cav %s" % uid, "units": [uid], "task": "attack", "target": e["id"], "run": True,
                    "keep_range_m": round(rng * HC_KEEP_K), "on_target_lost": "nearest"}
        d = tac.exit_dir(u, foes)
        to = (u["x"] + HC_LEG_M * d[0], u["z"] + HC_LEG_M * d[1])
        to = __import__("twai_exitpoint").path_st(tac, st, u, to, "R2")   # ARB7c: the shared way to the edge
        if r["mode"] != "ride":
            r.update(mode="ride", chk=now, p=_p(u))
        tac.notes[uid] = "battle hopeless: rides to the map edge, then flees"
        return {"name": "Hopeless cav %s" % uid, "units": [uid], "task": "move", "to": [to[0], to[1]], "shape": "free",
                "positions": [{"unit": uid, "x": to[0], "z": to[1]}], "run": True}
