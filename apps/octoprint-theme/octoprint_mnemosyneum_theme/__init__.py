# =============================================================================
# OctoPrint plugin "Mnemosyneum Theme" -- OctoPrint in the Mnemosyneum look
# -----------------------------------------------------------------------------
# Adds one stylesheet (static/css/mnemosyneum.css) to every OctoPrint page, the login
# page included:
# dark background, panels and buttons in the dashboard colours (cyan/violet),
# monospace headings. No settings, no server code -- only the asset.
# Install: OctoPrint -> Settings -> Plugin Manager -> Get More -> "... from an
# uploaded file" -> octoprint-mnemosyneum-theme.zip (built by build.sh).
# Colours: services/system/mnemo-tools/dashboard/index.html (:root tokens).
# =============================================================================
import octoprint.plugin


class MnemosyneumThemePlugin(octoprint.plugin.AssetPlugin):
    def get_assets(self):
        return {"css": ["css/mnemosyneum.css"]}


def _theme_css(*args, **kwargs):
    """The login page and OctoPrint's standalone dialogs load no plugin assets; these
    hooks hand them the same stylesheet (OctoPrint >= 1.5)."""
    # Relative to /login/ (and the dialog pages one level down): "plugin/..." would resolve to
    # /login/plugin/... and 404 -- found on the real OctoPrint 2.0.1.
    return ["../plugin/mnemosyneum_theme/static/css/mnemosyneum.css"]


__plugin_name__ = "Mnemosyneum Theme"
__plugin_pythoncompat__ = ">=3,<4"
__plugin_implementation__ = MnemosyneumThemePlugin()
__plugin_hooks__ = {
    "octoprint.theming.login": _theme_css,
    "octoprint.theming.dialog": _theme_css,
}
