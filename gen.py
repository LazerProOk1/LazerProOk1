"""Draws the window of README.md: Saint Petersburg as it is this hour, and behind it a year of contributions as mountains.

The sun, the moon and the colors of the sky are computed for the city and the hour, the weather comes from
Open-Meteo (CC BY 4.0, no key). Runs every hour in .github/workflows/window.yml, needs only Python:
GITHUB_TOKEN=$(gh auth token) python gen.py"""
import json, math, os, random, re, sys, urllib.request
from datetime import datetime, timedelta, timezone

LOGIN = os.environ.get("LOGIN", "LazerProOk1")
# edit me: the first line is there at once, the rest comes with the mountains; for a wide and a narrow picture
WORDS = (["Saint Petersburg is flat.", "The mountains are my year on GitHub."],
         ["Saint Petersburg is flat.", "The mountains are", "my year on GitHub."])
LAT, LON, ZONE = 59.94, 30.31, timezone(timedelta(hours=3))

QUERY = """query($login:String!){ user(login:$login){ contributionsCollection{ contributionCalendar{
  weeks{ contributionDays{ contributionCount weekday } } } } } }"""
WEATHER = f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}&hourly=temperature_2m,weather_code,cloud_cover,wind_speed_10m&wind_speed_unit=ms"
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
    answer = load("https://api.github.com/graphql", json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
                  {"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"})
    if "errors" in answer:
        raise SystemExit(answer["errors"])
    weeks = answer["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [[0] * len(weeks) for _ in range(7)]
    for w, week in enumerate(weeks):
        for day in week["contributionDays"]:
            days[day["weekday"]][w] = day["contributionCount"]
    return days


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


def spring(stiffness, damping):
    """The springs of Ice as a CSS easing, and how long they take in seconds."""
    x, v, path = 0.0, 0.0, [0.0]
    while len(path) < 240 and (abs(x - 1) > .002 or abs(v) > .04):
        for _ in range(10):
            v += (stiffness * (1 - x) - damping * v) / 600
            x += v / 600
        path.append(x)
    return f"linear({','.join(f'{p:.3f}' for p in path[::2])},1)", len(path) / 60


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


def heavens(W, shore, ceiling, now, high, clouds, colors):
    """ceiling is how high the sun and the moon may climb: they pass below the words."""
    defs = [gradient("sky", [(0, colors[0], 1), (.55, colors[1], 1), (1, colors[2], 1)], 0, shore)]
    out = [f'<rect width="{W}" height="{shore}" fill="url(#sky)"/>']
    place = lambda h, az: (W * min(.97, max(.03, (az - 40) / 280)), shore - 24 - h * (shore - 24 - ceiling) / 54)
    clear, night = 1 - clouds * .9, min(1, max(0, (-high - 5) / 7))
    if night * clear > .05:
        dice = random.Random(7)
        out.append(f'<g fill="#fff" opacity="{night * clear:.2f}">' + "".join(
            f'<circle cx="{dice.uniform(0, W):.0f}" cy="{dice.random() ** 1.4 * shore * .8:.0f}" r="{dice.choice((.6, .8, 1.2))}" opacity="{dice.uniform(.3, 1):.2f}"/>' for _ in range(W // 7)) + "</g>")
    if high > -6:
        x, y = place(high, body_at(now)[1])
        glow = "#fff3d6" if high > 8 else "#ffc98f"
        defs.append(f'<radialGradient id="glow"><stop stop-color="{glow}" stop-opacity="{.85 * clear + .1:.2f}"/><stop offset="1" stop-color="{glow}" stop-opacity="0"/></radialGradient>')
        out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{W * .2 + 40:.0f}" fill="url(#glow)"/>')
        if high > -1 and clouds < .8:
            out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="15" fill="#fffaf0" opacity="{clear:.2f}"/>')
    age = (now - datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)).total_seconds() / 86400 / 29.530588853 % 1
    up, az = body_at(now, age * 360)
    if up > 0 and high < 3 and clouds < .8 and .03 < age < .97:
        x, y = place(up, az)
        defs.append('<radialGradient id="halo"><stop stop-color="#dfe9ff" stop-opacity=".5"/><stop offset="1" stop-color="#dfe9ff" stop-opacity="0"/></radialGradient>')
        out.append(f'<g opacity="{clear:.2f}"><circle cx="{x:.0f}" cy="{y:.0f}" r="70" fill="url(#halo)"/>{moon(age, x, y, 13)}</g>')
    return defs, out


def cloud_bank(W, shore, high, clouds, colors):
    """Long soft clouds that drift a little; the more of the sky they cover, the more there are."""
    dice, day = random.Random(3), min(1, max(0, (high + 6) / 16))
    tint = mix(mix(colors[1], colors[2], .5), "#ffffff" if high > -3 else "#8fa0c0", .15 + .45 * day)
    defs = [f'<radialGradient id="cloud"><stop stop-color="{tint}" stop-opacity=".8"/><stop offset=".6" stop-color="{tint}" stop-opacity=".35"/><stop offset="1" stop-color="{tint}" stop-opacity="0"/></radialGradient>']
    out = "".join(f'<ellipse class="c{i % 2}" cx="{dice.uniform(0, W):.0f}" cy="{dice.uniform(.44, .86) * shore:.0f}" rx="{dice.uniform(110, 260):.0f}" ry="{dice.uniform(12, 34):.0f}" fill="url(#cloud)"/>'
                  for i in range(round(clouds * W / 55)))
    css = "".join(f"@keyframes c{i}{{from{{transform:translateX({-s}px)}}to{{transform:translateX({s}px)}}}}.c{i}{{animation:c{i} {sec}s ease-in-out infinite alternate}}" for i, s, sec in ((0, 26, 40), (1, -18, 31)))
    return ([css], defs, [out]) if out else ([], [], [])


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

def height(row, at):
    """A day is a peak on a wide foot. Square root keeps one record day from flattening the rest of the year."""
    return sum(math.sqrt(n) * (.66 * math.exp(-((at - i) / .72) ** 2 / 2) + .34 * math.exp(-((at - i) / 2.3) ** 2 / 2))
               for i, n in enumerate(row) if n)


def mountains(days, W, shore, limit, tone):
    """limit(x) is the line that peaks may not cross at x: under the words, or near the upper edge."""
    weeks, first, step = len(days[0]), shore - 20, 2.5
    x0, x1, gap = W * .03, W * .94, 2 if W < 500 else 3
    xs = [i * gap for i in range(W // gap + 1)] + [W]
    raw = [[height(row, (x - x0) / (x1 - x0) * (weeks - 1) - (d - 3) / 7) for x in xs] for d, row in enumerate(days)]
    scale = min([(first + d * step - limit(x)) / v for d, row in enumerate(raw) for x, v in zip(xs, row) if v > .01], default=0)
    top = min(first + d * step - v * scale for d, row in enumerate(raw) for v in row)
    css, defs, shapes = [], [], []
    ease, seconds = spring(70, 13)
    for d, row in enumerate(raw):
        base = first + d * step
        snow, slope, foot = tone(d / 6)
        defs.append(gradient(f"g{d}", [(0, snow, 1), (.45, slope, 1), (1, foot, 1)], top, base))
        defs.append(f'<path id="r{d}" d="M0 {base}L' + "L".join(f"{x} {base - v * scale:.1f}" for x, v in zip(xs, row)) + f'L{W} {base}Z"/>')
        css.append(f".r{d}{{transform-origin:0 {base}px;animation-delay:{1.1 + d * .08:.2f}s}}")
        shapes.append(f'<use href="#r{d}" class="r r{d}" fill="url(#g{d})"/>')
    # first, or it would reset the delays
    css.insert(0, f"@keyframes r{{from{{transform:scaleY(0)}}}}.r{{animation:r {seconds:.2f}s {ease} backwards}}")
    return css, defs, "".join(shapes)


def city(W, shore, hour, dark):
    """One roof line, as the city has it, and three things that stand out: the Fortress, the Admiralty, Saint Isaac's."""
    dice, x, d, windows = random.Random(1703), -6, [f"M-6 {shore}"], []
    busy = .08 if hour < 6 else .3 if hour < 9 else .5 if hour < 23 else .25
    while x < W + 6:
        wide, tall = dice.randint(16, 38), dice.choice((11, 12, 13, 13, 14, 15, 17))
        roof = shore - tall
        d.append(f"L{x} {roof + 2}l2 -2" if dice.random() < .5 else f"L{x} {roof}")
        chimney = x + dice.randint(5, wide - 6)
        d.append(f"L{chimney} {roof}v-3h2v3L{x + wide} {roof}")
        for wx in range(x + 3, x + wide - 3, 4):
            for wy in range(roof + 4, shore - 3, 4):
                if dice.random() < busy:
                    windows.append(f"M{wx} {wy}h1.6v2h-1.6z")
        x += wide
    d.append(f"L{x} {shore}Z")
    a, b, c = round(W * .16), round(W * .4), round(W * .5)
    s = shore
    d += [f"M{a - 20} {s}v-17h26v-10h1v-9h2v-7h1.6L{a + 12.5} {s - 78}L{a + 14.4} {s - 43}h1.6v7h2v9h1v27Z",  # Peter and Paul: a nave, a tower, a needle
          f"M{b - 22} {s}v-15h15v-9h3v-8h2.6l1.6 -4L{b + 1} {s - 64}L{b + 2.2} {s - 36}l1.6 4h2.6v8h3v9h15v15Z",  # the Admiralty: a long house with a spire
          f"M{c - 24} {s}v-19h5v-6q2.5 -4 5 0v6h4v-11h1v-3q0 -13 8 -14v-4h1v-4h2v4h1v4q8 1 8 14v3h1v11h4v-6q2.5 -4 5 0v6h5v19Z"]  # Saint Isaac's: a dome with a lantern, two belfries
    glow = f'<path fill="#ffd184" opacity="{dark:.2f}" d="{"".join(windows)}"/>' if dark > .05 else ""
    return "".join(d), glow


def window(days, now, air, narrow):
    W, H, shore, side, size, lead, start = (400, 430, 344, 22, 26, 33, 46) if narrow else (860, 440, 356, 34, 34, 43, 62)
    words, local = WORDS[narrow], now.astimezone(ZONE)
    says, kind, much = CODES.get(air["code"], ("", "", 0)) if air else ("", "", 0)
    clouds, wind = (max(air["clouds"], .75 if much else 0), min(air["wind"], 14)) if air else (.25, 2)
    high = body_at(now)[0]
    day, dark = min(1, max(0, (high + 7) / 17)), min(1, max(0, (1 - high) / 5))
    colors = sky_colors(high, clouds)

    def tone(near):
        """Snow, slope and foot of a ridge: the far ones take the color of the air."""
        far_, near_ = [(mix(a, b, day)) for a, b in (("#dcebff", "#ffffff"), ("#5f8bd0", "#b4d0f1"), ("#2b4a86", "#8fb4e2"))], [(mix(a, b, day)) for a, b in (("#a9c6ee", "#ffffff"), ("#22407c", "#6b9cda"), ("#0d1c3e", "#3c6cb4"))]
        haze = (1 - near) * .32 + (.45 if kind == "fog" else .12 * clouds)
        low = max(0, 1 - abs(high - 1) / 8) * (1 - clouds) * .5  # a low sun paints the snow
        snow, slope, foot = (mix(a, b, near) for a, b in zip(far_, near_))
        return mix(mix(snow, colors[2], low), colors[1], haze * .5), mix(mix(slope, colors[2], low * .5), colors[1], haze), mix(foot, colors[2], haze)

    right = side + max(measure(line, size, "bold", -22) for line in words)
    below = start + lead * (len(words) - 1) + size * .55
    css, body = [], []
    defs, sky = heavens(W, shore, below + 26, now, high, clouds, colors)
    body += sky
    for whole, new in zip((css, defs, body), cloud_bank(W, shore, high, clouds, colors)):
        whole += new

    more, shades, ridges = mountains(days, W, shore, lambda x: below if x < right + 18 else size * 1.3, tone)
    css += more
    defs += shades
    body.append(ridges)

    line, glow = city(W, shore, local.hour, dark)
    wall = mix(mix("#050b1a", "#31496b", day), colors[1], .12)
    water = [mix(c, mix("#091730", "#2c64a8", day), .5) for c in (colors[2], colors[0])]
    defs += [f'<g id="city"><path fill="{wall}" d="{line}"/>{glow}</g>', gradient("water", [(0, water[0], 1), (1, water[1], 1)], shore, H),
             gradient("fade", [(0, "#fff", 1), (1, "#fff", 0)], shore, H), f'<mask id="deep" maskUnits="userSpaceOnUse" x="0" y="{shore}" width="{W}" height="{H - shore}"><rect y="{shore}" width="{W}" height="{H - shore}" fill="url(#fade)"/></mask>',
             f'<clipPath id="card"><rect width="{W}" height="{H}" rx="16"/></clipPath>']
    if kind == "fog":
        defs.append(gradient("mist", [(0, colors[2], 0), (.7, colors[2], .75), (1, colors[2], .55)], shore * .25, shore))
        body.append(f'<rect width="{W}" height="{shore}" fill="url(#mist)"/>')
    body.append(f'<use href="#city"/><rect y="{shore}" width="{W}" height="{H - shore}" fill="url(#water)"/>'
                f'<g mask="url(#deep)"><g opacity=".4" transform="translate(0 {shore * 1.34:.1f}) scale(1 -.34)">{ridges}</g><use href="#city" opacity=".6" transform="translate(0 {shore * 2 + 3}) scale(1 -1)"/></g>'
                f'<rect y="{shore}" width="{W}" height="2.5" fill="{mix(wall, colors[2], .35)}"/>')
    dice = random.Random(9)
    body.append(f'<path fill="none" stroke="{colors[2]}" stroke-opacity=".28" stroke-linecap="round" d="' + "".join(
        f"M{dice.uniform(0, W):.0f} {shore + 10 + (H - shore - 14) * dice.random() ** .8:.0f}h{dice.uniform(8, 46):.0f}" for _ in range(W // 24)) + '"/>')
    if kind in ("snow", "rain"):
        more, drops = falling(W, H, kind, much, wind)
        css += more
        body += drops

    ink = readable(mix(colors[0], colors[1], .45))
    first, *rest = [flush(line, side, start + i * lead, size, ink, "bold", -22) for i, line in enumerate(words)]
    css.append("@keyframes w{from{opacity:0}}.w{animation:w .9s ease 1.2s backwards}")
    body.append(f'{first}<g class="w">{"".join(rest)}</g>')
    title = " ".join(words)
    if says:
        said = f"{air['degrees']:+d}°".replace("-", "−").replace("+0", "0") + f" and {says} at {local:%H:%M}"
        body.append(flush(said, side, H - 20, 13.5 if narrow else 14.5, readable(mix(*water, .7), 4.5)))
        title += f" Now it is {said}."
    return svg(W, H, title, "".join(css), f'<defs>{"".join(defs)}</defs><g clip-path="url(#card)">{"".join(body)}</g>')


if __name__ == "__main__":
    hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    days, air = contributions(), weather(hour)
    os.makedirs("out", exist_ok=True)
    for name, narrow in (("wide", False), ("narrow", True)):
        with open(f"out/{name}.svg", "w", encoding="utf-8") as f:
            f.write(window(days, hour, air, narrow))
    # the message of the commit in the output branch, and how window.yml knows that this hour is done
    print(f"Saint Petersburg, {hour.astimezone(ZONE):%Y-%m-%d %H:%M}" + (f", {air['degrees']:+d}°, {CODES.get(air['code'], ('unknown',))[0]}" if air else ""))
