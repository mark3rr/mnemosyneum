<?php
/*
 * =============================================================================
 * Payment -- payment in test mode: simulation or PayPal SANDBOX (ADR-0108)
 * =============================================================================
 * Modes (config: zahlung.modus):
 *   simulation  button "Testzahlung" marks the order as paid -- so the
 *               whole flow is testable end to end without a PayPal account.
 *   sandbox     PayPal buttons (JS SDK) with sandbox client ID. Amount and
 *               order reference are set exclusively by the server (create
 *               order); an order is only paid after a server-side
 *               capture with verification of status, amount, currency and custom_id.
 *               Optionally also a webhook with signature verification via PayPal's
 *               verify-webhook-signature API.
 *
 * There is deliberately NO live mode: the API address is fixed to the sandbox.
 * Real money is only conceivable after a legal review and a dedicated ADR.
 * HTTP without the curl extension (file_get_contents + stream context), because not
 * every webspace has curl enabled.
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class Payment
{
    private const API = 'https://api-m.sandbox.paypal.com';   // fixed: sandbox only

    public static function modus(): string
    {
        $modus = (string) Config::get('zahlung.modus', 'simulation');
        // Sandbox only if credentials are complete -- otherwise simulation
        if ($modus === 'sandbox' && (Config::get('zahlung.paypal_client_id') === '' || Config::get('zahlung.paypal_secret') === '')) {
            return 'simulation';
        }
        return $modus;
    }

    // --- PayPal REST calls ---------------------------------------------------

    /** HTTP call to the sandbox API; returns [status, json]. */
    private static function anfrage(string $methode, string $pfad, array $kopf, string $rumpf): array
    {
        $kontext = stream_context_create(['http' => [
            'method'        => $methode,
            'header'        => implode("\r\n", $kopf),
            'content'       => $rumpf,
            'timeout'       => 20,
            'ignore_errors' => true,          // also read 4xx responses (error message from PayPal)
        ], 'ssl' => ['verify_peer' => true, 'verify_peer_name' => true]]);
        $antwort = @file_get_contents(self::API . $pfad, false, $kontext);
        $status = 0;
        foreach ($http_response_header ?? [] as $zeile) {
            if (preg_match('#^HTTP/\S+\s+(\d{3})#', $zeile, $m)) {
                $status = (int) $m[1];
            }
        }
        $json = json_decode((string) $antwort, true);
        return [$status, is_array($json) ? $json : []];
    }

    private static function zugangsToken(): string
    {
        $basic = base64_encode(Config::get('zahlung.paypal_client_id') . ':' . Config::get('zahlung.paypal_secret'));
        [$status, $json] = self::anfrage('POST', '/v1/oauth2/token',
            ["Authorization: Basic $basic", 'Content-Type: application/x-www-form-urlencoded'],
            'grant_type=client_credentials');
        if ($status !== 200 || empty($json['access_token'])) {
            throw new RuntimeException("PayPal-Anmeldung fehlgeschlagen (HTTP $status)");
        }
        return (string) $json['access_token'];
    }

    private static function api(string $methode, string $pfad, array $daten): array
    {
        return self::anfrage($methode, $pfad, [
            'Authorization: Bearer ' . self::zugangsToken(),
            'Content-Type: application/json',
            'PayPal-Request-Id: ' . bin2hex(random_bytes(12)),
        ], $daten ? json_encode($daten) : '{}');
    }

    private static function betrag(int $cent): string
    {
        return number_format($cent / 100, 2, '.', '');
    }

    /** Create a PayPal order for an order; the amount comes only from the server. */
    public static function orderAnlegen(array $auftrag): string
    {
        [$status, $json] = self::api('POST', '/v2/checkout/orders', [
            'intent' => 'CAPTURE',
            'purchase_units' => [[
                'reference_id' => $auftrag['id'],
                'custom_id'    => $auftrag['id'],
                'description'  => 'TESTBETRIEB: ' . (Orders::ARTEN[$auftrag['art']] ?? 'Auftrag'),
                'amount'       => ['currency_code' => (string) Config::get('preise.waehrung', 'EUR'),
                                   'value' => self::betrag((int) $auftrag['preis_cent'])],
            ]],
        ]);
        if (!in_array($status, [200, 201], true) || empty($json['id'])) {
            throw new RuntimeException("PayPal-Order konnte nicht angelegt werden (HTTP $status)");
        }
        Orders::aendern($auftrag['id'], static function (array $a) use ($json): array {
            $a['zahlung']['paypal_order'] = (string) $json['id'];
            return $a;
        });
        return (string) $json['id'];
    }

    /**
     * Complete the payment server-side and verify it strictly.
     * Only when PayPal reports COMPLETED AND amount/currency/order reference match
     * is the order considered paid.
     */
    public static function orderAbschliessen(array $auftrag): bool
    {
        $ppOrder = (string) ($auftrag['zahlung']['paypal_order'] ?? '');
        if (preg_match('/^[A-Z0-9]{10,30}$/', $ppOrder) !== 1) {
            return false;
        }
        [$status, $json] = self::api('POST', '/v2/checkout/orders/' . $ppOrder . '/capture', []);
        if (!in_array($status, [200, 201], true) || ($json['status'] ?? '') !== 'COMPLETED') {
            return false;
        }
        $einheit = $json['purchase_units'][0] ?? [];
        $capture = $einheit['payments']['captures'][0] ?? [];
        return self::capturePasst($auftrag, $capture, (string) ($einheit['reference_id'] ?? ''))
            && Orders::alsBezahlt($auftrag['id'], 'sandbox', (string) ($capture['id'] ?? $ppOrder)) !== null;
    }

    private static function capturePasst(array $auftrag, array $capture, string $bezug): bool
    {
        return ($capture['status'] ?? '') === 'COMPLETED'
            && ($capture['amount']['value'] ?? '') === self::betrag((int) $auftrag['preis_cent'])
            && ($capture['amount']['currency_code'] ?? '') === Config::get('preise.waehrung', 'EUR')
            && (($capture['custom_id'] ?? $bezug) === $auftrag['id'] || $bezug === $auftrag['id']);
    }

    /**
     * Webhook PAYMENT.CAPTURE.COMPLETED: have PayPal verify the signature, then
     * treat like a capture. Without a configured webhook ID nothing is accepted.
     */
    public static function webhook(string $rohRumpf): bool
    {
        $webhookId = (string) Config::get('zahlung.paypal_webhook_id', '');
        if ($webhookId === '' || self::modus() !== 'sandbox') {
            return false;
        }
        $kopf = static fn (string $n) => (string) ($_SERVER['HTTP_' . strtoupper(str_replace('-', '_', $n))] ?? '');
        $ereignis = json_decode($rohRumpf, true);
        if (!is_array($ereignis)) {
            return false;
        }
        [$status, $json] = self::api('POST', '/v1/notifications/verify-webhook-signature', [
            'auth_algo'         => $kopf('PAYPAL-AUTH-ALGO'),
            'cert_url'          => $kopf('PAYPAL-CERT-URL'),
            'transmission_id'   => $kopf('PAYPAL-TRANSMISSION-ID'),
            'transmission_sig'  => $kopf('PAYPAL-TRANSMISSION-SIG'),
            'transmission_time' => $kopf('PAYPAL-TRANSMISSION-TIME'),
            'webhook_id'        => $webhookId,
            'webhook_event'     => $ereignis,
        ]);
        if ($status !== 200 || ($json['verification_status'] ?? '') !== 'SUCCESS') {
            return false;
        }
        if (($ereignis['event_type'] ?? '') !== 'PAYMENT.CAPTURE.COMPLETED') {
            return true;                            // valid, but meaningless for us
        }
        $capture = (array) ($ereignis['resource'] ?? []);
        $auftrag = Orders::laden((string) ($capture['custom_id'] ?? ''));
        return $auftrag !== null && self::capturePasst($auftrag, $capture, '')
            && Orders::alsBezahlt($auftrag['id'], 'sandbox', (string) ($capture['id'] ?? '')) !== null;
    }
}
