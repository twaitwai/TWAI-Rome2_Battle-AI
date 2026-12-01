"""twai_db.py - reads Rome 2 database tables (binary format from the packs) and .loc texts with the RPFM schema.

Runs in the workshop (not in the game). Input: folder written by twai_packdump.py. The schema comes from
https://github.com/Frodo45127/rpfm-schemas (schema_rom2.ron).
"""

import os
import re
import struct

GUID_MARK = b"\xfd\xfe\xfc\xff"
VER_MARK = b"\xfc\xfd\xfe\xff"


def load_schema(path):
    """{table: {version: [(name, type, is_key), ...]}} from schema_rom2.ron (indented the way RPFM writes it)."""
    schema = {}
    table = ver = None
    fields = None
    pending = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            m = re.match(r'^ {8}"([^"]+)": \[$', line)
            if m:
                table = m.group(1)
                schema[table] = {}
                continue
            m = re.match(r'^ {16}version: (-?\d+),$', line)
            if m and table:
                ver = int(m.group(1))
                fields = []
                schema[table][ver] = fields
                continue
            if re.match(r'^ {16}localised_fields:', line):
                fields = None   # localised fields are not in the binary file but in .loc
                continue
            if fields is None:
                continue
            m = re.match(r'^ {24}name: "([^"]*)",$', line)
            if m:
                pending = {"name": m.group(1)}
                continue
            m = re.match(r'^ {24}field_type: (\w+)', line)
            if m and "name" in pending:
                pending["type"] = m.group(1)
                continue
            m = re.match(r'^ {24}is_key: (true|false),$', line)
            if m and "type" in pending:
                fields.append((pending["name"], pending["type"], m.group(1) == "true"))
                pending = {}
    return schema


class Reader:
    def __init__(self, b, i=0):
        self.b, self.i = b, i

    def u8(self):
        v = self.b[self.i]
        self.i += 1
        return v

    def take(self, fmt):
        v = struct.unpack_from(fmt, self.b, self.i)[0]
        self.i += struct.calcsize(fmt)
        return v

    def s8(self):
        n = self.take("<H")
        v = self.b[self.i:self.i + n].decode("utf-8", errors="replace")
        self.i += n
        return v

    def s16(self):
        n = self.take("<H")
        v = self.b[self.i:self.i + 2 * n].decode("utf-16-le", errors="replace")
        self.i += 2 * n
        return v

    def field(self, t):
        if t == "StringU8":
            return self.s8()
        if t == "StringU16":
            return self.s16()
        if t == "OptionalStringU8":
            return self.s8() if self.u8() else None
        if t == "OptionalStringU16":
            return self.s16() if self.u8() else None
        if t == "Boolean":
            v = self.u8()
            if v > 1:
                raise ValueError("bool %d" % v)
            return bool(v)
        if t == "F32":
            return round(self.take("<f"), 4)
        if t == "I32":
            return self.take("<i")
        if t == "I16":
            return self.take("<h")
        if t == "I64":
            return self.take("<q")
        if t == "F64":
            return self.take("<d")
        if t == "ColourRGB":
            return self.take("<I")
        raise ValueError("field type %s not supported" % t)


def read_table(data, table, schema):
    """Returns (version, rows as dicts). Errors -> ValueError."""
    r = Reader(data)
    if data[:4] == GUID_MARK:
        r.i = 4
        n = r.take("<H")
        r.i += 2 * n
    version = 0
    if data[r.i:r.i + 4] == VER_MARK:
        r.i += 4
        version = r.take("<I")
    r.u8()
    count = r.take("<I")
    defs = schema.get(table, {})
    cands = [version] if version in defs else []
    cands += [v for v in sorted(defs, reverse=True) if v not in cands]
    start = r.i
    err = "no definition"
    for v in cands:
        fields = defs[v]
        r.i = start
        try:
            rows = []
            for _ in range(count):
                rows.append({n: r.field(t) for n, t, _k in fields})
            if r.i == len(data):
                return v, rows
            err = "Version %d: %d bytes left over" % (v, len(data) - r.i)
        except (ValueError, struct.error, IndexError) as e:
            err = "Version %d: %s" % (v, e)
    raise ValueError("%s (file version %d, %d rows): %s" % (table, version, count, err))


def read_loc(data):
    """.loc file -> {key: text}."""
    r = Reader(data)
    if data[:2] == b"\xff\xfe":
        r.i = 2
    if data[r.i:r.i + 3] != b"LOC":
        raise ValueError("not a LOC file")
    r.i += 4   # 'LOC' + 0
    r.take("<I")
    n = r.take("<I")
    out = {}
    for _ in range(n):
        k = r.s16()
        t = r.s16()
        r.u8()
        out[k] = t
    return out


def key_fields(table, version, schema):
    return [n for n, _t, k in schema[table][version] if k]
