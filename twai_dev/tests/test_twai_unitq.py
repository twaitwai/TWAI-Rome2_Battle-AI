"""test_twai_unitq.py - SYSMAP P2: twai_unitq.py holds the helpers that many modules had copied byte for byte. Each
check runs the old copy (kept below as text, taken from the tree before P2) and the twai_unitq function on the same
inputs (units with men 0, missing keys, None, failing tac objects) and compares result, exception and the changes
to the arguments. Then it checks that every replaced module still exposes its old local name as the twai_unitq
function. Start: python twai_dev\\tests\\test_twai_unitq.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\\code, the tests folder and twai_dev\\tools on sys.path)
import ast
import copy
import json
import math
import os
import sys
import tempfile
import types

import twai_unitq as UQ

# The old copies: name in twai_unitq -> (old local name, source text).
REF = {}
REF['is_cav'] = ('_is_cav', r'''def _is_cav(tac, u):
    try:
        return bool(tac.is_cav_unit(u))
    except Exception:  # noqa
        return u.get("kind") == "cav"
''')
REF['is_general'] = ('_is_general', r'''def _is_general(tac, u):
    try:
        return bool(tac.is_general(u))
    except Exception:  # noqa
        return bool(u.get("general"))
''')
REF['role'] = ('_role', r'''def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa
        return None
''')
REF['say_once'] = ('_say', r'''def _say(tac, s, key, text):
    if key not in s["said"]:
        s["said"].add(key)
        tac.log(text)
''')
REF['pikepin_field'] = ('_field', r'''def _field(tac):
    try:
        return _mod("twai_pikepin").field(tac)
    except Exception:  # noqa: BLE001
        return False
''')
REF['mod_get'] = ('_mod', r'''def _mod(name):
    return sys.modules.get(name) or __import__(name)
''')
REF['power'] = ('_pw', r'''def _pw(tac, u):
    try:
        return float(tac.power(u))
    except Exception:  # noqa
        return float(u.get("men") or 0)
''')
REF['log'] = ('_log', r'''def _log(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa
        pass
''')
REF['say_changed'] = ('_say', r'''def _say(tac, m, key, text):
    """One log line per change of key's text."""
    if m["said"].get(key) != text:
        m["said"][key] = text
        tac.log(text)
''')
REF['say_unit'] = ('_say', r'''def _say(tac, m, uid, key, text):
    if m["said"].get(uid) == key:
        return
    m["said"][uid] = key
    try:
        tac.log(text)
    except Exception:  # noqa
        pass
''')
REF['say_once_mem'] = ('_say', r'''def _say(tac, mem, key, text):
    if key not in mem["said"]:
        mem["said"].add(key)
        tac.log(text)
''')
REF['say_once_m'] = ('_say', r'''def _say(tac, m, key, text):
    if key not in m["said"]:
        m["said"].add(key)
        tac.log(text)
''')
REF['ammo_spent'] = ('_ammo_spent', r'''def _ammo_spent(u):
    """CH1b: ammunition known and spent (unknown ammunition keeps the cap)."""
    try:
        return u.get("ammo") is not None and float(u["ammo"]) <= 0
    except (TypeError, ValueError):
        return False
''')
REF['role_eff'] = ('_role', r'''def _role(tac, u):
    try:
        return tac.eff_role(u)
    except Exception:  # noqa
        try:
            return tac.db.role_of(u)
        except Exception:  # noqa
            return None
''')
REF['alive_get0'] = ('_alive', r'''def _alive(u):
    return u is not None and u.get("men", 0) > 0 and not u.get("routing")
''')
REF['alive'] = ('_alive', r'''def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")
''')
REF['mod_or_none'] = ('_mod', r'''def _mod(name):
    try:
        return sys.modules.get(name) or __import__(name)
    except ImportError:
        return None
''')
REF['alive_visible'] = ('_alive', r'''def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing") and u.get("visible") is not False
''')
REF['has_ammo'] = ('_ammo', r'''def _ammo(u):
    return not (u.get("ammo") is not None and u["ammo"] <= 0)
''')
REF['h1_level'] = ('_level', r'''def _level(tac, uid):
    f = getattr(getattr(tac, "h1", None), "level", None)
    try:
        return f(uid) if f else None
    except Exception:  # noqa
        return None
''')
REF['mod_const'] = ('_val', r'''def _val(mod, name, default):
    try:
        return float(getattr(_mod(mod), name))
    except Exception:  # noqa
        return default
''')
REF['held'] = ('_held', r'''def _held(tac, snap, uid):
    """On a CMD5 loan (live book), in the BF1 unit set or marked held on the board (CMD2b)."""
    return (uid in snap["held"] or uid in ((tac.__dict__.get("_cmd5") or {}).get("loans") or ())
            or uid in ((tac.__dict__.get("_bf1") or {}).get("units") or ()))
''')
# owner 12.12. (fix 2): the four range copies below follow the owner rule, database range first (not the old per-module copies)
REF['db_range'] = ('_db', r'''def _db(db, u):
    try:
        r = ((db.get(u["type"]) or {}).get("missile") or {}).get("range")
    except Exception:  # noqa
        return None
    return float(r) if isinstance(r, (int, float)) and not isinstance(r, bool) and r > 0 else None
''')
REF['missile_range'] = ('_rng', r'''def _rng(tac, u, rng=None):
    r = _db(tac.db, u)
    if r:
        return r
    if rng:
        return float(rng)
    return float(u.get("range") or 120)
''')
REF['alive_e'] = ('_alive', r'''def _alive(e):
    return (e.get("men") or 0) > 0 and not e.get("routing")
''')
REF['unit_data'] = ('_data', r'''def _data(tac, u):
    try:
        return tac.db.get(u["type"]) or {}
    except Exception:  # noqa
        return {}
''')
REF['pos_float'] = ('_num', r'''def _num(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None
''')
REF['plain_field'] = ('plain', r'''def plain(tac, st):
    """The field step of a plain field battle (twai_localplan.plain_field, the gate of TERR2b and LV1): no ambush,
    village, fort, settlement, siege, sea or river crossing battle and no unknown battle type."""
    try:
        return bool(_mod("twai_linekeep").gate(tac, st)) and bool(_mod("twai_localplan").plain_field(tac)[0])
    except Exception:  # noqa: BLE001
        return False
''')
REF['is_spear_lk'] = ('_spear', r'''def _spear(tac, u):
    try:
        return bool(_mod("twai_linekeep").spear_type(tac, u))
    except Exception:  # noqa: BLE001
        return False
''')
REF['is_rider_lk'] = ('_rider', r'''def _rider(tac, u):
    try:
        return bool(_mod("twai_linekeep").is_cav_u(tac, u))
    except Exception:  # noqa: BLE001
        return u.get("kind") == "cav"
''')
REF['power_nonneg'] = ('_pw', r'''def _pw(tac, u):
    try:
        return max(0.0, float(tac.power(u)))
    except Exception:  # noqa: BLE001
        return float(u.get("men") or 0)
''')
REF['half_widths'] = ('_half', r'''def _half(u, e):
    """Half the two unit widths in metres (0 for a missing or bad width)."""
    s = 0.0
    for v in (u.get("width"), e.get("width")):
        try:
            s += max(0.0, float(v or 0.0))
        except (TypeError, ValueError):
            pass
    return s / 2.0
''')
REF['facing_vec'] = ('_facing', r'''def _facing(bearing):
    if bearing is None:
        return None
    r = math.radians(bearing)
    return (math.sin(r), math.cos(r))
''')
REF['to_float'] = ('_num', r'''def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
''')
REF['now_tick'] = ('_now', r'''def _now(st):
    try:
        return int(st.get("tick") or 0)
    except (TypeError, ValueError):
        return 0
''')
REF['put_group'] = ('_put', r'''def _put(groups, uid, new):
    for g in list(groups):
        us = g.get("units") or []
        if uid in us:
            g["units"] = [x for x in us if x != uid]
            if g.get("positions"):
                g["positions"] = [p for p in g["positions"] if p.get("unit") != uid]
            if not g["units"]:
                groups.remove(g)
    groups.append(new)
''')
REF['alive_strict'] = ('alive', r'''def alive(u):
    return u["men"] > 0 and not u["routing"]
''')
REF['alt_ok'] = ('_alt_ok', r'''def _alt_ok(a, b):
    if a.get("alt") is None or b.get("alt") is None:
        return True
    return abs(a["alt"] - b["alt"]) <= 5.0
''')
REF['forward_axis'] = ('_fwd', r'''def _fwd(tac):
    try:
        f = tac.axes()[0]
        return f if f != (0.0, 0.0) else (0.0, 1.0)
    except Exception:  # noqa: BLE001
        return (0.0, 1.0)
''')
REF['terrain_map'] = ('_terrain', r'''def _terrain(tac):
    TM = sys.modules.get("twai_terrainmap")
    if TM is None or not getattr(TM, "TR1_ON", False):
        return None
    try:
        bt = TM.terrain(tac)
        return bt if bt is not None and bt.features() else None
    except Exception:  # noqa: BLE001
        return None
''')
REF['alive_plain'] = ('_alive', r'''def _alive(u):
    return (u.get("men") or 0) > 0 and not u.get("routing")
''')
REF['log_safe'] = ('_log', r'''def _log(tac, text):
    lg = getattr(tac, "log", None)
    if callable(lg):
        try:
            lg(text)
        except Exception:  # noqa
            pass
''')
REF['alive_tac'] = ('_alive', r'''def _alive(tac, u):
    try:
        return bool(tac.alive(u))
    except Exception:  # noqa: BLE001
        return (u.get("men") or 0) > 0
''')
REF['centre_of_points'] = ('_cent', r'''def _cent(ps):
    ps = list(ps)
    if not ps:
        return None
    return sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps)
''')
REF['rule_lines'] = ('rule_lines', r'''def rule_lines(path):
    """Only lines starting with '- ' go to Claude."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return [l.rstrip() for l in f if l.startswith("- ")]
    except OSError:
        return []
''')
REF['h1_level0'] = ('_level', r'''def _level(tac, uid):
    try:
        return getattr(getattr(tac, "h1", None), "level", lambda _: None)(uid) or 0
    except Exception:  # noqa
        return 0
''')
REF['ammo'] = ('_ammo', r'''def _ammo(u):
    try:
        return float(u.get("ammo"))
    except (TypeError, ValueError):
        return None
''')
REF['centre_of_units'] = ('_cent', r'''def _cent(us):
    us = list(us)
    if not us:
        return None
    return (sum(u["x"] for u in us) / len(us), sum(u["z"] for u in us) / len(us))
''')
REF['closed_line_members'] = ('members', r'''def members(tac, st):
    """Closed line members: the LH1 line (only set while it is closed) and the PKW1 phalanx block."""
    out = set(st.get("lh1_line") or ())
    try:
        out |= set(_m("twai_pikewall").block_ids(tac, st))
    except Exception:  # noqa
        pass
    return out
''')
REF['axes'] = ('axes', r'''def axes(tac):
    try:
        return tac.axes()
    except Exception:  # noqa
        return (0.0, 1.0), (1.0, 0.0)
''')
REF['role_pj2'] = ('_role', r'''def _role(u, st):
    db = (st or {}).get("pj2_db")   # the tactician's unit data (twai_pilanow.mark), None when unknown
    try:
        return db.role_of(u) if db is not None else None
    except Exception:  # noqa: BLE001
        return None
''')
REF['bearing_of_vec'] = ('_brg', r'''def _brg(v):
    try:
        return _mod("twai_exec").bearing_of(v[0], v[1])
    except Exception:  # noqa
        return 0.0
''')
REF['unit_range'] = ('_range', r'''def _range(tac, u):
    r = _db(tac.db, u) or u.get("range")
    return float(r or 120.0)
''')
REF['holder_rank'] = ('holder_rank', r'''def holder_rank(tac, u):
    """river.5 blocker order: 0 pikes, 1 hoplites (spear phalanx), 2 spears, 3 swords, None: no blocker."""
    if _is_general(tac, u) or _is_cav(tac, u):
        return None
    r = _role(tac, u)
    try:
        PK = sys.modules.get("twai_pikes") or __import__("twai_pikes")
        if PK.pike(tac.db, u["type"]):
            return 0
        if r == "pike_inf" or PK.label(tac.db, tac.db.get(u["type"]) or {}) == "spear phalanx":
            return 1
    except Exception:  # noqa
        if r == "pike_inf":
            return 1
    return {"spear_inf": 2, "melee_inf": 3}.get(r)
''')
REF['mean_point'] = ('_mean', r'''def _mean(pts):
    pts = list(pts)
    if not pts:
        return None
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
''')
REF['interp'] = ('interp', r'''def interp(x, pts):
    """Piecewise linear through pts [(x, y)] sorted by x; clamped at both ends."""
    if not pts:
        return x
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]
''')

REF['dist_pt'] = ('_d', r'''def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])
''')
REF['xz_float'] = ('_p', r'''def _p(u):
    return float(u["x"]), float(u["z"])
''')
REF['xz_pos'] = ('_p', r'''def _p(u):
    return (u["x"], u["z"])
''')
REF['dist_xz'] = ('_d', r'''def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])
''')
REF['dot2'] = ('dot', r'''def dot(a, b):
    return a[0] * b[0] + a[1] * b[1]
''')
REF['tick_or0'] = ('_now', r'''def _now(st):
    return st.get("tick") or 0
''')
REF['bearing_deg'] = ('_bearing', r'''def _bearing(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0
''')
REF['unit_dxz'] = ('_unit', r'''def _unit(dx, dz):
    n = math.hypot(dx, dz)
    return (dx / n, dz / n) if n > 1e-6 else None
''')
REF['dist_xz_float'] = ('_d', r'''def _d(a, b):
    return math.hypot(float(a["x"]) - float(b["x"]), float(a["z"]) - float(b["z"]))
''')
REF['module_of'] = ('_sg', r'''def _sg(sa):
    return sys.modules[type(sa).__module__]
''')
REF['unit_vec'] = ('_norm', r'''def _norm(v):
    n = math.hypot(v[0], v[1])
    return (v[0] / n, v[1] / n) if n > 1e-6 else None
''')
REF['settle_battle'] = ('settle', r'''def settle(tac):
    """A settlement battle (village or siege: battle kind "siege", as VIL5 and DG1 tell it)."""
    return (getattr(tac, "battle", None) or {}).get("kind") == "siege"
''')
REF['dist_xz_pow'] = ('_d', r'''def _d(a, b):
    return ((a["x"] - b["x"]) ** 2 + (a["z"] - b["z"]) ** 2) ** 0.5
''')
REF['off_deg'] = ('_off', r'''def _off(a, b):
    return abs((b - a + 180.0) % 360.0 - 180.0)
''')
REF['ang_diff'] = ('_ang', r'''def _ang(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)
''')
REF['ang_unit'] = ('_ang', r'''def _ang(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1]))))
''')
REF['add_scaled1'] = ('_add', r'''def _add(p, v, k=1.0):
    return p[0] + v[0] * k, p[1] + v[1] * k
''')
REF['module_of_tac'] = ('_T', r'''def _T(tac):
    return sys.modules[type(tac).__module__]
''')
REF['mod_import'] = ('_mod', r'''def _mod(name):
    return __import__(name)
''')
REF['tick_of'] = ('_now', r'''def _now(st):
    return (st or {}).get("tick") or 0
''')
REF['group_name'] = ('_name', r'''def _name(g):
    return str((g or {}).get("name") or "")
''')
REF['fmt_num'] = ('_r', r'''def _r(x, f="%.2f"):
    return f % x if isinstance(x, (int, float)) else "-"
''')
REF['add_scaled'] = ('_add', r'''def _add(p, v, k):
    return (p[0] + v[0] * k, p[1] + v[1] * k)
''')
REF['ids_sorted'] = ('_names', r'''def _names(us):
    return ", ".join(sorted((u["id"] for u in us), key=lambda i: (len(i), i)))
''')
REF['unit_dxz0'] = ('_norm', r'''def _norm(dx, dz):
    n = math.hypot(dx, dz)
    return (dx / n, dz / n) if n > 1e-9 else (0.0, 0.0)
''')
REF['tick_int'] = ('_now', r'''def _now(st):
    return int(st.get("tick") or 0)
''')

# Replaced copies: "module:local name=twai_unitq name;..."
REF['enemy_range'] = ('_range', r'''def _range(tac, e):
    r = _db(tac.db, e)
    if r:
        return r
    v = e.get("range")
    return float(v) if isinstance(v, (int, float)) else 0.0
''')
REF['contact_m'] = ('_contact', r'''def _contact():
    return float(getattr(sys.modules.get("twai_tactics"), "CONTACT", 25.0))
''')
REF['angle_to_front'] = ('_angle', r'''def _angle(f, v):
    n = math.hypot(*v)
    if f is None or n < 1e-6:
        return 180.0
    c = max(-1.0, min(1.0, (f[0] * v[0] + f[1] * v[1]) / n))
    return math.degrees(math.acos(c))
''')
REF['bearing_unit'] = ('_vec', r'''def _vec(deg):
    r = math.radians(deg)
    return (math.sin(r), math.cos(r))
''')
REF['bearing_unit_f'] = ('_dirb', r'''def _dirb(b):
    r = math.radians(float(b))
    return (math.sin(r), math.cos(r))
''')
REF['seg_dist'] = ('_seg', r'''def _seg(p, a, b):
    vx, vz = b[0] - a[0], b[1] - a[1]
    n = vx * vx + vz * vz
    k = 0.0 if n < 1e-9 else max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vz) / n))
    return _d(p, (a[0] + k * vx, a[1] + k * vz))
''')
REF['point_in_poly'] = ('_pip', r'''def _pip(x, z, poly):
    ins = False
    n = len(poly)
    for k in range(n):
        x1, z1 = poly[k]
        x2, z2 = poly[(k + 1) % n]
        if (z1 > z) != (z2 > z) and x < (x2 - x1) * (z - z1) / ((z2 - z1) or 1e-9) + x1:
            ins = not ins
    return ins
''')
REF['sector_of_units'] = ('sector_of_units', r'''def sector_of_units(secs, sectors):
    sec = {}
    for s in sectors:
        for uid in list((secs.get(s) or {}).get("own") or ()) + list((secs.get(s) or {}).get("enemy") or ()):
            sec[uid] = s
    return sec
''')
REF['first_group_of'] = ('group_of', r'''def group_of(groups):
    out = {}
    for g in groups:
        for uid in g.get("units") or []:
            out.setdefault(uid, g)
    return out
''')
REF['group_with'] = ('_group', r'''def _group(groups, uid):
    return next((x for x in groups if uid in (x.get("units") or ())), None)
''')
REF['lat_of'] = ('_lat', r'''def _lat(p, a, lat):
    return (p[0] - a[0]) * lat[0] + (p[1] - a[1]) * lat[1]
''')
REF['clamp_pt'] = ('clamp_pt', r'''def clamp_pt(tac, pt):
    try:
        pt = tuple(tac.clamp_to_map(pt))
    except Exception:  # noqa
        pass
    return pt
''')
REF['away_axis'] = ('away_axis', r'''def away_axis(tac):
    try:
        f = tac.axes()[0]
        a = (-f[0], -f[1])
    except Exception:  # noqa
        a = (0.0, -1.0)
    return a
''')
REF['say_class'] = ('_say', r'''def _say(tac, m, uid, key, text):
    if m["said"].get(uid) != key:
        m["said"][uid] = key
        tac.log(text)
''')
REF['h1_score'] = ('_h1', r'''def _h1(tac, uid):
    f = getattr(getattr(tac, "h1", None), "score", None)
    try:
        return f(uid) if f else None
    except Exception:  # noqa
        return None
''')
REF['read_json_or'] = ('read_json_or', r'''def read_json_or(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            x = json.load(f)
    except (OSError, ValueError):
        x = default
    return x
''')
REF['append_json_line'] = ('append_json_line', r'''def append_json_line(path, rec):
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass
''')
MAP = (
    'twai_advhint:settle=settle_battle;twai_alone:_d=dist_pt;twai_alone:_dot=dot2;twai_alone:_mod=mod_import;twai_alone:_now=tick_of;twai_alone:_p=xz_float;twai_ambush2:_dist=dist_pt;twai_ambush2:_pos=xz_float;twai_arb5b:_mod=mod_get;twai_backtoback:_mod=mod_get;twai_bindfirst:_d=dist_xz;twai_bindfirst:_mod=mod_get;twai_bindfirst:_p=xz_pos;twai_bindsafe:_now=tick_or0;twai_blockattack:_now=tick_or0;twai_blockorder:_now=tick_or0;twai_blockswap:_now=tick_or0;twai_blocktarget:_now=tick_or0;twai_brace:_d=dist_pt;twai_brace:_mod=mod_get;twai_brace:_now=tick_int;twai_brace:_p=xz_float;twai_bracecharge:_bearing=bearing_deg;twai_bracecharge:_d=dist_pt;twai_bracecharge:_mod=mod_get;twai_bracecharge:_p=xz_float;twai_bracefirst:_d=dist_xz_float;twai_bracefirst:_mod=mod_get;twai_breakuse:_dist=dist_xz_pow;twai_cavapproach:_settle=settle_battle;twai_cavbreak:_d=dist_pt;twai_cavbreak:_mod=mod_get;twai_cavbreak:_p=xz_float;twai_cavcycle:_p=xz_pos;twai_cavexit:_d=dist_pt;twai_cavexit:_mod=mod_get;twai_cavexit:_p=xz_float;twai_cavhold:_bearing=bearing_deg;twai_cavhold:_d=dist_pt;twai_cavhold:_mod=mod_get;twai_cavhold:_off=off_deg;twai_cavhold:_p=xz_float;twai_cavkeep:_d=dist_pt;twai_cavkeep:_mod=mod_get;twai_cavkeep:_p=xz_float;twai_cavring:_mod=mod_get;twai_cavrisk:_d=dist_pt;twai_cavrisk:_mod=mod_get;twai_cavrisk:_p=xz_float;twai_cavspear:_d=dist_pt;twai_cavspear:_p=xz_pos;twai_cavspear:_settle=settle_battle;twai_cavsweep:_d=dist_pt;twai_cavsweep:_mod=mod_get;twai_cavsweep:_p=xz_float;twai_chaserun:_d=dist_pt;twai_chaserun:_p=xz_float;twai_chokepick:_ang=ang_diff;twai_chokepick:_d=dist_pt;twai_churnfix:_d=dist_xz;twai_cityatt:_d=dist_pt;twai_cityatt:_sg=module_of;twai_cityfire:_d=dist_pt;twai_cityfire:_p=xz_pos;twai_cityshrink:_d=dist_pt;twai_cityshrink:_p=xz_pos;twai_citywall2:_d=dist_pt;twai_citywall2:_p=xz_pos;twai_cmdassign:_d=dist_xz;twai_cmdbait:_d=dist_pt;twai_cmdbait:_mod=mod_get;twai_cmdbait:_p=xz_float;twai_cmdbig:_d=dist_xz;twai_cmdboard:_d=dist_pt;twai_cmdboard:_p=xz_float;twai_cmdcav:_d=dist_pt;twai_cmdcav:_name=group_name;twai_cmdcav:_p=xz_float;twai_cmdchar:_d=dist_xz;twai_cmdchar:_mod=mod_get;twai_cmdeleph:_d=dist_xz;twai_cmdeleph:_mod=mod_get;twai_cmdeleph:_r=fmt_num;twai_cmdelpre:_d=dist_xz;twai_cmdelpre:_mod=mod_get;twai_cmdharass:_d=dist_pt;twai_cmdharass:_mod=mod_get;twai_cmdharass:_p=xz_float;twai_cmdhelp:_d=dist_xz;twai_cmdhelp:_p=xz_float;twai_cmdlead:_mod=mod_get;twai_cmdline:_mod=mod_get;twai_cmdline:_r=fmt_num;twai_cmdmiss:_d=dist_pt;twai_cmdmiss:_mod=mod_get;twai_cmdmiss:_p=xz_float;twai_cmdmiss:_r=fmt_num;twai_cmdshoot:_d=dist_pt;twai_cmdshoot:_mod=mod_get;twai_cmdshoot:_p=xz_float;twai_cmdskirm:_d=dist_pt;twai_cmdskirm:_mod=mod_get;twai_cmdskirm:_p=xz_float;twai_cmdstay:_d=dist_pt;twai_cmdstay:_mod=mod_get;twai_cmdstay:_p=xz_float;twai_command:_d=dist_pt;twai_command:_p=xz_float;twai_commit:_mod=mod_get;twai_convexline:_add=add_scaled;twai_convexline:_dot=dot2;twai_convexline:_mod=mod_get;twai_defattack:_d=dist_pt;twai_defattack:_p=xz_float;twai_defwait:_d=dist_pt;twai_defwait:_p=xz_float;twai_detail2:_d=dist_pt;twai_detail2:_p=xz_pos;twai_detailstrike:_ang=ang_unit;twai_detailstrike:_d=dist_pt;twai_detailstrike:_names=ids_sorted;twai_detailstrike:_p=xz_float;twai_detailstrike:_unit=unit_dxz;twai_disengage2:_d=dist_pt;twai_disengage:_dist=dist_pt;twai_easykill:_d=dist_pt;twai_easykill:_mod=mod_get;twai_easykill:_p=xz_float;twai_elchain:_d=dist_xz;twai_elephant:_d=dist_xz;twai_elescort:_d=dist_xz;twai_elesupport:_d=dist_xz;twai_elshock:_d=dist_xz;twai_elstrength:_d=dist_xz;twai_encircle:_m=mod_get;twai_enginelost:_d=dist_pt;twai_enginelost:_p=xz_pos;twai_enginelost:_sg=module_of;twai_escape:_d=dist_pt;twai_escape:_p=xz_float;twai_evadeodds:_d=dist_pt;twai_evadeodds:_p=xz_pos;twai_evadeturn:_d=dist_pt;twai_evadeturn:_mod=mod_get;twai_evadeturn:_off=ang_diff;twai_evadeturn:_p=xz_float;twai_exec:dist=dist_pt;twai_exec:pos=xz_pos;twai_exitpoint:_d=dist_pt;twai_exitpoint:_mod=mod_get;twai_exitpoint:_norm=unit_vec;twai_exitpoint:_p=xz_float;twai_faceflank:_d=dist_pt;twai_faceflank:_p=xz_pos;twai_faceguard:_now=tick_int;twai_faceguard:_unit=unit_dxz;twai_faceline:_p=xz_pos;twai_farfoes:_p=xz_pos;twai_farshooter:_d=dist_xz_float;twai_farshooter:_p=xz_float;twai_flankfall:_d=dist_xz;twai_flankround:_bearing=bearing_deg;twai_flankround:_d=dist_pt;twai_flankround:_p=xz_pos;twai_flankrule:_d=dist_xz;twai_forecast:_m=mod_get;twai_forestdeploy:_d=dist_pt;twai_forestdeploy:_mod=mod_get;twai_forestdeploy:_p=xz_float;twai_forestdet:_d=dist_pt;twai_forestdet:_now=tick_of;twai_forestdet:_p=xz_float;twai_fort2:_add=add_scaled1;twai_fort2:_d=dist_pt;twai_fort2:_dot=dot2;twai_fort:_add=add_scaled1;twai_fort:_d=dist_pt;twai_fort:_dot=dot2;twai_front2:_d=dist_pt;twai_front2:_p=xz_float;twai_front2:_unit=unit_vec;twai_frontface:_d=dist_pt;twai_frontface:_p=xz_float;twai_fullarmy:_mod=mod_get;twai_gaitrule:_mod=mod_get;twai_galdrop:_d=dist_pt;twai_galdrop:_sg=module_of;twai_gallery:_sg=module_of;twai_galwithdraw:_d=dist_pt;twai_gangup:_p=xz_float;twai_gangup:_unit=unit_vec;twai_gatequeue:_d=dist_pt;twai_gatequeue:_p=xz_pos;twai_gather:_d=dist_pt;twai_gather:_norm=unit_dxz;twai_gather:_p=xz_float;twai_gen4:_d=dist_pt;twai_gen4:_p=xz_float;twai_genabil:dist=dist_pt;twai_genabil:pos=xz_pos;twai_gencav:_d=dist_pt;twai_gencav:_mod=mod_get;twai_gencav:_p=xz_float;twai_genescape:_d=dist_xz;twai_genfight:_d=dist_xz;twai_genfire:_d=dist_pt;twai_genfire:_p=xz_float;twai_genguard:_d=dist_pt;twai_genguard:_xz=xz_pos;twai_genmass:_d=dist_pt;twai_genmass:_mod=mod_get;twai_genmass:_names=ids_sorted;twai_genmass:_p=xz_float;twai_genpos:_d=dist_pt;twai_genpos:_xz=xz_float;twai_genradius:_T=module_of_tac;twai_genradius:_d=dist_pt;twai_genradius:_xz=xz_pos;twai_genrear:_m=mod_get;twai_genrescue2:_d=dist_xz_float;twai_genrider:_m=mod_get;twai_genstay:_d=dist_pt;twai_genstay:_ud=dist_xz_float;twai_genstrike:_T=module_of_tac;twai_genstrike:_dist=dist_pt;twai_genstrike:_pos=xz_pos;twai_groundfx:_T=module_of_tac;twai_groupbrief:_d=dist_pt;twai_groupbrief:_mod=mod_get;twai_groupbrief:_p=xz_float;twai_grouporder:_d=dist_pt;twai_grouporder:_mod=mod_get;twai_grouporder:_p=xz_float;twai_groupprompt:_mod=mod_get;twai_groups:_d=dist_pt;twai_groups:_dot=dot2;twai_groups:_mod=mod_get;twai_groups:_p=xz_float;twai_grpcheck:_d=dist_pt;twai_grpcheck:_m=mod_get;twai_grpcheck:_p=xz_pos;twai_guardhold:_d=dist_xz;twai_guardhold:_mod=mod_get;twai_hammercharge:_d=dist_xz;twai_hammercharge:_p=xz_pos;twai_hammercommit:_d=dist_xz;twai_hammercommit:_m=mod_get;twai_hammerside:_d=dist_pt;twai_hammerside:_p=xz_float;twai_heavyfoot:_d=dist_pt;twai_heavyfoot:_p=xz_float;twai_hopeless_cav:_d=dist_pt;twai_hopeless_cav:_p=xz_pos;twai_huntchain:_d=dist_xz_pow;twai_huntchain:_mod=mod_get;twai_huntleash:_mod=mod_get;twai_idlerider:_d=dist_pt;twai_idlerider:_mod=mod_get;twai_idlerider:_p=xz_float;twai_javgeneral:_d=dist_pt;twai_javgeneral:_dot=dot2;twai_javgeneral:_mod=mod_get;twai_javgeneral:_p=xz_float;twai_ladder:_mod=mod_get;twai_ladrules:_mod=mod_get;twai_landatt:_d=dist_pt;twai_landatt:_norm=unit_dxz0;twai_landatt:_p=xz_pos;twai_landing:_d=dist_pt;twai_landing:_norm=unit_dxz0;twai_landing:_p=xz_pos;twai_late:_d=dist_pt;twai_late:_p=xz_pos;twai_line2help:_d=dist_xz;twai_linebook:_mod=mod_get;twai_linefront:_now=tick_or0;twai_lineintact:_now=tick_or0;twai_linekeep:_mod=mod_get;twai_linekeep:d_=dist_pt;twai_linekeep:dot=dot2;twai_linekeep:p_=xz_float;twai_lure:_d=dist_pt;twai_lure:_mod=mod_get;twai_lure:_p=xz_float;twai_marchline:_mod=mod_import;twai_mayleave:_mod=mod_get;twai_mcavcover:_d=dist_pt;twai_mcavcover:_dot=dot2;twai_mcavcover:_gname=group_name;twai_mcavcover:_p=xz_float;twai_mcover:_d=dist_pt;twai_mcover:_p=xz_pos;twai_meleeclaim:_mod=mod_get;twai_meleekeep:_mod=mod_get;twai_missileduel:_d=dist_pt;twai_missileduel:_p=xz_pos;twai_missilestick:_bearing=bearing_deg;twai_missilestick:_d=dist_pt;twai_missilestick:_off=off_deg;twai_missilestick:_p=xz_float;twai_missiletarget:_d=dist_pt;twai_missiletarget:_p=xz_pos;twai_naval2:dist=dist_xz;twai_noretreat:_d=dist_pt;twai_noretreat:_p=xz_pos;twai_onefront:_d=dist_pt;twai_onefront:_dot=dot2;twai_onefront:_mod=mod_get;twai_onefront:_p=xz_float;twai_oneside:_p=xz_float;twai_oneside:_unit=unit_vec;twai_overranks:_d=dist_pt;twai_overranks:_mod=mod_get;twai_overranks:_p=xz_float;twai_ownrear:_d=dist_pt;twai_pairfront:_now=tick_or0;twai_patharound:_bearing=bearing_deg;twai_patharound:_d=dist_pt;twai_phalclose:_d=dist_pt;twai_phalclose:_mod=mod_import;twai_phalclose:_now=tick_of;twai_phalclose:_p=xz_pos;twai_phaltruth:_d=dist_pt;twai_phaltruth:_p=xz_float;twai_pikefront:_m=mod_get;twai_pikefront:_p=xz_float;twai_pikepin:_d=dist_xz;twai_pikes:_d=dist_pt;twai_pikes:_p=xz_pos;twai_pikewait:_mod=mod_get;twai_pikewall:_now=tick_or0;twai_pilanow:_d=dist_xz;twai_pilawall:_dist=dist_xz;twai_plantask:_d=dist_pt;twai_plantask:_p=xz_float;twai_position:_unit=unit_dxz;twai_propose:_mod=mod_get;twai_pursuit2:_d=dist_pt;twai_pursuit2:_mod=mod_get;twai_pursuit2:_name=group_name;twai_pursuit2:_p=xz_float;twai_quickask:_dist=dist_pt;twai_quickask:_pos=xz_pos;twai_ramkeep:_d=dist_pt;twai_ramkeep:_p=xz_pos;twai_ramkeep:_sg=module_of;twai_reararrive:_p=xz_pos;twai_rearlend:_d=dist_pt;twai_rearlend:_p=xz_pos;twai_refront:_ang=ang_unit;twai_refront:_p=xz_float;twai_refront:_unit=unit_dxz;twai_relief2:_d=dist_xz;twai_reliefhold:_d=dist_pt;twai_reliefhold:_p=xz_float;twai_reply:_d=dist_xz;twai_reply:_dp=dist_pt;twai_reply:_m=mod_get;twai_reserve:_d=dist_xz;twai_retreat:_d=dist_pt;twai_retreat:_p=xz_pos;twai_ridehold:_mod=mod_get;twai_riderexit:_d=dist_pt;twai_riderexit:_m=mod_get;twai_riderexit:_norm=unit_vec;twai_riderexit:_off=ang_unit;twai_riderexit:_p=xz_float;twai_ridertable:_mod=mod_get;twai_ridertable:_p=xz_float;twai_river:_add=add_scaled1;twai_river:_d=dist_pt;twai_river:_norm=unit_dxz0;twai_river:_pos=xz_float;twai_route:dist=dist_pt;twai_route:pos=xz_pos;twai_seek:_d=dist_pt;twai_seek:_dot=dot2;twai_seek:_p=xz_float;twai_shieldside:_d=dist_pt;twai_shieldside:_p=xz_float;twai_shooterfoe:_d=dist_pt;twai_shooterfoe:_p=xz_float;twai_shooterrisk:_d=dist_pt;twai_shooterrisk:_p=xz_float;twai_siege:dist=dist_pt;twai_siege:pos=xz_pos;twai_siegecav:_d=dist_pt;twai_siegecav:_p=xz_pos;twai_siegecav:_settle=settle_battle;twai_skirmbind:_now=tick_or0;twai_skirmcav:_d=dist_pt;twai_skirmcav:_p=xz_pos;twai_skirmevade:_d=dist_pt;twai_skirmevade:_p=xz_pos;twai_skirmfoot:_d=dist_xz_pow;twai_skirmfoot:_m=mod_get;twai_skirmintent:_d=dist_pt;twai_skirmintent:_p=xz_pos;twai_slingele:_d=dist_pt;twai_slingele:_p=xz_float;twai_slotwidth:_mod=mod_get;twai_spearguard:_bearing_to=bearing_deg;twai_spearguard:_d=dist_pt;twai_spearguard:_p=xz_pos;twai_spearring:_d=dist_pt;twai_spearring:_mod=mod_get;twai_spearring:_p=xz_float;twai_spearsongen:_d=dist_xz;twai_spearwait:_bearing=bearing_deg;twai_spearwait:_d=dist_pt;twai_spearwait:_mod=mod_get;twai_spearwait:_off=off_deg;twai_spearwait:_p=xz_float;twai_startplan:_dist=dist_pt;twai_startplan:_pos=xz_pos;twai_stayin:_d=dist_pt;twai_stayin:_p=xz_pos;twai_streetcav2:dist=dist_pt;twai_streetcav2:pos=xz_pos;twai_streetexit:_d=dist_pt;twai_streetexit:_m=mod_get;twai_streetexit:_p=xz_float;twai_streets:dist=dist_pt;twai_streets:pos=xz_pos;twai_strikecycle:_xy=xz_float;twai_strikelane:_dd=dist_pt;twai_strikelane:_off=ang_diff;twai_strikelane:_p=xz_float;twai_supattack:_d=dist_pt;twai_supattack:_mod=mod_get;twai_tactics:dist=dist_pt;twai_tactics:dot=dot2;twai_tactics:pos=xz_pos;twai_terraintac:_T=module_of_tac;twai_terraintac:_add=add_scaled;twai_terraintac:_d=dist_pt;twai_terraintac:_p=xz_pos;twai_terrrecheck:_d=dist_pt;twai_terrrecheck:_mod=mod_get;twai_throwfirst:_dist=dist_xz_pow;twai_twofront:_ang=ang_unit;twai_twofront:_d=dist_pt;twai_twofront:_names=ids_sorted;twai_twofront:_p=xz_float;twai_twofront:_unit=unit_dxz;twai_verdict:_adiff=ang_diff;twai_verdict:_d=dist_xz;twai_vil5:_d=dist_pt;twai_vil5:_m=mod_get;twai_vil5:_p=xz_pos;twai_vilattr:_d=dist_pt;twai_vilattr:_m=mod_get;twai_vilbrief:_d=dist_pt;twai_vilcity:_mod=mod_get;twai_vilcmd:_d=dist_pt;twai_vilcmd:_mod=mod_get;twai_vilcmd:_p=xz_float;twai_vildef:_d=dist_pt;twai_vildef:_mod=mod_get;twai_vildef:_p=xz_float;twai_village:_add=add_scaled1;twai_village:_d=dist_pt;twai_village:_pos=xz_float;twai_vilpush:_d=dist_pt;twai_vilpush:_m=mod_get;twai_walldoor:_d=dist_pt;twai_walldoor:_p=xz_pos;twai_wedge:_d=dist_pt;twai_wedge:_p=xz_pos;twai_whiteflag:_d=dist_pt;twai_widenline:_add=add_scaled;twai_widenline:_dot=dot2;twai_widenline:_mod=mod_get;twai_wingguard:_bearing=bearing_deg;twai_wingguard:_d=dist_pt;twai_wingguard:_mod=mod_get;twai_wingguard:_off=off_deg;twai_wingguard:_p=xz_float;twai_withdraw:_d=dist_pt;twai_z15row:_dist=dist_xz_float;twai_z15row:_mod=mod_get;'
    'twai_ambush2:_is_cav=is_cav;twai_ambush2:_is_general=is_general;twai_ambush2:_role=role;twai_ambush2:_say=say_once;twai_arbhold:_field=pikepin_field;twai_arbhold:_mod=mod_get;twai_attackpos:_pw=power;twai_battlemap:_log=log;twai_bindfirst:_say=say_changed;twai_bracecharge:_say=log;twai_breakuse:_is_cav=is_cav;twai_breakuse:_log=log;twai_cavbreak:_say=say_unit;twai_cavcycle:_say=say_once_mem;twai_cavcycle:_role=role;twai_cavexit:_role=role;twai_cavexit:_say=say_once_m;twai_cavhold:_ammo_spent=ammo_spent;twai_cavhold:_general=is_general;twai_cavhold:_role=role_eff;twai_cavkeep:_say=say_unit;twai_citycounter:_alive=alive_get0;twai_cmdassign:_alive=alive;twai_cmdassign:_mod=mod_or_none;twai_cmdbait:_alive=alive_visible;twai_cmdbait:_ammo=has_ammo;twai_cmdbait:_role=role;twai_cmdbig:_alive=alive;twai_cmdbig:_mod=mod_or_none;twai_cmdcav:_level=h1_level;twai_cmdcav:_val=mod_const;twai_cmdcav:_mod=mod_get;twai_cmdharass:_ammo=has_ammo;twai_cmdharass:_role=role;twai_cmdhelp:_role=role;twai_cmdhelp:_alive=alive;twai_cmdhelp:_mod=mod_or_none;twai_cmdlead:_held=held;twai_cmdline:_held=held;twai_cmdmiss:_rng=missile_range;twai_cmdroute:_mod=mod_or_none;twai_cmdshoot:_role=role;twai_cmdshoot:_alive=alive_e;twai_cmdskirm:_has_ammo=has_ammo;twai_cmdskirm:_alive=alive_e;twai_cmdskirm:_role=role;twai_commit:_alive=alive;twai_commit:_log=log;twai_convexline:_general=is_general;twai_depth:_data=unit_data;twai_depth:_num=pos_float;twai_detail:_power=power;twai_detailstrike:plain=plain_field;twai_detailstrike:_spear=is_spear_lk;twai_detailstrike:_rider=is_rider_lk;twai_detailstrike:_gen=is_general;twai_detailstrike:_role=role;twai_detailstrike:_pw=power_nonneg;twai_detailstrike:_mod=mod_get;twai_disengage:_half=half_widths;twai_easykill:_general=is_general;twai_easykill:_power=power;twai_elephant:_facing=facing_vec;twai_enemyview:_num=to_float;twai_enemyview:_now=now_tick;twai_escape:_say=log;twai_escape:_put=put_group;twai_escape:_role=role;twai_escape:_val=mod_const;twai_escape:_mod=mod_get;twai_evadeodds:_ok=alive_visible;twai_evadeturn:_role=role;twai_exec:alive=alive_strict;twai_faceguard:_say=say_once_m;twai_farshooter:_alive=alive;twai_farshooter:_now=now_tick;twai_flankrule:_alt_ok=alt_ok;twai_forestdeploy:_say=say_once_m;twai_forestdet:_fwd=forward_axis;twai_forestdet:_terrain=terrain_map;twai_forestdet:_pw=power_nonneg;twai_forestdet:_spear=is_spear_lk;twai_forestdet:_rider=is_rider_lk;twai_forestdet:_gen=is_general;twai_forestdet:_json=unit_data;twai_forestdet:_role=role;twai_forestdet:_alive=alive_plain;twai_forestdet:_num=to_float;twai_forestdet:_mod=mod_get;twai_formmem:_log=log_safe;twai_fort2:_say=say_once;twai_front2:_power=power;twai_frontface:_alive=alive_tac;twai_frontface:_power=power_nonneg;twai_frontface:_role=role;twai_fullarmy:_pw=power_nonneg;twai_fullarmy:_alive=alive_plain;twai_gather:_cent=centre_of_points;twai_gen4:_alive=alive_e;twai_gen4:_role=role;twai_gen4:_val=mod_const;twai_gen4:_mod=mod_get;twai_general:rule_lines=rule_lines;twai_general2:rule_lines=rule_lines;twai_genescape:_level=h1_level0;twai_genescape:_alive=alive_visible;twai_genfire:_live=alive_e;twai_genguard:_say=say_changed;twai_genrear:_alive=alive_visible;twai_guardhold:_alive=alive;twai_hammercharge:_live=alive;twai_hammercharge:_ammo=ammo;twai_hammercommit:_ammo=ammo;twai_huntchain:_level=h1_level;twai_idlerider:_say=log;twai_javgeneral:_level=h1_level;twai_ladder:_log=log;twai_ladrules:_log=log;twai_landing:_say=say_once;twai_late:_cent=centre_of_units;twai_line2help:_field=pikepin_field;twai_line2help:_power=power;twai_line2help:_mod=mod_get;twai_linedirect:members=closed_line_members;twai_linedirect:_m=mod_get;twai_linekeep:axes=axes;twai_lostcheck:_mod=mod_or_none;twai_lure:_log=log;twai_lure:_role=role_eff;twai_lure:_alive=alive;twai_map2:_log=log;twai_mcavcover:_spent=ammo_spent;twai_mcavcover:_role=role;twai_meleecav:_role=role;twai_meleemode:_role=role_pj2;twai_meleemode:_ammo=ammo;twai_meleerepeat:_alive=alive;twai_meleerepeat:_log=log;twai_missiletarget:_rng=missile_range;twai_missiletarget:_role=role;twai_missiletype:_log=log;twai_moralemem:_log=log_safe;twai_naval2:alive=alive_strict;twai_navfire:_alive=alive_plain;twai_noretreat:_alive=alive_strict;twai_onefront:_fwd=axes;twai_onefront:_alive=alive_tac;twai_oneside:_block=closed_line_members;twai_oneside:_m=mod_get;twai_phaltruth:_say=say_once_m;twai_pilanow:_ammo=ammo;twai_pilanow:_half=half_widths;twai_pivot:_brg=bearing_of_vec;twai_pivot:_mod=mod_get;twai_propose:_alive=alive;twai_propose:_log=log;twai_reararrive:_say=say_once;twai_reararrive:_cent=centre_of_units;twai_refront:_power=power_nonneg;twai_refront:_brg=bearing_of_vec;twai_refront:_mod=mod_get;twai_relief2:_role=role;twai_relief2:_say=say_once_mem;twai_relief2:_alive=alive_strict;twai_reliefhold:_alive=alive;twai_reliefhold:_mod=mod_or_none;twai_ridertable:_say=say_once_m;twai_river:_range=unit_range;twai_river:holder_rank=holder_rank;twai_river:_power=power;twai_river:_is_cav=is_cav;twai_river:_is_general=is_general;twai_river:_role=role;twai_river:_say=say_once;twai_river:_mean=mean_point;twai_sally:_alive=alive_get0;twai_seek:_terrain=terrain_map;twai_seek:_fwd=forward_axis;twai_seek:_power=power;twai_seek:_is_general=is_general;twai_seek:_role=role;twai_seek:_cent=centre_of_points;twai_seek:_now=now_tick;twai_shooterfoe:_log=log;twai_shooterfoe:_now=now_tick;twai_shooterrisk:_alive=alive;twai_shooterrisk:_now=now_tick;twai_sitprofile:_num=to_float;twai_skirmcav:_role=role_pj2;twai_skirmcav:_ammo=ammo;twai_skirmevade:_put=put_group;twai_skirmevade:_role=role;twai_skirmevade:_ammo=ammo;twai_skirmfoot:_say=log;twai_skirmfoot:_ammo=ammo;twai_skirmintent:_alive=alive;twai_slingele:sling_range=missile_range;twai_slingele:_log=log;twai_slotwidth:_num=pos_float;twai_spearring:_alt_ok=alt_ok;twai_spearsongen:_level=h1_level0;twai_spearsongen:_gen=is_general;twai_spearsongen:_rider=is_rider_lk;twai_spearsongen:_alive=alive;twai_spearsongen:_mod=mod_get;twai_spearwait:_say=log;twai_streetexit:_alive=alive_plain;twai_streetexit:_say=say_once_m;twai_tactics:facing_vec=facing_vec;twai_terrrecheck:_cent=centre_of_units;twai_turnchaser:_alive=alive;twai_turnchaser:_log=log;twai_twofront:plain=plain_field;twai_twofront:_gen=is_general;twai_twofront:_spear=is_spear_lk;twai_twofront:_rider=is_rider_lk;twai_twofront:_role=role;twai_twofront:_pw=power_nonneg;twai_twofront:_mod=mod_get;twai_units_build:interp=interp;twai_unitset:interp=interp;twai_village:_range=unit_range;twai_village:holder_rank=holder_rank;twai_village:_power=power;twai_village:_is_cav=is_cav;twai_village:_is_general=is_general;twai_village:_role=role;twai_village:_say=say_once;twai_village:_mean=mean_point;twai_wedge:_log=log;twai_wingguard:_power=power;twai_z15row:_log=log;twai_defwait:_range=enemy_range;twai_seek:_range=enemy_range;twai_ambush2:_contact=contact_m;twai_vilcmd:_contact=contact_m;twai_village:_contact=contact_m;twai_cmdassign:_contact=contact_m;twai_cmdhelp:_contact=contact_m;twai_cmdboard:_contact=contact_m;twai_underfire:_contact=contact_m;twai_cavhold:_contact=contact_m;twai_pikepin:_contact=contact_m;twai_cmdlead:_dep=dot2;twai_cmdshoot:_dot=dot2;twai_cmdskirm:_dot=dot2;twai_ladrules:_d=dist_xz_float;twai_flankfall:_alive=alive_get0;twai_detail2:_names=ids_sorted;twai_phaloff:_role=role;twai_seek:_rider=is_cav;twai_exec:_num=to_float;twai_genfire:_take=put_group;twai_tactics:add=add_scaled1;twai_spearguard:_angle=angle_to_front;twai_widenline:_angle=angle_to_front;twai_backtoback:_vec=bearing_unit;twai_convexline:_vec=bearing_unit;twai_strikelane:_vec=bearing_unit;twai_evadeturn:_dir=bearing_unit;twai_gen4:_dirb=bearing_unit_f;twai_javgeneral:_face=bearing_unit_f;twai_pikefront:_fv=bearing_unit_f;twai_faceguard:_ang=ang_unit;twai_linealign:_ang=ang_unit;twai_tactics:adiff=ang_diff;twai_linealign:_unit=unit_dxz;twai_javgeneral:_unit=unit_dxz0;twai_seek:_norm=unit_dxz0;twai_cavspear:_seg=seg_dist;twai_genguard:_seg=seg_dist;twai_shooterrisk:_seg=seg_dist;twai_village:_pip=point_in_poly;twai_linekeep:group_of=first_group_of;twai_seek:_gmap=first_group_of;twai_bracecharge:_group=group_with;twai_huntchain:_group=group_with;twai_javgeneral:_group=group_with;twai_genfire:_his=group_with;twai_spearsongen:_holder=group_with;twai_cmdlead:_lat=lat_of;twai_command:_lat=lat_of;twai_planside:_lat_of=lat_of;twai_startplan:lat_of=lat_of;twai_brace:_say=say_class;twai_gather:_say=say_class;twai_genpos:_say=say_class;twai_gangup:_h1=h1_score;twai_pikepin:_brk=h1_score;twai_guardhold:_rider=is_rider_lk'
)

DEPS = {"holder_rank": {"_is_cav": "is_cav", "_is_general": "is_general", "_role": "role"},
        "closed_line_members": {"_m": "mod_get"}, "bearing_of_vec": {"_mod": "mod_get"},
        "mod_const": {"_mod": "mod_get"}, "is_rider_lk": {"_mod": "mod_get"}, "is_spear_lk": {"_mod": "mod_get"},
        "pikepin_field": {"_mod": "mod_get"}, "plain_field": {"_mod": "mod_get"}, "seg_dist": {"_d": "dist_pt"},
        "missile_range": {"_db": "db_range"}, "unit_range": {"_db": "db_range"}, "enemy_range": {"_db": "db_range"}}

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def old(un):
    """The old copy (reference text above), its local helper names bound to the old helper copies."""
    ns = {"sys": sys, "math": math, "json": json}
    for local, dep in DEPS.get(un, {}).items():
        ns[local] = old(dep)
    exec(REF[un][1], ns)
    return ns[REF[un][0]]


def run(f, a):
    a = copy.deepcopy(a)
    try:
        r = ("ok", f(*a))
    except Exception as e:  # noqa: BLE001
        r = ("exc", type(e).__name__, str(e))
    return r, repr(a)


def same(names, args):
    """Old copy and the twai_unitq function give the same result (or the same exception) and the same changes to
    their arguments for every argument tuple. Returns (ok, first difference)."""
    for un in names:
        o, n = old(un), getattr(UQ, un)
        for a in args:
            ro, rn = run(o, a), run(n, a)
            if ro != rn:
                return False, (un, a, ro, rn)
    return True, ""


class DB:
    def __init__(self, bad=False):
        self.bad = bad

    def role_of(self, u):
        if self.bad:
            raise RuntimeError("db")
        return u.get("role")

    def get(self, t):
        if self.bad:
            raise RuntimeError("db")
        return {"missile": {"range": 90}} if t == "archer" else ({"x": 1} if t == "x" else None)

    def __repr__(self):
        return "DB(%s)" % self.bad


class H1:
    def level(self, uid):
        return {"a": 2, "b": 0}.get(uid)


class Tac:
    def __init__(self, mode="ok"):
        self.mode = mode
        self.logs = []
        self.db = DB(mode == "bad")
        if mode != "noh1":
            self.h1 = H1()
        if mode == "cmd":
            self._cmd5 = {"loans": ["L1"]}
            self._bf1 = {"units": ["B1"]}

    def _chk(self):
        if self.mode == "bad":
            raise RuntimeError("tac")

    def is_general(self, u):
        self._chk()
        return u.get("general")

    def is_cav_unit(self, u):
        self._chk()
        return u.get("kind") == "cav"

    def power(self, u):
        self._chk()
        return u.get("pw", -3 if u.get("neg") else u.get("men", 0) * 2)

    def eff_role(self, u):
        self._chk()
        return u.get("role", "eff")

    def alive(self, u):
        self._chk()
        return u.get("men", 0) > 0

    def log(self, t):
        self._chk()
        self.logs.append(t)

    def axes(self):
        self._chk()
        return ((0.0, 0.0), (1.0, 0.0)) if self.mode == "zero" else ((0.0, 1.0), (1.0, 0.0))

    def __repr__(self):
        return "Tac(%s,%r,%r)" % (self.mode, self.logs, self.__dict__.get("_cmd5"))


class Bare:
    def __repr__(self):
        return "Bare"


class LogOff:
    log = 5

    def __repr__(self):
        return "LogOff"


TACS = [Tac(), Tac("bad"), Tac("zero"), Tac("noh1"), Tac("cmd")]
BASE = {"men": 100, "routing": False, "kind": "inf", "role": "melee", "general": False, "ammo": 20, "width": 10.0,
        "range": 80, "type": "archer", "x": 1.0, "z": 2.0, "alt": 3.0, "visible": True, "id": "u1"}


def variants(**kw):
    u = dict(BASE)
    u.update(kw)
    return u


U = [BASE, variants(men=0), variants(men=None), variants(routing=True), variants(visible=False), variants(general=True),
     variants(kind="cav"), variants(ammo=None), variants(ammo=0), variants(ammo=-1), variants(ammo="x"), variants(ammo="5"),
     variants(ammo=3.5), variants(width="bad"), variants(width=None), variants(range=None), variants(range=0),
     variants(type="x"), variants(type="zz"), variants(alt=None), variants(alt=20.0), variants(pw=-4), variants(neg=True),
     variants(role=None), {}, {"men": 5}, {"men": 5, "routing": False}, {"routing": False}, None]
UT = [(t, u) for t in TACS for u in U]

# 1 alive family
ok, info = same(["alive", "alive_e", "alive_strict", "alive_plain", "alive_visible", "alive_get0"], [(u,) for u in U])
check("1 alive, alive_e, alive_strict, alive_plain, alive_visible, alive_get0 = old copies (incl. {}, None, men 0)", ok, info)
ok, info = same(["alive_tac"], UT)
check("2 alive_tac = old copy (tac.alive and its failing fallback)", ok, info)
ok, info = same(["has_ammo", "ammo", "ammo_spent"], [(u,) for u in U])
check("3 has_ammo, ammo, ammo_spent = old copies (None, 0, -1, text, float ammo)", ok, info)
ok, info = same(["is_general", "is_cav", "role", "role_eff", "power", "power_nonneg"], UT)
check("4 is_general, is_cav, role, role_eff, power, power_nonneg = old copies (also a failing tac)", ok, info)
STS = [{"pj2_db": DB()}, {"pj2_db": DB(True)}, {"pj2_db": None}, {}, None]
ok, info = same(["role_pj2"], [(u, st) for u in U for st in STS])
check("5 role_pj2 = old copy (database, no database, no state)", ok, info)

SAY = [(t, s, k, x) for t in (Tac(), Tac("bad"), Bare()) for s in ({"said": set()}, {"said": {"k1"}}, {})
       for k, x in (("k1", "t1"), ("k2", "t2"))]
ok1, i1 = same(["say_once", "say_once_mem", "say_once_m"], SAY)
ok2, i2 = same(["log", "log_safe"], [(t, x) for t in (Tac(), Tac("bad"), Bare(), LogOff()) for x in ("a", "", None)])
check("6 log, log_safe, say_once, say_once_mem, say_once_m = old copies (log lines and the memory they change)", ok1 and ok2,
      (i1, i2))
SAYC = [(t, m, k, x) for t in (Tac(), Tac("bad")) for m in ({"said": {}}, {"said": {"k1": "t1"}}, {"said": {"k1": "old"}}, {})
        for k, x in (("k1", "t1"), ("k2", "t2"))]
ok1, i1 = same(["say_changed"], SAYC)
SAYU = [(t, m, uid, k, x) for t in (Tac(), Tac("bad")) for m in ({"said": {}}, {"said": {"u1": "k1"}}, {"said": {"u1": "k0"}}, {})
        for uid in ("u1", "u2") for k, x in (("k1", "t1"), ("k2", "t2"))]
ok2, i2 = same(["say_unit"], SAYU)
check("7 say_changed and say_unit = old copies (once per change of the text or key)", ok1 and ok2, (i1, i2))

ok1, i1 = same(["now_tick"], [(s,) for s in ({}, {"tick": "7"}, {"tick": None}, {"tick": "x"}, {"tick": 2.9}, {"tick": 0}, None)])
VALS = [None, 0, "5", "x", -1, 3.2, "", [], 1e9, "-2.5", True]
ok2, i2 = same(["to_float", "pos_float"], [(v,) for v in VALS])
check("8 now_tick, to_float, pos_float = old copies (None, text, negative, bad)", ok1 and ok2, (i1, i2))

ok1, i1 = same(["mod_get", "mod_or_none"], [(n,) for n in ("sys", "math", "twai_unitq", "twai_nosuch_module_zz", "")])
ok2, i2 = same(["mod_const"], [("math", "pi", 0.0), ("math", "nope", 5.0), ("twai_nosuch_module_zz", "x", 1.0),
                               ("sys", "maxsize", 2.0), ("math", "tau", "d"), ("sys", "platform", 7.0)])
check("9 mod_get, mod_or_none, mod_const = old copies (found, missing module, missing name)", ok1 and ok2, (i1, i2))


class Fake(types.ModuleType):
    pass


class TObj:
    def __init__(self, has):
        self.has = has

    def features(self):
        return self.has

    def __eq__(self, o):
        return isinstance(o, TObj) and o.has == self.has

    def __repr__(self):
        return "TObj(%s)" % self.has


def fake_modules():
    lk = Fake("twai_linekeep")
    lk.is_cav_u = lambda tac, u: u.get("kind") == "cav"
    lk.spear_type = lambda tac, u: u.get("role") == "spear_inf"
    lk.gate = lambda tac, st: bool(st and st.get("gate"))
    lp = Fake("twai_localplan")
    lp.plain_field = lambda tac: (tac.mode == "ok", "x")
    pp = Fake("twai_pikepin")
    pp.field = lambda tac: tac.mode == "ok"
    pk = Fake("twai_pikes")
    pk.pike = lambda db, t: t == "pikeman"
    pk.label = lambda db, d: "spear phalanx" if d else "x"
    pw = Fake("twai_pikewall")
    pw.block_ids = lambda tac, st: [1, 2] if st.get("blk") else (_ for _ in ()).throw(KeyError("blk"))
    tm = Fake("twai_terrainmap")
    tm.TR1_ON = True
    tm.terrain = lambda tac: TObj(tac.mode == "ok")
    return {m.__name__: m for m in (lk, lp, pp, pk, pw, tm)}


SAVED = {k: sys.modules.get(k) for k in fake_modules()}


def with_fakes(fn):
    fk = fake_modules()
    sys.modules.update(fk)
    try:
        return fn()
    finally:
        for k, v in SAVED.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


STG = [{"gate": True}, {}, None]
res = with_fakes(lambda: (
    same(["is_rider_lk", "is_spear_lk"], UT),
    same(["pikepin_field"], [(t,) for t in TACS]),
    same(["plain_field"], [(t, st) for t in TACS for st in STG]),
    same(["holder_rank"], [(t, dict(u, type=ty)) for t in (Tac(), Tac("bad")) for u in U[:6] + U[-4:-1]
                           for ty in ("pikeman", "archer", "zz")]),
    same(["closed_line_members"], [(t, st) for t in TACS[:2] for st in ({"blk": 1}, {"lh1_line": ["a"], "blk": 1}, {}, {"lh1_line": None})]),
    same(["terrain_map"], [(t,) for t in TACS])))
check("10 is_rider_lk, is_spear_lk, pikepin_field, plain_field with the twai_linekeep / pikepin / localplan modules faked",
      all(r[0] for r in res[:4]), [r[1] for r in res[:4]])
check("11 closed_line_members and terrain_map = old copies (faked pikewall and terrainmap module)",
      res[4][0] and res[5][0], [res[4][1], res[5][1]])
# the same functions with the real modules (the fakes are gone): real twai_linekeep and friends with a fake tac
ok1, i1 = same(["is_rider_lk", "is_spear_lk"], UT[:30])
ok3, i3 = same(["pikepin_field"], [(t,) for t in TACS])
ok2, i2 = same(["bearing_of_vec"], [(v,) for v in ((0, 1), (1, 0), (0, 0), (3, -4), (1,), None, ("a", 1))])
check("12 the same with the real modules, and bearing_of_vec = old copy", ok1 and ok2 and ok3, (i1, i2, i3))

ok1, i1 = same(["h1_level", "h1_level0"], [(t, uid) for t in TACS for uid in ("a", "b", "zz", None)])
ok2, i2 = same(["held"], [(t, {"held": h}, uid) for t in (Tac(), Tac("cmd"), Bare()) for h in ([], ["x"]) for uid in ("x", "L1", "B1", "q")])
check("13 h1_level, h1_level0, held = old copies", ok1 and ok2, (i1, i2))

PTS = [[(0.0, 0.0), (2.0, 4.0)], [], [(1, 2)], iter([(1, 1), (3, 3)]), [("a", 1)], [(1,)], None]
ok1, i1 = same(["centre_of_points", "mean_point"], [(p,) for p in PTS])
ok2, i2 = same(["centre_of_units"], [(p,) for p in ([{"x": 1.0, "z": 2.0}, {"x": 3.0, "z": 6.0}], [], [{"x": 1.0}], [BASE], None)])
check("14 centre_of_points, mean_point, centre_of_units = old copies (empty, one, bad points)", ok1 and ok2, (i1, i2))

PAIRS = [(a, b) for a in U[:4] + U[13:15] + U[-3:] for b in U[:3] + U[13:15] + U[-3:]]
ok1, i1 = same(["half_widths"], PAIRS)
ok2, i2 = same(["alt_ok"], [(a, b) for a in U[19:21] + U[:1] for b in U[19:21] + U[:1]])
check("15 half_widths and alt_ok = old copies", ok1 and ok2, (i1, i2))

ok1, i1 = same(["missile_range"], [(t, u) for t in TACS[:2] for u in U] + [(Tac(), BASE, 55), (Tac(), BASE, 0)])
ok2, i2 = same(["unit_range", "unit_data"], UT)
check("16 missile_range, unit_range, unit_data = old copies (own range, database range, 120 default)", ok1 and ok2, (i1, i2))

ok1, i1 = same(["axes", "forward_axis"], [(t,) for t in TACS])
ok2, i2 = same(["facing_vec"], [(b,) for b in (None, 0, 90, 180.5, -45, "x", 720)])
check("17 axes, forward_axis, facing_vec = old copies (zero axis, failing tac, bearings)", ok1 and ok2, (i1, i2))

GR = lambda: [{"units": ["a", "b"], "positions": [{"unit": "a"}, {"unit": "b"}]}, {"units": ["c"]}, {"units": ["a"]}]
ok, info = same(["put_group"], [(GR(), uid, {"units": [uid]}) for uid in ("a", "b", "c", "zz")] + [([], "a", {"units": ["a"]})])
check("18 put_group = old copy (shared group stays, an empty group is dropped)", ok, info)

IP = [[(0, 0), (10, 5)], [(0, 0), (5, 5), (10, 0)], [], [(2, 7)], [(0, 0), (0, 4), (3, 9)]]
ok, info = same(["interp"], [(x, p) for x in (-5, 0, 2.5, 5, 10, 99) for p in IP])
check("19 interp = old copy (clamped, empty, equal x)", ok, info)

tmp = tempfile.mkdtemp()
rp = os.path.join(tmp, "rules.md")
with open(rp, "w", encoding="utf-8") as f:
    f.write("# title\n- one  \n-two\n- three\n\n- four\n")
ok, info = same(["rule_lines"], [(rp,), (os.path.join(tmp, "missing.md"),), (tmp,)])
check("20 rule_lines = old copy (file, missing file, folder)", ok, info)

# --- SYSMAP P2f: the tiny helper families (distance, position, module accessor, tick, vector and angle helpers) ---
PT = [(0, 0), (3, 4), (1.5, -2.5), [10, 20], (0.0, 0.0), (1,), None, ("a", 1), (1e9, -1e9)]
PP = [(a, b) for a in PT for b in PT]
XZ = [{"x": 1.0, "z": 2.0}, {"x": -3, "z": 4}, {"x": "5.5", "z": "6"}, {"x": 0, "z": 0}, {"x": 1}, {}, None, {"x": "a", "z": 1},
      {"x": 2.0, "z": 3.0, "id": "A1.1"}]
XP = [(a, b) for a in XZ for b in XZ]
ok1, i1 = same(["dist_pt"], PP)
ok2, i2 = same(["dist_xz", "dist_xz_float", "dist_xz_pow"], XP)
check("26 dist_pt, dist_xz, dist_xz_float, dist_xz_pow = old copies (points, dicts, strings, missing keys, None)", ok1 and ok2, (i1, i2))

ok1, i1 = same(["xz_float", "xz_pos"], [(u,) for u in XZ])
check("27 xz_float, xz_pos = old copies (float strings, missing key, None)", ok1, i1)

ST = [{"tick": 5}, {"tick": 0}, {"tick": None}, {}, None, {"tick": "7"}, {"tick": 2.9}, {"tick": "x"}, [], 3]
ok1, i1 = same(["tick_or0", "tick_of", "tick_int"], [(s,) for s in ST])
check("28 tick_or0, tick_of, tick_int = old copies (missing, None, string, float, bad tick)", ok1, i1)

V = [(0, 0), (3, 4), (1e-7, 0), (1e-10, 1e-10), (-2, 5), (0, 0.5), ("a", 1), (1,), None]
V2 = [v for v in V if isinstance(v, tuple) and len(v) == 2]
ok1, i1 = same(["unit_dxz", "unit_dxz0"], V2)
ok2a, i2a = same(["unit_vec"], [(v,) for v in V])
ok2b, i2b = same(["dot2", "bearing_deg", "ang_unit"], PP + [((0.6, 0.8), (0.8, 0.6)), ((1, 0), (-1, 0)), ((1, 0), (1.0000001, 0))])
check("29 unit_dxz, unit_dxz0, unit_vec, dot2, bearing_deg, ang_unit = old copies (zero and tiny vectors, bad input)",
      ok1 and ok2a and ok2b, (i1, i2a, i2b))

AN = [0, 10, 90, 179, 180, 181, 270, 359.5, -10, 720, "a", None]
ok1, i1 = same(["off_deg", "ang_diff"], [(a, b) for a in AN for b in AN])
ok2, i2 = same(["add_scaled1"], [(p, v) for p in PT for v in PT] + [(p, v, k) for p in PT[:3] for v in PT[:3] for k in (0, 2, -1.5, None)])
ok3, i3 = same(["add_scaled"], [(p, v, k) for p in PT for v in PT[:4] for k in (0, 1, 2.5, -1.5, "x")])
check("30 off_deg, ang_diff, add_scaled1, add_scaled = old copies (wrap around 360, default k, bad k)", ok1 and ok2 and ok3, (i1, i2, i3))


class SA:
    pass


SA.__module__ = "no_such_module_zz"
TOBJ = [Tac(), SA(), SA, 5, None, "x"]
ok1, i1 = same(["module_of", "module_of_tac"], [(o,) for o in TOBJ])
ok2, i2 = same(["mod_import"], [("math",), ("json",), ("no_such_module_zz",), (None,), ("",)])
ok3, i3 = same(["mod_get"], [("math",), ("json",), ("no_such_module_zz",), (None,)])
check("31 module_of, module_of_tac, mod_import, mod_get = old copies (own module, unknown module, bad name)", ok1 and ok2 and ok3, (i1, i2, i3))


class TB:
    def __init__(self, battle):
        self.battle = battle

    def __repr__(self):
        return "TB(%r)" % (self.battle,)


ok1, i1 = same(["settle_battle"], [(TB({"kind": "siege"}),), (TB({"kind": "field"}),), (TB(None),), (TB({}),), (Tac(),), (Bare(),), (None,)])
GR2 = [{"name": "Line 1"}, {"name": None}, {}, None, {"name": 5}, {"name": ""}, [], "x"]
ok2, i2 = same(["group_name"], [(g,) for g in GR2])
ok3, i3 = same(["fmt_num"], [(x,) for x in (1, 2.5, 0, -3.14159, None, "a", True, [1])] + [(x, f) for x in (1, 2.5, "a") for f in ("%.1f", "%d", "%s", "%5.0f")])
UI = [[{"id": "A1.10"}, {"id": "A1.2"}, {"id": "B1.1"}], [], [{"id": "z"}], [{"x": 1}], None, [{"id": 5}, {"id": "a"}]]
ok4, i4 = same(["ids_sorted"], [(u,) for u in UI])
check("32 settle_battle, group_name, fmt_num, ids_sorted = old copies (no battle, None, bad items)", ok1 and ok2 and ok3 and ok4, (i1, i2, i3, i4))

# the P2f families: each local name in the replaced modules is the twai_unitq function (check 21), spot check some
import twai_alone as _al  # noqa: E402
import twai_bindfirst as _bf  # noqa: E402
check("33 spot check: twai_alone._d and twai_bindfirst._d are twai_unitq functions of their own family",
      _al._d is UQ.dist_pt and _bf._d is UQ.dist_xz and _al._p is UQ.xz_float and _bf._p is UQ.xz_pos)

# structure
LIST = [x.split("=") for x in MAP.split(";")]
LIST = [(a.split(":")[0], a.split(":")[1], b) for a, b in LIST]
bad = []
for mod, local, un in LIST:
    m = __import__(mod)
    if getattr(m, local, None) is not getattr(UQ, un, "missing"):
        bad.append((mod, local, un))
check("21 every replaced module still has its local name, and it is the twai_unitq function (%d names, %d modules)"
      % (len(LIST), len({m for m, _, _ in LIST})), not bad and len(LIST) > 200, bad[:3])
import twai_tactics as T  # noqa: E402
import twai_exec as EX  # noqa: E402
check("22 twai_tactics.facing_vec and twai_exec.alive are the twai_unitq functions",
      T.facing_vec is UQ.facing_vec and EX.alive is UQ.alive_strict)

CODE = os.path.dirname(os.path.abspath(UQ.__file__))
left = []
for mod, local, un in LIST:
    with open(os.path.join(CODE, mod + ".py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    if any(isinstance(n, ast.FunctionDef) and n.name == local for n in tree.body):
        left.append((mod, local))
check("23 no replaced module defines its helper a second time", not left, left[:3])

with open(UQ.__file__, encoding="utf-8") as f:
    utree = ast.parse(f.read())
imps = {n.names[0].name for n in utree.body if isinstance(n, ast.Import)} | {n.module for n in utree.body if isinstance(n, ast.ImportFrom)}
fn = [n for n in utree.body if isinstance(n, ast.FunctionDef)]
docs = [n.name for n in fn if not (ast.get_docstring(n) and "\n" not in ast.get_docstring(n))]
# P2b parameter twins: helpers that replace several copies that differ in constants, texts or memories. They are not
# one old copy, so they have no REF row; test_twai_p2b_twins.py proves each against the old copies.
TWINS = {"err_always", "err_flag", "err_mem", "err_msg", "say_every", "say_window", "say_once_safe", "say_capped", "mem_get", "mem_tick", "detach", "release_old"}
check("24 twai_unitq imports only math, json, os, sys and time, has %d functions with a one-line docstring each" % len(REF),
      imps <= {"json", "math", "os", "sys", "time"} and len([n for n in fn if n.name not in TWINS]) == len(REF) and not docs
      and len({n.name for n in fn}) == len(fn) and TWINS <= {n.name for n in fn}, (imps, docs))


def norm(node):
    n = copy.deepcopy(node)
    if n.body and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant) \
            and isinstance(n.body[0].value.value, str):
        n.body = n.body[1:] or [ast.Pass()]
    n.name = "_F"
    return ast.dump(n)


badast = []
for n in fn:
    if n.name in TWINS:
        continue
    ref = ast.parse(REF[n.name][1]).body[0]
    inv = {v: k for k, v in DEPS.get(n.name, {}).items()}
    m = copy.deepcopy(n)
    for x in ast.walk(m):
        if isinstance(x, ast.Name) and x.id in inv:
            x.id = inv[x.id]
    if norm(m) != norm(ref):
        badast.append(n.name)
check("25 each twai_unitq function has the same AST as the old copy (docstring aside, helper names mapped back)", not badast, badast[:3])

class LT:
    """A tac with a log list, an axes() and a clamp_to_map() that can fail, and an H1 score."""
    def __init__(self, mode="ok"):
        self.mode, self.lines = mode, []
        if mode == "h1":
            self.h1 = types.SimpleNamespace(score=lambda uid: {"A": 12}.get(uid, 1 / 0 if uid == "boom" else None))
        if mode == "h1none":
            self.h1 = None

    def log(self, text):
        self.lines.append(text)

    def axes(self):
        if self.mode == "bad":
            raise ValueError("no axes")
        return [(0.6, 0.8), (-0.8, 0.6)]

    def clamp_to_map(self, p):
        if self.mode == "bad":
            raise ValueError("off the map")
        return [min(max(p[0], 0), 100), min(max(p[1], 0), 100)]

    def __repr__(self):
        return "LT(%s,%r)" % (self.mode, self.lines)


LTS = [LT(), LT("bad"), LT("h1"), LT("h1none")]
GR = [[], [{"units": ["a", "b"]}], [{"units": ["a"]}, {"units": ["a", "c"]}, {}], [{"units": None}, {"units": ("b",), "n": 1}], [{"name": "x"}]]
SC = [{}, {"left": {"own": ["a"], "enemy": ["b"]}, "centre": {"own": ["a", "c"]}, "right": None}, {"left": {"own": None, "enemy": ["z"]}}]
ok1, i1 = same(["first_group_of"], [(g,) for g in GR])
ok2, i2 = same(["group_with"], [(g, u) for g in GR for u in ("a", "b", "c", None)])
ok3, i3 = same(["lat_of"], [(p, a, v) for p in PT for a in PT[:5] for v in PT[:5]])
ok4, i4 = same(["sector_of_units"], [(sc, ("left", "centre", "right")) for sc in SC] + [(sc, ("centre", "left")) for sc in SC])
ok5, i5 = same(["clamp_pt"], [(t, p) for t in LTS for p in PT])
ok6, i6 = same(["away_axis"], [(t,) for t in LTS])
ok7, i7 = same(["say_class"], [(t, m, u, c, "x") for t in LTS[:2] for m in ({"said": {}}, {"said": {"u": "k"}}, {}) for u in ("u", "v") for c in ("k", "j")])
ok8, i8 = same(["h1_score"], [(t, u) for t in LTS for u in ("A", "B", "boom", None)])
check("32 first_group_of, group_with, lat_of, sector_of_units, clamp_pt, away_axis, say_class, h1_score = old copies",
      ok1 and ok2 and ok3 and ok4 and ok5 and ok6 and ok7 and ok8, (i1, i2, i3, i4, i5, i6, i7, i8))

TD = tempfile.mkdtemp()
JF = [("good.json", '{"a": 1}'), ("bad.json", "{oops"), ("list.json", "[1, 2]"), ("empty.json", "")]
for fn, txt in JF:
    with open(os.path.join(TD, fn), "w", encoding="utf-8") as f:
        f.write(txt)
ok1, i1 = same(["read_json_or"], [(os.path.join(TD, fn), d) for fn in ("good.json", "bad.json", "list.json", "empty.json", "none.json") for d in ({}, None, 5)])
ok2 = True
i2 = None
for un_i, (rec, name) in enumerate([({"a": 1, "b": "ä"}, "o.jsonl"), ([1, 2], "p.jsonl"), ({"x": object()}, "q.jsonl"), ({"a": 1}, "no_dir/r.jsonl")]):
    got = []
    for fnn in (old("append_json_line"), UQ.append_json_line):
        pth = os.path.join(TD, ("old_" if not got else "new_") + name)
        r = run(fnn, (pth, rec))
        txt = open(pth, encoding="utf-8").read() if os.path.exists(pth) else None
        got.append((r[0], txt))
    if got[0] != got[1]:
        ok2, i2 = False, (rec, got)
check("33 read_json_or, append_json_line = old copies (missing, broken, empty, list json, unwritable path, unserialisable record)", ok1 and ok2, (i1, i2))

# 34 owner 12.12. (fix 2 guard): the database missile range counts first, experience (state range) never raises it
import twai_missileduel as _MD  # noqa: E402
import twai_pilanow as _PN  # noqa: E402
import twai_support as _SU  # noqa: E402
import twai_hopeless_cav as _HC  # noqa: E402


class _RDB:
    def __init__(self, table):
        self.t = table

    def get(self, ty):
        return self.t.get(ty)

    def role_of(self, u):
        return "missile_inf"


_rt = types.SimpleNamespace(db=_RDB({"arch": {"missile": {"range": 150}}, "melee": {}}))
_vet = {"id": "E1.1", "type": "arch", "range": 180, "ammo": 10, "kind": "inf"}    # veteran: state range above the data
_mel = {"id": "E1.2", "type": "melee", "range": 90, "kind": "inf"}                 # no database range: state range stays
_non = {"id": "E1.3", "type": "ghost", "kind": "inf"}                              # no data and no state range
r_db = [UQ.db_range(_rt.db, _vet), UQ.db_range(_rt.db, _mel), UQ.db_range(_rt.db, _non), UQ.db_range(None, _vet)]
r_q = [UQ.unit_range(_rt, _vet), UQ.missile_range(_rt, _vet), UQ.missile_range(_rt, _vet, 99), UQ.enemy_range(_rt, _vet),
       UQ.unit_range(_rt, _mel), UQ.missile_range(_rt, _mel, 55), UQ.missile_range(_rt, _mel), UQ.enemy_range(_rt, _mel),
       UQ.unit_range(_rt, _non), UQ.enemy_range(_rt, _non)]
ok1 = r_db == [150.0, None, None, None] and r_q == [150.0, 150.0, 150.0, 150.0, 90.0, 55.0, 90.0, 90.0, 120.0, 0.0]
r_rd = [_MD._rng(_rt, _vet), _MD._rng(_rt, _mel), _PN.rng(_vet, {"pj2_db": _rt.db}), _PN.rng(_vet, {}),
        _PN.rng(_mel, {"pj2_db": _rt.db})]
ok2 = r_rd == [150.0, 90.0, 150.0, 180.0, 90.0]
_ev = dict(_vet, men=100, side="E", visible=True)
ok3 = _SU._shot(_rt, _ev) in (150.0, 0.0) and _SU._shot(_rt, _ev) != 180.0
check("34 db_range, unit_range, missile_range, enemy_range, missileduel._rng, pilanow.rng, support._shot: database range "
      "first, state range only where the data has none", ok1 and ok2 and ok3, (r_db, r_q, r_rd))

if fails:
    print("RESULT unitq: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT unitq: OK (0 errors)")
