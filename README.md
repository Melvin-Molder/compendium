# Compendium

A companion for the book you are in: ask questions, look up people and catch up, without spoilers. It only uses what comes before your place.

Working name, early days, no release yet.

- **Any EPUB** (no copy protection): add it on the page and pick the last chapter you finished. Only finished chapters are used.
- **Audiobooks**, optional: with [Storyteller](https://storyteller-platform.gitlab.io/storyteller/) readalouds and/or [Audiobookshelf](https://www.audiobookshelf.org/), your place is followed to the sentence.
- **AI**, your choice, set on the page: local through [Ollama](https://ollama.com), Claude with your own key, or any server with an OpenAI-style address (LM Studio, llama.cpp, most cloud services). Answering questions and preparing books are separate choices.
- **No AI** works too: search finds the book's own lines, up to your place.
- **The book's own lines** are shown under each answer, picked without AI, so a wrong answer is easy to spot.
- **Character sheet** for LitRPG: made from what the book prints, without AI. Each series is one file in `app/series`: Azarinth Healer, The Primal Hunter, Hell Difficulty Tutorial, Defiance of the Fall, Welcome to the Multiverse, The Wandering Inn, He Who Fights with Monsters, Mage Tank, The Legend of Randidly Ghosthound, Threadbare and Dungeon Crawler Carl. Another series usually needs only a new file, no code: [SERIES.md](SERIES.md) explains how. Files of your own go in the folder `series` next to the database.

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

4. Open `http://localhost:8200`, or the address of the machine it runs on with `:8200` behind it. Do this right away: whoever opens it first picks the password.
5. Press "Add a book", choose an EPUB and pick the last chapter you finished.

That is all for reading without AI. To add more:

- **AI**: open Settings on the page. Claude or another server only needs its key or address there. For Ollama, set `OLLAMA_URL` in `compose.yml`.
- **Audiobooks**: fill in the Storyteller and Audiobookshelf lines in `compose.yml`. From Storyteller it takes the finished readalouds that are part of a series. The first start then takes about 2 seconds per book, and the page opens after that.

After a change in `compose.yml`, run `docker compose up -d` again.

**Updating**: `git pull`, then `docker compose restart`. Your books and settings stay in `data`; copy that folder to keep a backup, with the app stopped.

**It doesn't start?** `docker compose logs` says why.

## Login

The first time you open the page you pick a password, or "Use without a login". Settings > Login changes it later.

- **No login**, picked before the first start: `LOGIN=none`. Everyone who can reach the page can then use it, so keep it on your own network.
- **Single sign-on** with Pocket ID, Authentik, Keycloak or another OpenID Connect service. Make a client there with the callback address `https://your-address/oidc/callback` and set:
  - `PUBLIC_URL`: the address you open Compendium at
  - `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` (leave the secret out for a public client)
  - `OIDC_USERS`: who may sign in, as user ids or e-mail addresses with commas between them. `*` is everyone the service lets through: fine when the client there is limited to a group, never with a service anyone can join, such as Google. An address only counts if the service says it is confirmed.
  - `OIDC_NAME`: the name on the button, such as `Pocket ID`

  You can set a password besides it. If something is missing, the site stays closed and the page says what.
- **Forgot the password**: delete `login.json` in the data folder and open the page.

A sign-in lasts until you haven't used it for 90 days. There is one library and one place in each book: everyone who signs in shares them. On the internet, put it behind a proxy with https.

## How spoilers are kept out

Every sentence has a time from which it may be seen, and every query cuts at your place (`View` in `app/server.py`). With audio that is when the sentence has been heard. Without audio it is the end of its chapter on an estimated clock (`app/epub.py`). `tests/spoil_plain.py` walks through a book and checks everything the page shows and everything an AI is sent.

## Which AI

"Test this AI" in Settings tries a model on a small made-up story: are the answers right, does it admit what the story doesn't say, can it prepare a book, and how long would yours take. A local model needs room for about 32,000 tokens at once (`LOCAL_CONTEXT`).

Books are prepared in the background: a summary, people, places and things for each chapter, and an index that helps questions find the right lines. Paid services do the whole current book right away; a local model does finished chapters first and the rest at night.

Settings also has when the next book of a series is prepared: when you start it, when you finish the one before it, when a set percent of that one is left, or only when you ask. A button prepares it right away with any of them.

With Claude, up to six jobs run at the same time (`AT_ONCE`); people, and places and things, still go chapter by chapter because each builds on the one before. A series you finished earlier is only prepared when you ask for it.

## License

Copyright (C) 2026 Melvin Molder

Compendium is free software under the [GNU Affero General Public License](LICENSE), version 3. You may use, change and share it. If you share a changed version, or let others use one over a network, you must offer them its source code under the same license. It comes without any warranty.

The license is for the code. The books, their names and their texts belong to their authors. The series files only hold the short, fixed wording of game messages they look for.

## Before the first release candidate

- A public repository
