# Compendium

A companion for the book you are in: ask questions, look up people and catch up, without spoilers. It only uses what comes before your place.

Working name, early days, no release yet.

- **Any EPUB** (no copy protection): add it on the page and pick the last chapter you finished. Only finished chapters are used.
- **Audiobooks**, optional: with [Storyteller](https://storyteller-platform.gitlab.io/storyteller/) readalouds and/or [Audiobookshelf](https://www.audiobookshelf.org/), your place is followed to the sentence.
- **AI**: local through Ollama, or Claude with your own key.
- **Character sheet** for LitRPG: needs rules per series. So far there is one series.

Python standard library only. Copy `compose.example.yml` to `compose.yml`, make a `data` folder that user 1000 can write to, and start it. There is no login yet, so don't put it on the internet.

## How spoilers are kept out

Every sentence has a time from which it may be seen, and every query cuts at your place (`View` in `app/server.py`). With audio that is when the sentence has been heard. Without audio it is the end of its chapter on an estimated clock (`app/epub.py`). `tests/spoil_plain.py` walks through a book and checks everything the page shows and everything an AI is sent.

## Before the first release candidate

- Character sheets for more than one series
- Other AI servers, and separate choices for preparation and questions
- A login
