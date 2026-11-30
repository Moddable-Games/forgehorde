// A WebM file from encoded chunks (WebCodecs): one video track (VP9 or VP8) and an optional
// Opus track, written whole in memory. Kept small on purpose: no cues or seek head (the
// server makes the MP4 copy from it, and players read it front to back), clusters start at
// every video key frame. Element ids and layout from the Matroska / WebM specification.

const enc = new TextEncoder();

// An element's size as an 8-byte EBML number (always 8 bytes: simple, and sizes are known).
function size8(n) {
  const b = new Uint8Array(8);
  b[0] = 0x01;
  let v = n;
  for (let i = 7; i >= 1; i--) { b[i] = v % 256; v = Math.floor(v / 256); }
  return b;
}

function idBytes(id) {
  const out = [];
  for (let v = id; v > 0; v = Math.floor(v / 256)) out.unshift(v % 256);
  return Uint8Array.from(out);
}

function uint(n) {
  const out = [];
  let v = n;
  do { out.unshift(v % 256); v = Math.floor(v / 256); } while (v > 0);
  return Uint8Array.from(out);
}

function float(n) {
  const b = new Uint8Array(8);
  new DataView(b.buffer).setFloat64(0, n);
  return b;
}

// [id, content]: content is bytes, a string, a number (unsigned), {f: float} or a list of
// child elements.
function el(id, content) {
  let body;
  if (content instanceof Uint8Array) body = [content];
  else if (typeof content === "string") body = [enc.encode(content)];
  else if (typeof content === "number") body = [uint(content)];
  else if (content && content.f !== undefined) body = [float(content.f)];
  else body = content.map(([i, c]) => el(i, c)).flat();
  const len = body.reduce((a, b) => a + b.length, 0);
  return [idBytes(id), size8(len), ...body];
}

const join = (parts) => {
  const out = new Uint8Array(parts.reduce((a, b) => a + b.length, 0));
  let at = 0;
  for (const p of parts) { out.set(p, at); at += p.length; }
  return out;
};

// The Opus identification header (RFC 7845), for when the encoder gives none.
export function opusHead(channels, rate, preskip = 312) {
  const b = new Uint8Array(19), d = new DataView(b.buffer);
  b.set(enc.encode("OpusHead"));
  b[8] = 1; b[9] = channels;
  d.setUint16(10, preskip, true);
  d.setUint32(12, rate, true);
  return b;
}

function simpleBlock(track, rel, key, data) {
  const head = new Uint8Array(4);
  head[0] = 0x80 | track;                 // track number as a one-byte EBML number
  new DataView(head.buffer).setInt16(1, rel);
  head[3] = key ? 0x80 : 0;
  return [0xa3, join([head, data])];
}

// video: {codec: "V_VP9", width, height, chunks: [{t (ms), key, data}]}
// audio (optional): {rate, channels, head (OpusHead bytes), chunks: [{t, data}]}
export function write({ video, audio, duration }) {
  const tracks = [[0xae, [[0xd7, 1], [0x73c5, 1], [0x83, 1], [0x86, video.codec],
    [0xe0, [[0xb0, video.width], [0xba, video.height]]]]]];
  if (audio) {
    const preskip = new DataView(audio.head.buffer, audio.head.byteOffset).getUint16(10, true);
    tracks.push([0xae, [[0xd7, 2], [0x73c5, 2], [0x83, 2], [0x86, "A_OPUS"], [0x63a2, audio.head],
      [0x56aa, Math.round((preskip / 48000) * 1e9)], [0x56bb, 80_000_000],
      [0xe1, [[0xb5, { f: audio.rate }], [0x9f, audio.channels]]]]]);
  }
  // every block in time order (video first at the same time), clusters at key frames
  const blocks = [...video.chunks.map((c) => ({ ...c, track: 1 })), ...(audio?.chunks || []).map((c) => ({ ...c, track: 2, key: true }))]
    .sort((a, b) => a.t - b.t || a.track - b.track);
  const clusters = [];
  let cur = null;
  for (const b of blocks) {
    const t = Math.round(b.t);
    if (!cur || (b.track === 1 && b.key) || t - cur.t > 30000) {
      cur = { t, kids: [[0xe7, t]] };
      clusters.push(cur);
    }
    cur.kids.push(simpleBlock(b.track, t - cur.t, b.key, b.data));
  }
  const segment = [
    [0x1549a966, [[0x2ad7b1, 1_000_000], [0x4489, { f: duration }], [0x4d80, "ForgeHorde"], [0x5741, "ForgeHorde Video editor"]]],
    [0x1654ae6b, tracks],
    ...clusters.map((c) => [0x1f43b675, c.kids]),
  ];
  const header = el(0x1a45dfa3, [[0x4286, 1], [0x42f7, 1], [0x42f2, 4], [0x42f3, 8], [0x4282, "webm"], [0x4287, 4], [0x4285, 2]]);
  return new Blob([join([...header, ...el(0x18538067, segment)])], { type: "video/webm" });
}
