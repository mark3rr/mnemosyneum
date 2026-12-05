<?php
/*
 * Building block [[visitenkarte]] (ADR-0109): contact card of a web business card.
 * Name/title/company, contact buttons (email, phone, mobile, web), vCard download
 * and address with route link. All values from the configuration ("visitenkarte"),
 * every output escaped. Empty fields are omitted.
 * Variables: $d (Visitenkarte::daten())
 */
defined('MNEMO_CMS') || exit;

if (!Visitenkarte::eingerichtet()): ?>
<aside class="hinweis warnung" role="note">Baustein Visitenkarte: noch keine Kontaktdaten hinterlegt
  (Konfiguration, Schlüssel <code>visitenkarte</code>).</aside>
<?php return; endif; ?>
<section class="karte visitenkarte rise" aria-label="Kontakt">
  <h2 class="vk-name"><?= e($d['name'] !== '' ? $d['name'] : $d['firma']) ?></h2>
  <?php if ($d['titel'] !== '' || ($d['firma'] !== '' && $d['name'] !== '')): ?>
  <p class="vk-titel"><?= e(implode(' · ', array_filter([$d['titel'], $d['name'] !== '' ? $d['firma'] : '']))) ?></p>
  <?php endif; ?>

  <div class="vk-knoepfe">
    <?php if ($d['email'] !== ''): ?><a class="btn" href="mailto:<?= e($d['email']) ?>">E-Mail schreiben</a><?php endif; ?>
    <?php if ($d['telefon'] !== ''): ?><a class="btn" href="<?= e(Visitenkarte::telLink($d['telefon'])) ?>">Anrufen</a><?php endif; ?>
    <?php if ($d['mobil'] !== ''): ?><a class="btn" href="<?= e(Visitenkarte::telLink($d['mobil'])) ?>">Mobil</a><?php endif; ?>
    <a class="btn zweit" href="<?= e(url('kontakt.vcf')) ?>" download>Kontakt speichern (vCard)</a>
  </div>

  <dl class="vk-daten">
    <?php if ($d['email'] !== ''): ?><dt>E-Mail</dt><dd><a href="mailto:<?= e($d['email']) ?>"><?= e($d['email']) ?></a></dd><?php endif; ?>
    <?php if ($d['telefon'] !== ''): ?><dt>Telefon</dt><dd><a href="<?= e(Visitenkarte::telLink($d['telefon'])) ?>"><?= e($d['telefon']) ?></a></dd><?php endif; ?>
    <?php if ($d['mobil'] !== ''): ?><dt>Mobil</dt><dd><a href="<?= e(Visitenkarte::telLink($d['mobil'])) ?>"><?= e($d['mobil']) ?></a></dd><?php endif; ?>
    <?php if ($d['web'] !== ''): ?><dt>Web</dt><dd><a href="<?= e($d['web']) ?>" rel="noopener"><?= e(preg_replace('#^https?://#', '', $d['web'])) ?></a></dd><?php endif; ?>
    <?php if (Visitenkarte::anschrift() !== ''): ?>
    <dt>Anschrift</dt>
    <!-- No separate route link: the embedded map ([[karte]]) offers route
         and "In Maps öffnen" itself (operator's wish, 2026-11-13). -->
    <dd><?= e(Visitenkarte::anschrift()) ?></dd>
    <?php endif; ?>
  </dl>
</section>
