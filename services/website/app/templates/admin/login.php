<?php
/* Admin sign-in (ADR-0109). Variables: $gesperrt, optionally $fehler */
defined('MNEMO_CMS') || exit;
?>
<form class="karte schmal" method="post" action="<?= e(url('admin/login')) ?>">
  <?php if ($gesperrt): ?>
    <aside class="hinweis warnung" role="alert">Zu viele Fehlversuche – bitte 15 Minuten warten.</aside>
  <?php elseif (!empty($fehler)): ?>
    <aside class="hinweis warnung" role="alert">Passwort falsch.</aside>
  <?php endif; ?>
  <label for="passwort">Passwort</label>
  <input type="password" id="passwort" name="passwort" required autocomplete="current-password" <?= $gesperrt ? 'disabled' : '' ?>>
  <button type="submit" class="btn" <?= $gesperrt ? 'disabled' : '' ?>>Anmelden</button>
</form>
