<?php
/*
 * =============================================================================
 * FrontMatter -- read and write a page's header data
 * =============================================================================
 * Purpose: every page (content/pages/<slug>.md) starts with a header block:
 *
 *            ---
 *            titel: Transkription
 *            beschreibung: Audio und Video in Text verwandeln
 *            navigation: 20        # order in the menu, 0 = not in the menu
 *            nav_titel: Transkription
 *            vorlage: seite        # seite | start | visitenkarte
 *            platzhalter: false    # true = clear "Platzhalter" notice
 *            seo_titel: …          # optional: <title> for search results (ADR-0113)
 *            seo_beschreibung: …   # optional: meta description, otherwise "beschreibung"
 *            noindex: false        # true = not in search engines/sitemap (e.g. Impressum)
 *            teilbild: …           # optional: own preview image under assets/ (e.g. teilen-projekt.png)
 *            ---
 *
 *          Deliberately only "key: value" per line (no YAML library needed,
 *          the webspace needs no extra modules). Values: text, integer, true/false;
 *          quotes are optional, # starts a comment.
 * ADR:     ADR-0109
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class FrontMatter
{
    /** Allowed fields with default value (unknown fields are ignored). */
    public const FELDER = [
        'titel'        => '',
        'beschreibung' => '',
        'navigation'   => 0,
        'nav_titel'    => '',
        'vorlage'      => 'seite',
        'platzhalter'  => false,
        'seo_titel'    => '',
        'seo_beschreibung' => '',
        'noindex'      => false,
        'teilbild'     => '',
    ];

    // "visitenkarte": centered, narrow home page of a web business card (ADR-0109)
    public const VORLAGEN = ['seite', 'start', 'visitenkarte'];

    /**
     * Splits a page file into header data and Markdown content.
     * @return array{0: array<string,mixed>, 1: string}
     */
    public static function lesen(string $roh): array
    {
        $roh = str_replace(["\r\n", "\r"], "\n", $roh);
        $daten = self::FELDER;
        if (!preg_match('/^---\n(.*?)\n---\n?(.*)$/s', $roh, $m)) {
            return [$daten, $roh];
        }
        foreach (explode("\n", $m[1]) as $zeile) {
            if (!preg_match('/^([a-z_]+)\s*:\s*(.*)$/', $zeile, $kv) || !array_key_exists($kv[1], self::FELDER)) {
                continue;
            }
            $daten[$kv[1]] = self::wert($kv[2], self::FELDER[$kv[1]]);
        }
        if (!in_array($daten['vorlage'], self::VORLAGEN, true)) {
            $daten['vorlage'] = 'seite';
        }
        return [$daten, ltrim($m[2], "\n")];
    }

    /** Put header data + content back together into one file. */
    public static function schreiben(array $daten, string $inhalt): string
    {
        $zeilen = ['---'];
        foreach (self::FELDER as $feld => $standard) {
            $wert = $daten[$feld] ?? $standard;
            if (is_bool($standard)) {
                $wert = $wert ? 'true' : 'false';
            } elseif (is_int($standard)) {
                $wert = (string) (int) $wert;
            } else {
                // Line breaks would break the format -> turn them into spaces
                $wert = trim(str_replace(["\r", "\n"], ' ', (string) $wert));
                if ($wert !== '' && preg_match('/[#:"\']|^\s|\s$/', $wert)) {
                    $wert = '"' . str_replace(['\\', '"'], ['\\\\', '\\"'], $wert) . '"';
                }
            }
            $zeilen[] = "$feld: $wert";
        }
        $zeilen[] = '---';
        return implode("\n", $zeilen) . "\n\n" . rtrim(str_replace(["\r\n", "\r"], "\n", $inhalt)) . "\n";
    }

    /** Convert a raw value into the type of the default value. */
    private static function wert(string $roh, mixed $standard): mixed
    {
        $roh = trim($roh);
        if (preg_match('/^"((?:[^"\\\\]|\\\\.)*)"/', $roh, $m)) {
            $roh = stripcslashes($m[1]);                     // "…" with \" and \\
        } elseif (preg_match("/^'([^']*)'/", $roh, $m)) {
            $roh = $m[1];
        } else {
            $roh = trim((string) preg_replace('/\s+#.*$/', '', $roh));   // comment at line end
        }
        if (is_bool($standard)) {
            return in_array(strtolower($roh), ['true', 'ja', '1', 'yes'], true);
        }
        if (is_int($standard)) {
            return (int) $roh;
        }
        return $roh;
    }
}
