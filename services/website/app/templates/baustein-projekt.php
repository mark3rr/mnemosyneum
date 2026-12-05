<?php
/*
 * Building block [[projekt]] (ADR-0131): installation via Git, package download and
 * donation buttons for a project page. Values from the configuration ("projekt")
 * and dateien/release.json (package build); every output escaped, empty parts
 * are omitted. Download and GitHub link go through own routes that
 * count the request anonymously (app/Downloads.php).
 * Variables: $p (Downloads::projekt()), $rel (Downloads::release())
 */
defined('MNEMO_CMS') || exit;
?>
<section class="karte projekt rise" aria-label="Installation und Download">
  <?php if ($p['repo_url'] !== ''): ?>
  <h2>Installation per Git</h2>
  <p>Auf einem frischen Debian-Server (12 oder 13) als root:</p>
  <pre><code>apt install -y git
git clone <?= e($p['repo_url']) ?> /Mnemosyneum
cd /Mnemosyneum
scripts/install/mnemosyneum-install.sh --check
scripts/install/mnemosyneum-install.sh --all</code></pre>
  <p>Der Installer fragt, welche Bausteine du möchtest. Updates später mit <code>git pull</code>.</p>
  <?php endif; ?>

  <div class="vk-knoepfe">
    <?php if ($p['repo_url'] !== ''): ?>
    <a class="btn" href="<?= e(url('weiter/github')) ?>" rel="nofollow noopener">Auf GitHub ansehen</a>
    <?php endif; ?>
    <?php if (($rel['file'] ?? '') !== ''): ?>
    <a class="btn zweit" href="<?= e(url('download/' . $rel['file'])) ?>" download>Paket herunterladen (.tar.gz)</a>
    <?php endif; ?>
  </div>
  <?php if (($rel['file'] ?? '') !== ''): ?>
  <p class="klein"><?= e($rel['file']) ?> · <?= e(number_format(((int) ($rel['size'] ?? 0)) / 1048576, 1, ',', '')) ?> MB
    · Stand <?= e($rel['date'] ?? '') ?><br>SHA-256: <code><?= e($rel['sha256'] ?? '') ?></code></p>
  <?php endif; ?>

  <?php if ($p['github_sponsors'] !== '' || $p['paypal'] !== ''): ?>
  <h2>Unterstützen</h2>
  <p>Mnemosyneum ist kostenlos und quelloffen (AGPL-3.0). Wenn es dir nützt, freue ich mich über eine Spende.</p>
  <div class="vk-knoepfe">
    <?php if ($p['github_sponsors'] !== ''): ?>
    <a class="btn" href="https://github.com/sponsors/<?= e(rawurlencode($p['github_sponsors'])) ?>" rel="noopener" target="_blank">GitHub Sponsors</a>
    <?php endif; ?>
    <?php if ($p['paypal'] !== ''): ?>
    <a class="btn" href="https://paypal.me/<?= e(rawurlencode($p['paypal'])) ?>" rel="noopener" target="_blank">Per PayPal spenden</a>
    <?php endif; ?>
  </div>
  <?php endif; ?>
</section>
