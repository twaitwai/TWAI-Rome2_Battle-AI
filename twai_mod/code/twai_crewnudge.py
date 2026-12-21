"""twai_crewnudge.py - CN1 (owner game tests 20261221_154232, _162317, _171647): a take-over unit that stands at its tower
gets a short push order, so the take-over is seen at once.

Finding: in all three tests every new crew (A1.2, A1.3, A1.4) walked to its tower, stood 13-23 m from it and stayed wide
(35 m) until the 90 s take-over timeout of Z13x. One to two seconds after its next order (a move) it was narrow (7 m) and
pushed the tower: the game had attached it long before, the unit only takes the narrow push formation once it moves.
Z13x (twai_siege.update_vehicles) sees a crew only when it is narrow, so every take-over took 90 s and TS1 let the other
towers go alone. CN1: once the take-over unit stood still within CN1_NEAR_M of its vehicle for CN1_WAIT_S, it gets a move
order CN1_PUSH_M towards its wall piece (the old crew's job, else the nearest docking piece) for CN1_PUSH_S; then the
occupy order again. At most CN1_TRIES pushes per take-over.

Hook: twai_siege.SiegeAttack.step, the Z13x occupy loop over rest (step() before the occupy group). Switch CN1_ON. State
in the reocc record (keys cn1_*). Log "CN1:". Never raises.
"""
import math

CN1_ON = True
CN1_NEAR_M = 30.0     # the new crew stood 13-23 m from its tower (tests 162317, 171647)
CN1_WAIT_S = 6        # guessed: standing still this long at the vehicle = it is attached
CN1_PUSH_M = 12.0     # guessed: a short push towards the wall
CN1_PUSH_S = 3        # the push order this long, then occupy again
CN1_TRIES = 5
LBL = "CN1: "


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _target(sa, i, vp):
    j = (getattr(sa, "veh_job", None) or {}).get(i)
    if j and j.get("pos"):
        return tuple(j["pos"])
    docks = ((getattr(sa, "sector", None) or {}).get("docks") or [])
    pts = [tuple(p["pos"]) for p, _f in docks if p.get("pos")]
    return min(pts, key=lambda q: _d(q, vp)) if pts else None


def step(sa, st, u, r, add):
    """True when u gets the push order this tick (the caller skips its occupy group). Never raises."""
    if not CN1_ON:
        return False
    try:
        now, i = st["tick"], r["i"]
        v = (st.get("vehicles") or {}).get(i)
        if v is not None:
            r["cn1_vp"] = (v["x"], v["z"])
        vp = r.get("cn1_vp")
        if vp is None:
            return False
        t0 = r.get("cn1_push")
        if t0 is not None and now - t0 < CN1_PUSH_S:
            p = r["cn1_to"]
        else:
            r.pop("cn1_push", None)
            here = (u["x"], u["z"])
            if u.get("moving") or _d(here, vp) > CN1_NEAR_M:
                r.pop("cn1_near", None)
                return False
            near = r.setdefault("cn1_near", now)
            if now - near < CN1_WAIT_S or r.get("cn1_n", 0) >= CN1_TRIES:
                return False
            tg = _target(sa, i, vp)
            if tg is None:
                return False
            ln = _d(tg, vp) or 1.0
            p = (round(vp[0] + (tg[0] - vp[0]) / ln * CN1_PUSH_M, 1), round(vp[1] + (tg[1] - vp[1]) / ln * CN1_PUSH_M, 1))
            r.update(cn1_push=now, cn1_to=p, cn1_n=r.get("cn1_n", 0) + 1, cn1_near=now + CN1_PUSH_S)
            sa.tac.log(LBL + "%s stands %d s at vehicle %d: a short push (%d m towards the wall) shows whether it holds it "
                       "(try %d)" % (u["id"], now - near, i, int(CN1_PUSH_M), r["cn1_n"]))
        add({"name": "Crew %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(p), "shape": "free",
             "positions": [{"unit": u["id"], "x": p[0], "z": p[1]}], "run": False, "free_form": True},
            "pushes vehicle %d a little (CN1: is it attached?)" % i)
        return True
    except Exception as ex:  # noqa
        try:
            sa.tac.log(LBL + "error %r" % (ex,))
        except Exception:  # noqa
            pass
        return False
