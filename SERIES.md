# Add a character sheet for a series

The sheet is made from what a book prints: status screens and messages like "Your Baking skill is now level 4!". There is no AI in it. One file per series says what those lines look like. You need the books as EPUB, Python 3.12, and no server.

1. Copy a file from `app/series` that looks like your series (`threadbare.json` for messages only, `mage-tank.json` for sheets with headings, `randidly-ghosthound.json` for lists on one line).
2. Try it on your own books:

       python app/try_series.py my-series.json "Book 1.epub" "Book 2.epub"

   It shows what was found, lines that look like messages but weren't used, numbers that would go down (often somebody else's), and the sheet at the end.
3. Repeat until the last screen in the last book and the sheet say the same.
4. To use it yourself, put the file in the folder `series` next to the database (`data/series`) and restart. Sheets are made again; books aren't imported again. A file there takes the place of one that comes with Compendium.
5. To share it, put it in `app/series`, add `examples`, run `python tests/series_check.py` and open a pull request.

**Never put text from a book in a file, a test or a pull request.** Patterns with blanks and names of skills are fine; examples are made up.

## The file

```json
{
  "series": "The Night Baker",
  "hero": "Ann Lee", "first": "Ann", "pronouns": ["she", "her"],
  "reader": "messages",
  "groups": [{"id": "skill", "name": "Skills", "one": "Skill"}],
  "messages": [
    {"is": "row", "row": "Class", "line": "You are now a level {level} {name}!"},
    {"is": "skill", "group": "skill", "line": ["Your {name} skill is now level {level}!", "You have learned {name}!"]}
  ],
  "examples": [
    {"lines": ["You are now a level 3 Baker!", "You have learned Kneading!"],
     "gives": {"levels": {"Baker": 3}, "skills": {"Kneading": ""}}}
  ]
}
```

| | |
|---|---|
| `series`, `also` | The name, and other names for it. Capitals, "The" and "series" don't matter. |
| `hero`, `first`, `pronouns` | Full name, the name the book mostly uses, and two words such as `["they", "them"]`. |
| `reader` | `messages` for a new series. The others (`levels`, `rarities`, `screens`, `long-screens`) belong to the five oldest files. |
| `about` | A note for whoever reads the file. |
| `groups` | The tabs: an `id` for use in the file, a `name` for the tab, `one` for a single item. Titles and achievements use the group `title`, which always exists; `titles` and `title` change its name. |
| `rows` | The big levels at the top: a list of the `row` names in order, or `"each"` when every class or job has a level of its own. |
| `stats` | A list of names, or names with short forms: `{"Vitality": ["Vit"]}`. |
| `facts` | Order of the plain facts, such as race. |
| `order` | A ladder of ranks from low to high, for books without numbers. |
| `same` | Lists of names that are the same thing. |
| `skip`, `ignore_in_names` | Words that mean "empty", and bits to leave out when comparing names. |

## Lines

A line is written as the book prints it, with blanks. Capitals and a `.` or `!` at the end don't matter, and any dash matches any dash.

`{name}` a name · `{level}` `{number}` `{percent}` `{was}` numbers, also "nine" · `{stat}` one of your stats · `{text}` the rest · `{any}` anything, not kept · `{rank}` or any other word: a few words, to use in `mark`, `kind`, `group` or `value` · `{name=Bread|Cake}` only these. `regex:` in front makes the line a regular expression.

What a message `is`:

- `row`: a level at the top. `row` is its label.
- `skill`: something on a tab. `group` says which. `mark` is shown when there is no level: `"{rank}, {percent}%"`. `known: true` only changes what is already on the sheet.
- `stat`: a block of stats. It counts only when it is complete and none goes down, so that other people's stay out.
- `fact`, `text` (a description), `lost`, `rename` (`{old}` and `{name}`).

When a stat only comes up in a sentence, give its message `one: true` and `anywhere: true`, and a `note` such as `without gear` when that number leaves something out. Match the exact wording, because other people's stats are mentioned the same way.

Also possible: `books: [1, 2]` (only these numbers), `anywhere: true` (part of a sentence), `unless_before` (not when one of the two lines before looks like this), and `text_max` with `text_until` or `text_keep` for a description on the lines after it.

## Whole sheets

`sheet` has a `start` line, `lines` as above for the top part, and `sections`: a heading with the group its items belong to, and `item`, what an item looks like. `split` is for items on one line (`"split": "|"`). `null` skips a section. Something that isn't in its section any more is shown as gone, unless the section has `partial: true`.

## Whose message is it?

In some books everybody gets the same messages. `mine` sorts that out:

- `{"near": 3}`: the main character is named at most three lines away.
- `{"names": {"Baker": true, "Singer": [2]}}`: one of the messages next to each other names a class or skill of theirs; `[2]` means only in book 2. A run in which somebody speaks doesn't count.

## Spoilers

Everything on a sheet is timed at the line it comes from, and a whole sheet at its last line. Nothing shows before that has been heard. `tests/series_check.py` checks this for your examples.

## Sharing it

Send it as a pull request. By doing that you agree that it is shared under the same license as the rest (AGPL-3.0). Only the rules go in: no book text beyond the short fixed messages they look for.
