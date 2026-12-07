"""PDF-Editor mit dem Bauportal verbinden (04.12.2026, vorläufig bis Dateien & Pläne im Neuaufbau laufen) – dieselben Wege wie im Neuaufbau,
damit der Editor beide gleich behandelt:

POST /pdfeditor/verbinden {name}           → {code, pruefzahl, adresse}: der Editor öffnet adresse im Browser
GET  /pdfeditor/bestaetigen/<code>         Seite im Browser: angemeldet, gleiche Prüfzahl → „Verbinden“ (POST dieselbe Adresse)
GET  /pdfeditor/verbinden/<code>           → {fertig: false} bzw. einmal {fertig: true, token, wer}
GET|DELETE /pdfeditor/konto                wer bin ich / Verbindung trennen
GET  /pdfeditor/konto/projekte             Projekte, die man sehen darf (wie die Projektauswahl)
GET  /pdfeditor/konto/plaene?projekt=      Pläne wie in „Pläne & Dateien“ (planname.ordnen), neuester Stand zuerst
GET  /pdfeditor/konto/liste?projekt=&pfad= Ordnerinhalt aus „Alle Dateien“ (nachts eingelesen)
POST /pdfeditor/konto/oeffnen {projekt, pfad}   → {adresse}: Planbeschreibung wie beim Knopf in der PDF-Ansicht (pdfeditor.py)
POST /pdfeditor/konto/teilen {name, inhalt}     eigene Datei als gemeinsame Skizze → {adresse}
POST /pdfeditor/konto/office {projekt, pfad}    Word/Excel … in Bauportal Office → {url, token, ttl, schreiben, herkunft} (wie „Pläne & Dateien“)
GET  /pdfeditor/konto/office/vorlagen           → {arten, ordner, vorlagen}: was „＋ Neu ▾“ in „Pläne & Dateien“ anbietet
POST /pdfeditor/konto/office/neu {projekt, ordner, name, art | vorlage}   neue Datei im Ordner → {pfad, testserver}
GET  /pdfeditor/konto/einladungen, POST …/<id>/erledigt   Einladungen zum Skizzieren – der Editor öffnet sie gleich

Der Schlüssel des Editors ist eine Sitzung (sso_sessions, app „pdfeditor“, 30 Tage ab letzter Nutzung) – so gelten Sperren und
„überall abmelden“ mit, und das Bautagebuch (es kennt die Ablage) wird mit derselben Anmeldung gefragt. Der Vorgang des Verbindens
liegt in bp_store (mehrere Prozesse), 5 Minuten lang.
"""
import base64, html, json, os, re, secrets, time, urllib.error, urllib.parse, urllib.request

from flask import Response, jsonify, redirect, request

from . import db, pdfeditor, planname, skizze, sso

VORGANG = 300   # Sekunden, die ein Verbinden offen bleibt
SCHLUESSEL = "pdfeditor:verbinden:"   # + Code


def _jetzt():
    return int(time.time())


def _basis():
    """Adresse des Bauportals, wie der Browser bzw. Editor sie benutzt (hinter dem Nginx: Protokoll aus X-Forwarded-Proto)."""
    proto = (request.headers.get("X-Forwarded-Proto") or request.scheme).split(",")[0].strip()
    return f"{proto}://{request.host}"


def _vorgang(c, code):
    if not re.fullmatch(r"[\w-]{16,40}", code or ""):
        return None
    r = c.execute("SELECT data FROM bp_store WHERE key=?", (SCHLUESSEL + code,)).fetchone()
    v = json.loads(r["data"]) if r else None
    return v if v and v.get("bis", 0) >= _jetzt() else None


def _speichern(c, code, v):
    c.execute("INSERT INTO bp_store(key, data, updated, updated_by) VALUES(?,?,?,?) ON CONFLICT (key) DO UPDATE SET data=EXCLUDED.data, updated=EXCLUDED.updated",
              (SCHLUESSEL + code, json.dumps(v), str(_jetzt()), "pdfeditor"))


def _editor():
    """(Person, Schlüssel) zum Schlüssel im Kopf „Authorization: Bearer …“ – nur Sitzungen des Editors."""
    m = re.fullmatch(r"Bearer ([\w-]{20,100})", request.headers.get("Authorization") or "")
    if not m:
        return None, None
    with db.tx() as c:
        u = sso.lookup(c, m.group(1))
        ok = u and c.execute("SELECT 1 FROM sso_sessions WHERE token_hash=? AND app='pdfeditor'", (sso._h(m.group(1)),)).fetchone()
    return (u, m.group(1)) if ok else (None, None)


def _bt(tok, pfad, roh=False, body=None):
    """Bautagebuch (kennt die Ablage) mit der Anmeldung des Editors fragen (mit body: POST als JSON)."""
    base = os.environ.get("BAUTAGEBUCH_INTERNAL", "http://bautagebuch:8000").rstrip("/")
    kopf = {"Cookie": f"{sso.COOKIE}={tok}", **({"Content-Type": "application/json"} if body is not None else {})}
    req = urllib.request.Request(base + pfad, headers=kopf, data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            d = r.read()
            return d if roh else json.loads(d.decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode() or "{}").get("error")
        except ValueError:
            msg = None
        raise ValueError(msg or f"Bautagebuch antwortet mit Fehler {e.code}")
    except (urllib.error.URLError, OSError) as e:
        raise ValueError("Bautagebuch nicht erreichbar: " + str(e)[:120])


def _sieht(c, u, pid):
    """Projekt, wenn die Person es sehen darf (wie die Projektauswahl: Projektleitung oder ohne Leitung, Administrator:innen alle)."""
    r = c.execute("SELECT id, name, leaders, archived FROM projects WHERE id=?", (pid,)).fetchone()
    if not r:
        return None
    try:
        lead = json.loads(r["leaders"] or "[]") or []
    except ValueError:
        lead = []
    return r if u["is_admin"] or not lead or u["id"] in lead else None


def _adresse(c, u, sid):
    return f"{_basis()}/api/bp/pdfeditor/{pdfeditor.token(c, u, sid)}"


def _skizze_fuer(c, u, name, pdf):
    """Skizze zu einer Datei: die dauerhafte (gemeinsame Markierungen am Plan), sonst eine eigene zu diesem Inhalt, sonst neu."""
    import hashlib
    h = hashlib.sha256(pdf).hexdigest()
    sid = skizze.dauerhaft_fuer(c, h, name, len(pdf))
    if not sid:
        r = c.execute("SELECT id FROM skizze WHERE hash=? AND owner=? ORDER BY updated DESC LIMIT 1", (h, u["id"])).fetchone()
        sid = r["id"] if r else skizze.neu(c, u, name, pdf)
    if not skizze.darf(c, sid, u):
        skizze.beitreten(c, sid, u)
    return sid


def plaene_aus(dateien_, cf, zuordnung):
    """Pläne wie in „Pläne & Dateien“ → [{nr, titel, gewerk, staende: [{index, pfad, geaendert}]}], nur Stände mit PDF, neuester zuerst."""
    aus = []
    for x in planname.ordnen(dateien_, cf, zuordnung)[0]:
        st = [{"index": s["index"], "pfad": s["pdf"]["pfad"], "geaendert": str(s["pdf"].get("mtime") or "")} for s in x["staende"] if s.get("pdf")]
        if st:
            aus.append({"nr": x["nr"], "titel": x["titel"], "gewerk": x.get("gewerk") or "", "staende": st})
    return aus


def ordner_inhalt(res, unter):
    """Einträge eines Ordners aus der Liste von „Alle Dateien“ ({ordner: [Pfade], dateien: [[Pfad, Größe, mtime]]}): Ordner zuerst."""
    vorn = unter + "/" if unter else ""
    ordner, dateien_ = set(), []
    for o in res.get("ordner") or []:
        if o.startswith(vorn) and o != unter:
            ordner.add(o[len(vorn):].split("/", 1)[0])
    for pfad, groesse, mtime in res.get("dateien") or []:
        if pfad.startswith(vorn):
            rest = pfad[len(vorn):]
            if "/" in rest:
                ordner.add(rest.split("/", 1)[0])
            else:
                dateien_.append({"name": rest, "ordner": False, "groesse": groesse, "geaendert": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(mtime or 0))})
    return [{"name": n, "ordner": True, "groesse": 0, "geaendert": ""} for n in sorted(ordner, key=str.lower)] + sorted(dateien_, key=lambda x: x["name"].lower())


DABEI_MS = 15000   # wer in den letzten Sekunden nachgefragt oder gezeigt hat, ist „dabei“


def runde(c, sid, ich):
    """Wer an der Skizze arbeitet: Teilnehmer:innen, Eingeladene und Gäste mit Stand – dabei · eingeladen · war dabei."""
    r = c.execute("SELECT owner, owner_name, teilnehmer FROM skizze WHERE id=?", (sid,)).fetchone()
    jetzt = int(time.time() * 1000)
    cur = {x["uid"]: x for x in c.execute("SELECT uid, name, farbe, t FROM skizze_cursor WHERE skizze_id=?", (sid,))}
    offen = {x["an"]: x["von"] for x in c.execute("SELECT an, von FROM skizze_einladung WHERE skizze_id=? AND erledigt=0", (sid,))}
    try:
        teil = json.loads(r["teilnehmer"] or "[]")
    except ValueError:
        teil = []
    ids = list(dict.fromkeys([r["owner"], *teil, *offen.keys()]))
    namen = {u["id"]: skizze.name_von(u) for u in c.execute(f"SELECT * FROM users WHERE id IN ({','.join('?' * len(ids))})", ids)} if ids else {}
    aus = []
    for uid in ids + [g for g in cur if g < 0]:   # Gäste über den freien Link: negative Nummern, nur solange sie da waren
        z = cur.get(uid)
        da = bool(z) and jetzt - z["t"] < DABEI_MS
        stand = "dabei" if da else "eingeladen" if uid in offen else "war dabei" if z or uid in teil else "eingeladen"
        aus.append({"id": str(uid), "name": (z["name"] if z else None) or namen.get(uid) or "?", "stand": stand, "ich": uid == ich["id"],
                    "farbe": z["farbe"] if z else skizze.farbe_von(r, uid), "gast": uid < 0, "besitzer": uid == r["owner"],
                    **({"von": offen[uid]} if uid in offen and not da else {})})
    rang = {"dabei": 0, "eingeladen": 1, "war dabei": 2}
    return sorted(aus, key=lambda x: (not x["ich"], rang[x["stand"]], x["name"].lower()))


SEITE = """<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Bauportal PDF-Editor verbinden</title><style>body{{font:15px system-ui,sans-serif;background:#f4f6f9;color:#1b1f24;display:grid;place-items:center;min-height:100vh;margin:0}}
.k{{background:#fff;border-radius:10px;box-shadow:0 2px 12px #0002;padding:28px 32px;max-width:420px}}h1{{font-size:19px;margin:0 0 12px}}
.z{{font:600 30px ui-monospace,monospace;letter-spacing:4px;margin:14px 0;text-align:center}}button{{font:inherit;padding:8px 18px;border-radius:6px;border:1px solid #c5ccd6;background:#fff;cursor:pointer}}
button.h{{background:#2b6fd6;color:#fff;border-color:#2b6fd6}}.f{{display:flex;gap:10px;justify-content:flex-end;margin-top:18px}}.m{{color:#5b6573}}</style></head>
<body><div class="k">{inhalt}</div><script>{skript}</script></body></html>"""


def routen(bp):
    """Eingehängt in skizze_routen.routen (alle Apps; die Adressen /pdfeditor/… leitet der Verteiler an die Startseite)."""

    @bp.post("/pdfeditor/verbinden")
    def pe_verbinden():
        name = str((request.get_json(silent=True) or {}).get("name") or "Bauportal PDF-Editor").strip()[:80] or "Bauportal PDF-Editor"
        code = secrets.token_urlsafe(18)
        v = {"bis": _jetzt() + VORGANG, "pruefzahl": f"{secrets.randbelow(10**6):06d}", "name": name, "ip": request.headers.get("X-Real-IP") or request.remote_addr or ""}
        with db.tx() as c:
            c.execute("DELETE FROM bp_store WHERE key LIKE ? AND updated < ?", (SCHLUESSEL + "%", str(_jetzt() - VORGANG)))
            _speichern(c, code, v)
        return jsonify(code=code, pruefzahl=v["pruefzahl"], adresse=f"{_basis()}/pdfeditor/bestaetigen/{code}")

    @bp.route("/pdfeditor/bestaetigen/<code>", methods=["GET", "POST"])
    def pe_bestaetigen(code):
        with db.tx() as c:
            u = sso.current(c, request)
            v = _vorgang(c, code)
            if not u:
                return redirect("/login?next=" + urllib.parse.quote(f"{_basis()}/pdfeditor/bestaetigen/{code}", safe=""))   # safe_next nimmt nur ganze Adressen
            if not v:
                inhalt = "<h1>Bauportal PDF-Editor verbinden</h1><p>Dieser Vorgang gilt nicht mehr – im Bauportal PDF-Editor bitte neu auf „Mit dem Bauportal verbinden“ klicken.</p>"
                return Response(SEITE.format(inhalt=inhalt, skript=""), mimetype="text/html")
            if request.method == "POST":
                if v.get("token"):
                    return jsonify(ok=True)
                tok = sso.create(c, u["id"], v.get("ip", ""), v.get("name", ""), "pdfeditor")
                _speichern(c, code, {**v, "token": tok, "wer": skizze.name_von(u)})
                return jsonify(ok=True)
        zahl = v["pruefzahl"][:3] + " " + v["pruefzahl"][3:]
        inhalt = (f"<h1>Bauportal PDF-Editor verbinden</h1><p>„{html.escape(v['name'])}“ möchte als <b>{html.escape(skizze.name_von(u))}</b> auf deine Projekte und Pläne zugreifen.</p>"
                  f"<p class='m'>Im Bauportal PDF-Editor muss dieselbe Prüfzahl stehen:</p><div class='z'>{zahl}</div>"
                  "<div class='f'><button id='nein'>Abbrechen</button><button class='h' id='ja'>Verbinden</button></div>"
                  "<p class='m' id='msg'></p>")
        skript = ("document.getElementById('nein').onclick=()=>{document.querySelector('.k').innerHTML='<h1>Abgebrochen</h1><p>Der Bauportal PDF-Editor wurde nicht verbunden. Dieses Fenster kann zu.</p>'};"
                  "document.getElementById('ja').onclick=async()=>{const r=await fetch(location.pathname,{method:'POST'});"
                  "document.querySelector('.k').innerHTML=r.ok?'<h1>Verbunden</h1><p>Der Bauportal PDF-Editor ist jetzt mit dem Bauportal verbunden. Dieses Fenster kann zu.</p>':'<h1>Fehler</h1><p>Das hat nicht geklappt – bitte im Bauportal PDF-Editor neu verbinden.</p>'};")
        return Response(SEITE.format(inhalt=inhalt, skript=skript), mimetype="text/html", headers={"Cache-Control": "no-store"})

    @bp.get("/pdfeditor/verbinden/<code>")
    def pe_abholen(code):
        with db.tx() as c:
            v = _vorgang(c, code)
            if not v:
                return jsonify(fehler="Der Vorgang ist abgelaufen – bitte neu verbinden."), 404
            if not v.get("token"):
                return jsonify(fertig=False)
            c.execute("DELETE FROM bp_store WHERE key=?", (SCHLUESSEL + code,))   # der Schlüssel geht genau einmal hinaus
        return jsonify(fertig=True, token=v["token"], wer=v.get("wer") or "")

    def _mit_editor(fn):
        def innen(*a, **k):
            u, tok = _editor()
            if not u:
                return jsonify(fehler="Nicht (mehr) verbunden"), 401
            try:
                return fn(u, tok, *a, **k)
            except ValueError as e:
                return jsonify(fehler=str(e)), 400
        innen.__name__ = fn.__name__
        return innen

    @bp.route("/pdfeditor/konto", methods=["GET", "DELETE"])
    @_mit_editor
    def pe_konto(u, tok):
        if request.method == "DELETE":
            with db.tx() as c:
                sso.revoke(c, tok)
            return jsonify(ok=True)
        return jsonify(wer=skizze.name_von(u))

    @bp.get("/pdfeditor/konto/projekte")
    @_mit_editor
    def pe_projekte(u, tok):
        out = []
        with db.tx() as c:
            for r in c.execute("SELECT id FROM projects ORDER BY archived, id DESC").fetchall():
                p = _sieht(c, u, r["id"])
                if p:
                    m = re.match(r"^([A-Za-z]\d{3})\s+(.*)$", p["name"] or "")   # Kürzel vorn im Namen („A497 Haus …“)
                    out.append({"id": str(p["id"]), "nummer": m.group(1) if m else "", "name": m.group(2) if m else p["name"] or "", "archiviert": bool(p["archived"])})
        return jsonify(projekte=out)

    def _pid(u, projekt):
        if not str(projekt or "").isdigit():
            raise ValueError("Projekt fehlt")
        with db.tx() as c:
            if not _sieht(c, u, int(projekt)):
                raise ValueError("Kein Zugriff auf dieses Projekt")
        return int(projekt)

    @bp.get("/pdfeditor/konto/plaene")
    @_mit_editor
    def pe_plaene(u, tok):
        pid = _pid(u, request.args.get("projekt"))
        with db.tx() as c:
            cf, _ = planname.konfig(c)
            r = c.execute("SELECT data FROM bp_store WHERE key=?", (f"plaene:{pid}",)).fetchone()
        m = json.loads(r["data"]) if r else {}
        q = {"project_id": pid, **({"aus": json.dumps(m["aus"])} if m.get("aus") is not None else {})}
        d = _bt(tok, "/api/plaene/dateien?" + urllib.parse.urlencode(q))
        aus = plaene_aus(d.get("dateien") or [], cf, m.get("zuordnung") or {})
        return jsonify(plaene=aus)

    @bp.get("/pdfeditor/konto/liste")
    @_mit_editor
    def pe_liste(u, tok):
        """Inhalt eines Ordners aus der Liste von „Alle Dateien“ (nachts eingelesen; fehlt sie, liest das Bautagebuch jetzt)."""
        from . import vorschau as V
        pid = _pid(u, request.args.get("projekt"))
        unter = "/".join(t for t in str(request.args.get("pfad") or "").replace("\\", "/").split("/") if t and t != "..")
        with db.tx() as c:
            s = V.scan_laden(c, pid)
        res = (s or {}).get("res")
        if not res:
            res = _bt(tok, f"/api/dateien/alle?project_id={pid}")
            if res.get("laeuft"):
                raise ValueError("Der Projektordner wird gerade eingelesen – bitte gleich noch einmal öffnen.")
        eintraege = ordner_inhalt(res, unter)
        return jsonify(eintraege=eintraege)

    @bp.post("/pdfeditor/konto/oeffnen")
    @_mit_editor
    def pe_oeffnen(u, tok):
        b = request.get_json(silent=True) or {}
        pfad = str(b.get("pfad") or "")
        if pfad.startswith("skizze/"):   # aus einer Einladung: die Skizze, zu der eingeladen wurde
            sid = pfad[7:]
            with db.tx() as c:
                if not c.execute("SELECT 1 FROM skizze WHERE id=?", (sid,)).fetchone():
                    raise ValueError("Diese gemeinsame Skizze gibt es nicht mehr")
                skizze.beitreten(c, sid, u)
                return jsonify(adresse=_adresse(c, u, sid))
        pid = _pid(u, b.get("projekt"))
        if not pfad.lower().endswith(".pdf"):
            raise ValueError("Nur PDF-Dateien lassen sich im Bauportal PDF-Editor öffnen")
        pdf = _bt(tok, "/api/dateien/datei?" + urllib.parse.urlencode({"project_id": pid, "pfad": pfad}), roh=True)
        with db.tx() as c:
            return jsonify(adresse=_adresse(c, u, _skizze_fuer(c, u, pfad.rsplit("/", 1)[-1], pdf)))

    @bp.post("/pdfeditor/konto/office")
    @_mit_editor
    def pe_office(u, tok):
        """Word, Excel & Co. als Reiter im Editor (05.12.2026): Schlüssel und Adresse wie beim Öffnen in „Pläne & Dateien“."""
        from . import office as O, rechte
        b = request.get_json(silent=True) or {}
        pid, pfad = _pid(u, b.get("projekt")), str(b.get("pfad") or "")
        if not O.an():
            raise ValueError("Bauportal Office ist nicht eingerichtet (OFFICE_URL im Stack).")
        if not O.bearbeitbar(pfad):
            raise ValueError("Diese Datei kann Bauportal Office nicht öffnen.")
        schreiben = rechte.app_stufe(u, "plaene") == "an" and not pfad.startswith("_Papierkorb/")
        with db.tx() as c:
            t, bis = O.token(c, u, pid, pfad, schreiben, _basis())
        try:
            url = O.editor_url(pid, pfad, schreiben)
        except OSError as e:
            return jsonify(fehler="Bauportal Office antwortet nicht: " + str(e)[:120]), 502
        return jsonify(url=url, token=t, ttl=bis, schreiben=schreiben, herkunft=urllib.parse.urlsplit(url)._replace(path="", query="", fragment="").geturl())

    @bp.get("/pdfeditor/konto/office/vorlagen")
    @_mit_editor
    def pe_office_vorlagen(u, tok):
        """Neue Office-Datei im Editor (07.12.2026): dieselben Arten und Büro-Vorlagen wie „＋ Neu ▾“ in „Pläne & Dateien“."""
        from . import office as O
        if not O.an():
            raise ValueError("Bauportal Office ist nicht eingerichtet (OFFICE_URL im Stack).")
        namen = {"xlsx": "Neue Tabelle", "pptx": "Neue Präsentation", "odg": "Neue Zeichnung"}
        return jsonify(arten=[{"art": a, "titel": t, "name": namen.get(a, "Neues Dokument")} for a, t in O.NEU.items()], **_bt(tok, "/api/office/vorlagen"))

    @bp.post("/pdfeditor/konto/office/neu")
    @_mit_editor
    def pe_office_neu(u, tok):
        from . import office as O, rechte
        b = request.get_json(silent=True) or {}
        pid = _pid(u, b.get("projekt"))
        if not O.an():
            raise ValueError("Bauportal Office ist nicht eingerichtet (OFFICE_URL im Stack).")
        if rechte.app_stufe(u, "plaene") != "an":
            return jsonify(fehler="Dazu fehlt dir das Recht (Pläne & Dateien nur lesen)"), 403
        r = _bt(tok, "/api/office/neu", body={"project_id": pid, **{k: b.get(k) for k in ("ordner", "name", "art", "vorlage")}})
        return jsonify(pfad=r.get("pfad"), testserver=bool(r.get("testserver")))

    @bp.post("/pdfeditor/konto/teilen")
    @_mit_editor
    def pe_teilen(u, tok):
        """Eigene Datei vom Rechner: wird eine gemeinsame Skizze (Plan im Dateispeicher des Bauportals) – alle Eingeladenen sehen sie."""
        b = request.get_json(silent=True) or {}
        try:
            pdf = base64.b64decode(str(b.get("inhalt") or ""), validate=True)
        except ValueError:
            raise ValueError("Teilen geht nur mit einem PDF")
        name = str(b.get("name") or "Datei.pdf")[:200]
        with db.tx() as c:
            return jsonify(adresse=_adresse(c, u, _skizze_fuer(c, u, name, pdf)))

    # ---- Zusammenarbeit an einer Skizze (Randleiste im Editor): wer dabei ist, Links für Kolleg:innen und freie Links ohne Anmeldung
    @bp.route("/api/bp/pdfeditor/<tok>/runde", methods=["GET", "POST", "DELETE"])
    def pe_runde(tok):
        """GET: {leute, link, freie}; POST {tage}: neuer freier Link → {freier}; DELETE {id}: freien Link zurückziehen."""
        with db.tx() as c:
            e = pdfeditor.pruefen(c, tok)
            if not e:
                return jsonify(fehler="Der Link ist abgelaufen – im Bauportal noch einmal „Im Bauportal PDF-Editor öffnen“ wählen."), 404
            sid, u, _ = e
            neu = None
            if request.method == "POST":
                tage = (request.get_json(silent=True) or {}).get("tage")
                token, ab = skizze.gast_link(c, sid, u, tage if isinstance(tage, int) else 7)
                neu = {"id": skizze._gh(token)[:12], "link": f"{_basis()}/gast/{token}", "bis": ab}
            elif request.method == "DELETE":
                skizze.gast_widerrufen(c, sid, str((request.get_json(silent=True) or {}).get("id") or "")[:12] or None)
            out = {"leute": runde(c, sid, u), "link": f"{_basis()}/#skizze={sid}", "freie": skizze.gast_links(c, sid), **({"neu": neu} if neu else {})}
        return jsonify(out), 200, {"Cache-Control": "no-store"}

    @bp.get("/pdfeditor/konto/einladungen")
    @_mit_editor
    def pe_einladungen(u, tok):
        """Offene Einladungen zum Skizzieren (wie der Hinweis in jeder App, die letzten 12 Stunden)."""
        with db.tx() as c:
            L = skizze.einladungen(c, u)
            zeit = {r["id"]: r["created"] for r in c.execute("SELECT id, created FROM skizze_einladung WHERE an=? AND erledigt=0", (u["id"],))}
        from datetime import datetime
        iso = lambda z: datetime.fromisoformat(z[:19]).astimezone().isoformat() if z else ""   # gespeichert ohne Zeitzone (Ortszeit)
        return jsonify(einladungen=[{"id": str(x["id"]), "projekt": "", "pfad": f"skizze/{x['skizze']}", "name": x["name"], "von": x["von"],
                                     "zeit": iso(zeit.get(x["id"], ""))} for x in L])

    @bp.post("/pdfeditor/konto/einladungen/<int:i>/erledigt")
    @_mit_editor
    def pe_erledigt(u, tok, i):
        with db.tx() as c:
            c.execute("UPDATE skizze_einladung SET erledigt=1 WHERE id=? AND an=?", (i, u["id"]))
        return jsonify(ok=True)
