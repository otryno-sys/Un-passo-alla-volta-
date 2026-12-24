/**
 * Un Passo Alla Volta — Test unitari e statici Easter Egg Natalizio «Slitta di Babbo Natale»
 * Esecuzione:
 *   node tests/test_christmas_sleigh.mjs
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT = path.resolve(__dirname, '..');

const SEASONAL_DIR = path.join(ROOT, 'app/src/main/assets/themes/seasonal');
const PNG_PATH = path.join(SEASONAL_DIR, 'christmas-sleigh.png');
const JS_PATH = path.join(SEASONAL_DIR, 'christmas-sleigh.js');
const CSS_PATH = path.join(SEASONAL_DIR, 'christmas-sleigh.css');

const Sleigh = require(JS_PATH);

let passed = 0;
let failed = 0;

function test(name, fn) {
  try {
    fn();
    console.log(`PASS  ${name}`);
    passed++;
  } catch (err) {
    console.error(`FAIL  ${name}\n  ${err && err.stack ? err.stack : err}`);
    failed++;
  }
}

test('X1 — Asset PNG presente, dimensioni 1080x284 RGBA, tutti i chunk CRC validi e canale alpha reale', () => {
  assert.ok(fs.existsSync(PNG_PATH), 'christmas-sleigh.png deve esistere');
  const buf = fs.readFileSync(PNG_PATH);
  assert.ok(buf.length > 10000, 'PNG non vuoto');
  assert.equal(buf.subarray(0, 8).toString('hex'), '89504e470d0a1a0a', 'Firma PNG valida');

  let pos = 8;
  let width = 0;
  let height = 0;
  let colorType = -1;
  let hasCorruptExif = false;
  let chunkCount = 0;

  while (pos + 8 <= buf.length) {
    const len = buf.readUInt32BE(pos);
    const type = buf.subarray(pos + 4, pos + 8).toString('ascii');
    const data = buf.subarray(pos + 8, pos + 8 + len);
    const storedCrc = buf.readUInt32BE(pos + 8 + len);
    const calcCrc = zlib.crc32(buf.subarray(pos + 4, pos + 8 + len)) >>> 0;
    assert.equal(storedCrc, calcCrc, `CRC valido per chunk ${type}`);
    if (type === 'IHDR') {
      width = data.readUInt32BE(0);
      height = data.readUInt32BE(4);
      colorType = data.readUInt8(9);
    }
    if (type === 'eXIf') hasCorruptExif = true;
    chunkCount++;
    pos += 12 + len;
  }

  assert.equal(width, 1080, 'Larghezza originale 1080 preservata');
  assert.equal(height, 284, 'Altezza originale 284 preservata');
  assert.equal(colorType, 6, 'ColorType 6 = RGBA con canale alpha');
  assert.equal(hasCorruptExif, false, 'Nessun chunk eXIf corrotto');
  assert.ok(chunkCount >= 3, 'Chunk PNG validi');
});

test('X2 — Finestra temporale locale: 24 dic 18:00 -> 25 dic 06:00 (incluso passaggio mezzanotte)', () => {
  // Estremi esatti e interni
  assert.equal(Sleigh.isActiveAt(new Date(2026, 11, 24, 17, 59, 59)), false, '24 dic 17:59:59 -> OFF');
  assert.equal(Sleigh.isActiveAt(new Date(2026, 11, 24, 18, 0, 0)), true, '24 dic 18:00:00 -> ON');
  assert.equal(Sleigh.isActiveAt(new Date(2026, 11, 24, 21, 15, 0)), true, '24 dic 21:15 -> ON');
  assert.equal(Sleigh.isActiveAt(new Date(2026, 11, 24, 23, 59, 59)), true, '24 dic 23:59:59 -> ON');
  assert.equal(Sleigh.isActiveAt(new Date(2026, 11, 25, 0, 0, 0)), true, '25 dic 00:00:00 (mezzanotte) -> ON');
  assert.equal(Sleigh.isActiveAt(new Date(2026, 11, 25, 2, 30, 0)), true, '25 dic 02:30 -> ON');
  assert.equal(Sleigh.isActiveAt(new Date(2026, 11, 25, 5, 59, 59)), true, '25 dic 05:59:59 -> ON');
  assert.equal(Sleigh.isActiveAt(new Date(2026, 11, 25, 6, 0, 0)), false, '25 dic 06:00:00 -> OFF');
});

test('X3 — Ricorrenza automatica ogni anno senza data hardcodata e assenza fuori finestra', () => {
  for (const year of [2025, 2026, 2027, 2028, 2031, 2040]) {
    assert.equal(Sleigh.isActiveAt(new Date(year, 11, 24, 20, 0, 0)), true, `${year} 24 dic 20:00 -> ON`);
    assert.equal(Sleigh.isActiveAt(new Date(year, 11, 25, 3, 0, 0)), true, `${year} 25 dic 03:00 -> ON`);
    assert.equal(Sleigh.isActiveAt(new Date(year, 11, 23, 22, 0, 0)), false, `${year} 23 dic -> OFF`);
    assert.equal(Sleigh.isActiveAt(new Date(year, 11, 25, 18, 0, 0)), false, `${year} 25 dic sera -> OFF`);
    assert.equal(Sleigh.isActiveAt(new Date(year, 11, 26, 1, 0, 0)), false, `${year} 26 dic notte -> OFF`);
    assert.equal(Sleigh.isActiveAt(new Date(year, 0, 1, 0, 0, 0)), false, `${year} 1 gen -> OFF`);
    assert.equal(Sleigh.isActiveAt(new Date(year, 6, 24, 22, 0, 0)), false, `${year} 24 lug -> OFF`);
  }
  assert.equal(Sleigh.isActiveAt(new Date(NaN)), false, 'Data invalida -> OFF');
  assert.equal(Sleigh.isActiveAt('not-a-date'), false, 'Stringa invalida -> OFF');
});

test('X4 — Isolamento rigoroso temi: solo Il Faro e Le Stagioni, MAI La Radice', () => {
  const xmasEve = new Date(2026, 11, 24, 22, 0, 0);
  const xmasNight = new Date(2026, 11, 25, 1, 30, 0);
  assert.equal(Sleigh.shouldShowForTheme('faro', xmasEve), true);
  assert.equal(Sleigh.shouldShowForTheme('faro', xmasNight), true);
  assert.equal(Sleigh.shouldShowForTheme('stagioni', xmasEve), true);
  assert.equal(Sleigh.shouldShowForTheme('stagioni', xmasNight), true);
  assert.equal(Sleigh.shouldShowForTheme('radice', xmasEve), false, 'La Radice MAI attiva');
  assert.equal(Sleigh.shouldShowForTheme('radice', xmasNight), false, 'La Radice MAI attiva');
  assert.equal(Sleigh.shouldShowForTheme('', xmasEve), false);
  assert.equal(Sleigh.shouldShowForTheme(null, xmasEve), false);
});

test('X5 — Test override setTestDate() controllato e ripristinabile a null', () => {
  try {
    Sleigh.setTestDate(new Date(2026, 11, 24, 23, 0, 0));
    assert.equal(Sleigh.isActiveAt(), true);
    Sleigh.setTestDate(new Date(2026, 11, 25, 6, 5, 0));
    assert.equal(Sleigh.isActiveAt(), false);
    Sleigh.setTestDate(null);
    assert.equal(Sleigh.getTestDate(), null);
  } finally {
    Sleigh.setTestDate(null);
  }
});

test('X6 — Invarianti CSS statici: ferma nel cielo (zero animazioni), aspect-ratio 1080/284, pointer-events none, zero impatto su La Radice', () => {
  const css = fs.readFileSync(CSS_PATH, 'utf8');
  assert.ok(/animation\s*:\s*none\s*!important/.test(css), 'Nessuna animazione di volo');
  assert.ok(/pointer-events\s*:\s*none/.test(css), 'pointer-events: none obbligatorio');
  assert.ok(/aspect-ratio\s*:\s*1080\s*\/\s*284/.test(css), 'Proporzioni 1080/284 preservate');
  assert.ok(!/@keyframes/i.test(css), 'Nessun @keyframes nel CSS slitta');
  assert.ok(!/data-visual-theme="radice"/.test(css), 'Nessuna regola applicata a La Radice');
  assert.ok(/\.christmas-sleigh-el\s*\{[^}]*display\s*:\s*none/.test(css), 'Nascosto di default fuori dai due temi');
});

console.log(`\nRiepilogo: ${passed} PASS, ${failed} FAIL`);
if (failed > 0) process.exit(1);
