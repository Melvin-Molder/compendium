"""The made-up example lines in every file of app/series against what they should give: python tests/series_check.py
Needs no books. Also: every file loads, and nothing on a sheet shows before its line has been heard."""
import glob, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); APP = os.path.join(HERE, "..", "app")
sys.path.insert(0, APP); sys.dont_write_bytecode = True
import series, sheet
bad = 0


def sees(lines, name, upto=None):
    P = [[i, 0, float(i), t, i] for i, t in enumerate(lines)]
    s = sheet.fold([([1, 0, e[2]], e[3], e[4]) for e in sheet.parse(P, name, 1.0) if upto is None or e[2] <= upto], name)
    return {"levels": {c["name"]: c["lvl"] for c in s["classes"]}, "stats": {k: v["value"] for k, v in s["stats"].items()}, "skills": {k["name"]: k["rarity"] for k in s["skills"]}}


for f in sorted(glob.glob(APP + "/series/*.json")):
    raw = json.load(open(f, encoding="utf-8"))
    try:
        series.check(raw)
    except ValueError as e:
        print("BAD ", os.path.basename(f), e); bad += 1; continue
    ex = raw.get("examples", [])
    for x in ex:
        got = sees(x["lines"], raw["series"])
        for k, want in {"levels": {}, "stats": {}, "skills": {}, **x["gives"]}.items():
            if got[k] != want:
                print("BAD ", os.path.basename(f), k, "gives", got[k], "should be", want); bad += 1
        for i in range(len(x["lines"])):      # the book cut off after line i must give the same as the whole book up to there
            a, b = sees(x["lines"], raw["series"], i), sees(x["lines"][:i + 1], raw["series"])
            if any(n not in b[k] for k in a for n in a[k]):
                print("BAD ", os.path.basename(f), "shows something before line", i); bad += 1
    if not ex and raw["reader"] == "messages":
        print("BAD ", os.path.basename(f), "has no examples"); bad += 1
    print("ok  " if not bad else "    ", os.path.basename(f), f"{len(ex)} example" + "s" * (len(ex) != 1))
sys.exit(bool(bad))
