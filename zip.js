"use strict";

// ZIP32 with uncompressed entries and UTF-8 names.
(() => {
  const encoder = new TextEncoder();
  const crcTable = Uint32Array.from({ length: 256 }, (_, value) => {
    for (let bit = 0; bit < 8; bit++) {
      value = (value >>> 1) ^ ((value & 1) ? 0xedb88320 : 0);
    }
    return value;
  });

  function crc32(bytes) {
    let checksum = 0xffffffff;
    for (const byte of bytes) {
      checksum = crcTable[(checksum ^ byte) & 0xff] ^ (checksum >>> 8);
    }
    return (checksum ^ 0xffffffff) >>> 0;
  }

  function header(size, signature, words, dwords) {
    const view = new DataView(new ArrayBuffer(size));
    view.setUint32(0, signature, true);
    for (const [offset, value] of Object.entries(words)) view.setUint16(Number(offset), value, true);
    for (const [offset, value] of Object.entries(dwords)) view.setUint32(Number(offset), value, true);
    return view.buffer;
  }

  async function createZip(entries) {
    const localParts = [];
    const directoryParts = [];
    let localSize = 0;
    let directorySize = 0;

    for (const { path, blob } of entries) {
      const name = encoder.encode(path);
      const bytes = new Uint8Array(await blob.arrayBuffer());
      const size = bytes.length;
      const checksum = crc32(bytes);
      const local = header(30, 0x04034b50,
        { 4: 20, 6: 0x800, 12: 0x21, 26: name.length },
        { 14: checksum, 18: size, 22: size });
      const directory = header(46, 0x02014b50,
        { 4: 20, 6: 20, 8: 0x800, 14: 0x21, 28: name.length },
        { 16: checksum, 20: size, 24: size, 42: localSize });
      localParts.push(local, name, blob);
      directoryParts.push(directory, name);
      localSize += local.byteLength + name.length + size;
      directorySize += directory.byteLength + name.length;
    }

    const end = header(22, 0x06054b50, { 8: entries.length, 10: entries.length },
      { 12: directorySize, 16: localSize });
    return new Blob([...localParts, ...directoryParts, end], { type: "application/zip" });
  }

  globalThis.createSheetZip = createZip;
})();
