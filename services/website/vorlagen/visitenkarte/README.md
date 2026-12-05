# Seitenvorlagen: Web-Visitenkarte (ADR-0109)

Vorlagen, mit denen dasselbe Flat-File-CMS eine **Visitenkarten-Website**
trägt (Startseite mit Kontakt-Knöpfen, vCard und Zwei-Klick-Karte, dazu
Impressum und Datenschutz). Sie werden **nicht** automatisch bereitgestellt.

So wird daraus eine eigene Website:

1. Eigene Instanz einrichten (eigener Webspace-Ordner, eigene Konfiguration).
2. Diese drei Dateien nach `content/pages/` kopieren (`start.md` ersetzt die
   Startseite des Testdienstes; die Dienst-Seiten können entfallen).
3. In der Konfiguration den Block `visitenkarte` ausfüllen (siehe
   `config/config.example.php`) und `testmodus` auf `false` setzen.
4. Impressum und Datenschutz mit den echten Angaben füllen und **vor der
   Veröffentlichung rechtlich prüfen lassen** -- die Texte hier sind nur
   Gliederungen, keine fertigen Rechtstexte.

Bausteine: `[[visitenkarte]]` (Kontaktkarte), `[[karte]]` (Google Maps erst
nach Klick), Route `kontakt.vcf` (vCard aus der Konfiguration).
