"""Replace or add files in a Rome 2 PFH4 pack without RPFM.

Usage: python pack_replace.py <in.pack> <out.pack> <pack path>=<local file> [...]
Example: python pack_replace.py TWAI_Claude_Rome2.pack new.pack "twai\\twai_battle4f.lua=code/twai_battle4f.lua"

PFH4 layout (no flags, pack type 3 = movie): magic, type, pf_count, pf_index_size,
file_count, file_index_size, timestamp (7 x 4 bytes = 28), then the file index
(uint32 size + zero-terminated path per file), then the file data in index order.
Pack paths use backslashes. New entries are kept in sorted order like RPFM does.
"""
import struct
import sys
import time


def read_pack(path):
    d = open(path, "rb").read()
    if d[:4] != b"PFH4":
        raise SystemExit("not a PFH4 pack")
    ptype, pfc, pfs, n, isz, _ts = struct.unpack("<6I", d[4:28])
    if ptype & ~0xF or pfc or pfs:
        raise SystemExit("unsupported pack flags/type %x pf=%d" % (ptype, pfc))
    p, ents = 28, []
    while p < 28 + isz:
        sz, = struct.unpack("<I", d[p:p + 4])
        p += 4
        e = d.index(b"\0", p)
        ents.append((d[p:e], sz))
        p = e + 1
    if len(ents) != n:
        raise SystemExit("index count mismatch")
    off, data = 28 + isz, {}
    for nm, sz in ents:
        data[nm] = d[off:off + sz]
        off += sz
    if off != len(d):
        raise SystemExit("data size mismatch")
    return ptype, [nm for nm, _ in ents], data


def write_pack(path, ptype, names, data):
    idx = b"".join(struct.pack("<I", len(data[nm])) + nm + b"\0" for nm in names)
    hdr = b"PFH4" + struct.pack("<6I", ptype, 0, 0, len(names), len(idx), int(time.time()))
    open(path, "wb").write(hdr + idx + b"".join(data[nm] for nm in names))


def main(argv):
    if len(argv) < 4:
        raise SystemExit(__doc__)
    ptype, names, data = read_pack(argv[1])
    for arg in argv[3:]:
        key, local = arg.split("=", 1)
        nm = key.replace("/", "\\").encode()
        if nm not in data:
            names.append(nm)
            names.sort(key=lambda s: s.lower())
        data[nm] = open(local, "rb").read()
        print("set", key, len(data[nm]), "B")
    write_pack(argv[2], ptype, names, data)
    _, n2, d2 = read_pack(argv[2])
    assert n2 == names and all(d2[k] == data[k] for k in names)
    print("ok", argv[2])


if __name__ == "__main__":
    main(sys.argv)
