// An animated GIF from the sprite's frames, written here (no library): one global palette
// of the frames' colours (index 0 transparent), each frame with its own delay, looping.
// Pixel art rarely has more than 255 colours; when it does, colours are rounded to fewer
// bits until they fit.

export function encode(frames, delaysMs, scale = 1) {
  const w0 = frames[0].width, h0 = frames[0].height, w = w0 * scale, h = h0 * scale;
  // the palette
  let shift = 0, table;
  for (;;) {
    table = new Map();
    for (const f of frames) for (let i = 0; i < f.data.length; i += 4) {
      if (f.data[i + 3] < 128) continue;
      const k = key(f.data, i, shift);
      if (!table.has(k)) table.set(k, table.size + 1);
      if (table.size > 255) break;
    }
    if (table.size <= 255) break;
    shift++;
  }
  const bits = Math.max(2, Math.ceil(Math.log2(table.size + 1)));
  const size = 1 << bits;
  const out = [];
  const byte = (b) => out.push(b & 255);
  const word = (v) => { byte(v); byte(v >> 8); };
  const text = (t) => [...t].forEach((c) => byte(c.charCodeAt(0)));
  text("GIF89a"); word(w); word(h);
  byte(0x80 | ((bits - 1) << 4) | (bits - 1)); byte(0); byte(0);
  const colours = new Array(size * 3).fill(0);
  for (const [k, idx] of table) {
    const [r, g, b] = unkey(k, shift);
    colours[idx * 3] = r; colours[idx * 3 + 1] = g; colours[idx * 3 + 2] = b;
  }
  colours.forEach(byte);
  // loop forever
  byte(0x21); byte(0xff); byte(11); text("NETSCAPE2.0"); byte(3); byte(1); word(0); byte(0);
  frames.forEach((f, n) => {
    byte(0x21); byte(0xf9); byte(4); byte(0b00001001); word(Math.round((delaysMs[n] ?? 100) / 10)); byte(0); byte(0);
    byte(0x2c); word(0); word(0); word(w); word(h); byte(0);
    const px = new Uint8Array(w * h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = (Math.floor(y / scale) * w0 + Math.floor(x / scale)) * 4;
      px[y * w + x] = f.data[i + 3] < 128 ? 0 : table.get(key(f.data, i, shift));
    }
    lzw(px, bits, byte);
  });
  byte(0x3b);
  return new Blob([new Uint8Array(out)], { type: "image/gif" });
}

const key = (d, i, shift) => ((d[i] >> shift) << 16) | ((d[i + 1] >> shift) << 8) | (d[i + 2] >> shift);
function unkey(k, shift) {
  const up = (v) => (shift ? (v << shift) | ((1 << shift) >> 1) : v);
  return [up((k >> 16) & 255), up((k >> 8) & 255), up(k & 255)];
}

// GIF's variable-width LZW, packed into sub-blocks of up to 255 bytes.
function lzw(pixels, minBits, byte) {
  byte(minBits);
  const clear = 1 << minBits, end = clear + 1;
  let width = minBits + 1, next = end + 1, dict = new Map();
  const block = [];
  let acc = 0, accBits = 0;
  const emit = (code) => {
    acc |= code << accBits;
    accBits += width;
    while (accBits >= 8) {
      block.push(acc & 255);
      acc >>= 8;
      accBits -= 8;
      if (block.length === 255) { byte(255); block.forEach(byte); block.length = 0; }
    }
  };
  emit(clear);
  let prefix = pixels[0];
  for (let i = 1; i < pixels.length; i++) {
    const k = pixels[i], id = prefix * 4096 + k;
    const found = dict.get(id);
    if (found !== undefined) { prefix = found; continue; }
    emit(prefix);
    if (next < 4096) {
      dict.set(id, next++);
      if (next > (1 << width) && width < 12) width++;
    } else {
      emit(clear);
      dict = new Map(); next = end + 1; width = minBits + 1;
    }
    prefix = k;
  }
  emit(prefix);
  emit(end);
  if (accBits > 0) block.push(acc & 255);
  if (block.length) { byte(block.length); block.forEach(byte); }
  byte(0);
}
