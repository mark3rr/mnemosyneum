<?php
/*
 * =============================================================================
 * ServiceController -- public flows of the test service (ADR-0108)
 * =============================================================================
 * Routes (relative to the website folder):
 *   POST auftrag/neu                        create an order (form building block)
 *   GET  auftrag/<id>?t=<token>             status page (payment, download)
 *   POST auftrag/<id>/testzahlung           simulated payment
 *   POST auftrag/<id>/paypal/erstellen      PayPal sandbox: create order (JSON)
 *   POST auftrag/<id>/paypal/abschliessen   PayPal sandbox: verify capture (JSON)
 *   GET  auftrag/<id>/download?t=           download the result
 *   GET  auftrag/<id>/ansehen?t=            read the result in the browser
 *   POST auftrag/<id>/loeschen              customer deletes everything immediately
 *   POST zahlung/webhook                    PayPal webhook (sandbox)
 * Every access to an order needs its access token (from the mail).
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class ServiceController
{
    // --- Dispatch ------------------------------------------------------------

    public static function behandeln(array $teile): never
    {
        Orders::bereinigen();
        $methode = Http::methode();
        if ($teile === ['auftrag', 'neu'] && $methode === 'POST') {
            self::anlegen();
        }
        if ($teile === ['zahlung', 'webhook'] && $methode === 'POST') {
            $ok = Payment::webhook((string) file_get_contents('php://input', false, null, 0, 262144));
            Http::json(['ok' => $ok], $ok ? 200 : 400);
        }
        if (($teile[0] ?? '') !== 'auftrag' || !Orders::gueltigeId($teile[1] ?? '')) {
            View::fehler(404, 'Diese Seite gibt es nicht.');
        }
        $auftrag = Orders::laden($teile[1]);
        $token = (string) ($_GET['t'] ?? $_POST['t'] ?? Http::jsonRumpf()['t'] ?? '');
        if ($auftrag === null || !Orders::tokenPruefen($auftrag, $token)) {
            View::fehler(404, 'Auftrag nicht gefunden – vielleicht schon gelöscht (spätestens nach '
                . (int) Config::get('aufbewahrung_tage', 7) . ' Tagen) oder der Link ist unvollständig.');
        }
        $aktion = implode('/', array_slice($teile, 2));
        match (true) {
            $aktion === '' && $methode === 'GET'                    => self::status($auftrag, $token),
            $aktion === 'testzahlung' && $methode === 'POST'        => self::testzahlung($auftrag, $token),
            $aktion === 'paypal/erstellen' && $methode === 'POST'   => self::paypalErstellen($auftrag),
            $aktion === 'paypal/abschliessen' && $methode === 'POST' => self::paypalAbschliessen($auftrag),
            $aktion === 'download' && $methode === 'GET'            => self::download($auftrag, false),
            $aktion === 'ansehen' && $methode === 'GET'             => self::download($auftrag, true),
            $aktion === 'loeschen' && $methode === 'POST'           => self::loeschen($auftrag),
            default                                                 => View::fehler(404, 'Diese Seite gibt es nicht.'),
        };
    }

    // --- Create an order -----------------------------------------------------

    private static function anlegen(): never
    {
        $art = (string) ($_POST['art'] ?? '');
        $zurueck = static fn (string $meldung) => View::fehler(400, $meldung);

        if (!Security::formularTokenPruefen($_POST['ft'] ?? null, 'auftrag')) {
            $zurueck('Das Formular ist abgelaufen. Bitte die Seite neu laden und erneut absenden.');
        }
        if (($_POST['website'] ?? '') !== '') {             // honeypot field: only bots fill it in
            $zurueck('Die Anfrage wurde nicht angenommen.');
        }
        if (!isset(Orders::ARTEN[$art])) {
            $zurueck('Unbekanntes Angebot.');
        }
        $email = trim((string) ($_POST['email'] ?? ''));
        if (strlen($email) > 200 || !filter_var($email, FILTER_VALIDATE_EMAIL)) {
            $zurueck('Bitte eine gültige E-Mail-Adresse angeben – dorthin kommt der Link zum Ergebnis.');
        }
        if (empty($_POST['test_ok']) || empty($_POST['datenschutz_ok'])) {
            $zurueck('Bitte beide Hinweise (Testbetrieb, Datenschutz) bestätigen.');
        }

        if ($art === 'transkription') {
            [$endung, $minuten] = self::uploadPruefen($zurueck);
            [$auftrag, $token] = Orders::anlegen($art, $email, Orders::preisTranskription($minuten), [
                'minuten' => $minuten, 'eingabe' => 'eingabe.' . $endung,
                'sprache' => self::sprache(),
            ]);
            $ziel = DATA_DIR . '/auftraege/' . $auftrag['id'] . '/eingabe.' . $endung;
            if (!move_uploaded_file($_FILES['datei']['tmp_name'], $ziel)) {
                Orders::loeschen($auftrag['id']);
                $zurueck('Die Datei konnte nicht gespeichert werden. Bitte erneut versuchen.');
            }
            chmod($ziel, 0600);
        } else {
            // Strip control characters, limit length -- the question goes to a search engine
            $frage = trim((string) preg_replace('/[\x00-\x1f\x7f]+/u', ' ', (string) ($_POST['frage'] ?? '')));
            if (mb_strlen($frage) < 5 || mb_strlen($frage) > 300) {
                $zurueck('Bitte ein Stichwort oder eine Frage mit 5 bis 300 Zeichen angeben.');
            }
            [$auftrag, $token] = Orders::anlegen($art, $email, Orders::preisWissenssammlung(), [
                'frage' => $frage, 'sprache' => self::sprache(),
            ]);
        }

        Mailer::senden($email, 'Ihr Auftrag ' . substr($auftrag['id'], 0, 6),
            "Guten Tag,\n\nIhr Auftrag „" . Orders::ARTEN[$art] . "“ ist angelegt.\n"
            . "Status, Zahlung und später das Ergebnis finden Sie hier:\n\n"
            . Mailer::statusLink($auftrag['id'], $token) . "\n");
        Http::umleiten(url('auftrag/' . $auftrag['id'] . '?t=' . $token));
    }

    /** Check the upload: error code, size, extension, MIME type, duration. Returns [ext, minutes]. */
    private static function uploadPruefen(callable $zurueck): array
    {
        $datei = $_FILES['datei'] ?? null;
        $maxBytes = (int) Config::get('max_upload_mb', 60) * 1048576;
        if (!is_array($datei) || ($datei['error'] ?? UPLOAD_ERR_NO_FILE) !== UPLOAD_ERR_OK || !is_uploaded_file($datei['tmp_name'])) {
            $zurueck(($datei['error'] ?? 0) === UPLOAD_ERR_INI_SIZE || ($datei['error'] ?? 0) === UPLOAD_ERR_FORM_SIZE
                ? 'Die Datei ist zu groß (höchstens ' . Config::get('max_upload_mb') . ' MB).'
                : 'Bitte eine Audio- oder Videodatei auswählen.');
        }
        if ((int) $datei['size'] > $maxBytes || (int) $datei['size'] < 1024) {
            $zurueck('Die Datei ist zu groß oder leer (höchstens ' . Config::get('max_upload_mb') . ' MB).');
        }
        $endung = strtolower(pathinfo((string) $datei['name'], PATHINFO_EXTENSION));
        if (!in_array($endung, Orders::ENDUNGEN, true)) {
            $zurueck('Dieser Dateityp wird nicht angenommen. Erlaubt: ' . implode(', ', Orders::ENDUNGEN) . '.');
        }
        // Check the content, not just the extension: finfo reads the first bytes
        $mime = (string) (new finfo(FILEINFO_MIME_TYPE))->file($datei['tmp_name']);
        if (!preg_match('#^(audio/|video/|application/ogg$)#', $mime)) {
            $zurueck('Die Datei sieht nicht nach Audio oder Video aus.');
        }
        // The browser determines the duration (form script) -- the server recalculates
        // while transcribing and cuts off beyond what was paid.
        $minuten = round((float) str_replace(',', '.', (string) ($_POST['minuten'] ?? '0')), 2);
        $max = (int) Config::get('max_minuten', 90);
        if ($minuten <= 0 || $minuten > $max) {
            $zurueck("Bitte die Länge der Aufnahme in Minuten angeben (höchstens $max).");
        }
        return [$endung, $minuten];
    }

    private static function sprache(): string
    {
        $s = (string) ($_POST['sprache'] ?? '');
        return in_array($s, ['de', 'en', 'auto'], true) ? $s : 'auto';
    }

    // --- Status and payment --------------------------------------------------

    private static function status(array $auftrag, string $token): never
    {
        $modus = Payment::modus();
        $html = View::render('auftrag-status', [
            'a'          => $auftrag,
            't'          => $token,
            'modus'      => $modus,
            'formToken'  => Security::formularToken('zahlung:' . $auftrag['id']),
            'hatErgebnis' => Orders::dateiPfad($auftrag, 'ergebnis') !== null,
        ]);
        $zahlungOffen = $auftrag['status'] === 'zahlung_offen';
        View::seite('Ihr Auftrag', $html, [
            'beschreibung' => Orders::ARTEN[$auftrag['art']] ?? '',
            'skripte'      => $zahlungOffen && $modus === 'sandbox' ? ['zahlung.js'] : ['status.js'],
            'paypal'       => $zahlungOffen && $modus === 'sandbox',
        ]);
    }

    private static function testzahlung(array $auftrag, string $token): never
    {
        if (Payment::modus() !== 'simulation' || !Security::formularTokenPruefen($_POST['ft'] ?? null, 'zahlung:' . $auftrag['id'])) {
            View::fehler(400, 'Die Testzahlung ist nicht möglich (Formular abgelaufen oder PayPal-Sandbox aktiv).');
        }
        Orders::alsBezahlt($auftrag['id'], 'simulation', 'TEST-' . strtoupper(bin2hex(random_bytes(4))));
        Http::umleiten(url('auftrag/' . $auftrag['id'] . '?t=' . $token));
    }

    private static function paypalErstellen(array $auftrag): never
    {
        if (Payment::modus() !== 'sandbox' || $auftrag['status'] !== 'zahlung_offen') {
            Http::json(['fehler' => 'Zahlung nicht möglich'], 400);
        }
        try {
            Http::json(['id' => Payment::orderAnlegen($auftrag)]);
        } catch (RuntimeException $ex) {
            protokoll($ex->getMessage());
            Http::json(['fehler' => 'PayPal ist gerade nicht erreichbar'], 502);
        }
    }

    private static function paypalAbschliessen(array $auftrag): never
    {
        try {
            $frisch = Orders::laden($auftrag['id']) ?? $auftrag;       // now contains the PayPal order ID
            Http::json(['ok' => Payment::modus() === 'sandbox' && Payment::orderAbschliessen($frisch)]);
        } catch (RuntimeException $ex) {
            protokoll($ex->getMessage());
            Http::json(['ok' => false], 502);
        }
    }

    // --- Result and deletion -------------------------------------------------

    private static function download(array $auftrag, bool $ansehen): never
    {
        $pfad = Orders::dateiPfad($auftrag, 'ergebnis');
        if ($auftrag['status'] !== 'fertig' || $pfad === null) {
            View::fehler(404, 'Das Ergebnis liegt (noch) nicht vor.');
        }
        $istMd = str_ends_with($pfad, '.md');
        if ($ansehen) {
            $text = (string) file_get_contents($pfad);
            $html = $istMd ? (new Markdown())->render($text) : '<pre class="transkript">' . e($text) . '</pre>';
            View::seite(Orders::ARTEN[$auftrag['art']] . ' – Ergebnis', '<article class="ergebnis">' . $html . '</article>');
        }
        $name = ($auftrag['art'] === 'transkription' ? 'transkript-' : 'wissenssammlung-') . substr($auftrag['id'], 0, 6)
            . ($istMd ? '.md' : '.txt');
        header('Content-Type: ' . ($istMd ? 'text/markdown' : 'text/plain') . '; charset=utf-8');
        header('Content-Disposition: attachment; filename="' . $name . '"');
        header('Content-Length: ' . filesize($pfad));
        header('Cache-Control: no-store');
        header('X-Content-Type-Options: nosniff');
        readfile($pfad);
        exit;
    }

    private static function loeschen(array $auftrag): never
    {
        if (!Security::formularTokenPruefen($_POST['ft'] ?? null, 'zahlung:' . $auftrag['id'])) {
            View::fehler(400, 'Das Formular ist abgelaufen. Bitte die Statusseite neu laden.');
        }
        if ($auftrag['status'] === 'in_arbeit') {
            View::fehler(409, 'Der Auftrag wird gerade bearbeitet – bitte in ein paar Minuten erneut löschen.');
        }
        Orders::loeschen($auftrag['id']);
        View::seite('Gelöscht', '<div class="karte"><p>Ihr Auftrag und alle zugehörigen Dateien wurden gelöscht.</p>'
            . '<p><a class="btn" href="' . e(url()) . '">Zur Startseite</a></p></div>');
    }
}
