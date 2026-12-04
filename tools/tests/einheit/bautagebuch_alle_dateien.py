"""„Alle Dateien“ einlesen (19.11.2026, Mein Ordner mit sehr vielen Dateien → Fehler 500): dauert das Einlesen länger als WARTE,
antwortet die Anfrage mit „läuft“ und liest im Hintergrund weiter; fertig steht die Liste im Speicher. Dateinamen mit kaputter
Kodierung (\\udcxx) brechen das Speichern nicht ab. An einem echten Ordner im Dateisystem; bp_store als SQLite im Speicher.
04.12.2026: laufendes Einlesen steht in bp_store (mehrere Prozesse), Mein Ordner wird nachts mit eingelesen."""
import contextlib
import json
import sqlite3
import os
import tempfile
import time

from lib import gleich, pruefe


def _store():
    """bp_store in SQLite – dieselben Befehle wie in PostgreSQL (ON CONFLICT … RETURNING)."""
    c = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE bp_store(key TEXT PRIMARY KEY, data TEXT NOT NULL DEFAULT '{}', updated TEXT NOT NULL DEFAULT '', updated_by TEXT NOT NULL DEFAULT '')")
    return contextlib.contextmanager(lambda: (yield c))


def _laeuft(A, pid):
    with A.db.tx() as c:
        return c.execute("SELECT 1 FROM bp_store WHERE key=?", (A.LAUF_KEY + str(pid),)).fetchone() is not None


def _app(td, fn):
    from flask import Flask, g
    from core import remote
    from modules import alle_dateien as A
    t = remote.Folder(td)
    alt = (A._ziel, A.speichern, A.WARTE, A.scan, A.db.tx)
    A.db.tx = _store()
    gespeichert = {}

    def speichern(pid, res):
        gespeichert[pid] = json.loads(json.dumps({"res": res}))   # wie bp_store: muss sich als JSON schreiben lassen
        return "2026-11-19T23:50:00"
    A._ziel, A.speichern = (lambda pid: (t, ["P"], None)), speichern
    try:
        with Flask("t").test_request_context("/api/dateien/alle?project_id=-3"):
            g.user = {"name": "Test", "id": 3}
            return fn(A, gespeichert)
    finally:
        A._ziel, A.speichern, A.WARTE, A.scan, A.db.tx = alt


def test_schnell_gleich_die_liste():
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "P", "a"))
        for n in ("a/x.pdf", "y.txt"):
            open(os.path.join(td, "P", n), "wb").close()

        def f(A, G):
            r = A.alle()
            d = r.get_json()
            pruefe(not d.get("laeuft") and sorted(x[0] for x in d["dateien"]) == ["a/x.pdf", "y.txt"], f"Liste: {d}")
            pruefe(-3 in G and not _laeuft(A, -3), "gespeichert und nicht mehr „läuft“")
        _app(td, f)


def test_langsam_laeuft_im_hintergrund_weiter():
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "P"))

        def f(A, G):
            echt = A.scan
            A.scan = lambda t, base: (time.sleep(0.6), echt(t, base))[1]
            A.WARTE = 0.1
            d = A.alle().get_json()
            gleich(d, {"laeuft": True}, "zu langsam: Antwort „läuft“ statt Fehler")
            gleich(A.alle().get_json(), {"laeuft": True}, "zweite Anfrage startet kein zweites Einlesen")
            for _ in range(30):
                if -3 in G:
                    break
                time.sleep(0.1)
            pruefe(-3 in G and not _laeuft(A, -3), "im Hintergrund fertig eingelesen und gespeichert")
        _app(td, f)


def test_kaputte_namen_speichern():
    from modules import alle_dateien as A
    res = {"basis": "P", "dateien": [["Pl\udcc3ne.pdf", 1, 0.0]], "ordner": [], "abgebrochen": False}
    s = json.dumps({"zeit": "z", "res": res})   # so schreibt speichern() – ASCII
    s.encode("utf-8")   # darf nicht scheitern (vorher ensure_ascii=False → UnicodeEncodeError beim Schreiben in die Datenbank)
    gleich(json.loads(s)["res"]["dateien"][0][0], "Pl\udcc3ne.pdf", "Name kommt unverändert zurück")
    pruefe("ensure_ascii=False" not in open(A.__file__, encoding="utf-8").read().split("def speichern")[1].split("def ")[0], "speichern schreibt ASCII")


def test_anderer_prozess_liest_schon():
    """Die Seite fragt alle 5 s nach und landet im anderen Prozess: der startet kein zweites Einlesen; ein liegengebliebener
    Eintrag (Prozess abgestürzt) gilt nach MAX_SEC + 60 s nicht mehr."""
    from modules import alle_dateien as A
    alt = A.db.tx
    A.db.tx = _store()
    try:
        pruefe(A._beginnen(-3), "erstes Einlesen darf beginnen")
        pruefe(not A._beginnen(-3), "zweites wartet")
        pruefe(A._beginnen(7), "anderer Ordner unabhängig")
        with A.db.tx() as c:
            c.execute("UPDATE bp_store SET updated='2000-01-01T00:00:00' WHERE key=?", (A.LAUF_KEY + "-3",))
        pruefe(A._beginnen(-3), "alter Eintrag hält nicht mehr auf")
        A._fertig(-3)
        pruefe(not _laeuft(A, -3), "fertig gibt frei")
    finally:
        A.db.tx = alt
