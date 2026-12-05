<?php
/*
 * Building block [[preise]] (ADR-0108): price table directly from config/config.php --
 * so page, form and billing always match.
 */
defined('MNEMO_CMS') || exit;
?>
<div class="tabelle">
<table class="preise">
  <caption class="sr-only">Preise im Testbetrieb</caption>
  <thead><tr><th scope="col">Angebot</th><th scope="col">Preis (Test)</th><th scope="col">Hinweis</th></tr></thead>
  <tbody>
    <tr>
      <th scope="row">Transkription</th>
      <td class="al-r"><?= e(preis((int) Config::get('preise.transkription_pro_minute'))) ?> / Minute</td>
      <td>mindestens <?= e(preis((int) Config::get('preise.transkription_minimum'))) ?>, höchstens <?= (int) Config::get('max_minuten') ?> Minuten je Datei</td>
    </tr>
    <tr>
      <th scope="row">Wissenssammlung</th>
      <td class="al-r"><?= e(preis((int) Config::get('preise.wissenssammlung'))) ?></td>
      <td>je Stichwort oder Frage, Bericht mit Quellen</td>
    </tr>
  </tbody>
</table>
</div>
<p class="klein">Testbetrieb: Es wird kein echtes Geld bewegt. Angezeigte Preise dienen nur dem Ablauftest.</p>
