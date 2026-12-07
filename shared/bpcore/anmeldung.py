"""Anmeldung – Kennwortprüfung und Anmelde-Bremse einmal für alle Apps (vorher je eine Kopie in Bautagebuch und Plattform).

pruefe(user, pw)   – Kennwort gegen den Hash des Benutzers; ohne Benutzer wird gegen einen Platzhalter geprüft (gleiche Dauer).
neu_pruefen(pw, name, alt) – Fehlermeldung für ein neues Kennwort oder None.
zu_viele / fehlversuch / frei – Bremse nach Fehlversuchen, je Prozess im Speicher.
notfallzugang(c, name, kennwort) – Kennwort aus dem Stack setzen (NOTFALL_ANMELDENAME / NOTFALL_KENNWORT, Dienste beim Start).
"""
import json
import time

from werkzeug.security import check_password_hash, generate_password_hash

MIN_LEN = 8
_fails = {}   # Schlüssel -> Zeitstempel der Fehlversuche
_DUMMY = generate_password_hash("kein-benutzer")


def pruefe(user, pw):
    return check_password_hash(user["pass_hash"] if user else _DUMMY, pw or "") and bool(user)


def neu_pruefen(pw, name="", alt=None):
    if len(pw or "") < MIN_LEN:
        return f"Das neue Kennwort braucht mindestens {MIN_LEN} Zeichen."
    if pw == alt:
        return "Das neue Kennwort muss sich vom alten unterscheiden."
    if pw.lower() in ((name or "").lower(), "admin", "passwort", "password"):
        return "Dieses Kennwort ist zu einfach."
    return None


def zu_viele(key, limit=5, window=600):
    now = time.time()
    _fails[key] = [t for t in _fails.get(key, []) if now - t < window]
    return len(_fails[key]) >= limit


def fehlversuch(key):
    _fails.setdefault(key, []).append(time.time())


def frei(key):
    _fails.pop(key, None)


def notfallzugang(c, anmeldename, kennwort):
    """Notfallzugang (07.12.2026, für vergessene Zugangsdaten – Deploy-Automatik „Zugang setzen“): stehen NOTFALL_KENNWORT und ggf.
    NOTFALL_ANMELDENAME im Stack, setzt der Dienste-Container beim Start dieses Kennwort. Mit Namen: das Konto (Name oder E-Mail) bekommt
    das Kennwort, wird entsperrt und erhält die Rolle Geschäftsführung (Recht „Verwaltung“); gibt es den Namen nicht, wird das Konto angelegt.
    Ohne Namen: das einzige aktive Konto mit „Verwaltung“. Gibt die Meldung fürs Protokoll zurück (None = nichts zu tun)."""
    from . import rechte
    if not kennwort:
        return None
    if len(kennwort) < MIN_LEN:
        return f"Notfallzugang: NOTFALL_KENNWORT braucht mindestens {MIN_LEN} Zeichen – nichts geändert"
    name = (anmeldename or "").strip()
    if name:
        u = c.execute("SELECT * FROM users WHERE lower(name)=lower(?) OR (email<>'' AND lower(email)=lower(?)) ORDER BY id",
                      (name, name)).fetchone()
    else:
        L = c.execute("SELECT * FROM users WHERE is_admin=1 AND active=1 ORDER BY id").fetchall()
        if len(L) > 1:
            return "Notfallzugang: mehrere Administrator-Konten – NOTFALL_ANMELDENAME angeben"
        if not L:
            return "Notfallzugang: kein Konto gefunden – NOTFALL_ANMELDENAME angeben, dann wird es angelegt"
        u = L[0]
    h = generate_password_hash(kennwort)
    if u is None:
        c.execute("INSERT INTO users(name, pass_hash, is_admin, must_change, rolle) VALUES(?,?,1,0,'gf')", (name, h))
    else:
        minus = [k for k in rechte.liste(u["rechte_minus"]) if k != "verwaltung"]
        c.execute("UPDATE users SET pass_hash=?, must_change=0, active=1, rolle=CASE WHEN is_admin=1 THEN rolle ELSE 'gf' END, rechte_minus=? WHERE id=?",
                  (h, json.dumps(minus), u["id"]))
        c.execute("DELETE FROM password_resets WHERE user_id=?", (u["id"],))
    rechte.abgleichen(c)
    wer = name or u["name"]
    return f"Notfallzugang: Kennwort für {wer} gesetzt – NOTFALL_KENNWORT jetzt wieder aus dem Stack entfernen"
