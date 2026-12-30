"""The series that have a character sheet: one file each in app/series, plus your own in the folder "series" next to the database.
A file of your own with the same series name takes the place of the one that comes with Compendium. How to write one: SERIES.md"""
import glob, hashlib, json, os, re
import longscreens, messages, screens

HERE = os.path.dirname(os.path.abspath(__file__))
OWN = os.environ.get("SERIES_RULES") or os.path.join(os.path.dirname(os.environ.get("COMPENDIUM_DB", "/data/compendium.db")), "series")
READERS = {"messages": "messages.py", "screens": "screens.py", "long-screens": "longscreens.py", "levels": "sheet.py", "rarities": "ranks.py"}
KNOWN = {"messages": {"series", "also", "hero", "first", "pronouns", "reader", "about", "groups", "rows", "no_name", "stats", "stats_together", "facts", "messages", "sheet", "mine", "same", "order", "skip",
                      "ignore_in_names", "title", "titles", "history", "examples"}}


def plain(n):
    """The same series under slightly other names: "The Wandering Inn", "Wandering Inn series" """
    n = re.sub(r"[^a-z0-9]+", " ", n.lower().replace("’", "").replace("'", "")).strip()
    return re.sub(r"^(?:the|a) | (?:series|saga)$", "", n).replace(" ", "")


class Names(dict):
    """A dict by series name that doesn't mind how the name is written"""
    def __init__(self, d=()):
        super().__init__()
        for k, v in dict(d).items():
            self[k] = v

    def __setitem__(self, k, v):
        super().__setitem__(plain(k), v)

    def __getitem__(self, k):
        return super().__getitem__(plain(k))

    def __contains__(self, k):
        return isinstance(k, str) and super().__contains__(plain(k))

    def get(self, k, other=None):
        return self[k] if k in self else other


def ints(d):
    """JSON only has text for keys; the numbers of groups become numbers again"""
    return {int(k) if isinstance(k, str) and k.isdigit() else k: ints(v) for k, v in d.items()} if isinstance(d, dict) else d


def check(raw):
    """A file's content, made ready for use. Raises ValueError with a message for whoever wrote it."""
    for k in ("series", "hero", "first", "reader"):
        if not isinstance(raw.get(k), str) or not raw[k]:
            raise ValueError(f'"{k}" is missing')
    if raw["reader"] not in READERS:
        raise ValueError(f'"reader" must be one of {", ".join(READERS)}, not {raw["reader"]!r}')
    if len(raw.get("pronouns", ["they", "them"])) != 2:
        raise ValueError('"pronouns" must be two words, like ["she", "her"]')
    odd = set(raw) - KNOWN.get(raw["reader"], set(raw))
    if odd:
        raise ValueError(f"don't know {', '.join(sorted(odd))}")
    cfg = {**raw, "name": raw["hero"], "same": raw.get("same", [])}
    if raw["reader"] == "messages":
        if any(not g.get("id") or not g.get("name") for g in raw.get("groups", [])):
            raise ValueError('every group needs an "id" and a "name"')
        cfg["stats"] = {k: [] for k in raw["stats"]} if isinstance(raw.get("stats"), list) else raw.get("stats", {})
        return messages.ready(cfg)
    return ints(cfg)


def read(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    try:
        return {**check(json.loads(text)), "stamp": hashlib.sha256(text.encode()).hexdigest()}
    except json.JSONDecodeError as e:
        raise ValueError(f"not valid JSON, line {e.lineno}: {e.msg}")


def load(log=print):
    out = Names()
    for folder in (os.path.join(HERE, "series"), OWN):
        for f in sorted(glob.glob(os.path.join(glob.escape(folder), "*.json"))):
            try:
                cfg = read(f)
            except (ValueError, KeyError, TypeError, AttributeError, OSError) as e:       # one bad file doesn't stop the rest
                log(f"character sheet {os.path.basename(f)} left out: {e}")
                continue
            for n in [cfg["series"], *cfg.get("also", [])]:
                out[n] = cfg
    return out


def stamp(cfg):
    """Changes when the rules of a series change, so that its sheet is made again"""
    h = hashlib.sha256(cfg["stamp"].encode())
    for f in {"sheet.py", READERS[cfg["reader"]]}:
        with open(os.path.join(HERE, f), "rb") as x:
            h.update(x.read().replace(b"\r", b""))
    return h.hexdigest()[:24]


ALL = load()
