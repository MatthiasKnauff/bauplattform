"""Ablage aufräumen (Verwaltung → System; GO 05.12.2026, Mock „Ablage aufräumen“): den Dateiserver untersuchen – nur lesen.

Funde je Art (nichts wird verschoben oder gelöscht; die alten PDFs löscht weiter cleanup.py):
  doppelt        gleiche Dateien (Inhalt), auch quer über Projekte, alle Größen – erst nach Größe vorsortiert, dann der Anfang
                 (64 KB) und bei größeren Dateien der ganze Inhalt verglichen (Prüfsumme); je Gruppe zuerst die vermutlich richtige
  ordner         doppelte Ordner: Geschwister mit gleichem Namen bis auf Kürzel und Schreibweise, Ordner im gleichnamigen Ordner,
                 gleicher Inhalt an zwei Stellen (ab 3 Dateien)
  ort            am falschen Ort: Datei mit fremdem Projektkürzel im Namen (anderes als der nächste Ordner mit Kürzel darüber)
  verwaist       Projektordner ohne Projekt im Bauportal, Projekte ohne Ordner, Ordner auf der Freigabe „Bauportal“, die zu keiner
                 Einstellung mehr passen, Wiki-Dateien ohne Eintrag und Einträge ohne Datei
  ohne_nr        Ordner der ersten Ebene ohne Projektkürzel – mit Vorschlag, zu welchem Projekt er gehören könnte
  alt            alte Stände des Bautagebuchs („…_old1“)
  leer           leere Ordner (ohne die Ordner der Projektvorlage), nur der oberste
Zeitraum (06.12.2026): „seit“ – nur Funde, in denen etwas seit dann geändert wurde (Datei: Änderungsdatum; Ordner: das jüngste von
ihm selbst und den Dateien darunter). Gelesen wird trotzdem alles (eine neue Kopie hat oft ein altes Original), verglichen werden
aber nur Größengruppen mit einer jüngeren Datei – so geht eine Untersuchung der letzten Woche viel schneller.
„Kein Problem“ merkt sich ein Fund (Schlüssel aus Art und Pfaden, bp_store „ablagepruefung:ok“) – er kommt nicht wieder.

Ablauf: Die Seite legt einen Auftrag in bp_store („ablagepruefung:auftrag“); der Container „dienste“ (start()) arbeitet ihn im
Hintergrund ab und schreibt den Fortschritt („…:stand“, für den Balken oben, höchstens alle 2 s) und das Ergebnis („…:ergebnis“).
Nur auf Knopfdruck – nie von selbst. Schonend für Dateiserver und Container (05.12.2026, nach dem ersten Einsatz): nach jedem
Ordner eine kurze Pause, Inhalte werden stückweise geprüft (remote.pruefsumme), je Ordner wird für den Vergleich nur eine
Prüfsumme über seine Dateien gehalten – nie Listen oder ganze Dateien im Speicher. Auf dem Testserver wird die Ablage ohnehin nur gelesen.
Die Auswertung (auswerten) ist reine Logik ohne Dateiserver – geprüft in tools/tests/einheit/bautagebuch_ablagepruefung.py.
"""
import difflib
import hashlib
import json
import re
import threading
import time
import unicodedata
from collections import defaultdict
from datetime import datetime

from bpcore import fehler
from . import db, remote, settings, sync
from .cleanup import OLD
from .ordnerschema import stamm

AUFTRAG, STAND, ERGEBNIS, OK, HALT = ("ablagepruefung:" + k for k in ("auftrag", "stand", "ergebnis", "ok", "halt"))
ARTEN = {"doppelt": "Doppelte Dateien", "ordner": "Doppelte Ordner", "ort": "Am falschen Ort", "verwaist": "Verwaist",
         "ohne_nr": "Ohne Projektnummer", "alt": "Alte PDFs (_old)", "leer": "Leere Ordner"}
SKIP = ("$recycle.bin", "#recycle", "@eadir", ".snapshot", "papierkorb", "_fassungen", "system volume information")
UNWICHTIG = re.compile(r"^(thumbs\.db|desktop\.ini|\.ds_store|~\$.*|\._.*)$", re.I)
CODE = re.compile(r"^([A-Za-z]{1,3}\d{2,5})(?:\.\d+)*(?=$|[\s._-])")   # „A483“, „A450.7“ – nicht „2026-11-12“ oder „EG“
ANFANG = 65536
PAUSE = 0.02   # Sekunden nach jedem gelesenen Ordner – der Dateiserver bleibt für alle anderen schnell
TAKT = 2.0     # Fortschritt höchstens so oft (Sekunden) in die Datenbank
HOECHSTENS = 3000   # Funde je Art, die gespeichert werden (die Zahl stimmt trotzdem)
ZEITRAUM = {"tag": 1, "woche": 7, "monat": 30, "jahr": 365}   # Tage zurück; dazu „frei“ (ab Datum) und „alles“


def haupt(name):
    """Hauptkürzel am Anfang eines Namens: „A450.7 Kordts“ → „A450“, „Grundriss“ → „“."""
    m = CODE.match((name or "").strip())
    return m.group(1).upper() if m else ""


def norm(name):
    """Ordnername ohne Kürzel, Groß/Klein, Umlaute und Satzzeichen: „A483 8.Fotos+Bautagebuch“ → „8fotosbautagebuch“."""
    n = stamm(name).lower()
    for x, y in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        n = n.replace(x, y)
    n = unicodedata.normalize("NFKD", n)
    return re.sub(r"[^a-z0-9]", "", "".join(ch for ch in n if not unicodedata.combining(ch)))


def seit_aus(zeitraum, ab="", jetzt=None):
    """Zeitraum der Seite → Zeitpunkt (Sekunden) oder None = alles. frei: ab einem Tag (JJJJ-MM-TT, 0 Uhr)."""
    if zeitraum in ZEITRAUM:
        return (jetzt or time.time()) - ZEITRAUM[zeitraum] * 86400
    if zeitraum == "frei":
        try:
            return datetime.strptime(str(ab)[:10], "%Y-%m-%d").timestamp()
        except ValueError:
            raise ValueError("Bitte ein Datum wählen, ab dem untersucht werden soll.") from None
    return None


def schluessel(art, pfade):
    return art + ":" + hashlib.sha1("\n".join(sorted(pfade)).encode("utf-8", "surrogatepass")).hexdigest()[:16]


# ---------------------------------------------------------------- Einlesen (Dateiserver)
def _zeit(e):
    """Datum eines Eintrags: das jüngere aus Änderung und Erstellung – eine frische Kopie zählt als neu (und nie als Original)."""
    return round(max(float(e.get("mtime") or 0), float(e.get("ctime") or 0)))


def einlesen(t, teile, vorn, dateien, ordner, abbruch=None, pause=0.0, zeiten=None):
    """Ordner rekursiv lesen. dateien: [(pfad, groesse, mtime)], ordner: {pfad: Anzahl Dateien darin (direkt)}; vorn = Pfadvorsilbe;
    zeiten: {pfad: Änderungszeit} der Unterordner (für den Zeitraum)."""
    stapel = [list(teile)]
    while stapel:
        if abbruch and abbruch():
            return False
        rel = stapel.pop()
        key = vorn + "/".join(rel)
        ordner.setdefault(key, 0)
        for e in t.listdir("/".join(rel)):
            n = e["name"]
            if e["dir"]:
                if n.lower() not in SKIP and not n.startswith((".", "~")):
                    stapel.append(rel + [n])
                    if zeiten is not None:
                        zeiten[vorn + "/".join(rel + [n])] = _zeit(e)
            elif not UNWICHTIG.match(n):
                dateien.append((vorn + "/".join(rel + [n]), int(e["size"] or 0), _zeit(e)))
                ordner[key] += 1
        if pause:
            time.sleep(pause)
    return True


def gleiche_dateien(dateien, pruefsumme, fortschritt=None, seit=None):
    """Gruppen gleicher Dateien: nach Größe vorsortiert, dann Anfang (64 KB), bei größeren der ganze Inhalt; mit seit nur Größen,
    unter denen eine Datei seit dann geändert wurde.
    pruefsumme(pfad, limit) → Prüfsumme (stückweise gelesen) oder None, wenn die Datei nicht lesbar ist."""
    nach_groesse = defaultdict(list)
    for d in dateien:
        if d[1] > 0:
            nach_groesse[d[1]].append(d)
    kandidaten = [g for g in nach_groesse.values() if len(g) > 1 and (not seit or any(d[2] >= seit for d in g))]
    gesamt, n, gruppen = sum(len(g) for g in kandidaten), 0, []

    def pruef(d, limit):
        return pruefsumme(d[0], limit)

    for g in sorted(kandidaten, key=lambda g: -g[0][1]):
        anfang = defaultdict(list)
        for d in g:
            h = pruef(d, ANFANG)
            n += 1
            if h:
                anfang[h].append(d)
        if fortschritt:
            fortschritt(n, gesamt)
        for teil in anfang.values():
            if len(teil) < 2:
                continue
            if teil[0][1] <= ANFANG:
                gruppen.append(teil)
                continue
            ganz = defaultdict(list)
            for d in teil:
                h = pruef(d, None)
                if h:
                    ganz[h].append(d)
            gruppen += [x for x in ganz.values() if len(x) > 1]
    return gruppen


# ---------------------------------------------------------------- Auswerten (reine Logik)
def _code_ueber(pfad):
    """Hauptkürzel des nächsten Ordners mit Kürzel über der Datei (von unten gesucht)."""
    for teil in reversed(pfad.split("/")[:-1]):
        k = haupt(teil)
        if k:
            return k
    return ""


def _original(gruppe):
    """Vermutlich richtige Datei zuerst: Kürzel im Namen passt zum Ordner, dann die älteste, dann der kürzeste Pfad."""
    def wert(d):
        name = d[0].rsplit("/", 1)[-1]
        passt = 0 if haupt(name) and haupt(name) == _code_ueber(d[0]) else 1
        return (passt, d[2], len(d[0]), d[0])
    return sorted(gruppe, key=wert)


def _hinweis(o, d):
    teile_o, teile_d = o[0].split("/"), d[0].split("/")
    if teile_o[0] != teile_d[0]:
        return "anderes Projekt" if haupt(teile_d[0]) or haupt(teile_o[0]) else "anderer Ordner oben"
    if any(norm(a) and norm(a) == norm(b) for a, b in zip(teile_d[:-2], teile_d[1:-1])):
        return "doppelter Ordner"
    if teile_o[-1] != teile_d[-1]:
        return "anderer Name"
    return "andere Stelle"


def auswerten(dateien, ordner, projekte, gruppen, portal=None, vorlage_stems=(), zeiten=None, seit=None):
    """→ {art: [fund]}. projekte: [{id, name, code, folder, archived}]; portal: {ordner_soll, oben, wiki, wiki_dateien, wiki_db} oder None;
    zeiten: {ordner: Änderungszeit}; seit: nur Funde mit einer Änderung seit dann (Ordner bekommen ihr jüngstes Datum).
    Fund: {schluessel, titel, text, zeilen: [{pfad, groesse, mtime, hinweis}]}."""
    F = {k: [] for k in ARTEN}

    def fund(art, titel, text, zeilen):
        F[art].append({"schluessel": schluessel(art, [z["pfad"] for z in zeilen] or [titel]), "titel": titel, "text": text, "zeilen": zeilen})

    def zeile(d, hinweis=""):
        return {"pfad": d[0], "groesse": d[1], "mtime": d[2], "hinweis": hinweis}

    # doppelte Dateien
    for g in sorted(gruppen, key=lambda g: -g[0][1] * (len(g) - 1)):
        g = _original(g)
        fund("doppelt", f"{g[0][0].rsplit('/', 1)[-1]} · {len(g)} Kopien", "",
             [zeile(g[0], "vermutlich richtig")] + [zeile(d, _hinweis(g[0], d)) for d in g[1:]])

    # Ordnerbaum: Dateien darunter (gesamt) und je Ordner eine Prüfsumme über seinen Inhalt (Pfad darin und Größe, Reihenfolge egal) –
    # nur zwei Zahlen je Ordner, keine Listen (bei einem ganzen Dateiserver wären das Millionen Einträge)
    unter = defaultdict(int)
    sig = defaultdict(int)
    neu = defaultdict(int, zeiten or {})   # jüngstes Datum je Ordner: er selbst oder eine Datei darunter
    for p, gr, mt in dateien:
        teile = p.split("/")
        for i in range(1, len(teile)):
            o = "/".join(teile[:i])
            unter[o] += 1
            if mt > neu[o]:
                neu[o] = mt
            sig[o] ^= int.from_bytes(hashlib.sha1(f"{'/'.join(teile[i:])}\0{gr}".encode("utf-8", "surrogatepass")).digest()[:8], "big")
    kinder = defaultdict(list)
    for o in ordner:
        if "/" in o:
            kinder[o.rsplit("/", 1)[0]].append(o)
        elif o:
            kinder[""].append(o)

    # doppelte Ordner: Geschwister mit gleichem Namen bis auf Kürzel/Schreibweise, Ordner im gleichnamigen Ordner, gleicher Inhalt
    gemeldet = set()
    for eltern, L in kinder.items():
        nach = defaultdict(list)
        for o in L:
            k = norm(o.rsplit("/", 1)[-1])
            if k and len(k) >= 3:
                nach[k].append(o)
        for k, gl in nach.items():
            if len(gl) > 1:
                fund("ordner", " · ".join(o.rsplit("/", 1)[-1] for o in sorted(gl)), "gleicher Name bis auf Kürzel und Schreibweise",
                     [{"pfad": o, "groesse": unter[o], "mtime": 0, "hinweis": f"{unter[o]} Dateien"} for o in sorted(gl)])
                gemeldet.update(gl)
    for o in ordner:
        if "/" in o:
            vater, name = o.rsplit("/", 1)
            if norm(name) and norm(name) == norm(vater.rsplit("/", 1)[-1]) and o not in gemeldet:
                fund("ordner", f"{name} im gleichnamigen Ordner", "Ordner im Ordner mit demselben Namen",
                     [{"pfad": o, "groesse": unter[o], "mtime": 0, "hinweis": f"{unter[o]} Dateien"}])
                gemeldet.add(o)
    gleich = defaultdict(list)
    for o, x in sig.items():
        if unter[o] >= 3:
            gleich[(unter[o], x)].append(o)
    for gl in gleich.values():
        gl = sorted(gl, key=lambda o: (o.count("/"), o))
        # nur die obersten: ein Ordner, dessen Eltern schon gleich sind, zählt nicht noch einmal
        gl = [o for o in gl if not any(o.startswith(x + "/") for x in gl if x != o)]
        if len(gl) > 1 and not all(o in gemeldet for o in gl):
            fund("ordner", f"{gl[0].rsplit('/', 1)[-1]} · gleicher Inhalt an {len(gl)} Stellen", f"{unter[gl[0]]} gleiche Dateien",
                 [{"pfad": o, "groesse": unter[o], "mtime": 0, "hinweis": f"{unter[o]} Dateien"} for o in gl])

    # am falschen Ort: fremdes Kürzel im Dateinamen
    for d in dateien:
        name = d[0].rsplit("/", 1)[-1]
        k, k_ord = haupt(name), _code_ueber(d[0])
        if k and k_ord and k != k_ord and not d[0].startswith("Bauportal:"):
            fund("ort", name, f"Kürzel {k} im Namen, liegt bei {k_ord}", [zeile(d, f"gehört vermutlich zu {k}")])

    # verwaist und ohne Projektnummer (erste Ebene)
    codes = {p["code"].upper(): p for p in projekte if p.get("code")}
    oben = [o for o in ordner if o and "/" not in o and not o.startswith("Bauportal:")]
    namen = {p["id"]: norm(p["name"]) for p in projekte}
    for o in sorted(oben):
        k = haupt(o)
        if k and k not in codes:
            fund("verwaist", o, "Projektordner ohne Projekt im Bauportal", [{"pfad": o, "groesse": unter[o], "mtime": 0, "hinweis": f"{unter[o]} Dateien"}])
        elif not k and "projektvorlage" not in o.lower():
            n = norm(o)
            best = max(projekte, key=lambda p: difflib.SequenceMatcher(None, n, namen[p["id"]]).ratio(), default=None)
            r = difflib.SequenceMatcher(None, n, namen[best["id"]]).ratio() if best else 0
            fund("ohne_nr", o, f"vermutlich {best['name']}" if r >= 0.6 else "kein passendes Projekt gefunden",
                 [{"pfad": o, "groesse": unter[o], "mtime": 0, "hinweis": f"{unter[o]} Dateien"}])
    da = {haupt(o) for o in oben}
    for p in projekte:
        if p.get("code") and not p.get("archived") and p["code"].upper() not in da and haupt(p["code"]):
            fund("verwaist", p["name"], "Projekt im Bauportal ohne Ordner auf dem Dateiserver", [{"pfad": p["name"], "groesse": 0, "mtime": 0, "hinweis": "Ordner fehlt"}])

    # Freigabe „Bauportal“
    if portal:
        for o in portal["oben"]:
            if o not in portal["ordner_soll"]:
                pf = "Bauportal:" + o
                fund("verwaist", f"Bauportal\\{o}", "Ordner auf der Freigabe „Bauportal“, der zu keiner Einstellung mehr passt",
                     [{"pfad": pf, "groesse": unter[pf], "mtime": 0, "hinweis": f"{unter[pf]} Dateien"}])
        w = "Bauportal:" + portal["wiki"] + "/"
        db_pfade = set(portal["wiki_db"])
        for d in dateien:
            if d[0].startswith(w) and d[0][len(w):] not in db_pfade and not d[0].endswith("LIESMICH.txt"):
                fund("verwaist", d[0][len(w):], "Datei im Wiki-Ordner ohne Wiki-Eintrag", [zeile(d, "kein Eintrag")])
        vorhanden = {d[0][len(w):] for d in dateien if d[0].startswith(w)}
        for p in sorted(db_pfade - vorhanden):
            fund("verwaist", p, "Wiki-Eintrag verweist auf eine Datei, die es nicht gibt", [{"pfad": w + p, "groesse": 0, "mtime": 0, "hinweis": "Datei fehlt"}])

    # alte Stände
    for d in dateien:
        m = OLD.match(d[0].rsplit("/", 1)[-1])
        if m and (m.group("ext") or "").lower() == ".pdf":
            fund("alt", d[0].rsplit("/", 1)[-1], "alter Stand des Bautagebuchs", [zeile(d)])
    for o in ordner:
        m = OLD.match(o.rsplit("/", 1)[-1])
        if o and m and not m.group("ext"):
            fund("alt", o.rsplit("/", 1)[-1], "alter Fototag-Ordner", [{"pfad": o, "groesse": unter[o], "mtime": 0, "hinweis": f"{unter[o]} Dateien"}])

    # leere Ordner (nur der oberste, ohne die der Projektvorlage)
    stems = {norm(s) for s in vorlage_stems}
    leer = sorted(o for o in ordner if o and not unter[o] and "/" in o and norm(o.rsplit("/", 1)[-1]) not in stems
                  and "projektvorlage" not in o.lower())
    leer_menge = set(leer)
    for o in leer:
        if o.rsplit("/", 1)[0] in leer_menge:
            continue
        fund("leer", o.rsplit("/", 1)[-1], "", [{"pfad": o, "groesse": 0, "mtime": 0, "hinweis": "leer"}])

    # Ordner bekommen ihr jüngstes Datum; mit Zeitraum bleiben nur Funde mit einer Änderung seit dann
    for L in F.values():
        for f in L:
            for z in f["zeilen"]:
                if not z["mtime"]:
                    z["mtime"] = neu.get(z["pfad"], 0)
    if seit:
        for art in F:
            F[art] = [f for f in F[art] if any(z["mtime"] >= seit for z in f["zeilen"])]
    return F


# ---------------------------------------------------------------- Speicher und Auftrag
def _lies(c, key, leer=None):
    r = c.execute("SELECT data FROM bp_store WHERE key=?", (key,)).fetchone()
    try:
        return json.loads(r["data"]) if r else leer
    except (TypeError, ValueError):
        return leer


def _setze(c, key, d, wer="ablagepruefung"):
    z = datetime.now().isoformat(timespec="seconds")
    c.execute("INSERT INTO bp_store(key, data, updated, updated_by) VALUES(?,?,?,?) ON CONFLICT (key) DO UPDATE SET data=EXCLUDED.data, "
              "updated=EXCLUDED.updated, updated_by=EXCLUDED.updated_by", (key, json.dumps(d), z, wer))


def _weg(c, key):
    c.execute("DELETE FROM bp_store WHERE key=?", (key,))


def auftrag(c, wer, bereich="alles", project_id=None, seit=None):
    """Untersuchung anmelden (läuft schon eine, bleibt es bei ihr); seit = nur Änderungen seit dann (Sekunden) oder None."""
    if _lies(c, STAND, {}).get("laeuft"):
        return False
    _setze(c, AUFTRAG, {"wer": wer, "bereich": bereich, "project_id": project_id, "seit": seit, "zeit": datetime.now().isoformat(timespec="seconds")}, wer)
    _setze(c, STAND, {"laeuft": True, "wartet": True, "text": "wartet auf den Dienst …", "prozent": 0})
    _weg(c, HALT)
    return True


def anhalten(c):
    _setze(c, HALT, {"zeit": datetime.now().isoformat(timespec="seconds")})


def ok_setzen(c, key, an, wer):
    ok = set(_lies(c, OK, []))
    (ok.add if an else ok.discard)(key)
    _setze(c, OK, sorted(ok), wer)


def lesen(c, mit_ok=False):
    """Für die Seite: Stand, Ergebnis (ohne „Kein Problem“, außer mit_ok) und Zahlen je Art."""
    erg, ok = _lies(c, ERGEBNIS), set(_lies(c, OK, []))
    stand = _lies(c, STAND, {})
    if erg:
        for art, L in erg["funde"].items():
            for f in L:
                f["ok"] = f["schluessel"] in ok
            erg["zahlen"][art] = sum(1 for f in L if not f["ok"]) + max(0, erg["gesamt"].get(art, 0) - len(L))
            if not mit_ok:
                erg["funde"][art] = [f for f in L if not f["ok"]]
    return {"stand": stand, "ergebnis": erg, "arten": ARTEN, "nur_lesen": remote.NUR_LESEN}


# ---------------------------------------------------------------- Durchführen (Container „dienste“)
def _projekte(c):
    return [{"id": r["id"], "name": r["name"], "code": sync.code_of(r), "folder": r["folder"] or "", "archived": bool(r["archived"])}
            for r in c.execute("SELECT id, name, folder, archived FROM projects ORDER BY name")]


def durchfuehren(a):
    """Einen Auftrag abarbeiten – schreibt Fortschritt und Ergebnis."""
    from . import bauportal
    t0 = time.time()
    with db.tx() as c:
        conf = settings.all(c)
        projekte = _projekte(c)
        wiki_db = [r["pfad"] for r in c.execute("SELECT pfad FROM wiki_datei WHERE deleted=''")]

    zuletzt = [0.0]

    def stand(**k):
        if time.time() - zuletzt[0] < TAKT:
            return
        zuletzt[0] = time.time()
        with db.tx() as c:
            _setze(c, STAND, {"laeuft": True, "start": datetime.fromtimestamp(t0).isoformat(timespec="seconds"), "wer": a.get("wer", ""), **k})

    gehalten = [False, 0.0]

    def halt():
        if not gehalten[0] and time.time() - gehalten[1] >= TAKT:
            gehalten[1] = time.time()
            with db.tx() as c:
                gehalten[0] = _lies(c, HALT) is not None
        return gehalten[0]

    if not sync.enabled(conf):
        raise ValueError("Die Ablage auf dem Dateiserver ist nicht eingerichtet (Verwaltung → Einstellungen → Ablage).")
    t = remote.open_target(conf)
    oben = sorted(e["name"] for e in t.listdir("") if e["dir"] and e["name"].lower() not in SKIP and not e["name"].startswith((".", "~", "$")))
    if a.get("bereich") == "projekt" and a.get("project_id"):
        p = next((p for p in projekte if p["id"] == a["project_id"]), None)
        oben = [o for o in oben if p and haupt(o) and haupt(o) == haupt(p["code"])]
    pt = None
    try:
        pt = bauportal.ziel(conf) if a.get("bereich") != "projekt" else None
    except Exception as e:   # noqa: BLE001 – ohne Freigabe „Bauportal“ wird nur die Ablage untersucht
        fehler.still("dienste", "Ablage aufräumen: Freigabe Bauportal", e)
    einheiten = [("ablage", o) for o in oben] + ([("portal", "")] if pt else [])
    dateien, ordner, fehlt, zeiten, seit = [], {}, [], {}, a.get("seit")
    for i, (art, o) in enumerate(einheiten):
        if halt():
            break
        stand(phase="lesen", prozent=round(80 * i / max(1, len(einheiten))), text=f"Ordner {i + 1} von {len(einheiten)} · {o or 'Freigabe Bauportal'}",
              dateien=len(dateien), fehlt=len(fehlt))
        try:
            if art == "ablage":
                einlesen(t, [o], "", dateien, ordner, halt, PAUSE, zeiten)
            else:
                einlesen(pt, [], "Bauportal:", dateien, ordner, halt, PAUSE, zeiten)
        except Exception as e:   # noqa: BLE001 – ein nicht erreichbarer Ordner hält die übrigen nicht auf
            fehlt.append(f"{o or 'Bauportal'}: {sync._msg(e)}")
    angehalten = halt()

    def summe(pfad, limit):
        try:
            if pfad.startswith("Bauportal:"):
                return pt.pruefsumme(pfad[len("Bauportal:"):], limit)
            return t.pruefsumme(pfad, limit)
        except Exception:   # noqa: BLE001 – nicht lesbare Datei (gesperrt, gerade gelöscht) zählt nicht als gleich
            return None
    gruppen = [] if angehalten else gleiche_dateien(dateien, summe, lambda n, g: stand(
        phase="vergleichen", prozent=80 + round(19 * n / max(1, g)), text=f"Inhalte vergleichen: {n} von {g} Dateien", dateien=len(dateien), fehlt=len(fehlt)), seit)
    vorlage = [o for o in ordner if "projektvorlage" in o.lower()]
    stems = {o.rsplit("/", 1)[-1] for o in ordner if any(o.startswith(v + "/") for v in vorlage if "/" not in v)}
    portal = None
    if pt:
        oben_p = sorted({o[len("Bauportal:"):].split("/")[0] for o in ordner if o.startswith("Bauportal:") and o != "Bauportal:"})
        portal = {"ordner_soll": set(bauportal.ordner_namen(conf)), "oben": oben_p, "wiki": bauportal.wiki_ordner(conf), "wiki_db": wiki_db}
    F = auswerten(dateien, {o: n for o, n in ordner.items() if o and o != "Bauportal:"}, projekte, gruppen, portal, stems, zeiten, seit)
    erg = {"zeit": datetime.now().isoformat(timespec="seconds"), "start": datetime.fromtimestamp(t0).isoformat(timespec="seconds"),
           "dauer": round(time.time() - t0), "wer": a.get("wer", ""), "bereich": a.get("bereich", "alles"), "seit": seit, "angehalten": angehalten,
           "ordner": len(einheiten), "dateien": len(dateien), "bytes": sum(d[1] for d in dateien), "fehlt": fehlt,
           "gesamt": {k: len(v) for k, v in F.items()}, "zahlen": {}, "funde": {k: v[:HOECHSTENS] for k, v in F.items()}}
    with db.tx() as c:
        _setze(c, ERGEBNIS, erg)
        _setze(c, STAND, {"laeuft": False})
        _weg(c, AUFTRAG)
        _weg(c, HALT)
    return erg


def _runde():
    with db.tx() as c:
        if not c.execute("SELECT pg_try_advisory_xact_lock(hashtext('ablagepruefung')) AS ok").fetchone()["ok"]:
            return
        a = _lies(c, AUFTRAG)
        if not a or a.get("in_arbeit"):
            return
        a["in_arbeit"] = True
        _setze(c, AUFTRAG, a)
    try:
        durchfuehren(a)
    except Exception as e:   # noqa: BLE001 – Meldung auf der Seite
        fehler.still("dienste", "Ablage aufräumen", e)
        with db.tx() as c:
            _setze(c, STAND, {"laeuft": False, "fehler": sync._msg(e)})
            _weg(c, AUFTRAG)


def start():
    """Im Container „dienste“: alle 15 s nach einem Auftrag sehen. Eine Untersuchung, die beim Neustart lief, beginnt nicht von
    selbst neu – sie gilt als abgebrochen und lässt sich auf der Seite wieder starten."""
    with db.tx() as c:
        if _lies(c, AUFTRAG) or _lies(c, STAND, {}).get("laeuft"):
            _weg(c, AUFTRAG)
            _setze(c, STAND, {"laeuft": False, "fehler": "Neustart der Dienste – bitte neu starten."})
        _weg(c, "ablagepruefung:erste")

    def schleife():
        time.sleep(60)
        while True:
            try:
                _runde()
            except Exception as e:   # noqa: BLE001
                fehler.still("dienste", "Ablage aufräumen (Auftrag)", e)
            time.sleep(15)
    threading.Thread(target=schleife, daemon=True, name="ablagepruefung").start()
