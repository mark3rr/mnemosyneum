<?php
# Mnemosyneum-Anpassungen für MediaWiki (ADR-0090/0094/0097).
# Versioniert im Repo; LocalSettings.php (wegen Geheimnissen NICHT in Git)
# bindet diese Datei am Ende ein:
#   require_once "$IP/MnemosyneumSettings.php";
# Per Compose eingebunden (compose/wiki/mediawiki.yml) zusammen mit
# mnemo-theme.css, mnemo-logo.svg und mnemo-home-button.html.

# Eigenes Logo statt des MediaWiki-Platzhalters
$wgLogos = [
	'1x' => "/mnemo-logo.svg",
	'icon' => "/mnemo-logo.svg",
];

# Vector-2022-Nachtmodus als Standard (darauf baut das HUD-Theme auf)
$wgVectorNightMode = [ 'logged_in' => true, 'logged_out' => true ];
$wgDefaultUserOptions['vector-theme'] = 'night';

# HUD-Theme + Start-Knopf zurück zum Dashboard
$wgHooks['BeforePageDisplay'][] = static function ( $out, $skin ) {
	$v = @filemtime( '/var/www/html/mnemo-theme.css' ) ?: 1;
	$out->addStyle( '/mnemo-theme.css?v=' . $v );
	$home = @file_get_contents( '/var/www/html/mnemo-home-button.html' );
	if ( $home ) {
		$out->addHTML( $home );
	}
};
