# Games and Mnemo-Boy

Your game collection on your own server, sorted by console. With it over 1,000 free games to browse, and the **Mnemo-Boy**: a
handheld with Recalbox that gets its games over Wi-Fi and, if you like, looks like Mnemosyneum.

---

## Status (2026-12-29)

**Tested:** collection, free games and search in the browser, on a phone as well. On the real handheld (Retroflag GPi Case, Pi
Zero W, Recalbox 9.2.3): copying games, installing the design, the menu, and the detection of the buttons.

**DOS classics:** Cosmo's Cosmic Adventure and Holiday Lemmings 1994 start on the device. Cosmo reaches about 80 percent of
full speed.

**Not tested on the device yet:** the buttons of the DOS games, backing up saved games, and getting the former design back.

---

## Requirements

- The tile **Games** on the dashboard and an administrator key
- For the handheld: Recalbox 9.2 or newer in the same Wi-Fi, and the building block **spiele** in the installer

---

## Step by step

### Collecting games

- **Free games:** tab **Free games**, search or choose a console on the left, tap a game, **Add to library**. The games come from
  the [Homebrew Hub](https://hh.gbdev.io), their developers publish them for free. They exist for Game Boy, Game Boy Color, Game
  Boy Advance and NES.
- **DOS classics:** in the same tab, more than 370 games of [RGB Classic Games](https://www.classicdosgames.com) that may be
  passed on. "Shareware" means that the first part is free, "freeware" is the complete game. Of Lemmings, for example, there are
  the demo and the Christmas editions.
- **Wishes:** just write what you want, even roughly: "cosmos cosmic adventure" or "something like Super Mario". The local
  language model picks fitting ones from the list. It runs on your server. What you type also goes to the Homebrew Hub as a search
  term, unless you choose **DOS classics** on the left.
- **Your own games:** **Add games**, or drop files into the window. Mnemosyneum recognises the console by the file ending, of a
  ZIP file by its content.

There is deliberately no search for commercial games. Copies of them from the net are not allowed, even if you own the cartridge.
Add only games you may back up yourself, or free ones.

### Onto the Mnemo-Boy

The quickest way: tap **Load and install** at a free game. If the handheld is off, the game waits and follows by itself as soon
as it is on. Then switch the device off and on once, and it is in the list with picture and description.

For the whole library:

1. Switch the handheld on and connect it to the Wi-Fi.
2. Open the tab **Mnemo-Boy**. It shows what is on the device.
3. Tap **missing games: copy them**, or open a single game in the library and choose **To Mnemo-Boy**.
4. On the device press **START** and update the games list.

**Fetch** brings a game from the device into the library, **Back up saved games** puts all of them on the server, one folder per
day.

### Buttons for DOS games

DOS games know a keyboard, the handheld has buttons. The local model reads the instructions of the game and proposes an
assignment. If they say nothing, the usual one counts: A = Ctrl, B = Alt, X = space, Y and START = Enter, SELECT = Esc, L = Y,
R = N. Lemmings is played with the D-pad as a mouse; START chooses the graphics at the beginning.

To change it: open the game in the library, **Buttons**, choose, **Save buttons**, then **To Mnemo-Boy**.

### The Mnemo design

In the same tab, **Install the Mnemo design** installs three things: a menu in pixel graphics with glitches and an old tube, a
start film with the start sound of Mnemo-Terminal and Mnemo-Voice, and two calm synthesizer pieces as background music. It takes
about two minutes, then switch the device off and on once.

Pictures and music are calculated and may be passed on. The sources are in `apps/mnemo-boy`.

---

## Verification

After copying, the tab **Mnemo-Boy** shows your games and the free space.

---

## Common problems

| Sign | Solution |
|---|---|
| "Mnemo-Boy is not there" | switch it on, check the Wi-Fi; enter its IP address with **Change address** (Recalbox shows it under START → network) |
| Copied, but not in the list | on the device START → update the games list, or restart |
| "Mnemo-Boy cannot use …" | the file ending belongs to no console of the list |
| GPi Case: there is a picture, but no button and no sound | Is a charging cable in the Micro USB port of the Pi? Pull it out. The buttons use the same line, and many chargers block it. Power only from batteries or the round socket of the case |
| Super Nintendo, Game Boy Advance or a DOS game stutters | the Pi Zero W is partly too slow for them, above all for DOS games from 1994 on |
| A button does the wrong thing in a DOS game | change the buttons, see above |

**Security:** Recalbox shares its folder in the home network without a password. Anybody in the same Wi-Fi can read and change it.

---

## Undo

- **Former design** in the tab **Mnemo-Boy** chooses what was set before. The files stay on the device. The settings from before
  are also kept as a copy on the server (`Spiele/.spielstaende/recalbox.conf`).
- **Delete** in the library removes only the file on the server, **Remove** only the one on the device.

---

## Further reading

- [Sound library](tonbibliothek.md)
- [Mnemo-Terminal](../11-extra-projekte/mnemo-terminal.md)
