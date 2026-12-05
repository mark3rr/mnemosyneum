<?php
/*
 * =============================================================================
 * Shortcodes -- building blocks that pages can embed in Markdown
 * =============================================================================
 * Usage in content/pages/*.md (on a line of its own):
 *   [[auftrag art="transkription"]]     upload form incl. price calculation
 *   [[auftrag art="wissenssammlung"]]   question form
 *   [[preise]]                          price table from the configuration
 *   [[status]]                          field "Auftrag nachschlagen" (link from the mail)
 *   [[hinweis text="..."]]              highlighted notice box
 *   [[angebote]]                        cards of the two offers (home page)
 *   [[visitenkarte]]                    contact card: name, contact buttons, vCard, address
 *   [[karte]]                           two-click map (Google Maps only after a click)
 * Output is trusted HTML from this code; values from attributes
 * are escaped. In the admin preview ($vorschau) forms are only shown as a
 * placeholder box.
 * ADR:     ADR-0109 (CMS, business card), ADR-0108 (service forms)
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class Shortcodes
{
    public function __construct(private bool $vorschau = false)
    {
    }

    /** Callback for the Markdown renderer. */
    public function __invoke(string $name, array $attr): string
    {
        // Preview in the admin: no forms and NO map frame (the admin page
        // doesn't allow foreign frames via CSP anyway)
        if ($this->vorschau && $name === 'karte') {
            return '<div class="karte vorschau-baustein">Baustein: Zwei-Klick-Karte</div>';
        }
        if ($this->vorschau && $name === 'auftrag') {
            return '<div class="karte vorschau-baustein">Baustein: Auftragsformular „' . e($attr['art'] ?? '?') . '“</div>';
        }
        return match ($name) {
            'auftrag'  => $this->auftrag((string) ($attr['art'] ?? '')),
            'preise'   => View::render('baustein-preise'),
            'status'   => View::render('baustein-status'),
            'angebote' => View::render('baustein-angebote'),
            // Business card (ADR-0109): data only from your own instance's configuration
            'visitenkarte' => View::render('baustein-visitenkarte', ['d' => Visitenkarte::daten()]),
            'karte'    => View::render('baustein-karte'),
            // Project page (ADR-0131): git installation, package, donations
            'projekt'  => View::render('baustein-projekt', ['p' => Downloads::projekt(), 'rel' => Downloads::release()]),
            // Notice card on the home page that leads to the project page
            'projekt-teaser' => View::render('baustein-projekt-teaser', [
                'p' => Downloads::projekt(),
                'seite' => preg_replace('/[^a-z0-9-]/', '', (string) ($attr['seite'] ?? 'mnemosyneum')),
            ]),
            'hinweis'  => '<aside class="hinweis" role="note">' . e($attr['text'] ?? '') . '</aside>',
            default    => '<p class="baustein-unbekannt">[Unbekannter Baustein: ' . e($name) . ']</p>',
        };
    }

    private function auftrag(string $art): string
    {
        if (!isset(Orders::ARTEN[$art])) {
            return '<p class="baustein-unbekannt">[Baustein auftrag: unbekannte Art]</p>';
        }
        if (!Config::istEingerichtet()) {
            return '<aside class="hinweis">Die Website ist noch nicht eingerichtet (config/config.php fehlt).</aside>';
        }
        return View::render('baustein-auftrag', [
            'art'    => $art,
            'token'  => Security::formularToken('auftrag'),
            'maxMb'  => (int) Config::get('max_upload_mb', 60),
            'maxMin' => (int) Config::get('max_minuten', 90),
        ]);
    }
}
