"""Generates CHarth/Sprites.h: the 6x6 sprites and the biomechanical hive autotile (WALL, WALLIDX).
Run from anywhere: python tools/sprites.py. Also writes art/sprites.png and art/hive.png (previews).
Palette indices must match the Col enum and gfx_setPalette in CHarth.ino (PAL below, same order)."""
import os, json
from PIL import Image
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# The palette (12-bit on the panel: every channel a multiple of 17). Same order as enum Col.
PAL = [(0, 0, 0), (0, 0, 34), (17, 17, 68), (34, 51, 102),            # K0 black, K1 deep, K2 rib, K3 hull
       (51, 68, 85), (102, 119, 119), (170, 170, 136), (238, 238, 204),   # BN1..BN4 bone: groove, body, crest, sheen
       (0, 85, 34), (51, 204, 85), (153, 238, 0),                         # G1 dim phosphor, G2 phosphor, ACID
       (255, 153, 0), (255, 119, 187), (238, 34, 17), (102, 0, 0),           # AM1 amber, AM0 pink (the clear), R1 alarm, R0
       (187, 255, 204)]                                                   # TXT pale phosphor
K0, K1, K2, K3, BN1, BN2, BN3, BN4, G1, G2, ACID, AM1, AM0, R1, R0, TXT = range(16)
IDX = {'.': 255, '0': K0, '1': K1, '2': K2, '3': K3, 'b': BN1, 'm': BN2, 'l': BN3, 'w': BN4,
       'g': G1, 'G': G2, 'x': ACID, 'A': AM1, 'a': AM0, 'R': R1, 'r': R0, 't': TXT}
SPR = {
 # the shot: an acid pod, glowing, with a dark core
 "SHOT":  [".gxxg.", "gxttxg", "xtxGxx", "xxGgGx", "gxGgxg", ".gxxg."],
 # the ship: a stubby utility shuttle, amber cockpit, bone hull, engine glow
 "SHIP0": ["..ll..", ".lAAl.", ".wllm.", "lwllmb", "m.33.b", "..AA.."],
 "SHIP1": ["..ll..", ".lAAl.", ".wllm.", "lwllmb", "m.33.b", "..RR.."],
 # acid blood: a hiss, a splash, drips
 "EXP0":  ["......", ".gxxg.", ".xttx.", ".xttx.", ".gxxg.", "......"],
 "EXP1":  ["x.gg.x", ".xtxx.", "gtxxxg", "gxxGxg", ".xGxx.", "x.gg.x"],
 "EXP2":  ["G....g", "..gg..", ".g..g.", ".g..G.", "..gg..", "g....G"],
 "MUZ0":  ["..AA..", ".AttA.", "AttttA", "..tt..", "......", "......"],
 "MUZ1":  ["......", "..aa..", ".AttA.", "..aa..", "......", "......"],
 "MUZ2":  ["......", "......", "..tt..", "......", "......", "......"],
}

def tile(m, dg, v):
    """One 6x6 hive cell. m: solid neighbours U,R,D,L = 1,2,4,8; dg: solid diagonals UR,DR,DL,UL = 1,2,4,8;
    v: variant 0..3. Touching cells join into one ribbed tube: an outline and a lit/shaded wall only on open
    sides, ribs across the tube's length (vertebrae on stems, ribs along bars), sheen where a rib meets the
    lit wall, and a dark one-pixel seam on the joined right/bottom edge so every cell still reads as a block."""
    U, R, D, L = [bool(m & b) for b in (1, 2, 4, 8)]
    vert = (U + D) >= (L + R)                       # the tube runs up/down: ribs across it, horizontal
    t = [[0] * 6 for _ in range(6)]
    for y in range(6):
        for x in range(6):
            d = 9; side = None
            for open_, dd, s in ((not U, y, 'u'), (not D, 5 - y, 'd'), (not L, x, 'l'), (not R, 5 - x, 'r')):
                if open_ and dd < d: d = dd; side = s
            for a, b, bit, cx, cy, s in ((U, R, 1, 5 - x, y, 'r'), (D, R, 2, 5 - x, 5 - y, 'd'),
                                          (D, L, 4, x, 5 - y, 'd'), (U, L, 8, x, y, 'u')):
                if a and b and not (dg & bit):
                    dd = max(cx, cy)
                    if dd < d: d = dd; side = s
            c = y if vert else x                     # along the tube: two vertebrae a cell, 5 is the seam
            if d == 0:                               # the dark rim; a rib's crest knuckles out through it
                t[y][x] = BN1 if c in (0, 3) and side in (('l', 'r') if vert else ('u', 'd')) else K3
                continue
            if c == 2 and d == 1:                    # grooves cut deep at the walls: segmented, vertebral
                t[y][x] = K3
                continue
            r = (2, 1, 0, 2, 1, 0)[c]                # crest, body, groove, crest, body, (seam)
            if d == 1: r += 1 if side in 'ul' else -1
            elif d == 2 and side in 'dr': r -= 1     # the shaded side is wider: a round tube
            t[y][x] = (K3, BN1, BN2, BN3, BN4)[max(-1, min(3, r)) + 1]
    for i in range(6):                               # a dark seam where this cell meets the next: cells stay cells
        if R: t[i][5] = K2
        if D: t[5][i] = K2
    # wet pores: a dark socket with a glint of acid in a deep interior cell
    if m == 15 and dg == 15 and v == 0:
        t[2][3] = K2; t[3][2] = K2; t[3][3] = K1; t[2][2] = G1
    return t

def wall():
    uniq = {}; idx = [0] * 1024
    for m in range(16):
        U, R, D, L = [(m >> i) & 1 for i in range(4)]
        rel = (1 if U and R else 0) | (2 if D and R else 0) | (4 if D and L else 0) | (8 if U and L else 0)
        for dg in range(16):
            for v in range(4):
                k = tuple(sum(tile(m, (dg & rel) | (15 & ~rel), v), []))
                if k not in uniq: uniq[k] = len(uniq)
                idx[(m * 16 + dg) * 4 + v] = uniq[k]
    return sorted(uniq, key=uniq.get), idx

out = ["// GENERATED by tools/sprites.py: never edit by hand. 6x6 sprites and the hive autotile.",
       "// One byte a pixel: a game palette index (enum Col), 255 transparent.", "#pragma once", "#include <stdint.h>", ""]
for name, rows in SPR.items():
    assert len(rows) == 6 and all(len(r) == 6 for r in rows), name
    out.append("static const uint8_t %s[36] = { %s };" % (name, ", ".join(str(IDX[c]) for r in rows for c in r)))
tiles, idx = wall()
out.append("")
out.append("// Hive autotile: neighbour mask U,R,D,L = 1,2,4,8; diagonals UR,DR,DL,UL = 1,2,4,8; v = (x*3+y)&3.")
out.append("// WALL[WALLIDX[(m*16+dg)*4+v]]")
out.append("static const uint8_t WALL[%d][36] = {" % len(tiles))
out.append(",\n".join("{" + ",".join(map(str, t)) + "}" for t in tiles))
out.append("};")
out.append("static const uint8_t WALLIDX[1024] = {" + ",".join(map(str, idx)) + "};")
open("CHarth/Sprites.h", "w", newline="").write("\n".join(out) + "\n")
print("tiles:", len(tiles))

# Previews: the sprites at 20x, and a sample formation of hive at 6x.
pix = []
for i, (name, rows) in enumerate(SPR.items()):
    for y, r in enumerate(rows):
        for x, c in enumerate(r):
            if c != '.':
                rr, gg, bb = PAL[IDX[c]]
                pix.append({"x": x + i * 7, "y": y, "color": "#%02X%02X%02X" % (rr, gg, bb)})
json.dump({"width": 7 * len(SPR) - 1, "height": 6, "background": "#000000", "pixel_size": 20, "pixels": pix},
          open("art/sprites.json", "w"))
img = Image.new("RGB", (20 * (7 * len(SPR) - 1), 20 * 6), PAL[0])
for p in pix:
    x, y = 20 * p["x"], 20 * p["y"]
    img.paste(p["color"], (x, y, x + 20, y + 20))
img.save("art/sprites.png")
F = ["############", "#..#####.##.", "#..##....##.", "#........##.", "######...#..", "#....#...#..", "......####.."]
S = lambda r, c: 0 <= r < len(F) and 0 <= c < 12 and F[r][c] == '#'
im = Image.new("RGB", (12 * 6, len(F) * 6), PAL[0])
for r in range(len(F)):
    for c in range(12):
        if S(r, c):
            m = S(r - 1, c) | S(r, c + 1) << 1 | S(r + 1, c) << 2 | S(r, c - 1) << 3
            dg = S(r - 1, c + 1) | S(r + 1, c + 1) << 1 | S(r + 1, c - 1) << 2 | S(r - 1, c - 1) << 3
            t = tiles[idx[(m * 16 + dg) * 4 + ((c * 3 + r) & 3)]]
            for y in range(6):
                for x in range(6): im.putpixel((c * 6 + x, r * 6 + y), PAL[t[y * 6 + x]])
im.resize((im.width * 6, im.height * 6), Image.NEAREST).save("art/hive.png")
