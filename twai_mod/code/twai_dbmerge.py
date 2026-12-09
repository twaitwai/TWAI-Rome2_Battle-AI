"""twai_dbmerge.py - merges the tables of the game and the mods into one database (the way the game does it).

Rules: A mod file with the same path as a game file replaces it completely. Otherwise rows are merged by
key; the row from the pack loaded first wins (mods before the game), and within one pack the file whose name
comes first alphabetically (hence the prefixes ! and @ in mods).
"""

import os

from twai_db import load_schema, read_table, read_loc, key_fields
from twai_paths import long_path


def _files(folder, suffix=""):
    """PACK2 fix 08.12.: the files of a dump folder, sorted (os.listdir with the long-path prefix: glob would read the
    '?' of the prefix as a wildcard, and a path over 260 characters gave no file at all, so an empty unit set)."""
    try:
        names = os.listdir(long_path(folder))
    except OSError:
        return []
    return sorted(os.path.join(folder, n) for n in names if n.lower().endswith(suffix) and not n.startswith("."))


class DB:
    def __init__(self, dump_dir, packs, schema_path):
        """packs: list of pack folder names in load order, highest priority first (mods, then the game)."""
        self.schema = load_schema(schema_path)
        self.dump = dump_dir
        self.packs = packs
        self.errors = []
        self._cache = {}
        self.loc = {}
        for p in reversed(packs):  # lowest priority first, higher ones overwrite
            for f in reversed(_files(os.path.join(dump_dir, p, "text", "db"), ".loc")):
                try:
                    self.loc.update(read_loc(open(long_path(f), "rb").read()))
                except Exception as e:  # noqa
                    self.errors.append("%s: %s" % (f, e))

    def files(self, table):
        seen, out = set(), []
        for p in self.packs:
            for f in _files(os.path.join(self.dump, p, "db", table)):
                rel = os.path.basename(f)
                if rel in seen:
                    continue   # same path in a pack with higher priority: replaced
                seen.add(rel)
                out.append(f)
        return out

    def rows(self, table):
        """All rows of a table after merging. A table name without the _tables suffix is allowed."""
        if not table.endswith("_tables"):
            table += "_tables"
        if table in self._cache:
            return self._cache[table]
        keyed, out = {}, []
        for f in self.files(table):
            try:
                v, rows = read_table(open(long_path(f), "rb").read(), table, self.schema)
            except Exception as e:  # noqa
                self.errors.append(str(e))
                continue
            kf = key_fields(table, v, self.schema)
            for r in rows:
                k = tuple(r.get(n) for n in kf) if kf else None
                if k is None or k == ():
                    out.append(r)
                elif k not in keyed:
                    keyed[k] = r
                    out.append(r)
        self._cache[table] = out
        return out

    def index(self, table, key="key"):
        return {r[key]: r for r in self.rows(table)}

    def group(self, table, key):
        g = {}
        for r in self.rows(table):
            g.setdefault(r[key], []).append(r)
        return g

    def text(self, k, default=None):
        return self.loc.get(k, default)
