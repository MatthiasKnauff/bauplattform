"""Stempeln auf jeder Druckseite (bpcore/stempel_druck.py, 15.11.2026): Vorschlag auf der letzten Seite, gemerkte Lage gilt,
Stempel landet wirklich im PDF (eine Seite mehr Inhalt, gleiche Seitenzahl). Ohne Datenbank, mit einem gemalten Stempelbild."""
import io

from lib import gleich, pruefe


def _pdf(n):
    from reportlab.pdfgen import canvas
    b = io.BytesIO(); c = canvas.Canvas(b)
    for i in range(n):
        c.drawString(72, 720, f"Seite {i + 1}"); c.showPage()
    c.save(); return b.getvalue()


def _png():
    from PIL import Image
    b = io.BytesIO(); Image.new("RGBA", (260, 100), (30, 60, 160, 255)).save(b, "PNG"); return b.getvalue()


def test_vorschlag_letzte_seite():
    from bpcore import stempel_druck as SD
    v = SD.vorschlag(3)
    gleich({o["art"] for o in v}, {"buero", "sig"}, "Bürostempel und Unterschrift vorgeschlagen")
    pruefe(all(o["s"] == 2 and o["teil"] == "doc" for o in v), "auf der letzten Seite")
    pruefe(all(0 <= o["x"] <= 1 - o["w"] and 0 <= o["y"] <= 1 - o["h"] for o in v), "innerhalb der Seite")


def test_stempel_im_pdf():
    from bpcore import stempel_druck as SD, stempel_paket as SP
    pdf = _pdf(2)
    out = SP.anwenden(pdf, SD.vorschlag(2), {"doc": 0}, lambda art: _png() if art == "buero" else None)
    gleich(SP.seiten(out), 2, "Seitenzahl bleibt")
    pruefe(len(out) > len(pdf), "Stempel eingesetzt")
    weg = [{**o, "weg": True} for o in SD.vorschlag(2)]
    gleich(SP.anwenden(pdf, weg, {"doc": 0}, lambda art: _png()), pdf, "gelöschte Stempel: PDF unverändert")


def test_tuerliste_im_lv():
    """Welche Elemente der Türliste stecken im LV: aus „tl“ (Liste vorne) und „quelle“ (Tür-Nummern); Systembeschreibungen zählen nicht."""
    import ava_tuerdruck as TD
    items = [{"typ": "titel", "tl": "1|Innentüren"}, {"typ": "pos", "tl": "1|Innentüren|sys", "kurz": "Systembeschreibung"},
             {"typ": "pos", "tl": "1|Innentüren|ab12", "quelle": "Türliste: T 0.01, T 0.02"}, {"typ": "pos", "tl": "x7k2m9|Fenster|cd34", "quelle": "Türliste: F 1, ?"},
             {"typ": "pos", "kurz": "Mauerwerk"}]
    gleich(TD.lv_elemente(items), {"1": {"T 0.01", "T 0.02"}, "x7k2m9": {"F 1"}}, "Elemente je Liste")
    gleich(TD.lv_elemente([]), {}, "LV ohne Türliste")
    kopf, zeilen, sp = TD._zeilen([{"nr": "T 0.01", "otsch": True, "licht": True}], False)
    pruefe("Ausstattung" in kopf, "Ausstattung als eine Spalte")
    pruefe("Obentürschließer" in zeilen[0][sp.index("_aus")], "Marken der Ausstattung")


def test_seiten_nach_format():
    """Drucken nach Format (30.11.2026): der Kern gibt nur die gewählten Seiten zurück – je Papierformat ein Druckauftrag."""
    from pypdf import PdfReader
    from reportlab.lib.pagesizes import A3, A4, landscape
    from reportlab.pdfgen import canvas
    from bpcore import stempel_druck as SD
    b = io.BytesIO(); c = canvas.Canvas(b)
    for gr in (A4, landscape(A3), A4, landscape(A3)):
        c.setPageSize(gr); c.drawString(72, 72, "x"); c.showPage()
    c.save()
    R = PdfReader(io.BytesIO(SD.seiten(b.getvalue(), [1, 3])))
    gleich(len(R.pages), 2, "nur die A3-Seiten")
    gleich({round(float(p.mediabox.width)) for p in R.pages}, {1191}, "A3-Blatt unverändert")
    gleich({int(p.get("/Rotate") or 0) for p in R.pages}, {90}, "A3 quer hochkant gedreht – wie der Drucker das Blatt einzieht")
    gleich({int(p.get("/Rotate") or 0) for p in PdfReader(io.BytesIO(SD.seiten(b.getvalue(), [0, 2]))).pages}, {0}, "A4 hoch bleibt")
