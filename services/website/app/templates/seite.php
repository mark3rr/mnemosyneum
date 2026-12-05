<?php
/*
 * Content page (ADR-0109). Templates "start" and "visitenkarte" get their
 * own class (wide home page or centered contact card); the layout sets title/description.
 * Variables: $meta (header data), $inhaltHtml (from the Markdown renderer, trusted)
 */
defined('MNEMO_CMS') || exit;
?>
<div class="inhalt vorlage-<?= e($meta['vorlage']) ?>">
<?= $inhaltHtml ?>
</div>
