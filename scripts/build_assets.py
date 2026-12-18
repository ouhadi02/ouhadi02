"""Builds the SVG assets of the GitHub profile README in the visual language of Rihla,
the portfolio (https://rihla-portfolio.vercel.app): ink blue, warm white, vermilion road,
Space Grotesk, contour lines. Texts come from the portfolio's content, nothing more.

Run:  python scripts/build_assets.py "<path to rihla-v3>"
Needs Pillow and fontTools. Each SVG embeds only the glyphs it uses and small WebP images,
so it renders the same everywhere GitHub shows it.
"""
import base64
import io
import math
import random
import sys
from pathlib import Path

from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from PIL import Image

SITE = Path(sys.argv[1] if len(sys.argv) > 1 else '../rihla-v3')
OUT = Path(__file__).resolve().parent.parent / 'img'
FONT = Path(__file__).resolve().parent / 'fonts' / 'SpaceGrotesk.ttf'  # SIL Open Font License

INK, FG, MUTE, DIM, RED = '#081629', '#f5f3e9', '#b7c8dc', '#7f93ad', '#ff634b'
MONO = "ui-monospace, 'Cascadia Mono', 'SFMono-Regular', Menlo, Consolas, monospace"
SANS = "SG, 'Space Grotesk', 'Segoe UI', Arial, sans-serif"
URL = 'https://rihla-portfolio.vercel.app'

_font = TTFont(FONT)
_cmap = _font.getBestCmap()
_hmtx = _font['hmtx']
_upm = _font['head'].unitsPerEm


def width(text, size, weight=400):
    """Approximate rendered width of a Space Grotesk string."""
    w = sum(_hmtx[_cmap.get(ord(c), _cmap[ord('n')])][0] for c in text) / _upm * size
    return w * (1 + max(0, weight - 400) / 2400)


def mono_width(text, size, spacing=0):
    return len(text) * (size * 0.6 + spacing)


def wrap(text, size, max_w, weight=400):
    lines, line = [], ''
    for word in text.split():
        trial = f'{line} {word}'.strip()
        if line and width(trial, size, weight) > max_w:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return lines


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def font_face(chars):
    """A WOFF subset of Space Grotesk holding only the characters a file uses."""
    font = TTFont(FONT)
    opts = Options()
    opts.flavor = 'woff'
    opts.layout_features = ['kern', 'liga']
    opts.name_IDs = []
    opts.notdef_outline = True
    sub = Subsetter(opts)
    sub.populate(text=''.join(sorted(set(chars + ' '))))
    sub.subset(font)
    buf = io.BytesIO()
    font.flavor = 'woff'
    font.save(buf)
    data = base64.b64encode(buf.getvalue()).decode()
    return f"@font-face{{font-family:SG;src:url(data:font/woff;base64,{data}) format('woff');font-weight:300 700}}"


def webp(path, w, h=None, quality=72, crop=True):
    img = Image.open(path).convert('RGBA' if path.suffix == '.webp' and 'cut' in path.name else 'RGB')
    if h and crop:
        r = max(w / img.width, h / img.height)
        img = img.resize((math.ceil(img.width * r), math.ceil(img.height * r)), Image.LANCZOS)
        x, y = (img.width - w) // 2, (img.height - h) // 2
        img = img.crop((x, y, x + w, y + h))
    else:
        img = img.resize((w, round(img.height * w / img.width)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, 'WEBP', quality=quality, method=6)
    return 'data:image/webp;base64,' + base64.b64encode(buf.getvalue()).decode()


class Svg:
    def __init__(self, w, h, title):
        self.w, self.h, self.title = w, h, title
        self.parts, self.css, self.defs, self.chars = [], [], [], ''

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, size, fill=FG, weight=400, family='sans', anchor='start', spacing=0, cls='', opacity=1):
        if family == 'sans':
            self.chars += s
        fam = SANS if family == 'sans' else MONO
        extra = f' letter-spacing="{spacing}"' if spacing else ''
        extra += f' class="{cls}"' if cls else ''
        extra += f' opacity="{opacity}"' if opacity != 1 else ''
        self.add(
            f'<text x="{x:.1f}" y="{y:.1f}" font-family="{esc(fam)}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}"{extra}>{esc(s)}</text>'
        )

    def save(self, name):
        css = font_face(self.chars) if self.chars else ''
        css += ''.join(self.css)
        css += '@media (prefers-reduced-motion:reduce){*{animation:none!important}}'
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img">'
            f'<title>{esc(self.title)}</title><style>{css}</style><defs>{"".join(self.defs)}</defs>'
            + ''.join(self.parts)
            + '</svg>'
        )
        (OUT / name).write_text(svg, encoding='utf-8')
        print(f'{name:22} {len(svg) / 1024:6.1f} KB')


def frame(svg, r=22):
    """Rounded ink card with a thin warm border, clipping everything inside."""
    svg.defs.append(f'<clipPath id="card"><rect width="{svg.w}" height="{svg.h}" rx="{r}"/></clipPath>')
    svg.add(f'<g clip-path="url(#card)"><rect width="{svg.w}" height="{svg.h}" fill="{INK}"/>')


def end_frame(svg, r=22):
    svg.add(
        f'</g><rect x=".75" y=".75" width="{svg.w - 1.5}" height="{svg.h - 1.5}" rx="{r}" fill="none" '
        f'stroke="{FG}" stroke-opacity=".14" stroke-width="1.5"/>'
    )


def contours(svg, x0, y0, w, n, gap, amp, seed=1, opacity=0.13, drift=True):
    rnd = random.Random(seed)
    ph = [rnd.uniform(0, 6) for _ in range(4)]
    out = []
    for i in range(n):
        d = ''
        for x in range(-60, int(w) + 80, 16):
            y = (
                y0 + i * gap
                + math.sin(x / 170 + i * 0.33 + ph[0]) * (amp + i * 0.9)
                + math.cos(x / 83 - i * 0.21 + ph[1]) * amp * 0.28
            )
            d += f'{"L" if d else "M"}{x0 + x:.0f} {y:.1f}'
        out.append(f'<path d="{d}" fill="none" stroke="{MUTE}" stroke-opacity="{opacity + (i % 3) * 0.03:.2f}" stroke-width="1"/>')
    cls = ' class="drift"' if drift else ''
    svg.add(f'<g{cls}>{"".join(out)}</g>')
    if drift:
        svg.css.append('.drift{animation:drift 14s ease-in-out infinite alternate}@keyframes drift{to{transform:translateX(-36px)}}')


def particles(svg, n=44, seed=5, box=(20, 20, 1180, 500), rise=60):
    """Dust of light drifting upward, like the particles on Rihla's road."""
    rnd = random.Random(seed)
    out = []
    for _ in range(n):
        x, y = rnd.uniform(box[0], box[2]), rnd.uniform(box[1], box[3])
        r = rnd.choice([0.8, 1.1, 1.4, 1.9])
        col = RED if rnd.random() < 0.22 else FG
        out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" fill="{col}" class="pt" '
                   f'style="animation-duration:{rnd.uniform(7, 15):.1f}s;animation-delay:-{rnd.uniform(0, 15):.1f}s"/>')
    svg.add('<g>' + ''.join(out) + '</g>')
    svg.css.append('.pt{opacity:.3;animation:float 10s linear infinite}'
                   f'@keyframes float{{0%{{opacity:0;transform:translateY(0)}}20%{{opacity:.75}}80%{{opacity:.45}}100%{{opacity:0;transform:translateY(-{rise}px)}}}}')


def orbit(svg, cx, cy, rx, ry, rot, dur, col, pid, part):
    """A tilted orbit drawn in two halves, so a picture placed between them sits inside it.
    The satellite has a front copy that only shows on the near half."""
    g = f'<g transform="rotate({rot} {cx} {cy})">'
    if part == 'back':
        svg.defs.append(f'<path id="{pid}" d="M{cx - rx} {cy} A{rx} {ry} 0 0 0 {cx + rx} {cy} A{rx} {ry} 0 0 0 {cx - rx} {cy}"/>')
        svg.add(g + f'<path d="M{cx + rx} {cy} A{rx} {ry} 0 0 0 {cx - rx} {cy}" fill="none" stroke="{col}" stroke-opacity=".3" stroke-width="1.2" stroke-dasharray="2 6"/>'
                f'<g><animateMotion dur="{dur}s" repeatCount="indefinite"><mpath xlink:href="#{pid}"/></animateMotion>'
                f'<circle r="9" fill="{col}" opacity=".18"/><circle r="3.4" fill="{col}" opacity=".8"/></g></g>')
    else:
        svg.add(g + f'<path d="M{cx - rx} {cy} A{rx} {ry} 0 0 0 {cx + rx} {cy}" fill="none" stroke="{col}" stroke-opacity=".6" stroke-width="1.5"/>'
                f'<g><animateMotion dur="{dur}s" repeatCount="indefinite"><mpath xlink:href="#{pid}"/></animateMotion>'
                f'<animate attributeName="opacity" values="1;0" keyTimes="0;.5" calcMode="discrete" dur="{dur}s" repeatCount="indefinite"/>'
                f'<circle r="11" fill="{col}" opacity=".25"/><circle r="4.2" fill="{col}"/></g></g>')


def chip(svg, x, y, label, size=13, color=MUTE, fill=None, stroke_opacity=0.22):
    w = mono_width(label, size) + 22
    bg = f' fill="{fill}"' if fill else ' fill="none"'
    svg.add(f'<rect x="{x}" y="{y}" width="{w:.0f}" height="{size + 15}" rx="{(size + 15) / 2}"{bg} stroke="{color}" stroke-opacity="{stroke_opacity}"/>')
    svg.text(x + 11, y + size + 3.5, label, size, color, family='mono')
    return w


def chips(svg, x, y, items, max_x, size=13):
    cx = x
    for it in items:
        w = mono_width(it, size) + 22
        if cx + w > max_x:
            break
        chip(svg, cx, y, it, size)
        cx += w + 8


# ---------------------------------------------------------------- hero


def hero():
    s = Svg(1200, 520, 'Chaimae Ouhadi, AI and data engineering student at ENSA Al Hoceima. I prepare data, train models and test them until I know when to trust them.')
    frame(s, 26)
    s.defs.append(
        f'<radialGradient id="glow" cx=".74" cy=".38" r=".62"><stop offset="0" stop-color="#18365c"/><stop offset="1" stop-color="{INK}"/></radialGradient>'
        '<linearGradient id="fade" x1="0" y1="0" x2="0" y2="1"><stop offset=".66" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
        '<mask id="pm"><rect x="700" y="0" width="500" height="520" fill="url(#fade)"/></mask>'
        '<filter id="blur" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="5"/></filter>'
    )
    s.add('<rect width="1200" height="520" fill="url(#glow)"/>')
    contours(s, 0, 250, 1200, 22, 12, 26, seed=3)
    road = 'M-20 470 C 170 452, 290 395, 430 404 S 690 470, 840 392 S 1080 300, 1240 318'
    s.add(f'<path d="{road}" fill="none" stroke="{RED}" stroke-width="10" stroke-opacity=".5" filter="url(#blur)" class="road"/>')
    s.add(f'<path d="{road}" fill="none" stroke="{RED}" stroke-width="3" stroke-linecap="round" class="road"/>')
    s.css.append('.road{stroke-dasharray:1500;stroke-dashoffset:1500;animation:draw 2.6s .3s cubic-bezier(.22,1,.36,1) forwards}@keyframes draw{to{stroke-dashoffset:0}}')
    particles(s)
    orbits = [(958, 262, 286, 62, -13, 12, RED), (948, 226, 236, 44, 17, 16, FG)]
    for k, o in enumerate(orbits):
        orbit(s, *o, pid=f'o{k}', part='back')
    s.add(f'<image x="718" y="34" width="486" height="486" href="{webp(SITE / "public/hf/me-cut.webp", 640, crop=False)}" mask="url(#pm)"/>')
    for k, o in enumerate(orbits):
        orbit(s, *o, pid=f'o{k}', part='front')
    s.css.append('.up{opacity:0;animation:up 1s cubic-bezier(.22,1,.36,1) forwards}.d1{animation-delay:.15s}.d2{animation-delay:.3s}.d3{animation-delay:.45s}.d4{animation-delay:.6s}'
                 '@keyframes up{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}')
    s.add('<g class="up">')
    s.text(64, 92, 'MILE 0 · THE JOURNEY BEGINS', 15, RED, family='mono', spacing=3)
    s.add('</g><g class="up d1">')
    s.text(56, 196, 'Chaimae', 112, FG, weight=400, spacing=-4)
    s.add('</g><g class="up d2">')
    s.text(146, 300, 'Ouhadi', 112, FG, weight=400, spacing=-4)
    s.add('</g><g class="up d3">')
    s.text(64, 352, 'AI and data engineering student · ENSA Al Hoceima', 25, MUTE)
    s.add('</g><g class="up d4">')
    phrases = ['I prepare data.', 'I train models.', 'I test them until I know when to trust them.']
    w = max(width(p, 18, 500) for p in phrases) + 64
    s.add(f'<rect x="64" y="378" width="{w:.0f}" height="46" rx="23" fill="{INK}" fill-opacity=".7" stroke="{FG}" stroke-opacity=".22"/>')
    s.add(f'<circle cx="88" cy="401" r="5" fill="{RED}"/><circle cx="88" cy="401" r="5" fill="none" stroke="{RED}" class="pulse"/>')
    s.css.append('.pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2s ease-out infinite}@keyframes pulse{from{transform:scale(1);opacity:.9}to{transform:scale(3.4);opacity:0}}')
    for i, ph in enumerate(phrases):
        s.add(f'<g class="ph ph{i + 1}">')
        s.text(106, 407, ph, 18, FG, weight=500)
        s.add('</g>')
    s.css.append('.ph{opacity:0;animation:cyc 9s infinite}.ph2{animation-delay:3s}.ph3{animation-delay:6s}'
                 '@keyframes cyc{0%{opacity:0;transform:translateY(10px)}5%,30%{opacity:1;transform:none}35%,100%{opacity:0;transform:translateY(-10px)}}'
                 '@media (prefers-reduced-motion:reduce){.ph1{opacity:1}}')
    s.add('</g>')
    end_frame(s, 26)
    s.save('hero.svg')


# ---------------------------------------------------------------- buttons


def button(name, label, primary=False, dot=False, arrow='→'):
    h, size = 56, 19
    lw = width(label, size, 500)
    w = int(lw + (96 if primary else 66) + (22 if dot else 0))
    s = Svg(w, h, label)
    if primary:
        s.add(f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="27" fill="{FG}" stroke="{INK}" stroke-opacity=".18" stroke-width="1.5"/>')
        s.text(28, 35, label, size, INK, weight=500)
        s.add(f'<circle cx="{w - 30}" cy="28" r="20" fill="{INK}"/>')
        s.text(w - 30, 35, arrow, 18, FG, weight=500, anchor='middle')
    else:
        s.add(f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="27" fill="{INK}" stroke="{FG}" stroke-opacity=".3" stroke-width="1.5"/>')
        x = 28
        if dot:
            s.add(f'<circle cx="34" cy="28" r="5" fill="{RED}"/><circle cx="34" cy="28" r="5" fill="none" stroke="{RED}" class="pulse"/>')
            s.css.append('.pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2s ease-out infinite}@keyframes pulse{from{transform:scale(1);opacity:.9}to{transform:scale(3);opacity:0}}')
            x = 50
        s.text(x, 35, label, size, FG, weight=500)
        s.text(w - 24, 35, arrow, 17, MUTE, anchor='end')
    s.save(name)


# ---------------------------------------------------------------- section headers


def header(name, num, kicker, title):
    """Chapter header on its own ink band, so it reads on GitHub's light and dark themes."""
    s = Svg(1200, 128, f'{kicker}: {title}')
    frame(s, 20)
    contours(s, 0, 70, 1200, 6, 11, 10, seed=int(num), opacity=0.07, drift=False)
    s.text(40, 46, f'{num} · {kicker.upper()}', 14, RED, family='mono', spacing=3)
    s.text(37, 98, title, 44, FG, spacing=-1.3)
    tw = width(title, 44) - 1.3 * len(title)
    s.add(f'<line x1="{tw + 72:.0f}" y1="84" x2="1150" y2="84" stroke="{FG}" stroke-opacity=".16" stroke-width="1.5"/>')
    s.add(f'<circle cx="1156" cy="84" r="5" fill="{RED}"/>')
    x1, run = tw + 72, 1150 - (tw + 72)
    s.add(f'<g class="spark"><circle cx="{x1:.0f}" cy="84" r="9" fill="{RED}" opacity=".25"/><circle cx="{x1:.0f}" cy="84" r="3" fill="{RED}"/></g>')
    s.css.append(f'.spark{{opacity:0;animation:spark 6s cubic-bezier(.6,0,.3,1) infinite}}'
                 f'@keyframes spark{{0%{{opacity:0;transform:translateX(0)}}8%{{opacity:1}}62%{{opacity:1;transform:translateX({run:.0f}px)}}68%,100%{{opacity:0;transform:translateX({run:.0f}px)}}}}')
    end_frame(s, 20)
    s.save(name)


# ---------------------------------------------------------------- journey road


JOURNEY = [
    ('2021', 'Baccalaureate', 'Mathematical Sciences A, with honours'),
    ('2022 – 2024', 'MPSI prep classes', 'Maths, physics, computing'),
    ('2024 – 2027', 'ENSA Al Hoceima', 'Digital transformation and AI'),
    ('2026', 'NASA Space Apps', 'Data lead · Top 5 in Tangier'),
    ('NEXT STOP', 'AI engineer', 'The road goes on'),
]


def journey():
    s = Svg(1200, 430, 'Journey: baccalaureate 2021, MPSI 2022 to 2024, ENSA Al Hoceima 2024 to 2027, NASA Space Apps 2026, next stop: AI engineer.')
    frame(s)
    contours(s, 0, 40, 1200, 30, 12.5, 18, seed=7, opacity=0.08)
    s.defs.append('<filter id="blur" x="-10%" y="-50%" width="120%" height="200%"><feGaussianBlur stdDeviation="4"/></filter>')
    n = len(JOURNEY)
    xs = [92 + i * (1016 / (n - 1)) for i in range(n)]
    ys = [215 + (26 if i % 2 else -26) for i in range(n)]
    d = f'M-10 {ys[0] + 30}'
    pts = list(zip(xs, ys))
    d += f' Q {xs[0] - 50} {ys[0]} {xs[0]} {ys[0]}'
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        mx = (x0 + x1) / 2
        d += f' C {mx} {y0}, {mx} {y1}, {x1} {y1}'
    d += f' Q {xs[-1] + 60} {ys[-1]} 1210 {ys[-1] - 20}'
    s.add(f'<path d="{d}" fill="none" stroke="{RED}" stroke-width="9" stroke-opacity=".45" filter="url(#blur)"/>')
    s.add(f'<path id="road" d="{d}" fill="none" stroke="{RED}" stroke-width="3" stroke-linecap="round"/>')
    s.add(f'<circle r="6" fill="{FG}"><animateMotion dur="9s" repeatCount="indefinite" rotate="auto"><mpath xlink:href="#road"/></animateMotion></circle>')
    for i, ((x, y), (year, title, sub)) in enumerate(zip(pts, JOURNEY)):
        last = i == n - 1
        s.add(f'<circle cx="{x:.0f}" cy="{y}" r="{9 if last else 7}" fill="{RED if last else INK}" stroke="{FG}" stroke-width="2.5"/>')
        if last:
            s.add(f'<circle cx="{x:.0f}" cy="{y}" r="9" fill="none" stroke="{RED}" stroke-width="2" class="pulse"/>')
            s.css.append('.pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2.2s ease-out infinite}@keyframes pulse{from{transform:scale(1);opacity:.9}to{transform:scale(3.2);opacity:0}}')
        above = i % 2 == 0
        by = y - 112 if above else y + 52
        s.text(x, by, year, 13, RED, family='mono', anchor='middle', spacing=1.5)
        s.text(x, by + 30, title, 21, FG, weight=500, anchor='middle')
        for k, line in enumerate(wrap(sub, 15, 170)):
            s.text(x, by + 54 + k * 20, line, 15, MUTE, anchor='middle')
    end_frame(s)
    s.save('journey.svg')


# ---------------------------------------------------------------- cards


def card(name, img, label, title, lines, chips_list, note=None, status=None, title_size=30, h=None, alt=''):
    """Project or experience card: image on top, then title, role, question and stack."""
    W, IH = 600, 216
    body = []  # (kind, text) rendered below the title
    y = IH + 56
    s = Svg(W, 10, alt or title)
    s.defs.append(
        f'<linearGradient id="shade" x1="0" y1="0" x2="0" y2="1"><stop offset=".35" stop-color="{INK}" stop-opacity="0"/><stop offset="1" stop-color="{INK}"/></linearGradient>'
    )
    parts_y = y + 12
    layout = []
    for kind, text in lines:
        if kind == 'role':
            for ln in wrap(text, 16, W - 72, 500):
                parts_y += 24
                layout.append(('role', ln, parts_y))
            parts_y += 6
        elif kind == 'q':
            parts_y += 10
            qs = wrap(text, 19, W - 90)
            top = parts_y
            for ln in qs:
                parts_y += 28
                layout.append(('q', ln, parts_y))
            layout.append(('bar', top + 6, parts_y + 8))
            parts_y += 10
        elif kind == 'p':
            for ln in wrap(text, 16, W - 72):
                parts_y += 24
                layout.append(('p', ln, parts_y))
            parts_y += 6
    need = parts_y + (40 if note else 0) + 74
    s.h = max(h or 0, int(need))
    frame(s)
    seed = sum(map(ord, title)) % 7
    s.defs.append(f'<clipPath id="ic"><rect width="{W}" height="{IH + 40}"/></clipPath>'
                  '<linearGradient id="shg" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
                  '<stop offset=".5" stop-color="#fff" stop-opacity=".14"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    s.add(f'<g clip-path="url(#ic)"><g class="kb"><image x="0" y="0" width="{W}" height="{IH + 40}" preserveAspectRatio="xMidYMid slice" href="{webp(SITE / "public/hf" / f"{img}.webp", 720, 336)}"/></g>'
          f'<g transform="skewX(-18)"><rect class="sh" x="-200" y="0" width="160" height="{IH + 40}" fill="url(#shg)"/></g></g>')
    s.css.append(f'.kb{{transform-box:fill-box;transform-origin:50% 45%;animation:kb 18s ease-in-out -{seed * 2}s infinite alternate}}'
                 '@keyframes kb{to{transform:scale(1.09)}}'
                 f'.sh{{animation:sh 10s ease-in-out {seed * 1.3:.1f}s infinite}}@keyframes sh{{0%{{transform:translateX(0)}}28%,100%{{transform:translateX(980px)}}}}')
    s.add(f'<rect x="0" y="0" width="{W}" height="{IH + 41}" fill="url(#shade)"/>')
    lw = mono_width(label.upper(), 12, 1.2) + 24
    s.add(f'<rect x="28" y="26" width="{lw:.0f}" height="28" rx="14" fill="{INK}" fill-opacity=".82" stroke="{FG}" stroke-opacity=".22"/>')
    s.text(40, 45, label.upper(), 12, FG, family='mono', spacing=1.2)
    if status:
        sw = mono_width(status.upper(), 12, 1.2) + 40
        s.add(f'<rect x="{W - 28 - sw:.0f}" y="26" width="{sw:.0f}" height="28" rx="14" fill="{INK}" fill-opacity=".82" stroke="{RED}" stroke-opacity=".6"/>')
        s.add(f'<circle cx="{W - 28 - sw + 16:.0f}" cy="40" r="4" fill="{RED}"/><circle cx="{W - 28 - sw + 16:.0f}" cy="40" r="4" fill="none" stroke="{RED}" class="pulse"/>')
        s.css.append('.pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2s ease-out infinite}@keyframes pulse{from{transform:scale(1);opacity:.9}to{transform:scale(3);opacity:0}}')
        s.text(W - 28 - sw + 28, 45, status.upper(), 12, RED, family='mono', spacing=1.2)
    s.text(34, y, title, title_size, FG, weight=500, spacing=-0.6)
    for item in layout:
        if item[0] == 'role':
            s.text(36, item[2], item[1], 16, RED, weight=500)
        elif item[0] == 'q':
            s.text(54, item[2], item[1], 19, FG)
        elif item[0] == 'p':
            s.text(36, item[2], item[1], 16, MUTE)
        elif item[0] == 'bar':
            s.add(f'<rect x="36" y="{item[1]}" width="2.5" height="{item[2] - item[1]}" fill="{RED}"/>')
    if note:
        s.text(36, s.h - 82, note, 14, DIM)
    chips(s, 34, s.h - 58, chips_list, W - 30)
    end_frame(s)
    s.save(name)
    return s.h


def featured():
    s = Svg(1200, 520, 'The Third Eye, NASA Space Apps Challenge 2026: data lead in a team of five, built in 48 hours, Top 5 in Tangier.')
    frame(s, 26)
    s.add(f'<image x="430" y="0" width="770" height="520" preserveAspectRatio="xMidYMid slice" href="{webp(SITE / "public/hf/eye.webp", 1000, 676, 74)}"/>')
    s.defs.append(f'<linearGradient id="side" x1="0" y1="0" x2="1" y2="0"><stop offset=".36" stop-color="{INK}"/><stop offset=".62" stop-color="{INK}" stop-opacity=".25"/><stop offset="1" stop-color="{INK}" stop-opacity="0"/></linearGradient>')
    s.add('<rect width="1200" height="520" fill="url(#side)"/>')
    seen = {RED: [(717, 295), (763, 291), (985, 324), (1053, 277), (803, 311)],
            FG: [(717, 295), (656, 303), (985, 324), (1000, 285), (1145, 278), (1096, 460)]}
    s.css.append('.det{transform-box:fill-box;transform-origin:center;animation:det 3.6s ease-out infinite}'
                 '@keyframes det{0%{transform:scale(.4);opacity:0}15%{opacity:1}100%{transform:scale(2.6);opacity:0}}')
    for k, (col, pts) in enumerate(seen.items()):
        for i, (x, y) in enumerate(pts):
            s.add(f'<circle cx="{x}" cy="{y}" r="6" fill="none" stroke="{col}" stroke-width="1.6" class="det" style="animation-delay:{k * 1.8 + i * 0.55:.2f}s"/>')
    for k, (name, d, col, dur) in enumerate([('MODIS', 'M527 266 Q596 52 992 331', RED, 9),
                                             ('VIIRS', 'M661 336 Q1058 71 1081 261', FG, 11)]):
        s.defs.append(f'<path id="sat{k}" d="{d}"/>')
        s.add(f'<path d="{d}" fill="none" stroke="{col}" stroke-opacity=".4" stroke-width="1.2" stroke-dasharray="3 5"/>')
        s.add(f'<g><animateMotion dur="{dur}s" repeatCount="indefinite"><mpath xlink:href="#sat{k}"/></animateMotion>'
              f'<animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.1;.9;1" dur="{dur}s" repeatCount="indefinite"/>'
              f'<circle r="12" fill="{col}" opacity=".22"/><circle r="4" fill="{col}"/>')
        s.text(12, -12, name, 12, col, family='mono', spacing=1.6)
        s.add('</g>')
    s.text(56, 76, 'HACKATHON · NASA SPACE APPS CHALLENGE 2026', 14, RED, family='mono', spacing=2.4)
    s.text(52, 152, 'The Third Eye', 70, FG, weight=500, spacing=-2.5)
    s.text(56, 196, 'Data lead · team Parallax0 · five people', 19, MUTE, weight=500)
    q = 'When two satellites do not detect the same fires, which one do you trust?'
    ys = 246
    lines = wrap(q, 24, 520)
    for k, ln in enumerate(lines):
        s.text(78, ys + k * 34, ln, 24, FG)
    s.add(f'<rect x="56" y="{ys - 24}" width="3" height="{len(lines) * 34 + 4}" fill="{RED}"/>')
    sy = ys + len(lines) * 34 + 46
    stats = [('48 h', 'build time'), ('Top 5', 'in Tangier'), ('MODIS · VIIRS', 'aligned on shared dates')]
    x = 56
    for big, small in stats:
        s.text(x, sy + 30, big, 36, FG, weight=500, spacing=-1)
        s.text(x, sy + 58, small, 14, MUTE, family='mono')
        x += max(width(big, 36, 500), mono_width(small, 14)) + 48
    chips(s, 56, 458, ['Python', 'NASA FIRMS', 'MODIS', 'VIIRS', 'interactive map'], 640)
    s.add(f'<circle cx="1110" cy="64" r="5" fill="{RED}"/><circle cx="1110" cy="64" r="5" fill="none" stroke="{RED}" class="pulse"/>')
    s.css.append('.pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2s ease-out infinite}@keyframes pulse{from{transform:scale(1);opacity:.9}to{transform:scale(3.4);opacity:0}}')
    s.text(1096, 70, 'LIVE DEMO', 13, FG, family='mono', anchor='end', spacing=2)
    end_frame(s, 26)
    s.save('project-eye.svg')


PROJECTS = [
    # file, image, category, title, role, question, stack, status, link
    ('omni', 'omni', 'AI · agentic', 'OmniAudit AI', 'Document extraction, tables and API',
     'How do you check an invoice against its supporting documents?',
     ['Python', 'OCR', 'FastAPI', 'Celery', 'pgvector'], 'In progress', 'https://github.com/ouhadi02/omniaudit-ai'),
    ('bot', 'bot', 'AI · LLM', 'Medical chatbot', 'Data collection, preparation and fine-tuning',
     'Is a convincing answer enough to make an assistant reliable?',
     ['PyTorch', 'Qwen2.5', 'QLoRA', 'FAISS', 'Gradio'], None, 'https://github.com/yassirHam/MedicalChatbot_DeepLearning'),
    ('logs', 'logs', 'AI · ML', 'Anomaly detection', 'Coordinating a team of three',
     'Among thousands of events, how do you spot the ones worth a closer look?',
     ['Docker', 'ELK', 'scikit-learn'], None, 'https://github.com/Moaad-Daoudi/ai-log-anomaly-detector'),
    ('ops', 'ops', 'MLOps · AIOps', 'SmartOps AI', 'Ongoing project',
     'What does a model need around it to hold up in production?',
     ['CI/CD', 'Kubernetes', 'Prometheus', 'Grafana'], 'In progress', 'https://github.com/Fatima-Achbout/chronosml'),
    ('lstm', 'lstm', 'AI · sequence models', 'Deep LSTM and T5', 'Team study',
     'How does a model keep the context of a sentence?',
     ['TensorFlow', 'Keras', 'PyTorch', 'T5'], None, 'https://github.com/ouhadi02/Deep-LSTM-T5'),
    ('cv', 'cv', 'Data engineering', 'CV Matching', 'Team project · data pipeline and skill extraction',
     'How do you match a CV with job posts written in different words?',
     ['Python', 'Pandas', 'ETL', 'NLP', 'Streamlit'], None, 'https://github.com/chaima-menouar/job-intelligent'),
    ('ga4', 'ga4', 'Data · analytics', 'Marketing Analytics', 'Tracking plan, dashboard and analysis · team of three',
     'At which step do visitors abandon their purchase?',
     ['GA4', 'SQL', 'BigQuery', 'Looker Studio'], None, 'https://github.com/chaima-menouar/ga4-ecommerce-marketing-analytics'),
    ('pfe', 'pfe', 'Application', 'Final-project management', 'Team project',
     'How do you assign supervisors and schedule defences without a spreadsheet?',
     ['Java EE', 'JSP', 'Hibernate', 'MySQL'], None, 'https://github.com/yassirHam/gestion-PFE'),
    ('zoo', 'zoo', 'Application', 'Zoofari', 'Web development',
     'How do you go from a ticket desk to a ticket bought in a few steps?',
     ['PHP', 'Laravel', 'Stripe'], None, 'https://github.com/ouhadi02/Gestion-des-tickets-d-un-zoo'),
    ('gusi', 'gusi', 'IS governance', 'IS governance and architecture', 'Team project of three',
     'What should an organisation’s information system look like in a few years?',
     ['ArchiMate', 'BPMN'], None, 'https://github.com/ouhadi02/Projet-Gouvernance-Urbanisation_des_SI'),
    ('water', 'water', 'Cloud · IoT', 'Water-level monitoring', 'Team project',
     'How do you get warned before a water level becomes critical?',
     ['Python', 'Azure Event Hub', 'Logic Apps', 'Flask'], None, 'https://github.com/ouhadi02/Water-Level-Monitoring-System'),
    ('all', 'hero', 'GitHub', 'All repositories', 'github.com/ouhadi02',
     'Course projects, experiments and work in progress: the rest of the road.',
     [], None, 'https://github.com/ouhadi02?tab=repositories'),
]


def project_lines(p):
    return [('role', p[4]), ('q', p[5])]


# ---------------------------------------------------------------- skills


SKILLS = [
    ('AI and LLMs', [('Python', 'Medical chatbot · The Third Eye · OmniAudit AI'),
                     ('PyTorch · Hugging Face', 'Medical chatbot · Deep LSTM and T5'),
                     ('QLoRA fine-tuning', 'Medical chatbot'),
                     ('RAG · FAISS · pgvector', 'Medical chatbot · OmniAudit AI'),
                     ('TensorFlow · Keras', 'Deep LSTM and T5'),
                     ('scikit-learn', 'Anomaly detection')]),
    ('Data', [('Source quality', 'The Third Eye'),
              ('Pandas · ETL', 'CV Matching'),
              ('SQL · BigQuery', 'Marketing Analytics'),
              ('OCR · PDF extraction', 'OmniAudit AI'),
              ('Streamlit · Looker Studio', 'CV Matching · Marketing Analytics')]),
    ('MLOps, cloud and APIs', [('Docker · ELK', 'Anomaly detection'),
                               ('FastAPI · Celery', 'OmniAudit AI'),
                               ('Azure · Flask', 'Water-level monitoring'),
                               ('Kubernetes · Prometheus', 'SmartOps AI')]),
    ('Software and IS', [('PHP · Laravel', 'Zoofari'),
                         ('Java EE · Hibernate', 'Final-project management'),
                         ('BPMN · ArchiMate', 'IS governance'),
                         ('Process analysis', 'Final-project management · IS governance')]),
]


def skills():
    colw, gap, x0 = 264, 24, 40
    rows = []
    for _, items in SKILLS:
        h = 0
        for _, proof in items:
            h += 30 + len(wrap('→ ' + proof, 14, colw - 10)) * 19 + 12
        rows.append(h)
    H = int(max(rows) + 170)
    s = Svg(1200, H, 'Skills, each linked to the work that proves it.')
    frame(s)
    contours(s, 0, H - 150, 1200, 12, 12, 14, seed=11, opacity=0.06, drift=False)
    for c, (domain, items) in enumerate(SKILLS):
        x = x0 + c * (colw + gap)
        s.text(x, 64, domain.upper(), 14, RED, family='mono', spacing=2)
        s.add(f'<line x1="{x}" y1="82" x2="{x + colw}" y2="82" stroke="{FG}" stroke-opacity=".16"/>')
        y = 116
        for name, proof in items:
            s.text(x, y, name, 19, FG, weight=500)
            for k, ln in enumerate(wrap('→ ' + proof, 14, colw - 10)):
                s.text(x, y + 24 + k * 19, ln, 14, DIM)
            y += 30 + len(wrap('→ ' + proof, 14, colw - 10)) * 19 + 12
    s.text(x0, H - 36, 'LANGUAGES  ·  ARABIC  ·  FRENCH  ·  ENGLISH', 13, MUTE, family='mono', spacing=2)
    s.text(1160, H - 36, 'Every skill is wired to the work that proves it.', 15, DIM, anchor='end')
    end_frame(s)
    s.save('skills.svg')


# ---------------------------------------------------------------- skills sphere


TOOLS = {
    RED: ['Python', 'PyTorch', 'Hugging Face', 'QLoRA', 'RAG', 'FAISS', 'pgvector', 'TensorFlow', 'Keras', 'scikit-learn', 'NLP', 'Gradio'],
    FG: ['Pandas', 'ETL', 'SQL', 'BigQuery', 'OCR', 'Streamlit', 'Looker Studio', 'GA4'],
    MUTE: ['Docker', 'ELK', 'FastAPI', 'Celery', 'Azure', 'Flask', 'Kubernetes', 'Prometheus', 'Grafana', 'CI/CD'],
    '#ffb39f': ['Laravel', 'Java EE', 'Hibernate', 'BPMN', 'ArchiMate', 'MySQL'],
}
DOMAINS = [(RED, 'AI · LLM'), (FG, 'Data'), (MUTE, 'MLOps · cloud · APIs'), ('#ffb39f', 'Software · IS')]


def sphere():
    """Every tool from the project stacks, turning on a 3D sphere (pure CSS, no script)."""
    W, H, cx, cy, R, k, dur = 1200, 470, 600, 236, 176, 0.26, 40
    tools = [(t, c) for c, ts in TOOLS.items() for t in ts]
    random.Random(4).shuffle(tools)
    s = Svg(W, H, 'A rotating sphere of the tools used across my projects: ' + ', '.join(t for t, _ in tools) + '.')
    frame(s)
    s.defs.append(f'<radialGradient id="core" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="{RED}" stop-opacity=".22"/>'
                  f'<stop offset=".6" stop-color="{RED}" stop-opacity=".05"/><stop offset="1" stop-color="{RED}" stop-opacity="0"/></radialGradient>'
                  f'<radialGradient id="sg" cx=".5" cy=".55" r=".7"><stop offset="0" stop-color="#132c4c"/><stop offset="1" stop-color="{INK}"/></radialGradient>')
    s.add(f'<rect width="{W}" height="{H}" fill="url(#sg)"/>')
    contours(s, 0, H - 120, W, 9, 12, 12, seed=21, opacity=0.06, drift=False)
    particles(s, n=30, seed=13, box=(20, 30, 1180, 450), rise=40)
    ct = math.sqrt(1 - k * k)
    s.add(f'<circle cx="{cx}" cy="{cy}" r="{R * 1.25:.0f}" fill="url(#core)"/>')
    s.add(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="{FG}" stroke-opacity=".14" stroke-width="1.2"/>')
    bands = [-56, -33, -11, 11, 33, 56]
    for lat in [-56, -33, 0, 33, 56]:
        c, sn = math.cos(math.radians(lat)), math.sin(math.radians(lat))
        s.add(f'<ellipse cx="{cx}" cy="{cy - R * sn * ct:.1f}" rx="{R * c:.1f}" ry="{k * R * c:.1f}" fill="none" '
              f'stroke="{RED if lat == 0 else MUTE}" stroke-opacity="{.35 if lat == 0 else .1}" stroke-width="1"/>')
    for m in range(6):
        vals = ';'.join(f'{R * abs(math.sin(math.radians(a * 15 + m * 30))):.1f}' for a in range(25))
        s.add(f'<ellipse cx="{cx}" cy="{cy}" rx="{R}" ry="{R * ct:.1f}" fill="none" stroke="{MUTE}" stroke-opacity=".1" stroke-width="1">'
              f'<animate attributeName="rx" values="{vals}" dur="{dur}s" repeatCount="indefinite"/></ellipse>')
    steps = 24
    per_band = len(tools) // len(bands) + (1 if len(tools) % len(bands) else 0)
    for b, lat in enumerate(bands):
        c, sn = math.cos(math.radians(lat)), math.sin(math.radians(lat))
        frames = []
        for i in range(steps + 1):
            a = 2 * math.pi * i / steps
            z = (math.cos(a) + 1) / 2
            frames.append(f'{i * 100 / steps:.2f}%{{transform:translate({R * c * math.sin(a):.1f}px,{k * R * c * math.cos(a):.1f}px);'
                          f'font-size:{11 + 10 * z:.1f}px;opacity:{0.16 + 0.84 * z ** 1.6:.2f}}}')
        s.css.append(f'@keyframes b{b}{{{"".join(frames)}}}.b{b}{{animation:b{b} {dur}s linear infinite}}')
        band = tools[b * per_band:(b + 1) * per_band]
        for j, (name, col) in enumerate(band):
            lon = j * 360 / len(band) + b * 23
            a = math.radians(lon)
            z = (math.cos(a) + 1) / 2
            s.chars += name
            s.add(f'<g transform="translate({cx} {cy - R * sn * ct:.1f})"><text class="b{b}" style="animation-delay:-{lon / 360 * dur:.2f}s" '
                  f'transform="translate({R * c * math.sin(a):.1f} {k * R * c * math.cos(a):.1f})" font-size="{11 + 10 * z:.1f}" opacity="{0.16 + 0.84 * z ** 1.6:.2f}" '
                  f'font-family="{esc(SANS)}" font-weight="500" fill="{col}" text-anchor="middle" dominant-baseline="middle">{esc(name)}</text></g>')
    for o in [(cx, cy + 8, 300, 58, -9, 14, RED)]:
        orbit(s, *o, pid='so', part='front')
    s.text(56, 76, 'TOOLBOX', 14, RED, family='mono', spacing=3)
    s.text(54, 122, 'Every tool', 34, FG, spacing=-1)
    s.text(54, 162, 'from the projects,', 34, FG, spacing=-1)
    s.text(54, 202, 'in one orbit.', 34, FG, spacing=-1)
    s.text(56, 244, 'Each one is wired to the work', 16, MUTE)
    s.text(56, 268, 'that proves it, just below.', 16, MUTE)
    y = 132
    for col, label in DOMAINS:
        s.add(f'<circle cx="{W - 222}" cy="{y - 5}" r="5" fill="{col}"/>')
        s.text(W - 206, y, label.upper(), 12, MUTE, family='mono', spacing=1.6)
        y += 34
    end_frame(s)
    s.save('skills-sphere.svg')


# ---------------------------------------------------------------- about quote


def about():
    s = Svg(1200, 300, 'I prepare data, train models and test them until I know under which conditions their results can be trusted.')
    frame(s, 26)
    s.add(f'<image x="640" y="0" width="560" height="300" preserveAspectRatio="xMidYMid slice" href="{webp(SITE / "public/hf/hero.webp", 760, 408, 72)}"/>')
    s.defs.append(f'<linearGradient id="ab" x1="0" y1="0" x2="1" y2="0"><stop offset=".5" stop-color="{INK}"/><stop offset=".72" stop-color="{INK}" stop-opacity=".2"/><stop offset="1" stop-color="{INK}" stop-opacity="0"/></linearGradient>')
    s.add('<rect width="1200" height="300" fill="url(#ab)"/>')
    q = 'I prepare data, train models and test them until I know under which conditions their results can be trusted.'
    lines = wrap(q, 31, 620)
    top = 150 - len(lines) * 22
    s.add(f'<rect x="56" y="{top - 10}" width="4" height="{len(lines) * 44 + 4}" fill="{RED}"/>')
    for k, ln in enumerate(lines):
        s.text(84, top + 22 + k * 44, ln, 31, FG, spacing=-0.4)
    end_frame(s, 26)
    s.save('about.svg')


# ---------------------------------------------------------------- destination


def destination():
    s = Svg(1200, 460, 'Destination: AI engineer. The road does not end here. Write to me.')
    frame(s, 26)
    s.add(f'<image x="0" y="0" width="1200" height="460" preserveAspectRatio="xMidYMid slice" href="{webp(SITE / "public/hf/road.webp", 1400, 537, 74)}"/>')
    s.defs.append(f'<linearGradient id="dl" x1="0" y1="0" x2="1" y2="0"><stop offset=".1" stop-color="{INK}" stop-opacity=".92"/><stop offset=".62" stop-color="{INK}" stop-opacity=".2"/><stop offset="1" stop-color="{INK}" stop-opacity="0"/></linearGradient>')
    s.add('<rect width="1200" height="460" fill="url(#dl)"/>')
    particles(s, n=36, seed=9, box=(20, 40, 1180, 440), rise=50)
    s.text(60, 92, '06 · DESTINATION', 14, RED, family='mono', spacing=2.4)
    s.text(54, 186, 'AI engineer.', 84, FG, weight=400, spacing=-3)
    body = 'The road does not end here. Next stop: putting AI to the test of the real world, with the same method, from the data to the evaluation.'
    for k, ln in enumerate(wrap(body, 21, 560)):
        s.text(60, 240 + k * 32, ln, 21, MUTE)
    s.add(f'<circle cx="68" cy="383" r="5" fill="{RED}"/><circle cx="68" cy="383" r="5" fill="none" stroke="{RED}" class="pulse"/>')
    s.css.append('.pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2s ease-out infinite}@keyframes pulse{from{transform:scale(1);opacity:.9}to{transform:scale(3.4);opacity:0}}')
    s.text(84, 389, 'WRITE TO ME · RIHLA-PORTFOLIO.VERCEL.APP', 14, FG, family='mono', spacing=2)
    end_frame(s, 26)
    s.save('destination.svg')


def main():
    OUT.mkdir(exist_ok=True)
    hero()
    button('btn-rihla.svg', 'Enter Rihla, my portfolio', primary=True)
    button('btn-cv.svg', 'Résumé (PDF)', arrow='↓')
    button('btn-linkedin.svg', 'LinkedIn', arrow='↗')
    header('h-about.svg', '01', 'About', 'Hi, I am Chaimae.')
    header('h-journey.svg', '02', 'Journey', 'From the first theorem to the first model.')
    header('h-projects.svg', '03', 'Projects', 'Each project starts with a question.')
    header('h-skills.svg', '04', 'Skills', 'Wired to the work that proves them.')
    header('h-terrain.svg', '05', 'Terrain', 'Every commit raises the ground.')
    about()
    journey()
    featured()
    pairs = [PROJECTS[i:i + 2] for i in range(0, len(PROJECTS), 2)]
    for pair in pairs:
        h = max(card('tmp.svg', p[1], p[2], p[3], project_lines(p), p[6], status=p[7]) for p in pair)
        for p in pair:
            card(f'project-{p[0]}.svg', p[1], p[2], p[3], project_lines(p), p[6], status=p[7], h=h,
                 alt=f'{p[3]}. {p[5]} Role: {p[4]}.')
    (OUT / 'tmp.svg').unlink()
    sphere()
    skills()
    destination()


if __name__ == '__main__':
    main()
