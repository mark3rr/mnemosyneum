<?php
/*
 * Building block [[karte]] (ADR-0109): two-click map.
 * NOTHING is loaded from Google beforehand: the frame is only created when someone
 * clicks "Karte laden" (assets/mnemo.js, section 8). Without JavaScript
 * a normal link to Google Maps remains. The privacy policy must mention the
 * map (template vorlagen/visitenkarte/datenschutz.md).
 */
defined('MNEMO_CMS') || exit;

if (Visitenkarte::kartenSuche() === ''): ?>
<aside class="hinweis warnung" role="note">Baustein Karte: keine Anschrift hinterlegt.</aside>
<?php return; endif; ?>
<div class="karte karte-zweiklick" data-karte-src="<?= e(Visitenkarte::kartenRahmen()) ?>">
  <p><strong>Karte</strong> – <?= e(Visitenkarte::kartenSuche()) ?></p>
  <p class="klein">Zum Schutz Ihrer Daten wird die Karte von Google Maps erst nach Ihrem Klick geladen.
    Dabei werden Daten (u. a. Ihre IP-Adresse) an Google übertragen. Details in der
    <a href="<?= e(url('datenschutz')) ?>">Datenschutzerklärung</a>.</p>
  <p>
    <button type="button" class="btn" data-karte-laden hidden>Karte laden</button>
    <!-- Only without JavaScript (the "Karte laden" button doesn't work then): link as fallback -->
    <noscript><a class="btn zweit" href="<?= e(Visitenkarte::routenLink()) ?>" target="_blank" rel="noopener noreferrer">In Google Maps öffnen ↗</a></noscript>
  </p>
</div>
