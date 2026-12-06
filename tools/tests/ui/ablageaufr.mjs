// Verwaltung → System → „Ablage aufräumen“ (GO 05.12.2026, Mock „Ablage aufräumen“) – Ablauftest im echten Browser, Server nachgebildet.
// Geprüft: Punkt „Ablage aufräumen“ links; läuft eine Untersuchung, steht oben der Balken mit Prozent und „Anhalten“, die Seite fragt nach und zeigt
// danach das Ergebnis: Kacheln je Art mit Zahl, Funde der gewählten Art (doppelte Dateien zuerst, „vermutlich richtig“ grün), „Kein Problem“
// nimmt den Fund heraus (Anfrage mit Schlüssel); Klick auf eine andere Kachel zeigt deren Funde; darunter die alten PDFs wie bisher.
// Zeitraum (06.12.2026): 1 Tag · 1 Woche · 1 Monat · 1 Jahr · frei · alles – die Wahl geht mit dem Start an den Server; „frei“ zeigt ein Datumsfeld.
//
// Aufgerufen aus oberflaeche.mjs:  const fehler = await ablageAufrPruefen(browser, repoWurzel)   – allein: node tools/tests/ui/ablageaufr.mjs
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';

export async function ablageAufrPruefen(browser, repo) {
  const KASTEN = path.join(repo, 'shared/bpcore/head'), STAT = path.join(repo, 'plattform/static');
  const BK = /BAUKASTEN = \(([^)]*)\)/.exec(fs.readFileSync(path.join(repo, 'shared/bpcore/head.py'), 'utf8'))[1].match(/"[^"]+"/g).map((s) => s.slice(1, -1));
  const baukasten = 'void 0;\n' + BK.map((f) => fs.readFileSync(path.join(KASTEN, f), 'utf8')).join('\n;\n');
  const fehler = [], pruef = (ok, t) => { if (!ok) fehler.push(t); }, OKS = [], STARTS = [];
  const ARTEN = { doppelt: 'Doppelte Dateien', ordner: 'Doppelte Ordner', ort: 'Am falschen Ort', verwaist: 'Verwaist', ohne_nr: 'Ohne Projektnummer', alt: 'Alte PDFs (_old)', leer: 'Leere Ordner' };
  const fund = (s, t, z) => ({ schluessel: s, titel: t, text: '', ok: false, zeilen: z });
  const ERG = { zeit: '2026-12-05T13:10:00', start: '2026-12-05T12:40:00', dauer: 1800, wer: 'Matthias', bereich: 'alles', angehalten: false, ordner: 212, dateien: 384920, bytes: 1.9e12, fehlt: [],
    gesamt: { doppelt: 2, ordner: 0, ort: 0, verwaist: 1, ohne_nr: 0, alt: 0, leer: 0 }, zahlen: { doppelt: 2, ordner: 0, ort: 0, verwaist: 1, ohne_nr: 0, alt: 0, leer: 0 },
    funde: { doppelt: [fund('doppelt:a', 'A483 Grundriss.pdf · 2 Kopien', [{ pfad: 'A483 Kita/3. Plaene/A483 Grundriss.pdf', groesse: 4200000, mtime: 1790000000, hinweis: 'vermutlich richtig' },
      { pfad: 'A438 Haus/A483 Grundriss.pdf', groesse: 4200000, mtime: 1790100000, hinweis: 'anderes Projekt' }]), fund('doppelt:b', 'Foto.jpg · 2 Kopien', [{ pfad: 'A1/x.jpg', groesse: 10, mtime: 0, hinweis: 'vermutlich richtig' }, { pfad: 'A1/y.jpg', groesse: 10, mtime: 0, hinweis: 'anderer Name' }])],
    ordner: [], ort: [], verwaist: [fund('verwaist:c', 'A999 Alt', [{ pfad: 'A999 Alt', groesse: 3, mtime: 0, hinweis: '3 Dateien' }])], ohne_nr: [], alt: [], leer: [] } };
  let abfragen = 0;
  const stand = () => {   // die ersten zwei Abfragen: läuft noch; danach fertig
    abfragen++;
    if (abfragen <= 2) return { stand: { laeuft: true, prozent: 38, start: new Date(Date.now() - 600000).toISOString(), text: 'Ordner 81 von 212 · A483 Kita', dateien: 146310 }, ergebnis: null, arten: ARTEN, nur_lesen: false };
    const e = JSON.parse(JSON.stringify(ERG));
    e.funde.doppelt = e.funde.doppelt.filter((f) => !OKS.includes(f.schluessel)); e.zahlen.doppelt = e.funde.doppelt.length;
    return { stand: { laeuft: false }, ergebnis: e, arten: ARTEN, nur_lesen: false };
  };
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } }), p = await ctx.newPage();
  p.on('pageerror', (e) => fehler.push('JavaScript-Fehler: ' + String(e.message || e).split('\n')[0]));
  await p.route('http://adm.test/**', (r) => {
    const u = new URL(r.request().url()), pf = u.pathname.replace(/^\/verwaltung\//, ''), J = (o) => r.fulfill({ contentType: 'application/json', body: JSON.stringify(o) });
    if (pf === '') return r.fulfill({ contentType: 'text/html', body: fs.readFileSync(path.join(STAT, 'admin.html'), 'utf8') });
    if (pf === 'bp/baukasten.js') return r.fulfill({ contentType: 'text/javascript', body: baukasten });
    const f = pf.startsWith('bp/') ? path.join(KASTEN, pf.slice(3)) : pf.startsWith('static/') ? path.join(STAT, pf.slice(7)) : null;
    if (f) return fs.existsSync(f) ? r.fulfill({ contentType: f.endsWith('.css') ? 'text/css' : 'text/javascript', body: fs.readFileSync(f) }) : r.fulfill({ status: 404, body: '' });
    if (pf === 'api/me') return J({ ok: true, id: 1, name: 'Matthias Knauff', role: 'admin', admin: true, is_admin: true, look: {} });
    if (pf === 'api/bp/kopf') return J({ conf: { apps: [], projekte: [] }, ki: { choice: 'ollama', providers: [] } });
    if (pf === 'api/bt/audit/ablage') return J(stand());
    if (pf === 'api/bt/audit/ablage/start') { STARTS.push(r.request().postDataJSON()); return J(stand()); }
    if (pf === 'api/bt/audit/ablage/ok') { OKS.push(r.request().postDataJSON().schluessel); return J(stand()); }
    if (/(^|\/)api\//.test(pf)) return J(/liste|kontakte|neuigkeit|projects|users|verlauf|fehler|akquisen|sessions/.test(pf) ? [] : {});
    return r.fulfill({ status: 404, body: '' });
  });
  try {
    await p.goto('http://adm.test/verwaltung/#system'); await p.waitForSelector('#navL [data-adm="s:altpdf"]', { timeout: 15000 });
    pruef((await p.textContent('#navL [data-adm="s:altpdf"]')).trim() === 'Ablage aufräumen', 'Punkt links heißt „Ablage aufräumen“');
    await p.click('#navL [data-adm="s:altpdf"]'); await p.waitForSelector('.ab-balken', { timeout: 8000 });
    const b = await p.evaluate(() => ({ t: document.querySelector('.ab-balken').textContent.replace(/\s+/g, ' '), w: document.querySelector('.ab-spur i').style.width,
      halt: !!document.querySelector('[data-ab="halt"]'), start: document.querySelector('[data-ab="start"]').disabled, alt: !!document.querySelector('#apAlt .card') }));
    pruef(/38 %/.test(b.t) && /noch etwa/.test(b.t) && /Ordner 81 von 212/.test(b.t) && b.w === '38%' && b.halt && b.start && b.alt, 'Balken während der Untersuchung: ' + JSON.stringify(b));
    if (process.env.SHOT) await p.screenshot({ path: process.env.SHOT });
    await p.waitForSelector('.ab-zahl', { timeout: 12000 });   // die Seite fragt alle 3 s nach
    const e = await p.evaluate(() => ({ balken: !!document.querySelector('.ab-balken'), kacheln: [...document.querySelectorAll('.ab-zahl')].map((k) => k.textContent.replace(/\s+/g, ' ').trim()),
      funde: document.querySelectorAll('.ab-fund').length, gut: document.querySelector('.ab-hw.gut') && document.querySelector('.ab-hw.gut').textContent,
      excel: (document.querySelector('[data-ab="excel"]') || {}).getAttribute && document.querySelector('[data-ab="excel"]').getAttribute('href') }));
    pruef(!e.balken && e.kacheln.length === 7 && e.kacheln[0] === '2Doppelte Dateien' && e.funde === 2 && e.gut === 'vermutlich richtig' && e.excel === 'api/bt/audit/ablage/excel', 'Ergebnis: ' + JSON.stringify(e));
    if (process.env.SHOT2) await p.screenshot({ path: process.env.SHOT2, fullPage: true });
    await p.click('.ab-fund [data-ab="ok"][data-k="doppelt:b"]'); await p.waitForFunction(() => document.querySelectorAll('.ab-fund').length === 1, null, { timeout: 5000 });
    pruef(OKS.join() === 'doppelt:b' && (await p.textContent('.ab-zahl.an b')) === '1', '„Kein Problem“ nimmt den Fund heraus: ' + OKS.join());
    await p.click('.ab-zahl[data-k="verwaist"]');
    pruef((await p.textContent('.ab-fund b')) === 'A999 Alt', 'Kachel „Verwaist“ zeigt ihre Funde');
    const zr = await p.$$eval('.ab-zr [data-ab="zr"]', (L) => L.map((b) => b.textContent + (b.classList.contains('pri') ? '*' : '')));
    pruef(zr.join('|') === '1 Tag|1 Woche|1 Monat|1 Jahr|frei …|alles*', 'Zeitraum-Knöpfe: ' + zr.join('|'));
    await p.click('.ab-zr [data-k="frei"]'); await p.waitForSelector('.ab-zr [data-ab-ab]', { timeout: 3000 });
    await p.click('.ab-zr [data-k="woche"]');
    pruef(!(await p.$('.ab-zr [data-ab-ab]')) && (await p.textContent('.ab-zr .pri')) === '1 Woche', 'Datumsfeld nur bei „frei“, „1 Woche“ gewählt');
    await p.click('[data-ab="start"][data-k="alles"]'); await p.waitForFunction(() => true);
    await p.waitForTimeout(300);
    pruef(STARTS.length === 1 && STARTS[0].zeitraum === 'woche' && STARTS[0].bereich === 'alles', 'Start mit Zeitraum: ' + JSON.stringify(STARTS));
  } catch (e) { fehler.push('bricht ab – ' + String(e.message).split('\n')[0]); }
  await ctx.close();
  return fehler;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { createRequire } = await import('node:module');
  const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT || 'playwright');
  const b = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  const f = await ablageAufrPruefen(b, path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..')); await b.close();
  console.log(f.length ? 'FEHLER:\n' + f.join('\n') : 'ok'); process.exit(f.length ? 1 : 0);
}
