<?php
/*
 * =============================================================================
 * Pages -- page storage (content/pages/<slug>.md)
 * =============================================================================
 * Purpose: list, load, save, delete pages. The only place that turns
 *          a page name (slug) into a file path -- hence the
 *          protection against path traversal here: slugs are strictly [a-z0-9-], and the
 *          final path must lie inside the content folder after realpath().
 * ADR:     ADR-0109
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class Pages
{
    /** Allowed page names: lower case, digits, hyphen, 1-60 characters. */
    public const SLUG_MUSTER = '/^[a-z0-9](?:[a-z0-9-]{0,58}[a-z0-9])?$/';

    /** Routes that must not be pages (they would otherwise hide functions). */
    private const RESERVIERT = ['admin', 'auftrag', 'api', 'zahlung', 'assets', 'media', 'robots-txt', 'sitemap-xml', 'index'];

    public static function gueltigerSlug(string $slug): bool
    {
        // the configured admin path (ADR-0171) is taken as well -- a page there would be unreachable
        return preg_match(self::SLUG_MUSTER, $slug) === 1 && !in_array($slug, [...self::RESERVIERT, adminPfad()], true);
    }

    /** Safe file path of a page or null. */
    private static function pfad(string $slug): ?string
    {
        if (!self::gueltigerSlug($slug)) {
            return null;
        }
        $pfad = CONTENT_DIR . '/' . $slug . '.md';
        // Second layer: resolve the folder (symlinks) and check the location.
        $ordner = realpath(CONTENT_DIR);
        return ($ordner !== false && realpath(dirname($pfad)) === $ordner) ? $pfad : null;
    }

    /**
     * Load a page.
     * @return array{slug:string, meta:array<string,mixed>, inhalt:string, geaendert:int}|null
     */
    public static function laden(string $slug): ?array
    {
        $pfad = self::pfad($slug);
        if ($pfad === null || !is_file($pfad)) {
            return null;
        }
        [$meta, $inhalt] = FrontMatter::lesen((string) file_get_contents($pfad));
        if ($meta['titel'] === '') {
            $meta['titel'] = ucfirst(str_replace('-', ' ', $slug));
        }
        return ['slug' => $slug, 'meta' => $meta, 'inhalt' => $inhalt, 'geaendert' => (int) filemtime($pfad)];
    }

    /** All pages, sorted by navigation, then title. */
    public static function alle(): array
    {
        $seiten = [];
        foreach (glob(CONTENT_DIR . '/*.md') ?: [] as $datei) {
            $seite = self::laden(basename($datei, '.md'));
            if ($seite !== null) {
                $seiten[] = $seite;
            }
        }
        usort($seiten, static function (array $a, array $b): int {
            $na = $a['meta']['navigation'] ?: PHP_INT_MAX;
            $nb = $b['meta']['navigation'] ?: PHP_INT_MAX;
            return [$na, $a['meta']['titel']] <=> [$nb, $b['meta']['titel']];
        });
        return $seiten;
    }

    /** Menu entries: only pages with navigation > 0. */
    public static function navigation(): array
    {
        return array_values(array_filter(self::alle(), static fn (array $s) => $s['meta']['navigation'] > 0));
    }

    /** Footer links: legal pages (placeholder or not) in a fixed order. */
    public static function rechtliches(): array
    {
        $links = [];
        foreach (['impressum', 'datenschutz', 'agb', 'widerruf'] as $slug) {
            $seite = self::laden($slug);
            if ($seite !== null) {
                $links[] = $seite;
            }
        }
        return $links;
    }

    public static function speichern(string $slug, array $meta, string $inhalt): bool
    {
        $pfad = self::pfad($slug);
        if ($pfad === null) {
            return false;
        }
        // First into a temporary file, then rename: a half-written
        // page is never visible this way, not even on a simultaneous request.
        $tmp = $pfad . '.tmp-' . bin2hex(random_bytes(4));
        if (file_put_contents($tmp, FrontMatter::schreiben($meta, $inhalt), LOCK_EX) === false) {
            return false;
        }
        return rename($tmp, $pfad);
    }

    public static function loeschen(string $slug): bool
    {
        $pfad = self::pfad($slug);
        return $pfad !== null && is_file($pfad) && $slug !== 'start' && unlink($pfad);
    }
}
