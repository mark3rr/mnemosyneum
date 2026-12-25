<?php
/*
 * =============================================================================
 * TerminalRelay -- away-access relay for the Mnemo-Terminal (ADR-0209)
 * =============================================================================
 * Lets the Mnemo-Terminal (M5 Cardputer) reach the home server while away,
 * WITHOUT a router port forwarding and WITHOUT DynDNS: the webspace is the
 * meeting point, the home server only ever connects OUTBOUND (same principle
 * as WorkerApi, ADR-0108). The relay is a tiny two-slot mailbox per request:
 * the terminal drops a question, the home server picks it up and drops the
 * answer, the terminal picks that up.
 *
 * Zero-knowledge: question and answer are stored and forwarded as OPAQUE
 * ciphertext (base64). The terminal and the home server share an encryption
 * key; the webspace never sees the plaintext and cannot (data-isolation rule).
 *
 * Two identities, two tokens (bearer, only SHA-256 stored in config/config.php):
 *   - terminal_token_hash : the Cardputer (submits questions, polls answers)
 *   - worker_token_hash   : the home server (picks up questions, posts answers)
 *                           -- the same token WorkerApi already uses.
 *
 * Every terminal operation is a job (ADR-0209): the device posts to the op's
 * name, the home server picks it up and drops the (encrypted) result.
 *   POST api/terminal/<art>            {c}        terminal -> store job, returns {id}
 *                                                 art: frage | einkaufen | status
 *                                                 (payload plaintext per art: a
 *                                                  question; "{}" or {"titel"};
 *                                                  "{}" -> stats JSON)
 *   GET  api/terminal/antwort/<id>                terminal -> {status} (+ {c} when fertig)
 *   GET  api/terminal/offen                       home     -> [{id, art, c}] of status offen
 *   POST api/terminal/antwort/<id>     {c}        home     -> store answer, status fertig
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class TerminalRelay
{
    private const DIR          = DATA_DIR . '/terminal';
    private const TTL_S        = 300;        // a mailbox lives at most 5 minutes
    private const MAX_OFFEN    = 40;         // cap pending jobs (abuse guard)
    private const MAX_CT_BYTES = 16384;      // ciphertext (base64) per text message
    private const MAX_CT_AUDIO = 3145728;    // 3 MiB for 'sprache' (WAV up/down), ADR-0209
    // Allowed operations (ADR-0209): the op is the URL name, the PAYLOAD stays
    // encrypted. The home poller dispatches by "art" to the matching local
    // terminal route. The webspace never learns the content, only which op.
    // 'sprache' carries audio (one streamed upload, inline WAV answer).
    private const ARTEN        = ['frage', 'einkaufen', 'status', 'sprache'];

    /** Ciphertext size cap per operation: audio needs much more than text. */
    private static function maxCt(string $art): int
    {
        return $art === 'sprache' ? self::MAX_CT_AUDIO : self::MAX_CT_BYTES;
    }

    public static function behandeln(array $teile): never
    {
        self::bereinigen();                   // opportunistic cleanup on every call
        $methode = Http::methode();
        $pfad = implode('/', $teile);

        // --- Terminal side (device token) ------------------------------------
        if (count($teile) === 1 && in_array($teile[0], self::ARTEN, true) && $methode === 'POST') {
            self::geraetGuard();
            self::jobAnnehmen($teile[0]);
        }
        if (($teile[0] ?? '') === 'antwort' && self::gueltigeId($teile[1] ?? '') && $methode === 'GET') {
            self::geraetGuard();
            self::antwortHolen($teile[1]);
        }

        // --- Home server side (worker token) ---------------------------------
        if ($pfad === 'offen' && $methode === 'GET') {
            self::workerGuard();
            self::offeneFragen();
        }
        if (($teile[0] ?? '') === 'antwort' && self::gueltigeId($teile[1] ?? '') && $methode === 'POST') {
            self::workerGuard();
            self::antwortAblegen($teile[1]);
        }

        Http::json(['fehler' => 'unbekannt'], 404);
    }

    // --- Authentication -------------------------------------------------------

    private static function workerGuard(): void
    {
        if (!Security::workerTokenPruefen()) {
            Http::json(['fehler' => 'nicht berechtigt'], 401);
        }
    }

    /** Device bearer token (Authorization: Bearer or X-Mnemo-Terminal), like the worker. */
    private static function geraetGuard(): void
    {
        $soll = (string) Config::get('terminal_token_hash', '');
        $kopf = (string) ($_SERVER['HTTP_AUTHORIZATION'] ?? $_SERVER['REDIRECT_HTTP_AUTHORIZATION'] ?? '');
        $token = preg_match('/^Bearer\s+(\S+)$/', $kopf, $m) ? $m[1] : (string) ($_SERVER['HTTP_X_MNEMO_TERMINAL'] ?? '');
        if ($soll === '' || preg_match('/^[A-Za-z0-9_-]{32,}$/', $token) !== 1 || !hash_equals($soll, hash('sha256', $token))) {
            Http::json(['fehler' => 'nicht berechtigt'], 401);
        }
    }

    // --- Terminal side --------------------------------------------------------

    private static function jobAnnehmen(string $art): never
    {
        if (self::zahlOffen() >= self::MAX_OFFEN) {
            Http::json(['fehler' => 'zu viele offene Anfragen'], 429);
        }
        $c = self::ciphertext(self::maxCt($art));
        $id = bin2hex(random_bytes(8));
        self::schreiben($id, ['id' => $id, 'art' => $art, 'status' => 'offen',
                              'frage' => $c, 'antwort' => '', 'ts' => time()]);
        Http::json(['id' => $id], 201);
    }

    private static function antwortHolen(string $id): never
    {
        $m = self::lesen($id);
        if ($m === null) {
            Http::json(['fehler' => 'unbekannt oder abgelaufen'], 404);
        }
        if ($m['status'] !== 'fertig') {
            Http::json(['status' => 'offen']);
        }
        Http::json(['status' => 'fertig', 'c' => $m['antwort']]);
    }

    // --- Home server side -----------------------------------------------------

    private static function offeneFragen(): never
    {
        $offen = [];
        foreach (glob(self::DIR . '/*.json') ?: [] as $datei) {
            $m = json_decode((string) file_get_contents($datei), true);
            if (is_array($m) && ($m['status'] ?? '') === 'offen') {
                $offen[] = ['id' => $m['id'], 'art' => $m['art'] ?? 'frage', 'c' => $m['frage']];
            }
        }
        Http::json(['offen' => $offen]);
    }

    private static function antwortAblegen(string $id): never
    {
        $m = self::lesen($id);
        if ($m === null) {
            Http::json(['fehler' => 'unbekannt oder abgelaufen'], 404);
        }
        $c = self::ciphertext(self::maxCt($m['art'] ?? 'frage'));   // audio answers may be large
        $m['antwort'] = $c;
        $m['status'] = 'fertig';
        self::schreiben($id, $m);
        Http::json(['ok' => true]);
    }

    // --- Storage helpers ------------------------------------------------------

    /** The body's ciphertext field, validated as compact base64 within the size cap. */
    private static function ciphertext(int $max = self::MAX_CT_BYTES): string
    {
        $c = (string) (Http::jsonRumpf($max + 256)['c'] ?? '');
        if ($c === '' || strlen($c) > $max || preg_match('#^[A-Za-z0-9+/=]+$#', $c) !== 1) {
            Http::json(['fehler' => 'kein gültiges Chiffrat'], 400);
        }
        return $c;
    }

    private static function gueltigeId(string $id): bool
    {
        return preg_match('/^[a-f0-9]{16}$/', $id) === 1;
    }

    private static function pfad(string $id): string
    {
        return self::DIR . '/' . $id . '.json';   // id is validated hex, no traversal
    }

    private static function lesen(string $id): ?array
    {
        $datei = self::pfad($id);
        if (!is_file($datei)) {
            return null;
        }
        $m = json_decode((string) file_get_contents($datei), true);
        return is_array($m) ? $m : null;
    }

    private static function schreiben(string $id, array $m): void
    {
        if (!is_dir(self::DIR)) {
            mkdir(self::DIR, 0700, true);
        }
        $tmp = self::pfad($id) . '.tmp';
        file_put_contents($tmp, json_encode($m, JSON_UNESCAPED_SLASHES), LOCK_EX);
        chmod($tmp, 0600);
        rename($tmp, self::pfad($id));
    }

    private static function zahlOffen(): int
    {
        return count(glob(self::DIR . '/*.json') ?: []);
    }

    /** Delete mailboxes older than the TTL -- bounds storage, no cron needed. */
    private static function bereinigen(): void
    {
        $grenze = time() - self::TTL_S;
        foreach (glob(self::DIR . '/*.json') ?: [] as $datei) {
            $m = json_decode((string) file_get_contents($datei), true);
            if (!is_array($m) || (int) ($m['ts'] ?? 0) < $grenze) {
                @unlink($datei);
            }
        }
    }
}
