// A ZIP archive of files kept as they are (no compression: PNGs are compressed already).
// zip([{ name, data: Uint8Array }]) -> Blob. Names are UTF-8; every date is 1980-01-01.

const TABLE = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    t[n] = c >>> 0;
  }
  return t;
})();

function crc32(bytes) {
  let c = 0xffffffff;
  for (let i = 0; i < bytes.length; i++) c = TABLE[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

const DATE = 0x21;   // 1980-01-01 in DOS date form (time 00:00 is 0)

export function zip(files) {
  const parts = [], central = [];
  let offset = 0;
  for (const f of files) {
    const name = new TextEncoder().encode(f.name);
    const crc = crc32(f.data), size = f.data.length;

    const local = new Uint8Array(30), l = new DataView(local.buffer);
    l.setUint32(0, 0x04034b50, true);   // local file header
    l.setUint16(4, 20, true);           // version needed
    l.setUint16(6, 0x0800, true);       // flags: UTF-8 names
    l.setUint16(8, 0, true);            // method: stored
    l.setUint16(10, 0, true);           // time
    l.setUint16(12, DATE, true);        // date
    l.setUint32(14, crc, true);
    l.setUint32(18, size, true);        // compressed size
    l.setUint32(22, size, true);        // size
    l.setUint16(26, name.length, true);
    parts.push(local, name, f.data);

    const entry = new Uint8Array(46), c = new DataView(entry.buffer);
    c.setUint32(0, 0x02014b50, true);   // central directory entry
    c.setUint16(4, 20, true);           // made by
    c.setUint16(6, 20, true);           // version needed
    c.setUint16(8, 0x0800, true);
    c.setUint16(10, 0, true);
    c.setUint16(12, 0, true);
    c.setUint16(14, DATE, true);
    c.setUint32(16, crc, true);
    c.setUint32(20, size, true);
    c.setUint32(24, size, true);
    c.setUint16(28, name.length, true);
    c.setUint32(42, offset, true);      // where its local header starts
    central.push(entry, name);
    offset += local.length + name.length + size;
  }
  const centralSize = central.reduce((n, p) => n + p.length, 0);
  const end = new Uint8Array(22), e = new DataView(end.buffer);
  e.setUint32(0, 0x06054b50, true);     // end of central directory
  e.setUint16(8, files.length, true);
  e.setUint16(10, files.length, true);
  e.setUint32(12, centralSize, true);
  e.setUint32(16, offset, true);
  return new Blob([...parts, ...central, end], { type: "application/zip" });
}
