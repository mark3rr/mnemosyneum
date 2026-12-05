<?php
/*
 * =============================================================================
 * Test of the Markdown renderer and the front matter parser (ADR-0109)
 * =============================================================================
 * Usage:   php services/website/tests/markdown-test.php
 * Result:  one line per case, at the end "N von M bestanden"; exit code 1 on
 *          failures. Focus: escaping and unsafe links (XSS), then the
 *          supported Markdown elements.
 * =============================================================================
 */

declare(strict_types=1);

define('MNEMO_CMS', true);
define('SITE_ROOT', dirname(__DIR__));
require SITE_ROOT . '/app/bootstrap.php';

$faelle = [
    // --- Security: no HTML, no dangerous links -------------------------------
    ['Roh-HTML wird Text', '<script>alert(1)</script>', '<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>'],
    ['javascript:-Link neutralisiert', '[x](javascript:alert(1))', '<p><a href="#">x</a></p>'],
    ['JAVASCRIPT: in Großbuchstaben', '[x](JaVaScRiPt:alert(1))', '<p><a href="#">x</a></p>'],
    ['data:-Bild neutralisiert', '![x](data:image/svg+xml;base64,AAAA)', '<p><img src="#" alt="x" loading="lazy"></p>'],
    ['Steuerzeichen im Link', "[x](java\x01script:alert(1))", '<p><a href="#">x</a></p>'],
    ['protokoll-relativ verboten', '[x](//boese.example/)', '<p><a href="#">x</a></p>'],
    ['Anführungszeichen im Linktitel escaped', '[x](https://a.example "t\"onmouseover=alert(1)")', '<p><a href="https://a.example" title="t&quot;onmouseover=alert(1)" rel="noopener noreferrer">x</a></p>'],
    ['Attribut-Ausbruch im Ziel', '[x](https://a.example/"onclick=alert(1))', '<p><a href="https://a.example/&quot;onclick=alert(1)" rel="noopener noreferrer">x</a></p>'],
    ['HTML in Code bleibt Text', '`<b>`', '<p><code>&lt;b&gt;</code></p>'],
    ['Code-Block escaped', "```html\n<i>x</i>\n```", '<pre><code class="language-html">&lt;i&gt;x&lt;/i&gt;</code></pre>'],
    ['Shortcode ohne Rückruf bleibt Text', '[[auftrag art="x"]]', '<p>[[auftrag art=&quot;x&quot;]]</p>'],

    // --- Blocks ----------------------------------------------------------------
    ['Überschrift mit Anker', '## Über uns', '<h2 id="ueber-uns">Über uns</h2>'],
    ['doppelte Anker eindeutig', "## A\n\n## A", "<h2 id=\"a\">A</h2>\n<h2 id=\"a-2\">A</h2>"],
    ['Absatz mit hartem Umbruch', "eins  \nzwei", "<p>eins<br>\nzwei</p>"],
    ['ungeordnete Liste', "- a\n- b", '<ul><li>a</li><li>b</li></ul>'],
    ['geordnete Liste mit Start', "3. a\n4. b", '<ol start="3"><li>a</li><li>b</li></ol>'],
    ['verschachtelte Liste', "- a\n  - b\n- c", "<ul><li>a\n<ul><li>b</li></ul></li><li>c</li></ul>"],
    ['lockere Liste', "- a\n\n- b", "<ul><li><p>a</p></li><li><p>b</p></li></ul>"],
    ['Zitat', "> **wichtig**\n> zweite", "<blockquote>\n<p><strong>wichtig</strong>\nzweite</p>\n</blockquote>"],
    ['Trennlinie', '---', '<hr>'],
    ['Tabelle mit Ausrichtung', "| a | b |\n|:-:|--:|\n| 1 | 2 |",
        '<div class="tabelle"><table><thead><tr><th scope="col" class="al-c">a</th><th scope="col" class="al-r">b</th></tr></thead><tbody><tr><td class="al-c">1</td><td class="al-r">2</td></tr></tbody></table></div>'],
    ['Tabelle mit escaptem Strich', "| a |\n|---|\n| x \\| y |",
        '<div class="tabelle"><table><thead><tr><th scope="col">a</th></tr></thead><tbody><tr><td>x | y</td></tr></tbody></table></div>'],

    // --- Inline ----------------------------------------------------------------
    ['fett und kursiv', '**f** und *k* und _u_', '<p><strong>f</strong> und <em>k</em> und <em>u</em></p>'],
    ['fett-kursiv', '***fk***', '<p><strong><em>fk</em></strong></p>'],
    ['snake_case bleibt', 'ein_wort_hier', '<p>ein_wort_hier</p>'],
    ['Stern mit Leerraum bleibt', '2 * 3 * 4', '<p>2 * 3 * 4</p>'],
    ['Backslash-Escape', '\\*kein\\*', '<p>*kein*</p>'],
    ['relativer Link', '[Preise](preise)', '<p><a href="preise">Preise</a></p>'],
    ['Link mit Klammern', '[W](https://de.example/A_(B))', '<p><a href="https://de.example/A_(B)" rel="noopener noreferrer">W</a></p>'],
    ['Bild mit Titel', '![Logo](media/a.png "Titel")', '<p><img src="media/a.png" alt="Logo" title="Titel" loading="lazy"></p>'],
    ['Autolink', '<https://a.example/x>', '<p><a href="https://a.example/x" rel="noopener noreferrer">https://a.example/x</a></p>'],
    ['Umlaute unverändert', 'Größe **Übung**', '<p>Größe <strong>Übung</strong></p>'],
];

$ok = 0;
foreach ($faelle as [$name, $eingabe, $erwartet]) {
    $ist = (new Markdown())->render($eingabe);
    $bestanden = $ist === $erwartet;
    $ok += (int) $bestanden;
    echo ($bestanden ? '  ok   ' : '  FEHL ') . $name . ($bestanden ? '' : "\n         erwartet: $erwartet\n         erhalten: $ist") . "\n";
}

// --- Shortcode with callback and #anchor relative to the page ---------------
$md = new Markdown(static fn (string $n, array $a) => "<div data-x=\"" . e($a['art'] ?? '') . "\">$n</div>", 'faq');
$extra = [
    ['Shortcode mit Rückruf', $md->render('[[auftrag art="trans<"]]'), '<div data-x="trans&lt;">auftrag</div>'],
    ['Anker-Link relativ zur Seite', $md->render('[oben](#start)'), '<p><a href="faq#start">oben</a></p>'],
];
// --- Front Matter -----------------------------------------------------------
[$meta, $inhalt] = FrontMatter::lesen("---\ntitel: \"A: B\"\nnavigation: 20 # Kommentar\nplatzhalter: true\nunbekannt: x\n---\nText\n");
$extra[] = ['Front Matter lesen', json_encode([$meta['titel'], $meta['navigation'], $meta['platzhalter'], $inhalt]), json_encode(['A: B', 20, true, "Text\n"])];
[$meta2] = FrontMatter::lesen(FrontMatter::schreiben($meta, 'x'));
$extra[] = ['Front Matter Rundreise', json_encode($meta2), json_encode($meta)];
$extra[] = ['Slug-Prüfung', json_encode([Pages::gueltigerSlug('preise'), Pages::gueltigerSlug('../x'), Pages::gueltigerSlug('admin'), Pages::gueltigerSlug('A')]), '[true,false,false,false]'];

foreach ($extra as [$name, $ist, $erwartet]) {
    $bestanden = $ist === $erwartet;
    $ok += (int) $bestanden;
    echo ($bestanden ? '  ok   ' : '  FEHL ') . $name . ($bestanden ? '' : "\n         erwartet: $erwartet\n         erhalten: $ist") . "\n";
}
$gesamt = count($faelle) + count($extra);
echo "\n$ok von $gesamt bestanden\n";
exit($ok === $gesamt ? 0 : 1);
