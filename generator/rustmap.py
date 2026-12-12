"""Minimal writer/reader for Rust's WorldSerialization (.map) format.

File layout (same as Facepunch WorldSerialization / RustEdit):
    uint32  version   (little-endian)
    int64   timestamp (little-endian, unix ms)
    LZ4Stream (lz4net chunk format) containing protobuf `WorldData`:
        uint32  size     = 1
        MapData maps     = 2 (repeated)  { string name = 1; bytes data = 2; }
        PrefabData prefabs = 3 (repeated)
        PathData   paths   = 4 (repeated)
"""
import struct
import time

import lz4.block

WORLD_VERSION = 9
CHUNK = 1 << 20  # lz4net default block size (1 MiB)


# ---------------- protobuf helpers ----------------
def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _key(field: int, wire: int) -> bytes:
    return _varint((field << 3) | wire)


def _ld(field: int, payload: bytes) -> bytes:
    return _key(field, 2) + _varint(len(payload)) + payload


def _f32(field: int, v: float) -> bytes:
    return _key(field, 5) + struct.pack("<f", v)


def vector(x, y, z) -> bytes:
    return _f32(1, x) + _f32(2, y) + _f32(3, z)


def map_data(name: str, data: bytes) -> bytes:
    return _ld(1, name.encode()) + _ld(2, data)


def prefab_data(category: str, pid: int, pos, rot, scale) -> bytes:
    return (_ld(1, category.encode()) + _key(2, 0) + _varint(pid)
            + _ld(3, vector(*pos)) + _ld(4, vector(*rot)) + _ld(5, vector(*scale)))


def world_data(size: int, maps: dict, prefabs=()) -> bytes:
    buf = bytearray(_key(1, 0) + _varint(size))
    for name, data in maps.items():
        buf += _ld(2, map_data(name, data))
    for p in prefabs:
        buf += _ld(3, p)
    return bytes(buf)


# ---------------- lz4net LZ4Stream chunk format ----------------
def lz4stream_compress(raw: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(raw), CHUNK):
        block = raw[i:i + CHUNK]
        comp = lz4.block.compress(block, store_size=False)
        if len(comp) < len(block):
            out += _varint(1) + _varint(len(block)) + _varint(len(comp)) + comp
        else:  # store uncompressed
            out += _varint(0) + _varint(len(block)) + block
    return bytes(out)


def _read_varint(b: bytes, i: int):
    shift = n = 0
    while True:
        c = b[i]
        i += 1
        n |= (c & 0x7F) << shift
        shift += 7
        if not c & 0x80:
            return n, i


def lz4stream_decompress(data: bytes) -> bytes:
    out = bytearray()
    i = 0
    while i < len(data):
        flags, i = _read_varint(data, i)
        orig, i = _read_varint(data, i)
        if flags & 1:
            clen, i = _read_varint(data, i)
            out += lz4.block.decompress(data[i:i + clen], uncompressed_size=orig)
            i += clen
        else:
            out += data[i:i + orig]
            i += orig
    return bytes(out)


def save(path: str, size: int, maps: dict, prefabs=()):
    raw = world_data(size, maps, prefabs)
    with open(path, "wb") as f:
        f.write(struct.pack("<I", WORLD_VERSION))
        f.write(struct.pack("<q", int(time.time() * 1000)))
        f.write(lz4stream_compress(raw))


def load(path: str):
    """Parse a .map back into (version, size, {name: bytes}, prefab_count)."""
    with open(path, "rb") as f:
        blob = f.read()
    version = struct.unpack_from("<I", blob, 0)[0]
    raw = lz4stream_decompress(blob[12:])
    size, maps, prefabs, i = 0, {}, 0, 0
    while i < len(raw):
        key, i = _read_varint(raw, i)
        field, wire = key >> 3, key & 7
        if wire == 0:
            val, i = _read_varint(raw, i)
            if field == 1:
                size = val
        elif wire == 2:
            ln, i = _read_varint(raw, i)
            payload = raw[i:i + ln]
            i += ln
            if field == 2:
                j, name, data = 0, None, None
                while j < len(payload):
                    k, j = _read_varint(payload, j)
                    l2, j = _read_varint(payload, j)
                    if k >> 3 == 1:
                        name = payload[j:j + l2].decode()
                    else:
                        data = payload[j:j + l2]
                    j += l2
                maps[name] = data
            elif field == 3:
                prefabs += 1
        else:
            raise ValueError(f"unexpected wire type {wire}")
    return version, size, maps, prefabs
