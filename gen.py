"""Draws the window of README.md: a house in Saint Petersburg as it is this hour, where every window is a day of the year.

The sun, the moon and the colors of the sky are computed for the city and the hour, the weather comes from
Open-Meteo (CC BY 4.0, no key). Runs every hour in .github/workflows/window.yml, needs only Python:
GITHUB_TOKEN=$(gh auth token) python gen.py"""
import json, math, os, random, re, sys, urllib.request
from datetime import datetime, timedelta, timezone

LOGIN = os.environ.get("LOGIN", "LazerProOk1")
# edit me
WORDS = ["Every window is a day.", "If it’s lit, I was coding."]
LAT, LON, ZONE = 59.94, 30.31, timezone(timedelta(hours=3))

QUERY = """query($login:String!){ user(login:$login){ contributionsCollection{ contributionCalendar{
  weeks{ contributionDays{ contributionLevel date weekday } } } } } }"""
WEATHER = f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}&hourly=temperature_2m,weather_code,cloud_cover,wind_speed_10m&wind_speed_unit=ms"
LEVELS = ("NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE")
# codes of WMO: what to say, what falls and how much of it
CODES = {0: ("clear sky", "", 0), 1: ("mostly clear", "", 0), 2: ("some clouds", "", 0), 3: ("overcast", "", 0), 45: ("fog", "fog", 1), 48: ("fog", "fog", 1),
         51: ("drizzle", "rain", 1), 53: ("drizzle", "rain", 1), 55: ("drizzle", "rain", 2), 56: ("freezing drizzle", "rain", 1), 57: ("freezing drizzle", "rain", 2),
         61: ("light rain", "rain", 1), 63: ("rain", "rain", 2), 65: ("heavy rain", "rain", 3), 66: ("freezing rain", "rain", 1), 67: ("freezing rain", "rain", 3),
         71: ("light snow", "snow", 1), 73: ("snow", "snow", 2), 75: ("heavy snow", "snow", 3), 77: ("snow grains", "snow", 1),
         80: ("light showers", "rain", 1), 81: ("showers", "rain", 2), 82: ("heavy showers", "rain", 3), 85: ("snow showers", "snow", 2), 86: ("heavy snow showers", "snow", 3),
         95: ("thunderstorm", "rain", 3), 96: ("thunderstorm", "rain", 3), 97: ("thunderstorm", "rain", 3), 99: ("thunderstorm", "rain", 3)}


# ---------------------------------------------------------------- data

def load(url, data=None, headers={}):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, data, {"User-Agent": "profile-window", **headers}), timeout=20))


def contributions():
    """Weeks as on GitHub: the weekday, from 0 for Sunday, to the date and how much was done, 0 to 4."""
    answer = load("https://api.github.com/graphql", json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
                  {"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"})
    if "errors" in answer:
        raise SystemExit(answer["errors"])
    return [{day["weekday"]: (day["date"], LEVELS.index(day["contributionLevel"])) for day in week["contributionDays"]}
            for week in answer["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]]


def weather(hour):
    """The weather of one hour. None when the service is down: then the sky is right and nothing is said about the weather."""
    try:
        at = f"{hour:%Y-%m-%dT%H:%M}"
        now = {name: values[0] for name, values in load(f"{WEATHER}&start_hour={at}&end_hour={at}")["hourly"].items()}
        return dict(code=now["weather_code"], degrees=round(now["temperature_2m"]), clouds=now["cloud_cover"] / 100, wind=now["wind_speed_10m"])
    except (OSError, KeyError, ValueError, TypeError, IndexError) as error:
        print("no weather:", error, file=sys.stderr)


# ---------------------------------------------------------------- drawing

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "parts/onest.json"), encoding="utf-8") as f:
    FONT = json.load(f)
PAIR = re.compile(r"(-?\d+) (-?\d+)")


def measure(s, size, face="text", track=0):
    glyphs, kern = FONT[face]["glyphs"], FONT[face]["kern"]
    return sum(glyphs[c][0] + kern.get(s[i:i + 2], 0) + track for i, c in enumerate(s)) * size / 1000


def bearing(s, size, face="text"):
    """The empty space before the first letter: without it lines of different sizes share one left edge."""
    return min(int(px) for px, _ in PAIR.findall(FONT[face]["glyphs"][s[0]][1])) * size / 1000


def outline(s, face="text", track=0):
    """One line as a single path in thousandths of the size, from the origin. track is in the same units."""
    glyphs, kern, x, d = FONT[face]["glyphs"], FONT[face]["kern"], 0, []
    for i, c in enumerate(s):
        advance, shape = glyphs[c]
        d.append(PAIR.sub(lambda m: f"{x + int(m[1])} {m[2]}", shape))
        x += advance + kern.get(s[i:i + 2], 0) + track
    return "".join(d)


def text(s, x, y, size, fill, face="text", track=0):
    return f'<path fill="{fill}" transform="translate({x:.2f} {y:.2f}) scale({size / 1000:g})" d="{outline(s, face, track)}"/>'


def flush(s, x, y, size, fill, face="text", track=0):
    return text(s, x - bearing(s, size, face), y, size, fill, face, track)


def mix(a, b, t):
    pair = zip(*(bytes.fromhex(c[1:]) for c in (a, b)))
    return "#" + "".join(f"{round(p + (q - p) * t):02x}" for p, q in pair)


def svg(w, h, title, css, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{title}">'
            f'<style>{css}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>{body}</svg>\n')


def light(color):
    """How bright a color is for the eye, 0 to 1."""
    r, g, b = ((c / 255 / 12.92 if c < 11 else ((c / 255 + .055) / 1.055) ** 2.4) for c in bytes.fromhex(color[1:]))
    return .2126 * r + .7152 * g + .0722 * b


def readable(back, least=3):
    """White while it has enough contrast, or at least more than ink has."""
    white, ink = 1.05 / (light(back) + .05), (light(back) + .05) / (light("#0d1f3c") + .05)
    return "#ffffff" if white >= least or white > ink else "#0d1f3c"


def gradient(name, stops, y0, y1):
    return (f'<linearGradient id="{name}" gradientUnits="userSpaceOnUse" x1="0" y1="{y0:.0f}" x2="0" y2="{y1:.0f}">'
            + "".join(f'<stop offset="{at}" stop-color="{color}" stop-opacity="{opacity}"/>' for at, color, opacity in stops) + "</linearGradient>")


# ---------------------------------------------------------------- sky

def body_at(moment, ahead=0):
    """Height and azimuth in degrees of the sun, or of a body that is `ahead` of it along the ecliptic."""
    n = (moment - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400
    g = math.radians(357.528 + .9856003 * n)
    lon = math.radians(280.46 + .9856474 * n + 1.915 * math.sin(g) + .02 * math.sin(2 * g) + ahead)
    tilt, lat = math.radians(23.439), math.radians(LAT)
    up = math.asin(math.sin(tilt) * math.sin(lon))
    hour = math.radians((18.697374558 + 24.06570982441908 * n) * 15 + LON) - math.atan2(math.cos(tilt) * math.sin(lon), math.cos(lon))
    high = math.asin(math.sin(lat) * math.sin(up) + math.cos(lat) * math.cos(up) * math.cos(hour))
    return math.degrees(high), (math.degrees(math.atan2(math.sin(hour), math.cos(hour) * math.sin(lat) - math.tan(up) * math.cos(lat))) + 180) % 360


# height of the sun: the color overhead, half-way down and above the roofs
SKY = [(-18, "#050a18", "#0a1630", "#15294d"), (-13, "#0a1430", "#152a5a", "#33508a"), (-7, "#1f3168", "#5a66a8", "#e8a27e"), (-1, "#2c4a8c", "#8d8cc0", "#ffb284"),
       (5, "#3b77c8", "#8db8ea", "#ffdcb4"), (15, "#2f7bdc", "#74b1f2", "#cde5fb"), (60, "#2873da", "#66a9f2", "#c4e0fb")]


def sky_colors(high, clouds):
    high = max(-18, min(59.9, high))
    i = max(k for k, row in enumerate(SKY) if row[0] <= high)
    t = (high - SKY[i][0]) / (SKY[i + 1][0] - SKY[i][0])
    colors = [mix(a, b, t) for a, b in zip(SKY[i][1:], SKY[i + 1][1:])]
    even = mix(mix(*colors[:2], .5), colors[2], .4)  # under clouds the sky is one color, and a grey one
    grey = sum(bytes.fromhex(even[1:])) // 3
    grey = "#" + "".join(f"{min(255, round(grey * k)):02x}" for k in ((.76, 1, 1.42) if high < 0 else (.88, 1, 1.16)))
    return [mix(c, grey, clouds * .8) for c in colors]


def moon(age, x, y, r):
    """The lit part of the disc. age goes from 0, new, over .5, full, to 1."""
    side, p = (1, age) if age < .5 else (-1, 1 - age)
    return (f'<path transform="translate({x:.0f} {y:.0f}) rotate(-20) scale({side} 1)" fill="#fdf6e3" '
            f'd="M0 {-r}A{r} {r} 0 0 1 0 {r}A{abs(r * math.cos(2 * math.pi * p)):.1f} {r} 0 0 {int(p > .25)} 0 {-r}Z"/>')


def heavens(W, shore, roof, ceiling, now, high, clouds, colors):
    """The sun and the moon rise from behind the roof and climb to the ceiling, below the words."""
    defs = [gradient("sky", [(0, colors[0], 1), (.55, colors[1], 1), (1, colors[2], 1)], 0, roof + 40)]
    out = [f'<rect width="{W}" height="{shore}" fill="url(#sky)"/>']
    place = lambda h, az: (W * min(.97, max(.03, (az - 40) / 280)), roof - 2 - h * (roof - 2 - ceiling) / 54)
    clear, night = 1 - clouds * .9, min(1, max(0, (-high - 5) / 7))
    if night * clear > .15:
        dice = random.Random(7)
        out.append(f'<g fill="#fff" opacity="{night * clear:.2f}">' + "".join(
            f'<circle cx="{dice.uniform(0, W):.0f}" cy="{dice.random() ** 1.4 * shore * .8:.0f}" r="{dice.choice((.6, .8, 1.2))}" opacity="{dice.uniform(.3, 1):.2f}"/>' for _ in range(W // 7)) + "</g>")
    if high > -6:
        x, y = place(high, body_at(now)[1])
        glow = "#ffffff" if high > 8 else "#ffd2a1"
        defs.append(f'<radialGradient id="glow"><stop stop-color="{glow}" stop-opacity="{.6 * clear + .1:.2f}"/><stop offset="1" stop-color="{glow}" stop-opacity="0"/></radialGradient>')
        out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{W * .2 + 40:.0f}" fill="url(#glow)"/>')
        if high > -1 and clouds < .8:
            out.append(f'<g fill="#fffaf0" opacity="{clear:.2f}"><circle cx="{x:.0f}" cy="{y:.0f}" r="46" opacity=".16"/><circle cx="{x:.0f}" cy="{y:.0f}" r="30" opacity=".28"/><circle cx="{x:.0f}" cy="{y:.0f}" r="17"/></g>')
    age = (now - datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)).total_seconds() / 86400 / 29.530588853 % 1
    up, az = body_at(now, age * 360)
    if up > 0 and high < 3 and clouds < .8 and .03 < age < .97:
        x, y = place(up, az)
        defs.append('<radialGradient id="halo"><stop stop-color="#dfe9ff" stop-opacity=".5"/><stop offset="1" stop-color="#dfe9ff" stop-opacity="0"/></radialGradient>')
        out.append(f'<g opacity="{clear:.2f}"><circle cx="{x:.0f}" cy="{y:.0f}" r="70" fill="url(#halo)"/>{moon(age, x, y, 13)}</g>')
    return defs, out


def cloud_bank(W, top, bottom, high, clouds, colors):
    """Flat clouds of a few round bars. They cross the sky without an end; the more of it they cover, the more there are."""
    dice, day = random.Random(3), min(1, max(0, (high + 6) / 16))
    tint = mix(mix(colors[1], colors[2], .5), "#ffffff" if high > -3 else "#8fa0c0", .1 + .6 * day * (1 - clouds * .4))
    around = W + 260  # a cloud goes out on the right as its copy comes in on the left
    layers, count = ([], []), round(clouds * around / 85)
    for i in range(count):
        x, y, k = ((i * .618 + .22) % 1) * around - 130, top + (bottom - top) * ((i * .38 + .1) % 1), dice.uniform(.7, 1.25)
        bars = [(-70, 0, 150), (-38, -11, 78), (-96, 11, 118)][:2 + i % 2]
        layers[i % 2].append(f'<g opacity="{dice.uniform(.35, .6):.2f}">' + "".join(
            f'<rect x="{x + a * k:.0f}" y="{y + b * k:.0f}" width="{w * k:.0f}" height="{13 * k:.0f}" rx="{6.5 * k:.1f}"/>' for a, b, w in bars) + "</g>")
    css = [f"@keyframes c{{to{{transform:translateX({around}px)}}}}"] + [f".c{i}{{animation:c {sec}s linear infinite}}" for i, sec in enumerate((90, 135))]
    out = "".join(f'<g class="c{i}"><g id="c{i}">{"".join(some)}</g><use href="#c{i}" x="{-around}"/></g>' for i, some in enumerate(layers) if some)
    return (css, [], [f'<g fill="{tint}">{out}</g>']) if out else ([], [], [])


def falling(W, H, kind, much, wind):
    """Snow or rain in layers. A layer is drawn twice, one above the other, and moves by its own height without a seam."""
    dice, css, out = random.Random(5), [], []
    for i, near in enumerate((.55, .8, 1.15)):
        drift = wind * (9 if kind == "snow" else 7) * near
        spots = [(dice.uniform(-abs(drift), W + abs(drift)), dice.uniform(0, H)) for _ in range(round(W * much / (11 if kind == "snow" else 9)))]
        if kind == "snow":
            shape, seconds = "".join(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{dice.uniform(1, 2) * near:.1f}"/>' for x, y in spots), 9 / near
            layer = f'<g id="f{i}" fill="#fff" opacity="{.45 + near * .4:.2f}">{shape}</g>'
        else:
            long = 11 * near
            shape, seconds = "".join(f"M{x:.0f} {y:.0f}l{drift / H * long:.1f} {long:.0f}" for x, y in spots), 1.15 / near
            layer = f'<path id="f{i}" fill="none" stroke="#dbe8fa" stroke-width="{near:.1f}" opacity="{.16 + near * .16:.2f}" d="{shape}"/>'
        css.append(f"@keyframes f{i}{{to{{transform:translate({drift:.0f}px,{H}px)}}}}.f{i}{{animation:f{i} {seconds:.1f}s linear infinite}}")
        out.append(f'<g class="f{i}">{layer}<use href="#f{i}" x="{-drift:.0f}" y="{-H}"/></g>')
    return css, out


# ---------------------------------------------------------------- land

class Sketch:
    """Flat shapes in the order they are drawn; neighbours of one color share a path."""

    def __init__(self, paint):
        self.paint, self.parts = paint, []

    def add(self, color, d, lit=False):
        color = self.paint(color, lit)
        if self.parts and self.parts[-1][0] == color:
            self.parts[-1][1].append(d)
        else:
            self.parts.append((color, [d]))

    def box(self, color, x, y, w, h, lit=False):
        self.add(color, f"M{x:g} {y:g}h{w:g}v{h:g}h{-w:g}z", lit)

    def even(self, color, x, base, half, lit=False):
        """A shape with an axis: half of its outline as (distance from the axis, height), from the ground up."""
        side = [f"{x + a:g} {base - b:g}" for a, b in half] + [f"{x - a:g} {base - b:g}" for a, b in reversed(half)]
        self.add(color, "M" + "L".join(side) + "Z", lit)

    def dome(self, color, x, base, r, tall, lit=False):
        self.add(color, f"M{x - r:g} {base:g}C{x - r:g} {base - tall * .75:g} {x - r * .55:g} {base - tall:g} {x:g} {base - tall:g}S{x + r:g} {base - tall * .75:g} {x + r:g} {base:g}z", lit)

    def svg(self):
        return "".join(f'<path fill="{color}" d="{"".join(d)}"/>' for color, d in self.parts)


WHITE, GOLD, GLASS, STONE = "#f7f3ea", "#eab64c", "#4b5f80", "#b9b3ac"


def tower(s, x, base):
    """The bell tower of the Peter and Paul Fortress and its needle."""
    for half, low, high in ((11, 0, 34), (8, 34, 48), (5.5, 48, 59)):
        s.even("#efd6a2", x, base, [(half, low), (half, high)], True)
        s.box(WHITE, x - half - 1, base - high - .8, half * 2 + 2, 1.8, True)
        for k in (-1, 1):
            s.box(WHITE, x + k * (half - 1.4) - .7, base - high, 1.4, high - low, True)
        s.box(GLASS, x - 1.5, base - high + 3.5, 3, 6)
    s.even(GOLD, x, base, [(5, 60), (4, 64), (2, 67), (1.6, 72), (.35, 116), (0, 116)], True)
    s.box(GOLD, x - 1.6, base - 113.5, 3.2, .9, True)


def isaac(s, x, base):
    """Saint Isaac's Cathedral: a portico, a ring of columns, the golden dome and small bell towers."""
    wall, pale = "#aeb0b8", "#dcd9d6"
    s.even(wall, x, base, [(35, 0), (35, 27)], True)
    s.box(pale, x - 36, base - 28.6, 72, 2.2, True)
    for k in (-1, 1):
        s.even(wall, x + k * 26, base, [(4.6, 28), (4.6, 38)], True)
        s.box(GLASS, x + k * 26 - 1.4, base - 36, 2.8, 6)
        s.box(pale, x + k * 26 - 5.4, base - 39, 10.8, 1.4, True)
        s.dome(GOLD, x + k * 26, base - 39, 4.6, 6, True)
        s.box(GOLD, x + k * 26 - .4, base - 48, .8, 4, True)
    s.even(pale, x, base, [(17, 27), (0, 36)], True)
    s.box("#7e8290", x - 16, base - 22, 32, 22, True)
    for i in range(7):
        s.box(pale, x - 16 + i * 5, base - 23, 2, 23, True)
    s.box(pale, x - 17, base - 28.6, 34, 3, True)
    s.even(wall, x, base, [(15, 33), (15, 36), (12, 36), (12, 50)], True)
    s.box(pale, x - 16, base - 37, 32, 1.8, True)
    for i in range(8):
        s.box(pale, x - 14.4 + i * 3.94, base - 49, 1.2, 12.5, True)
    s.box(pale, x - 16, base - 50.4, 32, 2, True)
    s.even(wall, x, base, [(12.5, 50), (12.5, 54)], True)
    s.dome(GOLD, x, base - 54, 13, 17, True)
    s.even(pale, x, base, [(2.8, 70), (2.8, 77)], True)
    s.dome(GOLD, x, base - 77, 3, 4.6, True)
    s.box(GOLD, x - .5, base - 87, 1, 6, True)
    s.box(GOLD, x - 2, base - 85, 4, .9, True)


def house(weeks, W, x0, base, step, dark, day, snowy, paint):
    """The calendar of contributions as a house: seven floors, a window for every day, a shop for every month."""
    floor, ground, n = 17, 25, len(weeks)
    x1, left = W - x0, (W - n * step) / 2  # the walls, and where the windows begin
    top = base - ground - floor * 7 - 5
    s, wall, copper, slate = Sketch(paint), "#8dbbb0", "#7ea596", "#e9eff7" if snowy else "#6f7d8f"

    # neighbours, the roof with its garrets and chimneys, the turrets over the corners
    for a, b, color in ((-8, x0, "#d9a58f"), (x1, W + 8, "#e6c78f")):
        s.box(color, a, top + 34, b - a, base - top - 34)
        s.box(WHITE, a, top + 32, b - a, 2.4)
        s.add(slate, f"M{a} {top + 32}v-7H{b}v7z")
        for row in range(6):
            for at in range(2):
                s.box(GLASS, a + (b - a - 8) * (at + .5) / 2 + (8 if a < 0 else 0) - 2.5, top + 42 + row * 17, 5, 8)
    s.add(slate, f"M{x0 + 2} {top}l8 -13H{x1 - 10}l8 13z")
    count = max(4, round((x1 - x0) / 88))
    garrets = [W / 2 + (i - (count - 1) / 2) * (x1 - x0 - 70) / count for i in range(count)]
    for x in garrets:
        if abs(x - W / 2) > 30:
            s.add("#c9d2dc", f"M{x - 6:.1f} {top - 1}v-8l6 -5l6 5v8z")
            s.add(GLASS, f"M{x - 2.6:.1f} {top - 2}v-5a2.6 2.6 0 0 1 5.2 0v5z")
    for x in ((a + b) / 2 for a, b in zip(garrets, garrets[1:])):
        if abs(x - W / 2) > 30:
            s.box("#b07d6c", x - 5, top - 22, 10, 12)
            s.box(slate, x - 6, top - 23.4, 12, 2.2)
    s.even(WHITE, W / 2, top, [(37, 0), (37, 3), (0, 21)])
    s.even(wall, W / 2, top, [(30, 2.5), (0, 17)])
    s.add(GLASS, f"M{W / 2 - 3.2} {top - 7}a3.2 3.2 0 1 1 6.4 0a3.2 3.2 0 1 1 -6.4 0z")
    for x in (x0 + 11, x1 - 11):
        s.box(wall, x - 9, top - 14, 18, 14)
        s.box(WHITE, x - 10.5, top - 16, 21, 2.4)
        s.add(GLASS, f"M{x - 3} {top - 3}v-6a3 3 0 0 1 6 0v6z")
        s.dome(copper, x, top - 16, 9, 13)
        s.even(copper, x, top - 28, [(1.6, 0), (1.2, 5), (.3, 17), (0, 17)])

    # the walls
    s.box(wall, x0, top, x1 - x0, base - top)
    s.box("#a8aeb4", x0, base - ground, x1 - x0, ground)
    for i in range(int((base - top - ground) // 8)):  # corner stones
        w = (9, 6)[i % 2]
        s.box(WHITE, x0, top + 4 + i * 8, w, 6.8)
        s.box(WHITE, x1 - w, top + 4 + i * 8, w, 6.8)
    for k in (2, 5):
        s.box(WHITE, x0, top + 4 + k * floor, x1 - x0, 1)
    s.box(WHITE, x0 - 2, top - 1.5, x1 - x0 + 4, 4)
    s.box("#6f9a90", x0, top + 2.5, x1 - x0, 1.2)
    s.box(WHITE, x0 - 1, base - ground - 1, x1 - x0 + 2, 2.2)

    # shops: a month is as wide as its weeks
    months, names, edges = [], [], []
    for i, week in enumerate(weeks):
        name = min(week.values())[0][:7]
        if not months or months[-1][0] != name:
            months.append([name, i, i])
        months[-1][2] = i + 1
    for k, (name, a, b) in enumerate(months):
        a, b = left + a * step, left + b * step
        edges.append(a)
        if k:
            s.box(WHITE, a - 1, top + 3, 2, base - top - ground - 3)
        color, room = ("#3f6f86", "#a6574b", "#4d7a63", "#8a6a3d", "#5d5f8f", "#9a5a72")[k % 6], b - a - 5
        s.box("#56657c", a + 2.5, base - 13, room, 13)
        s.box(color, a + 1.5, base - ground + 3, b - a - 3, 9.6)
        if room > 30:
            s.box("#e9e3d6", b - 12.5, base - 12, .9, 12)
            s.box("#e9e3d6", a + 2.5 + (room - 10) / 2, base - 12, .9, 12)
            names.append((datetime.strptime(name, "%Y-%m").strftime("%b"), (a + b) / 2, base - ground + 10.6))
    out = s.svg()
    signs = "".join(text(name, x - measure(name, 8.6, "bold", 10) / 2, y, 8.6, mix("#ffe9c4", "#ffffff", day), "bold", 10) for name, x, y in names)

    # windows. The frames of a week are drawn once and repeated; not as a pattern, Safari puts those a little aside
    y0, w, h = top + 5, 7, 10.4
    gap = (step - w) / 2
    white, shut = paint(WHITE, False), paint("#46597a", False)

    def column(days):
        rows = [d * floor for d in days]
        return ("".join(f"M{gap - 1.1} {y + 2.4:g}h{w + 2.2}v{h + 2.2}h{-w - 2.2}zM{gap - 2} {y + h + 4:g}h{w + 4}v1.5h{-w - 4}zM{gap - 1.8} {y + 1.2:g}h{w + 3.6}v1.4h{-w - 3.6}z" for y in rows),
                "".join(f"M{gap} {y + 3.6:g}h{w}v{h}h{-w}z" for y in rows), "".join(f"M{step / 2 - .45} {y + 3.6:g}h.9v{h}h-.9zM{gap} {y + 7}h{w}v.9h{-w}z" for y in rows))
    frames, crosses, defs = [], [], []
    for days in sorted({tuple(sorted(week)) for week in weeks}, key=len, reverse=True):  # the first and the last week may be not whole
        frame, glass, cross = column(days)
        name = f"{days[0]}{days[-1]}"
        defs.append(f'<g id="w{name}"><path fill="{white}" d="{frame}"/><path fill="{shut}" d="{glass}"/></g><path id="x{name}" fill="{white}" d="{cross}"/>')
        for i, week in enumerate(weeks):
            if tuple(sorted(week)) == days:
                frames.append(f'<use href="#w{name}" x="{left + i * step:g}" y="{y0}"/>')
                crosses.append(f'<use href="#x{name}" x="{left + i * step:g}" y="{y0}"/>')
    defs += [
            '<radialGradient id="warm"><stop stop-color="#ffc468" stop-opacity=".55"/><stop offset="1" stop-color="#ffc468" stop-opacity="0"/></radialGradient>']
    out += "".join(frames)
    dice, late, lights, last = random.Random(53), random.Random(7), {}, max(date for week in weeks for date, _ in week.values())
    shine = [mix(a, b, dark) for a, b in (("#d9a85c", "#9c6b35"), ("#efbb62", "#d9963f"), ("#ffcf6e", "#ffc05a"), ("#ffe08c", "#ffe6a6"))]
    for i, week in enumerate(weeks):
        for d, (date, level) in week.items():
            x, y = left + i * step + gap, y0 + d * floor + 3.6
            if not level:
                continue
            # windows that light up at the same moment are one group
            rows, halos, extra = lights.setdefault(round(3 + (i + .5) / n * 26 + late.uniform(0, 5)), ({}, [], []))
            rows.setdefault(level, []).append(f"M{x:g} {y:g}h{w}v{h}h{-w}z")
            if level > 2 and dark > .05:
                halos.append(f'<circle cx="{x + w / 2:g}" cy="{y + h / 2:g}" r="{10 + level * 2}"/>')
            luck = dice.random()
            if date == last:  # today: somebody sits there with a laptop
                extra.append(f'<path fill="#3a2a2a" d="M{x + .6:g} {y + h:g}v-2.4q0 -1.6 1.8 -1.6q1.8 0 1.8 1.6v2.4zM{x + 1.1:g} {y + 5:g}a1.35 1.35 0 1 1 2.7 0a1.35 1.35 0 1 1 -2.7 0z"/><path class="now" fill="#dff1ff" d="M{x + 4.6:g} {y + h - 3:g}h1.9l-.5 3h-1.9z"/>')
            elif luck < .3:  # curtains
                extra.append(f'<path fill="{mix("#fff4dc", "#6b3f17", dark)}" opacity=".5" d="M{x:g} {y:g}h2.4q0 6 -2.4 8zM{x + w:g} {y:g}h-2.4q0 6 2.4 8z"/>')
            elif luck < .38:  # a plant
                extra.append(f'<path fill="#4b6b4a" d="M{x + 1.4:g} {y + h:g}v-1.8h2.4v1.8zM{x + 2.6:g} {y + h - 1.6:g}q-2.6 -1.6 -1.8 -4q1.6 1 1.8 3q.4 -2.6 2.2 -3q0 3 -2.2 4z"/>')
            elif luck < .41:  # a cat
                extra.append(f'<path fill="#2b2530" d="M{x + 1.6:g} {y + h:g}q-.4 -3.4 1.4 -4.2l0 -1.8l.9 .8h.9l.9 -.8v2.4q-.2 1 -.9 1.2q1 1 .8 2.4z"/>')
    out += "".join(f'<g class="on" style="animation-delay:{at / 10:g}s">' + (f'<g fill="url(#warm)" opacity="{dark:.2f}">{"".join(halos)}</g>' if halos else "")
                   + "".join(f'<path fill="{shine[level - 1]}" d="{"".join(some)}"/>' for level, some in sorted(rows.items())) + "".join(extra) + "</g>"
                   for at, (rows, halos, extra) in sorted(lights.items())) + "".join(crosses)

    # somebody walks on every roof of this city
    x, y = W * .585, top - 13
    fur = mix("#070b14", "#2d3444", day)
    out += (f'<g fill="{fur}"><path d="M{x} {y}q-1 -8 4 -9.5l0 -4.2l2.2 1.9h2.4l2.2 -1.9v5.2q-.4 2.4 -2.4 3q1.6 3 .8 5.5z"/>'
            f'<path class="tail" fill="none" stroke="{fur}" stroke-width="1.8" stroke-linecap="round" d="M{x + 1} {y - 1}q-7 1 -7 -4t-3 -4"/></g>'
            f'<path class="eyes" fill="#ffd76b" d="M{x + 5.4} {y - 10.4}h1.1v1.1h-1.1zM{x + 8.1} {y - 10.4}h1.1v1.1h-1.1z"/>')
    # the lights go on from the first week to the last; every 20 seconds they go off and on again in the same order
    css = ["@keyframes on{0%{opacity:0}3.5%,91%{opacity:1}95%,to{opacity:0}}.on{animation:on 20s ease-in-out infinite backwards}",
           f"@keyframes tail{{to{{transform:rotate(14deg)}}}}.tail{{transform-origin:{x + 1:.0f}px {y - 1:.0f}px;animation:tail 1.9s ease-in-out infinite alternate}}",
           "@keyframes now{to{opacity:.65}}.now{animation:now 1.4s ease-in-out infinite alternate}",
           "@keyframes eyes{0%,94%{opacity:1}95%,98%{opacity:0}99%{opacity:1}}.eyes{animation:eyes 6s infinite}"]
    return css, defs, out, signs, edges[1:], (garrets[1], garrets[-2]) if count > 4 else (garrets[0], garrets[-1]), top


def lamps(W, shore, dark, xs, post):
    """Street lamps along the water and, at night, the long lights they drop into it."""
    top, css, groups = shore - 15, [], [[] for _ in range(3)]
    out = f'<path fill="none" stroke="{post}" stroke-width="1.3" d="{"".join(f"M{x:g} {shore - 4}V{top}" for x in xs)}"/>'
    globes = "".join(f'<circle cx="{x:g}" cy="{top}" r="2"/>' for x in xs)
    if dark < .05:
        return [], [], out + f'<g fill="#f3efe4">{globes}</g>'
    for i, x in enumerate(xs):
        groups[i % 3].append(f"M{x:g} {shore + 5}V{shore + (56, 38, 47)[i % 3]}")
    defs = ['<radialGradient id="lamp"><stop stop-color="#ffc56b" stop-opacity=".6"/><stop offset="1" stop-color="#ffc56b" stop-opacity="0"/></radialGradient>',
            gradient("streak", [(0, "#ffd08a", .75), (1, "#ffb65c", 0)], shore, shore + 60)]
    out += f'<g opacity="{dark:.2f}">' + "".join(f'<circle cx="{x:g}" cy="{top}" r="12" fill="url(#lamp)"/>' for x in xs) + f'<g fill="#fff0cf">{globes}</g>'
    for i, group in enumerate(groups):
        css.append(f".s{i}{{animation:s {5 + i * 1.7:.1f}s linear infinite}}")
        out += f'<path class="s{i}" fill="none" stroke="url(#streak)" stroke-width="2.6" stroke-dasharray="3 1.4 5 2 2 1.6 4 2" d="{"".join(group)}"/>'
    css.append("@keyframes s{to{stroke-dashoffset:-21}}")
    return css, defs, out + "</g>"


def moment(W, roof, local, tower):
    """What the city does at some hours: the cannon of the Fortress at noon, fireworks when a year begins."""
    if local.hour == 12:
        x, y = tower - 40, roof - 4
        smoke = "".join(f'<circle cx="{x - a:.0f}" cy="{y - b}" r="{r}"/>' for a, b, r in ((2, 3, 6), (10, 8, 9), (22, 8, 10), (15, 17, 8), (34, 13, 7)))
        css = ["@keyframes p{0%{transform:scale(.1);opacity:0}1.5%{opacity:.95}14%{transform:translate(-5px,-6px) scale(1);opacity:.9}60%,to{transform:translate(-44px,-26px) scale(1.7);opacity:0}}"
               f".p{{transform-origin:{x:.0f}px {y}px;animation:p 12s cubic-bezier(.2,.6,.4,1) 1.5s infinite backwards}}"]
        puffs = f'<g class="p" fill="#fff" opacity=".85">{smoke}</g>'
        return "The noon cannon has just fired.", css, puffs
    if (local.month, local.day) == (1, 1) and local.hour < 2:
        # a rocket goes up, then sparks fly out along the rays: a short dash that runs from the middle of a ray to its end
        dice, out = random.Random(local.year), []
        css = ["@keyframes b{0%,12%{stroke-dasharray:13 60;stroke-dashoffset:13.5;transform:none;opacity:1}38%{opacity:1}62%,to{stroke-dasharray:13 60;stroke-dashoffset:-26;transform:translateY(9px);opacity:0}}",
               "@keyframes r{0%{stroke-dasharray:9 99;stroke-dashoffset:10;opacity:1}11%{opacity:1}13%,to{stroke-dasharray:9 99;stroke-dashoffset:-60;opacity:0}}",
               ".b{animation:b 4.8s cubic-bezier(.12,.75,.35,1) infinite}.r{animation:r 4.8s linear infinite}"]
        for i, (at, color) in enumerate(zip((.09, .33, .47, .62, .72, .92), ("#ffd76e", "#8fd0ff", "#ff9db0", "#fff3d0", "#9cf0c8", "#ffb26b"))):
            x, y, r = W * at, roof - dice.uniform(48, 84), dice.uniform(38, 50)
            # sparks of three lengths, not quite evenly, and a pale heart
            sparks = [(k * math.pi / 13 + dice.uniform(-.06, .06), (31, 17, 25)[k % 3] + dice.uniform(-2, 2)) for k in range(26)]
            rays = ["".join(f"M{math.cos(t) * 2:.1f} {math.sin(t) * 2:.1f}L{math.cos(t) * far:.1f} {math.sin(t) * far:.1f}" for t, far in some) for some in ([v for v in sparks if v[1] > 20], [v for v in sparks if v[1] <= 20])]
            out.append(f'<g transform="translate({x:.0f} {y:.0f}) scale({r / 30:.2f})" fill="none" stroke="{color}" stroke-width="1.3" stroke-linecap="round">'
                       f'<path class="r t{i}" opacity="0" d="M0 60V0"/><path class="b t{i}" d="{rays[0]}"/><path class="b t{i}" stroke="{mix(color, "#ffffff", .6)}" d="{rays[1]}"/></g>')
            css.append(f".t{i}{{animation-delay:{-(i * 5 % 6) * .8 - .3:.1f}s}}")
        return "Happy New Year!", css, "".join(out)
    return "", [], ""


def window(weeks, now, air, narrow):
    W, H, shore, side, size, lead, start = (400, 450, 376, 22, 28, 35, 48) if narrow else (860, 470, 396, 34, 34, 43, 62)
    words, local = WORDS, now.astimezone(ZONE)
    says, kind, much = CODES.get(air["code"], ("", "", 0)) if air else ("", "", 0)
    clouds, wind = (max(air["clouds"], .75 if much else 0), min(air["wind"], 14)) if air else (.25, 2)
    high = body_at(now)[0]
    day, dark = min(1, max(0, (high + 7) / 17)), min(1, max(0, (1 - high) / 5))
    colors = sky_colors(high, clouds)

    def paint(color, lit):
        """A color of the city at this hour; what is lit at night stays warm, and gold shines."""
        night = "#f5c56e" if color == GOLD else mix(mix(color, "#ffb45e", .3), "#0b1530", .36) if lit else mix(color, "#0b1530", .82)
        return mix(night, mix(color, colors[1], .1 + .14 * clouds + (.25 if kind == "fog" else 0)), day if high < 10 else 1)

    below, snowy = start + lead * (len(words) - 1) + size * .55, bool(air) and air["degrees"] < 0
    css, body = [], []
    step = 13 if narrow else 14
    more, frames, front, signs, xs, marks, roof = house(weeks[-26:] if narrow else weeks, W, side, shore - 4, step, dark, day, snowy, paint)
    roof -= 13
    defs, sky = heavens(W, shore, roof, below + 34, now, high, clouds, colors)
    css += more
    defs += frames
    body += sky
    for whole, new in zip((css, defs, body), cloud_bank(W, below + 6, roof - 20, high, clouds, colors)):
        whole += new

    ink = readable(mix(colors[0], colors[1], .45))

    # what stands behind the house, softened by the air
    far, tall = Sketch(lambda color, lit: mix(paint(color, lit), colors[2], .22 + (.3 if kind == "fog" else 0))), 1.45 if narrow else 1.6
    tower(far, 0, 0)
    dome = Sketch(far.paint)
    isaac(dome, 0, 0)
    if dark > .05:
        body.append(f'<g fill="url(#lamp)" opacity="{dark * .5:.2f}">' + "".join(f'<ellipse cx="{x:.0f}" cy="{roof}" rx="120" ry="80"/>' for x in marks) + "</g>")
        defs.append(gradient("town", [(0, "#ffb066", 0), (1, "#ffb066", dark * (.1 + .16 * clouds))], roof - 110, roof + 20))
        body.append(f'<rect y="{roof - 110}" width="{W}" height="180" fill="url(#town)"/>')
    says_too, more, event = moment(W, roof, local, marks[0])
    css += more
    body += [event, f'<g transform="translate({marks[0]:.1f} {roof + 78}) scale({tall})">{far.svg()}</g><g transform="translate({marks[1]:.1f} {roof + 92}) scale({tall})">{dome.svg()}</g>']
    water = [mix(c, mix("#091730", "#123f7a", day), .5) for c in (colors[2], colors[0])]
    quay = f'<path fill="{paint("#a9a3a0", False)}" d="M0 {shore - 4}h{W}v6H0z"/><path fill="{paint("#d4cec8", False)}" d="M0 {shore - 4.6}h{W}v1.6H0z"/>'
    defs += [f'<g id="city">{front}{quay}</g>', gradient("water", [(0, water[0], 1), (1, water[1], 1)], shore, H),
             gradient("fade", [(0, "#fff", 1), (1, "#fff", 0)], shore, H), f'<mask id="deep" maskUnits="userSpaceOnUse" x="0" y="{shore}" width="{W}" height="{H - shore}"><rect y="{shore}" width="{W}" height="{H - shore}" fill="url(#fade)"/></mask>',
             f'<clipPath id="card"><rect width="{W}" height="{H}" rx="16"/></clipPath>']
    if kind == "fog":
        defs.append(gradient("mist", [(0, colors[2], 0), (.7, colors[2], .75), (1, colors[2], .55)], shore * .25, shore))
        body.append(f'<rect width="{W}" height="{shore}" fill="url(#mist)"/>')
    more, glows, posts = lamps(W, shore, dark, xs, paint("#4a5568", False))
    css += more
    defs += glows
    body.append(f'<use href="#city"/>{signs}<rect y="{shore + 2}" width="{W}" height="{H - shore}" fill="url(#water)"/>'
                f'<g mask="url(#deep)"><use href="#city" opacity=".6" transform="translate(0 {shore * 2 + 4}) scale(1 -1)"/></g>')
    dice = random.Random(9)
    glints = [[], [], []]
    for i in range(W // 30):
        glints[i % 3].append(f"M{((i * .618) % 1) * W:.0f} {shore + 12 + i * (H - shore - 50) // (W // 30)}h{dice.uniform(14, 52):.0f}")
    css.append("@keyframes g{from{transform:translateX(-9px);opacity:1}to{transform:translateX(9px);opacity:.35}}" + "".join(f".g{i}{{animation:g {2.6 + i * .7:.1f}s ease-in-out {-i * 1.3:.1f}s infinite alternate}}" for i in range(3)))
    body.append(f'<g stroke="{colors[2]}" stroke-opacity=".34" stroke-width="1.2" stroke-linecap="round">' + "".join(f'<path class="g{i}" d="{"".join(some)}"/>' for i, some in enumerate(glints)) + f"</g>{posts}")
    if kind in ("snow", "rain"):
        more, drops = falling(W, H, kind, much, wind)
        css += more
        body += drops

    body += [flush(line, side, start + i * lead, size, ink, "bold", -22) for i, line in enumerate(words)]
    title = " ".join(words)
    if says:
        said = f"{air['degrees']:+d}°".replace("-", "−").replace("+0", "0") + f" and {says} at {local:%H:%M}"
        body.append(flush(said, side, H - 20, 13.5 if narrow else 14.5, readable(mix(*water, .7), 4.5)))
        title += f" Now it is {said}."
    if says_too:
        body.append(flush(says_too, side, H - (39 if says else 20), 13.5 if narrow else 14.5, readable(mix(*water, .7), 4.5)))
        title += " " + says_too
    return svg(W, H, title, "".join(css), f'<defs>{"".join(defs)}</defs><g clip-path="url(#card)">{"".join(body)}</g>')


if __name__ == "__main__":
    hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    weeks, air = contributions(), weather(hour)
    os.makedirs("out", exist_ok=True)
    for name, narrow in (("wide", False), ("narrow", True)):
        with open(f"out/{name}.svg", "w", encoding="utf-8") as f:
            f.write(window(weeks, hour, air, narrow))
    # the message of the commit in the output branch, and how window.yml knows that this hour is done
    print(f"Saint Petersburg, {hour.astimezone(ZONE):%Y-%m-%d %H:%M}" + (f", {air['degrees']:+d}°, {CODES.get(air['code'], ('unknown',))[0]}" if air else ""))
