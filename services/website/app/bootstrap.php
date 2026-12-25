<?php
/*
 * =============================================================================
 * Mnemosyneum website -- skeleton: configuration, helpers, class loading
 * =============================================================================
 * Purpose: loads config/config.php, creates the runtime folder data/, provides
 *          helpers (escaping, URLs, responses) and includes the classes.
 * Called:  only from index.php (guard constant MNEMO_CMS).
 * ADR:     ADR-0109 (CMS), ADR-0108 (test service)
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

// --- Error handling ----------------------------------------------------------
// Never output error texts on the webspace (they reveal paths). Only
// message/file/line is logged -- no request data, no customer data.
ini_set('display_errors', PHP_SAPI === 'cli' ? '1' : '0');
error_reporting(E_ALL);

// --- File permissions ----------------------------------------------------------
// On shared hosting many customers share one server: new files (orders,
// pages, sessions) readable only by our own user. Exception: images in
// media/, which the web server serves directly -- 0644 is set explicitly there.
umask(0077);

// --- Fixed paths -------------------------------------------------------------
const APP_DIR      = SITE_ROOT . '/app';
const CONTENT_DIR  = SITE_ROOT . '/content/pages';
const DATA_DIR     = SITE_ROOT . '/data';
const MEDIA_DIR    = SITE_ROOT . '/media';
const CONFIG_FILE  = SITE_ROOT . '/config/config.php';

require APP_DIR . '/Config.php';
require APP_DIR . '/Http.php';
require APP_DIR . '/Markdown.php';
require APP_DIR . '/FrontMatter.php';
require APP_DIR . '/Pages.php';
require APP_DIR . '/View.php';
require APP_DIR . '/Security.php';
require APP_DIR . '/Orders.php';
require APP_DIR . '/Downloads.php';     // project download + anonymous counting (ADR-0131)
require APP_DIR . '/Payment.php';
require APP_DIR . '/Mailer.php';
require APP_DIR . '/Visitenkarte.php';
require APP_DIR . '/Seo.php';
require APP_DIR . '/Shortcodes.php';
require APP_DIR . '/ServiceController.php';
require APP_DIR . '/WorkerApi.php';
require APP_DIR . '/TerminalRelay.php';   // away-access relay for the Mnemo-Terminal (ADR-0209)
require APP_DIR . '/Design.php';     // colours/font of the flyer theme as /design.css (ADR-0147)
require APP_DIR . '/Baustelle.php';  // test mode with preview password (ADR-0145)
require APP_DIR . '/Admin.php';
require APP_DIR . '/App.php';

// --- Short helpers for templates ---------------------------------------------

/** HTML escaping for text and attributes (the only place that escapes). */
function e(string|int|float|null $wert): string
{
    return htmlspecialchars((string) $wert, ENT_QUOTES | ENT_SUBSTITUTE | ENT_HTML5, 'UTF-8');
}

/** Absolute path URL within the website, e.g. url('auftrag/abc'). */
function url(string $pfad = ''): string
{
    return Http::basePath() . '/' . ltrim($pfad, '/');
}

/** Path of the admin area (ADR-0171). Default "admin"; a site can set
 *  "admin_pfad" in config.php to a random string -- then /admin is just an
 *  unknown page and bots probing /admin find nothing to attack. */
function adminPfad(): string
{
    $pfad = Config::get('admin_pfad', 'admin');
    return is_string($pfad) && preg_match('/^[a-z0-9][a-z0-9-]{3,63}$/', $pfad) === 1 ? $pfad : 'admin';
}

/** URL inside the admin area: adminUrl('seite/start') -> /<adminPfad>/seite/start */
function adminUrl(string $pfad = ''): string
{
    return url(adminPfad() . ($pfad === '' || $pfad[0] === '?' ? $pfad : '/' . ltrim($pfad, '/')));
}

/** Amount in cents as a German price, e.g. 1290 -> "12,90 €". */
function preis(int $cent): string
{
    $waehrung = Config::get('preise.waehrung', 'EUR') === 'EUR' ? '€' : Config::get('preise.waehrung');
    return number_format($cent / 100, 2, ',', '.') . ' ' . $waehrung;
}

/** Date (Unix time) formatted in German. */
function datum(int $ts, bool $mitZeit = true): string
{
    return date($mitZeit ? 'd.m.Y, H:i' : 'd.m.Y', $ts);
}

/** Small error log in data/ -- technical details only, never content. */
function protokoll(string $meldung): void
{
    @file_put_contents(DATA_DIR . '/fehler.log', date('c') . ' ' . $meldung . "\n", FILE_APPEND | LOCK_EX);
}

set_exception_handler(static function (Throwable $t): void {
    protokoll(get_class($t) . ': ' . $t->getMessage() . ' @ ' . basename($t->getFile()) . ':' . $t->getLine());
    if (!headers_sent()) {
        http_response_code(500);
        header('Content-Type: text/html; charset=utf-8');
    }
    echo '<!doctype html><meta charset="utf-8"><title>Fehler</title><p>Interner Fehler. Bitte später erneut versuchen.</p>';
});
