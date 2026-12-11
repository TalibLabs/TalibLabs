"""Build the terminal-style profile card (dark_mode.svg, light_mode.svg).

Run:  GH_TOKEN=$(gh auth token) python3 build.py
Edit the INFO list below to change what the card says.
"""

import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from html import escape

from PIL import Image, ImageFilter, ImageOps

USER = "TalibLabs"
WIDTH = 56  # characters in each right-hand line

# (key, value) pairs; None draws a blank line, ("#", "Title") draws a section rule.
INFO = [
    ("#", "talib@TalibLabs"),
    ("Uptime", "{uptime}"),
    ("Host", "TalibLabs"),
    ("Editor", "Claude Code"),
    None,
    ("Languages.Programming", "Python, JavaScript, HTML, CSS"),
    ("Languages.Real", "Arabic, English"),
    None,
    ("Interests", "Arabic language, Classical texts"),
    ("Interests.Tech", "Web design, Automation"),
    None,
    ("#", "Contact"),
    ("Website", "lycheefsh.com"),
    ("GitHub", "github.com/TalibLabs"),
    None,
    ("#", "GitHub Stats"),
    ("STATS", None),
    ("LOC", None),
]

DARK = {"bg": "#161b22", "key": "#ffa657", "value": "#a5d6ff", "text": "#c9d1d9",
        "dots": "#616e7f", "add": "#3fb950", "del": "#f85149"}
LIGHT = {"bg": "#f6f8fa", "key": "#953800", "value": "#0a3069", "text": "#24292f",
         "dots": "#c2cfde", "add": "#1a7f37", "del": "#cf222e"}


# ---------- GitHub data ----------

def api(url, body=None):
    token = os.environ["GH_TOKEN"]
    req = urllib.request.Request(
        url, data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-card"})
    with urllib.request.urlopen(req) as r:
        return r.status, (json.loads(r.read() or b"null"))


def stats():
    _, user = api(f"https://api.github.com/users/{USER}")
    _, repos = api(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner")
    created = datetime.fromisoformat(user["created_at"].replace("Z", "+00:00"))

    commits = 0
    for year in range(created.year, datetime.now(timezone.utc).year + 1):
        q = """query($u:String!,$f:DateTime!,$t:DateTime!){user(login:$u){
               contributionsCollection(from:$f,to:$t){totalCommitContributions}}}"""
        _, d = api("https://api.github.com/graphql", {"query": q, "variables": {
            "u": USER, "f": f"{year}-01-01T00:00:00Z", "t": f"{year}-12-31T23:59:59Z"}})
        commits += d["data"]["user"]["contributionsCollection"]["totalCommitContributions"]

    added = deleted = 0
    for repo in repos:
        if repo["fork"]:
            continue
        for _ in range(6):  # GitHub answers 202 while it computes these stats
            status, data = api(f"https://api.github.com/repos/{USER}/{repo['name']}/stats/contributors")
            if status == 200:
                break
            time.sleep(3)
        for c in data or []:
            if c["author"] and c["author"]["login"].lower() == USER.lower():
                added += sum(w["a"] for w in c["weeks"])
                deleted += sum(w["d"] for w in c["weeks"])

    return {"repos": user["public_repos"], "followers": user["followers"],
            "stars": sum(r["stargazers_count"] for r in repos), "commits": commits,
            "added": added, "deleted": deleted, "created": created}


def uptime(created):
    now = datetime.now(timezone.utc)
    months = (now.year - created.year) * 12 + now.month - created.month
    if now.day < created.day:
        months -= 1
    y, m = divmod(months, 12)
    parts = [f"{y} year{'s' * (y != 1)}"] if y else []
    return ", ".join(parts + [f"{m} month{'s' * (m != 1)}"]) + " on GitHub"


# ---------- ASCII art ----------

RAMP = " .:-=+*#%@"


def ascii_art(path, cols=36):
    img = ImageOps.grayscale(Image.open(path))
    inv = ImageOps.invert(img)
    img = img.crop(inv.point(lambda p: 255 if p > 40 else 0).getbbox())
    img = img.filter(ImageFilter.MinFilter(7))  # thicken thin pen lines so they survive shrinking
    w, h = img.size
    rows = round(cols * h / w * 0.55)  # characters are about twice as tall as wide
    img = img.resize((cols, rows), Image.LANCZOS)
    px = img.load()
    return ["".join(RAMP[(255 - px[x, y]) * (len(RAMP) - 1) // 255] for x in range(cols))
            for y in range(rows)]


# ---------- SVG ----------

def span(cls, text):
    return f'<tspan class="{cls}">{escape(text)}</tspan>'


def kv(key, value):
    dots = WIDTH - len(key) - len(value) - 4
    return (span("text", ". ") + span("key", key) + span("text", ":")
            + span("dots", " " + "." * max(dots, 1) + " ") + span("value", value))


def rule(title):
    return span("text", title + " ") + span("dots", "-" * (WIDTH - len(title) - 1))


def stats_lines(s):
    def pair(k1, v1, k2, v2):
        half = WIDTH // 2
        d1 = half - len(k1) - len(v1) - 5
        d2 = WIDTH - half - len(k2) - len(v2) - 4
        return (span("text", ". ") + span("key", k1) + span("text", ":")
                + span("dots", " " + "." * d1 + " ") + span("value", v1)
                + span("text", " | ") + span("key", k2) + span("text", ":")
                + span("dots", " " + "." * d2 + " ") + span("value", v2))
    return [pair("Repos", f"{s['repos']}", "Stars", f"{s['stars']}"),
            pair("Commits", f"{s['commits']:,}", "Followers", f"{s['followers']}")]


def loc_line(s):
    total = s["added"] - s["deleted"]
    tail = f"{total:,} ( {s['added']:,}++, {s['deleted']:,}-- )"
    dots = WIDTH - len("Lines of Code") - len(tail) - 4
    return (span("text", ". ") + span("key", "Lines of Code") + span("text", ":")
            + span("dots", " " + "." * max(dots, 1) + " ")
            + span("value", f"{total:,}") + span("text", " ( ")
            + span("add", f"{s['added']:,}++") + span("text", ", ")
            + span("del", f"{s['deleted']:,}--") + span("text", " )"))


def svg(theme, art, s):
    right = []
    for item in INFO:
        if item is None:
            right.append(span("text", "."))
        elif item[0] == "#":
            right.append(rule(item[1]))
        elif item[0] == "STATS":
            right += stats_lines(s)
        elif item[0] == "LOC":
            right.append(loc_line(s))
        else:
            right.append(kv(item[0], item[1].format(uptime=uptime(s["created"]))))

    line_h, top = 20, 30
    rows = max(len(art), len(right))
    height = top + rows * line_h + 10
    art_top = top + (rows - len(art)) * line_h // 2
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" font-family="ui-monospace, SFMono-Regular, '
           f'Menlo, Consolas, monospace" width="985" height="{height}" font-size="16px">',
           "<style>" + "".join(f".{k}{{fill:{v}}}" for k, v in theme.items() if k != "bg")
           + "text,tspan{white-space:pre}</style>",
           f'<rect width="985" height="{height}" fill="{theme["bg"]}" rx="15"/>',
           f'<text x="15" y="{art_top}" class="text">']
    out += [f'<tspan x="15" dy="{line_h if i else 0}">{escape(l)}</tspan>' for i, l in enumerate(art)]
    out.append("</text>")
    out.append(f'<text x="390" y="{top + (rows - len(right)) * line_h // 2}" class="text">')
    out += [f'<tspan x="390" dy="{line_h if i else 0}">{l}</tspan>' for i, l in enumerate(right)]
    out.append("</text></svg>")
    return "\n".join(out)


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    art = ascii_art(os.path.join(here, "avatar.png"))
    s = stats()
    for name, theme in (("dark_mode.svg", DARK), ("light_mode.svg", LIGHT)):
        with open(os.path.join(here, name), "w") as f:
            f.write(svg(theme, art, s))
    print("built", s)
