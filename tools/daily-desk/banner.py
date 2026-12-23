"""Turns the writer's banner wishes into spec.json: picks the template, finds the logo, lists the pictures.

A writer in the office cannot see the engine's icon list or attach files, so it names the brands with
their official site and describes the pictures in words.
"""
import http.client, io, ipaddress, json, re, socket, urllib.error, urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Safari/537.36'
WITH_HERO, PLAIN = ('cutout', 'portrait', 'collage'), ('paper', 'poster', 'brand', 'ink')
http.client._MAXHEADERS = 1000  # some makers' sites send more than the 100 Python allows
FONT = Path(__file__).resolve().parent.parent / 'news-banner-v2/fonts/Anton.ttf'
NOT_OPENED = (OSError, ValueError, http.client.HTTPException)
STYLE = ('Bold flat editorial illustration, thick dark outlines, four or five flat colours, clean shapes, one subject, '
         'fully transparent background, no text, no letters, no numbers, no logos. ')


def public(url):
    """An https address on the open internet, never one of our own machines."""
    try:
        parts = urlsplit(url)
        if parts.scheme != 'https' or not parts.hostname or parts.username or parts.port not in (None, 443):
            return False
        found = {row[4][0] for row in socket.getaddrinfo(parts.hostname, 443, type=socket.SOCK_STREAM)}
        return bool(found) and all(ipaddress.ip_address(a).is_global for a in found)
    except (ValueError, OSError):
        return False


class Public(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not public(newurl):
            raise urllib.error.URLError('redirect to a private address')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


opener = urllib.request.build_opener(Public)


def fetch(url, limit):
    if not public(url):
        raise ValueError('not a public https address')
    with opener.open(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=6) as page:
        data = page.read(limit + 1)
        if len(data) > limit:
            raise ValueError('too large')
        return data, page.geturl()


class Icons(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        a = {k: v or '' for k, v in attrs}
        rel = a.get('rel', '').lower()
        if tag == 'link' and 'icon' in rel and 'mask' not in rel and a.get('href'):
            size = max([int(n) for n in re.findall(r'(\d+)x\d+', a.get('sizes', ''))] or [180 if 'apple' in rel else 0])
            self.found.append((size, a['href']))


def in_store(site, brand):
    """The icon of the maker's own app: it must carry the brand's own name, and its maker must have an app on the brand's site.
    A maker's other product (Grok Build for Grok Bot) has another icon, so the site alone proves nothing."""
    owner = lambda url: '.'.join((urlsplit(url or '').hostname or '').split('.')[-2:])
    plain = lambda name: re.sub(r'\s+(ai|app)$', '', ' '.join(re.findall(r'\w+', re.split(r'\s[-–—|]\s|[:(]', name.lower())[0])))
    found = json.loads(fetch(f'https://itunes.apple.com/search?term={quote(brand)}&entity=software&limit=10', 1_000_000)[0])['results']
    makers = {app.get('sellerName') for app in found if owner(app.get('sellerUrl')) == owner(site)} - {None}
    return [app['artworkUrl512'] for app in found
            if app.get('artworkUrl512') and app.get('sellerName') in makers and plain(app.get('trackName') or '') == plain(brand)][:1]


def logo(site, brand, folder, name):
    """The brand's own app icon from its official site or its app, else its name in plain type. Returns (file, source)."""
    if not public(site):
        raise ValueError('not a public https address')
    guesses = []
    try:
        page, base = fetch(site, 3_000_000)
        reader = Icons()
        reader.feed(page.decode('utf-8', 'replace'))
        guesses = [urljoin(base, href) for _, href in sorted(reader.found, key=lambda x: -x[0])][:3] + [urljoin(base, '/apple-touch-icon.png')]
    except NOT_OPENED:
        pass
    from PIL import Image, ImageDraw
    for find in (lambda: list(dict.fromkeys(guesses)), lambda: in_store(site, brand)):
        try:
            addresses = find()
        except (*NOT_OPENED, KeyError):
            continue
        for address in addresses:
            try:
                picture = Image.open(io.BytesIO(fetch(address, 2_000_000)[0]))
                if min(picture.size) < 96 or max(picture.size) > 4096 or max(picture.size) > 1.3 * min(picture.size):
                    continue
                picture = picture.convert('RGBA')
                picture.thumbnail((400, 400))
                if picture.getpixel((0, 0))[3] == 255:  # a full square gets the round corners a phone gives it
                    mask = Image.new('L', picture.size, 0)
                    ImageDraw.Draw(mask).rounded_rectangle((0, 0, picture.width - 1, picture.height - 1), picture.width * 22 // 100, fill=255)
                    picture.putalpha(mask)
                picture.save(folder / name, 'PNG', optimize=True)
                return name, address
            except (*NOT_OPENED, Image.DecompressionBombError):
                continue
    return plate(brand, folder, name), 'generated'


def plate(brand, folder, name):
    """The brand's name in plain type on a dark tile, for a maker whose logo we cannot get. Not a drawn logo."""
    from PIL import Image, ImageDraw, ImageFont
    font = lambda size: ImageFont.truetype(str(FONT), size)
    tile = Image.new('RGBA', (400, 400), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle((0, 0, 399, 399), 88, fill='#141414', outline='#ffffff', width=6)
    text = '\n'.join(brand.split()[:3])
    size = next((n for n in range(170, 20, -4) if (lambda b: b[2] - b[0] <= 316 and b[3] - b[1] <= 300)(draw.multiline_textbbox((0, 0), text, font=font(n)))), 20)
    draw.multiline_text((200, 200), text, font=font(size), fill='#ffffff', anchor='mm', align='center')
    tile.save(folder / name, 'PNG', optimize=True)
    return name


def build(wish, folder, icons, recent, pictures=True):
    """Write spec.json (and images.json with the image-free spare) for the story in `folder`. Returns problems."""
    problems, brands, sources = [], [], {}
    lines = wish.get('headline')
    if not isinstance(lines, list) or not 1 <= len(lines) <= 3 or not all(isinstance(l, str) and 1 <= len(l.strip()) <= 22 for l in lines):
        problems.append('banner.headline needs 1-3 lines of at most 22 characters')
        lines = ['NEWS']
    lines = [l.strip().upper() for l in lines]
    accent = wish.get('accent', len(lines) - 1)
    if type(accent) is not int or not 0 <= accent < len(lines):
        problems.append('banner.accent must be the index of a headline line')
        accent = 0
    if wish.get('mood', 'calm') not in ('up', 'down', 'shock', 'calm'):
        problems.append('banner.mood must be up, down, shock or calm')
    wanted = wish.get('brands')
    if not isinstance(wanted, list) or not 1 <= len(wanted) <= 2 or not all(isinstance(b, dict) and str(b.get('name', '')).strip() for b in wanted):
        problems.append('banner.brands needs one or two objects with a name')
        wanted = []
    for i, brand in enumerate(wanted):
        name = str(brand['name']).strip()[:40]
        guess = [str(brand.get('icon') or ''), re.sub(r'[^a-z0-9]', '', name.lower())]
        icon = next((g for g in guess if g in icons), None)
        if icon:
            brands.append({'name': name, 'icon': icon})
            continue
        try:
            file, address = logo(str(brand.get('site') or ''), name, folder, f'logo-{i + 1}.png')
            brands.append({'name': name, 'logo': file})
            sources[file] = address
        except NOT_OPENED as error:
            problems.append(f'banner.brands[{i}]: no logo for {name} ({str(error)[:80]}). Give the https home page of the '
                            'product or its company in "site"')
    stat = wish.get('stat')
    if stat is not None and not (isinstance(stat, dict) and re.search(r'\d', str(stat.get('value', ''))) and len(str(stat['value'])) <= 10
                                 and 1 <= len(str(stat.get('label', ''))) <= 28):
        problems.append('banner.stat needs value (a number, at most 10 characters) and label (at most 28), or leave it out')
        stat = None
    prompts = [p for p in [wish.get('hero'), *(wish.get('props') if isinstance(wish.get('props'), list) else [])[:2]] if isinstance(p, str) and p.strip()]
    if problems:
        return problems
    used = [r.get('template') for r in recent[:10]]
    # The one used longest ago; never the last one.
    oldest = lambda names: max((n for n in names if n != (used or [None])[0]), key=lambda n: used.index(n) if n in used else 99)
    spec = {'engine': 2, 'template': oldest(PLAIN), 'headline': lines, 'accent': accent, 'brands': brands, 'mood': wish.get('mood', 'calm'),
            'seed': sum(map(ord, ''.join(lines))) * 97 % 1_000_000, 'sources': sources}
    if stat:
        spec['stat'] = {'value': str(stat['value']), 'label': str(stat['label'])}
        spec['template'] = oldest(PLAIN + ('data',))
    if pictures and isinstance(wish.get('hero'), str) and wish['hero'].strip():
        files = ['hero.webp', *(f'prop-{i}.webp' for i in range(1, len(prompts)))]
        (folder.parent / 'spec.fallback.json').write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding='utf-8')
        (folder.parent / 'images.json').write_text(json.dumps([{'file': f, 'prompt': STYLE + p[:900]} for f, p in zip(files, prompts)]), encoding='utf-8')
        spec = {**spec, 'template': oldest(WITH_HERO), 'cutouts': [{'src': f, 'role': 'hero' if f == 'hero.webp' else 'prop'} for f in files],
                'sources': {**sources, **{f: 'generated' for f in files}}}
    (folder / 'spec.json').write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding='utf-8')
    return []
