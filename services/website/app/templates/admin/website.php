<?php
/*
 * Backend page "Website" (ADR-0147): name, contact data (business card, map,
 * vCard), colours and font of the flyer theme, own admin password.
 * Stored in data/website.json and data/admin.json (Config::websiteSpeichern,
 * Config::adminPasswortSpeichern), so the site can be maintained entirely here.
 * Variables: $csrf, $name, $kontakt, $design, $flyer, $meldung, $fehler
 */
defined('MNEMO_CMS') || exit;
$k = static fn (string $f): string => (string) ($kontakt[$f] ?? '');
?>
<p><a href="<?= e(url('admin')) ?>">← Übersicht</a></p>
<?php if ($meldung !== ''): ?>
  <aside class="hinweis<?= $fehler ? ' warnung' : '' ?>" role="status"><?= e($meldung) ?></aside>
<?php endif; ?>
<form class="karte" method="post" action="<?= e(url('admin/website')) ?>">
  <input type="hidden" name="csrf" value="<?= e($csrf) ?>">
  <h2>Website</h2>
  <label for="site_name">Name der Website</label>
  <input type="text" id="site_name" name="site_name" value="<?= e($name) ?>" maxlength="80" required>

  <h2>Kontakt</h2>
  <p class="klein">Erscheint in der Kontaktkarte, auf der Karte und in der vCard.</p>
  <div class="zwei">
    <div><label for="k_firma">Firma</label><input type="text" id="k_firma" name="k_firma" value="<?= e($k('firma')) ?>"></div>
    <div><label for="k_titel">Untertitel</label><input type="text" id="k_titel" name="k_titel" value="<?= e($k('titel')) ?>"></div>
    <div><label for="k_strasse">Straße und Nr.</label><input type="text" id="k_strasse" name="k_strasse" value="<?= e($k('strasse')) ?>"></div>
    <div><label for="k_plz">PLZ</label><input type="text" id="k_plz" name="k_plz" value="<?= e($k('plz')) ?>"></div>
    <div><label for="k_ort">Ort</label><input type="text" id="k_ort" name="k_ort" value="<?= e($k('ort')) ?>"></div>
    <div><label for="k_telefon">Telefon</label><input type="text" id="k_telefon" name="k_telefon" value="<?= e($k('telefon')) ?>"></div>
    <div><label for="k_email">E-Mail</label><input type="email" id="k_email" name="k_email" value="<?= e($k('email')) ?>"></div>
    <div><label for="k_web">Website</label><input type="text" id="k_web" name="k_web" value="<?= e($k('web')) ?>"></div>
  </div>
  <input type="hidden" name="k_name" value="<?= e($k('name')) ?>">

  <?php if ($flyer): ?>
  <h2>Gestaltung</h2>
  <div class="zwei">
    <?php foreach (['primaer' => 'Hauptfarbe (Kopfleiste)', 'akzent' => 'Akzent (Knöpfe, Linien)',
                    'hintergrund' => 'Hintergrund', 'text' => 'Text'] as $f => $titel): ?>
      <div><label for="d_<?= e($f) ?>"><?= e($titel) ?></label>
        <input type="color" id="d_<?= e($f) ?>" name="d_<?= e($f) ?>" value="<?= e($design[$f]) ?>"></div>
    <?php endforeach; ?>
  </div>
  <label for="d_schrift">Schriftstil</label>
  <select id="d_schrift" name="d_schrift">
    <?php foreach (Design::SCHRIFT_NAMEN as $wert => $titel): ?>
      <option value="<?= e($wert) ?>"<?= $design['schrift'] === $wert ? ' selected' : '' ?>><?= e($titel) ?></option>
    <?php endforeach; ?>
  </select>
  <?php endif; ?>
  <p class="knoepfe"><button type="submit" class="btn">Speichern</button></p>
</form>

<form class="karte schmal" method="post" action="<?= e(url('admin/passwort')) ?>">
  <input type="hidden" name="csrf" value="<?= e($csrf) ?>">
  <h2>Passwort ändern</h2>
  <label for="alt">Bisheriges Passwort</label>
  <input type="password" id="alt" name="alt" required autocomplete="current-password">
  <label for="neu">Neues Passwort (mindestens 12 Zeichen)</label>
  <input type="password" id="neu" name="neu" required minlength="12" autocomplete="new-password">
  <label for="neu2">Neues Passwort wiederholen</label>
  <input type="password" id="neu2" name="neu2" required minlength="12" autocomplete="new-password">
  <p class="knoepfe"><button type="submit" class="btn zweit">Passwort ändern</button></p>
</form>
