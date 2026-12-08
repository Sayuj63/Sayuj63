"""Redraws every card in assets/ (light + dark) from profile.json and live GitHub data.

Run: GITHUB_TOKEN=... python scripts/build.py   (stdlib only)
"""
import datetime as dt
import json
import os
import pathlib
import urllib.request
from html import escape

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
P = json.loads((ROOT / "profile.json").read_text())

THEMES = {
    "light": dict(bg="#fbf6ee", dot="#e9e1d3", card="#ffffff", text="#22201c", muted="#66615a", line="#22201c",
                  yt="#ffd3cf", lx="#cfe6ff", rd="#ffe1b8", li="#d6f2dc", x="#e7defc", go="#c8f0d6",
                  pop="#ff5a36", on_pop="#22201c", heat=["#ebe6dc", "#c6e9cf", "#8fd3a5", "#4fb877", "#23874b"],
                  heat_ink=["#a39d92", "#22201c", "#22201c", "#ffffff", "#ffffff"], screen="#1e1f33", on_screen="#efedff"),
    "dark": dict(bg="#15172b", dot="#23264a", card="#1f2240", text="#f3f1ff", muted="#cac9e1", line="#0a0b18",
                 yt="#7a2f3b", lx="#24477a", rd="#7a4b1c", li="#1f5a3a", x="#4a3a80", go="#1f5a3a",
                 pop="#ff7a59", on_pop="#15172b", heat=["#262a4d", "#1f5a3a", "#2f8a55", "#45b874", "#7ee2a3"],
                 heat_ink=["#5d6190", "#e4ffe9", "#ffffff", "#0d2416", "#0d2416"], screen="#0f1022", on_screen="#efedff"),
}
SANS = "'Inter','Segoe UI',-apple-system,BlinkMacSystemFont,Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,monospace"
W = 880


# ---------- data ----------

def gql(query):
    req = urllib.request.Request("https://api.github.com/graphql", json.dumps({"query": query}).encode(),
                                 {"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"})
    data = json.load(urllib.request.urlopen(req, timeout=30))
    if data.get("errors"):
        raise SystemExit(f"GitHub API error: {data['errors']}")
    return data["data"]


def fetch():
    u = P["user"]
    base = gql(f'{{user(login:"{u}"){{createdAt}}}}')["user"]
    first_year = int(base["createdAt"][:4])
    today = dt.date.today()
    # one contributionsCollection per calendar year (the API caps a window at one year)
    years = "".join(
        f'y{y}: contributionsCollection(from:"{y}-01-01T00:00:00Z", to:"{min(dt.date(y, 12, 31), today)}T23:59:59Z")'
        f'{{contributionCalendar{{totalContributions weeks{{contributionDays{{date contributionCount}}}}}}}}'
        for y in range(first_year, today.year + 1))
    ships = "".join(f'r{i}: repository(owner:"{u}", name:"{s["repo"]}"){{stargazerCount primaryLanguage{{name}}}}'
                    for i, s in enumerate(P["ships"]))
    d = gql(f'''{{user(login:"{u}"){{{years}
      repositories(first:100, ownerAffiliations:OWNER, privacy:PUBLIC, isFork:false){{totalCount nodes{{stargazerCount homepageUrl}}}}
      all: repositories(ownerAffiliations:OWNER, privacy:PUBLIC){{totalCount}} }} {ships} }}''')
    user = d["user"]
    days = {}
    for y in range(first_year, today.year + 1):
        for w in user[f"y{y}"]["contributionCalendar"]["weeks"]:
            for day in w["contributionDays"]:
                days[day["date"]] = day["contributionCount"]
    repos = user["repositories"]["nodes"]  # shortcut: first 100 non-fork repos only, page if this ever passes 100
    return dict(
        since=first_year,
        days=dict(sorted(days.items())),
        repos=user["all"]["totalCount"],
        stars=sum(r["stargazerCount"] for r in repos),
        live=sum(1 for r in repos if r["homepageUrl"]),
        ships=[d[f"r{i}"] for i in range(len(P["ships"]))],
    )


def streaks(days):
    """Returns (current, current_start, longest). Today counts only once it has a contribution."""
    items = list(days.items())
    if items and items[-1][1] == 0:
        items = items[:-1]
    cur, start = 0, None
    for date, n in reversed(items):
        if not n:
            break
        cur, start = cur + 1, date
    longest = run = 0
    for _, n in days.items():
        run = run + 1 if n else 0
        longest = max(longest, run)
    return cur, start, longest


# ---------- svg kit ----------

def fmt(n):
    return f"{n:,}"


def doc(w, h, label, t, body, board=True):
    bg = (f'<defs><pattern id="d" width="18" height="18" patternUnits="userSpaceOnUse">'
          f'<circle cx="2" cy="2" r="1.4" fill="{t["dot"]}"/></pattern></defs>'
          f'<rect width="{w}" height="{h}" rx="18" fill="{t["bg"]}"/><rect width="{w}" height="{h}" rx="18" fill="url(#d)"/>'
          if board else "")
    label = escape(label)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="{label}"><title>{label}</title>{bg}{body}</svg>')


def card(x, y, w, h, fill, t, r=14, sh=5):
    """Sticker card: hard offset shadow + thick outline."""
    return (f'<rect x="{x + sh}" y="{y + sh}" width="{w}" height="{h}" rx="{r}" fill="{t["line"]}"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{t["line"]}" stroke-width="3"/>')


def text(x, y, s, size, fill, weight=500, font=SANS, anchor="start", extra=""):
    return (f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
            f'text-anchor="{anchor}" {extra}>{escape(str(s))}</text>')


def tw(s, size, mono=False):
    """Rough text width; good enough for chip sizing."""
    return len(s) * size * (0.61 if mono else 0.58)


def chip(x, y, s, fill, t, size=11, mono=True, h=22):
    w = tw(s, size, mono) + 18
    return (f'<rect x="{x}" y="{y}" width="{w:.0f}" height="{h}" rx="6" fill="{fill}" stroke="{t["line"]}" stroke-width="2"/>'
            + text(x + 9, y + h / 2 + size * 0.36, s, size, t["text"], 700, MONO if mono else SANS)), w


def wrap(s, n):
    lines, cur = [], ""
    for word in s.split():
        if cur and len(cur) + 1 + len(word) > n:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    return lines + [cur] if cur else lines


# ---------- cards ----------

def hero(t, _):
    b = card(28, 28, 104, 104, t["card"], t, r=22)
    b += text(80, 108, P["initial"], 72, t["text"], 900, anchor="middle")
    hi = "Hi, I'm"
    b += text(158, 86, hi, 50, t["text"], 900)
    nx = 158 + tw(hi, 50) * 0.72 + 14  # heavy display text runs narrower than tw()'s average
    nw = tw(P["name"], 50) + 22
    b += card(nx, 40, nw, 60, t["pop"], t, r=10, sh=4) + text(nx + 11, 86, P["name"], 50, t["on_pop"], 900)
    b += text(160, 128, P["tagline"], 17, t["muted"], 600)
    x = 160
    for label, tint in P["tags"]:
        c, w = chip(x, 148, label, t[tint], t, size=12, mono=False, h=26)
        b += c
        x += w + 12
    s = P["site"]["label"]
    sw = tw(s, 14, True) + 28
    b += (f'<g transform="rotate(-6 {W - 40 - sw / 2} 52)">' + card(W - 40 - sw, 34, sw, 38, t["pop"], t, r=8, sh=4)
          + text(W - 40 - sw / 2, 58, s, 14, t["on_pop"], 800, MONO, "middle") + "</g>")
    return doc(W, 206, f"Hi, I'm {P['name']}. {P['tagline']}", t, b)


def badge(link):
    def draw(t, _):
        s = link["label"] + (f"  {link['handle']}" if link["handle"] else "")
        w = tw(s, 15) + 36
        body = card(3, 3, w, 40, t[link["tint"]], t, r=10, sh=4)
        body += text(3 + w / 2, 29, s, 15, t["text"], 800, anchor="middle")
        return doc(w + 12, 52, f"{link['label']} {link['handle']}".strip(), t, body, board=False)
    return draw


def github(t, d):
    days = d["days"]
    last_year = sum(list(days.values())[-365:])
    cur, start, longest = streaks(days)
    since = dt.date.fromisoformat(start).strftime("%-d %b") if start else "-"
    tiles = [
        (fmt(last_year), "contributions in", "the last year", "lx"),
        (f"{cur} day{'s' if cur != 1 else ''}", "current streak,", f"since {since}" if cur else "start one today", "go"),
        (f"{longest} days", "longest streak", "ever", "rd"),
        (fmt(sum(days.values())), "contributions", f"since {d['since']}", "x"),
    ]
    small = [(fmt(d["repos"]), "public repos", "yt"), (fmt(d["stars"]), "stars earned", "rd"),
             (fmt(d["live"]), "live deployments", "lx")]
    b = text(32, 54, "On GitHub", 30, t["text"], 900)
    b += text(W - 32, 52, f"redrawn every night · {dt.date.today().strftime('%-d %b %Y')}", 13, t["muted"], 500, MONO, "end")
    tw4 = (W - 64 - 3 * 18) / 4
    for i, (big, l1, l2, tint) in enumerate(tiles):
        x = 32 + i * (tw4 + 18)
        b += card(x, 80, tw4, 130, t[tint], t)
        b += text(x + 18, 134, big, 34, t["text"], 900)
        b += text(x + 18, 166, l1, 13, t["text"], 500, MONO) + text(x + 18, 184, l2, 13, t["text"], 500, MONO)
    tw3 = (W - 64 - 2 * 18) / 3
    for i, (big, label, tint) in enumerate(small):
        x = 32 + i * (tw3 + 18)
        b += card(x, 232, tw3, 64, t[tint], t)
        b += text(x + 18, 274, big, 28, t["text"], 900) + text(x + 30 + tw(big, 28), 272, label, 13, t["text"], 600, MONO)
    alt = (f"On GitHub: {fmt(last_year)} contributions in the last year, a {cur}-day current streak, longest streak "
           f"{longest} days, {fmt(sum(days.values()))} contributions since {d['since']}, {d['repos']} public repos, "
           f"{d['stars']} stars earned, {d['live']} live deployments.")
    return doc(W, 322, alt, t, b)


def heatmap(t, d):
    days = list(d["days"].items())
    today = dt.date.fromisoformat(days[-1][0])
    # 26 full weeks back to a Sunday, like GitHub's grid
    start = today - dt.timedelta(days=(today.weekday() + 1) % 7 + 25 * 7)
    span = [(k, v) for k, v in days if k >= start.isoformat()]
    total = sum(v for _, v in span)
    peak = max([v for _, v in span] + [1])
    cell, gap, x0, y0 = 28, 3, 40, 86
    b = text(28, 44, fmt(total), 22, t["text"], 900)
    b += text(36 + tw(fmt(total), 22), 44, "contributions in the last 6 months", 15, t["text"], 500, MONO)
    last_month = None
    for i, (k, v) in enumerate(span):
        day = dt.date.fromisoformat(k)
        col, row = i // 7, (day.weekday() + 1) % 7
        x, y = x0 + col * (cell + gap), y0 + row * (cell + gap)
        if day.month != last_month and row == 0:
            b += text(x, y0 - 10, day.strftime("%b"), 12, t["muted"], 600, MONO)
            last_month = day.month
        lvl = 0 if v == 0 else 1 + min(3, int(4 * v / (peak + 1)))
        b += f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="5" fill="{t["heat"][lvl]}"/>'
        b += text(x + cell / 2, y + cell / 2 + 4, v, 10 if v < 100 else 9, t["heat_ink"][lvl], 700, MONO, "middle")
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        b += text(x0 - 8, y0 + row * (cell + gap) + 18, name, 10, t["muted"], 500, MONO, "end")
    fy = y0 + 7 * (cell + gap) + 22
    b += text(28, fy, "contributions per day", 12, t["muted"], 500, MONO)
    lx = W - 28 - 5 * 18 - 40
    b += text(lx - 8, fy, "Less", 12, t["muted"], 500, MONO, "end")
    for i in range(5):
        b += f'<rect x="{lx + i * 18}" y="{fy - 12}" width="14" height="14" rx="3" fill="{t["heat"][i]}"/>'
    b += text(lx + 5 * 18 + 4, fy, "More", 12, t["muted"], 500, MONO)
    h = fy + 24
    return doc(W, h, f"{fmt(total)} contributions in the last 6 months", t, card(8, 8, W - 21, h - 21, t["card"], t) + b,
               board=True)


def smooth(pts):
    """Catmull-Rom through the points, as cubic Beziers."""
    path = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(len(pts) - 1):
        p0, p1, p2 = pts[max(i - 1, 0)], pts[i], pts[i + 1]
        p3 = pts[min(i + 2, len(pts) - 1)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        path += f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return path


def line30(t, d):
    span = list(d["days"].items())[-30:]
    total = sum(v for _, v in span)
    peak = max(v for _, v in span)
    top = max(4, -(-peak * 11 // 10))  # 10% headroom, never a flat zero axis
    x0, x1, y0, y1 = 70, W - 40, 80, 230
    pts = [(x0 + i * (x1 - x0) / 29, y1 - v / top * (y1 - y0)) for i, (_, v) in enumerate(span)]
    b = text(28, 44, fmt(total), 22, t["text"], 900)
    b += text(36 + tw(fmt(total), 22), 44, "contributions in the last 30 days", 15, t["text"], 500, MONO)
    for v in sorted({0, top // 2, peak}):
        y = y1 - v / top * (y1 - y0)
        b += f'<line x1="{x0}" y1="{y:.1f}" x2="{x1}" y2="{y:.1f}" stroke="{t["muted"]}" stroke-opacity=".25" stroke-dasharray="3 5"/>'
        b += text(x0 - 12, y + 4, v, 12, t["muted"], 600, MONO, "end")
    curve = smooth(pts)
    b += f'<path d="{curve} L{x1},{y1} L{x0},{y1} Z" fill="{t["pop"]}" fill-opacity=".22"/>'
    b += f'<path d="{curve}" fill="none" stroke="{t["pop"]}" stroke-width="3.5" stroke-linejoin="round"/>'
    for (k, v), (x, y) in zip(span, pts):
        b += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{t["card"]}" stroke="{t["pop"]}" stroke-width="2.5"/>'
        day = dt.date.fromisoformat(k)
        b += text(x, y1 + 22, day.day, 11, t["muted"], 600, MONO, "middle")
        if day.day == 1 or k == span[0][0]:
            b += text(x, y1 + 40, day.strftime("%b"), 11, t["text"], 700, MONO, "middle")
    h = 296
    return doc(W, h, f"{fmt(total)} contributions in the last 30 days", t, card(8, 8, W - 21, h - 21, t["card"], t) + b)


def whoami(t, _):
    w = P["whoami"]
    g = "#7ee2a3"
    b = card(8, 8, W - 21, 0, t["screen"], t)  # height patched below
    b += "".join(f'<circle cx="{34 + i * 20}" cy="32" r="6" fill="{c}"/>' for i, c in enumerate(["#ff5f57", "#febc2e", "#28c840"]))
    b += text(W / 2, 37, f"{w['host']}: ~", 13, t["on_screen"], 600, MONO, "middle", 'opacity=".7"')
    y = 82
    rows = [("$ whoami", None)]
    rows.append(("  ·  ".join(w["line1"]), "id"))
    rows += [(ln, None) for ln in wrap(w["line2"], 84)]
    rows += [("", None), ("$ cat now.txt", None)] + [("→ " + n, None) for n in w["now"]] + [("$ _", None)]
    for s, kind in rows:
        if s.startswith("$"):
            b += text(30, y, "$", 15, g, 800, MONO) + text(48, y, s[2:], 15, t["on_screen"], 800, MONO)
        elif kind == "id":
            b += text(30, y, s, 15, g, 700, MONO)
        elif s:
            b += text(30, y, s, 15, t["on_screen"], 400, MONO, extra='opacity=".88"')
        y += 26 if s else 12
    h = y + 10
    b = b.replace('height="0"', f'height="{h - 21}"')
    alt = f"whoami: {', '.join(w['line1'])}. {w['line2']} Now: " + "; ".join(w["now"])
    return doc(W, h, alt, t, b, board=False)


def label(title, sub):
    def draw(t, _):
        tw_ = tw(title, 26) + 34
        b = (f'<g transform="rotate(-2 {14 + tw_ / 2} 32)">' + card(10, 10, tw_, 46, t["pop"], t, r=10, sh=4)
             + text(10 + tw_ / 2, 43, title, 26, t["on_pop"], 900, anchor="middle") + "</g>")
        c, _ = chip(tw_ + 34, 20, sub, t["card"], t, size=13, h=28)
        return doc(W, 70, title, t, b + c, board=False)
    return draw


def ship(i):
    s = P["ships"][i]

    def draw(t, d):
        live = d["ships"][i]
        cw, ch = 440, 300
        b = card(8, 8, cw - 22, ch - 22, t[s["tint"]], t, r=16)
        b += card(26, 26, 64, 64, t["card"], t, r=14, sh=3) + text(58, 71, s["icon"], 34, t["text"], 400, anchor="middle")
        b += text(104, 58, s["name"], 26, t["text"], 900)
        c, _ = chip(104, 68, s["status"], t["go"], t, size=11, h=20)
        b += c
        b += card(cw - 66, 24, 34, 34, t["pop"], t, r=8, sh=3)
        b += f'<path d="M{cw - 57} 49 L{cw - 41} 33 M{cw - 52} 33 H{cw - 41} V44" stroke="{t["on_pop"]}" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
        y = 130
        for ln in wrap(s["line"], 40)[:3]:
            b += text(26, y, ln, 17, t["text"], 700)
            y += 24
        x = 26
        for name, tint in s["chips"]:
            c, w = chip(x, 210, name, t[tint], t)
            b += c
            x += w + 8
        lang = (live.get("primaryLanguage") or {}).get("name", "")
        stars = live["stargazerCount"]
        facts = [f for f in (lang, f"{stars} star{'s' if stars != 1 else ''}" if stars else "", s["status"]) if f]
        b += text(26, 262, "  ·  ".join(facts), 13, t["text"], 500, MONO)
        return doc(cw, ch, f"{s['name']}: {s['line']} {', '.join(facts)}.", t, b, board=False)
    return draw


def main():
    d = fetch()
    OUT.mkdir(exist_ok=True)
    jobs = {"hero": hero, "github": github, "graph-6m": heatmap, "line-30d": line30, "whoami": whoami,
            "label-ship": label("What I ship", f"{len(P['ships'])} flagship projects")}
    jobs.update({f"badge-{l['id']}": badge(l) for l in P["links"]})
    jobs.update({f"ship-{s['repo']}": ship(i) for i, s in enumerate(P["ships"])})
    for name, fn in jobs.items():
        for mode, t in THEMES.items():
            (OUT / f"{name}-{mode}.svg").write_text(fn(t, d))
    print(f"wrote {len(jobs) * 2} svgs, {sum(d['days'].values())} contributions since {d['since']}")


if __name__ == "__main__":
    main()
