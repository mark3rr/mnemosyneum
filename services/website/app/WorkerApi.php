<?php
/*
 * =============================================================================
 * WorkerApi -- interface for the Mnemosyneum server (ADR-0108)
 * =============================================================================
 * The server opens no ports: its isolated worker (scripts/dienst/
 * dienst_worker.py, own system user, hardened unit) fetches paid
 * orders here outbound and uploads results. Authentication:
 * bearer token (only its SHA-256 is stored in config/config.php).
 *
 *   GET  api/worker/status                     reachability, PHP version, counters
 *   GET  api/worker/auftraege                  orders ready for pickup (without email)
 *   POST api/worker/auftrag/<id>/uebernehmen   status -> in_arbeit
 *   GET  api/worker/auftrag/<id>/eingabe       raw file (transcription only)
 *   POST api/worker/auftrag/<id>/ergebnis      upload result (body = file,
 *                                              ?endung=txt|md) -> fertig, mail,
 *                                              delete raw file and email address
 *   POST api/worker/auftrag/<id>/fehler        -> fehler, mail to the customer
 *   POST api/worker/aufraeumen                 run cleanup immediately
 *   GET  api/worker/downloads?seit=<id>        anonymous download records (ADR-0131)
 * Responses never contain the customers' email address: the server doesn't need it
 * (data minimization, ADR-0108).
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class WorkerApi
{
    private const MAX_ERGEBNIS_BYTES = 20 * 1048576;

    public static function behandeln(array $teile): never
    {
        if (!Security::workerTokenPruefen()) {
            Http::json(['fehler' => 'nicht berechtigt'], 401);
        }
        $methode = Http::methode();
        $pfad = implode('/', $teile);

        if ($pfad === 'status' && $methode === 'GET') {
            Http::json(['ok' => true, 'php' => PHP_VERSION, 'testmodus' => (bool) Config::get('testmodus'),
                        'zahlung' => Payment::modus(), 'abholbereit' => count(Orders::abholbereit()),
                        'auftraege' => count(Orders::alle())]);
        }
        if ($pfad === 'downloads' && $methode === 'GET') {
            Http::json(['downloads' => Downloads::seit(max(0, (int) ($_GET['seit'] ?? 0)))]);
        }
        if ($pfad === 'auftraege' && $methode === 'GET') {
            Orders::bereinigen(true);
            Http::json(['auftraege' => array_map([self::class, 'oeffentlich'], Orders::abholbereit())]);
        }
        if ($pfad === 'aufraeumen' && $methode === 'POST') {
            Http::json(['geloescht' => Orders::bereinigen(true)]);
        }
        if (($teile[0] ?? '') === 'auftrag' && Orders::gueltigeId($teile[1] ?? '')) {
            $id = $teile[1];
            match (($teile[2] ?? '') . ':' . $methode) {
                'uebernehmen:POST' => self::uebernehmen($id),
                'eingabe:GET'      => self::eingabe($id),
                'ergebnis:POST'    => self::ergebnis($id),
                'fehler:POST'      => self::fehler($id),
                default            => Http::json(['fehler' => 'unbekannt'], 404),
            };
        }
        Http::json(['fehler' => 'unbekannt'], 404);
    }

    /** What the server sees of an order: only what processing needs. */
    private static function oeffentlich(array $a): array
    {
        $eingabe = Orders::dateiPfad($a, 'eingabe');
        return [
            'id'      => $a['id'],
            'art'     => $a['art'],
            'minuten' => $a['minuten'],
            'frage'   => $a['frage'],
            'sprache' => $a['sprache'],
            'endung'  => $eingabe ? pathinfo($eingabe, PATHINFO_EXTENSION) : '',
            'groesse' => $eingabe ? filesize($eingabe) : 0,
        ];
    }

    private static function uebernehmen(string $id): never
    {
        $neu = Orders::aendern($id, static function (array $a): ?array {
            $haengt = $a['status'] === 'in_arbeit';
            if ($a['status'] !== 'bezahlt' && !$haengt) {
                return null;
            }
            $a['status'] = 'in_arbeit';
            $a['uebernommen_am'] = time();
            return $a;
        });
        $ok = $neu !== null && $neu['status'] === 'in_arbeit';
        Http::json(['ok' => $ok], $ok ? 200 : 409);
    }

    private static function eingabe(string $id): never
    {
        $a = Orders::laden($id);
        $pfad = $a ? Orders::dateiPfad($a, 'eingabe') : null;
        if ($a === null || $a['status'] !== 'in_arbeit' || $pfad === null) {
            Http::json(['fehler' => 'keine Eingabe'], 404);
        }
        header('Content-Type: application/octet-stream');
        header('Content-Length: ' . filesize($pfad));
        readfile($pfad);
        exit;
    }

    private static function ergebnis(string $id): never
    {
        $endung = (string) ($_GET['endung'] ?? '');
        if (!in_array($endung, ['txt', 'md'], true)) {
            Http::json(['fehler' => 'endung txt oder md'], 400);
        }
        $inhalt = (string) file_get_contents('php://input', false, null, 0, self::MAX_ERGEBNIS_BYTES + 1);
        if ($inhalt === '' || strlen($inhalt) > self::MAX_ERGEBNIS_BYTES || !mb_check_encoding($inhalt, 'UTF-8')) {
            Http::json(['fehler' => 'leer, zu groß oder kein UTF-8'], 400);
        }
        $email = '';
        $token = '';
        $neu = Orders::aendern($id, static function (array $a) use ($inhalt, $endung, &$email, &$token): ?array {
            if ($a['status'] !== 'in_arbeit') {
                return null;
            }
            $datei = DATA_DIR . '/auftraege/' . $a['id'] . '/ergebnis.' . $endung;
            file_put_contents($datei, $inhalt, LOCK_EX);
            chmod($datei, 0600);
            Orders::eingabeLoeschen($a);          // raw file gone right after successful delivery
            $email = (string) $a['email'];
            $token = (string) $a['token'];
            $a['eingabe'] = '';
            $a['ergebnis'] = 'ergebnis.' . $endung;
            $a['status'] = 'fertig';
            $a['fertig_am'] = time();
            $a['email'] = '';                     // the address is no longer needed after the completion mail
            return $a;
        });
        if ($neu === null || $neu['status'] !== 'fertig' || $email === '') {
            Http::json(['ok' => false], 409);
        }
        $mail = Mailer::senden($email, 'Ihr Ergebnis ist fertig',
            "Guten Tag,\n\nIhr Auftrag „" . Orders::ARTEN[$neu['art']] . "“ ist fertig. Ergebnis ansehen und herunterladen:\n\n"
            . Mailer::statusLink($neu['id'], $token) . "\n\nDer Link funktioniert bis " . datum((int) $neu['loeschen_ab'], false)
            . "; danach wird alles gelöscht. Sie können den Auftrag auf der Seite auch sofort selbst löschen.\n");
        Http::json(['ok' => true, 'mail' => $mail]);
    }

    private static function fehler(string $id): never
    {
        $email = '';
        $token = '';
        $neu = Orders::aendern($id, static function (array $a) use (&$email, &$token): ?array {
            if (!in_array($a['status'], ['in_arbeit', 'bezahlt'], true)) {
                return null;
            }
            $email = (string) $a['email'];
            $token = (string) $a['token'];
            Orders::eingabeLoeschen($a);
            $a['eingabe'] = '';
            $a['status'] = 'fehler';
            $a['email'] = '';
            return $a;
        });
        if ($neu !== null && $email !== '') {
            Mailer::senden($email, 'Ihr Auftrag konnte nicht bearbeitet werden',
                "Guten Tag,\n\nleider ist bei der Bearbeitung ein Fehler aufgetreten. Im Testbetrieb wird nichts berechnet.\n\n"
                . Mailer::statusLink($neu['id'], $token) . "\n");
        }
        Http::json(['ok' => $neu !== null]);
    }
}
