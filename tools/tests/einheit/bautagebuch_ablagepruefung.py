"""Ablage aufräumen (core/ablagepruefung.py): Einlesen an einem echten Ordner, gleiche Dateien über den Inhalt, Auswertung je Art –
ohne Dateiserver und ohne Datenbank."""
import os, tempfile, time

from lib import gleich, pruefe


def _baum(td, dateien):
    for pfad, inhalt in dateien.items():
        p = os.path.join(td, *pfad.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if inhalt is not None:
            open(p, "wb").write(inhalt)


def test_einlesen_und_gleiche_dateien():
    from core import ablagepruefung as AP, remote
    with tempfile.TemporaryDirectory() as td:
        plan = b"%PDF " + b"x" * 70000
        _baum(td, {"A483 Kita/3. Plaene/A483 Grundriss.pdf": plan, "A483 Kita/_Eingang/Grundriss C.pdf": plan,
                   "A483 Kita/3. Plaene/A483 Schnitt.pdf": b"%PDF " + b"y" * 70000,   # gleich groß, anderer Inhalt
                   "A438 Haus/A483 Grundriss.pdf": plan, "A483 Kita/Thumbs.db": b"z", "A483 Kita/leer/x": None})
        t = remote.Folder(td)
        dateien, ordner = [], {}
        pruefe(AP.einlesen(t, ["A483 Kita"], "", dateien, ordner) and AP.einlesen(t, ["A438 Haus"], "", dateien, ordner), "eingelesen")
        gleich(len(dateien), 4, "Thumbs.db zählt nicht")
        pruefe(ordner.get("A483 Kita/leer") == 0, "leere Ordner sind dabei")
        gelesen = []
        G = AP.gleiche_dateien(dateien, lambda p, n: (gelesen.append(n), t.pruefsumme(p, n))[1])
        gleich(len(G), 1, "eine Gruppe")
        gleich(sorted(d[0] for d in G[0]), ["A438 Haus/A483 Grundriss.pdf", "A483 Kita/3. Plaene/A483 Grundriss.pdf", "A483 Kita/_Eingang/Grundriss C.pdf"], "die drei gleichen")
        pruefe(None in gelesen, "große Dateien ganz verglichen")
        import hashlib
        gleich(t.pruefsumme("A483 Kita/3. Plaene/A483 Grundriss.pdf"), hashlib.sha1(plan).hexdigest(), "Prüfsumme stückweise = ganze Datei")
        gleich(t.pruefsumme("A483 Kita/3. Plaene/A483 Grundriss.pdf", 1000), hashlib.sha1(plan[:1000]).hexdigest(), "Prüfsumme nur über den Anfang")


def test_auswerten():
    from core import ablagepruefung as AP
    jetzt = int(time.time())
    a = ("A483 Kita/3. Plaene/A483 Grundriss.pdf", 5, jetzt - 100)
    b = ("A483 Kita/_Eingang/Grundriss C.pdf", 5, jetzt)
    c = ("A438 Haus/A483 Grundriss.pdf", 5, jetzt)
    dateien = [a, b, c, ("A483 Kita/8. Fotos + Bautagebuch/A483 Bautagebuch/A483 Bautagebuch 2026-11-12_old1.pdf", 9, jetzt),
               ("A483 Kita/A483 8.Fotos+Bautagebuch/foto.jpg", 3, jetzt),
               ("A999 Alt/x.pdf", 1, jetzt), ("Sonstiges Kita Rüttenscheid/y.pdf", 1, jetzt),
               ("A483 Kita/Pläne/Pläne/z.pdf", 1, jetzt),
               ("Bauportal:02 Wiki/Abdichtung/detail.pdf", 4, jetzt), ("Bauportal:alt/q.txt", 1, jetzt)]
    ordner = {o: 0 for o in ["A483 Kita", "A483 Kita/3. Plaene", "A483 Kita/_Eingang", "A438 Haus", "A483 Kita/8. Fotos + Bautagebuch",
                             "A483 Kita/8. Fotos + Bautagebuch/A483 Bautagebuch", "A483 Kita/A483 8.Fotos+Bautagebuch", "A999 Alt",
                             "Sonstiges Kita Rüttenscheid", "A483 Kita/Leer/Unter", "A483 Kita/Leer", "A483 Kita/Pläne", "A483 Kita/Pläne/Pläne",
                             "A483 Kita/1. Leistungsphasen", "Bauportal:02 Wiki", "Bauportal:02 Wiki/Abdichtung", "Bauportal:alt"]}
    projekte = [{"id": 1, "name": "A483 Kita Rüttenscheid", "code": "A483", "archived": False},
                {"id": 2, "name": "A438 Haus Meier", "code": "A438", "archived": False},
                {"id": 3, "name": "A500 Neubau Schule", "code": "A500", "archived": False}]
    portal = {"ordner_soll": {"01 Eingang", "02 Wiki"}, "oben": ["02 Wiki", "alt"], "wiki": "02 Wiki", "wiki_db": ["Abdichtung/fehlt.pdf"]}
    F = AP.auswerten(dateien, ordner, projekte, [[c, b, a]], portal, ["1. Leistungsphasen"])
    d = F["doppelt"][0]["zeilen"]
    gleich(d[0]["pfad"], a[0], "richtig: Kürzel passt zum Ordner")
    gleich({z["pfad"]: z["hinweis"] for z in d[1:]}, {b[0]: "anderer Name", c[0]: "anderes Projekt"}, "Hinweise")
    titel = [f["titel"] for f in F["ordner"]]
    pruefe(any("8. Fotos + Bautagebuch" in t and "A483 8.Fotos+Bautagebuch" in t for t in titel), "Schreibweise: " + str(titel))
    pruefe(any("Pläne im gleichnamigen" in t for t in titel), "Ordner im gleichnamigen Ordner")
    gleich([f["titel"] for f in F["ort"]], ["A483 Grundriss.pdf"], "fremdes Kürzel im Namen")
    v = [f["titel"] for f in F["verwaist"]]
    pruefe("A999 Alt" in v and "A500 Neubau Schule" in v and "Bauportal\\alt" in v, "verwaist: " + str(v))
    pruefe("Abdichtung/detail.pdf" in v and "Abdichtung/fehlt.pdf" in v, "Wiki ohne Eintrag und Eintrag ohne Datei")
    o = F["ohne_nr"][0]
    gleich((o["titel"], o["text"]), ("Sonstiges Kita Rüttenscheid", "vermutlich A483 Kita Rüttenscheid"), "ohne Nummer mit Vorschlag")
    gleich(len(F["alt"]), 1, "alter Stand")
    gleich([f["zeilen"][0]["pfad"] for f in F["leer"]], ["A483 Kita/Leer"], "nur der oberste leere Ordner, Projektvorlage nicht")
    gleich(AP.auswerten(dateien, ordner, projekte, [[c, b, a]], portal)["doppelt"][0]["schluessel"], F["doppelt"][0]["schluessel"], "Schlüssel bleibt gleich")


def test_kuerzel_und_name():
    from core import ablagepruefung as AP
    gleich([AP.haupt(n) for n in ("A450.7 Kordts", "A483_Plan.pdf", "2026-11-12 Foto", "EG Grundriss", "a483 x")], ["A450", "A483", "", "", "A483"], "Kürzel")
    gleich(AP.norm("A483 8.Fotos+Bautagebuch"), AP.norm("A483 8. Fotos + Bautagebuch"), "Schreibweise gleich")
    gleich(AP.norm("Pläne"), AP.norm("Plaene"), "Umlaute")


def test_zeitraum():
    """Zeitraum (06.12.2026): nur Funde mit einer Änderung seit dann; Ordner bekommen ihr jüngstes Datum; verglichen werden nur
    Größen mit einer jüngeren Datei; eine Kopie zählt mit ihrer Erstellzeit."""
    from core import ablagepruefung as AP
    jetzt = 1_800_000_000
    gleich(AP.seit_aus("woche", jetzt=jetzt), jetzt - 7 * 86400, "1 Woche")
    gleich(AP.seit_aus("alles"), None, "alles")
    gleich(AP.seit_aus("frei", "2026-12-01"), __import__("datetime").datetime(2026, 12, 1).timestamp(), "frei ab Datum")
    try:
        AP.seit_aus("frei", "")
        pruefe(False, "frei ohne Datum wird abgelehnt")
    except ValueError:
        pass
    gleich(AP._zeit({"mtime": 100, "ctime": 900}), 900, "Kopie: Erstellzeit zählt")
    alt, neu = jetzt - 400 * 86400, jetzt - 3600
    a, b = ("A1 X/a.pdf", 5, alt), ("A1 X/b.pdf", 5, neu)
    c, d = ("A1 X/c.pdf", 7, alt), ("A1 X/d.pdf", 7, alt)
    gelesen = []
    G = AP.gleiche_dateien([a, b, c, d], lambda p, n: (gelesen.append(p), "h")[1], seit=jetzt - 86400)
    gleich((len(G), sorted(set(gelesen))), (1, ["A1 X/a.pdf", "A1 X/b.pdf"]), "nur Größen mit einer jüngeren Datei verglichen")
    ordner = {"A1 X": 4, "A1 X/Leer neu": 0, "A1 X/Leer alt": 0}
    zeiten = {"A1 X/Leer neu": neu, "A1 X/Leer alt": alt}
    F = AP.auswerten([a, b, c, d], ordner, [{"id": 1, "name": "A1 X", "code": "A1", "archived": False}], [[a, b], [c, d]], None, (), zeiten, jetzt - 86400)
    gleich(len(F["doppelt"]), 1, "alte Kopien fallen weg")
    gleich([f["zeilen"][0]["pfad"] for f in F["leer"]], ["A1 X/Leer neu"], "nur der neue leere Ordner")
    gleich(F["leer"][0]["zeilen"][0]["mtime"], neu, "Ordner mit Datum")
    gleich(len(AP.auswerten([a, b, c, d], ordner, [], [[a, b], [c, d]], None, (), zeiten)["doppelt"]), 2, "ohne Zeitraum alles")
