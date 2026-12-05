<?php
/*
 * Admin overview (ADR-0109): page list, new page, settings, links.
 * Variables: $seiten, $csrf, $noindex, $anzahlAuftraege, $meldung
 */
defined('MNEMO_CMS') || exit;
?>
<?php if ($meldung !== ''): ?>
  <aside class="hinweis" role="status">Gespeichert.</aside>
<?php endif; ?>
<nav class="admin-leiste" aria-label="Admin">
  <a class="btn zweit" href="<?= e(url('admin/website')) ?>">Website &amp; Kontakt</a>
  <a class="btn zweit" href="<?= e(url('admin/medien')) ?>">Bilder</a>
  <a class="btn zweit" href="<?= e(url('admin/auftraege')) ?>">Aufträge (<?= (int) $anzahlAuftraege ?>)</a>
  <form method="post" action="<?= e(url('admin/abmelden')) ?>">
    <input type="hidden" name="csrf" value="<?= e($csrf) ?>">
    <button type="submit" class="btn zweit">Abmelden</button>
  </form>
</nav>

<section class="karte">
  <h2>Seiten</h2>
  <div class="tabelle"><table>
    <thead><tr><th scope="col">Seite</th><th scope="col">Menü</th><th scope="col">Geändert</th><th scope="col"><span class="sr-only">Aktionen</span></th></tr></thead>
    <tbody>
    <?php foreach ($seiten as $s): ?>
      <tr>
        <td><a href="<?= e(url('admin/seite/' . $s['slug'])) ?>"><?= e($s['meta']['titel']) ?></a>
          <span class="klein">/<?= e($s['slug']) ?></span><?= $s['meta']['platzhalter'] ? ' <span class="pill warte">Platzhalter</span>' : '' ?></td>
        <td><?= $s['meta']['navigation'] ?: '–' ?></td>
        <td><?= e(datum($s['geaendert'])) ?></td>
        <td><a href="<?= e(url($s['slug'] === 'start' ? '' : $s['slug'])) ?>">ansehen</a></td>
      </tr>
    <?php endforeach; ?>
    </tbody>
  </table></div>
  <form class="zeile" method="post" action="<?= e(url('admin/neu')) ?>">
    <input type="hidden" name="csrf" value="<?= e($csrf) ?>">
    <label class="sr-only" for="slug">Name der neuen Seite</label>
    <input type="text" id="slug" name="slug" required pattern="[a-z0-9-]{1,60}" placeholder="neue-seite">
    <button type="submit" class="btn">Neue Seite</button>
  </form>
</section>

<section class="karte">
  <h2>Einstellungen</h2>
  <form method="post" action="<?= e(url('admin/einstellungen')) ?>">
    <input type="hidden" name="csrf" value="<?= e($csrf) ?>">
    <label class="haken"><input type="checkbox" name="noindex" value="1" <?= $noindex ? 'checked' : '' ?>>
      Suchmaschinen fernhalten (noindex) – im Testbetrieb eingeschaltet lassen</label>
    <button type="submit" class="btn zweit">Speichern</button>
  </form>
</section>
