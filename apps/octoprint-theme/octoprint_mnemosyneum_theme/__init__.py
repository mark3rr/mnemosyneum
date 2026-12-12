# =============================================================================
# OctoPrint plugin "Mnemosyneum Theme" -- OctoPrint in the Mnemosyneum look
# -----------------------------------------------------------------------------
# Adds one stylesheet (static/css/mnemosyneum.css) to every OctoPrint page:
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


__plugin_name__ = "Mnemosyneum Theme"
__plugin_pythoncompat__ = ">=3,<4"
__plugin_implementation__ = MnemosyneumThemePlugin()
