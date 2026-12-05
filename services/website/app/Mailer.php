<?php
/*
 * =============================================================================
 * Mailer -- notification to customers via PHP mail() (ADR-0108)
 * =============================================================================
 * Purpose: sends status links (order created, finished, failed).
 *          Text only, no HTML, no attachments -- the result itself sits
 *          behind the link with access token. At most
 *          "Versand fehlgeschlagen" is logged, without address.
 * Requires: the webspace's sendmail (mail()); locally without sendmail sending
 *          fails, the flow continues anyway (the link is on the
 *          status page).
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class Mailer
{
    public static function senden(string $an, string $betreff, string $text): bool
    {
        if (!filter_var($an, FILTER_VALIDATE_EMAIL)) {
            return false;
        }
        $absender = (string) Config::get('mail_absender', '');
        $kopf = [
            'MIME-Version: 1.0',
            'Content-Type: text/plain; charset=UTF-8',
            'Content-Transfer-Encoding: 8bit',
            'Auto-Submitted: auto-generated',
        ];
        if (filter_var($absender, FILTER_VALIDATE_EMAIL)) {
            $kopf[] = 'From: ' . mb_encode_mimeheader((string) Config::get('site_name'), 'UTF-8') . ' <' . $absender . '>';
        }
        $text .= "\n\n-- \nTESTBETRIEB – kein echtes Angebot, keine echte Zahlung.\n"
            . 'Alle Daten werden spätestens nach ' . (int) Config::get('aufbewahrung_tage', 7) . " Tagen gelöscht.\n";
        $ok = @mail($an, mb_encode_mimeheader('[Test] ' . $betreff, 'UTF-8'), $text, implode("\r\n", $kopf));
        if (!$ok) {
            protokoll('Mailversand fehlgeschlagen (' . $betreff . ')');
        }
        return $ok;
    }

    /** Link to an order's status page (with access token). */
    public static function statusLink(string $id, string $token): string
    {
        return Http::basisUrl() . 'auftrag/' . $id . '?t=' . $token;
    }
}
