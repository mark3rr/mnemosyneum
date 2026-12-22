/*
 * Mnemosyneum Fire-TV-App (ADR-0199).
 * -----------------------------------------------------------------------------
 * Was:   Eine Vollbild-WebView, die das Mnemosyneum-Dashboard
 *        (strings.dashboard_url) auf dem Fernseher zeigt -- derselbe Inhalt wie
 *        im Browser/der PWA, nur fuer den 10-Fuss-Blick und die Fernbedienung.
 * Wie:   Reine Activity + WebView, keine AppCompat/Leanback-Abhaengigkeiten.
 *        Das Dashboard liefert eigene Kacheln als <a>-Links -> das D-Pad der
 *        Fernbedienung navigiert nativ zwischen ihnen (WebView-Fokus).
 * Vertrauen: Das Server-Zertifikat ist privat; die CA ist in der App gebuendelt
 *        (res/raw/mnemo_root_ca.pem, network_security_config) -> kein System-Zert
 *        noetig, keine Warnung.
 * Siehe: apps/android/MnemoTV/README.md, docs/wiki/03-system/android-toolchain.md
 */
package de.mnemosyneum.tv

import android.app.Activity
import android.os.Bundle
import android.view.KeyEvent
import android.view.View
import android.view.WindowManager
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.TextView

class MainActivity : Activity() {

    private lateinit var web: WebView
    private lateinit var fehler: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // Der Fernseher soll nicht in den Ruhezustand gehen, solange das
        // Dashboard laeuft (Dauer-Statusanzeige).
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        val wurzel = FrameLayout(this)

        // --- WebView einrichten --------------------------------------------
        web = WebView(this).apply {
            @Suppress("SetJavaScriptEnabled")
            settings.apply {
                javaScriptEnabled = true          // Dashboard ist eine Web-App
                domStorageEnabled = true          // localStorage (Tab-Status u.a.)
                databaseEnabled = true
                loadWithOverviewMode = true
                useWideViewPort = true
                cacheMode = WebSettings.LOAD_DEFAULT
                mediaPlaybackRequiresUserGesture = false
                mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            }
            isFocusable = true
            isFocusableInTouchMode = true
            setBackgroundColor(0xFF060912.toInt())

            webChromeClient = WebChromeClient()
            webViewClient = object : WebViewClient() {
                // In-App bleiben: alle eigenen Links in der WebView oeffnen.
                override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean = false

                override fun onReceivedError(v: WebView, r: WebResourceRequest, e: WebResourceError) {
                    // Nur den Hauptrahmen als Fehler zeigen, nicht jede Teilressource.
                    if (r.isForMainFrame) zeigeFehler(true)
                }

                override fun onPageFinished(v: WebView, url: String) {
                    zeigeFehler(false)
                }
            }
        }
        wurzel.addView(web, FrameLayout.LayoutParams(-1, -1))

        // --- Fehler-/Offline-Hinweis (anfangs versteckt) --------------------
        fehler = TextView(this).apply {
            text = getString(R.string.laden_fehler)
            setTextColor(0xFFA5B3CF.toInt())
            textSize = 20f
            setPadding(64, 64, 64, 64)
            visibility = View.GONE
        }
        wurzel.addView(fehler, FrameLayout.LayoutParams(-1, -2))

        setContentView(wurzel)
        versteckeSystemleisten()
        web.loadUrl(getString(R.string.dashboard_url))
        web.requestFocus()
    }

    private fun zeigeFehler(an: Boolean) {
        fehler.visibility = if (an) View.VISIBLE else View.GONE
        web.visibility = if (an) View.GONE else View.VISIBLE
    }

    /** Immersives Vollbild: System-/Navigationsleisten ausblenden. */
    private fun versteckeSystemleisten() {
        @Suppress("DEPRECATION")
        window.decorView.systemUiVisibility = (
            View.SYSTEM_UI_FLAG_FULLSCREEN
                or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                or View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                or View.SYSTEM_UI_FLAG_LAYOUT_STABLE
            )
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) versteckeSystemleisten()
    }

    // Fernbedienung: Zurueck geht in der Seite zurueck; auf der Startseite
    // beendet es die App. Menue-Taste laedt neu (praktisch bei Netzhaengern).
    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean {
        when (keyCode) {
            KeyEvent.KEYCODE_BACK -> {
                if (web.canGoBack()) { web.goBack(); return true }
            }
            KeyEvent.KEYCODE_MENU -> { web.reload(); return true }
        }
        return super.onKeyDown(keyCode, event)
    }

    override fun onPause() { super.onPause(); web.onPause() }
    override fun onResume() { super.onResume(); web.onResume(); versteckeSystemleisten() }
    override fun onDestroy() { web.destroy(); super.onDestroy() }
}
