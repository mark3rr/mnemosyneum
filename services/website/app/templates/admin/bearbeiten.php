<?php
/*
 * Edit page (ADR-0109): header data + content, live preview on the right
 * (assets/admin.js sends the text to admin/vorschau; rendering uses
 * the same renderer as the real page).
 * ADR-0145: with JavaScript the content is edited in a WYSIWYG editor
 * (TOAST UI, vendored); it writes Markdown back into the textarea before
 * saving, so the stored page stays plain Markdown. Without JavaScript the
 * textarea works as before.
 * Variables: $seite, $csrf
 */
defined('MNEMO_CMS') || exit;
$m = $seite['meta'];
?>
<?php if (!empty($_GET['gespeichert'])): ?>
  <aside class="hinweis" role="status">Gespeichert.</aside>
<?php endif; ?>
<p><a href="<?= e(url('admin')) ?>">← Übersicht</a> · <a href="<?= e(url($seite['slug'] === 'start' ? '' : $seite['slug'])) ?>">Seite ansehen</a></p>
<form class="editor" method="post" action="<?= e(url('admin/seite/' . $seite['slug'])) ?>"
      data-vorschau="<?= e(url('admin/vorschau')) ?>" data-csrf="<?= e($csrf) ?>">
  <input type="hidden" name="csrf" value="<?= e($csrf) ?>">
  <div class="karte felder">
    <label for="titel">Titel</label>
    <input type="text" id="titel" name="titel" value="<?= e($m['titel']) ?>" required maxlength="200">
    <label for="beschreibung">Beschreibung (Untertitel, Suchmaschinen-Text)</label>
    <input type="text" id="beschreibung" name="beschreibung" value="<?= e($m['beschreibung']) ?>" maxlength="200">
    <div class="zwei">
      <div><label for="navigation">Menü-Position (0 = nicht im Menü)</label>
        <input type="number" id="navigation" name="navigation" value="<?= (int) $m['navigation'] ?>" min="0" max="999"></div>
      <div><label for="nav_titel">Menü-Text</label>
        <input type="text" id="nav_titel" name="nav_titel" value="<?= e($m['nav_titel']) ?>" maxlength="60"></div>
    </div>
    <label for="vorlage">Vorlage</label>
    <select id="vorlage" name="vorlage">
      <?php foreach (FrontMatter::VORLAGEN as $v): ?>
        <option value="<?= e($v) ?>"<?= $m['vorlage'] === $v ? ' selected' : '' ?>><?= e($v) ?></option>
      <?php endforeach; ?>
    </select>
    <label class="haken"><input type="checkbox" name="platzhalter" value="1" <?= $m['platzhalter'] ? 'checked' : '' ?>>
      Platzhalter (zeigt den Hinweis „vor echtem Betrieb rechtlich prüfen lassen“)</label>
  </div>
  <div class="editor-spalten">
    <div class="karte">
      <label for="inhalt">Inhalt</label>
      <div id="wysiwyg" class="wysiwyg" hidden></div>
      <textarea id="inhalt" name="inhalt" rows="24" spellcheck="true"><?= e($seite['inhalt']) ?></textarea>
      <p class="klein">Bausteine: <code>[[auftrag art="transkription"]]</code>, <code>[[auftrag art="wissenssammlung"]]</code>,
        <code>[[preise]]</code>, <code>[[angebote]]</code>, <code>[[status]]</code>, <code>[[hinweis text="…"]]</code>,
        <code>[[visitenkarte]]</code>, <code>[[karte]]</code> – jeweils allein in einer Zeile.</p>
    </div>
    <div class="karte">
      <span class="label-klein">Vorschau</span>
      <div id="vorschau" class="inhalt vorschau" aria-live="polite"></div>
    </div>
  </div>
  <p class="knoepfe"><button type="submit" class="btn">Speichern</button></p>
</form>
<?php if ($seite['slug'] !== 'start'): ?>
<form method="post" action="<?= e(url('admin/loeschen')) ?>" data-bestaetigen="Seite „<?= e($m['titel']) ?>“ wirklich löschen?">
  <input type="hidden" name="csrf" value="<?= e($csrf) ?>">
  <input type="hidden" name="slug" value="<?= e($seite['slug']) ?>">
  <button type="submit" class="btn gefahr">Seite löschen</button>
</form>
<?php endif; ?>
