"""twai_unitq: small unit helpers that many modules had copied byte for byte (SYSMAP P2).

Each module keeps its old local name by an import (from twai_unitq import alive as _alive), so callers and tests are
unchanged. Imports only the standard library. Behaviour of every function equals the copy it replaced.
"""
import json
import math
import os
import sys
import time


def alive(u):
    """A unit that exists, has men and is not routing."""
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")


def alive_e(e):
    """Has men and is not routing (parameter e)."""
    return (e.get("men") or 0) > 0 and not e.get("routing")


def alive_strict(u):
    """Has men and is not routing, reads the keys directly (KeyError when missing)."""
    return u["men"] > 0 and not u["routing"]


def alive_plain(u):
    """Has men and is not routing (no None check)."""
    return (u.get("men") or 0) > 0 and not u.get("routing")


def alive_visible(u):
    """Alive and not known to be out of sight."""
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing") and u.get("visible") is not False


def alive_get0(u):
    """Alive, with the men default read as 0 by dict.get."""
    return u is not None and u.get("men", 0) > 0 and not u.get("routing")


def alive_tac(tac, u):
    """Alive by tac.alive, with a men test as the fallback."""
    try:
        return bool(tac.alive(u))
    except Exception:  # noqa: BLE001
        return (u.get("men") or 0) > 0


def has_ammo(u):
    """True unless the unit knows it has no ammunition left."""
    return not (u.get("ammo") is not None and u["ammo"] <= 0)


def ammo(u):
    """Ammunition of a unit as float, None when unknown."""
    try:
        return float(u.get("ammo"))
    except (TypeError, ValueError):
        return None


def ammo_spent(u):
    """Ammunition known and spent (unknown ammunition is not spent)."""
    try:
        return u.get("ammo") is not None and float(u["ammo"]) <= 0
    except (TypeError, ValueError):
        return False


def is_general(tac, u):
    """True for the general (tac.is_general, else the unit flag)."""
    try:
        return bool(tac.is_general(u))
    except Exception:  # noqa
        return bool(u.get("general"))


def is_cav(tac, u):
    """True for a cavalry unit (tac.is_cav_unit, else the kind)."""
    try:
        return bool(tac.is_cav_unit(u))
    except Exception:  # noqa
        return u.get("kind") == "cav"


def role(tac, u):
    """The role of a unit from the unit database, None when unknown."""
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa
        return None


def role_eff(tac, u):
    """The effective role of a unit, the database role as fallback."""
    try:
        return tac.eff_role(u)
    except Exception:  # noqa
        try:
            return tac.db.role_of(u)
        except Exception:  # noqa
            return None


def role_pj2(u, st):
    """The database role of a unit from the pj2 database of the state, None when unknown."""
    db = (st or {}).get("pj2_db")   # the tactician's unit data (twai_pilanow.mark), None when unknown
    try:
        return db.role_of(u) if db is not None else None
    except Exception:  # noqa: BLE001
        return None


def power(tac, u):
    """Unit strength by tac.power, the men as fallback."""
    try:
        return float(tac.power(u))
    except Exception:  # noqa
        return float(u.get("men") or 0)


def power_nonneg(tac, u):
    """Unit strength by tac.power (never below 0), the men as fallback."""
    try:
        return max(0.0, float(tac.power(u)))
    except Exception:  # noqa: BLE001
        return float(u.get("men") or 0)


def log(tac, text):
    """Write one log line, ignore every error."""
    try:
        tac.log(text)
    except Exception:  # noqa
        pass


def log_safe(tac, text):
    """Write one log line when tac has a callable log, ignore every error."""
    lg = getattr(tac, "log", None)
    if callable(lg):
        try:
            lg(text)
        except Exception:  # noqa
            pass


def err_always(tac, fmt, e, args=None):
    """Log an error text every time (fmt % args, args default (type name, e)), ignore every error."""
    try:
        tac.log(fmt % (args if args is not None else (type(e).__name__, e)))
    except Exception:  # noqa
        pass


def err_flag(tac, flag, fmt, e, args=None):
    """Log an error text once (flag is a key of tac.__dict__), ignore every error."""
    try:
        if not tac.__dict__.get(flag):
            tac.__dict__[flag] = True
            tac.log(fmt % (args if args is not None else (type(e).__name__, e)))
    except Exception:  # noqa
        pass


def err_mem(tac, m, fmt, e, args=None, key="err"):
    """Log an error text once (m[key] is the flag, m None logs every time), ignore log errors."""
    if m is not None:
        if m.get(key):
            return
        m[key] = True
    try:
        tac.log(fmt % (args if args is not None else (type(e).__name__, e)))
    except Exception:  # noqa
        pass


def err_msg(tac, seen, fmt, ex):
    """Log an error text once per message (set seen), ignore every error."""
    msg = "%s: %s" % (type(ex).__name__, ex)
    try:
        if msg not in seen:
            seen.add(msg)
            tac.log(fmt % msg)
    except Exception:  # noqa
        pass


def mem_get(tac, key, fresh):
    """The memory dict tac.__dict__[key]; a new one from fresh() when it is missing."""
    m = tac.__dict__.get(key)
    if m is None:
        m = tac.__dict__[key] = fresh()
    return m


def mem_tick(tac, key, now, fresh):
    """The memory dict tac.__dict__[key] with m["tick"] = now; a new one from fresh() when missing or when time went back."""
    m = tac.__dict__.get(key)
    if m is None or (m.get("tick") is not None and now < m["tick"]):
        m = tac.__dict__[key] = fresh()
    m["tick"] = now
    return m


def say_every(tac, m, key, now, text, every, safe=False):
    """Log a text again after `every` seconds (m["said"][key] is the last time); safe ignores log errors."""
    last = m["said"].get(key)
    if last is None or now - last >= every:
        m["said"][key] = now
        if safe:
            log(tac, text)
        else:
            tac.log(text)


def say_window(tac, m, key, now, text, every):
    """Log a text unless the same key was logged less than `every` seconds ago; True when it was logged."""
    last = m.setdefault("said", {}).get(key)
    if last is not None and 0 <= now - last < every:
        return False
    m["said"][key] = now
    tac.log(text)
    return True


def say_once_safe(tac, m, key, text):
    """Log a text once per key (memory m, a set), ignore log errors."""
    if key not in m["said"]:
        m["said"].add(key)
        log(tac, text)


def say_capped(tac, s, key, text):
    """Log a text once per change of the text of a key; the dict s is cleared when it holds more than 80 keys."""
    if s.get(key) != text:
        if len(s) > 80:
            s.clear()
        s[key] = text
        tac.log(text)


def say_once(tac, s, key, text):
    """Log a text once per key (memory s)."""
    if key not in s["said"]:
        s["said"].add(key)
        tac.log(text)


def say_once_mem(tac, mem, key, text):
    """Log a text once per key (memory mem)."""
    if key not in mem["said"]:
        mem["said"].add(key)
        tac.log(text)


def say_once_m(tac, m, key, text):
    """Log a text once per key (memory m)."""
    if key not in m["said"]:
        m["said"].add(key)
        tac.log(text)


def say_changed(tac, m, key, text):
    """One log line per change of the text of a key."""
    if m["said"].get(key) != text:
        m["said"][key] = text
        tac.log(text)


def say_unit(tac, m, uid, key, text):
    """Log a text once per change of the key of a unit, ignore log errors."""
    if m["said"].get(uid) == key:
        return
    m["said"][uid] = key
    try:
        tac.log(text)
    except Exception:  # noqa
        pass


def now_tick(st):
    """The tick of the state as int, 0 when missing or bad."""
    try:
        return int(st.get("tick") or 0)
    except (TypeError, ValueError):
        return 0


def to_float(v):
    """A value as float, None when it is not a number."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def pos_float(v):
    """A value as float when it is above 0, else None."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def mod_or_none(name):
    """A loaded or importable module by name, None when it cannot be imported."""
    try:
        return sys.modules.get(name) or __import__(name)
    except ImportError:
        return None


def mod_get(name):
    """A loaded or importable module by name."""
    return sys.modules.get(name) or __import__(name)


def mod_const(mod, name, default):
    """A float constant of another module, the default when it is missing."""
    try:
        return float(getattr(mod_get(mod), name))
    except Exception:  # noqa
        return default


def is_rider_lk(tac, u):
    """True for a rider by twai_linekeep (else the kind)."""
    try:
        return bool(mod_get("twai_linekeep").is_cav_u(tac, u))
    except Exception:  # noqa: BLE001
        return u.get("kind") == "cav"


def is_spear_lk(tac, u):
    """True for a spear type by twai_linekeep, False on error."""
    try:
        return bool(mod_get("twai_linekeep").spear_type(tac, u))
    except Exception:  # noqa: BLE001
        return False


def pikepin_field(tac):
    """The field flag of twai_pikepin, False on error."""
    try:
        return mod_get("twai_pikepin").field(tac)
    except Exception:  # noqa: BLE001
        return False


def plain_field(tac, st):
    """True in a plain field battle (twai_linekeep gate and twai_localplan)."""
    try:
        return bool(mod_get("twai_linekeep").gate(tac, st)) and bool(mod_get("twai_localplan").plain_field(tac)[0])
    except Exception:  # noqa: BLE001
        return False


def bearing_of_vec(v):
    """Bearing of a vector by twai_exec, 0.0 on error."""
    try:
        return mod_get("twai_exec").bearing_of(v[0], v[1])
    except Exception:  # noqa
        return 0.0


def closed_line_members(tac, st):
    """Ids of the closed line (LH1 line and PKW1 phalanx block)."""
    out = set(st.get("lh1_line") or ())
    try:
        out |= set(mod_get("twai_pikewall").block_ids(tac, st))
    except Exception:  # noqa
        pass
    return out


def holder_rank(tac, u):
    """River blocker order: 0 pikes, 1 hoplites, 2 spears, 3 swords, None: no blocker."""
    if is_general(tac, u) or is_cav(tac, u):
        return None
    r = role(tac, u)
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


def h1_level(tac, uid):
    """The H1 level of a unit id, None when unknown."""
    f = getattr(getattr(tac, "h1", None), "level", None)
    try:
        return f(uid) if f else None
    except Exception:  # noqa
        return None


def h1_level0(tac, uid):
    """The H1 level of a unit id, 0 when unknown."""
    try:
        return getattr(getattr(tac, "h1", None), "level", lambda _: None)(uid) or 0
    except Exception:  # noqa
        return 0


def centre_of_points(ps):
    """Mean of a list of (x, z) points, None when empty."""
    ps = list(ps)
    if not ps:
        return None
    return sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps)


def mean_point(pts):
    """Mean of a list of (x, z) points, None when empty (parameter pts)."""
    pts = list(pts)
    if not pts:
        return None
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def centre_of_units(us):
    """Mean x and z of a list of units, None when empty."""
    us = list(us)
    if not us:
        return None
    return (sum(u["x"] for u in us) / len(us), sum(u["z"] for u in us) / len(us))


def half_widths(u, e):
    """Half the two unit widths in metres (0 for a missing or bad width)."""
    s = 0.0
    for v in (u.get("width"), e.get("width")):
        try:
            s += max(0.0, float(v or 0.0))
        except (TypeError, ValueError):
            pass
    return s / 2.0


def db_range(db, u):
    """Missile range of the unit type from the database (owner 12.12.: it counts, not the state range), else None."""
    try:
        r = ((db.get(u["type"]) or {}).get("missile") or {}).get("range")
    except Exception:  # noqa
        return None
    return float(r) if isinstance(r, (int, float)) and not isinstance(r, bool) and r > 0 else None


def missile_range(tac, u, rng=None):
    """Missile range of a unit (database first, then the given range, the unit range, else 120)."""
    r = db_range(tac.db, u)
    if r:
        return r
    if rng:
        return float(rng)
    return float(u.get("range") or 120)


def enemy_range(tac, e):
    """Missile range of an enemy unit: the database range, else the unit range (0.0 when none)."""
    r = db_range(tac.db, e)
    if r:
        return r
    v = e.get("range")
    return float(v) if isinstance(v, (int, float)) else 0.0


def contact_m():
    """The melee contact distance twai_tactics.CONTACT (25.0 when that module is not loaded)."""
    return float(getattr(sys.modules.get("twai_tactics"), "CONTACT", 25.0))


def angle_to_front(f, v):
    """Angle in degrees between the facing f and the vector v (180.0 when f is None or v is shorter than 1e-6)."""
    n = math.hypot(*v)
    if f is None or n < 1e-6:
        return 180.0
    c = max(-1.0, min(1.0, (f[0] * v[0] + f[1] * v[1]) / n))
    return math.degrees(math.acos(c))


def bearing_unit(deg):
    """Unit vector (sin, cos) of a bearing in degrees (raises for None)."""
    r = math.radians(deg)
    return (math.sin(r), math.cos(r))


def bearing_unit_f(b):
    """As bearing_unit, with the bearing read through float()."""
    r = math.radians(float(b))
    return (math.sin(r), math.cos(r))


def seg_dist(p, a, b):
    """Distance from point p to the segment a-b."""
    vx, vz = b[0] - a[0], b[1] - a[1]
    n = vx * vx + vz * vz
    k = 0.0 if n < 1e-9 else max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vz) / n))
    return dist_pt(p, (a[0] + k * vx, a[1] + k * vz))


def point_in_poly(x, z, poly):
    """Even-odd test: is the point (x, z) inside the polygon poly (a list of (x, z) vertices)."""
    ins = False
    n = len(poly)
    for k in range(n):
        x1, z1 = poly[k]
        x2, z2 = poly[(k + 1) % n]
        if (z1 > z) != (z2 > z) and x < (x2 - x1) * (z - z1) / ((z2 - z1) or 1e-9) + x1:
            ins = not ins
    return ins


def sector_of_units(secs, sectors):
    """uid -> the sector of the commander board that lists it (own or enemy); the later sector wins."""
    sec = {}
    for s in sectors:
        for uid in list((secs.get(s) or {}).get("own") or ()) + list((secs.get(s) or {}).get("enemy") or ()):
            sec[uid] = s
    return sec


def first_group_of(groups):
    """uid -> group (first group that holds it)."""
    out = {}
    for g in groups:
        for uid in g.get("units") or []:
            out.setdefault(uid, g)
    return out


def group_with(groups, uid):
    """The first group that holds the unit uid, or None."""
    return next((x for x in groups if uid in (x.get("units") or ())), None)


def lat_of(p, a, lat):
    """Signed distance of point p from the anchor a along the sideways axis lat."""
    return (p[0] - a[0]) * lat[0] + (p[1] - a[1]) * lat[1]


def clamp_pt(tac, pt):
    """The point moved onto the map by tac.clamp_to_map; the point itself when that fails."""
    try:
        pt = tuple(tac.clamp_to_map(pt))
    except Exception:  # noqa
        pass
    return pt


def away_axis(tac):
    """The default away vector: the back of the own axis, (0, -1) when the axes are not known."""
    try:
        f = tac.axes()[0]
        a = (-f[0], -f[1])
    except Exception:  # noqa
        a = (0.0, -1.0)
    return a


def say_class(tac, m, uid, key, text):
    """Log text once per unit and reason class (the numbers in it change every tick); m["said"] holds the last class."""
    if m["said"].get(uid) != key:
        m["said"][uid] = key
        tac.log(text)


def h1_score(tac, uid):
    """H1 break score of a unit (0 fresh, 100 breaks), None when H1 is off or the unit is unknown."""
    f = getattr(getattr(tac, "h1", None), "score", None)
    try:
        return f(uid) if f else None
    except Exception:  # noqa
        return None


def read_json_or(path, default):
    """The json of a file, default when the file is missing or broken."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            x = json.load(f)
    except (OSError, ValueError):
        x = default
    return x


def append_json_line(path, rec):
    """Append rec as one json line to a file, ignore a write error."""
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def unit_range(tac, u):
    """Range of a unit (database missile range, else the unit range, else 120)."""
    r = db_range(tac.db, u) or u.get("range")
    return float(r or 120.0)


def terrain_map(tac):
    """The terrain map when TR1 is on and has features, else None."""
    TM = sys.modules.get("twai_terrainmap")
    if TM is None or not getattr(TM, "TR1_ON", False):
        return None
    try:
        bt = TM.terrain(tac)
        return bt if bt is not None and bt.features() else None
    except Exception:  # noqa: BLE001
        return None


def detach(groups, uid, keep=None):
    """uid out of every group but keep (positions too); a group left without units is dropped. In place."""
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if g is keep or uid not in (g.get("units") or []):
            continue
        ng = dict(g, units=[x for x in g["units"] if x != uid])
        if g.get("positions"):
            ng["positions"] = [q for q in g["positions"] if q.get("unit") != uid]
        if ng["units"]:
            groups[i] = ng
        else:
            del groups[i]


class LogTailBase:
    """New lines of twai_log.txt every few seconds: reads from an own file position, the subclass parse(line) says what a line is."""

    def __init__(self, path, every_s=3.0):
        self.path = path
        self.every = every_s
        self.t = 0.0
        self.pos = None

    def poll(self, now=None):
        now = time.time() if now is None else now
        if now - self.t < self.every:
            return []
        self.t = now
        try:
            size = os.path.getsize(self.path)
        except OSError:
            return []
        if self.pos is None or size < self.pos:
            self.pos = size if self.pos is None else 0
            if self.pos == size:
                return []
        try:
            with open(self.path, "rb") as f:
                f.seek(self.pos)
                data = f.read(size - self.pos)
            self.pos = size
        except OSError:
            return []
        out = []
        for line in data.decode("utf-8", errors="replace").splitlines():
            r = self.parse(line)
            if r:
                out.append(r)
        return out


def release_old(tac, s, acl, mine):
    """Claims of last tick that the module did not rewrite this tick are released; mine(src) says whether a claim is its own."""
    for uid in s["mine"] - s["mine_now"]:
        try:
            c = acl().claim_of(tac, uid)
            if c and mine(c.get("src")):
                acl().release(tac, uid)
        except Exception:  # noqa
            pass
    s["mine"] = s["mine_now"]


def put_group(groups, uid, new):
    """Take uid out of its groups (empty groups go) and append the new group."""
    for g in list(groups):
        us = g.get("units") or []
        if uid in us:
            g["units"] = [x for x in us if x != uid]
            if g.get("positions"):
                g["positions"] = [p for p in g["positions"] if p.get("unit") != uid]
            if not g["units"]:
                groups.remove(g)
    groups.append(new)


def rule_lines(path):
    """Only lines starting with '- ' of a rule file."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return [l.rstrip() for l in f if l.startswith("- ")]
    except OSError:
        return []


def unit_data(tac, u):
    """The database record of a unit, {} when unknown."""
    try:
        return tac.db.get(u["type"]) or {}
    except Exception:  # noqa
        return {}


def interp(x, pts):
    """Piecewise linear through pts [(x, y)] sorted by x; clamped at both ends."""
    if not pts:
        return x
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


def axes(tac):
    """The axes of the battle ((forward), (lateral)), a default on error."""
    try:
        return tac.axes()
    except Exception:  # noqa
        return (0.0, 1.0), (1.0, 0.0)


def forward_axis(tac):
    """The forward axis of the battle, (0, 1) on error."""
    try:
        f = tac.axes()[0]
        return f if f != (0.0, 0.0) else (0.0, 1.0)
    except Exception:  # noqa: BLE001
        return (0.0, 1.0)


def facing_vec(bearing):
    """Unit vector of a bearing in degrees, None for None."""
    if bearing is None:
        return None
    r = math.radians(bearing)
    return (math.sin(r), math.cos(r))


def alt_ok(a, b):
    """Two units are within 5 m of height (True when unknown)."""
    if a.get("alt") is None or b.get("alt") is None:
        return True
    return abs(a["alt"] - b["alt"]) <= 5.0   # as twai_noretreat.NR_ALT_M: wall against street is no melee


def held(tac, snap, uid):
    """On a CMD5 loan, in the BF1 unit set or marked held on the board."""
    return (uid in snap["held"] or uid in ((tac.__dict__.get("_cmd5") or {}).get("loans") or ())
            or uid in ((tac.__dict__.get("_bf1") or {}).get("units") or ()))


def dist_pt(a, b):
    """Distance of two points given as sequences (x, z)."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


def xz_float(u):
    """The (x, z) of a unit as a float pair."""
    return float(u["x"]), float(u["z"])


def xz_pos(u):
    """The (x, z) of a unit as a tuple."""
    return (u["x"], u["z"])


def dist_xz(a, b):
    """Distance of two dicts with x and z."""
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def dot2(a, b):
    """Dot product of two 2-vectors."""
    return a[0] * b[0] + a[1] * b[1]


def tick_or0(st):
    """The tick of the state, 0 when missing."""
    return st.get("tick") or 0


def bearing_deg(a, b):
    """Compass bearing in degrees from point a to point b (x, z sequences)."""
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0


def unit_dxz(dx, dz):
    """Unit vector of (dx, dz), None when shorter than 1e-6."""
    n = math.hypot(dx, dz)
    return (dx / n, dz / n) if n > 1e-6 else None


def dist_xz_float(a, b):
    """Distance of two dicts with x and z, read as float."""
    return math.hypot(float(a["x"]) - float(b["x"]), float(a["z"]) - float(b["z"]))


def module_of(sa):
    """The module of the class of an object (sys.modules entry)."""
    return sys.modules[type(sa).__module__]


def unit_vec(v):
    """Unit vector of a 2-vector, None when shorter than 1e-6."""
    n = math.hypot(v[0], v[1])
    return (v[0] / n, v[1] / n) if n > 1e-6 else None


def settle_battle(tac):
    """True in a settlement battle (battle kind siege)."""
    return (getattr(tac, "battle", None) or {}).get("kind") == "siege"


def dist_xz_pow(a, b):
    """Distance of two dicts with x and z (power form)."""
    return ((a["x"] - b["x"]) ** 2 + (a["z"] - b["z"]) ** 2) ** 0.5


def off_deg(a, b):
    """Absolute bearing difference b minus a, 0 to 180."""
    return abs((b - a + 180.0) % 360.0 - 180.0)


def ang_diff(a, b):
    """Absolute bearing difference a minus b, 0 to 180."""
    return abs((a - b + 180.0) % 360.0 - 180.0)


def ang_unit(a, b):
    """Angle in degrees between two unit vectors."""
    return math.degrees(math.acos(max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1]))))


def add_scaled1(p, v, k=1.0):
    """Point p plus vector v times k (k defaults to 1.0)."""
    return p[0] + v[0] * k, p[1] + v[1] * k


def module_of_tac(tac):
    """The module of the class of the tactician object."""
    return sys.modules[type(tac).__module__]


def mod_import(name):
    """An importable module by name (__import__)."""
    return __import__(name)


def tick_of(st):
    """The tick of the state, 0 when the state is missing."""
    return (st or {}).get("tick") or 0


def group_name(g):
    """The name of a group as text, empty when missing."""
    return str((g or {}).get("name") or "")


def fmt_num(x, f="%.2f"):
    """A number formatted with f, a dash when not a number."""
    return f % x if isinstance(x, (int, float)) else "-"


def add_scaled(p, v, k):
    """Point p plus vector v times k."""
    return (p[0] + v[0] * k, p[1] + v[1] * k)


def ids_sorted(us):
    """The ids of units as a sorted comma text."""
    return ", ".join(sorted((u["id"] for u in us), key=lambda i: (len(i), i)))


def unit_dxz0(dx, dz):
    """Unit vector of (dx, dz), (0, 0) when shorter than 1e-9."""
    n = math.hypot(dx, dz)
    return (dx / n, dz / n) if n > 1e-9 else (0.0, 0.0)


def tick_int(st):
    """The tick of the state as int."""
    return int(st.get("tick") or 0)
