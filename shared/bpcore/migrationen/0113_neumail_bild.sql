-- Neuigkeiten-Mail (30.11.2026, Verwaltung → Büro): Bilder der Meldungen. Der Inhalt liegt im Dateispeicher (datei_ref, bpcore/dateien.py);
-- data nur, solange der Speicher noch nicht eingeschaltet ist. Eine Zeile gehört dem Entwurf einer Person (wer) und geht mit ihm weg.
CREATE TABLE IF NOT EXISTS neumail_bild (
    id SERIAL PRIMARY KEY,
    wer INTEGER NOT NULL,
    mime TEXT NOT NULL DEFAULT '',
    groesse INTEGER NOT NULL DEFAULT 0,
    data BYTEA,
    datei_ref TEXT,
    erstellt TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS neumail_bild_wer ON neumail_bild(wer);
