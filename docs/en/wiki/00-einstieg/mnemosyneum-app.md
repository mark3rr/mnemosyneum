# Mnemosyneum app on the iPhone

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/00-einstieg/mnemosyneum-app.md)

Mnemosyneum can be placed on the home screen like its own app: with a tab bar
at the bottom (Start, Chat, Knowledge, Health, Jobs, More), a notice when there
is no connection and, if you like, notifications when a job finishes or a
backup fails.

---

## Goal

After this article the Mnemosyneum app is installed on your iPhone, your API
key is stored in it and – if you want – push notifications are switched on and
verified with a test message.

---

## Requirements

- iPhone with **iOS 16.4 or newer** (for notifications; the app itself also
  runs on older versions)
- The Mnemosyneum root certificate is installed and fully trusted (see
  [Installing the certificate on iPhone/iPad](../04-betrieb/zertifikat-iphone-ipad.md))
- Away from home: the VPN connection to your home network (see
  [VPN access](../04-betrieb/vpn-zugriff.md))
- Your API key (the same as on the Jobs/Knowledge/Backup pages, kept in
  Vaultwarden)

---

## Step by step

### 1. Install the app

1. Open **Safari** (not Chrome etc. – only Safari can install web apps with
   notifications) and go to the start page:
   - at home on Wi-Fi: `https://mnemo-start.local/`
   - via VPN: `https://mnemo-start.fritz.box/` (name resolved by your own DNS)
   - if the name does not resolve via VPN: `https://<server-ip>:1443/`
2. Tap **Share** at the bottom (square with an arrow pointing up).
3. Choose **Add to Home Screen**. Keep the name "Mnemosyneum" and tap **Add**.
4. From now on open the app via the new icon on the home screen.

The app remembers the address you installed it from. If you install it via a
name that works both at home and via VPN, it works everywhere. If you often have
name resolution problems away from home, install it via the port address
`:1443`.

### 2. Store your API key

iOS keeps the installed app's data separate from Safari – a key already saved
in Safari is **not** available in the app.

1. In the app, tap **Mehr** (More) → **Mitteilungen** (Notifications) at the
   bottom, then **Gerät an- oder abmelden** (add or remove a device).
2. Paste the API key and tap **Merken** (Remember).

The key then applies to all pages of the app (Knowledge, Health, Jobs,
Backup …).

### 3. Switch on notifications (optional)

1. On the same page (**App & Benachrichtigungen**) tap **Aktivieren**
   (Activate).
2. iOS asks whether "Mnemosyneum" may send notifications → **Allow**.
3. Tap **Testnachricht** (test message). After a few seconds a notification
   "Testnachricht – Benachrichtigungen funktionieren." appears.

After that Mnemosyneum reports on its own:

| Event | Notification | Tapping opens |
|---|---|---|
| Sprint/task finished | "Task fertig" + title | Jobs |
| Sprint/task failed | "Task fehlgeschlagen" + title | Jobs |
| Backup run failed | "Backup fehlgeschlagen" + job and error | Backup |

Notifications also work when the app is closed and the iPhone is **not**
connected to the VPN – they travel through Apple's push service. The content is
end-to-end encrypted; Apple only sees that a message for your device is on its
way.

### Using the app

- **Tab bar at the bottom:** Start (dashboard), Chat, Knowledge, Health, Jobs
  and **More** (Backup, Smart Home, Chat import, iCloud, Wiki, Notifications).
- **Chat, wiki and smart home** are separate applications (Open WebUI,
  MediaWiki, Home Assistant) and open in their own window; **Done** at the top
  left takes you back to the app. For Home Assistant the official Home
  Assistant app is also worthwhile.
- **No connection?** Instead of an empty page you see a notice ("VPN on?") with
  an alternative address and a **Retry** button.

---

## Expected result

- A Mnemosyneum icon on the home screen that starts without Safari's address
  bar.
- The tab bar at the bottom of every app page; the current section is
  highlighted.
- The page **App & Benachrichtigungen** says "Läuft als installierte App."
  (running as installed app) and – after activating – "Aktiv auf diesem
  Gerät." (active on this device), with your device in the list of registered
  devices.

---

## Troubleshooting

| Problem | Cause / solution |
|---|---|
| "Aktivieren" is greyed out, text "only possible in the installed app" | The page is open in Safari, not in the app. Open the app from the home screen. |
| "Mitteilungen sind blockiert" (notifications blocked) | You tapped "Don't Allow" earlier. iOS Settings → Notifications → Mnemosyneum → Allow Notifications. |
| "missing or invalid X-Mnemo-Api-Key" | The key is missing or wrong in the app – repeat step 2. |
| "Benachrichtigungen sind nur für Verwalter-Zugänge" | Family keys (health only) may not subscribe to job/backup notifications. |
| Test message: "Kein Gerät erreicht" (no device reached) | The subscription expired (e.g. app reinstalled). Tap **Aktivieren** again. |
| Certificate warning on first visit | Root certificate missing or not fully trusted, see requirements. |
| App always shows the offline notice | VPN off or name doesn't resolve → reinstall the app via the port address `:1443` (see step 1). |

---

## Undo

- **Turn off notifications:** single services under **Mehr** →
  [**Mitteilungen**](../02-dienste/mitteilungen.md), a whole device there via **Gerät an- oder abmelden** → **Auf diesem
  Gerät abmelden** (unsubscribe this device) – or switch off notifications for
  Mnemosyneum in iOS Settings.
- **Remove the app:** long-press the icon on the home screen → **Remove App**.
  The subscription on the server expires automatically on the next send
  attempt.

---

## Further reading

- [Backups](../04-betrieb/backups.md) – setting up backup jobs
- [VPN access](../04-betrieb/vpn-zugriff.md) – connecting from away
