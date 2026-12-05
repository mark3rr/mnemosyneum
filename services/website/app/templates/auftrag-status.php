<?php
/*
 * Status page of an order (ADR-0108) -- reachable only with access token.
 * Shows payment (simulation or PayPal sandbox), processing state, result
 * and the button for immediate deletion. assets/status.js reloads the page
 * while processing; assets/zahlung.js controls the PayPal buttons.
 * Variables: $a (order), $t (token), $modus, $formToken, $hatErgebnis
 */
defined('MNEMO_CMS') || exit;
$basis = 'auftrag/' . $a['id'];
$klasse = ['zahlung_offen' => 'warte', 'bezahlt' => 'lauf', 'in_arbeit' => 'lauf', 'fertig' => 'ok', 'fehler' => 'err'][$a['status']] ?? '';
?>
<section class="karte status" data-status="<?= e($a['status']) ?>">
  <div class="kopfzeile">
    <h2><?= e(Orders::ARTEN[$a['art']] ?? $a['art']) ?></h2>
    <span class="pill <?= e($klasse) ?>"><?= e(Orders::STATUS_TEXT[$a['status']] ?? $a['status']) ?></span>
  </div>
  <dl class="daten">
    <dt>Auftrag</dt><dd><code><?= e(substr($a['id'], 0, 6)) ?>…</code></dd>
    <dt>Preis (Test)</dt><dd><?= e(preis((int) $a['preis_cent'])) ?></dd>
    <?php if ($a['art'] === 'transkription'): ?>
      <dt>Länge</dt><dd><?= e(number_format((float) $a['minuten'], 1, ',', '.')) ?> Minuten</dd>
    <?php else: ?>
      <dt>Frage</dt><dd><?= e($a['frage']) ?></dd>
    <?php endif; ?>
    <dt>Angelegt</dt><dd><?= e(datum((int) $a['erstellt'])) ?></dd>
    <dt>Wird gelöscht</dt><dd>spätestens <?= e(datum((int) $a['loeschen_ab'], false)) ?></dd>
  </dl>
</section>

<?php if ($a['status'] === 'zahlung_offen'): ?>
  <section class="karte">
    <h2>Bezahlen (Testbetrieb)</h2>
    <?php if ($modus === 'sandbox'): ?>
      <p>Bezahlung über die <strong>PayPal-Sandbox</strong> – nur mit Sandbox-Testkonten möglich, es fließt kein echtes Geld.</p>
      <div id="paypal-knoepfe" data-erstellen="<?= e(url($basis . '/paypal/erstellen')) ?>"
           data-abschliessen="<?= e(url($basis . '/paypal/abschliessen')) ?>" data-token="<?= e($t) ?>"
           data-ziel="<?= e(url($basis . '?t=' . $t)) ?>"></div>
      <p class="klein" id="paypal-meldung" aria-live="polite"></p>
    <?php else: ?>
      <p>Simulierte Zahlung: Der Knopf markiert den Auftrag als bezahlt, ohne dass Geld fließt.</p>
      <form method="post" action="<?= e(url($basis . '/testzahlung')) ?>">
        <input type="hidden" name="t" value="<?= e($t) ?>">
        <input type="hidden" name="ft" value="<?= e($formToken) ?>">
        <button type="submit" class="btn">Testzahlung (simuliert)</button>
      </form>
    <?php endif; ?>
  </section>
<?php elseif (in_array($a['status'], ['bezahlt', 'in_arbeit'], true)): ?>
  <section class="karte">
    <p>Danke! Der Auftrag wird automatisch bearbeitet. Sobald das Ergebnis vorliegt, kommt eine E-Mail –
    diese Seite aktualisiert sich außerdem von selbst.</p>
  </section>
<?php elseif ($a['status'] === 'fertig' && $hatErgebnis): ?>
  <section class="karte">
    <h2>Ergebnis</h2>
    <p class="knoepfe">
      <a class="btn" href="<?= e(url($basis . '/ansehen?t=' . $t)) ?>">Im Browser ansehen</a>
      <a class="btn zweit" href="<?= e(url($basis . '/download?t=' . $t)) ?>">Herunterladen</a>
    </p>
    <p class="klein">Automatisch erstellt – ohne Gewähr. Die hochgeladene Datei ist bereits gelöscht.</p>
  </section>
<?php elseif ($a['status'] === 'fehler'): ?>
  <section class="karte">
    <p>Bei der Bearbeitung ist ein Fehler aufgetreten. Im Testbetrieb wird nichts berechnet.</p>
  </section>
<?php endif; ?>

<section class="karte">
  <h2>Daten sofort löschen</h2>
  <p>Löscht den Auftrag mit allen Dateien unwiderruflich.</p>
  <form method="post" action="<?= e(url($basis . '/loeschen')) ?>" data-bestaetigen="Auftrag und alle Dateien jetzt löschen?">
    <input type="hidden" name="t" value="<?= e($t) ?>">
    <input type="hidden" name="ft" value="<?= e($formToken) ?>">
    <button type="submit" class="btn gefahr">Jetzt löschen</button>
  </form>
</section>
