'use strict';
/* Neuigkeiten-Mail (Verwaltung → Büro, 30.11.2026, Mock „Neuigkeiten-Mail“ N-1 … N-4 alle A): Meldungen zusammenstellen und als gestaltete
   Mail an eine Adresse schicken. Links: was in der Mail steht (Reihenfolge ↑ ↓, ✕) und die Neuigkeiten zum Aufnehmen; Mitte: An, Betreff,
   Einleitung und die gewählte Meldung (Schild, Überschrift, Erklärung, Bild, Schritte, Ziel); rechts die Vorschau – dieselbe Mail, die der
   Server verschickt (plattform/neumail.py). Beim Tippen wird nur gespeichert und die Vorschau nachgeführt, nichts neu aufgebaut.
   Gehört zu admin.html (gemeinsame Namen: api, esc, $, data, toast, rueckgaengig, bpFrage, pickMenu). */
const NM = { E: null, N: [], an: [], ich: '', mail: true, akt: '', q: '', tS: 0, tV: 0 };
function nmStil() {
  if (document.getElementById('nmStil')) return;
  const s = document.createElement('style'); s.id = 'nmStil';
  s.textContent = `.nm{display:grid;grid-template-columns:17rem minmax(0,1fr) minmax(0,1fr);gap:1rem;align-items:start}@media (max-width:1200px){.nm{grid-template-columns:15rem minmax(0,1fr)}.nm-vs{grid-column:1/-1}}@media (max-width:760px){.nm{grid-template-columns:1fr}}
.nm-li{display:flex;flex-direction:column;gap:.15rem;min-width:0}.nm-g{font-size:.75rem;text-transform:uppercase;letter-spacing:.05em;color:var(--mute);margin:.6rem 0 .2rem}
.nm-e{display:flex;gap:.4rem;align-items:flex-start;padding:.35rem .45rem;border-radius:calc(7px*var(--rk,1));cursor:pointer;min-width:0}.nm-e:hover{background:var(--hov)}.nm-e.on{background:color-mix(in srgb,var(--y) 14%,transparent)}
.nm-e span{flex:1;min-width:0;overflow-wrap:anywhere}.nm-e small{display:block;color:var(--mute);font-size:.78rem}.nm-e.weg{opacity:.55}.nm-e .nm-k{display:flex;gap:.1rem;flex:none}
.nm-k button{border:0;background:none;color:var(--mute);cursor:pointer;padding:0 .2rem;font:inherit}.nm-k button:hover{color:var(--ink)}.nm-k button:disabled{opacity:.3;cursor:default}
.nm-ed{display:flex;flex-direction:column;gap:.6rem;min-width:0}.nm-ed label{display:flex;flex-direction:column;gap:.2rem;font-size:.82rem;color:var(--mute)}.nm-ed input,.nm-ed textarea{font:inherit;font-size:.95rem;color:var(--ink);width:100%;box-sizing:border-box}
.nm-ed textarea{min-height:5.5rem;resize:vertical}.nm-bl{border:1px solid var(--line);border-radius:calc(10px*var(--rk,1));padding:.8rem;display:flex;flex-direction:column;gap:.6rem;background:var(--card)}
.nm-ch{display:flex;gap:.35rem;flex-wrap:wrap;align-items:center;font-size:.82rem;color:var(--mute)}.nm-ch button{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:.15rem .7rem;font:inherit;font-size:.85rem;cursor:pointer}
.nm-ch button.on{background:var(--y);border-color:var(--y);color:var(--on,#fff)}.nm-bi{display:flex;gap:.6rem;align-items:center;flex-wrap:wrap}.nm-bi img{max-width:14rem;max-height:8rem;border:1px solid var(--line);border-radius:6px}
.nm-vs{position:sticky;top:.5rem;min-width:0}.nm-vs iframe{width:100%;height:min(78vh,900px);border:1px solid var(--line);border-radius:calc(10px*var(--rk,1));background:#f1f3f6}
.nm-q{width:100%;box-sizing:border-box;font:inherit}.nm-hin{font-size:.82rem;color:var(--mute)}`;
  document.head.appendChild(s);
}
const nmApps = () => ((data.conf && data.conf.apps) || []).filter((a) => !a.teil);
const nmAppName = (k) => { const a = nmApps().find((x) => x.key === k); return k ? (a ? a.name : k) : 'Überall'; };
const nmM = () => NM.E.meldungen.find((m) => m.k === NM.akt) || null;
const nmKopie = () => JSON.parse(JSON.stringify(NM.E));
const nmDatum = (d) => (d ? d.split('-').reverse().join('.') : '');

async function renderNeumail() {
  nmStil();
  const j = await api('api/neumail');
  Object.assign(NM, { E: j.entwurf, N: j.neuigkeiten, an: j.an, ich: j.ich, mail: j.mail });
  bpVorschlag.listen.nmAn = () => NM.an.map((w) => ({ w }));
  if (!nmM()) NM.akt = (NM.E.meldungen[0] || {}).k || '';
  $('#main').innerHTML = `<div class="stnav"><h1>Neuigkeiten-Mail</h1><p class="mute" style="margin-top:-.4rem">Neue Funktionen – oder solche, die es schon gibt („Schon gewusst?“) – als gestaltete Mail an eine Adresse schicken.</p></div>
    ${NM.mail ? '' : '<p class="err">Der Mailversand ist noch nicht eingerichtet (Einstellungen → Mail &amp; Kalender).</p>'}
    <div class="bar" style="margin-bottom:.8rem"><button class="btn sm" data-nm="frei">＋ Freie Meldung</button><button class="btn sm" data-nm="test"${NM.ich ? '' : ' disabled title="In Mein Konto ist keine E-Mail-Adresse eingetragen"'}>Test an mich</button><button class="btn sm pri" data-nm="senden">✉ Senden …</button><span style="flex:1"></span><button class="btn sm" data-nm="leeren">Neue Mail beginnen</button></div>
    <div class="nm"><div class="nm-li" id="nmLi"><div id="nmDrin" class="nm-li"></div><div class="nm-g">Aus den Neuigkeiten</div><input type="search" class="nm-q" id="nmQ" placeholder="Suchen …" aria-label="Neuigkeiten suchen"><div id="nmListe" class="nm-li"></div></div><div class="nm-ed" id="nmEd"></div><div class="nm-vs"><iframe id="nmVs" title="Vorschau der Mail" sandbox></iframe></div></div>`;
  nmLinks(); nmEditor(); nmVorschau(0);
}
function nmLinks() {
  const M = NM.E.meldungen, drin = new Set(M.filter((m) => m.quelle === 'neu').map((m) => m.nid)), q = NM.q.toLowerCase();
  const N = NM.N.filter((x) => !drin.has(x.id) && (!q || q.split(/\s+/).every((w) => (x.titel + ' ' + x.text + ' ' + nmAppName(x.app)).toLowerCase().includes(w)))).slice(0, 80);
  $('#nmDrin').innerHTML = `<div class="nm-g">In dieser Mail (${M.length})</div>`
    + (M.length ? M.map((m, i) => `<div class="nm-e${m.k === NM.akt ? ' on' : ''}" data-nmk="${esc(m.k)}"><span><b>${esc(m.titel || '(ohne Überschrift)')}</b><small>${m.quelle === 'neu' ? esc(nmAppName(m.app)) : 'frei'} · ${m.schild === 'gewusst' ? 'Schon gewusst?' : 'Neu'}</small></span>
        <span class="nm-k"><button data-nmz="hoch" title="nach oben"${i ? '' : ' disabled'}>↑</button><button data-nmz="runter" title="nach unten"${i < M.length - 1 ? '' : ' disabled'}>↓</button><button data-nmz="weg" title="aus der Mail nehmen">✕</button></span></div>`).join('')
      : '<p class="nm-hin">Noch leer – eine Neuigkeit unten anklicken oder „＋ Freie Meldung“.</p>');
  $('#nmListe').innerHTML = N.map((x) => `<div class="nm-e${x.verschickt ? ' weg' : ''}" data-nmn="${esc(x.id)}" title="In die Mail aufnehmen"><span>${esc(x.titel)}<small>${esc(nmAppName(x.app))} · ${nmDatum(x.datum)}${x.verschickt ? ' · verschickt am ' + nmDatum(x.verschickt) : ''}</small></span><span class="nm-k"><button tabindex="-1">＋</button></span></div>`).join('')
    + (N.length ? '' : '<p class="nm-hin">Nichts gefunden.</p>');
}
function nmEditor() {
  const E = NM.E, m = nmM();
  const ziel = !m ? '' : m.quelle === 'neu'
    ? `<p class="nm-hin">Der Knopf „Im Bauportal ansehen“ öffnet ${esc(nmAppName(m.app))} und zeigt diese Neuigkeit an ihrer Stelle.</p>`
    : `<div class="nm-ch">Knopf „Im Bauportal ansehen“ öffnet: <button data-nm="app">${m.app ? esc(nmAppName(m.app)) : 'keinen Knopf'} ▾</button></div>
       ${m.app ? `<label>Stelle in der App (optional, z. B. #einstellungen-firma)<input data-nmf="hash" value="${esc(m.hash)}" placeholder="#…"></label>` : ''}`;
  $('#nmEd').innerHTML = `<label>An<input data-nmf="an" data-vs="nmAn" type="email" value="${esc(E.an)}" placeholder="name@buero.de" autocomplete="off"></label>
    <label>Betreff<input data-nmf="betreff" value="${esc(E.betreff)}"></label>
    <label>Einleitung (optional)<textarea data-nmf="einleitung" placeholder="Hallo zusammen, …">${esc(E.einleitung)}</textarea></label>
    ${m ? `<div class="nm-bl" id="nmBl">
      <div class="nm-ch">Schild: <button data-nms="neu" class="${m.schild === 'neu' ? 'on' : ''}">Neu</button><button data-nms="gewusst" class="${m.schild === 'gewusst' ? 'on' : ''}">Schon gewusst?</button></div>
      <label>Überschrift<input data-nmf="titel" value="${esc(m.titel)}"></label>
      <label>Erklärung<textarea data-nmf="text">${esc(m.text)}</textarea></label>
      <div><div class="nm-hin" style="margin-bottom:.2rem">Bild (optional) – Datei wählen oder ein Bildschirmfoto mit Strg+V hier einfügen</div>
        <div class="nm-bi">${m.bild ? `<img src="api/neumail/bild/${m.bild}" alt=""><button class="btn sm" data-nm="bildweg">Bild entfernen</button>` : '<button class="btn sm" data-nm="bild">＋ Bild …</button>'}</div></div>
      <label>Schritte (optional, je Zeile einer)<textarea data-nmf="schritte" placeholder="Projekt anlegen&#10;„Projektordner anlegen?“ bestätigen">${esc(m.schritte.join('\n'))}</textarea></label>
      ${ziel}</div>` : ''}`;
}
function nmVorschau(ms = 500) {
  clearTimeout(NM.tV);
  NM.tV = setTimeout(async () => { try { const j = await api('api/neumail/vorschau', 'POST', NM.E); const f = $('#nmVs'); if (f) f.srcdoc = j.html; } catch (e) { toast(e.message, true); } }, ms);
}
function nmSpeichern(sofort) {
  clearTimeout(NM.tS);
  const los = () => api('api/neumail', 'PUT', NM.E).catch((e) => toast(e.message, true));
  if (sofort) return los();
  NM.tS = setTimeout(los, 600);
}
function nmSchritt(text, vorher) {   // Aufnehmen, Entfernen, Verschieben, Bild, Leeren: ein Schritt zurück stellt den ganzen Entwurf wieder her
  const nachher = nmKopie();
  const setzen = (E) => { NM.E = JSON.parse(JSON.stringify(E)); if (!nmM()) NM.akt = (NM.E.meldungen[0] || {}).k || ''; nmSpeichern(true); nmLinks(); nmEditor(); nmVorschau(0); };
  rueckgaengig(text, () => setzen(vorher), 10000, () => setzen(nachher));
}
function nmNeu(m) {
  const vorher = nmKopie();
  m.k = Math.random().toString(36).slice(2, 12);
  NM.E.meldungen.push(m); NM.akt = m.k;
  nmSpeichern(true); nmLinks(); nmEditor(); nmVorschau(0);
  nmSchritt(`Meldung „${m.titel || 'frei'}“ aufgenommen`, vorher);
}
async function nmBild(datei) {
  const m = nmM(); if (!m || !datei) return;
  if (!/^image\/(png|jpe?g|webp|gif)$/.test(datei.type)) return toast('Bitte ein Bild (PNG, JPG, WebP oder GIF) wählen.', true);
  let blob = datei;
  try {   // große Bildschirmfotos auf 1.200 Pixel Breite – die Mail bleibt klein
    const bm = await createImageBitmap(datei);
    if (bm.width > 1200 || datei.size > 1.5e6) {
      const f = Math.min(1, 1200 / bm.width), cv = document.createElement('canvas'); cv.width = Math.round(bm.width * f); cv.height = Math.round(bm.height * f);
      cv.getContext('2d').drawImage(bm, 0, 0, cv.width, cv.height);
      blob = await new Promise((r) => cv.toBlob(r, datei.type === 'image/png' && datei.size < 3e6 ? 'image/png' : 'image/jpeg', 0.86));
    }
  } catch { /* ohne Verkleinern */ }
  const fd = new FormData(); fd.append('bild', blob, 'bild');
  const r = await fetch('api/neumail/bild', { method: 'POST', body: fd }).then((x) => x.json()).catch(() => ({ error: 'Hochladen ging nicht.' }));
  if (r.error) return toast(r.error, true);
  const vorher = nmKopie(); m.bild = r.id;
  nmSpeichern(true); nmEditor(); nmVorschau(0); nmSchritt('Bild eingefügt', vorher);
}
async function nmSenden(test) {
  clearTimeout(NM.tS);
  if (!test) {
    const an = NM.E.an.trim();
    if (!an) { toast('Bitte oben bei „An“ eine Adresse eintragen.', true); const f = document.querySelector('[data-nmf="an"]'); if (f) f.focus(); return; }
    if (!(await bpFrage(`Die Mail mit ${NM.E.meldungen.length} ${NM.E.meldungen.length === 1 ? 'Meldung' : 'Meldungen'} an ${an} senden?`, { ok: 'Senden' }))) return;
  }
  try {
    const r = await api('api/neumail/senden', 'POST', { entwurf: NM.E, test });
    toast(test ? `Test an ${r.an} gesendet.` : `An ${r.an} gesendet – steht im Verlauf von Post & Vorgänge.`);
    if (!test) renderNeumail();
  } catch (e) { toast(e.message, true); }
}
document.addEventListener('input', (e) => {
  const f = e.target.closest('#nmEd [data-nmf], #nmQ'); if (!f || !NM.E) return;
  if (f.id === 'nmQ') { NM.q = f.value; nmLinks(); return; }   // das Suchfeld bleibt stehen, nur die Listen werden neu gezeichnet
  const k = f.dataset.nmf, m = nmM();
  if (['an', 'betreff', 'einleitung'].includes(k)) NM.E[k] = f.value;
  else if (m) m[k] = k === 'schritte' ? f.value.split('\n').map((s) => s.trim()).filter(Boolean) : f.value;
  if (k === 'titel') { const t = document.querySelector(`[data-nmk="${CSS.escape(m.k)}"] b`); if (t) t.textContent = f.value || '(ohne Überschrift)'; }
  nmSpeichern(); nmVorschau();
});
document.addEventListener('paste', (e) => {
  if (!e.target.closest || !e.target.closest('#nmBl') || !e.clipboardData) return;
  const d = [...e.clipboardData.files].find((x) => x.type.startsWith('image/'));
  if (d) { e.preventDefault(); nmBild(d); }
});
document.addEventListener('click', async (e) => {
  if (!NM.E || !e.target.closest('#main')) return;
  const n = e.target.closest('[data-nmn]');
  if (n) { const x = NM.N.find((y) => y.id === n.dataset.nmn); if (x) nmNeu({ quelle: 'neu', nid: x.id, schild: 'neu', titel: x.titel, text: x.text, schritte: [], bild: null, app: x.app, hash: x.hash || '' }); return; }
  const z = e.target.closest('[data-nmz]');
  if (z) {
    const k = z.closest('[data-nmk]').dataset.nmk, M = NM.E.meldungen, i = M.findIndex((m) => m.k === k), vorher = nmKopie(), was = z.dataset.nmz;
    if (was === 'weg') { M.splice(i, 1); if (NM.akt === k) NM.akt = (M[Math.min(i, M.length - 1)] || {}).k || ''; }
    else { const j = was === 'hoch' ? i - 1 : i + 1; [M[i], M[j]] = [M[j], M[i]]; }
    nmSpeichern(true); nmLinks(); nmEditor(); nmVorschau(0);
    nmSchritt(was === 'weg' ? `Meldung „${vorher.meldungen[i].titel}“ aus der Mail genommen` : 'Reihenfolge geändert', vorher);
    return;
  }
  const w = e.target.closest('[data-nmk]');
  if (w) { if (NM.akt !== w.dataset.nmk) { NM.akt = w.dataset.nmk; document.querySelectorAll('#nmDrin [data-nmk]').forEach((x) => x.classList.toggle('on', x === w)); nmEditor(); } return; }
  const s = e.target.closest('[data-nms]');
  if (s) { const m = nmM(); m.schild = s.dataset.nms; s.parentNode.querySelectorAll('[data-nms]').forEach((b) => b.classList.toggle('on', b === s)); nmSpeichern(); nmVorschau(0); nmLinks(); return; }
  const b = e.target.closest('[data-nm]'); if (!b) return;
  const a = b.dataset.nm;
  if (a === 'frei') nmNeu({ quelle: 'frei', nid: '', schild: 'gewusst', titel: '', text: '', schritte: [], bild: null, app: '', hash: '' });
  else if (a === 'test') nmSenden(true);
  else if (a === 'senden') nmSenden(false);
  else if (a === 'bild') { const f = document.createElement('input'); f.type = 'file'; f.accept = 'image/png,image/jpeg,image/webp,image/gif'; f.addEventListener('change', () => nmBild(f.files[0])); f.click(); }
  else if (a === 'bildweg') { const vorher = nmKopie(); nmM().bild = null; nmSpeichern(true); nmEditor(); nmVorschau(0); nmSchritt('Bild entfernt', vorher); }
  else if (a === 'app') {
    const m = nmM();
    pickMenu(b, { search: 'App suchen …', items: [{ title: 'keinen Knopf', value: '', on: !m.app }].concat(nmApps().map((x) => ({ title: x.name, value: x.key, on: x.key === m.app }))),
      onPick: (v) => { m.app = v; if (!v) m.hash = ''; nmSpeichern(); nmEditor(); nmVorschau(0); } });
  } else if (a === 'leeren') {
    if (NM.E.meldungen.length && !(await bpFrage('Neue Mail beginnen? Betreff, Einleitung und Meldungen werden geleert.', { ok: 'Neu beginnen' }))) return;
    const vorher = nmKopie(); NM.E = { an: NM.E.an, betreff: 'Neu im Bauportal', einleitung: '', meldungen: [] }; NM.akt = '';
    nmSpeichern(true); nmLinks(); nmEditor(); nmVorschau(0); nmSchritt('Neue Mail begonnen', vorher);
  }
});
