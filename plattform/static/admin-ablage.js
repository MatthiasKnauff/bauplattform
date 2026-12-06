'use strict';
/* Verwaltung → System → „Ablage aufräumen“ (GO 05.12.2026, Mock „Ablage aufräumen“): den Dateiserver untersuchen lassen – nur lesen.
   Oben der Fortschritt (Balken), darunter Bereich, Knöpfe, je Art eine Kachel mit der Zahl, darunter die Funde der gewählten Art;
   ganz unten wie bisher die alten PDFs des Bautagebuchs (renderAltPdf in admin.html, löschbar).
   Server: Bautagebuch /api/audit/ablage… (über /api/bt/audit/ablage… der Verwaltung), Logik bautagebuch/core/ablagepruefung.py.
   Zeitraum (06.12.2026): 1 Tag · 1 Woche · 1 Monat · 1 Jahr zurück · frei (ab Datum) · alles – nur Funde mit einer Änderung seit dann;
   gilt für die nächste Untersuchung, gemerkt je Person im Browser (bpLS „bp.ab.“).
   Gehört zu admin.html (gemeinsame Namen: api, esc, $, data, sysNav, toast). */
const AB_LS = bpLS('bp.ab.');
const AB = { d: null, art: 'doppelt', alle: false, offen: new Set(), uhr: 0, zr: AB_LS.get('zr', 'alles'), ab: AB_LS.get('ab', '') };
const AB_ZR = [['tag', '1 Tag'], ['woche', '1 Woche'], ['monat', '1 Monat'], ['jahr', '1 Jahr'], ['frei', 'frei …'], ['alles', 'alles']];
const abGr = (b) => (b >= 1e12 ? (b / 1e12).toLocaleString('de-DE', { maximumFractionDigits: 1 }) + ' TB' : b >= 1e9 ? (b / 1e9).toLocaleString('de-DE', { maximumFractionDigits: 1 }) + ' GB' : b >= 1e6 ? (b / 1e6).toLocaleString('de-DE', { maximumFractionDigits: 1 }) + ' MB'
  : b >= 1e3 ? Math.round(b / 1e3) + ' KB' : b + ' B');
const abTag = (t) => (t ? new Date(t * 1000).toLocaleDateString('de-DE') : '');
const abZeit = (iso) => (iso ? new Date(iso).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '');
const abPfad = (p) => p.replace(/^Bauportal:/, 'Bauportal\\').replace(/\//g, '\\');

async function renderAblage() {
  const m = $('#main');
  if (!$('#abWurzel')) m.innerHTML = sysNav() + '<div id="abWurzel"></div><div id="apAlt"></div>';
  if (!AB.d) $('#abWurzel').innerHTML = '<p class="mute">Lade …</p>';
  try { AB.d = await api('api/bt/audit/ablage' + (AB.alle ? '?alle=1' : '')); } catch (e) { $('#abWurzel').innerHTML = `<p class="err">${esc(e.message)}</p>`; return; }
  abZeichnen();
  if (!$('#apAlt').innerHTML) renderAltPdf();
}

function abBalken(st) {
  if (!st.laeuft) return st.fehler ? `<div class="card ab-balken"><p class="err">Die Untersuchung ist abgebrochen: ${esc(st.fehler)}</p></div>` : '';
  const p = Math.max(0, Math.min(100, st.prozent || 0));
  let rest = '';
  if (st.start && p >= 3 && p < 100) {
    const s = (Date.now() - new Date(st.start).getTime()) / 1000 * (100 - p) / p;
    rest = s < 90 ? ' · gleich fertig' : ` · noch etwa ${s < 3600 ? Math.round(s / 60) + ' Min.' : (s / 3600).toLocaleString('de-DE', { maximumFractionDigits: 1 }) + ' Std.'}`;
  }
  return `<div class="card ab-balken" role="status"><div class="ab-bz"><b>${st.wartet ? 'Untersuchung angemeldet' : 'Untersuchung läuft'}</b><span class="mute">${p} %${rest}</span></div>
    <div class="ab-spur"><i class="${st.wartet ? 'wartet' : ''}" style="width:${st.wartet ? 100 : p}%"></i></div>
    <div class="mute ab-klein">${esc(st.text || '')}${st.dateien ? ` · ${st.dateien.toLocaleString('de-DE')} Dateien gelesen` : ''}${st.fehlt ? ` · ${st.fehlt} Ordner nicht erreichbar` : ''}
      · läuft im Hintergrund weiter, auch wenn die Seite zu ist · <button type="button" class="btn sm" data-ab="halt">Anhalten</button></div></div>`;
}

function abZeichnen() {
  const d = AB.d, st = d.stand || {}, e = d.ergebnis, gp = window.BPHead && BPHead.projekt;
  const kopf = `<div class="card"><h2 class="ab-h">Ablage aufräumen</h2>
    <p class="mute">Untersucht den Dateiserver: doppelte Dateien und Ordner, Dateien am falschen Ort, verwaiste Ordner, Ordner ohne Projektnummer,
      alte Stände des Bautagebuchs und leere Ordner. Es wird nur gelesen – verschoben oder gelöscht wird nichts (die alten PDFs ganz unten wie bisher).</p>
    <div class="bar ab-zr" role="group" aria-label="Zeitraum"><span class="mute">Geändert in den letzten:</span>${AB_ZR.map(([k, t]) => `<button type="button" class="btn sm${AB.zr === k ? ' pri' : ''}" data-ab="zr" data-k="${k}" aria-pressed="${AB.zr === k}"${st.laeuft ? ' disabled' : ''}>${t}</button>`).join('')}
      ${AB.zr === 'frei' ? `<label class="mute">ab <input type="date" data-ab-ab value="${esc(AB.ab)}" aria-label="ab Datum"${st.laeuft ? ' disabled' : ''}></label>` : ''}</div>
    <div class="bar">${gp && gp.id ? `<button class="btn sm" data-ab="start" data-k="projekt"${st.laeuft ? ' disabled' : ''}>Nur Projekt oben</button>` : ''}
      <button class="btn sm pri" data-ab="start" data-k="alles"${st.laeuft ? ' disabled' : ''}>${e ? 'Neu untersuchen' : 'Untersuchen'}</button>
      <span class="fill"></span>${e ? '<a class="btn sm" data-ab="excel" href="api/bt/audit/ablage/excel">Bericht als Excel</a>' : ''}
      ${e ? `<button class="btn sm" data-ab="alle">${AB.alle ? '„Kein Problem“ ausblenden' : '„Kein Problem“ auch zeigen'}</button>` : ''}</div>
    ${e ? `<p class="mute ab-klein">Letzte Untersuchung: ${abZeit(e.zeit)}${e.wer ? ' · ' + esc(e.wer) : ''}${e.bereich === 'projekt' ? ' · nur ein Projekt' : ''}${e.seit ? ' · geändert seit ' + abTag(e.seit) : ''} ·
      ${e.ordner} Ordner oben, ${e.dateien.toLocaleString('de-DE')} Dateien, ${abGr(e.bytes)} · ${Math.round(e.dauer / 60)} Min.${e.angehalten ? ' · <b>angehalten</b> – nicht ausgewertet' : ''}</p>` : ''}
    ${e && e.fehlt.length ? `<details class="ab-klein"><summary>${e.fehlt.length} Ordner nicht erreichbar</summary>${e.fehlt.map((x) => `<div class="mute">${esc(x)}</div>`).join('')}</details>` : ''}
    ${d.nur_lesen ? '<p class="mute ab-klein">Testserver: die Ablage wird hier ohnehin nur gelesen.</p>' : ''}</div>`;
  let funde = '';
  if (e) {
    const kacheln = Object.entries(d.arten).map(([k, t]) => `<button type="button" class="ab-zahl${AB.art === k ? ' an' : ''}" data-ab="art" data-k="${k}"><b>${(e.zahlen[k] || 0).toLocaleString('de-DE')}</b><small>${esc(t)}</small></button>`).join('');
    const L = e.funde[AB.art] || [], mehr = (e.gesamt[AB.art] || 0) - L.length;
    funde = `<div class="ab-zahlen">${kacheln}</div><div class="card"><h3 class="ab-h">${esc(d.arten[AB.art])}</h3>
      ${L.length ? L.map(abFund).join('') : '<p class="mute">Nichts gefunden.</p>'}${mehr > 0 ? `<p class="mute ab-klein">… und ${mehr} weitere – im Bericht als Excel.</p>` : ''}</div>`;
  } else if (!st.laeuft) funde = '<div class="card"><p class="mute">Noch nicht untersucht.</p></div>';
  $('#abWurzel').innerHTML = abBalken(st) + kopf + funde;
  clearTimeout(AB.uhr);
  if (st.laeuft) AB.uhr = setTimeout(() => { if (tab === 'system' && data.sys === 'altpdf' && $('#abWurzel')) renderAblage(); }, 3000);
}

function abFund(f) {
  const auf = AB.offen.has(f.schluessel) || f.zeilen.length <= 3;
  const zeilen = (auf ? f.zeilen : f.zeilen.slice(0, 2)).map((z) => `<div class="ab-z"><span class="ab-pf" data-ab="kopie" data-p="${esc(abPfad(z.pfad))}" title="Klick kopiert den Pfad (für den Explorer)">${esc(abPfad(z.pfad))}</span>
    <span class="mute">${z.groesse && AB.art !== 'ordner' && AB.art !== 'verwaist' && AB.art !== 'ohne_nr' ? abGr(z.groesse) : ''}</span><span class="mute">${abTag(z.mtime)}</span>
    <span class="ab-hw${z.hinweis === 'vermutlich richtig' ? ' gut' : ''}">${esc(z.hinweis || '')}</span></div>`).join('');
  return `<div class="ab-fund${f.ok ? ' ok' : ''}"><div class="ab-fk"><b>${esc(f.titel)}</b>${f.text ? `<span class="mute"> · ${esc(f.text)}</span>` : ''}<span class="fill"></span>
      <button class="btn sm" data-ab="ok" data-k="${f.schluessel}" data-an="${f.ok ? 0 : 1}">${f.ok ? 'Doch zeigen' : 'Kein Problem'}</button></div>${zeilen}
    ${!auf ? `<button class="btn sm" data-ab="auf" data-k="${f.schluessel}">alle ${f.zeilen.length} zeigen</button>` : ''}</div>`;
}

document.addEventListener('click', async (ev) => {
  const b = ev.target.closest('#abWurzel [data-ab]'); if (!b) return;
  const a = b.dataset.ab;
  if (a === 'excel') return;
  ev.preventDefault();
  try {
    if (a === 'start') { const gp = window.BPHead && BPHead.projekt; AB.d = await api('api/bt/audit/ablage/start', 'POST', { bereich: b.dataset.k, project_id: b.dataset.k === 'projekt' ? gp.id : null, zeitraum: AB.zr, ab: AB.ab }); }
    else if (a === 'zr') { AB.zr = b.dataset.k; AB_LS.set('zr', AB.zr); }
    else if (a === 'halt') AB.d = await api('api/bt/audit/ablage/halt', 'POST', {});
    else if (a === 'art') AB.art = b.dataset.k;
    else if (a === 'auf') AB.offen.add(b.dataset.k);
    else if (a === 'alle') { AB.alle = !AB.alle; return renderAblage(); }
    else if (a === 'ok') AB.d = await api('api/bt/audit/ablage/ok' + (AB.alle ? '?alle=1' : ''), 'POST', { schluessel: b.dataset.k, an: b.dataset.an === '1' });
    else if (a === 'kopie') { await navigator.clipboard.writeText(b.dataset.p); toast('Pfad kopiert'); return; }
  } catch (e) { toast(e.message, true); return; }
  abZeichnen();
});
document.addEventListener('change', (ev) => {
  const i = ev.target.closest('#abWurzel [data-ab-ab]'); if (!i) return;
  AB.ab = i.value; AB_LS.set('ab', AB.ab);
});
