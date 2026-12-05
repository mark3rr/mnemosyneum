<?php
/*
 * =============================================================================
 * Admin -- small administration area under /admin (ADR-0109)
 * =============================================================================
 * Functions: login (password hash from config/config.php), create/edit/delete
 * pages with live preview, upload images, noindex switch,
 * order overview without customer data (status and dates, no emails).
 *
 * Protection: hardened session + CSRF token on every change (Security),
 * login lockout after failed attempts, page names only [a-z0-9-] (Pages),
 * images: type via finfo + getimagesize, the server assigns the extension, random name.
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class Admin
{
    private const BILD_TYPEN = ['image/jpeg' => 'jpg', 'image/png' => 'png', 'image/webp' => 'webp', 'image/gif' => 'gif'];
    private const BILD_MAX_BYTES = 5 * 1048576;

    public static function behandeln(array $teile): never
    {
        Security::sitzungStarten();
        $aktion = $teile[1] ?? '';
        $post = Http::methode() === 'POST';

        if ($aktion === 'login' && $post) {
            self::login();
        }
        if (!Security::istAngemeldet()) {
            self::seite('Anmelden', View::render('admin/login', ['gesperrt' => Security::loginGesperrt()]));
        }
        // From here on: logged in. Every change needs the session CSRF token.
        if ($post && !Security::csrfPruefen($_POST['csrf'] ?? (Http::jsonRumpf()['csrf'] ?? null))) {
            View::fehler(400, 'Sicherheitsprüfung fehlgeschlagen (Formular abgelaufen). Bitte die Seite neu laden.');
        }
        match (true) {
            $aktion === ''                         => self::uebersicht(),
            $aktion === 'abmelden' && $post        => self::abmelden(),
            $aktion === 'seite' && isset($teile[2]) => $post ? self::seiteSpeichern($teile[2]) : self::bearbeiten($teile[2]),
            $aktion === 'neu' && $post             => self::neu(),
            $aktion === 'loeschen' && $post        => self::seiteLoeschen(),
            $aktion === 'vorschau' && $post        => self::vorschau(),
            $aktion === 'medien'                   => $post ? self::bildHochladen() : self::medien(),
            $aktion === 'medien-loeschen' && $post => self::bildLoeschen(),
            $aktion === 'einstellungen' && $post   => self::einstellungen(),
            $aktion === 'website'                  => $post ? self::websiteSpeichern() : self::website(),
            $aktion === 'passwort' && $post        => self::passwortAendern(),
            $aktion === 'auftraege'                => self::auftraege(),
            default                                => View::fehler(404, 'Unbekannte Admin-Seite.'),
        };
    }

    /** Admin pages use the same layout, with admin script and their own header. */
    private static function seite(string $titel, string $html, bool $editor = false): never
    {
        // ADR-0145: the WYSIWYG editor (vendored, assets/vendor/toastui) only where pages are edited.
        $skripte = $editor ? ['vendor/toastui/toastui-editor-all.min.js', 'admin.js'] : ['admin.js'];
        $stile = $editor ? ['vendor/toastui/toastui-editor.css'] : [];
        View::seite('Admin · ' . $titel, $html, ['skripte' => $skripte, 'stile' => $stile, 'admin' => true, 'editor' => $editor]);
    }

    // --- Login ---------------------------------------------------------------

    private static function login(): never
    {
        if (Security::loginGesperrt()) {
            self::seite('Anmelden', View::render('admin/login', ['gesperrt' => true]));
        }
        if (Security::passwortPruefen((string) ($_POST['passwort'] ?? ''), (string) Config::get('admin_passwort_hash', ''))) {
            Security::anmelden();
            Http::umleiten(url('admin'));
        }
        Security::loginFehlschlag();
        usleep(random_int(300000, 700000));    // make timing attacks harder
        self::seite('Anmelden', View::render('admin/login', ['gesperrt' => Security::loginGesperrt(), 'fehler' => true]));
    }

    private static function abmelden(): never
    {
        Security::abmelden();
        Http::umleiten(url());
    }

    // --- Pages ---------------------------------------------------------------

    private static function uebersicht(): never
    {
        self::seite('Übersicht', View::render('admin/uebersicht', [
            'seiten'  => Pages::alle(),
            'csrf'    => Security::csrfToken(),
            'noindex' => (bool) Config::laufzeit('noindex'),
            'anzahlAuftraege' => count(Orders::alle()),
            'meldung' => (string) ($_GET['ok'] ?? ''),
        ]));
    }

    private static function bearbeiten(string $slug): never
    {
        $seite = Pages::laden($slug);
        if ($seite === null) {
            View::fehler(404, 'Seite nicht gefunden.');
        }
        self::seite('Seite bearbeiten', View::render('admin/bearbeiten', ['seite' => $seite, 'csrf' => Security::csrfToken()]), true);
    }

    private static function metaAusFormular(): array
    {
        $meta = [];
        foreach (FrontMatter::FELDER as $feld => $standard) {
            $wert = $_POST[$feld] ?? $standard;
            $meta[$feld] = is_bool($standard) ? !empty($_POST[$feld]) : (is_int($standard) ? (int) $wert : mb_substr(trim((string) $wert), 0, 200));
        }
        if (!in_array($meta['vorlage'], FrontMatter::VORLAGEN, true)) {
            $meta['vorlage'] = 'seite';
        }
        return $meta;
    }

    private static function seiteSpeichern(string $slug): never
    {
        if (Pages::laden($slug) === null) {
            View::fehler(404, 'Seite nicht gefunden.');
        }
        $inhalt = mb_substr((string) ($_POST['inhalt'] ?? ''), 0, 200000);
        if (!Pages::speichern($slug, self::metaAusFormular(), $inhalt)) {
            View::fehler(500, 'Speichern fehlgeschlagen (Schreibrechte im Ordner content/pages?).');
        }
        Http::umleiten(url('admin/seite/' . $slug . '?gespeichert=1'));
    }

    private static function neu(): never
    {
        $slug = Markdown::slug((string) ($_POST['slug'] ?? ''));
        if (!Pages::gueltigerSlug($slug)) {
            View::fehler(400, 'Ungültiger Seitenname (nur a–z, 0–9 und Bindestrich; reservierte Namen wie „admin“ gehen nicht).');
        }
        if (Pages::laden($slug) !== null) {
            Http::umleiten(url('admin/seite/' . $slug));
        }
        $meta = FrontMatter::FELDER;
        $meta['titel'] = ucfirst(str_replace('-', ' ', $slug));
        Pages::speichern($slug, $meta, "## Überschrift\n\nText der neuen Seite.\n");
        Http::umleiten(url('admin/seite/' . $slug));
    }

    private static function seiteLoeschen(): never
    {
        $slug = (string) ($_POST['slug'] ?? '');
        if (!Pages::loeschen($slug)) {
            View::fehler(400, 'Diese Seite kann nicht gelöscht werden (die Startseite bleibt immer).');
        }
        Http::umleiten(url('admin?ok=geloescht'));
    }

    /** Live preview: renders Markdown server-side (same renderer as the real page). */
    private static function vorschau(): never
    {
        $daten = Http::jsonRumpf(400000);
        $md = new Markdown(new Shortcodes(true));
        Http::json(['html' => $md->render(mb_substr((string) ($daten['inhalt'] ?? ''), 0, 200000))]);
    }

    // --- Images --------------------------------------------------------------

    private static function medien(): never
    {
        $bilder = [];
        foreach (glob(MEDIA_DIR . '/*.{jpg,png,webp,gif}', GLOB_BRACE) ?: [] as $datei) {
            $bilder[] = ['name' => basename($datei), 'groesse' => filesize($datei), 'zeit' => filemtime($datei)];
        }
        usort($bilder, static fn ($a, $b) => $b['zeit'] <=> $a['zeit']);
        self::seite('Bilder', View::render('admin/medien', ['bilder' => $bilder, 'csrf' => Security::csrfToken()]));
    }

    private static function bildHochladen(): never
    {
        $datei = $_FILES['bild'] ?? null;
        if (!is_array($datei) || ($datei['error'] ?? 1) !== UPLOAD_ERR_OK || !is_uploaded_file($datei['tmp_name'])
            || (int) $datei['size'] > self::BILD_MAX_BYTES) {
            View::fehler(400, 'Bitte ein Bild bis 5 MB auswählen.');
        }
        $mime = (string) (new finfo(FILEINFO_MIME_TYPE))->file($datei['tmp_name']);
        if (!isset(self::BILD_TYPEN[$mime]) || @getimagesize($datei['tmp_name']) === false) {
            View::fehler(400, 'Nur JPEG, PNG, WebP oder GIF.');
        }
        // Name: cleaned original name + random part, extension by real type
        $basis = substr(Markdown::slug(pathinfo((string) $datei['name'], PATHINFO_FILENAME)) ?: 'bild', 0, 40);
        $name = $basis . '-' . bin2hex(random_bytes(3)) . '.' . self::BILD_TYPEN[$mime];
        if (!move_uploaded_file($datei['tmp_name'], MEDIA_DIR . '/' . $name)) {
            View::fehler(500, 'Speichern fehlgeschlagen (Schreibrechte im Ordner media/?).');
        }
        chmod(MEDIA_DIR . '/' . $name, 0644);
        Http::umleiten(url('admin/medien'));
    }

    private static function bildLoeschen(): never
    {
        $name = basename((string) ($_POST['name'] ?? ''));
        if (preg_match('/^[a-z0-9-]+\.(jpg|png|webp|gif)$/', $name) === 1 && is_file(MEDIA_DIR . '/' . $name)) {
            unlink(MEDIA_DIR . '/' . $name);
        }
        Http::umleiten(url('admin/medien'));
    }

    // --- Settings and orders -------------------------------------------------

    private static function einstellungen(): never
    {
        Config::laufzeitSpeichern(['noindex' => !empty($_POST['noindex'])]);
        Http::umleiten(url('admin?ok=einstellungen'));
    }

    // --- Website: name, contact, design, own password (ADR-0147) ----------------

    private static function website(string $meldung = '', bool $fehler = false): never
    {
        self::seite('Website', View::render('admin/website', [
            'csrf'    => Security::csrfToken(),
            'name'    => (string) Config::get('site_name'),
            'kontakt' => (array) Config::get('visitenkarte', []),
            'design'  => Design::werte(),
            'flyer'   => Config::get('design.thema') === 'flyer',
            'meldung' => $meldung !== '' ? $meldung : ((string) ($_GET['ok'] ?? '') !== '' ? 'Gespeichert.' : ''),
            'fehler'  => $fehler,
        ]));
    }

    private static function websiteSpeichern(): never
    {
        $text = static fn (string $f, int $max = 200): string => mb_substr(trim((string) ($_POST[$f] ?? '')), 0, $max);
        $kontakt = [];
        foreach (['firma', 'titel', 'name', 'strasse', 'plz', 'ort', 'telefon', 'email', 'web'] as $f) {
            $kontakt[$f] = $text('k_' . $f);
        }
        $werte = ['site_name' => $text('site_name', 80) ?: (string) Config::get('site_name'), 'visitenkarte' => $kontakt];
        if (Config::get('design.thema') === 'flyer') {
            $design = ['thema' => 'flyer'];
            foreach (['primaer', 'akzent', 'hintergrund', 'text'] as $f) {
                $v = $text('d_' . $f, 7);
                if (preg_match('/^#[0-9a-fA-F]{6}$/', $v) === 1) {
                    $design[$f] = strtolower($v);
                }
            }
            $s = $text('d_schrift', 20);
            if (isset(Design::SCHRIFTEN[$s])) {
                $design['schrift'] = $s;
            }
            $design['primaer'] ??= (string) Config::get('design.primaer');
            $werte['design'] = $design;
        }
        Config::websiteSpeichern($werte);
        Http::umleiten(url('admin/website?ok=1'));
    }

    private static function passwortAendern(): never
    {
        $alt = (string) ($_POST['alt'] ?? '');
        $neu = (string) ($_POST['neu'] ?? '');
        if (Security::loginGesperrt() || !Security::passwortPruefen($alt, (string) Config::get('admin_passwort_hash', ''))) {
            Security::loginFehlschlag();
            self::website('Das bisherige Passwort stimmt nicht.', true);
        }
        if (mb_strlen($neu) < 12 || $neu !== (string) ($_POST['neu2'] ?? '')) {
            self::website('Neues Passwort: mindestens 12 Zeichen und zweimal gleich eingeben.', true);
        }
        Config::adminPasswortSpeichern(password_hash($neu, PASSWORD_DEFAULT));
        Security::anmelden();                      // new session id after the change
        self::website('Passwort geändert.');
    }

    private static function auftraege(): never
    {
        Orders::bereinigen();
        self::seite('Aufträge', View::render('admin/auftraege', ['auftraege' => Orders::alle()]));
    }
}
