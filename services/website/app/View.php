<?php
/*
 * =============================================================================
 * View -- render PHP templates (app/templates/*.php)
 * =============================================================================
 * Purpose: fills a template with data and embeds it in the shared layout
 *          (Mnemosyneum design: grid, code rain, accessibility bar).
 *          Templates escape every output with e(); only values named
 *          "...Html" are already finished, trusted HTML (e.g. from the
 *          Markdown renderer or from shortcodes).
 * ADR:     ADR-0109
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class View
{
    /** Render a template; name strictly checked (no path from outside). */
    public static function render(string $vorlage, array $daten = []): string
    {
        if (preg_match('#^(admin/)?[a-z-]+$#', $vorlage) !== 1) {
            throw new InvalidArgumentException('Ungültiger Vorlagenname');
        }
        $datei = APP_DIR . '/templates/' . $vorlage . '.php';
        extract($daten, EXTR_SKIP);
        ob_start();
        require $datei;
        return (string) ob_get_clean();
    }

    /**
     * Complete HTML page in the layout.
     * @param array{beschreibung?:string, seo_titel?:string, seo_beschreibung?:string, slug?:string, platzhalter?:bool, skripte?:list<string>,
     *              stile?:list<string>, paypal?:bool, karte?:bool, admin?:bool, status?:int} $opt
     * stile: extra stylesheets below assets/ (e.g. the vendored WYSIWYG editor, ADR-0145)
     * editor: page hosts the WYSIWYG editor -> CSP allows style attributes (Http::sicherheitsHeader)
     */
    public static function seite(string $titel, string $inhaltHtml, array $opt = []): never
    {
        $html = self::render('layout', [
            'titel'        => $titel,
            'beschreibung' => $opt['beschreibung'] ?? '',
            'seoTitel'     => $opt['seo_titel'] ?? '',
            'seoBeschreibung' => $opt['seo_beschreibung'] ?? '',
            'aktiv'        => $opt['slug'] ?? '',
            'platzhalter'  => $opt['platzhalter'] ?? false,
            'skripte'      => $opt['skripte'] ?? [],
            'stile'        => $opt['stile'] ?? [],
            'paypalClient' => !empty($opt['paypal']) ? (string) Config::get('zahlung.paypal_client_id') : '',
            'istAdmin'     => $opt['admin'] ?? false,
            'inhaltHtml'   => $inhaltHtml,
            'navigation'   => Pages::navigation(),
            'rechtliches'  => Pages::rechtliches(),
        ]);
        Http::html($html, $opt['status'] ?? 200, !empty($opt['paypal']), !empty($opt['karte']), !empty($opt['editor']));
    }

    /** Simple error page (404 etc.) in the layout. */
    public static function fehler(int $status, string $meldung): never
    {
        self::seite($status === 404 ? 'Nicht gefunden' : 'Hinweis',
            '<div class="karte"><p>' . e($meldung) . '</p><p><a class="btn" href="' . e(url()) . '">Zur Startseite</a></p></div>',
            ['status' => $status]);
    }
}
