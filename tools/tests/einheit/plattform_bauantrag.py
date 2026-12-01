"""Rechentests Bauantrag: Anlagen der NRW-Seite erkennen (zwei Links je Anlage, Titel, Nummer), Fassung aus der Adresse, nur sichere Adressen."""
from lib import gleich, mini_pdf, pruefe

from bpcore import bauantrag_formulare as BF, dateien

SEITE = """<div id="attachments">
<a href="/system/files/2026-08/smbl_23210_20000308_a_anlage1.1.pdf">(Anlage I/1 Baugenehmigungsverfahren § 65 BauO NRW 2018)</a>
<a href="/system/files/2026-08/smbl_23210_20000308_a_anlage1.1.pdf">Anlage I/1 Baugenehmigungsverfahren § 65 BauO NRW 2018 (PDF) Barrierefrei</a>
<a href="/system/files/2026-11/2026-11-0007663.pdf">Anlage I/2 Vereinfachtes Baugenehmigungsverfahren &sect; 64 BauO NRW 2018 (PDF) Barrierefrei</a>
<a href="/system/files/BA/47790-50738-smbl_23210_20000308_a_anlageii4.pdf">Anlage II/4 Bericht Bauzustandsbesichtigung (PDF) Nicht barrierefrei</a>
<a href="/impressum">Impressum</a></div>"""


def test_anlagen_der_nrw_seite():
    """Jede Anlage einmal, mit Nummer, Titel ohne „(PDF) Barrierefrei“ und voller Adresse."""
    A = BF.anlagen_lesen(SEITE, "https://recht.nrw.de/lrmb/verwaltungsvorschrift/10112026-verwaltungsvorschrift-zur-verordnung-ueber-bautechnische")
    gleich([a["nr"] for a in A], ["I/1", "I/2", "II/4"], "drei Anlagen")
    gleich(A[1]["titel"], "Vereinfachtes Baugenehmigungsverfahren § 64 BauO NRW 2018", "Titel")
    gleich(A[0]["url"], "https://recht.nrw.de/system/files/2026-08/smbl_23210_20000308_a_anlage1.1.pdf", "volle Adresse")
    gleich(BF._fassung("https://recht.nrw.de/lrmb/verwaltungsvorschrift/10112026-verwaltungsvorschrift-zur", ""), "10.11.2026", "Fassung aus der Adresse")


AKNW = """<h2>Downloads</h2>
<a href="fileadmin/user_upload/Bauantragsformulare_Vertragshilfen/202609_Bauantragsformulare-2026-September/mb2026-220-anlage1.1.pdf" class="download">Anlage I-1 - Bauantrag für große Sonderbauten</a>
<a href="fileadmin/user_upload/Bauantragsformulare_Vertragshilfen/202609_Bauantragsformulare-2026-September/mb2026-220-anlage1.2.pdf">Anlage I-2 - Bauantrag für vereinfachtes Genehmigungsverfahren</a>
<a href="fileadmin/user_upload/Bauantragsformulare_Vertragshilfen/anlage_i_2.1_anzeige_befristete_nutzungsaenderung.pdf">Anlage I-2.2- Anzeige der befristeten Nutzungsänderung</a>"""


def test_anlagen_der_aknw_seite():
    """Seite der Architektenkammer: „Anlage I-2“ wird wie „Anlage I/2“ erkannt, Fassung aus dem Ordnernamen."""
    A = BF.anlagen_lesen(AKNW, "https://www.aknw.de/berufspraxis/planen-und-bauen/bauantragsformulare")
    gleich([a["nr"] for a in A], ["I/1", "I/2", "I/2.2"], "Nummern")
    gleich(A[1]["titel"], "Bauantrag für vereinfachtes Genehmigungsverfahren", "Titel")
    pruefe(A[0]["url"].startswith("https://www.aknw.de/"), "volle Adresse")
    gleich(BF._fassung(A[0]["url"], ""), "09/2026", "Fassung aus dem Ordner")


def test_nur_sichere_adressen():
    """Keine http-Adressen und nichts im eigenen Netz (der Server ruft die Seite ab)."""
    for u in ("http://recht.nrw.de/x", "https://127.0.0.1/x", "https://localhost/x", "ftp://a.de/x"):
        try:
            BF._sicher(u)
            pruefe(False, f"abgelehnt: {u}")
        except (ValueError, OSError):
            pass


def test_amtliches_formular_ausfuellen():
    """Ein ausfüllbares Formular (wie die NRW-Vordrucke): Felder werden an Name/Tooltip erkannt, Gebäudeklasse angekreuzt, nichts eigenes dazu."""
    import io
    from pypdf import PdfReader
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); cv = canvas.Canvas(buf, pagesize=A4); f = cv.acroForm
    f.textfield(name="Text1", tooltip="Bauherrschaft Name, Vorname / Firma", x=50, y=700, width=300, height=18)
    f.textfield(name="Text2", tooltip="Baugrundstück Gemarkung(en)", x=50, y=650, width=300, height=18)
    f.textfield(name="Text3", tooltip="Baugrundstück Flur(e)", x=50, y=620, width=300, height=18)
    f.textfield(name="Text4", tooltip="Baugrundstück Flurstück(e)", x=50, y=590, width=300, height=18)
    f.checkbox(name="GK3", tooltip="Gebäudeklasse 3", x=50, y=550, size=12)
    f.checkbox(name="GK4", tooltip="Gebäudeklasse 4", x=80, y=550, size=12)
    cv.showPage(); cv.save()
    W = {"bauherr_name": "Tierschutzverein RT", "gemarkung": "Altenessen", "flur": "12", "flurstueck": "345", "gebaeudeklasse": "3"}
    data, gefuellt, n = BF.ausfuellen(buf.getvalue(), W)
    F = PdfReader(io.BytesIO(data)).get_fields()
    gleich((F["Text1"].get("/V"), F["Text2"].get("/V"), F["Text3"].get("/V"), F["Text4"].get("/V")), ("Tierschutzverein RT", "Altenessen", "12", "345"), "Textfelder")
    pruefe(str(F["GK3"].get("/V")) not in ("", "None", "/Off") and str(F["GK4"].get("/V")) in ("None", "/Off", ""), f"GK 3 angekreuzt: {F['GK3'].get('/V')} / {F['GK4'].get('/V')}")
    gleich((gefuellt, n), (5, 6), "5 von 6 Feldern")
    # im PDF ausfüllen: Lage der Felder, Zuordnung auch leerer Felder, zurück in den Antrag, eigene Werte für Felder ohne Zuordnung
    Wd = BF.widgets(buf.getvalue())
    t1 = next(x for x in Wd if x["name"] == "Text1")
    pruefe(abs(t1["x"] - 50 / 595.28) < 0.01 and abs(t1["y"] - (841.89 - 718) / 841.89) < 0.01 and t1["typ"] == "text", f"Lage Text1 {t1}")
    gleich(next(x for x in Wd if x["name"] == "GK3")["typ"], "kreuz", "Kästchen erkannt")
    Z = BF.zuordnung(BF.felder(buf.getvalue()), BF.werte_v({}), alle=True)
    gleich((Z.get("Text1"), Z.get("Text4")), ("bh_name", "flurstueck"), "Zuordnung auch ohne Wert")
    gleich(BF.zurueck("bh_strasse", "Neue Str. 5", {"bauherr_anschrift": "Alte Str. 1, 45127 Essen"}), {"bauherr_anschrift": "Neue Str. 5, 45127 Essen"}, "Anschrift neu gebaut")
    gleich(BF.zurueck("gs_hausnr", "24a", {"gs_strasse": "Grillostr. 24"}), {"gs_strasse": "Grillostr. 24a"}, "Hausnummer")
    gleich(BF.zurueck("herstellung", "1.234.567,89 €", {}), {"herstellung": "1234567.89"}, "Betrag")
    d2, _, _ = BF.ausfuellen(buf.getvalue(), W, {"GK4": True, "Text1": "von Hand"})
    F2 = PdfReader(io.BytesIO(d2)).get_fields()
    pruefe(F2["Text1"].get("/V") == "von Hand" and str(F2["GK4"].get("/V")) not in ("", "None", "/Off"), "eigene Werte im PDF")


def test_portal_umgebaut_nichts_entfallen():
    """Liefert das Portal deutlich weniger Vordrucke als bisher, gilt es als umgebaut: nichts wird als „entfallen“ markiert, Meldung „kaputt“."""
    from bpcore import db
    land = "SL"   # Testland, wird am Ende aufgeräumt
    try:
        with db.tx() as c:
            c.execute("DELETE FROM bauantrag_formular WHERE land=?", (land,))
            for i in range(6):
                c.execute("INSERT INTO bauantrag_formular(land, schluessel, nr, titel, url, status) VALUES(?,?,?,?,?, 'aktuell')", (land, f"I/{i}", f"I/{i}", "Test", f"https://x.de/{i}.pdf"))
            c.execute("INSERT INTO bp_store(key, data, updated, updated_by) VALUES(?,?,?,?) ON CONFLICT (key) DO UPDATE SET data=EXCLUDED.data",
                      (f"bauantrag:quelle:{land}", '{"url": "https://x.de/"}', "", "test"))
        alt_holen, alt_sicher = BF._holen, BF._sicher
        BF._holen = lambda url, m=0: ("https://x.de/", b'<a href="/1.pdf">Anlage I/1 Test</a>') if url.endswith("/") else ("", b"%PDF-1.4")
        try:
            erg = BF.pruefen(db.tx, land, "test")
        finally:
            BF._holen, BF._sicher = alt_holen, alt_sicher
        pruefe(erg["kaputt"] and "umgebaut" in erg["fehler"], f"als umgebaut erkannt: {erg}")
        with db.tx() as c:
            st = [r["status"] for r in c.execute("SELECT status FROM bauantrag_formular WHERE land=?", (land,)).fetchall()]
            gleich(st.count("entfallen"), 0, "nichts entfallen")
            pruefe(any(l == land for l, _ in BF.kaputt(c)), "als „Portal nicht lesbar“ gemerkt")
            roh = mini_pdf("test")
            fid = BF.hochladen(c, land, "I/9", "Eigenes", roh, "test")
            r = c.execute("SELECT daten, datei_ref FROM bauantrag_formular WHERE id=?", (fid,)).fetchone()
            pruefe(BF.mit_daten(c, r)["daten"] == roh, "selbst hochgeladen – lesbar, gleich wo es liegt")
            if dateien.an(c):   # Dateispeicher an: der Vordruck liegt nicht als Datei in der Datenbank
                pruefe(r["daten"] is None and r["datei_ref"], "Vordruck im Dateispeicher, nicht in der Datenbank")
    finally:
        with db.tx() as c:
            c.execute("DELETE FROM bauantrag_formular WHERE land=?", (land,))
            c.execute("DELETE FROM bp_store WHERE key LIKE ?", (f"bauantrag:%:{land}",))


def test_textfeld_ohne_weissen_hintergrund():
    """Manche Vordrucke legen das Feld „Ort, Datum“ mit weißem Hintergrund über die Beschriftung – ausgefüllt und leer bleibt sie lesbar."""
    import io
    from pypdf import PdfReader
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); cv = canvas.Canvas(buf, pagesize=A4); f = cv.acroForm
    cv.drawString(52, 312, "Ort, Datum")
    f.textfield(name="ort_datum_entwurf", tooltip="Ort, Datum Entwurfsverfasser", x=50, y=300, width=200, height=15, fillColor=colors.white)
    f.textfield(name="ort_datum_bauherr", tooltip="Ort, Datum Bauherrschaft", x=300, y=300, width=200, height=15, fillColor=colors.white)
    cv.showPage(); cv.save()
    data, _, _ = BF.ausfuellen(buf.getvalue(), {"ev_ort": "Essen"})
    for a in PdfReader(io.BytesIO(data)).pages[0]["/Annots"]:
        a = a.get_object()
        pruefe("/BG" not in (a.get("/MK") or {}), f"{a['/T']}: kein Hintergrund im Feld")
        ap = a["/AP"]["/N"].get_object().get_data()
        pruefe(b"1 1 1 rg" not in ap and b" re\nf" not in ap, f"{a['/T']}: Ansicht ohne weiße Fläche")


def test_anlage_aus_dateiname():
    """Selbst hochgeladene Vordrucke: Anlage aus Titel oder Dateiname (AKNW, recht.nrw.de) erkennen."""
    for t, soll in (("mb2026-220-anlage1.2", "I/2"), ("mb2026-220-anlage1.10.pdf", "I/10"), ("anlage_i_4_werbeanlage.pdf", "I/4"),
                    ("47790-50738-smbl_23210_20000308_a_anlageii4.pdf", "II/4"), ("Anlage I-2.2- Anzeige", "I/2.2"), ("Lageplan.pdf", "")):
        gleich(BF.nr_raten(t), soll, t)


def test_antragspaket():
    """Foto → PDF-Seite, Werte platzieren (auch auf gedrehten Seiten), Paket mit Inhaltsverzeichnis, Seite als Bild für „Platzieren“."""
    import io
    from PIL import Image
    from pypdf import PdfReader
    from bpcore import bauantrag_paket as BP
    im = Image.new("RGB", (1200, 1700), (240, 238, 230)); b = io.BytesIO(); im.save(b, "JPEG")
    scan = BP.bild_zu_pdf(b.getvalue())
    gleich(len(PdfReader(io.BytesIO(scan)).pages), 1, "Foto wird eine PDF-Seite")
    W = {"bauherr_name": "Muster Wohnbau GmbH", "flurstueck": "12/4"}
    P = [{"feld": "bauherr_name", "seite": 0, "x": 0.1, "y": 0.1, "w": 0.5, "h": 0.03, "groesse": 10},
         {"feld": "frei", "text": "siehe Anlage", "seite": 0, "x": 0.1, "y": 0.2, "w": 0.5, "h": 0.03, "groesse": 9},
         {"feld": "kreuz", "seite": 0, "x": 0.1, "y": 0.3, "w": 0.03, "h": 0.03, "groesse": 10}]
    t = PdfReader(io.BytesIO(BP.platzieren(scan, P, W))).pages[0].extract_text()
    pruefe("Muster Wohnbau GmbH" in t and "siehe Anlage" in t, f"platzierte Werte im PDF ({t[:60]!r})")
    paket = BP.paket_pdf([("trenner", "Antrag und Formulare", None), ("stueck", "Anlage I/2 Bauantrag", scan), ("trenner", "Nachweise", None),
                          ("stueck", "Nachbarzustimmung", scan)], ["Neubau EFH", "Stand heute"], weitere=[{"text": "Statik (folgt)", "an": True}, {"text": "Brandschutz", "an": False}], vorn=scan)
    rd = PdfReader(io.BytesIO(paket))
    gleich(len(rd.pages), 6, "Anschreiben + Inhaltsverzeichnis + 2 Trennblätter + 2 Stücke")
    t = rd.pages[1].extract_text()
    pruefe("Nachbarzustimmung" in t and "Statik (folgt)" in t and "Nachweise" in t, "Inhaltsverzeichnis mit Abschnitten und weiteren Unterlagen")
    pruefe("Brandschutz" not in t, "nicht angehakte Unterlagen stehen nicht im PDF")
    pruefe("Nachbarzustimmung" in rd.pages[4].extract_text(), "Trennblatt nennt seinen Inhalt")
    gleich([x["titel"] for x in BP.trenner({"trenner": [{"titel": "Formulare"}]})][:2], ["Formulare", BP.TRENNER[1]], "Trennblatt umbenannt")
    from pypdf import PdfWriter   # Plan im Querformat: im Paket hochkant gedreht, damit „Hochformat“ im Druckfenster nicht verkleinert (01.12.2026)
    qw = PdfWriter(); qw.add_blank_page(width=1191, height=842); qb = io.BytesIO(); qw.write(qb)
    rq = PdfReader(io.BytesIO(BP.paket_pdf([("stueck", "Grundriss", qb.getvalue())], ["Neubau"], deckblatt_an=False)))
    gleich([int(s.get("/Rotate") or 0) for s in rq.pages], [90], "Plan quer → hochkant gedreht")
    png, n, v = BP.seite_png(scan, 0, 400)
    pruefe(png[:4] == b"\x89PNG" and n == 1 and 0.6 < v < 0.8, "Seite als Bild, hochkant")


def test_sprungmarken_im_paket():
    """Paket bekommt benannte Ziele „schritt-…“: Formularfelder zeigen auf ihren Schritt, Bauvorlagen = Inhaltsverzeichnis, Prüfen = Anfang."""
    import io
    from pypdf import PdfReader
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from bpcore import bauantrag_paket as BP
    buf = io.BytesIO(); cv = canvas.Canvas(buf, pagesize=A4); f = cv.acroForm
    f.textfield(name="Text1", tooltip="Bauherrschaft Name, Vorname / Firma", x=50, y=600, width=300, height=18)
    cv.drawString(10, 10, "1"); cv.showPage()
    f.textfield(name="Text2", tooltip="Baugrundstück Gemarkung(en)", x=50, y=700, width=300, height=18)
    f.textfield(name="Text3", tooltip="Genaue Bezeichnung des Vorhabens", x=50, y=300, width=300, height=18)
    cv.drawString(10, 10, "2"); cv.showPage(); cv.save()
    rd = PdfReader(io.BytesIO(BP.paket_pdf([("trenner", "Antrag", None), ("stueck", "Anlage I/2", buf.getvalue())], ["Neubau"])))
    Z = {k: (rd.get_destination_page_number(v), float(v.top)) for k, v in rd.named_destinations.items()}
    gleich(sorted(Z), ["schritt-" + s for s in sorted(("verfahren", "beteiligte", "grundstueck", "vorhaben", "angaben", "bauvorlagen", "pruefen"))], "ein Ziel je Schritt")
    gleich(Z["schritt-beteiligte"][0], 2, "Bauherrschaft auf der ersten Formularseite")
    gleich((Z["schritt-grundstueck"][0], Z["schritt-vorhaben"][0]), (3, 3), "Grundstück und Vorhaben auf Seite 2 des Formulars")
    pruefe(Z["schritt-grundstueck"][1] > Z["schritt-vorhaben"][1], "Grundstück steht über dem Vorhaben")
    gleich((Z["schritt-bauvorlagen"][0], Z["schritt-pruefen"][0], Z["schritt-verfahren"][0]), (0, 0, 2), "Inhaltsverzeichnis, Anfang, erster Vordruck")


def test_anlagen_gliederung():
    """Anlagen: Nummern je Abschnitt (leere Abschnitte zählen nicht), genannte Pläne auf der Packliste, Dateinamen für digital."""
    from bpcore import bauantrag_anlagen as BAN
    P = {"anlagen": [{"id": "p1", "art": "plan", "text": "Grundriss EG", "nr": "101", "index": "B", "abschnitt": 3, "an": True, "stand": "bei"},
                     {"id": "s1", "art": "frei", "text": "Statik", "abschnitt": 5, "an": True, "stand": "nach"},
                     {"id": "x1", "art": "frei", "text": "aus", "abschnitt": 5, "an": False, "stand": "bei"}]}
    B = [{"key": "antrag", "name": "Antragsformular"}, {"key": "grundrisse", "name": "Bauzeichnungen – Grundrisse 1:100", "status": "da", "pflicht": True}]
    L = BAN.liste(P, B)
    gr = next(x for x in L if x["id"] == "b:grundrisse")
    pruefe(gr["durch_plaene"] and not gr["an"], "Bauvorlage „Grundrisse“ ist durch den Plan erledigt")
    gleich(next(x for x in L if x["id"] == "p1")["bezeichnung"], "Grundriss EG · Plan 101 Index B", "Plan mit Nummer und Index")
    paket = [{"key": "t1", "titel": "Antrag"}, {"key": "f9", "titel": "Bauantrag", "nr": "I/1"}, {"key": "t3", "titel": "Bauzeichnungen"}, {"key": "t4", "titel": "Beschreibungen"}, {"key": "t5", "titel": "Nachweise"}]
    G = BAN.gliederung(paket, ["t1", "f9", "t3", "t4", "t5"], L)
    gleich([(s["nr"], s["titel"], [e["nr"] for e in s["eintraege"]]) for s in G],
           [(1, "Antrag", ["1.1"]), (2, "Bauzeichnungen", ["2.1"]), (3, "Nachweise", ["3.1"])], "Abschnitte ohne Inhalt fallen weg")
    gleich([e["titel"] for e in BAN.packliste(G, "papier")], ["Grundriss EG · Plan 101 Index B"], "Packliste: nur was beiliegt")
    gleich(BAN.packliste(G, "digital"), [], "digital: keine Packliste")
    gleich(BAN.dateiname("2.1", "Grundriss EG · Plan 101 Index B"), "02-1_Grundriss_EG_Plan_101_Index_B.pdf", "Dateiname je Anlage")


def test_plot_und_ausfertigungen():
    """Papier (16.11.2026): Format eines PDFs, Grenze „selbst druckbar bis“, Einlegeblatt für geplottete Pläne, mehrere Ausfertigungen
    in einem PDF mit Vermerk, Auftragszettel für den Plotdienst."""
    import io
    from pypdf import PdfReader
    from reportlab.pdfgen import canvas
    from bpcore import bauantrag_anlagen as BAN

    def pdf(b, h, n=1):
        buf = io.BytesIO()
        cv = canvas.Canvas(buf, pagesize=(b * 72 / 25.4, h * 72 / 25.4))
        for i in range(n):
            cv.drawString(50, 50, f"Seite {i + 1}"); cv.showPage()
        cv.save()
        return buf.getvalue()
    gleich([(BAN.papier(pdf(b, h))["name"], BAN.zu_gross(BAN.papier(pdf(b, h))), BAN.zu_gross(BAN.papier(pdf(b, h)), "A1")) for b, h in ((210, 297), (420, 297), (841, 594), (1189, 841), (1500, 594))],
           [("A4", False, False), ("A3", False, False), ("A1", True, False), ("A0", True, True), ("594 × 1500 mm", True, True)], "Format (quer wie hoch) und Grenze")
    gleich((BAN.papier(b"kein pdf"), BAN.zu_gross(None)), (None, False), "unlesbar: Format unbekannt, gilt als druckbar")
    gleich(BAN.papier(pdf(210, 297, 3))["seiten"], 3, "Seitenzahl")
    eins = pdf(210, 297, 3)
    pruefe(BAN.ausfertigungen_pdf(eins, 1) is eins, "eine Ausfertigung: unverändert")
    R = PdfReader(io.BytesIO(BAN.ausfertigungen_pdf(eins, 3)))
    gleich(len(R.pages), 9, "drei Ausfertigungen hintereinander")
    gleich([i for i in range(9) if "Ausfertigung" in (R.pages[i].extract_text() or "")], [0, 3, 6], "Vermerk nur auf der ersten Seite jeder Ausfertigung")
    pruefe("Ausfertigung 2 von 3" in R.pages[3].extract_text() and "Seite 1" in R.pages[3].extract_text(), "Vermerk „Ausfertigung 2 von 3“, Inhalt bleibt")
    t = PdfReader(io.BytesIO(BAN.einlegeblatt_pdf("3.2", "Grundriss EG · Plan 101 Index B", "A1", ["Neubau Musterhaus"]))).pages[0].extract_text()
    pruefe("Anlage 3.2" in t and "Grundriss EG" in t and "als Plot" in t and "A1" in t, f"Einlegeblatt: {t!r}")
    t = PdfReader(io.BytesIO(BAN.plotauftrag_pdf([{"titel": "Grundriss EG", "format": "A1"}, {"titel": "Lageplan", "format": ""}], 3, "Bitte falten.\nAbholung Freitag.", ["Bauvorhaben X"], ["Büro Y"]))).pages[0].extract_text()
    pruefe("Plotauftrag" in t and "Grundriss EG" in t and "3×" in t and "Abholung Freitag" in t and "wie Datei" in t and "Büro Y" in t, f"Auftragszettel: {t!r}")
    # Gliederung reicht das Format des genannten Plans durch (für das Einlegeblatt)
    L = BAN.liste({"anlagen": [{"id": "p1", "art": "plan", "text": "Schnitt", "abschnitt": 3, "an": True, "stand": "bei", "pfad": "x.pdf", "format": {"b": 594, "h": 841, "name": "A1", "seiten": 1}}]}, [])
    G = BAN.gliederung([{"key": "t3", "titel": "Bauzeichnungen"}], ["t3"], L)
    gleich((G[0]["eintraege"][0]["format"], G[0]["eintraege"][0]["plan"]), ("A1", True), "Format am genannten Plan")


def test_angaben_der_vordrucke():
    """Angaben (16.11.2026): Felder ohne Antragsfeld sind Angaben des Projekts – gleiche Beschriftung in zwei Vordrucken = eine Angabe,
    ein Wert füllt beide; Felder der Behörde zählen nicht als offen; unbeschriftete gelten nur im eigenen Vordruck; platzierte Angaben."""
    import io
    from pypdf import PdfReader
    from reportlab.pdfgen import canvas
    from bpcore import bauantrag_angaben as BAA, bauantrag_formulare as BF, bauantrag_paket as BP

    def formular(felder):
        buf = io.BytesIO()
        cv = canvas.Canvas(buf)
        f = cv.acroForm
        for i, (name, tip, art) in enumerate(felder):
            if art == "kreuz":
                f.checkbox(name=name, tooltip=tip, x=50, y=750 - i * 30, size=12)
            else:
                f.textfield(name=name, tooltip=tip, x=50, y=750 - i * 30, width=300, height=18)
        cv.showPage(); cv.save()
        return buf.getvalue()
    a = formular([("Text1", "Bauherrschaft Name", "text"), ("Text2", "Zahl der Stellplätze", "text"), ("Text3", "Aktenzeichen der Bauaufsicht", "text"),
                  ("Kontrollkästchen1", "Heizung mit Wärmepumpe", "kreuz")])
    b = formular([("Feld7", "Zahl der Stellplätze", "text"), ("Text9", "", "text")])
    sa, sb = BP.sha(a), BP.sha(b)
    W = {"bauherr_name": "Familie Muster"}
    FA = [{"key": "bauherr_name", "label": "Bauherrschaft – Name / Firma", "wert": "Familie Muster", "quelle": "Projektdaten", "schritt": "beteiligte"}]
    VD = [{"key": "f1", "titel": "I/2 Bauantrag", "sha": sa, "F": BAA.felder(a, sa), "P": []},
          {"key": "f2", "titel": "Baubeschreibung", "sha": sb, "F": BAA.felder(b, sb),
           "P": [{"feld": "a:anzahl_der_wohnungen", "text": "Anzahl der Wohnungen", "art": "text", "seite": 0, "x": .1, "y": .1, "w": .3, "h": .02}]}]
    L = BAA.liste(VD, W, FA, {})
    Z = {z["key"]: z for z in L["zeilen"]}
    gleich((Z["f:bauherr_name"]["art"], Z["f:bauherr_name"]["wert"]), ("antrag", "Familie Muster"), "Antragsfeld mit Wert aus dem Antrag")
    st = Z["a:zahl_der_stellplaetze"]
    gleich((st["art"], st["in"]), ("angabe", ["I/2 Bauantrag", "Baubeschreibung"]), "gleiche Beschriftung in zwei Vordrucken = eine Angabe")
    pruefe(Z["a:aktenzeichen_der_bauaufsicht"]["amt"], "Aktenzeichen füllt die Behörde")
    gleich(Z["a:heizung_mit_waermepumpe"]["typ"], "kreuz", "Kästchen als Angabe")
    lose = [z for z in L["zeilen"] if z["key"].startswith("v:")]
    pruefe(len(lose) == 1 and lose[0]["nur_hier"] and lose[0]["in"] == ["Baubeschreibung"], f"unbeschriftetes Feld nur im eigenen Vordruck: {lose}")
    pruefe("a:anzahl_der_wohnungen" in Z and Z["a:anzahl_der_wohnungen"]["in"] == ["Baubeschreibung"], "platzierte Angabe")
    gleich(L["offen"], 3, "offen: Stellplätze, Wohnungen, unbeschriftetes Feld (nicht: Aktenzeichen, Kästchen)")
    gleich(BAA.schluessel_frei("Zahl der Stellplätze"), "a:zahl_der_stellplaetze", "beim Platzieren benannt = dieselbe Angabe wie im Formular")
    A = {"a:zahl_der_stellplaetze": "4", "a:heizung_mit_waermepumpe": True, "a:anzahl_der_wohnungen": "3"}
    gleich(BAA.liste(VD, W, FA, A)["offen"], 1, "nach dem Eintragen nur noch das unbeschriftete Feld offen")
    W2 = {**W, "_angaben": A}
    for d, s, feld in ((a, sa, "Text2"), (b, sb, "Feld7")):
        F = PdfReader(io.BytesIO(BF.ausfuellen(d, W2, None, s)[0])).get_fields()
        gleich(str(F[feld].get("/V")), "4", f"Stellplätze in {feld} gefüllt")
    F = PdfReader(io.BytesIO(BF.ausfuellen(a, W2, {"Text2": "5"}, sa)[0])).get_fields()
    gleich((str(F["Text2"].get("/V")), str(F["Kontrollkästchen1"].get("/V"))), ("5", "/Yes"), "älterer Wert nur in diesem Vordruck geht vor; Kästchen angekreuzt")
    gleich((BP.wert("a:anzahl_der_wohnungen", W2), BP.wert("a:heizung_mit_waermepumpe", W2, "", "kreuz"), BP.wert("a:fehlt", W2, "", "kreuz")), ("3", "✗", ""), "platzierte Angaben")


def test_bauvorlagen_drucken_oder_nennen():
    """16.11.2026: Dateien einer Bauvorlage (Schritt 6) stehen als eigene Anlagen – die Bauvorlage selbst nicht mehr doppelt;
    nur Genanntes mit Datei bekommt ein Platzhalterblatt (Plot oder „liegt gesondert bei“)."""
    import io
    from pypdf import PdfReader
    from bpcore import bauantrag_anlagen as BAN
    BV = [{"key": "grundrisse", "name": "Bauzeichnungen – Grundrisse 1:100", "status": "da", "pflicht": True},
          {"key": "statik", "name": "Standsicherheitsnachweis", "status": "da", "pflicht": True}]
    P = {"anlagen": [{"id": "bvd:1", "art": "datei", "bv": "grundrisse", "text": "Bauzeichnungen – Grundrisse 1:100", "pfad": "a/101.pdf", "abschnitt": 3, "an": True,
                      "format": {"b": 594, "h": 841, "name": "A1", "seiten": 1}}]}
    L = BAN.liste(P, BV)
    gleich(sorted(x["id"] for x in L), ["b:statik", "bvd:1"], "Grundrisse über ihre Datei, nicht als zweite Zeile")
    gleich(next(x for x in L if x["id"] == "bvd:1")["bv"], "grundrisse", "Bauvorlage am Eintrag")
    G = BAN.gliederung([{"key": "t3", "titel": "Bauzeichnungen"}, {"key": "t5", "titel": "Nachweise"}], ["t3", "t5"], L)
    E = {e["id"]: e for s in G for e in s["eintraege"]}
    gleich((E["bvd:1"]["datei"], E["bvd:1"]["plot"], E["b:statik"]["datei"]), (True, True, False), "Platzhalter nur für Genanntes mit Datei; A1 = Plot")
    t = PdfReader(io.BytesIO(BAN.einlegeblatt_pdf("2.1", "Baubeschreibung", "A4", [], plot=False))).pages[0].extract_text()
    pruefe("gesondert" in t and "Plot" not in t, f"Platzhalter ohne Plot: {t!r}")


def test_anlagen_reihenfolge_wie_checkliste():
    """Anlagen und Checkliste der Bauvorlagen in derselben Reihenfolge: Erhebungsbogen in Abschnitt 1 vorn, Dateien einer Bauvorlage an ihrem Platz."""
    from bpcore import bauantrag as BA, bauantrag_anlagen as BAN
    K = [k for k, *_ in BA.BAUVORLAGEN]
    gleich(K[:3], ["antrag", "statistik", "liegenschaft"], "Checkliste: Erhebungsbogen gleich hinter dem Antrag (Abschnitt 1)")
    gleich([k for k in K if k != "antrag"], sorted((k for k in K if k != "antrag"), key=lambda k: BAN.BV_ABSCHNITT.get(k, 5)), "Checkliste nach Abschnitten der Anlagen")
    BV = [{"key": k, "name": n, "status": "da", "pflicht": p} for k, n, _, p in BA.BAUVORLAGEN]
    P = {"anlagen": [{"id": "bvd:2", "art": "datei", "bv": "schnitte", "text": "Schnitte", "abschnitt": 3, "an": True},
                     {"id": "bvd:1", "art": "datei", "bv": "grundrisse", "text": "Grundrisse", "abschnitt": 3, "an": True}]}
    ids = [x["id"] for x in BAN.liste(P, BV)]
    pruefe(ids.index("b:statistik") < ids.index("b:liegenschaft") < ids.index("bvd:1") < ids.index("bvd:2") < ids.index("b:ansichten"), f"Reihenfolge wie die Checkliste: {ids}")


def test_statistik_nicht_doppelt():
    """17.11.2026: Erhebungsbogen als Vordruck im Paket (1.3) stand zusätzlich als Anlage „liegt bei“ (1.4) im Inhaltsverzeichnis."""
    from bpcore import bauantrag_anlagen as BAN, bauantrag_paket as BP
    B = [{"key": "statistik", "name": "Statistischer Erhebungsbogen", "status": "beigefuegt", "im_paket": True},
         {"key": "lageplan", "name": "Lageplan", "status": "da"}]
    assert [x["text"] for x in BAN.liste({}, B)] == ["Lageplan"], BAN.liste({}, B)
    assert [x["text"] for x in BP.deckblatt({}, B)["punkte"]] == ["Lageplan"]


def test_anschreiben_bauherrschaft():
    """Anschreiben an die Bauherrschaft (26.11.2026): Anschrift aus den Angaben der Bauherrschaft. Seit 30.11.2026 zählt die Zahl am Anschreiben
    an die Bauaufsicht alle Exemplare – eines davon bekommt die Bauherrschaft."""
    from bpcore import bauantrag_paket as BP
    W = {"bezeichnung": "Neubau EFH", "gs_strasse": "Weg 1", "gs_ort": "45127 Essen", "bauherr_name": "Familie Muster", "bauherr_anschrift": "Weg 2\n45127 Essen"}
    b = BP.anschreiben_bh({}, W, "Bauantrag")
    gleich((b["an"], b["empfaenger"]), (True, "Familie Muster\nWeg 2\n45127 Essen"), "Vorgaben")
    pruefe("ausfertigungen" not in b and "eine Ausfertigung" in b["text"] and "Neubau EFH" in b["text"], "keine eigene Zahl, Text nennt Vorhaben")
    a = BP.anschreiben({"anschreiben": {"ausfertigungen": 3}}, W, "Bauantrag")
    gleich((a["ausfertigungen"], a["behoerde"]), (3, 2), "3 insgesamt: 2 für die Bauaufsicht")
    pruefe("2-facher" in a["text"], "Text an die Bauaufsicht nennt ihre 2")
    a = BP.anschreiben({"anschreiben": {"ausfertigungen": 3}, "anschreiben_bh": {"an": False}}, W, "Bauantrag")
    gleich(a["behoerde"], 3, "ohne Anschreiben an die Bauherrschaft: alle 3 für die Bauaufsicht")


def test_doppelte_unterlagen_weg():
    """30.11.2026: dieselbe Datei als hochgeladene Unterlage und als beigelegte Anlage stand zweimal im Paket – die Dienste räumen die Unterlage
    ohne Anlage einmal weg (gleicher Pfad oder Inhalt); eine andere Unterlage bleibt."""
    import json
    from bpcore import bauantrag_paket as BP, db
    with db.tx() as c:
        pid = c.execute("INSERT INTO projects(name) VALUES('ZZ Test doppelt') RETURNING id").fetchone()["id"]
        aid = c.execute("INSERT INTO bauantrag(project_id, name) VALUES(?, 'Test') RETURNING id", (pid,)).fetchone()["id"]
        ins = "INSERT INTO bauantrag_unterlage(antrag_id, name, pfad, sha256, art, von) VALUES(?,?,?,?, 'beilegen', 't') RETURNING id"
        alt = c.execute(ins, (aid, "BRI mit Anbau.pdf", "Bauantrag/BRI mit Anbau.pdf", "aaa")).fetchone()["id"]
        anl = c.execute(ins, (aid, "Berechnungen – BRI mit Anbau.pdf", "Bauantrag/BRI mit Anbau.pdf", "aaa")).fetchone()["id"]
        kopie = c.execute(ins, (aid, "Kopie.pdf", "Andere/Kopie.pdf", "aaa")).fetchone()["id"]
        eigen = c.execute(ins, (aid, "Statik.pdf", "Bauantrag/Statik.pdf", "bbb")).fetchone()["id"]
        P = {"anlagen": [{"id": "bvd:1", "art": "datei", "ukey": f"u{anl}", "pfad": "Bauantrag/BRI mit Anbau.pdf"}],
             "reihe": ["t4", f"u{anl}", f"u{alt}", f"u{kopie}", f"u{eigen}"]}
        c.execute("UPDATE bauantrag SET daten=? WHERE id=?", (json.dumps({"_paket": P}), aid))
    try:
        with db.tx() as c:
            gleich(BP.doppelte_weg(c), 2, "zwei Doppelte (gleicher Pfad, gleicher Inhalt)")
            bleibt = sorted(r["id"] for r in c.execute("SELECT id FROM bauantrag_unterlage WHERE antrag_id=?", (aid,)).fetchall())
            gleich(bleibt, sorted([anl, eigen]), "die der Anlage und die eigene bleiben")
            gleich(json.loads(c.execute("SELECT daten FROM bauantrag WHERE id=?", (aid,)).fetchone()["daten"])["_paket"]["reihe"], ["t4", f"u{anl}", f"u{eigen}"], "Reihenfolge ohne sie")
            gleich(BP.doppelte_weg(c), 0, "beim nächsten Start nichts mehr")
    finally:
        with db.tx() as c:
            c.execute("DELETE FROM projects WHERE id=?", (pid,))
