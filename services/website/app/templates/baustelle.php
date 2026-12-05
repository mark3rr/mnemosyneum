<?php
/*
 * "Under construction" page in front of a site in test mode (ADR-0145, Baustelle.php).
 * Variables: $fehler, $gesperrt, $token
 * The main menu is hidden (assets/mnemo.css, body:has(.baustelle)); the footer
 * keeps Impressum and Datenschutz, which stay public in test mode.
 */
defined('MNEMO_CMS') || exit;
?>
<div class="karte schmal baustelle">
  <p>Die Website von <strong><?= e((string) Config::get('site_name')) ?></strong> wird gerade eingerichtet
    und ist bald für alle zu sehen.</p>
  <form method="post" action="<?= e(url('vorschau-anmelden')) ?>">
    <input type="hidden" name="token" value="<?= e($token) ?>">
    <?php if ($gesperrt): ?>
      <aside class="hinweis warnung" role="alert">Zu viele Fehlversuche – bitte 15 Minuten warten.</aside>
    <?php elseif ($fehler): ?>
      <aside class="hinweis warnung" role="alert">Passwort falsch.</aside>
    <?php endif; ?>
    <label for="passwort">Vorschau-Passwort</label>
    <input type="password" id="passwort" name="passwort" required autocomplete="current-password" <?= $gesperrt ? 'disabled' : '' ?>>
    <button type="submit" class="btn" <?= $gesperrt ? 'disabled' : '' ?>>Vorschau öffnen</button>
  </form>
</div>
