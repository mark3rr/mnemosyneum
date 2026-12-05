<?php
/*
 * =============================================================================
 * Visitenkarte -- contact data, vCard and map link for a web business card
 * =============================================================================
 * Purpose: besides the service website, the CMS should also carry a personal or
 *          business card website (home page with
 *          contact buttons, vCard download, address with route link and
 *          two-click map; plus Impressum and privacy policy).
 *          The data lives exclusively in your own instance's configuration
 *          (config/config.php, key "visitenkarte") -- never in the repo.
 * Usage:   building blocks [[visitenkarte]] and [[karte]] (Shortcodes.php),
 *          route /kontakt.vcf (App.php), templates under vorlagen/visitenkarte/.
 * Privacy: Google Maps is only loaded after an explicit click
 *          (two-click solution); before that no request goes to Google. The
 *          Content Security Policy allows the map frame only on pages
 *          that contain the [[karte]] building block.
 * ADR:     ADR-0109
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class Visitenkarte
{
    /** All known fields; empty fields are left out on the page. */
    private const FELDER = ['name', 'titel', 'firma', 'email', 'telefon', 'mobil',
                            'strasse', 'plz', 'ort', 'land', 'web', 'karte_suche'];

    /** Contact data from the configuration, trimmed and complete (missing fields = ''). */
    public static function daten(): array
    {
        $roh = Config::get('visitenkarte', []);
        $roh = is_array($roh) ? $roh : [];
        $daten = [];
        foreach (self::FELDER as $feld) {
            $daten[$feld] = trim((string) ($roh[$feld] ?? ''));
        }
        return $daten;
    }

    /**
     * Known networks: name and allowed address (only https on the real
     * domain -- a typo in the configuration must not create a foreign
     * link). Order = order of the icons.
     */
    private const NETZE = [
        'strava'    => ['Strava', '#^https://(www\.)?strava\.com/#'],
        'instagram' => ['Instagram', '#^https://(www\.)?instagram\.com/#'],
        'github'    => ['GitHub', '#^https://github\.com/#'],
        'linkedin'  => ['LinkedIn', '#^https://(www\.)?linkedin\.com/#'],
    ];

    /** Profiles from "visitenkarte.profile" ({network: url}), valid entries only. */
    public static function profile(): array
    {
        $roh = Config::get('visitenkarte.profile', []);
        $liste = [];
        foreach (self::NETZE as $netz => [$name, $muster]) {
            $url = is_array($roh) ? trim((string) ($roh[$netz] ?? '')) : '';
            if ($url !== '' && preg_match($muster, $url) === 1) {
                $liste[] = ['netz' => $netz, 'name' => $name, 'url' => $url];
            }
        }
        return $liste;
    }

    /** Line icon (SVG, inline -- nothing loaded from foreign servers). */
    public static function profilSymbol(string $netz): string
    {
        $pfade = [
            // Strava: the stylized double peak
            'strava'    => '<path d="M10 3l-6 12h4l2-4 2 4h4z"/><path d="M14 15l2 4 2-4"/>',
            'instagram' => '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><path d="M17.5 6.5h.01"/>',
            'github'    => '<path d="M9 19c-4 1.5-4-2-6-2.5M15 21v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 0 0-1.3-3.2 4.2 4.2 0 0 0-.1-3.2s-1.1-.3-3.5 1.3a12 12 0 0 0-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 0 0-.1 3.2A4.6 4.6 0 0 0 4 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21"/>',
            'linkedin'  => '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M8 10v7M8 7h.01M12 17v-4a2 2 0 0 1 4 0v4M12 10v7"/>',
        ];
        return '<svg viewBox="0 0 24 24" aria-hidden="true">' . ($pfade[$netz] ?? '') . '</svg>';
    }

    /** Is any contact data set at all? (otherwise building blocks show a hint) */
    public static function eingerichtet(): bool
    {
        $d = self::daten();
        return $d['name'] !== '' || $d['firma'] !== '';
    }

    /** Single-line address, e.g. "Musterweg 1, 12345 Musterstadt". */
    public static function anschrift(): string
    {
        $d = self::daten();
        $ortZeile = trim($d['plz'] . ' ' . $d['ort']);
        return implode(', ', array_filter([$d['strasse'], $ortZeile, $d['land']], fn ($t) => $t !== ''));
    }

    /** Search term for maps: own value ("karte_suche") or the address. */
    public static function kartenSuche(): string
    {
        $d = self::daten();
        return $d['karte_suche'] !== '' ? $d['karte_suche'] : self::anschrift();
    }

    /** Link "Route planen" (opens Google Maps in a new tab; only the click loads anything). */
    public static function routenLink(): string
    {
        return 'https://www.google.com/maps/dir/?api=1&destination=' . rawurlencode(self::kartenSuche());
    }

    /** Address of the map frame (embedding without API key). */
    public static function kartenRahmen(): string
    {
        return 'https://www.google.com/maps?output=embed&q=' . rawurlencode(self::kartenSuche());
    }

    /** Phone number for tel: links (digits and leading + only). */
    public static function telLink(string $nummer): string
    {
        $rein = preg_replace('/[^0-9+]/', '', $nummer) ?? '';
        return 'tel:' . ($rein !== '' && $rein[0] === '+' ? '+' . str_replace('+', '', substr($rein, 1)) : str_replace('+', '', $rein));
    }

    /**
     * vCard 3.0 (understood by all common address books).
     * Values are escaped per RFC 2426 (backslash, comma, semicolon, line break),
     * lines end with CRLF.
     */
    public static function vcard(): string
    {
        $d = self::daten();
        $esc = static fn (string $t): string => str_replace(["\\", "\n", ',', ';'], ["\\\\", '\n', '\,', '\;'], $t);
        // Split the name: last word = last name, rest = first name(s)
        $teile = preg_split('/\s+/', $d['name']) ?: [];
        $nach = count($teile) > 1 ? (string) array_pop($teile) : $d['name'];
        $vor = implode(' ', $teile);

        $z = ['BEGIN:VCARD', 'VERSION:3.0',
              'N:' . $esc($nach) . ';' . $esc($vor) . ';;;',
              'FN:' . $esc($d['name'] !== '' ? $d['name'] : $d['firma'])];
        $d['firma'] !== '' && $z[] = 'ORG:' . $esc($d['firma']);
        $d['titel'] !== '' && $z[] = 'TITLE:' . $esc($d['titel']);
        $d['email'] !== '' && $z[] = 'EMAIL;TYPE=INTERNET:' . $esc($d['email']);
        $d['telefon'] !== '' && $z[] = 'TEL;TYPE=WORK,VOICE:' . $esc($d['telefon']);
        $d['mobil'] !== '' && $z[] = 'TEL;TYPE=CELL:' . $esc($d['mobil']);
        if ($d['strasse'] !== '' || $d['ort'] !== '') {
            $z[] = 'ADR;TYPE=WORK:;;' . $esc($d['strasse']) . ';' . $esc($d['ort']) . ';;' . $esc($d['plz']) . ';' . $esc($d['land']);
        }
        $d['web'] !== '' && $z[] = 'URL:' . $esc($d['web']);
        // Profiles as additional addresses (iOS/macOS show them as profiles)
        foreach (self::profile() as $p) {
            $z[] = 'X-SOCIALPROFILE;TYPE=' . $p['netz'] . ':' . $esc($p['url']);
        }
        $z[] = 'END:VCARD';
        return implode("\r\n", $z) . "\r\n";
    }

    /** Route /kontakt.vcf: deliver the vCard as a download (404 if nothing is set). */
    public static function ausliefern(): never
    {
        if (!self::eingerichtet()) {
            View::fehler(404, 'Keine Kontaktdaten hinterlegt.');
        }
        header('Content-Disposition: attachment; filename="kontakt.vcf"');
        Http::text(self::vcard(), 200, 'text/vcard');
    }
}
