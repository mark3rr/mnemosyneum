<?php
/*
 * =============================================================================
 * Baustelle -- protected test mode in front of a not yet released site (ADR-0145)
 * =============================================================================
 * Purpose: a webflyer site is uploaded to the customer's webspace before it is
 *          checked. Until it is switched live, every visitor first sees an
 *          "under construction" page; the real pages only open with the
 *          preview password (owner and customer check the site there).
 * Config:  "baustelle" => ["aktiv" => true, "passwort_hash" => "pbkdf2_sha256$..."]
 *          (written by scripts/jobs/webflyer_manager.py; "scharf schalten" on the
 *          /webflyer page sets aktiv=false and uploads again).
 * Always reachable: admin/ (own login), assets/, robots.txt, impressum and
 *          datenschutz -- the site can be edited while closed, search engines
 *          get "noindex", and the legally required pages stay public.
 * Security: password checked like the admin password (PBKDF2), same login
 *          lockout per pseudonymized origin, form token against CSRF. After a
 *          correct password a signed cookie (HMAC over the password hash) opens
 *          the site; a new password invalidates all old cookies at once.
 *          Instead of a PHP session: no server-side state, no session files.
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class Baustelle
{
    private const COOKIE = 'mnemo_vorschau';
    private const COOKIE_TAGE = 30;

    public static function aktiv(): bool
    {
        return (bool) Config::get('baustelle.aktiv', false) && (string) Config::get('baustelle.passwort_hash', '') !== '';
    }

    /** Called by App::run before any page: lets the request through or answers it. */
    public static function pruefen(string $route): void
    {
        // The webflyer preview renders the pages with php-cli
        // (scripts/webflyer/worker.py) and must see the real pages. A constant can't
        // be set by a request, and the CLI check rules out the web server.
        if (!self::aktiv() || (PHP_SAPI === 'cli' && defined('MNEMO_VORSCHAU_RENDER'))) {
            return;
        }
        header('X-Robots-Tag: noindex, nofollow');       // nothing of the test site into search engines
        $erster = explode('/', $route)[0];
        if (in_array($erster, [adminPfad(), 'robots.txt', 'impressum', 'datenschutz'], true)) {
            return;
        }
        if ($route === 'vorschau-anmelden' && Http::methode() === 'POST') {
            self::anmelden();
        }
        if (!self::freigeschaltet()) {
            self::seite();
        }
    }

    private static function signatur(): string
    {
        return hash_hmac('sha256', 'baustelle|' . Config::get('baustelle.passwort_hash', ''), (string) Config::get('geheimnis', ''));
    }

    private static function freigeschaltet(): bool
    {
        $wert = (string) ($_COOKIE[self::COOKIE] ?? '');
        return preg_match('/^(\d{10})\.([a-f0-9]{64})$/', $wert, $m) === 1
            && (int) $m[1] > time()
            && hash_equals(hash_hmac('sha256', $m[1], self::signatur()), $m[2]);
    }

    private static function anmelden(): never
    {
        $ok = Security::formularTokenPruefen($_POST['token'] ?? null, 'baustelle');
        if ($ok && !Security::loginGesperrt()
            && Security::passwortPruefen((string) ($_POST['passwort'] ?? ''), (string) Config::get('baustelle.passwort_hash', ''))) {
            $bis = (string) (time() + self::COOKIE_TAGE * 86400);
            setcookie(self::COOKIE, $bis . '.' . hash_hmac('sha256', $bis, self::signatur()), [
                'expires'  => (int) $bis,
                'path'     => Http::basePath() . '/',
                'secure'   => Http::istHttps(),
                'httponly' => true,
                'samesite' => 'Lax',
            ]);
            Http::umleiten(url());
        }
        if ($ok) {
            Security::loginFehlschlag();
            usleep(random_int(300000, 700000));          // make guessing slower
        }
        self::seite(true);
    }

    private static function seite(bool $fehler = false): never
    {
        View::seite('Hier entsteht eine neue Website', View::render('baustelle', [
            'fehler'   => $fehler,
            'gesperrt' => Security::loginGesperrt(),
            'token'    => Security::formularToken('baustelle'),
        ]), ['status' => 503]);
    }
}
