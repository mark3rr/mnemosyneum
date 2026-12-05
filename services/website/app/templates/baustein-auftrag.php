<?php
/*
 * Building block [[auftrag art="..."]] (ADR-0108): order form.
 * - Transcription: file + length in minutes. assets/auftrag.js reads the length
 *   from the file (audio element, without upload) and shows the price; the field
 *   stays editable in case the browser can't determine the length.
 * - Knowledge collection: keyword/question (5-300 characters).
 * Protection: signed form token (ft, without cookie), honeypot field "website",
 * mandatory confirmation of test mode and privacy notice.
 * Variables: $art, $token, $maxMb, $maxMin
 */
defined('MNEMO_CMS') || exit;
$istTranskription = $art === 'transkription';
?>
<form class="karte auftrag" method="post" action="<?= e(url('auftrag/neu')) ?>"
      <?= $istTranskription ? 'enctype="multipart/form-data"' : '' ?>
      data-preis-minute="<?= (int) Config::get('preise.transkription_pro_minute') ?>"
      data-preis-minimum="<?= (int) Config::get('preise.transkription_minimum') ?>"
      data-max-mb="<?= (int) $maxMb ?>" data-max-minuten="<?= (int) $maxMin ?>">
  <input type="hidden" name="art" value="<?= e($art) ?>">
  <input type="hidden" name="ft" value="<?= e($token) ?>">
  <!-- Honeypot: invisible to humans, bots fill it in -->
  <div class="hp" aria-hidden="true"><label>Website <input type="text" name="website" tabindex="-1" autocomplete="off"></label></div>

  <?php if ($istTranskription): ?>
    <label for="datei">Audio- oder Videodatei (höchstens <?= (int) $maxMb ?> MB, <?= (int) $maxMin ?> Minuten)</label>
    <input type="file" id="datei" name="datei" required
           accept="audio/*,video/*,<?= e(implode(',', array_map(static fn ($x) => '.' . $x, Orders::ENDUNGEN))) ?>">
    <label for="minuten">Länge in Minuten</label>
    <input type="number" id="minuten" name="minuten" min="0.1" max="<?= (int) $maxMin ?>" step="0.1" required inputmode="decimal">
    <p class="klein" id="dauer-hinweis">Wird nach der Dateiauswahl automatisch ermittelt, wenn Ihr Browser das kann.</p>
  <?php else: ?>
    <label for="frage">Stichwort oder Frage</label>
    <textarea id="frage" name="frage" required minlength="5" maxlength="300" rows="3"
              placeholder="z. B. Wie funktioniert eine Wärmepumpe im Altbau?"></textarea>
  <?php endif; ?>

  <label for="sprache">Sprache</label>
  <select id="sprache" name="sprache">
    <option value="auto"><?= $istTranskription ? 'automatisch erkennen' : 'Deutsch und Englisch' ?></option>
    <option value="de">Deutsch</option>
    <option value="en">Englisch</option>
  </select>

  <label for="email">E-Mail für den Ergebnis-Link</label>
  <input type="email" id="email" name="email" required maxlength="200" autocomplete="email">

  <div class="preisvorschau" aria-live="polite">
    Preis (Test): <output id="preis"><?= $istTranskription ? '–' : e(preis(Orders::preisWissenssammlung())) ?></output>
  </div>

  <label class="haken"><input type="checkbox" name="test_ok" value="1" required>
    Mir ist klar: <strong>Testbetrieb</strong>, kein echtes Angebot, keine echte Zahlung.</label>
  <label class="haken"><input type="checkbox" name="datenschutz_ok" value="1" required>
    Ich habe den <a href="<?= e(url('datenschutz')) ?>">Datenschutzhinweis</a> gelesen. Alles wird spätestens nach
    <?= (int) Config::get('aufbewahrung_tage', 7) ?> Tagen gelöscht.</label>

  <button type="submit" class="btn">Auftrag anlegen (Test)</button>
</form>
