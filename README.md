# Compendium

A companion for the book you are in: ask questions, look up people and catch up, without spoilers. It only uses what comes before your place.

Working name, early days, no release yet.

- **Any EPUB** (no copy protection): add it on the page and pick the last chapter you finished. Only finished chapters are used.
- **Audiobooks**, optional: with [Storyteller](https://storyteller-platform.gitlab.io/storyteller/) readalouds and/or [Audiobookshelf](https://www.audiobookshelf.org/), your place is followed to the sentence.
- **AI**, your choice, set on the page: local through [Ollama](https://ollama.com), Claude with your own key, or any server with an OpenAI-style address (LM Studio, llama.cpp, most cloud services). Answering questions and preparing books are separate choices.
- **No AI** works too: search finds the book's own lines, up to your place.
- **The book's own lines** are shown under each answer, picked without AI, so a wrong answer is easy to spot.
- **Character sheet** for LitRPG: needs rules per series. There are three kinds so far: skills with levels (Azarinth Healer), skills with rarities (The Primal Hunter), and whole status screens (Hell Difficulty Tutorial, Defiance of the Fall, Welcome to the Multiverse). The last kind is described as plain data in `app/screens.py`, so a similar series mostly needs a new entry there; very long screens with one item per line are read by `app/longscreens.py`. `tests/screens_check.py` compares a sheet with every screen in the books.

Python standard library only. Copy `compose.example.yml` to `compose.yml`, make a `data` folder that user 1000 can write to, and start it. There is no login yet, so don't put it on the internet.

## How spoilers are kept out

Every sentence has a time from which it may be seen, and every query cuts at your place (`View` in `app/server.py`). With audio that is when the sentence has been heard. Without audio it is the end of its chapter on an estimated clock (`app/epub.py`). `tests/spoil_plain.py` walks through a book and checks everything the page shows and everything an AI is sent.

## Which AI

"Test this AI" in Settings tries a model on a small made-up story: are the answers right, does it admit what the story doesn't say, can it prepare a book, and how long would yours take. A local model needs room for about 32,000 tokens at once (`LOCAL_CONTEXT`).

Books are prepared in the background: a summary, people, places and things for each chapter, and an index that helps questions find the right lines. Paid services do the whole current book right away; a local model does finished chapters first and the rest at night.

Settings also has when the next book of a series is prepared: when you start it, when you finish the one before it, when a set percent of that one is left, or only when you ask. A button prepares it right away with any of them.

With Claude, up to six jobs run at the same time (`AT_ONCE`); people, and places and things, still go chapter by chapter because each builds on the one before. A series you finished earlier is only prepared when you ask for it.

## Before the first release candidate

- Character sheets for more series
- A login
