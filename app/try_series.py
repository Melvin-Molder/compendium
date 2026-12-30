"""Try a file for app/series on your own books, without a server or database:
    python app/try_series.py app/series/my-series.json "Book 1.epub" "Book 2.epub" …
Shows what was found, lines that look like messages of the game but weren't used, and the sheet at the end of the last book. All of it stays on your computer."""
import os, re, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epub, ingest, longscreens, messages, series, sheet
SIGNS = re.compile(r"^[\[<{]|\b(?:level|lvl|skill|class|title|achievement|rank)\b.*\d|^[A-Z][\w ]{2,24}: ?\[?\d|(?:gained|learned|obtained|unlocked|acquired).*[!\]]$", re.I)


def shape(t):
    """The same for lines that differ only in names and numbers"""
    return re.sub(r"(?:_ )+_", "_", re.sub(r"\b[A-Z][\w’'-]*", "_", re.sub(r"\d[\d,.]*", "#", t[:90])))


def main(path, books):
    try:
        cfg = series.read(path)
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as e:
        sys.exit(f"{path}: {e}")
    name = cfg["series"]
    series.ALL[name], sheet.HERO[name], sheet.SHE[name] = cfg, (cfg["hero"], cfg["first"]), tuple(cfg.get("pronouns", ("they", "them")))
    ev, unused, count = [], defaultdict(list), Counter()
    for n, b in enumerate(books, 1):
        paras = ingest.paragraphs((s[0], s[1], s[4], s[3]) for s in epub.read(b)[2])
        got = sheet.parse(paras, name, float(n))
        print(f"book {n}: {os.path.basename(b)}: {len(paras)} paragraphs, " + (", ".join(f"{v} {k}" for k, v in Counter(e[3] for e in got).items()) or "nothing found"))
        ev += [([float(n), e[1], e[2]], e[3], e[4]) for e in got]
        used = {e[0] for e in got}
        for p in paras:
            if p[0] not in used and len(p[3]) < 160 and p[3][:1] not in "“\"" and SIGNS.search(p[3]):
                count[shape(p[3])] += 1
                unused[shape(p[3])].append((n, p[3][:110]))
    out = []
    s = messages.fold(ev, cfg, out) if cfg["reader"] == "messages" else sheet.fold(ev, name)
    print("\nLines that look like messages but gave nothing by themselves (lines of a sheet are listed here too):")
    for k, v in count.most_common(25):
        print(f"  {v:4}x  book {unused[k][0][0]}: {unused[k][0][1]}")
    if out:
        print("\nLeft out because a number would go down (somebody else's, or a wrong pattern?):")
        for w, why in out[:25]:
            print(f"  book {w[0]:g}: {why}")
    print(f"\nSheet of {s['name']} at the end:")
    for c in s["classes"]:
        print(f"  {c.get('label') or ''} {c['name']}: {c['lvl']}")
    for part, d in (("stats", {k: v["value"] for k, v in s.get("stats", {}).items()}), ("facts", s.get("facts", {}))):
        if d:
            print(f"  {part}: " + ", ".join(f"{k} {v}" for k, v in d.items()))
    for g, title in [[0, s.get("titles", "Titles")], *s.get("groups", [])]:
        l = [k for k in s["skills"] if k.get("slot") == g]
        if l:
            print(f"  {title} ({len(l)}): " + ", ".join(f"{k['name']} {k.get('rarity') or ''}".strip() for k in l))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1], sys.argv[2:])
