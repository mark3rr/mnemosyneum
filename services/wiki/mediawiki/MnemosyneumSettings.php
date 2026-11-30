<?php
# Mnemosyneum customizations for MediaWiki (ADR-0090/0094/0097).
# Versioned in the repo; LocalSettings.php (NOT in Git because of secrets)
# includes this file at the end:
#   require_once "$IP/MnemosyneumSettings.php";
# Mounted via Compose (compose/wiki/mediawiki.yml) together with
# mnemo-theme.css, mnemo-logo.svg and mnemo-home-button.html.

# Own logo instead of the MediaWiki placeholder
$wgLogos = [
	'1x' => "/mnemo-logo.svg",
	'icon' => "/mnemo-logo.svg",
];

# Vector 2022 night mode as default (the HUD theme builds on it)
$wgVectorNightMode = [ 'logged_in' => true, 'logged_out' => true ];
$wgDefaultUserOptions['vector-theme'] = 'night';

# HUD theme + start button back to the dashboard
$wgHooks['BeforePageDisplay'][] = static function ( $out, $skin ) {
	$v = @filemtime( '/var/www/html/mnemo-theme.css' ) ?: 1;
	$out->addStyle( '/mnemo-theme.css?v=' . $v );
	$home = @file_get_contents( '/var/www/html/mnemo-home-button.html' );
	if ( $home ) {
		$out->addHTML( $home );
	}
};
