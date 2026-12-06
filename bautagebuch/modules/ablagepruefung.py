"""Ablage aufräumen (Verwaltung → System; nur Administrator:innen – /api/audit…, app.admin_only). Logik: core/ablagepruefung.py.

GET  /api/audit/ablage[?alle=1]          Stand (Fortschritt) und Ergebnis; alle=1 zeigt auch „Kein Problem“
POST /api/audit/ablage/start {bereich: alles|projekt, project_id, zeitraum: tag|woche|monat|jahr|frei|alles, ab}   Untersuchung anmelden – der Container „dienste“ arbeitet sie ab
POST /api/audit/ablage/halt              laufende Untersuchung anhalten (das bis dahin Gelesene wird nicht ausgewertet)
POST /api/audit/ablage/ok {schluessel, an}   Fund als „Kein Problem“ merken bzw. wieder zeigen
GET  /api/audit/ablage/excel             Bericht als Excel (alle Funde, je Art ein Blatt)
"""
import io
from datetime import datetime

from flask import Blueprint, g, jsonify, request, send_file

from core import ablagepruefung as AP, audit, db

bp = Blueprint("ablagepruefung", __name__)


@bp.get("/api/audit/ablage")
def lesen():
    with db.tx() as c:
        return jsonify(AP.lesen(c, request.args.get("alle") == "1"))


@bp.post("/api/audit/ablage/start")
def start():
    d = request.get_json(silent=True) or {}
    bereich = "projekt" if d.get("bereich") == "projekt" else "alles"
    pid = d.get("project_id") if isinstance(d.get("project_id"), int) else None
    if bereich == "projekt" and not pid:
        return jsonify(error="Oben ist kein Projekt gewählt."), 400
    try:
        seit = AP.seit_aus(d.get("zeitraum"), d.get("ab") or "")
    except ValueError as e:
        return jsonify(error=str(e)), 400
    with db.tx() as c:
        if AP.auftrag(c, g.user["name"], bereich, pid, seit):
            audit.log(c, g.user["name"], "konto", "Ablage aufräumen: Untersuchung gestartet", bereich)
        return jsonify(AP.lesen(c))


@bp.post("/api/audit/ablage/halt")
def halt():
    with db.tx() as c:
        AP.anhalten(c)
        return jsonify(AP.lesen(c))


@bp.post("/api/audit/ablage/ok")
def ok():
    d = request.get_json(silent=True) or {}
    if not isinstance(d.get("schluessel"), str):
        return jsonify(error="Kein Fund angegeben."), 400
    with db.tx() as c:
        AP.ok_setzen(c, d["schluessel"], bool(d.get("an", True)), g.user["name"])
        return jsonify(AP.lesen(c, request.args.get("alle") == "1"))


@bp.get("/api/audit/ablage/excel")
def excel():
    from openpyxl import Workbook
    from openpyxl.styles import Font
    with db.tx() as c:
        d = AP.lesen(c, True)
    erg = d["ergebnis"]
    if not erg:
        return jsonify(error="Noch keine Untersuchung."), 404
    wb = Workbook()
    ws = wb.active
    ws.title = "Übersicht"
    ws.append(["Ablage aufräumen", f"Stand {erg['zeit'][:16].replace('T', ' ')}", f"{erg['dateien']} Dateien in {erg['ordner']} Ordnern",
               f"geändert seit {datetime.fromtimestamp(erg['seit']).strftime('%d.%m.%Y')}" if erg.get("seit") else "alles"])
    ws.append([])
    for art, titel in AP.ARTEN.items():
        ws.append([titel, erg["gesamt"].get(art, 0)])
    ws["A1"].font = Font(bold=True)
    for art, titel in AP.ARTEN.items():
        b = wb.create_sheet(titel[:31].replace("(", "").replace(")", "").replace("/", " "))
        b.append(["Fund", "Erklärung", "Pfad", "Größe (Byte)", "Geändert", "Hinweis", "Kein Problem"])
        for z in b[1]:
            z.font = Font(bold=True)
        for f in erg["funde"].get(art, []):
            for i, z in enumerate(f["zeilen"]):
                b.append([f["titel"] if i == 0 else "", f["text"] if i == 0 else "", z["pfad"].replace("/", "\\"), z["groesse"] or None,
                          datetime.fromtimestamp(z["mtime"]).strftime("%d.%m.%Y") if z["mtime"] else "", z["hinweis"], "ja" if f["ok"] and i == 0 else ""])
        for spalte, breite in zip("ABCDEFG", (40, 40, 90, 14, 12, 24, 12)):
            b.column_dimensions[spalte].width = breite
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return send_file(out, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True,
                     download_name=f"Ablage aufräumen {erg['zeit'][:10]}.xlsx")
