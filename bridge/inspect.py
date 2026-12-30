"""Bounded bitstream evidence, independent of ffprobe's profile and oadec.

ETSI TS 102 366 Annex H defines the container. TS 103 420 defines the
spatial payloads. We inspect structure only, without interpreting payloads.
"""

from collections import Counter


class Bits:
    def __init__(self, data, pos=0):
        self.data = data
        self.pos = pos
        self.end = len(data)

    def read(self, width=1):
        start = self.pos
        self.skip(width)
        return int(self.data[start:self.pos], 2)

    def skip(self, width):
        self.pos += width
        if self.pos > self.end:
            raise ValueError("field exceeds container")

    def variable(self, width):
        value = 0
        for _ in range(16):
            value += self.read(width)
            if not self.read():
                return value
            value = (value + 1) << width
        raise ValueError("excessive continuation")

    def escaped(self, width):
        value = self.read(width)
        return value + self.variable(width) if value == (1 << width) - 1 else value


def payloads(bits, start):
    """Read an EMDF directory after sync, stopping at the ID 0 terminator."""
    reader = Bits(bits, start)
    size = reader.read(16)
    limit = reader.pos + 8 * size
    if limit > reader.end:
        raise ValueError("incomplete container")
    reader.end = limit
    if reader.escaped(2) != 0:
        raise ValueError("unrecognized EMDF version")
    reader.escaped(3)  # key_id
    ids = set()
    while (identifier := reader.escaped(5)):
        offset = reader.read()
        if offset:
            reader.skip(12)
        if reader.read():
            reader.variable(11)  # duration
        if reader.read():
            reader.variable(2)  # group
        if reader.read():
            reader.skip(8)
        if not reader.read():  # retain unknown payloads
            aligned = not offset and reader.read()
            if aligned:
                reader.skip(2)
            if offset or aligned:
                reader.skip(7)
        length = reader.variable(8)
        reader.skip(8 * length)
        if length:
            ids.add(identifier)
    return ids


def spatial_ids(frame):
    # Skip fields can start at any bit. A sync pattern alone also occurs
    # inside unrelated coded data. Require both IDs in one bounded directory.
    bits = f"{int.from_bytes(frame, 'big'):0{len(frame)*8}b}"
    pos = 0
    while (pos := bits.find("0101100000111000", pos)) >= 0:  # 0x5838
        pos += 16
        try:
            ids = payloads(bits, pos)
        except ValueError:
            continue
        if {11, 14} <= ids:
            return ids
    return set()


def evidence(codec, data):
    """Count complete units in a packet prefix. Absence is inconclusive."""
    offset = units = hits = major = 0
    fields = Counter()
    while offset + 6 <= len(data):
        head = data[offset:offset+6]
        if codec == "eac3":
            if head[:2] != b"\x0b\x77" or not 11 <= head[5] >> 3 <= 16:
                break
            size = 2 * (1 + (int.from_bytes(head[2:4], "big") & 0x7ff))
        elif codec == "truehd":
            size = 2 * (int.from_bytes(head[:2], "big") & 0xfff)
        else:
            raise ValueError("Only E-AC-3 and TrueHD have a spatial probe")
        if size < 6 or offset + size > len(data):
            break
        frame = data[offset:offset+size]
        if codec == "eac3":
            ids = spatial_ids(frame)
            if ids:
                hits += 1
                fields.update(ids)
        elif len(frame) >= 32 and frame[4:8] == bytes.fromhex("f8726fba"):
            major += 1
            # Four substreams and the high spatial bit in substream_info.
            if frame[20] >> 4 == 4 and frame[21] & 128:
                hits += 1
        units += 1
        offset += size
    results = {"complete_units": units, "unparsed_bytes": len(data) - offset,
               "spatial_markers": hits, "status": "candidate" if hits else "inconclusive"}
    if codec == "eac3":
        results.update(marker="EMDF with OAMD (11) and JOC (14)",
                       payload_frames=dict(sorted(fields.items())))
    else:
        results.update(marker="4 substreams and spatial presentation bit", major_syncs=major)
    return results
