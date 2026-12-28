# Sound library: collecting sounds and words

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/tonbibliothek.md)

Cut noises, quotes and single words out of videos, podcasts, radio stations and your own files. Every sound gets a name,
properties, a description and its source. You can play it on the page, on a speaker and by voice.

---

## Requirements

- The tile **Sound library** on the dashboard and an administrator key
- For "Spiel …" on speakers: [Music Assistant](music-assistant.md)
- For quick text recognition and voices: the building block **tonbibliothek** (models, up to 1.6 GB). Without it the
  recognition runs more slowly on the processor

---

## Step by step

### Cutting a sound

1. Paste a link into the field at the top and tap **Go**: YouTube and many other sites, a podcast (then choose an episode), a
   radio station (then choose the duration) or a sound file. **Choose a file** opens one of your own.
2. Choose the place: drag the handles on the waveform, or tap **Start here** and **End here** while listening. For speech the
   text is shown below. A tap on a sentence selects it, after that single words, too.
3. Enter name and properties, **Save**. **Suggest** fills in both.

### Collecting a word from many podcasts

1. Enter a word instead of a link, for example "Spion".
2. Choose suitable episodes and tap **Collect**. Each episode takes about a minute.
3. The places end up in the library, with the sentence, the podcast and, if it can be recognised, the name of the speaker.
   Without **Save at once** you listen first and keep what you like.

### By voice

The commands are German:

| You say | What happens |
|---|---|
| "Spiel den Ruf eines Raben" | finds the matching sound and plays it on the device you asked |
| "Schneide Kaffee, gesprochen von Felix Lobrecht, aus der aktuellen Folge Gemischtes Hack" | listens to the episode and saves the best place |
| "Schneide den Satz mit Inflation aus den letzten fünf Folgen Lage der Nation" | whole sentences from several episodes |
| "Sammle das Wort Spion aus mehreren Podcasts" | collects from different voices |

You get a notification when it is done. Music goes on by itself after a sound.

---

## How well does it work?

Tested on 2026-12-28: "Spion" from six podcasts, 24 places from about 15 voices, all 24 cut cleanly.

**Names are guesses.** The system does not compare voices with known people. It only gives a name if the person is
introduced or addressed in the episode, otherwise only the role or nothing is shown.
For translated guests, the voice under the name can be that of the interpreter.

---

## Privacy and copyright

- Opened material is processed in isolation and **deleted one day after its last use**, podcast episodes at once when
  collecting. Proof: `sudo python3 scripts/ton-check.py`.
- The library is on your own server in the folder **Tonbibliothek**, not in the knowledge base and not in Git.
- When collecting, only the word or the name of the podcast goes to the directories of Apple and fyyd.
- Other people's recordings are usually protected. The collection is meant for private use.

---

## Common problems

| Sign | Solution |
|---|---|
| "This link is copy-protected" | Spotify and Apple hand out no sound. Often the page suggests the openly available podcast |
| "… habe ich dort nicht gehört" | The word is not said in the episode. "aus den letzten fünf Folgen" searches further |
| "sagt dort nicht …, sondern …" | The word is said, but by somebody else. The places are on the page |
| "Spiel …" plays music instead of the sound | Add "Ruf", "Geräusch" or "Ton", or say the exact name of the sound |

---

## Undo

Tap a sound and choose **Delete**. Deleting the folder **Tonbibliothek** removes the whole collection.

---

## Further reading

- [Music Assistant](music-assistant.md)
- [Notifications](mitteilungen.md)
