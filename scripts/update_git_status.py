import argparse
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


API = "https://github-contributions-api.jogruber.de/v4/CerealYT?y=last"
ASSETS = Path(__file__).resolve().parents[1] / "profile" / "assets"
DAY = timedelta(days=1)
COLORS = ["#151515", "#4b4b4b", "#828282", "#b9b9b9", "#fbfbfb"]
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
CALENDAR_TOP = 110


def label(day):
    return f"{day.day:02d} {MONTHS[day.month - 1]} {day.year}"


def calendar(payload, as_of):
    rows = {}
    for item in payload["contributions"]:
        day = date.fromisoformat(item["date"])
        count, level = item["count"], item["level"]
        if day in rows or type(count) is not int or type(level) is not int:
            raise ValueError(f"Invalid or duplicate entry for {day}")
        if count < 0 or not 0 <= level < len(COLORS):
            raise ValueError(f"Invalid count or level for {day}")
        rows[day] = (count, level)

    end = as_of - DAY
    start = end - 364 * DAY
    if any(start + i * DAY not in rows for i in range(365)):
        raise ValueError(f"Contribution source is not complete through {end}")
    return [(day, *rows[day]) for day in (start + i * DAY for i in range(365))]


def streaks(days):
    run = longest = 0
    longest_end = None
    for day, count, _ in days:
        run = run + 1 if count else 0
        if run > longest:
            longest, longest_end = run, day
    return run, longest, longest_end


def grid_position(day, start):
    index = (day - start).days + (start.weekday() + 1) % 7
    col, row = divmod(index, 7)
    return 100 + col * 17, 83 + row * 17


def grid_content(days):
    start, end = days[0][0], days[-1][0]
    total = sum(count for _, count, _ in days)
    months, cells = [], []
    for day, count, level in days:
        x, y = grid_position(day, start)
        if day.day == 1:
            months.append(f'    <text x="{x}" y="72">{MONTHS[day.month - 1]}</text>')
        cells.append(
            f'    <rect x="{x}" y="{y}" width="12" height="12" rx="1" fill="{COLORS[level]}">'
            f'<title>{day.isoformat()} · {count}</title></rect>'
        )
    legend = [
        f'    <rect x="{858 + 17 * i}" y="221" width="12" height="12" rx="1" fill="{color}"/>'
        for i, color in enumerate(COLORS)
    ]
    return "\n".join([
        '  <g font-family="monospace" fill="#fff">',
        '    <text x="46" y="37" font-weight="700" font-size="19" letter-spacing="1.2">GITHUB CONTRIBUTIONS</text>',
        f'    <text x="1034" y="37" text-anchor="end" font-size="15">{total:,} CONTRIBUTIONS</text>',
        '  </g>',
        '  <g font-family="monospace" font-size="12" fill="#b5b5b5">',
        *months,
        '    <text x="82" y="109" text-anchor="end">MON</text>',
        '    <text x="82" y="143" text-anchor="end">WED</text>',
        '    <text x="82" y="177" text-anchor="end">FRI</text>',
        f'    <text x="46" y="231">{label(start)} – {label(end)}</text>',
        '    <text x="845" y="231" text-anchor="end">LESS</text>',
        '    <text x="950" y="231">MORE</text>',
        *legend,
        '  </g>',
        '  <g aria-hidden="true">',
        *cells,
        '  </g>',
    ])


def calendar_glitch(days):
    start = days[0][0]
    active = [(day, count) for day, count, _ in days[-90:] if count]
    paths = []
    for i, (day, _) in enumerate(sorted(active, key=lambda item: (-item[1], item[0]))[:3]):
        x, local_y = grid_position(day, start)
        y = local_y + CALENDAR_TOP
        colors = (
            ("cyan", "#53f3ff", f"M{x-2} {y+10}v-12h12m3 4h19m4 0h9"),
            ("pink", "#ff30ad", f"M{x+14} {y+2}v12h-12m7-4h27"),
            ("white", "#ffffff", f"M{x+2} {y+12}h5m12-14h8"),
        )
        paths.extend(
            f'<path class="relay-pulse relay-{name}" style="--relay-gap: {.24+.22*i:.2f}s" '
            f'd="{contour}" stroke="{color}"/>'
            for name, color, contour in colors
        )
    return "\n".join(paths)


def replace_region(svg, key, replacement):
    match = re.search(
        rf'(?m)^(?P<indent> *)<g id="{re.escape(key)}">\n[\s\S]*?^(?P=indent)</g>$',
        svg,
    )
    if not match:
        raise ValueError(f"Missing SVG group for {key}")
    indent = match["indent"]
    body = "\n".join(indent + "  " + line for line in replacement.splitlines())
    return svg[:match.start()] + (
        f'{indent}<g id="{key}">\n{body}\n{indent}</g>'
    ) + svg[match.end():]


def snapshot_content(days):
    total = sum(count for _, count, _ in days)
    streak, _, _ = streaks(days)
    return f'''<g font-family="monospace" fill="#fff">
  <text x="45" y="405" font-size="15" font-weight="700" letter-spacing="1.4">GITHUB SNAPSHOT</text>
  <text x="45" y="425" font-size="12" fill="#adadad">{label(days[-1][0])}</text>
  <text x="372" y="418" font-size="24" font-weight="700">{total:,}</text>
  <text x="486" y="416" font-size="14" letter-spacing=".7" fill="#d2d2d2">CONTRIBUTIONS / 365D</text>
  <text x="729" y="418" font-size="25" font-weight="700">{streak}D</text>
  <text x="814" y="416" font-size="15" letter-spacing="1" fill="#d2d2d2">CURRENT STREAK</text>
</g>'''


def date_range(end, length):
    if end is None or not length:
        return "—"
    start = end - (length - 1) * DAY
    return f"{label(start)[:-5]} – {label(end)[:-5]}"


def streak_card(days):
    current, longest, longest_end = streaks(days)
    first, last = days[0][0], days[-1][0]
    total = sum(count for _, count, _ in days)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="480" height="195" viewBox="0 0 480 195" role="img" aria-labelledby="title desc">
  <title id="title">GitHub contribution streak</title>
  <desc id="desc">{total:,} contributions from {label(first)} through {label(last)}. Current streak {current} days. Longest streak {longest} days.</desc>
  <rect x=".5" y=".5" width="479" height="194" fill="#000" stroke="#393939"/>
  <path d="M159 32V161M321 32V161" stroke="#393939"/>
  <path d="M255 43a36 36 0 1 1-30 0" fill="none" stroke="#fff" stroke-width="4.6" stroke-linecap="round"/>
  <path d="M240 25c5 5 1 8 6 11 2-1 3-3 3-5 5 5 5 12 1 16-5 5-15 5-20-1-4-5-1-11 3-14 0 4 2 6 4 6 3-3 2-7 3-13zm0 13c0 5-4 5-4 9 3 2 8 2 10-1 0-3-3-5-6-8z" fill="#fff" fill-rule="evenodd"/>
  <g font-family="monospace" text-anchor="middle" fill="#f5f5f5">
    <text x="80" y="85" font-size="26" font-weight="700">{total:,}</text>
    <text x="240" y="84" font-size="28" font-weight="700">{current}</text>
    <text x="400" y="85" font-size="26" font-weight="700">{longest}</text>
    <text x="80" y="119" font-size="12">TOTAL CONTRIBUTIONS</text>
    <text x="240" y="130" font-size="13" font-weight="700">CURRENT STREAK</text>
    <text x="400" y="119" font-size="12">LONGEST STREAK</text>
    <g fill="#adadad" font-size="11">
      <text x="80" y="147">PAST 365 DAYS</text>
      <text x="240" y="154">{date_range(last, current)}</text>
      <text x="400" y="147">{date_range(longest_end, longest)}</text>
    </g>
  </g>
</svg>
'''

def output_files(days):
    start, end = days[0][0], days[-1][0]
    total = sum(count for _, count, _ in days)
    description = f"{total:,} contributions from {label(start)} – {label(end)}. Each square represents a day."
    paths = {}
    header = ASSETS / "profile-hud.svg"
    paths[header] = replace_region(header.read_text(), "activity-snapshot", snapshot_content(days))
    calendar_path = ASSETS / "block-github-stats.svg"
    svg = replace_region(calendar_path.read_text(), "activity-calendar", grid_content(days))
    pattern = r'(<desc id="description">)[^<]*(</desc>)'
    svg, changed = re.subn(pattern, lambda m: m[1] + description + m[2], svg, count=1)
    if changed != 1:
        raise ValueError(f"Missing calendar description in {calendar_path.name}")
    paths[calendar_path] = replace_region(svg, "activity-grid-glitch", calendar_glitch(days))
    paths[ASSETS / "activity-streak.svg"] = streak_card(days)
    return paths


def main():
    parser = argparse.ArgumentParser(description="Refresh the GitHub activity SVGs.")
    parser.add_argument("--input", type=Path, help="Use an existing calendar response for a local run.")
    parser.add_argument("--as-of", type=date.fromisoformat, help="Override today's date for a repeatable run.")
    args = parser.parse_args()
    if args.input:
        payload = json.loads(args.input.read_text())
    else:
        request = Request(API, headers={"User-Agent": "CerealYT-fill-profile-activity/1.0"})
        with urlopen(request, timeout=25) as response:
            payload = json.load(response)
    today = args.as_of or datetime.now(ZoneInfo("Europe/Zurich")).date()
    updates = output_files(calendar(payload, today))
    for path, content in updates.items():
        if not path.exists() or path.read_text() != content:
            path.write_text(content)
            print(f"Updated {path.name}")


if __name__ == "__main__":
    main()
