"""Turns books into a timed, spoiler-cuttable database: Storyteller readalouds by themselves, plain EPUBs when the user adds one (epub.py).

Every sentence gets `rel`: the audio second at which it has been heard. `rel` is
a running maximum in reading order, so a sentence is only released once
everything before it has been heard too. Errors therefore hide text, never leak it.
"""
import glob, hashlib, html, os, posixpath, re, sqlite3, struct, sys, zipfile
import json, time
from html.parser import HTMLParser
from urllib.parse import unquote
import xml.etree.ElementTree as ET

import epub, series as rules, sheet

ST = os.environ.get("ST_DATA", "/storyteller")
DB = os.environ.get("COMPENDIUM_DB", "/data/compendium.db")
SERIES = [s for s in os.environ.get("SERIES", "").split("|") if s]      # empty: all of them

SCHEMA = """
create table if not exists book(id text primary key, title text, series text, pos real, duration real, stamp text);
create table if not exists chapter(book text, idx int, title text, t0 real, t1 real, primary key(book, idx));
create table if not exists sent(book text, idx int, para int, chap int, t0 real, rel real, text text, primary key(book, idx));
create index if not exists sent_rel on sent(book, rel);
create table if not exists passage(id integer primary key, book text, chap int, s0 int, s1 int, t0 real, rel real);
create index if not exists passage_book on passage(book);
create virtual table if not exists passage_fts using fts5(text, tokenize='porter unicode61');
create table if not exists event(series text, book text, idx int, chap int, rel real, kind text, json text);
create index if not exists event_book on event(book, idx);
create table if not exists note(book text, chap int, stamp text, model text, json text, primary key(book, chap));
create table if not exists bio(book text, chap int, key text, json text, primary key(book, chap, key));
create table if not exists biodone(book text, chap int, stamp text, primary key(book, chap));
create table if not exists edit(book text, chap int, key text, json text, primary key(book, chap, key));
create table if not exists editdone(book text, chap int, stamp text, primary key(book, chap));
create table if not exists thing(book text, chap int, key text, json text, primary key(book, chap, key));
create table if not exists thingdone(book text, chap int, stamp text, primary key(book, chap));
create table if not exists moment(book text, chap int, s0 int, s1 int, kind text, people text, find text);
create index if not exists moment_at on moment(book, s0);
create table if not exists momentdone(book text, chap int, stamp text, primary key(book, chap));
create table if not exists mark(book text, href text, frag text, t0 real, primary key(book, href, frag));
create table if not exists markdone(book text primary key, stamp text);
create table if not exists place(book text primary key, done int, at int);
create table if not exists wanted(book text primary key, at int);
create table if not exists setting(k text primary key, v text);
create table if not exists told(series text, skill text, json text, primary key(series, skill));
create table if not exists rules(book text primary key, stamp text);
create table if not exists login(id text primary key, how text, sub text, email text, made int, seen int);
"""

BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "td", "blockquote", "section", "br"}


class Doc(HTMLParser):
    """Collects (span id, paragraph number, text) in reading order."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.para, self.stack, self.dirty = [], 0, [], False

    def handle_starttag(self, tag, attrs):
        if tag in BLOCK and self.dirty:
            self.para += 1
            self.dirty = False
        if tag == "span":
            i = dict(attrs).get("id") or ""
            self.stack.append(i if re.search(r"-s\d+$", i) else None)

    def handle_startendtag(self, tag, attrs):
        if tag != "span":
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag == "span" and self.stack:
            self.stack.pop()
        elif tag in BLOCK and self.dirty:
            self.para += 1
            self.dirty = False

    def handle_data(self, data):
        i = next((x for x in reversed(self.stack) if x), None)
        if i is None:
            return
        if data.strip():
            self.dirty = True
        if self.out and self.out[-1][0] == i and self.out[-1][1] == self.para:
            self.out[-1][2] += data
        else:
            self.out.append([i, self.para, data])


def mp4_seconds(path):
    """Walks the MP4 atoms to moov/mvhd."""
    with open(path, "rb") as f:
        end, pos = os.path.getsize(path), 0
        while pos + 8 <= end:
            f.seek(pos)
            size, kind = struct.unpack(">I4s", f.read(8))
            head = 8
            if size == 1:
                size, head = struct.unpack(">Q", f.read(8))[0], 16
            elif size == 0:
                size = end - pos
            if size < head:
                break
            if kind == b"moov":
                end, pos = pos + size, pos + head
                continue
            if kind == b"mvhd":
                f.seek(pos + head)
                b = f.read(32)
                scale, dur = struct.unpack(">IQ", b[20:32]) if b[0] == 1 else struct.unpack(">II", b[12:20])
                return dur / scale
            pos += size
    raise ValueError("no mvhd in " + path)


def clock(s):
    s = s.strip()
    if s.endswith("ms"):
        return float(s[:-2]) / 1000
    if s.endswith("s"):
        return float(s[:-1])
    n = 0.0
    for p in s.split(":"):
        n = n * 60 + float(p)
    return n


def strip_ns(tag):
    return tag.rsplit("}", 1)[-1]


def read_epub(path, audio_dir):
    z = zipfile.ZipFile(path)
    names = set(z.namelist())
    offs, t = {}, 0.0
    for f in sorted(glob.glob(os.path.join(glob.escape(audio_dir), "*"))):
        offs[os.path.basename(f)] = t
        t += mp4_seconds(f)
    total = t

    opf = next(n for n in names if n.endswith(".opf"))
    base = posixpath.dirname(opf)
    root = ET.fromstring(z.read(opf))
    items, spine, toc = {}, [], None
    for e in root.iter():
        tag = strip_ns(e.tag)
        if tag == "item":
            items[e.get("id")] = (posixpath.normpath(posixpath.join(base, unquote(e.get("href")))), e.get("media-overlay"), e.get("properties") or "")
        elif tag == "itemref":
            spine.append(e.get("idref"))
    titles = {}
    for n in names:
        if n.endswith(".ncx"):
            for np in ET.fromstring(z.read(n)).iter():
                if strip_ns(np.tag) != "navPoint":
                    continue
                label = src = None
                for c in np:
                    if strip_ns(c.tag) == "navLabel":
                        label = "".join(c.itertext()).strip()
                    if strip_ns(c.tag) == "content":
                        src = c.get("src")
                if label and src:
                    p = posixpath.normpath(posixpath.join(posixpath.dirname(n), unquote(src.split("#")[0])))
                    titles.setdefault(p, label)
    for p, _, props in items.values():
        if "nav" in props.split() and p in names:
            for href, label in re.findall(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', z.read(p).decode("utf8", "ignore"), re.S):
                q = posixpath.normpath(posixpath.join(posixpath.dirname(p), unquote(href.split("#")[0])))
                titles.setdefault(q, html.unescape(re.sub(r"<[^>]+>", "", label)).strip())

    chapters, sents, para0, carry = [], [], 0, None
    for idref in spine:
        path_, overlay, _ = items.get(idref, (None, None, ""))
        if not path_ or path_ not in names:
            continue
        title = titles.get(path_)
        times = {}
        if overlay and overlay in items:
            sp = items[overlay][0]
            for par in ET.fromstring(z.read(sp)).iter():
                if strip_ns(par.tag) != "par":
                    continue
                tx = au = None
                for c in par:
                    if strip_ns(c.tag) == "text":
                        tx = c.get("src").split("#")[-1]
                    if strip_ns(c.tag) == "audio":
                        au = c
                f = posixpath.basename(unquote(au.get("src"))) if au is not None else None
                if tx and f in offs:
                    times[tx] = (offs[f] + clock(au.get("clipBegin")), offs[f] + clock(au.get("clipEnd")))
        d = Doc()
        d.feed(z.read(path_).decode("utf8", "ignore"))
        rows = [[i, p, re.sub(r"\s+", " ", t).strip()] for i, p, t in d.out]
        rows = [r for r in rows if r[2]]
        timed = sum(1 for r in rows if r[0] in times)
        # Pages that are mostly not narrated (contents list, copyright, ads for later
        # books) can hold spoilers and have no place on the timeline: skip them.
        if not rows or timed < 0.5 * len(rows) or re.match(r"(?i)(table of )?contents$", title or ""):
            carry = title or carry
            continue
        title, carry = title or carry, None
        if title or not chapters:
            chapters.append(title or "Opening")
        for i, p, t in rows:
            sents.append([para0 + p, len(chapters) - 1, times.get(i), t])
        para0 += d.para + 1

    out = set(strays([s[2] and s[2][0] for s in sents]))
    if out:
        sents = [s for i, s in enumerate(sents) if i not in out]
        used = sorted({s[1] for s in sents})        # a title page on its own is no chapter
        chapters = [chapters[i] for i in used]
        for s in sents:
            s[1] = used.index(s[1])
    # Sentences without audio inherit the end of the NEXT timed one (later = safer).
    nxt = (total, total)
    for s in reversed(sents):
        if s[2]:
            nxt = s[2]
        else:
            s[2] = (nxt[0], nxt[1])
    rel = 0.0
    for s in sents:
        rel = max(rel, s[2][1])
        s.append(rel)
    return total, chapters, sents


def strays(starts):
    """Lines at the front of a book that were matched to the wrong end of the audio, such as a title page to the closing credits: the text
    right after them is more than ten minutes earlier. Left in, they would push the whole book to that time, since time never runs back.
    They are left out and not moved forward: a contents list or a blurb can hold spoilers."""
    t = [(i, s) for i, s in enumerate(starts[:120]) if s is not None]
    return [i for n, (i, s) in enumerate(t) if i < 60 and len(t) > n + 50 and s > sorted(x for _, x in t[n + 1:n + 51])[25] + 600]


def read_marks(path, audio_dir):
    """Where each narrated sentence starts in the audio: (page, sentence id, seconds). Turns a Storyteller position into a time."""
    offs, t = {}, 0.0
    for f in sorted(glob.glob(os.path.join(glob.escape(audio_dir), "*"))):
        offs[os.path.basename(f)] = t
        t += mp4_seconds(f)
    out = {}
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if not n.endswith(".smil"):
                continue
            for par in ET.fromstring(z.read(n)).iter():
                if strip_ns(par.tag) != "par":
                    continue
                kid = {strip_ns(c.tag): c for c in par}
                if "text" not in kid or "audio" not in kid:
                    continue
                page, _, frag = unquote(kid["text"].get("src")).partition("#")
                f = posixpath.basename(unquote(kid["audio"].get("src")))
                if frag and f in offs:
                    out[posixpath.basename(page), frag] = offs[f] + clock(kid["audio"].get("clipBegin"))
    return [(*k, v) for k, v in out.items()]


def paragraphs(rows):
    """Sentences (paragraph, chapter, heard at, text) -> [[last sentence, chapter, heard at, text]] for the character sheet"""
    out = []
    for k, (para, chap, rel, text) in enumerate(rows):
        if out and out[-1][4] == para:
            p = out[-1]
            p[0], p[2], p[3] = k, rel, p[3] + " " + text
        else:
            out.append([k, chap, rel, text, para])
    return out


def events(c, bid, series, pos, paras):
    """What the character sheet of a book is made from"""
    c.execute("delete from event where book=?", (bid,))
    c.execute("delete from rules where book=?", (bid,))
    if series in rules.ALL:
        c.executemany("insert into event values(?,?,?,?,?,?,?)",
                      [(series, bid, e[0], e[1], e[2], e[3], json.dumps(e[4], ensure_ascii=False)) for e in sheet.parse(paras, series, pos)])
        c.execute("insert into rules values(?,?)", (bid, rules.stamp(rules.ALL[series])))


def renew(c, log=print):
    """Sheets whose rules changed are made again from the sentences that are already here; the books aren't imported again"""
    have = dict(c.execute("select book,stamp from rules").fetchall())
    for bid, series, pos in c.execute("select id,series,pos from book").fetchall():
        if have.get(bid) != (rules.stamp(rules.ALL[series]) if series in rules.ALL else None):
            rows = c.execute("select para,chap,rel,text from sent where book=? order by idx", (bid,)).fetchall()
            with c:
                events(c, bid, series, pos, paragraphs(rows))
            log(f"character sheet made again for {series} {pos:g}")


def store(c, bid, title, series, pos, stamp, total, chapters, sents, source="storyteller"):
    for t in ("chapter", "sent"):
        c.execute(f"delete from {t} where book=?", (bid,))
    c.execute("delete from passage_fts where rowid in (select id from passage where book=?)", (bid,))
    c.execute("delete from passage where book=?", (bid,))
    c.execute("insert or replace into book(id,title,series,pos,duration,stamp,source) values(?,?,?,?,?,?,?)", (bid, title, series, pos, total, stamp, source))
    c.executemany("insert into sent values(?,?,?,?,?,?,?)",
                  [(bid, i, s[0], s[1], s[2][0], s[4], s[3]) for i, s in enumerate(sents)])
    for k, t in enumerate(chapters):
        r = [s for s in sents if s[1] == k]
        c.execute("insert into chapter values(?,?,?,?,?)", (bid, k, t, r[0][2][0], r[-1][4]))
    events(c, bid, series, pos, paragraphs((s[0], s[1], s[4], s[3]) for s in sents))
    i = 0
    while i < len(sents):
        j, words = i, 0
        while j < len(sents) and sents[j][1] == sents[i][1]:
            words += len(sents[j][3].split())
            j += 1
            if words >= 130 and (j == len(sents) or sents[j][0] != sents[j - 1][0]):
                break
            if words >= 260:
                break
        text = join(sents[i:j], 0, 3)
        cur = c.execute("insert into passage(book,chap,s0,s1,t0,rel) values(?,?,?,?,?,?)",
                        (bid, sents[i][1], i, j - 1, sents[i][2][0], sents[j - 1][4]))
        c.execute("insert into passage_fts(rowid,text) values(?,?)", (cur.lastrowid, text))
        i = j


def join(rows, pi, ti):
    out, last = [], None
    for r in rows:
        if r[pi] != last:
            out.append(r[ti])
            last = r[pi]
        else:
            out[-1] += " " + r[ti]
    return "\n".join(out)


def opened():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    c = sqlite3.connect(DB, timeout=60)
    c.execute("pragma journal_mode=wal")
    c.executescript(SCHEMA)
    if "source" not in [r[1] for r in c.execute("pragma table_info(book)")]:
        c.execute("alter table book add column source text not null default 'storyteller'")
    if "ai" not in [r[1] for r in c.execute("pragma table_info(biodone)")]:
        c.execute("alter table biodone add column ai text")        # which model wrote a chapter's people; empty for those from before this was kept
    return c


def add_epub(path, title="", series="", pos=None):
    """Imports a plain EPUB and returns its book id. Raises epub.NotReadable with a message for the user."""
    meta = epub.about(path)
    title = title.strip() or meta["title"] or "Untitled"
    series, pos = series.strip() or meta["series"] or title, meta["pos"] if pos is None else pos
    with open(path, "rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()[:24]
    bid, c = "epub-" + sha, opened()
    try:
        if c.execute("select 1 from book where id=?", (bid,)).fetchone():
            raise epub.NotReadable("This EPUB is already in Compendium.")
        read = epub.read(path)
        with c:
            c.execute("begin immediate")
            if c.execute("select 1 from book where series=? and pos=?", (series, pos)).fetchone():
                raise epub.NotReadable(f"{series} already has a book {pos:g}. Give this one another number or series.")
            store(c, bid, title, series, pos, f"1:epub-{sha}", *read, source="epub")
            c.execute("insert or replace into place values(?,0,?)", (bid, int(time.time() * 1000)))
    finally:
        c.close()
    return bid


def remove_epub(bid):
    """Takes out a book added by hand, with everything made from it. Storyteller's books would only come back."""
    c = opened()
    try:
        with c:
            if not c.execute("select 1 from book where id=? and source='epub'", (bid,)).fetchone():
                return False
            c.execute("delete from passage_fts where rowid in (select id from passage where book=?)", (bid,))
            for t in ("chapter", "sent", "passage", "event", "note", "bio", "biodone", "edit", "editdone", "thing", "thingdone", "moment", "momentdone", "place", "wanted", "rules"):
                c.execute(f"delete from {t} where book=?", (bid,))
            c.execute("delete from book where id=?", (bid,))
    finally:
        c.close()
    return True


def run(force=False, log=print):
    c = opened()
    renew(c, log)
    if not os.path.exists(f"{ST}/storyteller.db"):      # Storyteller is optional
        return 0
    st = sqlite3.connect(f"file:{ST}/storyteller.db?mode=ro", uri=True, timeout=30)
    rows = st.execute("""select b.uuid,b.title,s.name,bs.position,r.filepath,b.asset_dir from book b
        join book_to_series bs on bs.book_uuid=b.uuid join series s on s.uuid=bs.series_uuid
        join readaloud r on r.book_uuid=b.uuid where r.status='ALIGNED' and bs.position is not null
        order by s.name,bs.position""").fetchall()
    changed = 0
    for bid, title, series, pos, fp, ad in rows:
        if SERIES and series not in SERIES:
            continue
        if c.execute("select 1 from book where series=? and pos=? and source='epub'", (series, pos)).fetchone():
            log(f"skipped {series} {pos:g} from Storyteller: it was added by hand. Remove that one to get this one")
            continue
        path = fp.replace("/data/", ST + "/", 1)
        s = os.stat(path)
        stamp = f"4:{int(s.st_mtime)}:{s.st_size}"
        if c.execute("select 1 from markdone where book=? and stamp=?", (bid, stamp)).fetchone() is None:
            marks = read_marks(path, f"{ST}/assets/{ad}/transcoded audio")
            with c:
                c.execute("delete from mark where book=?", (bid,))
                c.executemany("insert into mark values(?,?,?,?)", [(bid, *m) for m in marks])
                c.execute("insert or replace into markdone values(?,?)", (bid, stamp))
        old = c.execute("select stamp from book where id=?", (bid,)).fetchone()
        if old and old[0] == stamp and not force:
            continue
        total, ch, se = read_epub(path, f"{ST}/assets/{ad}/transcoded audio")
        with c:
            store(c, bid, title, series, pos, stamp, total, ch, se)
        changed += 1
        log(f"imported {series} {pos:g}: {len(ch)} chapters, {len(se)} sentences, {total/3600:.1f} h")
    return changed


if __name__ == "__main__":
    run("--force" in sys.argv)
