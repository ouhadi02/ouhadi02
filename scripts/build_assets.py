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
OUT = Path(__file__).resolve().parent.parent / 'assets'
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
    s = Svg(1200, 520, 'Chaimae Ouhadi, AI and data engineering student at ENSA Al Hoceima. Final-year internship from January 15, 2027.')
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
    s.add(f'<image x="718" y="34" width="486" height="486" href="{webp(SITE / "public/hf/me-cut.webp", 640, crop=False)}" mask="url(#pm)"/>')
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
    label = '6-month final-year internship · from January 15, 2027'
    w = width(label, 18, 500) + 64
    s.add(f'<rect x="64" y="378" width="{w:.0f}" height="46" rx="23" fill="{INK}" fill-opacity=".7" stroke="{FG}" stroke-opacity=".22"/>')
    s.add(f'<circle cx="88" cy="401" r="5" fill="{RED}"/><circle cx="88" cy="401" r="5" fill="none" stroke="{RED}" class="pulse"/>')
    s.css.append('.pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2s ease-out infinite}@keyframes pulse{from{transform:scale(1);opacity:.9}to{transform:scale(3.4);opacity:0}}')
    s.text(106, 407, label, 18, FG, weight=500)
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
    end_frame(s, 20)
    s.save(name)


# ---------------------------------------------------------------- journey road


JOURNEY = [
    ('2021', 'Baccalaureate', 'Mathematical Sciences A, with honours'),
    ('2022 – 2024', 'MPSI prep classes', 'Maths, physics, computing'),
    ('2024 – 2027', 'ENSA Al Hoceima', 'Digital transformation and AI'),
    ('JUL 2025', 'CRI Drâa-Tafilalet', 'Introductory internship'),
    ('JUL – AUG 2026', 'Atlas Cloud Services', 'Engineering internship (PFA)'),
    ('2026', 'NASA Space Apps', 'Data lead · Top 5 in Tangier'),
    ('JAN 15, 2027', 'Your team', '6-month final-year internship'),
]


def journey():
    s = Svg(1200, 430, 'Journey: baccalaureate 2021, MPSI 2022 to 2024, ENSA Al Hoceima 2024 to 2027, internships at CRI Draa-Tafilalet and Atlas Cloud Services, NASA Space Apps 2026, final-year internship from January 15, 2027.')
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
    s.add(f'<image x="0" y="0" width="{W}" height="{IH + 40}" preserveAspectRatio="xMidYMid slice" href="{webp(SITE / "public/hf" / f"{img}.webp", 720, 336)}"/>')
    s.add(f'<rect x="0" y="0" width="{W}" height="{IH + 41}" fill="url(#shade)"/>')
    lw = mono_width(label.upper(), 12, 1.2) + 24
    s.add(f'<rect x="28" y="26" width="{lw:.0f}" height="28" rx="14" fill="{INK}" fill-opacity=".82" stroke="{FG}" stroke-opacity=".22"/>')
    s.text(40, 45, label.upper(), 12, FG, family='mono', spacing=1.2)
    if status:
        sw = mono_width(status.upper(), 12, 1.2) + 40
        s.add(f'<rect x="{W - 28 - sw:.0f}" y="26" width="{sw:.0f}" height="28" rx="14" fill="{INK}" fill-opacity=".82" stroke="{RED}" stroke-opacity=".6"/>')
        s.add(f'<circle cx="{W - 28 - sw + 16:.0f}" cy="40" r="4" fill="{RED}"/>')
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


EXPERIENCES = [
    ('exp-acs-r.svg', 'acs', 'Jul – Aug 2026 · 2 months', 'Atlas Cloud Services',
     [('role', 'Engineering internship (PFA) · Optimising LLM inference on GPUs'),
      ('p', 'I built and ran comparable tests across configurations, then analysed what each one costs in latency, throughput, GPU memory and answer quality. A dashboard makes these trade-offs readable.')],
     ['Python', 'LLM', 'GPU', 'Streamlit'], 'Confidential internship: only the mission and method are shown.'),
    ('exp-cri-r.svg', 'cri', 'Jul 2025 · 1 month', 'CRI Drâa-Tafilalet',
     [('role', 'Introductory internship · Digitalisation division'),
      ('p', 'Before writing any code, I analysed and modelled the division’s processes to find what could be automated. I then built an inventory management web application from those needs.')],
     ['PHP', 'Laravel', 'BPMN'], None),
]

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
     ['CI/CD', 'Kubernetes', 'Prometheus', 'Grafana'], 'In progress', URL),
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
    ('AI and LLMs', [('Python', 'Medical chatbot · The Third Eye · Atlas Cloud Services'),
                     ('PyTorch · Hugging Face', 'Medical chatbot · Deep LSTM and T5'),
                     ('QLoRA fine-tuning', 'Medical chatbot'),
                     ('RAG · FAISS · pgvector', 'Medical chatbot · OmniAudit AI'),
                     ('LLM inference on GPUs', 'Atlas Cloud Services'),
                     ('TensorFlow · Keras', 'Deep LSTM and T5'),
                     ('scikit-learn', 'Anomaly detection')]),
    ('Data', [('Source quality', 'The Third Eye'),
              ('Pandas · ETL', 'CV Matching'),
              ('SQL · BigQuery', 'Marketing Analytics'),
              ('OCR · PDF extraction', 'OmniAudit AI'),
              ('Streamlit · Looker Studio', 'CV Matching · Marketing Analytics · Atlas Cloud Services')]),
    ('MLOps, cloud and APIs', [('Docker · ELK', 'Anomaly detection'),
                               ('FastAPI · Celery', 'OmniAudit AI'),
                               ('Azure · Flask', 'Water-level monitoring'),
                               ('Kubernetes · Prometheus', 'SmartOps AI')]),
    ('Software and IS', [('PHP · Laravel', 'CRI Drâa-Tafilalet · Zoofari'),
                         ('Java EE · Hibernate', 'Final-project management'),
                         ('BPMN · ArchiMate', 'CRI Drâa-Tafilalet · IS governance'),
                         ('Process analysis', 'CRI Drâa-Tafilalet · Final-project management')]),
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
    s = Svg(1200, 460, 'Destination: AI engineer. Next stage: a six-month final-year internship with your team, from January 15, 2027.')
    frame(s, 26)
    s.add(f'<image x="0" y="0" width="1200" height="460" preserveAspectRatio="xMidYMid slice" href="{webp(SITE / "public/hf/road.webp", 1400, 537, 74)}"/>')
    s.defs.append(f'<linearGradient id="dl" x1="0" y1="0" x2="1" y2="0"><stop offset=".1" stop-color="{INK}" stop-opacity=".92"/><stop offset=".62" stop-color="{INK}" stop-opacity=".2"/><stop offset="1" stop-color="{INK}" stop-opacity="0"/></linearGradient>')
    s.add('<rect width="1200" height="460" fill="url(#dl)"/>')
    s.text(60, 92, '07 · DESTINATION', 14, RED, family='mono', spacing=2.4)
    s.text(54, 186, 'AI engineer.', 84, FG, weight=400, spacing=-3)
    body = 'The road does not end here. The next stage is a six-month final-year internship, with your team, to put AI to the test of the real world.'
    for k, ln in enumerate(wrap(body, 21, 560)):
        s.text(60, 240 + k * 32, ln, 21, MUTE)
    s.add(f'<circle cx="68" cy="383" r="5" fill="{RED}"/><circle cx="68" cy="383" r="5" fill="none" stroke="{RED}" class="pulse"/>')
    s.css.append('.pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2s ease-out infinite}@keyframes pulse{from{transform:scale(1);opacity:.9}to{transform:scale(3.4);opacity:0}}')
    s.text(84, 389, 'FROM JANUARY 15, 2027 · MOROCCO OR ABROAD', 14, FG, family='mono', spacing=2)
    end_frame(s, 26)
    s.save('destination.svg')


def main():
    OUT.mkdir(exist_ok=True)
    hero()
    button('btn-rihla.svg', 'Enter Rihla, my portfolio', primary=True)
    button('btn-cv.svg', 'Résumé (PDF)', arrow='↓')
    button('btn-linkedin-r.svg', 'LinkedIn', arrow='↗')
    header('h-about-r.svg', '01', 'About', 'Hi, I am Chaimae.')
    header('h-journey.svg', '02', 'Journey', 'From the first theorem to the first model.')
    header('h-experience-r.svg', '03', 'Experience', 'Two internships, one method.')
    header('h-projects.svg', '04', 'Projects', 'Each project starts with a question.')
    header('h-skills.svg', '05', 'Skills', 'Wired to the work that proves them.')
    header('h-terrain.svg', '06', 'Terrain', 'Every commit raises the ground.')
    about()
    journey()
    hs = []
    for f, img, when, org, lines, stack, note in EXPERIENCES:
        hs.append(card('tmp.svg', img, when, org, lines, stack, note))
    for f, img, when, org, lines, stack, note in EXPERIENCES:
        card(f, img, when, org, lines, stack, note, h=max(hs), alt=f'{org}: {lines[0][1]}')
    featured()
    pairs = [PROJECTS[i:i + 2] for i in range(0, len(PROJECTS), 2)]
    for pair in pairs:
        h = max(card('tmp.svg', p[1], p[2], p[3], project_lines(p), p[6], status=p[7]) for p in pair)
        for p in pair:
            card(f'project-{p[0]}.svg', p[1], p[2], p[3], project_lines(p), p[6], status=p[7], h=h,
                 alt=f'{p[3]}. {p[5]} Role: {p[4]}.')
    (OUT / 'tmp.svg').unlink()
    skills()
    destination()


if __name__ == '__main__':
    main()
