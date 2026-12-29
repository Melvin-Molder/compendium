"""Reads a plain EPUB (no audio) into chapters and sentences for ingest.store().

There are no audio times, so the book gets an estimated clock: words read at a narrator's pace. Every sentence is released
at the end of its CHAPTER on that clock, never earlier, so the same cut that works for audiobooks shows finished chapters only.
Doubtful cases go to the later chapter or are left out: a mistake hides text, it doesn't leak it."""
import html, posixpath, re, zipfile
from html.parser import HTMLParser
from urllib.parse import unquote
import xml.etree.ElementTree as ET

PACE = 3600 / 9300      # seconds a word, about what audiobooks do
MOST = 200_000_000      # bytes of text a book may unpack to

BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "td", "th", "dt", "dd", "blockquote", "section", "article", "aside", "header", "footer", "figure", "figcaption", "pre", "table", "ul", "ol", "br", "hr", "body"}
# Pages that aren't the story. Contents lists, casts, glossaries and samples of later books can hold spoilers.
SKIP = re.compile(r"""(?ix)^\W*(the\s+)?(full\s+)?(
    (table\s+of\s+)?contents | toc | cover(\s+(page|image))? | (half\s*)?title(\s*page)? | copyright.* | legal(\s+notice)? | colophon | imprint | dedication | epigraph
    | acknowledge?ments? | thank\s*(s|\s*you).* | about\s+(the\s+)?(author|publisher|translator|illustrator|narrator|type).* | also\s+(by|from|available).* | (other\s+)?(books|titles|works|novels)\s+(by|from|in).*
    | by\s+the\s+same\s+author.* | praise\s+(for|of).* | (an?\s+)?(sneak\s+peek|excerpt|preview|sample|teaser|extract)\b.* | (coming|available)\s+(soon|next|now).* | (read|keep)\s+(on|reading)\b.* | next\s+in\s+.* | newsletter.*
    | connect\s+with.* | join\s+.*(list|group|patreon|discord).* | (author|publisher|translator|editor)[’']?s?\s+(note|afterword|bio.*) | (an?\s+)?(note|word|message|letter)\s+(from|about)\s+the\s+.* | (from|meet)\s+the\s+(author|publisher)s?.* | by\s+\w+\s+(\w\.\s*)+.* | afterword | (the\s+)?back\s*(matter|cover)
    | glossary.* | (foot|end|rear)?notes | bibliography | works\s+cited | index | appendi(x|ces).* | dramatis\s+person.* | (cast|list)\s+of\s+(characters|persons|illustrations|maps|tables|figures|plates).* | (main\s+)?characters?(\s+(list|sheets?|guide))?
    | maps?(\s+of\s+.*)? | illustrations | landmarks | .*project\s+gutenberg.* | transcriber.* | review\s+(request|this).* | .*\blitrpg\b.* | series\s+(list|order|reading\s+order)
    )\W*$""")
KIND = re.compile(r"\b(toc|landmarks|loi|lot|cover|frontcover|titlepage|halftitlepage|copyright-page|colophon|dedication|acknowledgments|other-credits|glossary|index|bibliography|appendix|endnotes|rearnotes|footnotes|seriespage|imprint|imprimatur)\b")
_N = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|(?:thir|four|fif|six|seven|eigh|nine)teen|(?:twen|thir|for|fif|six|seven|eigh|nine)ty|hundred|and)"
NUMBER = rf"(?:\d+(?:\.\d+)?|[ivxlcdm]+|(?:{_N}[\s-]*)*{_N}|(?:the\s+)?(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|last))"
SAFE = re.compile(rf"(?i)^\W*((?:(?:chapter|ch\.|part|book|volume|act|scene|section|letter|stave|canto|interlude|day|arc)\s+{NUMBER}(?=\W|$))|(?:prologue|epilogue|interlude|interval|intermission|introduction|preface|foreword)\b|{NUMBER}(?=\s*(?:$|[.:–—-])))")


class NotReadable(ValueError):
    """Said to the user as it is."""


def label(title):
    """The part of a chapter title that gives nothing away ("Chapter 12: He dies" -> "Chapter 12"), or None."""
    m = SAFE.match(title or "")
    return re.sub(r"\s+", " ", m[1]).strip() if m else None


class Page(HTMLParser):
    """Adds a page's paragraphs to `out` as [heading level or 0, text], and notes at which paragraph each id starts."""

    def __init__(self, out, at, path):
        super().__init__(convert_charrefs=True)
        self.out, self.at, self.path = out, at, path
        self.text, self.linked, self.level, self.off, self.a, self.ids = "", 0, 0, 0, 0, []
        at[path, ""] = len(out)

    def flush(self):
        t = re.sub(r"\s+", " ", self.text).strip()
        # a paragraph that is only a link inside the book is a line of a contents list
        if t and (self.level or self.linked < 0.8 * len(self.text.strip())):
            self.out.append([self.level, t])
        self.text, self.linked = "", 0

    def handle_starttag(self, tag, attrs):
        if tag in ("head", "script", "style", "template"):
            self.off += 1
        if tag in BLOCK:
            self.flush()
            if re.fullmatch("h[1-6]", tag):
                self.level = int(tag[1])
        d = dict(attrs)
        if tag == "a":
            href = d.get("href") or ""
            self.a = bool(href and not re.match(r"[a-z]+:", href, re.I))
        for i in {d.get("id"), d.get("name") if tag == "a" else None} - {None, ""}:
            self.at.setdefault((self.path, i), len(self.out))     # an id halfway a paragraph or heading: that whole paragraph goes to the later chapter

    def handle_startendtag(self, tag, attrs):
        if tag not in ("head", "script", "style", "template"):
            self.handle_starttag(tag, attrs)
            if tag == "a":
                self.a = False
            elif re.fullmatch("h[1-6]", tag):
                self.level = 0

    def handle_endtag(self, tag):
        if tag in ("head", "script", "style", "template"):
            self.off = max(0, self.off - 1)
        if tag in BLOCK:
            self.flush()
            if re.fullmatch("h[1-6]", tag):
                self.level = 0
        if tag == "a":
            self.a = False

    def handle_data(self, data):
        if not self.off:
            self.text += data
            if self.a:
                self.linked += len(data.strip())


ABBR = re.compile(r"(?:^|[\s(“\"‘'])(?:Mr|Mrs|Ms|Dr|St|Prof|Rev|Capt|Lt|Sgt|Col|Gen|Sr|Jr|Mt|vs|etc|No|[A-Z])\.$")


def sentences(t):
    out, a = [], 0
    for m in re.finditer(r"[.!?…]+[\"”’')\]]*\s+(?=[\"“‘'(\[]*[A-Z0-9])", t):
        if not ABBR.search(t[a:m.end()].rstrip()):
            out.append(t[a:m.end()].strip())
            a = m.end()
    return [x for x in [*out, t[a:].strip()] if x]


def tag(e):
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def package(z):
    """(opf root, its folder, names in the zip)"""
    names = set(z.namelist())
    if sum(i.file_size for i in z.infolist() if re.search(r"\.(x?html?|xml|opf|ncx)$", i.filename, re.I)) > MOST:
        raise NotReadable("This EPUB unpacks to far more text than a book holds.")
    try:
        opf = next(e.get("full-path") for e in ET.fromstring(z.read("META-INF/container.xml")).iter() if tag(e) == "rootfile")
    except (KeyError, StopIteration, ET.ParseError):
        opf = next((n for n in names if n.endswith(".opf")), None)
    if opf not in names:
        raise NotReadable("This doesn't look like an EPUB: it has no list of its pages.")
    return ET.fromstring(z.read(opf)), posixpath.dirname(opf), names


def opened(path):
    try:
        z = zipfile.ZipFile(path)
        return (z, *package(z))
    except (zipfile.BadZipFile, ET.ParseError):
        raise NotReadable("This file isn't an EPUB, or it is damaged.")


def about(path):
    """Title, series and number as the EPUB gives them."""
    z, root, _, _ = opened(path)
    z.close()
    o, refs = {"title": "", "series": "", "pos": 1.0}, {}
    metas = [e for e in root.iter() if tag(e) in ("title", "meta")]
    for e in metas:
        if tag(e) == "title" and not o["title"]:
            o["title"] = " ".join("".join(e.itertext()).split())
        elif e.get("name") == "calibre:series":
            o["series"] = e.get("content") or ""
        elif e.get("property") == "belongs-to-collection" and not o["series"]:
            o["series"] = (e.text or "").strip()
            refs["#" + (e.get("id") or "")] = 1
    for e in metas:
        n = e.get("content") if e.get("name") == "calibre:series_index" else e.text if e.get("property") == "group-position" and e.get("refines") in refs else None
        try:
            o["pos"] = float(n) if n else o["pos"]
        except ValueError:
            pass
    return o


def contents(z, items, names, ncx_id):
    """The book's own contents list: [(page, id, title)] in the order listed."""
    out, resolve = [], lambda base, src: (posixpath.normpath(posixpath.join(posixpath.dirname(base), unquote(src.split("#")[0]))) if src.split("#")[0] else base, unquote(src.partition("#")[2]))
    for p, _, props in items.values():
        if "nav" in props.split() and p in names:
            m = re.search(r"<nav\b[^>]*epub:type=[\"'][^\"']*\btoc\b.*?</nav>", z.read(p).decode("utf8", "ignore"), re.S)
            for href, t in re.findall(r"<a\b[^>]*?href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", m[0] if m else "", re.S):
                out.append((*resolve(p, html.unescape(href)), " ".join(html.unescape(re.sub(r"<[^>]+>", "", t)).split())))
    if out:
        return out
    ncx = [items[ncx_id][0]] if ncx_id in items else [p for p, *_ in items.values() if p.endswith(".ncx")]
    for p in [p for p in ncx if p in names][:1]:
        try:
            root = ET.fromstring(z.read(p))
        except ET.ParseError:
            return []
        for np in (e for e in root.iter() if tag(e) == "navPoint"):
            kid = {tag(c): c for c in np}
            if "navLabel" in kid and "content" in kid:
                out.append((*resolve(p, kid["content"].get("src") or ""), " ".join("".join(kid["navLabel"].itertext()).split())))
    return out


def read(path):
    """(estimated seconds, chapter titles, sentences) in the shape ingest.store() takes. Raises NotReadable."""
    z, root, base, names = opened(path)
    items, spine, ncx = {}, [], None
    for e in root.iter():
        if tag(e) == "item" and e.get("href"):
            items[e.get("id")] = (posixpath.normpath(posixpath.join(base, unquote(e.get("href")))), e.get("media-type") or "", e.get("properties") or "")
        elif tag(e) == "itemref" and e.get("linear") != "no":
            spine.append(e.get("idref"))
        elif tag(e) == "spine":
            ncx = e.get("toc")
    pages = [p for p, _, props in (items.get(i, ("", "", "")) for i in spine) if p in names and "nav" not in props.split()]
    locked = z.read("META-INF/encryption.xml").decode("utf8", "ignore") if "META-INF/encryption.xml" in names else ""
    if any(posixpath.basename(p) in unquote(locked) for p in pages):
        raise NotReadable("This EPUB is copy-protected, so its text can't be read.")

    para, at, starts, odd = [], {}, [], {}
    for p in pages:
        t = z.read(p).decode("utf8", "ignore")
        starts.append(len(para))
        body = re.search(r"<body\b.*", t, re.S | re.I)
        kinds = re.findall(r"epub:type=[\"']([^\"']+)", (body[0] if body else t)[:1500])
        if kinds and KIND.search(kinds[0]):
            odd[len(para)] = True
        d = Page(para, at, p)
        d.feed(t)
        d.close()
        d.flush()
    toc = contents(z, items, names, ncx)
    z.close()
    if not para:
        raise NotReadable("No text found in this EPUB.")

    heads = lambda i: " ".join(t for _, t in para[i:next((j for j in range(i, len(para)) if not para[j][0]), len(para))])
    marks = {}
    for page, frag, title in toc:
        i = at.get((page, frag), at.get((page, "")))
        if i is not None and i < len(para):
            while i > 0 and para[i - 1][0] and i not in starts and i not in marks:     # headings just above the spot belong to it
                i -= 1
            marks[i] = title
    # pages the contents list leaves out: an extra (skipped) or a chapter
    for i in starts:
        h = heads(i) if i < len(para) else ""
        if i in odd or i not in marks and h and (SKIP.match(h) or label(h)):
            marks[i] = "contents" if i in odd else h
    first = min(at.get((p, f), at.get((p, ""), 0)) for p, f, _ in toc) if toc else 0

    def cut(marks):
        """Paragraph ranges per chapter: [(title, [paragraph numbers])]"""
        out, carry, order = [], [], sorted(i for i in marks if i < len(para))
        for k, i in enumerate(order):
            rows = list(range(i, order[k + 1] if k + 1 < len(order) else len(para)))
            title = marks[i] or heads(i)
            if SKIP.match(title) or SKIP.match(heads(i)):
                continue
            if sum(len(para[j][1].split()) for j in rows if not para[j][0]) < 15 and k + 1 < len(order):
                carry += rows       # a page with just "Part Two" opens the chapter after it
                continue
            out.append((title or f"Section {len(out) + 1}", carry + rows))
            carry = []
        return out
    size = lambda c: sum(len(para[j][1].split()) for j in c[1])
    best = cut(marks)
    if len(best) < 3 or max(map(size, best)) > .6 * sum(map(size, best)):     # no usable contents list: go by headings, else by pages
        count = {n: sum(l == n and (i == 0 or not para[i - 1][0]) for i, (l, _) in enumerate(para)) for n in (1, 2, 3)}
        deep = max(count, key=lambda n: (count[n], -n))
        by_head = cut({**{i: heads(i) for i, (l, _) in enumerate(para) if 0 < l <= deep and (i == 0 or not para[i - 1][0] or i in starts)}, **{i: "contents" for i in odd}})
        by_page = cut({i: "contents" if i in odd else heads(i) for i in starts}) if len(toc) < 3 else []
        best = max([best, by_head, by_page], key=len)
    if not best:
        raise NotReadable("No chapters found in this EPUB.")

    sents, words = [], 0
    for k, (_, rows) in enumerate(best):
        mine = [(j, s) for j in rows for s in sentences(para[j][1])]
        end = (words + sum(len(s.split()) for _, s in mine)) * PACE
        for j, s in mine:
            t0 = words * PACE
            words += len(s.split())
            sents.append([j, k, (t0, min(words * PACE, end)), s, end])
    return sents[-1][4], [t for t, _ in best], sents
