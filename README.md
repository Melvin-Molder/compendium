# Compendium

A spoiler-free companion for the book you're reading or listening to. Ask questions, look up characters and catch up on the story. It only uses information from before your current progress.

I made it for LitRPG. These series run for many long books, with a huge cast and a main character whose levels, skills and stats never stop changing. Looking any of that up online is the quickest way to get the story spoiled. Compendium answers from the book itself, and only from the part you've already read.

It works with other books too. The character sheet is the only part made just for LitRPG.

<p>
  <img src="docs/sheet.png" width="24%" alt="The character sheet: a level 8 Baker with her stats and how much each has grown">
  <img src="docs/ask.png" width="24%" alt="A question about the story, the answer, and lines from the book under it">
  <img src="docs/people.png" width="24%" alt="The list of people met so far, with one line about each">
  <img src="docs/story.png" width="24%" alt="Summaries of the chapters that are finished">
</p>

*The first picture shows a made-up LitRPG book. The others show The Hound of the Baskervilles, up to chapter 6, prepared by a local AI.*

## Try the demo

**[compendium-demo.pages.dev](https://compendium-demo.pages.dev)**, name `guest`, password `no-spoilers`

It has two books: The Hound of the Baskervilles, and a short LitRPG story written for the demo. Change how far you are and see what appears and disappears. Your place and your questions stay in your own browser. The demo counts what is used, not who uses it: see its [privacy page](https://compendium-demo.pages.dev/privacy). There is no live AI in it: people, summaries and example answers were made beforehand by a local AI, and corrected where it was wrong.

> This is an early test version, so things can still change. Did [something go wrong](https://github.com/Melvin-Molder/compendium/issues/new?template=problem.yml)? Please tell me, also when a setup step isn't clear. Other ideas are welcome under [Issues](https://github.com/Melvin-Molder/compendium/issues).

## What it does

- **Ask** a question about the story, such as "Who is this again?" The lines from the book are shown under each answer, so you can check it yourself.
- **Catch up** after a break, or go over the last chapter (the last 15 minutes in an audiobook).
- **People** shows who everyone is and what they've done so far.
- **Story** has a summary of each chapter you've finished.
- **Tap a name** of a person, place or thing to see what you know about it so far.
- **Sheet** shows the main character's levels, skills and stats at your point in the story. Tap one to see how it grew. Main characters from your other series are there too, each at your own place in their story.

What you need for each:

| | Without AI | With AI |
|---|---|---|
| Character sheet, for the [series below](#supported-books) | Yes | Yes |
| Questions | Finds the matching lines | Answers, with the lines below |
| Catching up, people, places and things, chapter summaries | No | Yes |

## Supported books

**Everything except the character sheet works with any book**, LitRPG or not:

- **Ebooks**: any EPUB without copy protection. Add it on the page and pick the last chapter you finished.
- **Audiobooks**, optional: with [Storyteller](https://storyteller-platform.gitlab.io/storyteller/), [Audiobookshelf](https://www.audiobookshelf.org/) or both, it follows your progress by itself, down to the sentence.

**The character sheet needs rules for each series**, because every author writes status screens differently. These 11 series have them. The numbers are the books it was tested on. Later books may work too, as long as the author keeps the same layout.

Full sheets, for books that print their numbers regularly:

| Series | Books | On the sheet | Good to know |
|---|---|---|---|
| Azarinth Healer | 1–7 | Classes, levels, stats, skills, kills | |
| The Primal Hunter | 1–15 | Class, profession and race levels, stats, skills, kills | |
| Hell Difficulty Tutorial | 1–6 | Level, stats, skills, constructs, traits, kills | Some skills never get a description in the books |
| Welcome to the Multiverse | 1–12 | Levels, stats, skills, titles | New skills and titles appear at the next full status screen |
| Defiance of the Fall | 1–17 | Levels, stats, Dao, skills, titles | Levels and stats change only at a full status screen. Old skills can stay listed in later books |
| Mage Tank | 1–5 | Level, stats, skills, evolutions, achievements | Book 5 has no full status screen, so the level stays where it was |
| The Legend of Randidly Ghosthound | 1 | Stats, Soulskill, skills | |

Partial sheets, for books that print less:

| Series | Books | On the sheet | Good to know |
|---|---|---|---|
| The Wandering Inn | 1–19 | Erin's classes, levels and skills | Only what is announced: the books never print a full list |
| He Who Fights with Monsters | 1–13 | Attributes, abilities, ranks | The last full status screen is in book 6, so little changes after that |
| Threadbare | 1 | Jobs and skills with their levels | No attributes. A few gains are missing because the story never gives the number |
| Dungeon Crawler Carl | 1–8 | Level, class, achievements, some skills | Stats are last printed early in book 3 |

Is your series missing? You can usually add it with one small file and no programming. [SERIES.md](SERIES.md) explains how, and contributions are welcome. You can also [request it](https://github.com/Melvin-Molder/compendium/issues/new?template=series.yml). It does need a book that prints its numbers: series such as Cradle or Mother of Learning don't print enough for a sheet, but everything else works for them.

## Supported AI

AI is optional, and you choose it on the page:

- **Local**, through [Ollama](https://ollama.com). Nothing leaves your network.
- **Claude**, with your own key.
- **Any server that works like OpenAI's**, such as LM Studio, llama.cpp and most cloud services.

With an online service, parts of the book are sent there and you may be charged for it. You can use one AI for questions and another for preparing books. [Choosing an AI](#choosing-an-ai) has more.

## Setup

You need [Docker](https://docs.docker.com/get-started/get-docker/) with Compose, and Git. There is nothing to build: it runs on the standard Python image and needs no other packages.

1. Download it:

   ```
   git clone https://github.com/Melvin-Molder/compendium.git
   cd compendium
   ```

2. Make your own settings file and the folder for your data:

   ```
   cp compose.example.yml compose.yml
   mkdir data
   ```

   On Linux, also let the app write there: `sudo chown 1000:1000 data`

3. Start it:

   ```
   docker compose up -d
   ```

4. Open `http://localhost:8200`, or `http://<address of the server>:8200` if it runs on another machine. Do this right away: whoever opens it first picks the password.
5. Press "Add a book", choose an EPUB and pick the last chapter you finished.

That's all you need without AI. To add more:

- **AI**: open Settings on the page. Claude needs a key there, another server its address. For Ollama, set `OLLAMA_URL` in `compose.yml`.
- **Audiobooks**: fill in the Storyteller and Audiobookshelf lines in `compose.yml`. Compendium imports every finished Storyteller readaloud that is part of a series. That takes about 2 seconds per book on the first start, and the page opens once it's done.

After a change in `compose.yml`, run `docker compose up -d` again.

**Updating**: `git pull`, then `docker compose restart`. Your books and settings stay in the `data` folder. To back them up, stop the app and copy that folder.

**It doesn't start?** `docker compose logs` says why.

## Login

The first time you open the page, you pick a password or choose "Use without a login". You can change this later under Settings > Login.

- **No login**: set `LOGIN=none` to skip the question. Everyone who can reach the page can then use it, so keep it on your own network.
- **Single sign-on** with Pocket ID, Authentik, Keycloak or another OpenID Connect service. Make a client there with the callback address `https://your-address/oidc/callback` and set:
  - `PUBLIC_URL`: the address you open Compendium at
  - `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` (leave the secret out for a public client)
  - `OIDC_USERS`: who may sign in, as user ids or e-mail addresses with commas between them. `*` is everyone the service lets through: fine when the client there is limited to a group, never with a service anyone can join, such as Google. An address only counts if the service says it is confirmed.
  - `OIDC_NAME`: the name on the button, such as `Pocket ID`

  You can also set a password next to it. If something is missing, the site stays closed and the page says what.
- **Forgot the password**: delete `login.json` in the data folder and open the page.

You stay signed in until you haven't opened Compendium for 90 days. There are no separate accounts: everyone who signs in shares the same library and the same progress. If you put it on the internet, use a proxy with https.

## How spoilers are kept out

Every sentence in a book is unlocked at a certain point, and nothing past your current progress is ever looked up, shown or sent to an AI (`View` in `app/server.py`). In an audiobook, a sentence unlocks once you've heard it. In an ebook, it unlocks when you finish its chapter. `tests/spoil_plain.py` walks through a book and checks everything the page shows and everything an AI is sent.

## Choosing an AI

**Is my model good enough?** Press "Test this AI" in Settings. It tries the model on a short made-up story and tells you whether its answers are right, whether it admits when the story doesn't say, and how long preparing your book would take. A local model needs room for about 32,000 tokens at once (`LOCAL_CONTEXT`).

**Preparing a book** happens in the background. For each chapter, the AI writes a summary, notes on people, places and things, and an index that helps it find the right lines for your questions. Online services do the whole current book right away. A local model does the chapters you've finished first and the rest at night.

**The next book in a series** can be prepared when you start it, when you finish the one before it, when a certain percentage of that one is left, or only when you ask. You choose this in Settings, and a button there starts it right away.

With Claude, up to six jobs run at the same time (`AT_ONCE` changes that). A series you finished earlier is only prepared when you ask for it.

## License

Copyright (C) 2026 Melvin Molder

Compendium is free software under the [GNU Affero General Public License](LICENSE), version 3. You may use, change and share it. If you share a changed version, or let others use one over a network, you must offer them its source code under the same license. It comes without any warranty.

The license is for the code. The books, their names and their texts belong to their authors. The series files only hold the short, fixed wording of game messages they look for.
