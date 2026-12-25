<?php
/*
 * =============================================================================
 * App -- website routing (ADR-0109)
 * =============================================================================
 *   ""  / <slug>        content pages from content/pages/
 *   robots.txt          blocked or with sitemap reference, depending on indexing (Seo)
 *   sitemap.xml         all public pages (Seo, ADR-0113)
 *   admin/...           administration (Admin)
 *   vorschau-anmelden   preview password of a site in test mode (Baustelle, ADR-0145)
 *   design.css          colours/font of the flyer theme (Design, ADR-0147)
 *   api/worker/...      pickup interface for the server (WorkerApi)
 *   auftrag/..., zahlung/...  test service (ServiceController)
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class App
{
    public static function run(): never
    {
        self::laufzeitOrdner();
        $route = Http::route();
        $teile = $route === '' ? [] : explode('/', $route);
        // ADR-0145: a site in test mode shows only the "under construction" page
        // until the visitor knows the preview password (admin stays reachable).
        if ($route === 'design.css') {            // ADR-0147: before Baustelle -- the construction page needs it too
            Design::ausliefern();
        }
        if ($route === 'logo.svg' && Config::get('design.thema') === 'flyer') {   // monogram in the current colours
            Design::logoAusliefern();
        }
        Baustelle::pruefen($route);

        if ($route === 'robots.txt') {
            Http::text(Seo::robots());
        }
        if ($route === 'sitemap.xml') {
            Http::text(Seo::sitemap(), 200, 'application/xml');
        }
        if ($route === 'kontakt.vcf') {           // business card (ADR-0109)
            Visitenkarte::ausliefern();
        }
        // Project download (ADR-0131): also available on a plain website
        if (in_array($teile[0] ?? '', ['download', 'weiter'], true)) {
            Downloads::behandeln($teile);
        }
        // Worker API only for download notifications: needs no test service
        if ($route === 'api/worker/downloads') {
            WorkerApi::behandeln(['downloads']);
        }
        // Mnemo-Terminal relay (ADR-0209): independent of the paid test service,
        // routed before the dienst guard so it also works on a plain website.
        if (($teile[0] ?? '') === 'api' && ($teile[1] ?? '') === 'terminal') {
            TerminalRelay::behandeln(array_slice($teile, 2));
        }
        // Plain website without test service (e.g. business card): service routes don't exist
        if (!Config::get('dienst') && in_array($teile[0] ?? '', ['api', 'auftrag', 'zahlung'], true)) {
            self::seite(['nicht-gefunden']);
        }
        // ADR-0171: the admin area answers only under its configured path; with a
        // random path, /admin is an ordinary unknown page (404).
        if (($teile[0] ?? '') === adminPfad()) {
            Admin::behandeln($teile);
        }
        match ($teile[0] ?? '') {
            'api'                 => ($teile[1] ?? '') === 'worker'
                                        ? WorkerApi::behandeln(array_slice($teile, 2))
                                        : Http::json(['fehler' => 'unbekannt'], 404),
            'auftrag', 'zahlung'  => ServiceController::behandeln($teile),
            default               => self::seite($teile),
        };
    }

    /** Render a content page; home page for the empty route. */
    private static function seite(array $teile): never
    {
        if (count($teile) > 1) {
            View::fehler(404, 'Diese Seite gibt es nicht.');
        }
        $slug = $teile[0] ?? 'start';
        $seite = Pages::laden($slug);
        if ($seite === null) {
            View::fehler(404, 'Diese Seite gibt es nicht.');
        }
        Orders::bereinigen();                  // cleanup "on the side", at most every 15 min
        $md = new Markdown(new Shortcodes(), $slug === 'start' ? '' : $slug);
        $meta = $seite['meta'];
        View::seite($meta['titel'], View::render('seite', [
            'meta'       => $meta,
            'inhaltHtml' => $md->render($seite['inhalt']),
        ]), [
            'beschreibung' => $meta['beschreibung'],
            'seo_titel'    => $meta['seo_titel'],
            'seo_beschreibung' => $meta['seo_beschreibung'],
            'slug'         => $slug,
            'platzhalter'  => $meta['platzhalter'],
            'skripte'      => str_contains($seite['inhalt'], '[[auftrag') ? ['auftrag.js'] : [],
            // Allow the map frame via CSP only on pages that really embed it
            'karte'        => str_contains($seite['inhalt'], '[[karte'),
        ]);
    }

    /** Create data/ and media/ and protect them against direct access (first call on the webspace). */
    private static function laufzeitOrdner(): void
    {
        if (!is_dir(DATA_DIR)) {
            mkdir(DATA_DIR, 0700, true);
        }
        if (!is_file(DATA_DIR . '/.htaccess')) {
            file_put_contents(DATA_DIR . '/.htaccess', "# Laufzeitdaten (Aufträge, Sitzungen) -- nie abrufbar.\nRequire all denied\n");
        }
        if (!is_dir(MEDIA_DIR)) {
            mkdir(MEDIA_DIR, 0755, true);
            chmod(MEDIA_DIR, 0755);            // umask 0077 would otherwise lock the folder
        }
    }
}
