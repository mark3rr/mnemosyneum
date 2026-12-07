<?php
/*
 * =============================================================================
 * Design -- colours and font of the "flyer" theme as a stylesheet (ADR-0145/0147)
 * =============================================================================
 * Purpose: serves /design.css from the configuration ("design" in config.php,
 *          overridden by the backend's data/website.json). Computed here and
 *          not stored as a file, so a colour changed in the backend takes
 *          effect at once -- and the webflyer agent and the backend can never
 *          disagree about the CSS.
 * Values:  primaer, akzent, hintergrund, text (#rrggbb), schrift (key of SCHRIFTEN).
 * Derived: readable text on the colours (WCAG contrast), heading colour only
 *          where it reaches 3:1 on the background -- white text on a yellow
 *          header was unreadable before (test flyer 2026-12-05).
 * Names:   scripts/webflyer/worker.py offers the agent the same keys
 *          (FONT_STYLES); the stacks themselves live only here.
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class Design
{
    /** Font styles -> local font stacks (no Google Fonts: nothing from third parties). */
    public const SCHRIFTEN = [
        'serifenlos' => 'system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif',
        'rund'       => 'ui-rounded, "SF Pro Rounded", "Nunito", "Varela Round", system-ui, sans-serif',
        'serif'      => 'Georgia, "Iowan Old Style", "Palatino Linotype", "Times New Roman", serif',
        'schreib'    => '"Segoe Script", "Brush Script MT", "Snell Roundhand", cursive',
        'technisch'  => 'ui-monospace, "SF Mono", Menlo, Consolas, monospace',
    ];
    public const SCHRIFT_NAMEN = [
        'serifenlos' => 'Serifenlos', 'rund' => 'Rund', 'serif' => 'Mit Serifen',
        'schreib' => 'Schreibschrift', 'technisch' => 'Technisch',
    ];
    private const STANDARD = ['primaer' => '#2b6cb0', 'akzent' => '#ed8936', 'hintergrund' => '#ffffff',
                              'text' => '#1b1b1f', 'schrift' => 'serifenlos'];

    /** Current values; anything invalid falls back to the default. */
    public static function werte(): array
    {
        $d = (array) Config::get('design', []);
        $w = [];
        foreach (self::STANDARD as $k => $standard) {
            $v = (string) ($d[$k] ?? '');
            $w[$k] = $k === 'schrift'
                ? (isset(self::SCHRIFTEN[$v]) ? $v : $standard)
                : (preg_match('/^#[0-9a-fA-F]{6}$/', $v) === 1 ? strtolower($v) : $standard);
        }
        return $w;
    }

    public static function css(): string
    {
        $w = self::werte();
        if (self::kontrast($w['text'], $w['hintergrund']) < 4.5) {
            $w['text'] = self::auf($w['hintergrund']);          // unreadable text colour -> fall back
        }
        $zeilen = [];
        foreach (['primaer', 'akzent', 'hintergrund', 'text'] as $k) {
            $zeilen[] = "  --$k: {$w[$k]};";
        }
        $zeilen[] = '  --auf-primaer: ' . self::auf($w['primaer']) . ';';
        $zeilen[] = '  --auf-akzent: ' . self::auf($w['akzent']) . ';';
        $zeilen[] = '  --ueberschrift: ' . self::ueberschrift($w) . ';';
        $zeilen[] = '  --schrift: ' . self::SCHRIFTEN[$w['schrift']] . ';';
        return "/* Generated from the site configuration (app/Design.php) */\n:root {\n" . implode("\n", $zeilen) . "\n}\n";
    }

    /** Short version tag for the stylesheet link: changes whenever the values change. */
    public static function version(): string
    {
        return substr(hash('sha256', json_encode(self::werte())), 0, 10);
    }

    /** The site's own logo file, if any: assets/logo.svg|png|jpg|webp (the
     *  webflyer page uploads PNG, JPG or SVG, ADR-0170). '' = none. */
    public static function eigenesLogo(): string
    {
        foreach (['svg', 'png', 'jpg', 'webp'] as $endung) {
            if (is_file(SITE_ROOT . '/assets/logo.' . $endung)) {
                return 'assets/logo.' . $endung;
            }
        }
        return '';
    }

    /** Monogram logo (first letter on the main colour) for sites without an own
     *  logo file -- generated, so it follows a colour changed in the backend. */
    public static function logoSvg(): string
    {
        $w = self::werte();
        $name = (string) Config::get('site_name', 'W');
        $buchstabe = mb_strtoupper(mb_substr((string) preg_replace('/[^\p{L}\p{N}]/u', '', $name), 0, 1)) ?: 'W';
        $auf = self::auf($w['primaer']);
        return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">'
            . '<circle cx="20" cy="20" r="19" fill="' . $auf . '"/><circle cx="20" cy="20" r="17" fill="' . $w['primaer'] . '"/>'
            . '<text x="20" y="27" text-anchor="middle" font-family="system-ui, sans-serif" font-size="20" font-weight="700" fill="'
            . $auf . '">' . htmlspecialchars($buchstabe, ENT_XML1) . '</text></svg>';
    }

    public static function logoAusliefern(): never
    {
        header('Content-Type: image/svg+xml; charset=utf-8');
        header('Cache-Control: public, max-age=300');
        header('X-Content-Type-Options: nosniff');
        echo self::logoSvg();
        exit;
    }

    public static function ausliefern(): never
    {
        header('Content-Type: text/css; charset=utf-8');
        header('Cache-Control: public, max-age=300');
        header('X-Content-Type-Options: nosniff');
        echo self::css();
        exit;
    }

    // --- Colour maths -------------------------------------------------------------

    private static function luminanz(string $farbe): float
    {
        $k = array_map(static function (string $h): float {
            $x = hexdec($h) / 255;
            return $x <= 0.03928 ? $x / 12.92 : (($x + 0.055) / 1.055) ** 2.4;
        }, str_split(substr($farbe, 1), 2));
        return 0.2126 * $k[0] + 0.7152 * $k[1] + 0.0722 * $k[2];
    }

    private static function kontrast(string $a, string $b): float
    {
        [$h, $d] = [max(self::luminanz($a), self::luminanz($b)), min(self::luminanz($a), self::luminanz($b))];
        return ($h + 0.05) / ($d + 0.05);
    }

    /** Readable text colour on a background: dark or white, whichever contrasts more. */
    private static function auf(string $farbe): string
    {
        return self::kontrast($farbe, '#1b1b1f') >= self::kontrast($farbe, '#ffffff') ? '#1b1b1f' : '#ffffff';
    }

    private static function ueberschrift(array $w): string
    {
        foreach ([$w['primaer'], $w['akzent']] as $f) {
            if (self::kontrast($f, $w['hintergrund']) >= 3) {
                return $f;
            }
        }
        return $w['text'];
    }
}
