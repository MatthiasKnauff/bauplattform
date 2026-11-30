// Drucken nach Format (bp/druck.js, 30.11.2026): ein PDF mit A4- und A3-Seiten wird in Gruppen je Papierformat geteilt,
// damit der Browser die A3-Pläne nicht auf A4 verkleinert. Aufruf: node --test tools/tests/js/
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..');
const win = { bpEsc: (s) => String(s) };
vm.runInNewContext(fs.readFileSync(path.join(ROOT, 'shared/bpcore/head/druck.js'), 'utf8'), { window: win, localStorage: {} });
const G = (F) => JSON.parse(JSON.stringify(win.bpDruck.formatGruppen(F)));   // aus dem anderen Kontext herüberholen
const A4 = [595, 842], A4Q = [842, 595], A3Q = [1191, 842], A1 = [1684, 2384];

test('ein Format = eine Gruppe', () => {
  assert.equal(G([A4, A4, A4Q]).length, 1);
  assert.equal(G([A4, A4Q])[0].lage, 'hoch und quer');
});

test('A4 und A3 getrennt, Seiten in Reihenfolge', () => {
  const g = G([A4, A4, A3Q, A4, A3Q]);
  assert.deepEqual(g.map((x) => x.name), ['A4', 'A3']);
  assert.deepEqual(g[0].seiten, [0, 1, 3]);
  assert.deepEqual(g[1].seiten, [2, 4]);
  assert.equal(g[1].lage, 'quer');
  assert.equal(g[1].gross, false);
});

test('größer als A3 = Plotdienst, freies Format in mm', () => {
  const g = G([A4, A1, [1700, 4252]]);
  assert.equal(g[1].name, 'A1'); assert.equal(g[1].gross, true);
  assert.equal(g[2].name, '600 × 1500 mm');
});
