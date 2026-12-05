<?php
/*
 * =============================================================================
 * Mnemosyneum website -- front controller of the flat-file CMS (ADR-0109)
 * =============================================================================
 * Purpose: the only public PHP entry point. Every request (except files under
 *          assets/ and media/) lands here and is dispatched to pages, service orders
 *          (ADR-0108), worker API or admin area.
 * Called:  Apache/PHP-FPM via .htaccess (pretty URLs) -- or locally for testing:
 *            php -S 127.0.0.1:8090 -t <site-folder> <site-folder>/index.php
 *          (router mode: this script then serves static files itself
 *          and blocks the internal folders, because php -S knows no .htaccess.)
 * Requires: PHP >= 8.1 without extra modules (no curl needed, only openssl for
 *          HTTPS calls to PayPal), files under app/.
 * Doku:    docs/wiki/04-betrieb/website-cms.md, ADR-0108/0109 in docs/DECISIONS.md
 * =============================================================================
 */

declare(strict_types=1);

// --- Local test server (php -S): static files and blocks --------------------
// On the webspace the .htaccess does this. Replicated here so local
// tests have the same security boundary: only assets/ and media/ are directly
// fetchable, everything else (app/, config/, content/, data/) goes through the router
// and is thus never reachable as a file.
if (PHP_SAPI === 'cli-server') {
    $pfad = rawurldecode((string) parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH));
    if (preg_match('#^/(assets|media)/[A-Za-z0-9._/-]+$#', $pfad) === 1
        && !str_contains($pfad, '..')
        && is_file(__DIR__ . $pfad)
        && preg_match('/\.(php|phtml|phar|htaccess|ini)$/i', $pfad) !== 1) {
        return false; // the built-in server delivers the file
    }
}

define('MNEMO_CMS', true);           // guard: app/ files abort immediately without it
define('SITE_ROOT', __DIR__);

require SITE_ROOT . '/app/bootstrap.php';

App::run();
