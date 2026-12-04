"""PDF-Editor (Windows-App, Repo MatthiasKnauff/pdf-editor) am alten Bauportal – vorläufig, bis „Dateien & Pläne“ im Neuaufbau läuft
(Wunsch 04.12.2026: „provisorisch, aber sicher, für die nächsten Wochen“).

Ablauf: Im Ansehen-Fenster (⋯ → „Im PDF-Editor öffnen“) hängt sich der Plan an seine Skizze (wie „Markieren“, skizze.py) und die Seite
holt einen Schlüssel für genau diese Skizze und diese Person (`token`). Der Browser öffnet pdfeditor://open?u=<Adresse>; der Editor holt
darüber Beschreibung, PDF und Striche und schreibt eigene Striche zurück – dieselbe Schnittstelle wie beim Neuaufbau, damit der Editor
beide gleich behandelt. Die Striche sind die der Skizze: was im Editor entsteht, sieht man im Bauportal beim Markieren und umgekehrt.

Sicherheit: der Schlüssel ist mit dem Geheimnis des Büros unterschrieben (dasselbe wie bei Bauportal Office, office.schluessel – verlässt
den Server nie), gilt `DAUER` lang, nur für diese Skizze und nur, solange die Person aktiv ist und die Skizze sehen darf (skizze.darf).
Löschen nur eigener Striche, Unterschriften nur ansehen.

Koordinaten: die Skizze rechnet 0…1 der angezeigten Seite (x zur Breite, y zur Höhe), der Editor in Tausendsteln der angezeigten Breite
(beide von oben links, Drehung der Seite beachtet) – umgerechnet mit den Seitenmaßen aus dem PDF (`masse`).
"""
import base64
import hashlib
import hmac
import io
import json
import time

from . import dateien, office, skizze

DAUER = 12 * 3600   # Sekunden – ein Arbeitstag; danach den Plan im Bauportal neu im Editor öffnen
FORMEN = {"stift", "marker", "pfeil", "rechteck", "haken", "kreuz", "text", "bild"}   # gleich in beiden
NUR_EDITOR = {"wolke": "rechteck", "kreis": "rechteck"}   # kennt die Skizze nicht: als Rechteck gezeichnet, Form bleibt für den Editor
BREITE = 0.0025   # Linienstärke des Editors (2,5 Tausendstel)
_MASSE = {}   # Skizze → Seitenmaße (Breite, Höhe) wie angezeigt; der Plan einer Skizze ändert sich nie


def token(c, u, sid):
    """Schlüssel für eine Skizze und eine Person."""
    roh = office._b64(json.dumps({"a": "pdfeditor", "s": sid, "u": u["id"], "e": int(time.time()) + DAUER}, separators=(",", ":")).encode())
    return roh + "." + office._b64(hmac.new(office.schluessel(c), roh.encode(), hashlib.sha256).digest())


def pruefen(c, tok):
    """(Skizze-ID, Person, Sitzung) für einen echten, gültigen Schlüssel einer aktiven Person mit Zugang zur Skizze – sonst None."""
    try:
        roh, sig = (tok or "").split(".", 1)
        if not hmac.compare_digest(sig, office._b64(hmac.new(office.schluessel(c), roh.encode(), hashlib.sha256).digest())):
            return None
        d = json.loads(office._unb64(roh))
    except (ValueError, UnicodeDecodeError):
        return None
    if d.get("a") != "pdfeditor" or int(d.get("e") or 0) < time.time():
        return None
    u = c.execute("SELECT * FROM users WHERE id=? AND active=1", (d.get("u"),)).fetchone()
    r = skizze.darf(c, str(d.get("s") or ""), u) if u else None
    return (r["id"], u, r) if r else None


def masse(c, sid):
    """Seitenmaße des Plans wie angezeigt (Drehung beachtet) – je Seite (Breite, Höhe)."""
    if sid not in _MASSE:
        from pypdf import PdfReader
        roh = dateien.inhalt(c, c.execute("SELECT datei, datei_ref FROM skizze WHERE id=?", (sid,)).fetchone(), "datei")
        L = []
        for pg in PdfReader(io.BytesIO(roh)).pages:
            w, h = float(pg.cropbox.width), float(pg.cropbox.height)
            L.append((h, w) if (pg.get("/Rotate") or 0) % 180 else (w, h))
        if len(_MASSE) > 50:
            _MASSE.clear()
        _MASSE[sid] = L
    return _MASSE[sid]


def _seite(M, n):
    return M[n - 1] if 0 < n <= len(M) else (1.0, 1.0)


def fuer_editor(d, M, ich):
    """Strich der Skizze (Zeile aus skizze_strich) → Strich des Editors; None, wenn der Editor die Art nicht kennt."""
    try:
        s = json.loads(d["data"])
    except (TypeError, ValueError):
        return None
    if s.get("art") not in FORMEN:
        return None
    vw, vh = _seite(M, s["seite"])
    w = {"form": s.get("form") or s["art"], "farbe": s["farbe"], "anker": f"ziel:seite:{s['seite']}",
         "punkte": [[round(x * 1000, 1), round(y * 1000 * vh / vw, 1)] for x, y in s["pts"]], "zeit": d["created"]}
    if s.get("text") and s["art"] == "text":
        w["text"] = s["text"]
    if s["art"] == "bild":   # Foto, Stempel, Unterschrift: das PNG holt der Editor über /bild/<Strich>
        w["bild"] = str(d["id"])
    return {"id": str(d["id"]), "eigen": d["uid"] == ich, "von": d["name"], "werte": w}


def aus_editor(b, M):
    """Strich des Editors → Angaben für skizze.strich (dort geprüft und gesäubert)."""
    import re
    m = re.fullmatch(r"ziel:seite:(\d{1,4})", str(b.get("anker") or ""))
    if not m:
        raise ValueError("Seite fehlt")
    form = str(b.get("form") or "")
    if form not in FORMEN and form not in NUR_EDITOR:
        raise ValueError("Diese Form kennt das Bauportal nicht")
    seite = int(m.group(1))
    vw, vh = _seite(M, seite)
    try:
        pts = [[float(p[0]) / 1000, float(p[1]) / 1000 * vw / vh] for p in (b.get("punkte") or [])[:3000]]
    except (TypeError, ValueError, IndexError):
        raise ValueError("Punkte ungültig")
    d = {"seite": seite, "art": NUR_EDITOR.get(form, form), "farbe": b.get("farbe"), "breite": BREITE, "pts": pts, "text": str(b.get("text") or "")}
    if form in NUR_EDITOR:
        d["form"] = form
    if form == "bild":   # Foto, Stempel, Unterschrift aus dem Editor (04.12.2026): PNG als Base64, Kasten = zwei Punkte (skizze._sauber prüft)
        d["png"] = str(b.get("png") or "")
    return d


def bild(c, sid, i):
    """PNG einer Unterschrift/eines Stempels auf der Skizze."""
    r = c.execute("SELECT data FROM skizze_strich WHERE id=? AND skizze_id=? AND geloescht=0", (i, sid)).fetchone()
    s = json.loads(r["data"]) if r else {}
    return base64.b64decode(s["png"]) if s.get("art") == "bild" else None
