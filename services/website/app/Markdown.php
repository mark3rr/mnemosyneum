<?php
/*
 * =============================================================================
 * Markdown -- small custom Markdown renderer with clean escaping
 * =============================================================================
 * Purpose: turns the page content (content/pages/*.md) into HTML.
 *
 * Supports (deliberately a manageable subset of CommonMark/GFM):
 *   Blocks:  # headings (ATX, with anchor IDs), paragraphs, hard breaks
 *            (two spaces or \ at line end), lists (-, *, +, 1.)
 *            also nested, quotes (>), code blocks (``` or ~~~),
 *            tables (GFM, with alignment), horizontal rule (---),
 *            building blocks/shortcodes: one line [[name attr="value"]]
 *   Inline:  **bold**, *italic* or _italic_, `code`, [link](url "title"),
 *            ![image](url "title"), <https://autolink>, \-escapes
 *   Not:     setext headings, footnotes, reference links, embedded
 *            HTML (always shown as text -- that is the security
 *            boundary: content from the admin area cannot inject
 *            a script).
 *
 * Security: every text passes through e() (htmlspecialchars) exactly once.
 *          Link/image targets: only http(s), mailto, tel and relative paths --
 *          javascript:, data: etc. become "#". Only shortcode output is
 *          trusted HTML (it comes from the PHP code, not from
 *          the content).
 * Test:    php services/website/tests/markdown-test.php
 * ADR:     ADR-0109
 * =============================================================================
 */

declare(strict_types=1);

defined('MNEMO_CMS') || exit;

final class Markdown
{
    // --- Patterns ------------------------------------------------------------
    private const LISTE    = '/^( {0,3})([-*+]|\d{1,9}[.)])[ \t]+(.*)$/';
    private const LEER_LISTENPUNKT = '/^( {0,3})([-*+]|\d{1,9}[.)])$/';
    private const SHORTCODE = '/^\[\[([a-z][a-z0-9_-]*)((?:\s+[a-z_]+="[^"]*")*)\s*\]\]$/';
    /** Characters that can be forced as text with \. */
    private const ESCAPEBAR = '\\`*_{}[]()#+-.!|>~<"\'';

    /** @var array<string,int> heading anchors already assigned (for uniqueness) */
    private array $anker = [];

    /** @var callable|null fn(string $name, array $attribute): string -- returns trusted HTML */
    private $shortcodes;

    /**
     * @param callable|null $shortcodes callback for [[bausteine]]; null = line stays text
     * @param string $seitenPfad page URL for pure #anchor links (the pages set <base href>)
     */
    public function __construct(?callable $shortcodes = null, private string $seitenPfad = '')
    {
        $this->shortcodes = $shortcodes;
    }

    /** Render a whole document. */
    public function render(string $text): string
    {
        $this->anker = [];
        $text = str_replace(["\r\n", "\r", "\t"], ["\n", "\n", '    '], $text);
        return $this->bloecke(explode("\n", $text));
    }

    // =========================================================================
    // Block level
    // =========================================================================

    /** @param list<string> $zeilen */
    private function bloecke(array $zeilen): string
    {
        $html = [];
        $n = count($zeilen);
        $i = 0;
        while ($i < $n) {
            $zeile = $zeilen[$i];
            if (trim($zeile) === '') {
                $i++;
                continue;
            }

            // --- Fenced code block (``` or ~~~) -----------------------------------
            if (preg_match('/^ {0,3}(`{3,}|~{3,})\s*([A-Za-z0-9_+-]*)\s*$/', $zeile, $m)) {
                $zaun = $m[1];
                $schluss = '/^ {0,3}' . preg_quote($zaun[0], '/') . '{' . strlen($zaun) . ',}\s*$/';
                $code = [];
                for ($i++; $i < $n && !preg_match($schluss, $zeilen[$i]); $i++) {
                    $code[] = $zeilen[$i];
                }
                $i++; // skip the closing fence (if missing, the block ends at the end of the document)
                $klasse = $m[2] !== '' ? ' class="language-' . e($m[2]) . '"' : '';
                $html[] = '<pre><code' . $klasse . '>' . e(implode("\n", $code)) . '</code></pre>';
                continue;
            }

            // --- Heading (# to ######) -------------------------------------------
            if (preg_match('/^ {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$/', $zeile, $m)) {
                $ebene = strlen($m[1]);
                $html[] = sprintf('<h%d id="%s">%s</h%1$d>', $ebene, e($this->ankerFuer($m[2])), $this->inline($m[2]));
                $i++;
                continue;
            }

            // --- Horizontal rule ---------------------------------------------------
            if (preg_match('/^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/', $zeile)) {
                $html[] = '<hr>';
                $i++;
                continue;
            }

            // --- Building block [[name attr="value"]] ----------------------------
            if ($this->shortcodes !== null && preg_match(self::SHORTCODE, trim($zeile), $m)) {
                preg_match_all('/([a-z_]+)="([^"]*)"/', $m[2], $paare, PREG_SET_ORDER);
                $attribute = [];
                foreach ($paare as $p) {
                    $attribute[$p[1]] = $p[2];
                }
                $html[] = (string) call_user_func($this->shortcodes, $m[1], $attribute);
                $i++;
                continue;
            }

            // --- Quote (>) -- content is rendered recursively as blocks -----------
            if (preg_match('/^ {0,3}>/', $zeile)) {
                $innen = [];
                while ($i < $n && preg_match('/^ {0,3}> ?(.*)$/', $zeilen[$i], $m)) {
                    $innen[] = $m[1];
                    $i++;
                }
                $html[] = "<blockquote>\n" . $this->bloecke($innen) . "\n</blockquote>";
                continue;
            }

            // --- Table (header row + separator row) -------------------------------
            if (str_contains($zeile, '|') && isset($zeilen[$i + 1]) && $this->istTabellenTrenner($zeilen[$i + 1])) {
                $html[] = $this->tabelle($zeilen, $i);
                continue;
            }

            // --- List --------------------------------------------------------------
            if (preg_match(self::LISTE, $zeile) || preg_match(self::LEER_LISTENPUNKT, $zeile)) {
                $html[] = $this->liste($zeilen, $i);
                continue;
            }

            // --- Paragraph: until a blank line or the start of another block ------
            $absatz = [ltrim($zeile)];
            for ($i++; $i < $n && trim($zeilen[$i]) !== '' && !$this->beginntBlock($zeilen, $i); $i++) {
                $absatz[] = ltrim($zeilen[$i]);
            }
            $html[] = '<p>' . $this->inline(implode("\n", $absatz)) . '</p>';
        }
        return implode("\n", $html);
    }

    /** Does a block start at line $i that ends a running paragraph? */
    private function beginntBlock(array $zeilen, int $i): bool
    {
        $z = $zeilen[$i];
        return preg_match('/^ {0,3}(#{1,6}[ \t]|>|`{3,}|~{3,})/', $z) === 1
            || preg_match('/^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/', $z) === 1
            || preg_match('/^ {0,3}([-*+]|1[.)])[ \t]+\S/', $z) === 1   // lists only interrupt paragraphs with 1.
            || ($this->shortcodes !== null && preg_match(self::SHORTCODE, trim($z)) === 1)
            || (str_contains($z, '|') && isset($zeilen[$i + 1]) && $this->istTabellenTrenner($zeilen[$i + 1]));
    }

    private static function einzug(string $zeile): int
    {
        return strlen($zeile) - strlen(ltrim($zeile, ' '));
    }

    // --- Lists -----------------------------------------------------------------

    /**
     * Reads a list from line $i (by reference: afterwards it points behind the list).
     * "Tight" (no blank lines between items) items are set without <p>,
     * "loose" with -- as in CommonMark.
     */
    private function liste(array $zeilen, int &$i): string
    {
        $n = count($zeilen);
        preg_match(self::LISTE, $zeilen[$i], $m) || preg_match(self::LEER_LISTENPUNKT, $zeilen[$i], $m);
        $einzug = strlen($m[1]);
        $geordnet = ctype_digit($m[2][0]);
        $start = $geordnet ? (int) $m[2] : 1;
        $punkte = [];
        $locker = false;

        while ($i < $n) {
            if (!(preg_match(self::LISTE, $zeilen[$i], $m) || preg_match(self::LEER_LISTENPUNKT, $zeilen[$i], $m))
                || strlen($m[1]) !== $einzug
                || ctype_digit($m[2][0]) !== $geordnet) {
                break;
            }
            $inhaltEinzug = strlen($m[1]) + strlen($m[2]) + 1;
            $punkt = [$m[3] ?? ''];
            for ($i++; $i < $n; $i++) {
                $z = $zeilen[$i];
                if (trim($z) === '') {
                    // A blank line belongs to the item if indented content continues after it
                    $j = $i + 1;
                    while ($j < $n && trim($zeilen[$j]) === '') {
                        $j++;
                    }
                    if ($j < $n && self::einzug($zeilen[$j]) >= $einzug + 2) {
                        $punkt[] = '';
                        $locker = true;
                        continue;
                    }
                    break;
                }
                if (self::einzug($z) >= $einzug + 2) {          // indented: nested content
                    $punkt[] = substr($z, min(self::einzug($z), $inhaltEinzug));
                    continue;
                }
                if (preg_match(self::LISTE, $z) || $this->beginntBlock($zeilen, $i)) {
                    break;                                       // next item or new block
                }
                $punkt[] = ltrim($z);                            // "lazy" continuation of the text
            }
            $punkte[] = $punkt;

            // Blank lines between two items make the list "loose"
            $j = $i;
            while ($j < $n && trim($zeilen[$j]) === '') {
                $j++;
            }
            if ($j > $i && $j < $n && preg_match(self::LISTE, $zeilen[$j], $m2) && strlen($m2[1]) === $einzug) {
                $locker = true;
                $i = $j;
            }
        }

        $tag = $geordnet ? 'ol' : 'ul';
        $startAttr = ($geordnet && $start !== 1) ? ' start="' . $start . '"' : '';
        $html = "<$tag$startAttr>";
        foreach ($punkte as $punkt) {
            $html .= '<li>' . $this->listenPunkt($punkt, $locker) . '</li>';
        }
        return $html . "</$tag>";
    }

    /** Content of a list item: tight = leading text without <p>, the rest as blocks. */
    private function listenPunkt(array $punkt, bool $locker): string
    {
        if ($locker) {
            return $this->bloecke($punkt);
        }
        $text = [];
        $k = 0;
        while ($k < count($punkt) && trim($punkt[$k]) !== '' && ($k === 0 || !$this->beginntBlock($punkt, $k))) {
            $text[] = $punkt[$k];
            $k++;
        }
        $rest = array_slice($punkt, $k);
        return $this->inline(implode("\n", $text)) . ($rest ? "\n" . $this->bloecke($rest) : '');
    }

    // --- Tables ------------------------------------------------------------

    private function istTabellenTrenner(string $zeile): bool
    {
        return str_contains($zeile, '-')
            && preg_match('/^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/', $zeile) === 1;
    }

    /** @return list<string> cells of a table row (\| stays as text) */
    private static function zellen(string $zeile): array
    {
        $zeile = trim($zeile);
        if (str_starts_with($zeile, '|')) {
            $zeile = substr($zeile, 1);
        }
        if (str_ends_with($zeile, '|') && !str_ends_with($zeile, '\\|')) {
            $zeile = substr($zeile, 0, -1);
        }
        return array_map(static fn ($z) => trim(str_replace('\\|', '|', $z)), preg_split('/(?<!\\\\)\|/', $zeile));
    }

    private function tabelle(array $zeilen, int &$i): string
    {
        $kopf = self::zellen($zeilen[$i]);
        $ausrichtung = array_map(static function (string $trenner): string {
            $l = str_starts_with($trenner, ':');
            $r = str_ends_with($trenner, ':');
            // Classes instead of style="": the CSP doesn't allow inline styles.
            return $l && $r ? ' class="al-c"' : ($r ? ' class="al-r"' : '');
        }, self::zellen($zeilen[$i + 1]));
        $i += 2;

        $html = '<div class="tabelle"><table><thead><tr>';
        foreach ($kopf as $k => $zelle) {
            $html .= '<th scope="col"' . ($ausrichtung[$k] ?? '') . '>' . $this->inline($zelle) . '</th>';
        }
        $html .= '</tr></thead><tbody>';
        while ($i < count($zeilen) && trim($zeilen[$i]) !== '' && str_contains($zeilen[$i], '|')) {
            $html .= '<tr>';
            foreach (array_pad(self::zellen($zeilen[$i]), count($kopf), '') as $k => $zelle) {
                if ($k >= count($kopf)) {
                    break;                       // drop surplus cells like GFM
                }
                $html .= '<td' . ($ausrichtung[$k] ?? '') . '>' . $this->inline($zelle) . '</td>';
            }
            $html .= '</tr>';
            $i++;
        }
        return $html . '</tbody></table></div>';
    }

    // --- Heading anchors ---------------------------------------------------

    private function ankerFuer(string $text): string
    {
        $basis = self::slug(preg_replace('/[*_`\[\]()!]/', '', $text) ?? $text) ?: 'abschnitt';
        $anker = $basis;
        $nr = $this->anker[$basis] ?? 0;
        if ($nr > 0) {
            $anker = $basis . '-' . ($nr + 1);
        }
        $this->anker[$basis] = $nr + 1;
        return $anker;
    }

    /** URL-safe short form: spell out umlauts, everything else becomes "-". */
    public static function slug(string $text): string
    {
        $text = strtr(mb_strtolower($text, 'UTF-8'), ['ä' => 'ae', 'ö' => 'oe', 'ü' => 'ue', 'ß' => 'ss']);
        return trim((string) preg_replace('/[^a-z0-9]+/', '-', $text), '-');
    }

    // =========================================================================
    // Inline level
    // =========================================================================

    /**
     * A small scanner instead of a chain of regex replacements: this way every
     * text section is escaped exactly once, and code spans stay untouched.
     */
    public function inline(string $t): string
    {
        $aus = '';
        $text = '';
        $len = strlen($t);
        $flush = static function () use (&$aus, &$text): void {
            $aus .= e($text);
            $text = '';
        };

        for ($i = 0; $i < $len;) {
            $c = $t[$i];
            $naechstes = $t[$i + 1] ?? '';

            // --- \-escape and hard break via backslash -----------------------------
            if ($c === '\\' && $naechstes !== '') {
                if ($naechstes === "\n") {
                    $flush();
                    $aus .= "<br>\n";
                    $i += 2;
                    continue;
                }
                if (str_contains(self::ESCAPEBAR, $naechstes)) {
                    $text .= $naechstes;
                    $i += 2;
                    continue;
                }
            }

            // --- `code` (any number of backticks as fence) ------------------------
            if ($c === '`') {
                $k = strspn($t, '`', $i);
                $zaun = str_repeat('`', $k);
                $ende = strpos($t, $zaun, $i + $k);
                while ($ende !== false && ($t[$ende + $k] ?? '') === '`') {   // longer fence: keep searching
                    $ende = strpos($t, $zaun, $ende + $k + strspn($t, '`', $ende + $k));
                }
                if ($ende !== false) {
                    $flush();
                    $code = str_replace("\n", ' ', substr($t, $i + $k, $ende - $i - $k));
                    if (strlen($code) > 2 && $code[0] === ' ' && substr($code, -1) === ' ') {
                        $code = substr($code, 1, -1);
                    }
                    $aus .= '<code>' . e($code) . '</code>';
                    $i = $ende + $k;
                    continue;
                }
                $text .= $zaun;
                $i += $k;
                continue;
            }

            // --- Image ![alt](target "title") and link [text](target "title") -----
            if (($c === '!' && $naechstes === '[') || $c === '[') {
                $istBild = $c === '!';
                $treffer = $this->linkLesen($t, $istBild ? $i + 1 : $i);
                if ($treffer !== null) {
                    [$beschriftung, $ziel, $titel, $ende] = $treffer;
                    $flush();
                    $titelAttr = $titel !== '' ? ' title="' . e($titel) . '"' : '';
                    if ($istBild) {
                        $aus .= '<img src="' . e($this->sichereUrl($ziel)) . '" alt="' . e(self::nurText($beschriftung))
                            . '"' . $titelAttr . ' loading="lazy">';
                    } else {
                        $href = $this->sichereUrl($ziel);
                        $extern = preg_match('#^https?://#i', $href) === 1 ? ' rel="noopener noreferrer"' : '';
                        $aus .= '<a href="' . e($href) . '"' . $titelAttr . $extern . '>' . $this->inline($beschriftung) . '</a>';
                    }
                    $i = $ende;
                    continue;
                }
            }

            // --- <https://autolink> -------------------------------------------
            if ($c === '<' && preg_match('#\G<(https?://[^\s<>]+|mailto:[^\s<>@]+@[^\s<>]+)>#i', $t, $m, 0, $i)) {
                $flush();
                $aus .= '<a href="' . e($m[1]) . '" rel="noopener noreferrer">' . e(preg_replace('/^mailto:/i', '', $m[1])) . '</a>';
                $i += strlen($m[0]);
                continue;
            }

            // --- **bold** / *italic* (also with _) -------------------------------
            if ($c === '*' || $c === '_') {
                $html = $this->hervorhebung($t, $i);
                if ($html !== null) {
                    $flush();
                    $aus .= $html[0];
                    $i = $html[1];
                    continue;
                }
            }

            // --- Line break: hard with two spaces before it -----------------------
            if ($c === "\n") {
                if (preg_match('/ {2,}$/', $text)) {
                    $text = rtrim($text, ' ');
                    $flush();
                    $aus .= "<br>\n";
                } else {
                    $text = rtrim($text, ' ') . "\n";
                }
                $i++;
                continue;
            }

            $text .= $c;
            $i++;
        }
        $flush();
        return $aus;
    }

    /**
     * Emphasis from position $i: returns [html, newPosition] or null.
     * Rules (simplified like CommonMark): opener not before whitespace, closer
     * not after whitespace; "_" only at word boundaries (snake_case stays text).
     */
    private function hervorhebung(string $t, int $i): ?array
    {
        $c = $t[$i];
        $doppelt = ($t[$i + 1] ?? '') === $c;
        $marke = $doppelt ? $c . $c : $c;
        $start = $i + strlen($marke);
        $danach = $t[$start] ?? '';
        if ($danach === '' || ctype_space($danach)) {
            return null;
        }
        if ($c === '_' && $i > 0 && self::istWortzeichen($t[$i - 1])) {
            return null;
        }
        for ($pos = $start; ($p = strpos($t, $marke, $pos)) !== false; $pos = $p + 1) {
            if ($p === $start || ctype_space($t[$p - 1])) {
                continue;
            }
            if (!$doppelt && (($t[$p + 1] ?? '') === $c || $t[$p - 1] === $c)) {
                continue;                        // don't close a single * inside **
            }
            if ($c === '_' && self::istWortzeichen($t[$p + strlen($marke)] ?? ' ')) {
                continue;
            }
            // ***bold-italic***: shift the closer by one so the inner * matches
            if ($doppelt && $danach === $c && ($t[$p + 2] ?? '') === $c) {
                $p++;
            }
            $tag = $doppelt ? 'strong' : 'em';
            $innen = substr($t, $start, $p - $start);
            return ["<$tag>" . $this->inline($innen) . "</$tag>", $p + strlen($marke)];
        }
        return null;
    }

    /** Letter/digit (incl. UTF-8 continuation bytes of umlauts). */
    private static function istWortzeichen(string $byte): bool
    {
        return ctype_alnum($byte) || ord($byte) >= 0x80;
    }

    /**
     * Read a link/image from "[" at $pos: [label](target "title").
     * @return array{0:string,1:string,2:string,3:int}|null
     */
    private function linkLesen(string $t, int $pos): ?array
    {
        $len = strlen($t);
        $tiefe = 0;
        for ($k = $pos; $k < $len; $k++) {
            $z = $t[$k];
            if ($z === '\\') {
                $k++;
                continue;
            }
            if ($z === '[') {
                $tiefe++;
            } elseif ($z === ']' && --$tiefe === 0) {
                break;
            }
        }
        if ($k >= $len || ($t[$k + 1] ?? '') !== '(') {
            return null;
        }
        $beschriftung = substr($t, $pos + 1, $k - $pos - 1);
        // Target up to the matching ")" -- one level of parentheses in the target is allowed (Wikipedia links)
        $tiefe = 0;
        for ($e = $k + 2; $e < $len; $e++) {
            if ($t[$e] === '(') {
                $tiefe++;
            } elseif ($t[$e] === ')') {
                if ($tiefe === 0) {
                    break;
                }
                $tiefe--;
            } elseif ($t[$e] === "\n") {
                return null;
            }
        }
        if ($e >= $len) {
            return null;
        }
        $innen = trim(substr($t, $k + 2, $e - $k - 2));
        $titel = '';
        if (preg_match('/^(\S+)\s+"((?:[^"\\\\]|\\\\.)*)"$/', $innen, $m)) {
            [$innen, $titel] = [$m[1], stripslashes($m[2])];
        }
        $innen = trim($innen, '<>');
        return [$beschriftung, $innen, $titel, $e + 1];
    }

    /** Only allowed targets; everything else becomes "#" (no javascript:, data:, //foreign). */
    private function sichereUrl(string $url): string
    {
        $url = trim($url);
        if ($url === '' || preg_match('/[\x00-\x1f\x7f]/', $url) || str_starts_with($url, '//')) {
            return '#';
        }
        if (preg_match('/^([a-z][a-z0-9+.-]*):/i', $url, $m)) {
            return in_array(strtolower($m[1]), ['http', 'https', 'mailto', 'tel'], true) ? $url : '#';
        }
        if (str_starts_with($url, '#') && $this->seitenPfad !== '') {
            return $this->seitenPfad . $url;   // pages set <base href> -> anchor relative to the page
        }
        return $url;
    }

    /** Strip Markdown characters for alt texts. */
    private static function nurText(string $text): string
    {
        return trim((string) preg_replace('/[*_`\[\]]/', '', $text));
    }
}
