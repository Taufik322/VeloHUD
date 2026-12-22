/* Minimal offline QR Code (Byte mode, ECC Level M, Versions 1-6) SVG generator */
(function (global) {
  "use strict";

  const GF_EXP = new Uint8Array(512);
  const GF_LOG = new Uint8Array(256);
  for (let i = 0, x = 1; i < 255; i++) {
    GF_EXP[i] = x;
    GF_LOG[x] = i;
    x <<= 1;
    if (x & 256) x ^= 0x11d;
  }
  for (let i = 255; i < 512; i++) GF_EXP[i] = GF_EXP[i - 255];

  function gfMul(a, b) {
    return a === 0 || b === 0 ? 0 : GF_EXP[GF_LOG[a] + GF_LOG[b]];
  }

  function rsGenPoly(ecLen) {
    let p = [1];
    for (let i = 0; i < ecLen; i++) {
      const next = new Array(p.length + 1).fill(0);
      const factor = GF_EXP[i];
      for (let j = 0; j < p.length; j++) {
        next[j] ^= p[j];
        next[j + 1] ^= gfMul(p[j], factor);
      }
      p = next;
    }
    return p;
  }

  function rsEncode(data, ecLen) {
    const gen = rsGenPoly(ecLen);
    const out = new Uint8Array(ecLen);
    for (let i = 0; i < data.length; i++) {
      const factor = data[i] ^ out[0];
      out.copyWithin(0, 1);
      out[ecLen - 1] = 0;
      if (factor !== 0) {
        for (let j = 0; j < ecLen; j++) out[j] ^= gfMul(gen[j + 1], factor);
      }
    }
    return out;
  }

  // Version 1..6, ECC Level M: [totalCodewords, ecPerBlock, blocks, alignPos]
  const VER_M = [
    null,
    [26, 10, 1, []],
    [44, 16, 1, [6, 18]],
    [70, 26, 1, [6, 22]],
    [100, 18, 2, [6, 26]],
    [134, 24, 2, [6, 30]],
    [172, 16, 4, [6, 34]],
  ];

  function encodeMatrix(text) {
    const bytes = new TextEncoder().encode(String(text || ""));
    let ver = 1;
    for (; ver < VER_M.length; ver++) {
      const [tot, ec, blk] = VER_M[ver];
      const dataCap = tot - ec * blk;
      if (bytes.length + 2 <= dataCap) break;
    }
    if (ver >= VER_M.length) ver = VER_M.length - 1;

    const [totCW, ecPerBlk, numBlk, alignPos] = VER_M[ver];
    const dataCW = totCW - ecPerBlk * numBlk;

    // Bit stream: 0100 (byte mode) + 8-bit length + bytes + terminator + pad
    const bits = [];
    const pushBits = (val, n) => {
      for (let i = n - 1; i >= 0; i--) bits.push((val >> i) & 1);
    };
    pushBits(0b0100, 4);
    pushBits(bytes.length, 8);
    for (let i = 0; i < bytes.length; i++) pushBits(bytes[i], 8);
    const maxBits = dataCW * 8;
    pushBits(0, Math.min(4, maxBits - bits.length));
    while (bits.length % 8 !== 0) bits.push(0);
    const cw = new Uint8Array(dataCW);
    let idx = 0;
    for (let i = 0; i < bits.length; i += 8) {
      let b = 0;
      for (let j = 0; j < 8; j++) b = (b << 1) | bits[i + j];
      cw[idx++] = b;
    }
    for (let p = 0; idx < dataCW; p++) cw[idx++] = p & 1 ? 0x11 : 0xec;

    // Split into blocks & interleave data + EC
    const blkSize = Math.floor(dataCW / numBlk);
    const dBlocks = [];
    const eBlocks = [];
    for (let b = 0; b < numBlk; b++) {
      const slice = cw.subarray(b * blkSize, (b + 1) * blkSize);
      dBlocks.push(slice);
      eBlocks.push(rsEncode(slice, ecPerBlk));
    }
    const stream = [];
    for (let i = 0; i < blkSize; i++) {
      for (let b = 0; b < numBlk; b++) stream.push(dBlocks[b][i]);
    }
    for (let i = 0; i < ecPerBlk; i++) {
      for (let b = 0; b < numBlk; b++) stream.push(eBlocks[b][i]);
    }

    const size = ver * 4 + 17;
    const mat = Array.from({ length: size }, () => new Uint8Array(size));
    const func = Array.from({ length: size }, () => new Uint8Array(size));

    const setMod = (r, c, v, isFunc) => {
      if (r < 0 || c < 0 || r >= size || c >= size) return;
      mat[r][c] = v ? 1 : 0;
      if (isFunc) func[r][c] = 1;
    };

    const drawFinder = (r0, c0) => {
      for (let dr = -1; dr <= 7; dr++) {
        for (let dc = -1; dc <= 7; dc++) {
          const r = r0 + dr, c = c0 + dc;
          if (r < 0 || c < 0 || r >= size || c >= size) continue;
          const on =
            (dr >= 0 && dr <= 6 && (dc === 0 || dc === 6)) ||
            (dc >= 0 && dc <= 6 && (dr === 0 || dr === 6)) ||
            (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4);
          setMod(r, c, on, true);
        }
      }
    };
    drawFinder(0, 0);
    drawFinder(0, size - 7);
    drawFinder(size - 7, 0);

    // Timing patterns
    for (let i = 8; i < size - 8; i++) {
      setMod(6, i, (i & 1) === 0, true);
      setMod(i, 6, (i & 1) === 0, true);
    }

    // Alignment patterns
    for (const r0 of alignPos) {
      for (const c0 of alignPos) {
        if (func[r0][c0]) continue;
        for (let dr = -2; dr <= 2; dr++) {
          for (let dc = -2; dc <= 2; dc++) {
            const on = Math.max(Math.abs(dr), Math.abs(dc)) !== 1;
            setMod(r0 + dr, c0 + dc, on, true);
          }
        }
      }
    }

    // Reserve format info + dark module
    for (let i = 0; i < 9; i++) {
      if (i !== 6) {
        func[8][i] = 1;
        func[i][8] = 1;
      }
    }
    for (let i = size - 8; i < size; i++) {
      func[8][i] = 1;
      func[i][8] = 1;
    }
    setMod(size - 8, 8, 1, true);

    // Place data bits in zigzag
    let bitIdx = 0;
    const totalBits = stream.length * 8;
    for (let right = size - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      const upward = (((size - 1 - right) >> 1) & 1) === 0;
      for (let step = 0; step < size; step++) {
        const r = upward ? size - 1 - step : step;
        for (let k = 0; k < 2; k++) {
          const c = right - k;
          if (!func[r][c]) {
            const bit = bitIdx < totalBits ? (stream[bitIdx >> 3] >> (7 - (bitIdx & 7))) & 1 : 0;
            // Apply mask 0: (r + c) % 2 === 0
            mat[r][c] = bit ^ (((r + c) & 1) === 0 ? 1 : 0);
            bitIdx++;
          }
        }
      }
    }

    // Format bits for ECC Level M (00) + Mask 0 (000) -> 0b00000 -> BCH(15,5) XOR 0x5412 = 0x5412
    const fmt = 0x5412;
    for (let i = 0; i <= 5; i++) setMod(8, i, (fmt >> (14 - i)) & 1, true);
    setMod(8, 7, (fmt >> 8) & 1, true);
    setMod(8, 8, (fmt >> 7) & 1, true);
    setMod(7, 8, (fmt >> 6) & 1, true);
    for (let i = 9; i < 15; i++) setMod(14 - i, 8, (fmt >> (14 - i)) & 1, true);
    for (let i = 0; i < 8; i++) setMod(8, size - 1 - i, (fmt >> i) & 1, true);
    for (let i = 8; i < 15; i++) setMod(size - 15 + i, 8, (fmt >> i) & 1, true);

    return mat;
  }

  function toSvg(text, opts) {
    const o = opts || {};
    const fg = o.fg || "#0e1015";
    const bg = o.bg || "#ffffff";
    const pad = o.pad != null ? o.pad : 3;
    const mat = encodeMatrix(text);
    const n = mat.length;
    const total = n + pad * 2;
    let d = "";
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) {
        if (mat[r][c]) d += `M${c + pad},${r + pad}h1v1h-1z`;
      }
    }
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${total} ${total}" shape-rendering="crispEdges"><rect width="${total}" height="${total}" fill="${bg}"/><path d="${d}" fill="${fg}"/></svg>`;
  }

  function toDataUrl(text, opts) {
    return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(toSvg(text, opts));
  }

  global.VeloQR = { encodeMatrix, toSvg, toDataUrl };
})(typeof window !== "undefined" ? window : globalThis);
