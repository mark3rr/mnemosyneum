<?php
/*
 * Layout of all pages (ADR-0109) -- Mnemosyneum design like flyer/dashboard:
 * perspective grid, code rain (canvas), gradient lettering, pulsing
 * logo, accessibility bar (read aloud, animation off, font, contrast).
 * Look and behavior live exclusively in assets/mnemo.css and
 * assets/mnemo.js (shared by all templates, no inline styles/scripts --
 * the CSP forbids them).
 *
 * Variables: $titel, $beschreibung, $aktiv (slug), $platzhalter, $skripte,
 *            $stile (extra stylesheets), $paypalClient, $istAdmin, $inhaltHtml (trusted),
 *            $navigation, $rechtliches, $seoTitel, $seoBeschreibung (ADR-0113)
 *
 * Theme (ADR-0145): config "design" => ["thema" => "flyer", "primaer" => "#rrggbb"]
 * switches to the calm theme of webflyer sites (scripts/jobs/webflyer_manager.py):
 * assets/flyer.css on top of mnemo.css plus /design.css with the flyer's
 * colours and font (app/Design.php -- a stylesheet, because the CSP forbids
 * inline styles; editable in the backend, ADR-0147).
 * No grid, no code rain, no Mnemosyneum footer line.
 */
defined('MNEMO_CMS') || exit;
$site = (string) Config::get('site_name');
$flyer = Config::get('design.thema') === 'flyer';
$themaFarbe = $flyer ? (string) Config::get('design.primaer', '#ffffff') : '#060912';
$asset = static fn (string $datei): string => url('assets/' . $datei) . '?v=' . @filemtime(SITE_ROOT . '/assets/' . $datei);
?>
<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="<?= e($themaFarbe) ?>">
<!-- Status links carry an access token: never pass them on as Referer (in addition to the HTTP header,
     which some webspaces overwrite with their own value) -->
<meta name="referrer" content="no-referrer">
<?php $metaBeschreibung = ($seoBeschreibung ?? '') !== '' ? $seoBeschreibung : $beschreibung; ?>
<title><?= e(Seo::seitenTitel($titel, $seoTitel ?? '', $site)) ?></title>
<?php if ($metaBeschreibung !== ''): ?>
<meta name="description" content="<?= e($metaBeschreibung) ?>">
<?php endif; ?>
<?= Seo::kopf(Seo::seitenTitel($titel, $seoTitel ?? '', $site), $metaBeschreibung, $aktiv, $istAdmin) ?>
<!-- All relative links in the content refer to the website folder -->
<base href="<?= e(url()) ?>">
<?php $eigenesLogo = Design::eigenesLogo(); $logoTyp = ['svg' => 'image/svg+xml', 'png' => 'image/png', 'jpg' => 'image/jpeg', 'webp' => 'image/webp']; ?>
<link rel="icon" href="<?= e($eigenesLogo !== '' || !$flyer ? url($eigenesLogo ?: 'assets/logo.svg') : url('logo.svg')) ?>" type="<?= e($logoTyp[pathinfo($eigenesLogo ?: 'x.svg', PATHINFO_EXTENSION)]) ?>">
<?php if (is_file(SITE_ROOT . '/assets/apple-touch-icon.png')): ?>
<link rel="apple-touch-icon" href="<?= e(url('assets/apple-touch-icon.png')) ?>">
<?php endif; ?>
<link rel="stylesheet" href="<?= e($asset('mnemo.css')) ?>">
<?php foreach ($stile ?? [] as $stil): ?>
<link rel="stylesheet" href="<?= e($asset($stil)) ?>">
<?php endforeach; ?>
<?php if ($flyer): ?>
<link rel="stylesheet" href="<?= e($asset('flyer.css')) ?>">
<link rel="stylesheet" href="<?= e(url('design.css') . '?v=' . Design::version()) ?>">
<?php endif; ?>
</head>
<body class="<?= $istAdmin ? 'admin' : 'oeffentlich' ?><?= $flyer ? ' thema-flyer' : '' ?>">
<a class="skip" href="<?= e(($aktiv !== '' && $aktiv !== 'start' ? $aktiv : '') . '#inhalt') ?>">Zum Inhalt springen</a>
<?php if (!$flyer): ?>
<div class="bg" aria-hidden="true"></div>
<canvas id="rain" aria-hidden="true"></canvas>
<?php endif; ?>

<?php if (Config::get('testmodus')): ?>
<!-- Test mode: visible on every page (ADR-0108) -->
<div class="testbanner" role="note"><strong>Testbetrieb</strong> – kein echtes Angebot, keine echte Zahlung.</div>
<?php endif; ?>

<!-- Accessibility: all switches are real buttons with aria-pressed -->
<nav class="a11y" aria-label="Barrierefreiheit">
  <button type="button" id="btn-read" aria-pressed="false" title="Seite vorlesen">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11"/></svg><span>Vorlesen</span></button>
  <button type="button" id="btn-still" aria-pressed="false" title="Animationen anhalten">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6v12M15 6v12"/></svg><span>Animation aus</span></button>
  <button type="button" id="btn-large" aria-pressed="false" title="Schrift vergrößern">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 18l5-12 5 12M6 14h6M16 10h6M19 7v6"/></svg><span>Schrift</span></button>
  <button type="button" id="btn-contrast" aria-pressed="false" title="Hoher Kontrast">
    <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M12 4v16a8 8 0 0 0 0-16z"/></svg><span>Kontrast</span></button>
</nav>
<div id="a11y-status" class="sr-only" aria-live="polite"></div>

<header class="kopf">
  <a class="marke" href="<?= e(url()) ?>">
    <?php if ($eigenesLogo !== ''): ?>
    <?php if ($flyer): /* customer logo: fixed height, its own width -- a wide lettering logo must not be squeezed */ ?>
    <img class="logo logo-eigen" src="<?= e(url($eigenesLogo)) ?>" alt="" height="40">
    <?php else: /* own website: square logo with glow, as before */ ?>
    <img class="logo" src="<?= e(url($eigenesLogo)) ?>" alt="" width="40" height="40">
    <?php endif; ?>
    <?php elseif ($flyer): ?>
    <img class="logo" src="<?= e(url('logo.svg') . '?v=' . Design::version()) ?>" alt="" width="40" height="40">
    <?php endif; ?>
    <span><?= e($site) ?></span>
  </a>
  <?php
  // Only show the menu if there really is something to choose: with only the
  // home page (e.g. business card; Impressum/privacy policy are in the footer)
  // main menu and menu button disappear entirely -- the logo leads home anyway.
  $menueEintraege = count($navigation) + ($istAdmin ? 1 : 0);
  ?>
  <?php if ($menueEintraege > 1): ?>
  <button type="button" class="menue-knopf" aria-expanded="false" aria-controls="hauptmenue">Menü</button>
  <nav id="hauptmenue" class="hauptmenue" aria-label="Hauptmenü">
    <ul>
      <?php foreach ($navigation as $s): ?>
        <?php $ziel = $s['slug'] === 'start' ? '' : $s['slug']; ?>
        <li><a href="<?= e(url($ziel)) ?>"<?= $s['slug'] === $aktiv ? ' aria-current="page"' : '' ?>><?= e($s['meta']['nav_titel'] ?: $s['meta']['titel']) ?></a></li>
      <?php endforeach; ?>
      <?php if ($istAdmin): ?>
        <li><a href="<?= e(url('admin')) ?>">Admin</a></li>
      <?php endif; ?>
    </ul>
  </nav>
  <?php endif; ?>
</header>

<main class="page" id="inhalt" tabindex="-1">
  <h1><?= e($titel) ?></h1>
  <?php if ($beschreibung !== ''): ?>
    <p class="typed"><span class="sr-only"><?= e($beschreibung) ?></span><span class="typed-text" aria-hidden="true" data-text="<?= e($beschreibung) ?>"><?= e($beschreibung) ?></span><span class="cursor" aria-hidden="true"></span></p>
  <?php endif; ?>
  <?php if ($platzhalter): ?>
    <aside class="hinweis warnung" role="note"><strong>Platzhalter.</strong> Dieser Text ist kein fertiger Rechtstext.
      Vor einem echten Betrieb rechtlich prüfen lassen.</aside>
  <?php endif; ?>
  <?= $inhaltHtml ?>
</main>

<footer class="fuss">
  <nav aria-label="Rechtliches">
    <?php foreach ($rechtliches as $s): ?>
      <a href="<?= e(url($s['slug'])) ?>"><?= e($s['meta']['nav_titel'] ?: $s['meta']['titel']) ?></a>
    <?php endforeach; ?>
  </nav>
  <?php $profile = Visitenkarte::profile(); ?>
  <?php if ($profile && !$istAdmin): ?>
  <!-- Profiles (ADR-0113): deliberately subtle -- small icons, clear only on hover.
       Plain links: nothing is loaded from Strava/Instagram. rel="me"
       confirms to search engines and networks that the profile belongs to this page. -->
  <nav class="profile" aria-label="Profile">
    <?php foreach ($profile as $p): ?>
      <a href="<?= e($p['url']) ?>" rel="me noopener" target="_blank" title="<?= e($p['name']) ?>"><?= Visitenkarte::profilSymbol($p['netz']) ?><span class="sr-only"><?= e($p['name']) ?></span></a>
    <?php endforeach; ?>
  </nav>
  <?php endif; ?>
  <?php if ($flyer): ?>
  <p>© <?= e(date('Y')) ?> <?= e($site) ?></p>
  <?php else: ?>
  <p><?= e(mb_strtoupper($site)) ?> · LOKAL · DOKUMENTIERT · DATENSPARSAM</p>
  <?php endif; ?>
</footer>

<script src="<?= e($asset('mnemo.js')) ?>" defer></script>
<?php foreach ($skripte as $skript): ?>
<script src="<?= e($asset($skript)) ?>" defer></script>
<?php endforeach; ?>
<?php if ($paypalClient !== ''): ?>
<script src="https://www.paypal.com/sdk/js?client-id=<?= e(rawurlencode($paypalClient)) ?>&amp;currency=<?= e(rawurlencode((string) Config::get('preise.waehrung', 'EUR'))) ?>&amp;intent=capture" defer></script>
<?php endif; ?>
</body>
</html>
