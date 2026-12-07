<?php
/*
 * =============================================================================
 * Security -- form tokens, admin session, password check, login lockout
 * =============================================================================
 * Purpose: bundles everything security-relevant in one place:
 *   - Public forms (create order, test payment): signed tokens
 *     without cookie (HMAC of timestamp + purpose). Visitors need no
 *     session and no cookie -- data minimization, no cookie banner needed.
 *   - Admin: hardened PHP session (own storage folder in data/, strict
 *     mode, HttpOnly, SameSite=Strict, Secure under HTTPS, new ID after
 *     login, idle logout) plus session CSRF token.
 *   - Password: PBKDF2-SHA256 (format "pbkdf2_sha256$iter$salt$hash", generated
 *     by scripts/dienst/website.py without PHP) or password_hash() format.
 *   - Login lockout: 5 failed attempts per origin within 15 minutes.
 * ADR:     ADR-0109
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class Security
{
    private const FORMULAR_GUELTIG_S = 7200;     // public forms: 2 hours
    private const ADMIN_LEERLAUF_S   = 1800;     // admin: logout after 30 minutes of inactivity
    private const LOGIN_MAX_FEHLER   = 5;
    private const LOGIN_FENSTER_S    = 900;

    // --- Public form tokens (without session) --------------------------------

    /** Token for a purpose, e.g. "auftrag" or "zahlung:<id>". */
    public static function formularToken(string $zweck): string
    {
        $zeit = (string) time();
        return $zeit . '.' . hash_hmac('sha256', $zeit . '|' . $zweck, self::geheimnis());
    }

    public static function formularTokenPruefen(?string $token, string $zweck): bool
    {
        if (!is_string($token) || !preg_match('/^(\d{10})\.([a-f0-9]{64})$/', $token, $m)) {
            return false;
        }
        if (time() - (int) $m[1] > self::FORMULAR_GUELTIG_S) {
            return false;
        }
        return hash_equals(hash_hmac('sha256', $m[1] . '|' . $zweck, self::geheimnis()), $m[2]);
    }

    private static function geheimnis(): string
    {
        $g = (string) Config::get('geheimnis', '');
        if ($g === '') {
            throw new RuntimeException('Website nicht eingerichtet: "geheimnis" fehlt in config/config.php');
        }
        return $g;
    }

    // --- Admin session -------------------------------------------------------

    public static function sitzungStarten(): void
    {
        if (session_status() === PHP_SESSION_ACTIVE) {
            return;
        }
        $ordner = DATA_DIR . '/sitzungen';
        if (!is_dir($ordner)) {
            mkdir($ordner, 0700, true);
        }
        // Own storage location instead of the webspace's shared /tmp.
        session_save_path($ordner);
        ini_set('session.use_strict_mode', '1');
        ini_set('session.use_only_cookies', '1');
        ini_set('session.sid_length', '48');
        ini_set('session.sid_bits_per_character', '6');
        session_name('mnemo_admin');
        session_set_cookie_params([
            'lifetime' => 0,
            'path'     => Http::basePath() . '/' . adminPfad(),   // cookie only for the admin area (ADR-0171)
            'secure'   => Http::istHttps(),
            'httponly' => true,
            'samesite' => 'Strict',
        ]);
        session_start();

        // Idle logout
        $zuletzt = (int) ($_SESSION['zuletzt'] ?? 0);
        if ($zuletzt > 0 && time() - $zuletzt > self::ADMIN_LEERLAUF_S) {
            self::abmelden();
            session_start();
        }
        $_SESSION['zuletzt'] = time();
    }

    public static function istAngemeldet(): bool
    {
        return ($_SESSION['admin'] ?? false) === true;
    }

    public static function anmelden(): void
    {
        session_regenerate_id(true);          // protection against session fixation
        $_SESSION['admin'] = true;
        $_SESSION['csrf'] = bin2hex(random_bytes(32));
    }

    public static function abmelden(): void
    {
        $_SESSION = [];
        if (session_status() === PHP_SESSION_ACTIVE) {
            session_destroy();
        }
    }

    public static function csrfToken(): string
    {
        if (empty($_SESSION['csrf'])) {
            $_SESSION['csrf'] = bin2hex(random_bytes(32));
        }
        return (string) $_SESSION['csrf'];
    }

    public static function csrfPruefen(?string $token): bool
    {
        return is_string($token) && !empty($_SESSION['csrf']) && hash_equals((string) $_SESSION['csrf'], $token);
    }

    // --- Password ------------------------------------------------------------

    public static function passwortPruefen(string $passwort, string $gespeichert): bool
    {
        if ($gespeichert === '' || $passwort === '') {
            return false;
        }
        if (preg_match('/^pbkdf2_sha256\$(\d+)\$([A-Za-z0-9+\/=]+)\$([A-Za-z0-9+\/=]+)$/', $gespeichert, $m)) {
            $iterationen = (int) $m[1];
            if ($iterationen < 100000) {
                return false;                          // never accept weakly stored hashes
            }
            $soll = base64_decode($m[3], true);
            $ist = hash_pbkdf2('sha256', $passwort, (string) base64_decode($m[2], true), $iterationen, 0, true);
            return $soll !== false && hash_equals($soll, $ist);
        }
        return str_starts_with($gespeichert, '$') && password_verify($passwort, $gespeichert);
    }

    // --- Login lockout -------------------------------------------------------

    private static function sperrDatei(): string
    {
        return DATA_DIR . '/login-versuche.json';
    }

    private static function versuche(): array
    {
        $daten = json_decode((string) @file_get_contents(self::sperrDatei()), true);
        $daten = is_array($daten) ? $daten : [];
        $grenze = time() - self::LOGIN_FENSTER_S;
        foreach ($daten as $k => $liste) {
            $daten[$k] = array_values(array_filter((array) $liste, static fn ($t) => (int) $t > $grenze));
            if (!$daten[$k]) {
                unset($daten[$k]);
            }
        }
        return $daten;
    }

    public static function loginGesperrt(): bool
    {
        return count(self::versuche()[Http::herkunftsKennung()] ?? []) >= self::LOGIN_MAX_FEHLER;
    }

    public static function loginFehlschlag(): void
    {
        $daten = self::versuche();
        $daten[Http::herkunftsKennung()][] = time();
        file_put_contents(self::sperrDatei(), json_encode($daten), LOCK_EX);
    }

    // --- Worker API ----------------------------------------------------------

    /** Verify the server's bearer token (only its SHA-256 is stored). */
    public static function workerTokenPruefen(): bool
    {
        $soll = (string) Config::get('worker_token_hash', '');
        // Some Apache/PHP-FPM combinations don't pass "Authorization" on to
        // PHP -- hence also the custom header "X-Mnemo-Worker".
        $kopf = (string) ($_SERVER['HTTP_AUTHORIZATION'] ?? $_SERVER['REDIRECT_HTTP_AUTHORIZATION'] ?? '');
        $token = preg_match('/^Bearer\s+(\S+)$/', $kopf, $m) ? $m[1] : (string) ($_SERVER['HTTP_X_MNEMO_WORKER'] ?? '');
        if ($soll === '' || preg_match('/^[A-Za-z0-9_-]{32,}$/', $token) !== 1) {
            return false;
        }
        return hash_equals($soll, hash('sha256', $token));
    }
}
