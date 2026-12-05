<?php
/*
 * =============================================================================
 * Http -- read requests, send responses and security headers
 * =============================================================================
 * Purpose: determines the base path (the website lives in a subfolder with a
 *          random name) and route, sends uniform headers (CSP, noindex,
 *          no referrer) and offers small response helpers.
 * ADR:     ADR-0109
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class Http
{
    private static ?string $base = null;

    /** Path of the website folder without trailing slash, e.g. "/dienst-abc" or "". */
    public static function basePath(): string
    {
        if (self::$base === null) {
            $skript = str_replace('\\', '/', (string) ($_SERVER['SCRIPT_NAME'] ?? '/index.php'));
            self::$base = rtrim(dirname($skript), '/.');
        }
        return self::$base;
    }

    /** Route relative to the website folder, without leading/trailing slash. */
    public static function route(): string
    {
        $pfad = rawurldecode((string) parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH));
        $base = self::basePath();
        if ($base !== '' && str_starts_with($pfad, $base)) {
            $pfad = substr($pfad, strlen($base));
        }
        return trim($pfad, '/');
    }

    public static function methode(): string
    {
        return strtoupper((string) ($_SERVER['REQUEST_METHOD'] ?? 'GET'));
    }

    public static function istHttps(): bool
    {
        return ($_SERVER['HTTPS'] ?? '') === 'on'
            || ($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') === 'https'
            || (int) ($_SERVER['SERVER_PORT'] ?? 0) === 443;
    }

    /** Public base URL for links in emails (configuration takes precedence). */
    public static function basisUrl(): string
    {
        $konf = (string) Config::get('basis_url', '');
        if ($konf !== '') {
            return rtrim($konf, '/') . '/';
        }
        $host = preg_replace('/[^A-Za-z0-9.:-]/', '', (string) ($_SERVER['HTTP_HOST'] ?? 'localhost'));
        return (self::istHttps() ? 'https://' : 'http://') . $host . self::basePath() . '/';
    }

    /**
     * Shared security headers of every HTML response.
     * - CSP without 'unsafe-inline': templates only use external assets; PayPal
     *   domains are only allowed when the sandbox payment is active.
     * - Referrer-Policy no-referrer: status links contain an access token
     *   that must never go to foreign sites via the Referer.
     */
    public static function sicherheitsHeader(bool $paypal = false, bool $karte = false, bool $editor = false): void
    {
        $pp = $paypal ? ' https://www.paypal.com https://www.sandbox.paypal.com https://*.paypal.com https://*.paypalobjects.com' : '';
        // Two-click map (ADR-0109): only the Google Maps frame, and only on pages with [[karte]]
        $maps = $karte ? ' https://www.google.com https://maps.google.com' : '';
        // WYSIWYG editor (ADR-0145, only the logged-in admin's edit page): TOAST UI
        // renders with style attributes, which 'style-src self' blocks (editor stayed
        // invisible, test 2026-12-05). Only styles are relaxed -- scripts stay 'self'.
        $stil = $editor ? " 'unsafe-inline'" : '';
        header("Content-Security-Policy: default-src 'self'; img-src 'self' data:$pp; script-src 'self'$pp; "
            . "style-src 'self'$pp$stil; connect-src 'self'$pp; frame-src$pp$maps 'self'; frame-ancestors 'none'; "
            . "base-uri 'self'; form-action 'self'$pp; object-src 'none'");
        header('X-Content-Type-Options: nosniff');
        header('Referrer-Policy: no-referrer');
        header('Permissions-Policy: camera=(), microphone=(), geolocation=()');
        header('X-Frame-Options: DENY');
        if (Config::laufzeit('noindex')) {
            header('X-Robots-Tag: noindex, nofollow');
        }
    }

    public static function html(string $inhalt, int $status = 200, bool $paypal = false, bool $karte = false, bool $editor = false): never
    {
        http_response_code($status);
        header('Content-Type: text/html; charset=utf-8');
        header('Cache-Control: no-store');
        self::sicherheitsHeader($paypal, $karte, $editor);
        echo $inhalt;
        exit;
    }

    public static function json(array $daten, int $status = 200): never
    {
        http_response_code($status);
        header('Content-Type: application/json; charset=utf-8');
        header('Cache-Control: no-store');
        header('X-Content-Type-Options: nosniff');
        echo json_encode($daten, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
        exit;
    }

    public static function text(string $inhalt, int $status = 200, string $typ = 'text/plain'): never
    {
        http_response_code($status);
        header("Content-Type: $typ; charset=utf-8");
        header('X-Content-Type-Options: nosniff');
        echo $inhalt;
        exit;
    }

    public static function umleiten(string $ziel, int $status = 303): never
    {
        header('Location: ' . $ziel, true, $status);
        exit;
    }

    /** JSON body of a request (e.g. PayPal buttons, worker API). */
    public static function jsonRumpf(int $maxBytes = 65536): array
    {
        $roh = (string) file_get_contents('php://input', false, null, 0, $maxBytes);
        $daten = json_decode($roh, true);
        return is_array($daten) ? $daten : [];
    }

    /** Pseudonymized origin (for the login lockout) -- never store the IP itself. */
    public static function herkunftsKennung(): string
    {
        return substr(hash('sha256', ($_SERVER['REMOTE_ADDR'] ?? '') . '|' . Config::get('geheimnis', '')), 0, 16);
    }
}
