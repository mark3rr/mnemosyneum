# A name of your own for your system

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/eigener-name.md)

Your system does not have to be called "Mnemosyneum". You can choose a name of your own during the installation or later.
Next to it you then see **"based on Mnemosyneum"** with a link to the project.

---

## Step by step

- **During the installation:** the installer asks "Wie soll dein System heißen?" (What shall your system be called?). Enter
  keeps Mnemosyneum. Without a question it works with `--name "Hugin"`.
- **Later on the dashboard:** tap **More → Change the name** at the bottom (administrator key required).
- **Later in the terminal:** `sudo python3 scripts/mnemo_name.py "Hugin"`

Allowed are 1 to 30 characters: letters, digits, spaces, dot, hyphen, `&` and apostrophe.

---

## Where the name appears

- on all pages of the dashboard, on the sign-in page and in the browser tabs
- in notifications on the phone and in the answers of the assistant
- below the app icon, if you add the web app to the home screen again **afterwards**

**Unchanged** are folders, services, addresses such as `mnemosyneum.fritz.box`, the assistant in Home Assistant, this wiki
and the apps for iPhone, Mac and Watch. All guides refer to these names. The Mnemo-Terminal has a name of its own, see its
guide.

---

## How to check

The start page shows the new name and below it "based on Mnemosyneum".

---

## Undo

Enter **Mnemosyneum** as the name again. The note then disappears.

---

## Further reading

- [Installation package](installationspaket.md)
