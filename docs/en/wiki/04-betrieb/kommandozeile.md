# Command line in the dashboard

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/kommandozeile.md)

Enter commands on the server without an SSH app such as Termius: in the browser, in the iPhone and the Mac app, at home
and on the road over the VPN.

---

## Goal

You open a command line (CLI) of your server in the dashboard, run commands and lock it again.

---

## Requirements

- You are an administrator.
- The dashboard has a **password**: [Privacy](datenschutz.md) → "Password for the dashboard". Without a password the command
  line stays closed, because it gives **full access to the server**.

---

## Step by step

1. Open the **"Command line"** tile (group System).
2. Enter the dashboard password, **"Open"**. If your password manager knows it, Face ID fills it in.
3. Type a command and press Enter. Or tap a **quick command**: System check, Status, Sign in to Claude, Load, Disk space.
4. Done? Tap the **lock** at the top right.

The bar at the bottom has the keys a phone lacks: Esc, Tab, Ctrl, ^C (cancel), arrows, Paste and special characters. It can
be moved sideways. **Ctrl** applies to the next key: Ctrl, then `c`. **A−** and **A+** change the text size.

**Two windows:** "Server" is the command line. "Claude" shows the running Claude session of this server, if it has one.

**Phone locked or connection lost?** The page reconnects by itself and everything is as it was. Long commands keep running
on the server, too.

---

## Verification

After **"System check"** the output ends with "Ergebnis: keine Probleme gefunden." (no problems found).

---

## Common problems

- **"Set a password for the dashboard first":** see the requirements.
- **It asks for the password again:** the command line locks 30 minutes after the last input, after 12 hours at the latest,
  and when the service restarts. Your commands keep running.
- **Older output is missing:** swipe up or tap **"Page ↑"**. `q` takes you back to the input.
- **`top` or a manual does not close:** type `q`, otherwise **^C**.

---

## Security

Two locks: the administrator access, and the password once more for every opening. Wrong attempts have to wait longer and
longer. Typed commands and output are not logged. The lock page shows when and with which device it was last opened. The page
cannot be reached from the internet, only in your own network and over the VPN.

---

## Undo

`exit` ends a running session. Without a dashboard password the command line is locked completely.

---

## Further reading

- [Privacy](datenschutz.md) — dashboard password, signed-in browsers
- [VPN access](vpn-zugriff.md) — the dashboard on the road
- [Working with mnemo](../06-mnemo/arbeiten-mit-mnemo.md) — the most important commands
- Technical: `scripts/jobs/kommandozeile.py`, ADR-0232
