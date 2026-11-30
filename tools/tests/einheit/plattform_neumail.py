"""Neuigkeiten-Mail (Verwaltung → Büro, 30.11.2026, plattform/neumail.py): Entwurf prüfen, Mail als HTML und Text, Knopf mit Sprung an die
Stelle (Neuigkeit → ?neu=<id> startet dort den Rundgang), Bilder als data: (mail.py macht cid: daraus), unbenutzte Bilder bleiben einen Tag."""
import json
import os
import sqlite3
from datetime import datetime, timedelta

import neumail as NM
from lib import gleich, pruefe


def _db():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript("""CREATE TABLE bp_store(key TEXT PRIMARY KEY, data TEXT, updated TEXT, updated_by TEXT);
        CREATE TABLE neumail_bild(id INTEGER PRIMARY KEY, wer INTEGER, mime TEXT, groesse INTEGER, data BLOB, datei_ref TEXT, erstellt TEXT);""")
    return c


def _mit_adresse(fn):
    alt = os.environ.get("BAUPORTAL_URL")
    os.environ["BAUPORTAL_URL"] = "https://bauportal.test"
    try:
        return fn()
    finally:
        if alt is None:
            os.environ.pop("BAUPORTAL_URL", None)
        else:
            os.environ["BAUPORTAL_URL"] = alt


ENTWURF = {"an": " team@buero.de ", "betreff": "Neu im Bauportal", "einleitung": "Hallo zusammen,\n\nzwei Dinge.",
           "meldungen": [{"quelle": "neu", "nid": "ausfertigungen-frei-1130", "schild": "neu", "titel": "Ausfertigungen <frei>", "text": "Jede Zahl bis 20.",
                          "app": "bauantrag", "hash": "#antrag", "bild": 7},
                         {"quelle": "frei", "schild": "gewusst", "titel": "Ordner sind schon da", "text": "Legt die Ordner an.",
                          "schritte": ["Projekt anlegen", "", "bestätigen"], "app": "plaene", "hash": "keinhash"},
                         {"quelle": "frei", "titel": "Ohne Knopf", "text": "", "app": "gibtsnicht", "bild": True}]}


def test_sauber():
    d = NM.sauber(ENTWURF, bilder={7})
    gleich(d["an"], "team@buero.de", "Adresse ohne Leerzeichen")
    gleich(len(d["meldungen"]), 3, "alle Meldungen")
    m1, m2, m3 = d["meldungen"]
    gleich((m1["quelle"], m1["nid"], m1["bild"], m1["hash"]), ("neu", "ausfertigungen-frei-1130", 7, "#antrag"), "Neuigkeit mit Bild und Stelle")
    gleich((m2["schild"], m2["schritte"], m2["hash"]), ("gewusst", ["Projekt anlegen", "bestätigen"], ""), "leere Schritte weg, Stelle nur mit #")
    gleich((m3["app"], m3["bild"], m3["schild"]), ("", None, "neu"), "unbekannte App und kein Bild")
    pruefe(all(m["k"] for m in d["meldungen"]), "jede Meldung hat eine Kennung")
    gleich(NM.sauber(ENTWURF, bilder=set())["meldungen"][0]["bild"], None, "fremdes Bild fällt weg")
    gleich(len(NM.sauber({"meldungen": [{"titel": "x"}] * 50})["meldungen"]), NM.MAX_MELDUNGEN, "höchstens 20 Meldungen")


def test_html_und_text():
    def f():
        d = NM.sauber(ENTWURF, bilder={7})
        h = NM.html(d, {7: ("image/png", b"\x89PNG-bild")}, {"buero": "GK3", "farbe": "#2e7d5b", "logo": ""}, "Matthias Knauff")
        pruefe("Ausfertigungen &lt;frei&gt;" in h and "<frei>" not in h, "Text wird maskiert")
        pruefe(">NEU<" in h and ">SCHON GEWUSST?<" in h, "beide Schilder")
        pruefe('src="data:image/png;base64,' in h, "Bild als data: – mail.py macht cid: daraus")
        pruefe("https://bauportal.test/bauantrag/?neu=ausfertigungen-frei-1130#antrag" in h, "Neuigkeit: Rundgang an der Stelle")
        pruefe("https://bauportal.test/plaene/" in h, "freie Meldung: App")
        gleich(h.count("Im Bauportal ansehen"), 2, "ohne App kein Knopf")
        pruefe("<li>Projekt anlegen</li><li>bestätigen</li>" in h, "Schritte als Liste")
        pruefe("Gesendet von Matthias Knauff" in h and "#2e7d5b" in h and "GK3" in h, "Absender, Farbe und Büro")
        pruefe("zwei Dinge." in h, "Einleitung in Absätzen")
        t = NM.text(d, "Matthias Knauff")
        pruefe("[NEU] Ausfertigungen <frei>" in t and "1. Projekt anlegen" in t and "Im Bauportal ansehen: https://bauportal.test/plaene/" in t, "Textfassung")
    _mit_adresse(f)
    if not os.environ.get("BAUPORTAL_URL"):   # ohne Adresse des Bauportals: kein Knopf, der ins Leere führt
        pruefe("Im Bauportal ansehen" not in NM.html(NM.sauber(ENTWURF), cf={}), "ohne Adresse kein Knopf")


def test_speichern_raeumt_alte_bilder():
    c = _db()
    alt = (datetime.now() - timedelta(days=2)).isoformat(timespec="seconds")
    jung = datetime.now().isoformat(timespec="seconds")
    c.executemany("INSERT INTO neumail_bild(id, wer, mime, groesse, data, erstellt) VALUES(?,?,?,?,?,?)",
                  [(1, 5, "image/png", 3, b"abc", alt), (2, 5, "image/png", 3, b"def", alt), (3, 5, "image/png", 3, b"ghi", jung), (4, 6, "image/png", 3, b"jkl", alt)])
    d = NM.speichern(c, 5, {"meldungen": [{"titel": "A", "bild": 2}, {"titel": "B", "bild": 4}]}, "test")
    gleich([m["bild"] for m in d["meldungen"]], [2, None], "fremdes Bild (andere Person) fällt weg")
    gleich([r["id"] for r in c.execute("SELECT id FROM neumail_bild ORDER BY id")], [2, 3, 4], "altes unbenutztes weg, junges bleibt (Rückgängig), fremdes bleibt")
    gleich(json.loads(c.execute("SELECT data FROM bp_store WHERE key='neumail:entwurf:5'").fetchone()["data"])["meldungen"][0]["titel"], "A", "Entwurf je Person")
