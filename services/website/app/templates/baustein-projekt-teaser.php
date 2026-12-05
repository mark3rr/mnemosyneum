<?php
/*
 * Building block [[projekt-teaser]] (ADR-0131): eye-catching card that points visitors
 * of the home page to the project page -- operator's wish: the
 * project should catch the eye immediately, not just sit in the menu.
 * Attributes: seite (target slug, default "mnemosyneum").
 * Without project details in the configuration nothing appears.
 * Variables: $p (Downloads::projekt()), $seite (target slug)
 */
defined('MNEMO_CMS') || exit;

if ($p['repo_url'] === '') {
    return;
}
?>
<section class="karte projekt-teaser rise" aria-label="Projekt Mnemosyneum">
  <img class="projekt-teaser-logo" src="<?= e(url('assets/logo.svg')) ?>" alt="" width="56" height="56">
  <div class="projekt-teaser-text">
    <p class="projekt-teaser-titel">Neu: Mnemosyneum</p>
    <p>Mein quelloffenes Projekt: ein eigener Heimserver mit lokaler KI, Wissensdatenbank,
      Fotos, Musik, Filmen und Smart Home – ohne Cloud, kostenlos zum Selbstinstallieren.</p>
    <div class="projekt-teaser-knoepfe">
      <a class="btn" href="<?= e(url($seite)) ?>">Mehr erfahren &amp; installieren</a>
      <a class="btn zweit" href="<?= e(url('weiter/github')) ?>" rel="nofollow noopener">Auf GitHub</a>
    </div>
  </div>
</section>
