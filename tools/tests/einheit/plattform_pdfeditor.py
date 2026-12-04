"""PDF-Editor am alten Bauportal (bpcore/pdfeditor.py, 04.12.2026): Schlüssel nur echt, gültig, für aktive Personen mit Zugang;
Striche hin und zurück gleich (Querformat, Drehung); Wolke/Kreis bleiben für den Editor erhalten."""
import base64
import json
import time

from bpcore import office, pdfeditor, skizze
from lib import gleich, pruefe


class R(dict):
    def keys(self):
        return super().keys()


class C:   # nachgebildete Datenbank: Geheimnis, zwei Personen (eine inaktiv), eine Skizze der aktiven
    def __init__(self):
        self.users = {1: R(id=1, name="mk", vorname="Matthias", nachname="Knauff", is_admin=0, active=1), 2: R(id=2, name="alt", is_admin=0, active=0)}

    def execute(self, sql, p=()):
        class Q:
            def __init__(s, rows): s.rows = rows
            def fetchone(s): return s.rows[0] if s.rows else None
        if "office:schluessel" in sql:
            return Q([R(data="0" * 64)])
        if "FROM users" in sql:
            u = self.users.get(p[0])
            return Q([u] if u and u["active"] else [])
        if "FROM skizze WHERE" in sql:
            return Q([R(id="s1", name="Plan.pdf", owner=1, owner_name="", seq=0, teilnehmer="[1]", created="", dauerhaft=0)] if p[0] == "s1" else [])
        raise AssertionError(sql)


def test_schluessel():
    c = C()
    t = pdfeditor.token(c, {"id": 1}, "s1")
    e = pdfeditor.pruefen(c, t)
    pruefe(e and e[0] == "s1" and e[1]["id"] == 1, "echter Schlüssel gilt")
    roh, sig = t.split(".")
    anders = office._b64(json.dumps({"a": "pdfeditor", "s": "s1", "u": 1, "e": int(time.time()) + 99999}, separators=(",", ":")).encode())
    pruefe(pdfeditor.pruefen(c, anders + "." + sig) is None, "geänderter Inhalt wird abgelehnt")
    pruefe(pdfeditor.pruefen(c, "x") is None and pdfeditor.pruefen(c, "") is None, "Unsinn wird abgelehnt")
    pruefe(pdfeditor.pruefen(c, pdfeditor.token(c, {"id": 2}, "s1")) is None, "inaktive Person kommt nicht hinein")
    pruefe(pdfeditor.pruefen(c, pdfeditor.token(c, {"id": 1}, "s2")) is None, "andere Skizze ohne Zugang wird abgelehnt")
    alt = pdfeditor.DAUER
    pdfeditor.DAUER = -10
    try:
        pruefe(pdfeditor.pruefen(c, pdfeditor.token(c, {"id": 1}, "s1")) is None, "abgelaufener Schlüssel wird abgelehnt")
    finally:
        pdfeditor.DAUER = alt


def test_striche_hin_und_zurueck():
    M = [(842.0, 595.0)]   # A4 quer: y in Tausendsteln der Breite reicht nur bis ~707
    b = {"anker": "ziel:seite:1", "form": "wolke", "farbe": "#e03131", "punkte": [[100, 200], [500, 650]]}
    d = skizze._sauber(pdfeditor.aus_editor(b, M))
    gleich((d["art"], d.get("form")), ("rechteck", "wolke"), "Wolke als Rechteck mit Form")
    pruefe(abs(d["pts"][1][1] - 650 / 1000 * 842 / 595) < 1e-4, "y relativ zur Höhe")
    z = R(id=7, uid=1, name="Matthias Knauff", data=json.dumps(d), created="2026-12-04T09:00:00")
    e = pdfeditor.fuer_editor(z, M, 1)
    gleich((e["id"], e["eigen"], e["werte"]["form"], e["werte"]["anker"]), ("7", True, "wolke", "ziel:seite:1"), "zurück zum Editor")
    gleich(e["werte"]["punkte"], [[100.0, 200.0], [500.0, 650.0]], "Punkte unverändert")
    pruefe(pdfeditor.fuer_editor(z, M, 2)["eigen"] is False, "fremder Strich")
    # Foto, Stempel, Unterschrift (04.12.2026): als Bild hin, zurück mit der Kennung fürs PNG
    png = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 200).decode()
    d = skizze._sauber(pdfeditor.aus_editor({"anker": "ziel:seite:1", "form": "bild", "punkte": [[100, 100], [300, 200]], "png": png}, M))
    gleich((d["art"], d["png"], len(d["pts"])), ("bild", png, 2), "Bild aus dem Editor")
    e = pdfeditor.fuer_editor(R(id=9, uid=1, name="M", data=json.dumps(d), created="2026-12-04T09:00:00"), M, 1)
    gleich((e["werte"]["form"], e["werte"]["bild"]), ("bild", "9"), "Bild zurück: Kennung für /bild/9")
    for falsch in ({"anker": "x"}, {"anker": "ziel:seite:1", "form": "bild"}, {"anker": "ziel:seite:1", "form": "kreis", "punkte": [["a", 1]]}):
        try:
            skizze._sauber(pdfeditor.aus_editor(falsch, M))   # Bild ohne PNG: lehnt die Skizze ab
            pruefe(False, f"angenommen: {falsch}")
        except ValueError:
            pass
