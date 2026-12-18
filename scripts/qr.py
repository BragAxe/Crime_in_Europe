#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Minimal, dependency-free QR Code encoder (byte mode).
Implements the standard QR algorithm: data encoding, Reed-Solomon error
correction over GF(256), function-pattern placement, all 8 data masks with
penalty scoring, and BCH-coded format information.

Public entry point:  make_matrix(text, ecc='M') -> list[list[int]]  (1=dark)
Supports versions 1..10 (enough for URLs up to a few hundred chars at ECC M/L).
Logic follows the canonical (Nayuki, public-domain) reference; rewritten here.
"""

# ---- GF(256) tables (primitive polynomial 0x11D) --------------------------
_EXP = [0]*512
_LOG = [0]*256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i-255]

def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]

def _rs_generator(degree):
    """Divisor polynomial coefficients (excluding leading term), highest power
    at index 0.  Faithful to the canonical reference implementation."""
    result = [0]*degree
    result[degree-1] = 1                 # polynomial "1"
    root = 1                             # alpha^0
    for _ in range(degree):
        for j in range(degree):
            result[j] = _gf_mul(result[j], root)
            if j+1 < degree:
                result[j] ^= result[j+1]
        root = _gf_mul(root, 2)          # advance to next alpha power
    return result

def _rs_encode(data, ndata_ecc):
    divisor = _rs_generator(ndata_ecc)
    res = [0]*ndata_ecc
    for b in data:
        factor = b ^ res[0]
        res = res[1:] + [0]
        for i in range(ndata_ecc):
            res[i] ^= _gf_mul(divisor[i], factor)
    return res

# ---- Version / ECC capacity tables (per spec) -----------------------------
# For each version (1..10) and ECC level: (ec_codewords_per_block,
# num_blocks_group1, data_codewords_group1, num_blocks_group2, data_cw_group2)
# Source: QR Code spec Table 9. Only versions 1..10 included.
_ECC = {
 'L':{1:(7,1,19,0,0),2:(10,1,34,0,0),3:(15,1,55,0,0),4:(20,1,80,0,0),
      5:(26,1,108,0,0),6:(18,2,68,0,0),7:(20,2,78,0,0),8:(24,2,97,0,0),
      9:(30,2,116,0,0),10:(18,2,68,2,69)},
 'M':{1:(10,1,16,0,0),2:(16,1,28,0,0),3:(26,1,44,0,0),4:(18,2,32,0,0),
      5:(24,2,43,0,0),6:(16,4,27,0,0),7:(18,4,31,0,0),8:(22,2,38,2,39),
      9:(22,3,36,2,37),10:(26,4,43,1,44)},
 'Q':{1:(13,1,13,0,0),2:(22,1,22,0,0),3:(18,2,17,0,0),4:(26,2,24,0,0),
      5:(18,2,15,2,16),6:(24,4,19,0,0),7:(18,2,14,4,15),8:(22,4,18,2,19),
      9:(20,4,16,4,17),10:(24,6,19,2,20)},
 'H':{1:(17,1,9,0,0),2:(28,1,16,0,0),3:(22,2,13,0,0),4:(16,4,9,0,0),
      5:(22,2,11,2,12),6:(28,4,15,0,0),7:(26,4,13,1,14),8:(26,4,14,2,15),
      9:(24,4,12,4,13),10:(28,6,15,2,16)},
}
# alignment-pattern centre coordinates per version (2..10)
_ALIGN = {2:[6,18],3:[6,22],4:[6,26],5:[6,30],6:[6,34],
          7:[6,22,38],8:[6,24,42],9:[6,26,46],10:[6,28,50]}

_ECC_FMT_BITS = {'L':0b01,'M':0b00,'Q':0b11,'H':0b10}

def _total_data_codewords(ver, ecc):
    ecpb, n1, d1, n2, d2 = _ECC[ecc][ver]
    return n1*d1 + n2*d2

def _choose_version(nbytes, ecc):
    for ver in range(1, 11):
        # char-count indicator is 8 bits (byte mode) for v1-9, 16 for v10+
        cc = 8 if ver <= 9 else 16
        avail = _total_data_codewords(ver, ecc)*8
        need  = 4 + cc + nbytes*8
        if need <= avail:
            return ver
    raise ValueError("data too long for versions 1..10 at ECC "+ecc)

# ---- bit helpers ----------------------------------------------------------
def _bits(val, n):
    return [(val >> (n-1-i)) & 1 for i in range(n)]

def _encode_data(text, ver, ecc):
    data = text.encode("utf-8")
    cc = 8 if ver <= 9 else 16
    bitbuf = []
    bitbuf += _bits(0b0100, 4)          # byte mode
    bitbuf += _bits(len(data), cc)      # char count
    for b in data:
        bitbuf += _bits(b, 8)
    cap = _total_data_codewords(ver, ecc)*8
    # terminator
    bitbuf += [0]*min(4, cap-len(bitbuf))
    # pad to byte boundary
    if len(bitbuf) % 8:
        bitbuf += [0]*(8-len(bitbuf)%8)
    # pad bytes
    pads = [0xEC, 0x11]; k = 0
    while len(bitbuf) < cap:
        bitbuf += _bits(pads[k % 2], 8); k += 1
    # to codewords
    cw = [int("".join(map(str, bitbuf[i:i+8])), 2) for i in range(0, len(bitbuf), 8)]
    # split into blocks, RS per block, then interleave
    ecpb, n1, d1, n2, d2 = _ECC[ecc][ver]
    blocks = []
    idx = 0
    for _ in range(n1):
        blocks.append(cw[idx:idx+d1]); idx += d1
    for _ in range(n2):
        blocks.append(cw[idx:idx+d2]); idx += d2
    ecblocks = [_rs_encode(b, ecpb) for b in blocks]
    # interleave data
    result = []
    maxd = max(len(b) for b in blocks)
    for i in range(maxd):
        for b in blocks:
            if i < len(b):
                result.append(b[i])
    for i in range(ecpb):
        for eb in ecblocks:
            result.append(eb[i])
    # to bit stream
    out = []
    for b in result:
        out += _bits(b, 8)
    return out

# ---- matrix construction --------------------------------------------------
def _new_matrix(size):
    return [[None]*size for _ in range(size)]

def _place_finder(m, r, c):
    for dr in range(-1, 8):
        for dc in range(-1, 8):
            rr, cc = r+dr, c+dc
            if 0 <= rr < len(m) and 0 <= cc < len(m):
                inside = (0 <= dr <= 6 and 0 <= dc <= 6)
                ring = dr in (0,6) or dc in (0,6)
                core = 2 <= dr <= 4 and 2 <= dc <= 4
                m[rr][cc] = 1 if (inside and (ring or core)) else 0

def _format_coords(size):
    """(row, col) of the 15 format-info bits, index i = bit i (both copies).
    The reference gives these as (x=col, y=row); converted here."""
    first = [(i, 8) for i in range(6)] + [(7, 8), (8, 8), (8, 7)] \
          + [(8, 14-i) for i in range(9, 15)]
    second = [(8, size-1-i) for i in range(8)] + [(size-15+i, 8) for i in range(8, 15)]
    return first, second

def _reserve_format(m):
    size = len(m)
    first, second = _format_coords(size)
    for (r, c) in first + second:
        m[r][c] = 0
    m[size-8][8] = 1   # dark module (fixed)

def _version_bits(ver):
    rem = ver
    for _ in range(12):
        rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
    return (ver << 12) | rem          # 18-bit int

def _place_version(m, ver):
    """Two 6x3 version-info blocks, required for versions >= 7."""
    if ver < 7:
        return
    size = len(m); bits = _version_bits(ver)
    for i in range(18):
        bit = (bits >> i) & 1
        a = size - 11 + i % 3; b = i // 3
        m[b][a] = bit                 # top-right block   (x=a, y=b)
        m[a][b] = bit                 # bottom-left block (x=b, y=a)

def _build_function_patterns(ver):
    size = 21 + 4*(ver-1)
    m = _new_matrix(size)
    # finders
    _place_finder(m, 0, 0)
    _place_finder(m, 0, size-7)
    _place_finder(m, size-7, 0)
    # timing
    for i in range(size):
        if m[6][i] is None: m[6][i] = 1 if i % 2 == 0 else 0
        if m[i][6] is None: m[i][6] = 1 if i % 2 == 0 else 0
    # alignment
    if ver >= 2:
        centres = _ALIGN[ver]
        for r in centres:
            for c in centres:
                # skip if overlapping finder
                if (r < 8 and c < 8) or (r < 8 and c > size-9) or (r > size-9 and c < 8):
                    continue
                for dr in range(-2, 3):
                    for dc in range(-2, 3):
                        ring = max(abs(dr), abs(dc))
                        m[r+dr][c+dc] = 1 if ring != 1 else 0
    # dark module
    m[size-8][8] = 1
    _reserve_format(m)
    _place_version(m, ver)
    return m

def _place_data(m, bits):
    size = len(m)
    idx = 0
    up = True
    col = size-1
    while col > 0:
        if col == 6:
            col -= 1
        rng = range(size-1, -1, -1) if up else range(size)
        for row in rng:
            for c in (col, col-1):
                if m[row][c] is None:
                    m[row][c] = bits[idx] if idx < len(bits) else 0
                    idx += 1
        up = not up
        col -= 2

# ---- masking --------------------------------------------------------------
_MASKS = [
 lambda r,c:(r+c)%2==0,
 lambda r,c:r%2==0,
 lambda r,c:c%3==0,
 lambda r,c:(r+c)%3==0,
 lambda r,c:(r//2+c//3)%2==0,
 lambda r,c:(r*c)%2+(r*c)%3==0,
 lambda r,c:((r*c)%2+(r*c)%3)%2==0,
 lambda r,c:((r+c)%2+(r*c)%3)%2==0,
]

def _is_function(fp, r, c):
    return fp[r][c] is not None

def _apply_mask(m, fp, mask):
    size = len(m)
    out = [row[:] for row in m]
    f = _MASKS[mask]
    for r in range(size):
        for c in range(size):
            if not _is_function(fp, r, c) and f(r, c):
                out[r][c] ^= 1
    return out

def _format_bits(ecc, mask):
    data = (_ECC_FMT_BITS[ecc] << 3) | mask       # 5-bit
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ (0x537 * ((rem >> 9) & 1))
    return ((data << 10) | (rem & 0x3FF)) ^ 0x5412  # 15-bit int

def _getbit(x, i):
    return (x >> i) & 1

def _place_format(m, ecc, mask):
    size = len(m)
    bits = _format_bits(ecc, mask)
    first, second = _format_coords(size)
    for coords in (first, second):     # bit i -> i-th coordinate of each copy
        for i, (r, c) in enumerate(coords):
            m[r][c] = _getbit(bits, i)
    m[size-8][8] = 1   # dark module always dark

def _penalty(m):
    size = len(m); score = 0
    # rule 1: runs >=5 in rows and cols
    for line in (m, list(map(list, zip(*m)))):
        for row in line:
            run = 1
            for i in range(1, size):
                if row[i] == row[i-1]:
                    run += 1
                else:
                    if run >= 5: score += 3 + (run-5)
                    run = 1
            if run >= 5: score += 3 + (run-5)
    # rule 2: 2x2 blocks
    for r in range(size-1):
        for c in range(size-1):
            if m[r][c]==m[r][c+1]==m[r+1][c]==m[r+1][c+1]:
                score += 3
    # rule 3: finder-like pattern 1:1:3:1:1 with 4 light
    pat1 = [1,0,1,1,1,0,1,0,0,0,0]
    pat2 = [0,0,0,0,1,0,1,1,1,0,1]
    for line in (m, list(map(list, zip(*m)))):
        for row in line:
            for i in range(size-10):
                seg = row[i:i+11]
                if seg == pat1 or seg == pat2:
                    score += 40
    # rule 4: dark proportion vs 50%
    dark = sum(sum(row) for row in m)
    total = size*size
    ratio = dark*100.0/total
    score += (int(abs(ratio-50)//5))*10
    return score

def make_matrix(text, ecc='M'):
    nbytes = len(text.encode("utf-8"))
    ver = _choose_version(nbytes, ecc)
    bits = _encode_data(text, ver, ecc)
    fp = _build_function_patterns(ver)
    base = [row[:] for row in fp]
    _place_data(base, bits)
    best = None; best_score = None
    for mask in range(8):
        cand = _apply_mask(base, fp, mask)
        _place_format(cand, ecc, mask)
        s = _penalty(cand)
        if best_score is None or s < best_score:
            best_score = s; best = cand
    # ensure ints
    return [[int(v) if v is not None else 0 for v in row] for row in best], ver

if __name__ == "__main__":
    import sys
    m, ver = make_matrix(sys.argv[1] if len(sys.argv)>1 else "https://example.com", 'M')
    print(f"version {ver}, size {len(m)}x{len(m)}")
    for row in m:
        print("".join("██" if v else "  " for v in row))


# ---- PNG rendering (for embedding in the deck) ----------------------------
def render_png(text, path, ecc='M', scale=16, border=4,
               dark=(27,27,37), light=(255,255,255)):
    """Render the QR for `text` to a crisp PNG. border = quiet-zone modules."""
    from PIL import Image
    m, ver = make_matrix(text, ecc)
    n = len(m)
    size = (n + 2*border) * scale
    img = Image.new("RGB", (size, size), light)
    px = img.load()
    for r in range(n):
        for c in range(n):
            if m[r][c]:
                x0 = (c+border)*scale; y0 = (r+border)*scale
                for dy in range(scale):
                    for dx in range(scale):
                        px[x0+dx, y0+dy] = dark
    img.save(path, "PNG")
    return ver, n
