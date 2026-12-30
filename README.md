# Compendium

A spoiler-free companion for the book you're reading or listening to. Ask questions, look up characters and catch up on the story. It only uses information from before your current progress.

I made it for LitRPG. These series run for many long books, with a huge cast and a main character whose levels, skills and stats never stop changing. Looking any of that up online is the quickest way to get the story spoiled. Compendium answers from the book itself, and only from the part you've already read.

It works with other books too. The character sheet is the only part made just for LitRPG.

> This is an early version under a working name. There is no official release yet.

## What it does

- **Ask**: "Who is this again?", "Why did they leave the city?" The lines from the book are shown under each answer, so you can check it yourself.
- **People**: who everyone is and what they've done so far.
- **Story**: a summary of each chapter you've finished, for when you pick a book up again after a break.
- **Sheet**: the main character's level, class, skills and stats at your point in the story. It is read from the messages in the book, without AI.

## What it works with

- **Ebooks**: any EPUB without copy protection. Add it on the page and pick the last chapter you finished.
- **Audiobooks**, optional: with [Storyteller](https://storyteller-platform.gitlab.io/storyteller/), [Audiobookshelf](https://www.audiobookshelf.org/) or both, it follows your progress by itself, down to the sentence.
- **AI**, optional: a local model through [Ollama](https://ollama.com), Claude with your own key, or any server that works like OpenAI's (LM Studio, llama.cpp, most cloud services). With an online service, parts of the book are sent there and you may be charged for it.
- **No AI**: you can still search the part you've read and use the character sheet. The summaries and the people list need AI.

## Character sheets

These series have one:

- Azarinth Healer
- Defiance of the Fall
- Dungeon Crawler Carl
- He Who Fights with Monsters
- Hell Difficulty Tutorial
- The Legend of Randidly Ghosthound
- Mage Tank
- The Primal Hunter
- Threadbare
- The Wandering Inn
- Welcome to the Multiverse

Is yours missing? You can usually add a series with one small file and no programming. [SERIES.md](SERIES.md) explains how, and contributions are welcome.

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

## Before the first release candidate

- A public repository
