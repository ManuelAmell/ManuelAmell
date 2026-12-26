"""Render the profile's telemetry cards from the GitHub API (stdlib only)."""
import datetime as dt
import json
import os
import re
import urllib.request
from collections import Counter
from pathlib import Path

USER = "ManuelAmell"
ROOT = Path(__file__).resolve().parent.parent
# Notebook outputs, markup and build files drown out the actual code.
SKIP_LANGS = {"Jupyter Notebook", "HTML", "CSS", "Makefile", "CMake", "Dockerfile", "RenderScript"}
# Code mostly written by others: event challenge files, a teammate's project.
SKIP_REPOS = {"ctf-noche-bugena-2026", "Enchiladitos"}
FONT = "'Fira Code', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"


def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": query, "variables": variables}).encode(),
        {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": "profile-stats"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        body = json.load(res)
    if body.get("errors"):
        raise SystemExit(f"GraphQL error: {body['errors']}")
    return body["data"]["user"]


def fetch_days(today):
    start = dt.date.fromisoformat(gql("query($u:String!){user(login:$u){createdAt}}", u=USER)["createdAt"][:10])
    query = """query($u:String!,$a:DateTime!,$b:DateTime!){user(login:$u){contributionsCollection(from:$a,to:$b){
      contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""
    days = {}
    for year in range(start.year, today.year + 1):
        cal = gql(query, u=USER, a=f"{year}-01-01T00:00:00Z", b=f"{year}-12-31T23:59:59Z")
        for week in cal["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for d in week["contributionDays"]:
                if start.isoformat() <= d["date"] <= today.isoformat():
                    days[d["date"]] = d["contributionCount"]
    return dict(sorted(days.items()))


def streaks(days):
    longest = run = 0
    counts = list(days.values())
    for n in counts:
        run = run + 1 if n else 0
        longest = max(longest, run)
    # Today may simply not have a contribution yet.
    tail = counts if counts[-1] else counts[:-1]
    current = next((i for i, n in enumerate(reversed(tail)) if not n), len(tail))
    return current, longest


def card(height, label, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="{height}" viewBox="0 0 1200 {height}" role="img" aria-label="{label}" font-family="{FONT}">
  <rect x=".5" y=".5" width="1199" height="{height - 1}" rx="12" fill="#020B1A" stroke="#185FA5"/>
{body}
</svg>
"""


def activity_svg(days, today):
    current, longest = streaks(days)
    since = next(iter(days))[:4]
    tiles = [(f"{sum(days.values()):,}", f"contributions since {since}"),
             (str(current), "day current streak"), (str(longest), "day longest streak")]
    out = []
    for i, (value, label) in enumerate(tiles):
        x = 48 + i * 400
        out.append(f'  <text x="{x}" y="78" font-size="52" font-weight="700" fill="#E8EEF7">{value}</text>'
                   f'<text x="{x}" y="112" font-size="20" fill="#85B7EB">{label}</text>')
    weeks = [[today - dt.timedelta(days=(51 - w) * 7 + 6 - d) for d in range(7)] for w in range(52)]
    totals = [sum(days.get(d.isoformat(), 0) for d in w) for w in weeks]
    peak = max(max(totals), 1)
    base, plot, step = 356, 160, 1104 / 52
    out.append('  <text x="48" y="168" font-size="20" fill="#B5D4F4">Contributions per week, last 12 months</text>')
    best = totals.index(max(totals))
    last_month = None
    for i, (week, n) in enumerate(zip(weeks, totals)):
        x = 48 + i * step
        h = max(n / peak * (plot - 24), 2)
        r = min(4, h / 2)
        w = step - 5
        out.append(f'  <path d="M{x:.1f} {base}v{-(h - r):.1f}q0 {-r:.1f} {r:.1f} {-r:.1f}h{w - 2 * r:.1f}q{r:.1f} 0 {r:.1f} {r:.1f}v{h - r:.1f}z" '
                   f'fill="{"#00E5FF" if i == best else "#378ADD"}"><title>Week of {week[0]}: {n}</title></path>')
        if i == best:
            tx = min(max(x + w / 2, 80), 1120)
            out.append(f'  <text x="{tx:.0f}" y="{base - h - 9:.0f}" text-anchor="middle" font-size="18" font-weight="700" fill="#E8EEF7">{n}</text>')
        month = week[0].strftime("%b")
        if month != last_month and last_month is not None and i < 50:
            out.append(f'  <text x="{x:.0f}" y="386" font-size="18" fill="#5A8DBF">{month}</text>')
        last_month = month
    out.append(f'  <path d="M48 {base + .5}H1152" stroke="#185FA5"/>')
    label = f"{tiles[0][0]} contributions, {current}-day current streak, {longest}-day longest streak"
    return card(410, label, "\n".join(out))


def fetch_repos():
    return gql("""query($u:String!){user(login:$u){all:repositories(ownerAffiliations:OWNER,privacy:PUBLIC){totalCount}
      repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){nodes{name
      languages(first:20,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}}}""", u=USER)


def languages_svg(repos):
    sizes = Counter()
    for repo in repos["repositories"]["nodes"]:
        if repo["name"] not in SKIP_REPOS:
            for e in repo["languages"]["edges"]:
                if e["node"]["name"] not in SKIP_LANGS:
                    sizes[e["node"]["name"]] += e["size"]
    total = sum(sizes.values())
    top = sizes.most_common(6)
    out = ['  <text x="48" y="52" font-size="20" fill="#B5D4F4">Code by language, public repos</text>'
           '<text x="1152" y="52" text-anchor="end" font-size="18" fill="#5A8DBF">notebooks and markup excluded</text>']
    for i, (name, size) in enumerate(top):
        y, share = 78 + i * 40, size / total
        w = max(share / (top[0][1] / total) * 780, 8)
        out.append(f'  <text x="48" y="{y + 20}" font-size="20" fill="#E8EEF7">{name}</text>'
                   f'<path d="M250 {y + 4}h{w - 4:.1f}q4 0 4 4v12q0 4 -4 4h-{w - 4:.1f}z" fill="#378ADD"/>'
                   f'<text x="{250 + w + 14:.0f}" y="{y + 21}" font-size="20" font-weight="700" fill="#E8EEF7">{share:.0%}</text>')
    return card(78 + len(top) * 40 + 24, "Code by language: " + ", ".join(f"{n} {s / total:.0%}" for n, s in top), "\n".join(out))


def update_neofetch(public, today):
    path = ROOT / "assets/neofetch.svg"
    svg = path.read_text()
    svg, a = re.subn(r"(Repos    </tspan><tspan class=\"v\">)[^<]*", rf"\g<1>{public} public", svg)
    svg, b = re.subn(r"(Updated  </tspan><tspan class=\"ok\">)[^<]*", rf"\g<1>{today:%b %Y}", svg)
    if a != 1 or b != 1:
        raise SystemExit("neofetch.svg: expected one Repos and one Updated row")
    path.write_text(svg)


def main():
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=-5))).date()
    days, repos = fetch_days(today), fetch_repos()
    (ROOT / "assets/activity.svg").write_text(activity_svg(days, today))
    (ROOT / "assets/languages.svg").write_text(languages_svg(repos))
    update_neofetch(repos["all"]["totalCount"], today)


if __name__ == "__main__":
    main()
