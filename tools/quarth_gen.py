#!/usr/bin/env python3
"""Quarth (Game Boy) formation generator, a Python model of the ROM code.

Tables are read from the ROM at run time (the ROM is not in the repo, and the
derived data must stay private):  python quarth_gen.py <Quarth.gb> [c402 c409 c40a]

Model of (bank 1 addresses):
  0x10a4 RNG, 0x189c pick table, 0x18ac widths, 0x6bd4 piece script table,
  0x17e5 spawn call, 0x1783 builder, 0x18c0 collision test.
Only the random mode (c41f == 0, the mode of the captured samples) is modelled
(Gen.spawn_call). The fixed-record stages (c41f 1-9) are documented in
block-patterns.md but not implemented here.
First-call state for 'start delay' d frames (idle before the first START):
c402=124+d, (c409,c40a) from the ROM run; d=0 -> (227,49).
"""
import sys

RING = 0xDC00  # shadow map: 32 rows x 32 bytes; +0..15 tile code, +16..31 attribute


class Gen:
    def __init__(self, rom, c402=0, c409=0, c40a=0):
        self.rom = rom
        self.ring = bytearray(0x400)          # dc00..dfff
        self.c402, self.c409, self.c40a = c402, c409, c40a
        self.c5a0 = 0                          # 16 bit scroll pixels (c5a0 | c5a1<<8)
        self.c650 = 0                          # pieces placed
        self.c652 = 0                          # saved cursor (absolute address)
        self.c654 = 0                          # pieces left in this formation
        self.c655 = 0
        self.c683 = 0
        self.c5a8 = 0                          # delay (scroll steps) after a formation
        self.pick = rom[0x189C:0x189C + 16]
        self.width = rom[0x18AC:0x18AC + 10]
        self.ptr = [rom[0x6BD4 + 2 * i] | rom[0x6BD5 + 2 * i] << 8 for i in range(11)]
        self.log = []

    # ---- RNG -------------------------------------------------------------
    def rng(self):
        a = (self.c402 + self.c409) & 0xFF
        a = ((a << 4) | (a >> 4)) & 0xFF                  # swap
        a = ((a >> 1) | (a << 7)) & 0xFF                  # rrca
        a = (a + 1) & 0xFF
        self.c409 = a
        self.c40a = (self.c40a + a) & 0xFF
        return self.c40a

    def rng_alt(self):                                    # 0x0f8b, when c5a1 bit0
        self.c409 = (self.c409 * 5 + self.c402) & 0xFF
        return self.c409

    # ---- ring helpers ----------------------------------------------------
    def cell_addr(self, row, col):
        return ((row & 31) << 5) + col

    def row_addr(self, c410, e, d=0):                     # 0x17c7
        return RING + (((c410 >> 3) + e) & 0x1F) * 32 + d

    # ---- piece script walk (0x1783 place / 0x18c0 test) ------------------
    def place(self, hl, piece):
        self.c650 = (self.c650 + 1) & 0xFF
        self.walk_rom(hl, piece, True)

    def collide(self, hl, piece):
        return self.walk_rom(hl, piece, False)

    def walk_rom(self, hl, piece, place):
        """Literal transcription of 0x17a4 / 0x18da (sticky delta B)."""
        rom = self.rom
        de = self.ptr[piece & 15]
        hl = (hl + 0xFF00 + ((-rom[de]) & 0xFF)) & 0xFFFF
        while True:
            b = rom[de]                                   # 17a4
            if b == 0:
                return False
            de += 1
            while True:
                a = rom[de]                               # 17a9
                if a & 0x80 == 0:
                    break                                 # back to 17a4: new B
                de += 1
                lo = (hl & 0xFF) + b
                carry = lo >> 8
                lo &= 0xFF
                if not place and lo & 0x10:
                    return True
                hi = (((hl >> 8) + carry) & 3) | 0xDC
                hl = hi << 8 | lo
                off = hl - RING
                if place:
                    self.ring[off] = a & 0x7F
                    self.ring[off | 0x10] = rom[de]
                elif self.ring[off]:
                    return True
                de += 1

    # ---- 0x17e5: one spawn call (random mode) ----------------------------
    def spawn_call(self, c402=None, c5a0=None):
        if c402 is not None:
            self.c402 = c402 & 0xFF
        if c5a0 is not None:
            self.c5a0 = c5a0 & 0xFFFF
        c410 = (-self.c5a0) & 0xFF
        c5a1 = self.c5a0 >> 8
        self.c655 = ((((c5a1 << 1) | ((self.c5a0 >> 7) & 1)) & 7) + 8)
        if self.c683 == 0 or self.c654 == 0:
            self.c654 = self.c655
            self.c652 = self.row_addr(c410, 0x11, 0)
            self.c683 = 0x58
        hl = self.c652
        for _ in range(8):
            r = self.rng_alt() if c5a1 & 1 else self.rng()
            piece = self.pick[r & 15]
            if not self.collide(hl, piece):
                self.place(hl, piece)
                self.c654 -= 1
                if self.c654 == 0:
                    self.c5a8 = (self.c655 * 8) & 0xFF
                    return True                           # formation finished
                hl += self.width[piece - 1] - 1
            hl += 1
            if hl & 0x10:                                 # col 16: next row
                hl = ((hl & 0xFF00) | (hl & 0xE0)) + 0x20
        self.c652 = hl
        return False

    # ---- output -----------------------------------------------------------
    def rows(self, first, n, cols=14, attr=False):
        out = []
        for r in range(first, first + n):
            base = (r & 31) * 32
            seg = self.ring[base + (16 if attr else 0):][:cols]
            out.append(''.join('#' if v else '.' for v in seg) if not attr else bytes(seg).hex())
        return out


def formation(rom, c402, c409, c40a, c5a0=2, max_calls=200, step=1):
    """Run stage-0 spawn calls until one formation is complete.
    c402 advances by `step` per call (ROM: per scroll pixel step, ~1 frame
    early in the game, ~28 later). Returns (Gen, first_ring_row, last_ring_row)."""
    g = Gen(rom, c402, c409, c40a)
    g.c5a0 = c5a0
    first = None
    for i in range(max_calls):
        g.spawn_call(c402 + i * step, c5a0 + i)
        if first is None:
            first = ((-(c5a0)) & 0xFF) >> 3
            first = (first + 0x11) & 31
        if g.c654 == 0:
            break
    return g, first


def write_order(g, first, cols=14):
    """Rows as the sample file lists them: last (lowest on screen) ring row of
    the formation first, up to the first. Ring row order is `first` ascending."""
    rows = g.rows(first, 12, cols)
    last = max(i for i, r in enumerate(rows) if '#' in r)
    return rows[:last + 1][::-1]


if __name__ == '__main__':
    # usage: quarth_gen.py <rom> [c402 c409 c40a]   (first call state; default = start delay 0)
    rom = open(sys.argv[1], 'rb').read()
    a = [int(x, 0) for x in sys.argv[2:5]] or [124, 227, 49]
    g, first = formation(rom, *a)
    print(chr(10).join(write_order(g, first)))
