<?php
/*
 * Bilder verwalten (ADR-0109): Hochladen (JPEG/PNG/WebP/GIF bis 5 MB) und
 * Markdown-Schnipsel zum Kopieren. Variablen: $bilder, $csrf
 */
defined('MNEMO_CMS') || exit;
?>
<p><a href="<?= e(url('admin')) ?>">← Übersicht</a></p>
<form class="karte" method="post" action="<?= e(url('admin/medien')) ?>" enctype="multipart/form-data">
  <input type="hidden" name="csrf" value="<?= e($csrf) ?>">
  <label for="bild">Bild hochladen</label>
  <input type="file" id="bild" name="bild" accept="image/jpeg,image/png,image/webp,image/gif" required>
  <button type="submit" class="btn">Hochladen</button>
</form>
<div class="grid">
  <?php foreach ($bilder as $b): ?>
    <figure class="card bild">
      <img src="<?= e(url('media/' . $b['name'])) ?>" alt="" loading="lazy">
      <figcaption>
        <code class="kopieren" tabindex="0" title="Zum Kopieren antippen">![Beschreibung](media/<?= e($b['name']) ?>)</code>
        <span class="klein"><?= e(number_format($b['groesse'] / 1024, 0, ',', '.')) ?> KB</span>
        <form method="post" action="<?= e(url('admin/medien-loeschen')) ?>" data-bestaetigen="Bild löschen?">
          <input type="hidden" name="csrf" value="<?= e($csrf) ?>">
          <input type="hidden" name="name" value="<?= e($b['name']) ?>">
          <button type="submit" class="btn gefahr klein">Löschen</button>
        </form>
      </figcaption>
    </figure>
  <?php endforeach; ?>
</div>
