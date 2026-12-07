"""Notfallzugang (bpcore/anmeldung.notfallzugang, 07.12.2026): NOTFALL_KENNWORT / NOTFALL_ANMELDENAME im Stack setzen beim Start der
Dienste das Kennwort – mit Namen für dieses Konto (anlegen, entsperren, Recht „Verwaltung“), ohne Namen für das einzige Verwaltungskonto."""
import json
import sqlite3

from werkzeug.security import check_password_hash

from bpcore import anmeldung
from lib import gleich, pruefe

KW = "Notfall-2026!"


def _db():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript("""CREATE TABLE rollen(key TEXT PRIMARY KEY, rechte TEXT);
        INSERT INTO rollen VALUES ('gf', '["projekte.alle", "verwaltung"]'), ('mitarbeiter', '[]');
        CREATE TABLE users(id INTEGER PRIMARY KEY, name TEXT UNIQUE, email TEXT DEFAULT '', pass_hash TEXT, is_admin INTEGER DEFAULT 0,
            must_change INTEGER DEFAULT 0, active INTEGER DEFAULT 1, rolle TEXT, rechte TEXT, rechte_plus TEXT, rechte_minus TEXT, apps TEXT);
        CREATE TABLE password_resets(user_id INTEGER, token TEXT);
        INSERT INTO users(name, email, pass_hash, is_admin, rolle, rechte) VALUES ('Anna', 'anna@buero.de', 'x', 1, 'gf', '["verwaltung"]');
        INSERT INTO users(name, email, pass_hash, is_admin, rolle, active, rechte_minus) VALUES ('Ben', 'ben@buero.de', 'x', 0, 'mitarbeiter', 0, '["verwaltung"]');
        INSERT INTO password_resets VALUES (2, 'alt');""")
    return c


def _u(c, name):
    return c.execute("SELECT * FROM users WHERE name=?", (name,)).fetchone()


def test_ohne_kennwort_nichts():
    c = _db()
    gleich(anmeldung.notfallzugang(c, "Anna", ""), None, "ohne NOTFALL_KENNWORT bleibt alles")
    gleich(_u(c, "Anna")["pass_hash"], "x", "Kennwort unverändert")
    pruefe("mindestens" in anmeldung.notfallzugang(c, "Anna", "kurz"), "zu kurzes Kennwort wird abgelehnt")


def test_ohne_namen_das_einzige_verwaltungskonto():
    c = _db()
    m = anmeldung.notfallzugang(c, "", KW)
    pruefe("Kennwort für Anna gesetzt" in m, "Meldung nennt das Konto: " + m)
    pruefe(check_password_hash(_u(c, "Anna")["pass_hash"], KW), "Anna meldet sich mit dem Notfallkennwort an")
    c.execute("UPDATE users SET is_admin=1, active=1 WHERE name='Ben'")
    pruefe("mehrere" in anmeldung.notfallzugang(c, "", KW), "zwei Verwaltungskonten: Name nötig")
    c.execute("UPDATE users SET is_admin=0")
    pruefe("kein Konto" in anmeldung.notfallzugang(c, "", KW), "kein Verwaltungskonto: Name nötig")


def test_mit_namen_entsperren_und_verwaltung():
    c = _db()
    m = anmeldung.notfallzugang(c, "BEN@buero.de", KW)
    pruefe("gesetzt" in m, m)
    b = _u(c, "Ben")
    pruefe(check_password_hash(b["pass_hash"], KW), "Kennwort gesetzt (Anmeldung auch über die E-Mail)")
    gleich((b["active"], b["is_admin"], b["rolle"], b["must_change"]), (1, 1, "gf", 0), "entsperrt, Geschäftsführung, kein Wechselzwang")
    gleich(json.loads(b["rechte_minus"]), [], "Ausnahme „ohne Verwaltung“ entfernt")
    gleich(c.execute("SELECT count(*) FROM password_resets WHERE user_id=?", (b["id"],)).fetchone()[0], 0, "offene Rücksetz-Links verfallen")


def test_mit_neuem_namen_anlegen():
    c = _db()
    anmeldung.notfallzugang(c, "notfall", KW)
    u = _u(c, "notfall")
    pruefe(u is not None and check_password_hash(u["pass_hash"], KW), "Konto angelegt")
    gleich((u["is_admin"], u["rolle"], u["active"]), (1, "gf", 1), "mit Recht „Verwaltung“")
