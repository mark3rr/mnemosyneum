<?php
/*
 * Order overview for the operator (ADR-0108): deliberately WITHOUT customer data --
 * no email, no question, no file. Only ID, type, status, dates.
 * Variables: $auftraege
 */
defined('MNEMO_CMS') || exit;
?>
<p><a href="<?= e(url('admin')) ?>">← Übersicht</a></p>
<section class="karte">
  <p class="klein">Aufträge werden automatisch gelöscht: unbezahlt nach 24 Stunden, sonst spätestens nach
    <?= (int) Config::get('aufbewahrung_tage', 7) ?> Tagen. Kundendaten werden hier absichtlich nicht angezeigt.</p>
  <div class="tabelle"><table>
    <thead><tr><th scope="col">Auftrag</th><th scope="col">Art</th><th scope="col">Status</th><th scope="col">Angelegt</th><th scope="col">Löschung</th></tr></thead>
    <tbody>
    <?php foreach ($auftraege as $a): ?>
      <tr>
        <td><code><?= e(substr($a['id'], 0, 6)) ?>…</code></td>
        <td><?= e(Orders::ARTEN[$a['art']] ?? $a['art']) ?></td>
        <td><?= e(Orders::STATUS_TEXT[$a['status']] ?? $a['status']) ?></td>
        <td><?= e(datum((int) $a['erstellt'])) ?></td>
        <td><?= e(datum((int) $a['loeschen_ab'], false)) ?></td>
      </tr>
    <?php endforeach; ?>
    <?php if (!$auftraege): ?>
      <tr><td colspan="5">Keine Aufträge.</td></tr>
    <?php endif; ?>
    </tbody>
  </table></div>
</section>
