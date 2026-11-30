"""Neuigkeiten-Mail (Verwaltung → Büro, 30.11.2026, Mock „Neuigkeiten-Mail“ N-1 … N-4 alle A): Meldungen als gestaltete Mail an eine Adresse.

Eine Mail = Betreff, Einleitung und Meldungen untereinander. Jede Meldung hat immer dieselben Bausteine: Schild („Neu“ oder
„Schon gewusst?“), Überschrift, Erklärung, Bild (optional), Schritte (optional) und den Knopf „Im Bauportal ansehen“.
Meldungen kommen aus den Neuigkeiten (neuigkeiten.json – der Knopf startet dort den Rundgang an der Stelle, ?neu=<id>) oder frei.

Entwurf je Person in bp_store „neumail:entwurf:<Benutzer>“; Bilder in der Tabelle neumail_bild (Inhalt im Dateispeicher, nicht in der
Datenbank – dateien.werte). Gesendet wird über mail.direkt (selbst abgeschickt); eine echte Sendung steht im Verlauf von
Post & Vorgänge (Art „neuigkeiten“), verschickte Neuigkeiten merkt „neumail:verschickt“ {id: Datum}. „Test an mich“ wird nicht vermerkt.

sauber()   Entwurf aus dem Browser prüfen
html()     die Mail als HTML (Tabellen und Stile im Element – so zeigen sie alle Mailprogramme); Bilder als data:, mail.py macht cid: daraus
text()     dieselbe Mail als Text
routen()   /api/neumail …
"""
import base64, html as H, json, re, uuid
from datetime import date, datetime, timedelta

from flask import Response, g, jsonify, request

from bpcore import bauherren_kopf, benachrichtigung, dateien, db, konto, mail, neuigkeiten, platform

SCHILD = {"neu": ("NEU", "#16a34a"), "gewusst": ("SCHON GEWUSST?", "#d97706")}
BILD_MAX = 4 * 1024 * 1024
BILD_TYP = {"image/png", "image/jpeg", "image/webp", "image/gif"}
MAX_MELDUNGEN = 20
RE_MAIL = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")
_t = lambda v, n: str(v or "").strip()[:n]


def _key(uid):
    return f"neumail:entwurf:{int(uid)}"


def leer():
    return {"an": "", "betreff": "Neu im Bauportal", "einleitung": "", "meldungen": []}


def sauber(d, bilder=None):
    """Entwurf prüfen und kürzen. bilder: erlaubte Bild-Nummern (None = jede Zahl)."""
    d = d if isinstance(d, dict) else {}
    M = []
    for m in (d.get("meldungen") or [])[:MAX_MELDUNGEN]:
        if not isinstance(m, dict):
            continue
        b = m.get("bild")
        b = b if isinstance(b, int) and not isinstance(b, bool) and (bilder is None or b in bilder) else None
        M.append({"k": _t(m.get("k"), 40) or uuid.uuid4().hex[:10], "quelle": "neu" if m.get("quelle") == "neu" else "frei",
                  "nid": _t(m.get("nid"), 80), "schild": "gewusst" if m.get("schild") == "gewusst" else "neu",
                  "titel": _t(m.get("titel"), 200), "text": _t(m.get("text"), 3000),
                  "schritte": [_t(s, 300) for s in (m.get("schritte") or []) if _t(s, 300)][:8],
                  "bild": b, "app": _t(m.get("app"), 40) if m.get("app") in platform.PATHS else "",
                  "hash": _t(m.get("hash"), 200) if str(m.get("hash") or "").startswith("#") else ""})
    return {"an": _t(d.get("an"), 200), "betreff": _t(d.get("betreff"), 200), "einleitung": _t(d.get("einleitung"), 3000), "meldungen": M}


def link(m, cf=None):
    """Knopf „Im Bauportal ansehen“: Neuigkeit → Rundgang an der Stelle (?neu=<id>), frei → App mit Stelle; leer ohne Adresse/Ziel."""
    if m["quelle"] == "neu" and m["nid"]:
        return platform.link(m["app"] or "portal", "?neu=" + m["nid"] + m["hash"], cf)
    return platform.link(m["app"], m["hash"], cf) if m["app"] else ""


def _absatz(s, stil):
    return "".join(f'<p style="{stil}">{H.escape(p).replace(chr(10), "<br>")}</p>' for p in re.split(r"\n\s*\n", s) if p.strip())


def html(d, bilder=None, kopf=None, wer="", cf=None):
    """bilder: {Nummer: (mime, bytes)}; kopf: {buero, farbe, logo (data:-URL oder '')}."""
    bilder, kopf = bilder or {}, kopf or {}
    af = kopf.get("farbe") or "#3b5a8f"
    ft = "font-family:Arial,Helvetica,sans-serif;"
    T = f"margin:0 0 12px;{ft}font-size:15px;line-height:1.55;color:#333"
    logo = f'<img src="{kopf["logo"]}" alt="" height="36" style="display:block;height:36px;border:0;background:#fff;padding:4px;border-radius:4px">' if kopf.get("logo") else ""
    teile = []
    for m in d["meldungen"]:
        st, fb = SCHILD[m["schild"]]
        b = ""
        if m["bild"] in bilder:
            mime, roh = bilder[m["bild"]]
            b = f'<img src="data:{mime};base64,{base64.b64encode(roh).decode()}" alt="" width="524" style="display:block;width:100%;max-width:524px;height:auto;border:1px solid #e2e5ea;border-radius:6px;margin:4px 0 14px">'
        sch = ("<ol style=\"margin:0 0 14px;padding-left:22px;" + ft + "font-size:15px;line-height:1.55;color:#333\">"
               + "".join(f"<li>{H.escape(s)}</li>" for s in m["schritte"]) + "</ol>") if m["schritte"] else ""
        lk = link(m, cf)
        kn = (f'<table role="presentation" cellpadding="0" cellspacing="0"><tr><td style="background:{af};border-radius:6px">'
              f'<a href="{H.escape(lk)}" style="display:inline-block;padding:10px 18px;{ft}font-size:14px;font-weight:bold;color:#fff;text-decoration:none">Im Bauportal ansehen</a></td></tr></table>') if lk else ""
        teile.append(f'<tr><td style="padding:22px 28px;border-top:1px solid #eceef1">'
                     f'<span style="display:inline-block;background:{fb};color:#fff;{ft}font-size:11px;font-weight:bold;letter-spacing:.06em;padding:3px 8px;border-radius:3px">{st}</span>'
                     f'<h2 style="margin:10px 0 8px;{ft}font-size:19px;line-height:1.3;color:#1f2937">{H.escape(m["titel"])}</h2>'
                     f'{_absatz(m["text"], T)}{b}{sch}{kn}</td></tr>')
    ein = f'<tr><td style="padding:22px 28px 6px">{_absatz(d["einleitung"], T)}</td></tr>' if d["einleitung"] else ""
    fuss = f"Gesendet von {H.escape(wer)} über das Bauportal" if wer else "Gesendet über das Bauportal"
    return (f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>'
            f'<body style="margin:0;padding:0;background:#f1f3f6">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f1f3f6"><tr><td align="center" style="padding:24px 10px">'
            f'<table role="presentation" width="580" cellpadding="0" cellspacing="0" style="width:100%;max-width:580px;background:#fff;border-radius:8px;overflow:hidden">'
            f'<tr><td style="background:{af};padding:18px 28px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td style="{ft}font-size:20px;font-weight:bold;color:#fff">{H.escape(d["betreff"] or "Neu im Bauportal")}'
            f'<div style="{ft}font-size:13px;font-weight:normal;color:#fff;opacity:.85;margin-top:2px">{H.escape(kopf.get("buero") or "")}</div></td>'
            f'<td align="right" valign="middle">{logo}</td></tr></table></td></tr>'
            f'{ein}{"".join(teile)}'
            f'<tr><td style="padding:16px 28px;border-top:1px solid #eceef1;{ft}font-size:12px;color:#8a8f98">{fuss}</td></tr>'
            f'</table></td></tr></table></body></html>')


def text(d, wer="", cf=None):
    out = [d["betreff"] or "Neu im Bauportal", ""]
    if d["einleitung"]:
        out += [d["einleitung"], ""]
    for m in d["meldungen"]:
        out += [f"[{SCHILD[m['schild']][0]}] {m['titel']}", m["text"]]
        out += [f"{i}. {s}" for i, s in enumerate(m["schritte"], 1)]
        lk = link(m, cf)
        out += ([f"Im Bauportal ansehen: {lk}"] if lk else []) + [""]
    out.append(f"Gesendet von {wer} über das Bauportal" if wer else "Gesendet über das Bauportal")
    return "\n".join(out)


# ---------------------------------------------------------------- Daten
def _lies(c, uid):
    raw = konto._get(c, _key(uid))
    try:
        return json.loads(raw) if raw else leer()
    except ValueError:
        return leer()


def _bild_nummern(c, uid):
    return {r["id"] for r in c.execute("SELECT id FROM neumail_bild WHERE wer=?", (uid,)).fetchall()}


def _bilder(c, d):
    ids = [m["bild"] for m in d["meldungen"] if m["bild"]]
    if not ids:
        return {}
    rs = c.execute(f"SELECT id, mime, data, datei_ref FROM neumail_bild WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall()
    return {r["id"]: (r["mime"], dateien.inhalt(c, r, "data")) for r in rs}


def _kopf(c):
    from bpcore import logo
    S = {r["key"]: r["value"] or "" for r in c.execute("SELECT key, value FROM settings WHERE key IN ('office_name','co_short')").fetchall()}
    roh = logo.druck(c)
    return {"buero": S.get("office_name") or S.get("co_short") or "", "farbe": bauherren_kopf.aussehen(c)["farbe"],
            "logo": "data:image/png;base64," + base64.b64encode(roh).decode() if roh else ""}


def speichern(c, uid, d, wer=""):
    """Entwurf ablegen; Bilder, auf die er seit einem Tag nicht mehr zeigt, gehen weg (den Inhalt räumt der Dateispeicher nach seiner Frist auf)."""
    d = sauber(d, _bild_nummern(c, uid))
    konto._put(c, _key(uid), json.dumps(d, ensure_ascii=False), wer or "neumail")
    benutzt = {m["bild"] for m in d["meldungen"] if m["bild"]}   # unbenutzte Bilder bleiben einen Tag – so holt Rückgängig sie zurück
    alt = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")
    for r in c.execute("SELECT id FROM neumail_bild WHERE wer=? AND erstellt<?", (uid, alt)).fetchall():
        if r["id"] not in benutzt:
            c.execute("DELETE FROM neumail_bild WHERE id=?", (r["id"],))
    return d


def verschickt(c):
    raw = konto._get(c, "neumail:verschickt")
    try:
        return json.loads(raw) if raw else {}
    except ValueError:
        return {}


def zuletzt_an(c):
    raw = konto._get(c, "neumail:an")
    try:
        return json.loads(raw) if raw else []
    except ValueError:
        return []


# ---------------------------------------------------------------- Routen (Verwaltung, nur Administrator – admin.guard)
def routen(app):
    def wer():
        from common import full_name
        return full_name(g.user)

    @app.route("/api/neumail", methods=["GET", "PUT", "DELETE"])
    def neumail():
        uid = g.user["id"]
        with db.tx() as c:
            if request.method == "PUT":
                return jsonify(entwurf=speichern(c, uid, request.get_json(silent=True) or {}, g.user["name"]))
            if request.method == "DELETE":
                return jsonify(entwurf=speichern(c, uid, leer(), g.user["name"]))
            V = verschickt(c)
            E = sorted(neuigkeiten.laden(), key=lambda x: str(x.get("datum") or ""), reverse=True)[:400]
            ich = c.execute("SELECT email FROM users WHERE id=?", (uid,)).fetchone()
            nutzer = [r["email"] for r in c.execute("SELECT email FROM users WHERE active=1 AND email<>'' ORDER BY name").fetchall()]
            return jsonify(entwurf=sauber(_lies(c, uid)),
                           neuigkeiten=[{"id": x["id"], "datum": x.get("datum") or "", "app": x.get("app") or "", "titel": x["titel"],
                                         "text": x.get("text") or "", "hash": x.get("hash") or "", "verschickt": V.get(x["id"], "")} for x in E],
                           an=list(dict.fromkeys(zuletzt_an(c) + nutzer))[:60], ich=(ich["email"] if ich else "") or "",
                           mail=mail.configured(mail.conf(c)))

    @app.post("/api/neumail/bild")
    def neumail_bild():
        f = request.files.get("bild")
        roh = f.read(BILD_MAX + 1) if f else b""
        mime = (f.mimetype if f else "") or ""
        if not roh or mime not in BILD_TYP:
            return jsonify(error="Bitte ein Bild (PNG, JPG, WebP oder GIF) wählen."), 400
        if len(roh) > BILD_MAX:
            return jsonify(error="Das Bild ist größer als 4 MB."), 400
        with db.tx() as c:
            data, ref = dateien.werte(c, roh)
            r = c.execute("INSERT INTO neumail_bild(wer, mime, groesse, data, datei_ref, erstellt) VALUES(?,?,?,?,?,?) RETURNING id",
                          (g.user["id"], mime, len(roh), data, ref, datetime.now().isoformat(timespec="seconds"))).fetchone()
        return jsonify(id=r["id"])

    @app.get("/api/neumail/bild/<int:bid>")
    def neumail_bild_lesen(bid):
        with db.tx() as c:
            r = c.execute("SELECT mime, data, datei_ref FROM neumail_bild WHERE id=? AND wer=?", (bid, g.user["id"])).fetchone()
            if not r:
                return jsonify(error="Bild nicht gefunden"), 404
            return Response(dateien.inhalt(c, r, "data"), mimetype=r["mime"], headers={"Cache-Control": "private, max-age=3600"})

    @app.post("/api/neumail/vorschau")
    def neumail_vorschau():
        with db.tx() as c:
            d = sauber(request.get_json(silent=True) or {}, _bild_nummern(c, g.user["id"]))
            return jsonify(html=html(d, _bilder(c, d), _kopf(c), wer(), mail.conf(c)))

    @app.post("/api/neumail/senden")
    def neumail_senden():
        b = request.get_json(silent=True) or {}
        test = bool(b.get("test"))
        uid = g.user["id"]
        with db.tx() as c:
            d = speichern(c, uid, b.get("entwurf") or _lies(c, uid), g.user["name"])
            ich = (c.execute("SELECT email FROM users WHERE id=?", (uid,)).fetchone() or {"email": ""})["email"] or ""
            an = ich if test else d["an"]
            if not RE_MAIL.match(an or ""):
                return jsonify(error="Bei dir ist keine E-Mail-Adresse eingetragen (Mein Konto)." if test else "Bitte eine gültige E-Mail-Adresse eintragen."), 400
            if not d["meldungen"]:
                return jsonify(error="Bitte mindestens eine Meldung aufnehmen."), 400
            if any(not m["titel"] for m in d["meldungen"]):
                return jsonify(error="Jede Meldung braucht eine Überschrift."), 400
            cf, B, K, w = mail.conf(c), _bilder(c, d), _kopf(c), wer()
        betreff = ("[Test] " if test else "") + (d["betreff"] or "Neu im Bauportal")
        try:   # ohne Datenbankverbindung – der Mailserver kann dauern
            mail.direkt(cf, an, betreff, text(d, w, cf), sender=w or "Bauportal", reply_to=ich or None, html=html(d, B, K, w, cf))
        except mail.MailError as e:
            return jsonify(error=str(e)), 502
        if test:
            return jsonify(ok=True, an=an)
        heute = date.today().isoformat()
        with db.tx() as c:
            benachrichtigung.protokoll(c, "neuigkeiten", [{"email": an, "name": ""}], betreff=betreff, inhalt=text(d, w, cf), von=w, weg="mail")
            V = verschickt(c)
            V.update({m["nid"]: heute for m in d["meldungen"] if m["quelle"] == "neu" and m["nid"]})
            konto._put(c, "neumail:verschickt", json.dumps(V), g.user["name"])
            konto._put(c, "neumail:an", json.dumps(list(dict.fromkeys([an] + zuletzt_an(c)))[:10]), g.user["name"])
        return jsonify(ok=True, an=an)
