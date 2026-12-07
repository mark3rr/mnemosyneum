<?php
/*
 * =============================================================================
 * Mnemosyneum website -- example configuration (ADR-0109)
 * =============================================================================
 * Normally do NOT create by hand: scripts/dienst/website.py generates
 * config/config.php on deploy from config/mnemo/service-webspace.json
 * (not in Git). This file only shows which values exist.
 * config.php is blocked via .htaccess -- and because it is PHP, it would output
 * nothing even when fetched directly.
 * =============================================================================
 */
defined('MNEMO_CMS') || exit;

return [
    'site_name'           => 'Mnemosyneum Dienste',
    'testmodus'           => true,
    // pbkdf2_sha256$<iterations>$<salt-base64>$<hash-base64>  (website.py admin-passwort)
    'admin_passwort_hash' => '',
    // Optional (ADR-0171): secret path of the admin area instead of /admin, e.g.
    // 'k7x2m9q4w8'. 4-64 characters a-z, 0-9, hyphen; invalid or empty = 'admin'.
    'admin_pfad'          => '',
    // SHA-256 (hex) of the worker token the server uses to fetch orders
    'worker_token_hash'   => '',
    // Random value, signs form tokens
    'geheimnis'           => '',
    'basis_url'           => 'https://example.org/dienst-xxxxxxxxxxxx/',
    'mail_absender'       => 'noreply@example.org',
    'aufbewahrung_tage'   => 7,
    'max_upload_mb'       => 60,
    'max_minuten'         => 90,
    'preise'              => ['transkription_pro_minute' => 20, 'transkription_minimum' => 100,
                              'wissenssammlung' => 990, 'waehrung' => 'EUR'],
    // PayPal exclusively sandbox; without credentials automatically "simulation"
    'zahlung'             => ['modus' => 'simulation', 'paypal_client_id' => '', 'paypal_secret' => '',
                              'paypal_webhook_id' => ''],
    // Web business card (building blocks [[visitenkarte]] and [[karte]], route /kontakt.vcf).
    // Leave empty if the instance shows no business card. "karte_suche" is
    // optional (otherwise the address is searched). Templates: vorlagen/visitenkarte/
    'visitenkarte'        => ['name' => '', 'titel' => '', 'firma' => '', 'email' => '', 'telefon' => '',
                              'mobil' => '', 'strasse' => '', 'plz' => '', 'ort' => '', 'land' => '',
                              'web' => '', 'karte_suche' => ''],
];
