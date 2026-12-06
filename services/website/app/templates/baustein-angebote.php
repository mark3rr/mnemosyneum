<?php
/* Building block [[angebote]] (ADR-0108): the two offers as cards (home page). */
defined('MNEMO_CMS') || exit;
?>
<div class="grid">
  <a class="card rise" href="<?= e(url('transkription')) ?>">
    <svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>
    <b>Transkription</b>
    <span>Audio oder Video hochladen, Text mit Zeitmarken zurückbekommen. <?= e(preis((int) Config::get('preise.transkription_pro_minute'))) ?> pro Minute (Test).</span>
  </a>
  <a class="card rise" href="<?= e(url('wissenssammlung')) ?>">
    <svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5M8.5 11h5M11 8.5v5"/></svg>
    <b>Wissenssammlung</b>
    <span>Stichwort oder Frage eingeben, Bericht mit Zusammenfassung und Quellen erhalten. <?= e(preis((int) Config::get('preise.wissenssammlung'))) ?> (Test).</span>
  </a>
</div>
