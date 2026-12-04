"""PDF-Editor mit dem alten Bauportal verbinden (04.12.2026): Ordnerinhalt aus „Alle Dateien“ und Planliste wie in „Pläne & Dateien“."""
from lib import gleich


def test_ordner_inhalt():
    from bpcore.pdfeditor_konto import ordner_inhalt
    res = {"ordner": ["9 Pläne", "9 Pläne/Alt", "Fotos", "Leer"], "dateien": [["9 Pläne/A526 5.1.1.2 Grundriss.pdf", 10, 0], ["9 Pläne/Alt/x.pdf", 5, 0], ["Brief.pdf", 3, 0]]}
    gleich([(e["name"], e["ordner"]) for e in ordner_inhalt(res, "")], [("9 Pläne", True), ("Fotos", True), ("Leer", True), ("Brief.pdf", False)], "oben")
    gleich([(e["name"], e["ordner"]) for e in ordner_inhalt(res, "9 Pläne")], [("Alt", True), ("A526 5.1.1.2 Grundriss.pdf", False)], "Unterordner")


def test_plaene_aus():
    from bpcore.pdfeditor_konto import plaene_aus
    d = lambda n, t: {"pfad": "9 Pläne/" + n, "name": n, "ordner": "9 Pläne", "groesse": 1, "mtime": t}
    pl = plaene_aus([d("A526 5.1.1.2 Grundriss EG.pdf", 1), d("A526 5.1.1.2 INDEX B Grundriss EG.pdf", 2), d("Baustelle.pdf", 3)], {}, {})
    gleich([(p["nr"], [s["index"] for s in p["staende"]]) for p in pl], [("5.1.1.2", ["B", ""])], "neuester Stand zuerst, ohne Plannummer nicht")
