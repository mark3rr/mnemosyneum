<?php
/*
 * =============================================================================
 * Orders -- store, check and delete test service orders (ADR-0108)
 * =============================================================================
 * Storage: data/auftraege/<id>/auftrag.json  (+ eingabe.<ext>, ergebnis.<ext>)
 *          data/ is blocked via .htaccess and never goes into Git/the package.
 *
 * Data minimization (requirement ADR-0108, "isolate third-party data strictly"):
 *   - no original file name, no IP, no name -- only the email (for the link),
 *     and it is deleted as soon as the completion mail has been sent;
 *   - the raw file is deleted as soon as the result is available;
 *   - unpaid orders after 24 h, everything else at the latest after
 *     "aufbewahrung_tage" (default 7) deleted completely -- the cleanup runs
 *     on page views (at most every 15 min) and on every server fetch.
 *
 * Status:  zahlung_offen -> bezahlt -> in_arbeit -> fertig | fehler
 * ADR:     ADR-0108
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class Orders
{
    /** Offers: display name and short description. */
    public const ARTEN = [
        'transkription'   => 'Transkription',
        'wissenssammlung' => 'Wissenssammlung',
    ];

    public const STATUS_TEXT = [
        'zahlung_offen' => 'Wartet auf Zahlung',
        'bezahlt'       => 'Bezahlt – wartet auf Bearbeitung',
        'in_arbeit'     => 'In Bearbeitung',
        'fertig'        => 'Fertig',
        'fehler'        => 'Fehlgeschlagen',
    ];

    /** Allowed file extensions for transcriptions (the MIME type is checked as well). */
    public const ENDUNGEN = ['mp3', 'm4a', 'wav', 'ogg', 'oga', 'opus', 'flac', 'aac', 'mp4', 'm4v', 'mov', 'webm', 'mkv'];

    private const UNBEZAHLT_MAX_S = 86400;       // unpaid orders: delete after 24 h
    private const BEREINIGUNG_ALLE_S = 900;      // cleanup at most every 15 min
    private const IN_ARBEIT_NEU_S = 21600;       // release stuck processing again after 6 h

    // --- Paths and identifiers -----------------------------------------------

    private static function ordner(): string
    {
        $o = DATA_DIR . '/auftraege';
        if (!is_dir($o)) {
            mkdir($o, 0700, true);
        }
        return $o;
    }

    public static function gueltigeId(string $id): bool
    {
        return preg_match('/^[a-f0-9]{24}$/', $id) === 1;
    }

    private static function auftragsOrdner(string $id): string
    {
        if (!self::gueltigeId($id)) {
            throw new InvalidArgumentException('Ungültige Auftragskennung');
        }
        return self::ordner() . '/' . $id;
    }

    public static function dateiPfad(array $auftrag, string $feld): ?string
    {
        $name = (string) ($auftrag[$feld] ?? '');
        if (preg_match('/^(eingabe|ergebnis)\.[a-z0-9]{2,5}$/', $name) !== 1) {
            return null;
        }
        $pfad = self::auftragsOrdner($auftrag['id']) . '/' . $name;
        return is_file($pfad) ? $pfad : null;
    }

    // --- Create, load, change ------------------------------------------------

    /**
     * Create a new order. Returns [order, accessToken]. The token is in the
     * link to the customer and is stored in the (blocked) order folder,
     * because the later completion mail needs the link too.
     */
    public static function anlegen(string $art, string $email, int $preisCent, array $extra): array
    {
        $id = bin2hex(random_bytes(12));
        $token = bin2hex(random_bytes(16));
        $jetzt = time();
        $auftrag = [
            'id'          => $id,
            'art'         => $art,
            'status'      => 'zahlung_offen',
            'erstellt'    => $jetzt,
            'loeschen_ab' => $jetzt + 86400 * max(1, (int) Config::get('aufbewahrung_tage', 7)),
            'token'       => $token,
            'email'       => $email,
            'preis_cent'  => $preisCent,
            'minuten'     => (float) ($extra['minuten'] ?? 0),
            'frage'       => (string) ($extra['frage'] ?? ''),
            'sprache'     => (string) ($extra['sprache'] ?? ''),
            'eingabe'     => (string) ($extra['eingabe'] ?? ''),
            'ergebnis'    => '',
            'zahlung'     => ['modus' => (string) Config::get('zahlung.modus'), 'referenz' => ''],
            'verlauf'     => [[$jetzt, 'zahlung_offen']],
        ];
        mkdir(self::auftragsOrdner($id), 0700);
        self::schreiben($auftrag);
        return [$auftrag, $token];
    }

    public static function laden(string $id): ?array
    {
        if (!self::gueltigeId($id)) {
            return null;
        }
        $roh = @file_get_contents(self::auftragsOrdner($id) . '/auftrag.json');
        $auftrag = $roh ? json_decode($roh, true) : null;
        return is_array($auftrag) ? $auftrag : null;
    }

    private static function schreiben(array $auftrag): void
    {
        $datei = self::auftragsOrdner($auftrag['id']) . '/auftrag.json';
        $tmp = $datei . '.tmp';
        file_put_contents($tmp, json_encode($auftrag, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT), LOCK_EX);
        rename($tmp, $datei);
    }

    /**
     * Change an order under a lock (customer, PayPal webhook and server can
     * access it at the same time). $fn gets the order and returns it changed
     * -- or null for "change nothing".
     */
    public static function aendern(string $id, callable $fn): ?array
    {
        if (!self::gueltigeId($id) || !is_dir(self::auftragsOrdner($id))) {
            return null;
        }
        $sperre = fopen(self::auftragsOrdner($id) . '/.sperre', 'c');
        flock($sperre, LOCK_EX);
        try {
            $auftrag = self::laden($id);
            if ($auftrag === null) {
                return null;
            }
            $neu = $fn($auftrag);
            if (is_array($neu)) {
                if (($neu['status'] ?? '') !== $auftrag['status']) {
                    $neu['verlauf'][] = [time(), $neu['status']];
                }
                self::schreiben($neu);
                return $neu;
            }
            return $auftrag;
        } finally {
            flock($sperre, LOCK_UN);
            fclose($sperre);
        }
    }

    public static function tokenPruefen(array $auftrag, ?string $token): bool
    {
        return is_string($token) && preg_match('/^[a-f0-9]{32}$/', $token) === 1
            && hash_equals((string) ($auftrag['token'] ?? ''), $token);
    }

    /** Mark as paid (the only place -- simulation, PayPal capture and webhook call it). */
    public static function alsBezahlt(string $id, string $modus, string $referenz): ?array
    {
        return self::aendern($id, static function (array $a) use ($modus, $referenz): ?array {
            if ($a['status'] !== 'zahlung_offen') {
                return null;                          // duplicate notifications (capture + webhook) are harmless
            }
            $a['status'] = 'bezahlt';
            $a['bezahlt_am'] = time();
            $a['zahlung'] = ['modus' => $modus, 'referenz' => $referenz];
            return $a;
        });
    }

    // --- Prices --------------------------------------------------------------

    public static function preisTranskription(float $minuten): int
    {
        $proMinute = (int) Config::get('preise.transkription_pro_minute', 20);
        $minimum = (int) Config::get('preise.transkription_minimum', 100);
        return max($minimum, (int) ceil(max(1.0, $minuten)) * $proMinute);
    }

    public static function preisWissenssammlung(): int
    {
        return (int) Config::get('preise.wissenssammlung', 990);
    }

    // --- Lists for the server (worker API) and admin -------------------------

    /** @return list<array> all orders (no ordering guarantee) */
    public static function alle(): array
    {
        $liste = [];
        foreach (glob(self::ordner() . '/*', GLOB_ONLYDIR) ?: [] as $ordner) {
            $a = self::laden(basename($ordner));
            if ($a !== null) {
                $liste[] = $a;
            }
        }
        usort($liste, static fn ($x, $y) => $y['erstellt'] <=> $x['erstellt']);
        return $liste;
    }

    /** Orders the server should fetch: paid or stuck. */
    public static function abholbereit(): array
    {
        return array_values(array_filter(self::alle(), static function (array $a): bool {
            $haengt = $a['status'] === 'in_arbeit' && time() - (int) ($a['uebernommen_am'] ?? 0) > self::IN_ARBEIT_NEU_S;
            return $a['status'] === 'bezahlt' || $haengt;
        }));
    }

    // --- Deletion and cleanup ------------------------------------------------

    public static function loeschen(string $id): void
    {
        $ordner = self::auftragsOrdner($id);
        foreach (glob($ordner . '/{,.}*', GLOB_BRACE) ?: [] as $datei) {
            if (is_file($datei)) {
                unlink($datei);
            }
        }
        @rmdir($ordner);
    }

    /** Delete only the raw file (as soon as the result is available). */
    public static function eingabeLoeschen(array $auftrag): void
    {
        $pfad = self::dateiPfad($auftrag, 'eingabe');
        if ($pfad !== null) {
            unlink($pfad);
        }
    }

    /**
     * Delete expired orders. Without $erzwingen at most every 15 min
     * (timestamp file), so not every page view reads all folders.
     * @return int number of deleted orders
     */
    public static function bereinigen(bool $erzwingen = false): int
    {
        $marke = DATA_DIR . '/.letzte-bereinigung';
        if (!$erzwingen && is_file($marke) && time() - (int) filemtime($marke) < self::BEREINIGUNG_ALLE_S) {
            return 0;
        }
        @touch($marke);
        $geloescht = 0;
        foreach (self::alle() as $a) {
            $unbezahltAlt = $a['status'] === 'zahlung_offen' && time() - (int) $a['erstellt'] > self::UNBEZAHLT_MAX_S;
            if (time() > (int) $a['loeschen_ab'] || $unbezahltAlt) {
                self::loeschen($a['id']);
                $geloescht++;
            }
        }
        // Also remove leftovers without a valid auftrag.json (e.g. aborted upload)
        foreach (glob(self::ordner() . '/*', GLOB_ONLYDIR) ?: [] as $ordner) {
            if (self::gueltigeId(basename($ordner)) && !is_file($ordner . '/auftrag.json')
                && time() - (int) filemtime($ordner) > 3600) {
                self::loeschen(basename($ordner));
            }
        }
        return $geloescht;
    }
}
