"""Turns the writer's banner wishes into spec.json: picks the template, finds the logo, lists the pictures.

A writer in the office cannot see the engine's icon list or attach files, so it names the brands with
their official site and describes the pictures in words.
"""
import io, ipaddress, json, re, socket, urllib.error, urllib.request
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Safari/537.36'
WITH_HERO, PLAIN = ('cutout', 'portrait', 'collage'), ('paper', 'poster', 'brand', 'ink')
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


def logo(site, folder, name):
    """The brand's own app icon from its official site, saved as a PNG. Returns (file, address)."""
    page, base = fetch(site, 3_000_000)
    from PIL import Image
    reader = Icons()
    reader.feed(page.decode('utf-8', 'replace'))
    guesses = [urljoin(base, href) for _, href in sorted(reader.found, key=lambda x: -x[0])] + [urljoin(base, '/apple-touch-icon.png')]
    for address in list(dict.fromkeys(guesses))[:4]:
        try:
            data, _ = fetch(address, 2_000_000)
            picture = Image.open(io.BytesIO(data))
            if min(picture.size) < 96 or max(picture.size) > 4096 or max(picture.size) > 1.3 * min(picture.size):
                continue
            picture = picture.convert('RGBA')
            picture.thumbnail((400, 400))
            picture.save(folder / name, 'PNG', optimize=True)
            return name, address
        except (OSError, ValueError, Image.DecompressionBombError):
            continue
    raise ValueError('no usable app icon')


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
            file, address = logo(str(brand.get('site') or ''), folder, f'logo-{i + 1}.png')
            brands.append({'name': name, 'logo': file})
            sources[file] = address
        except (OSError, ValueError) as error:
            problems.append(f'banner.brands[{i}]: no logo for {name} ({str(error)[:80]}). Give "site", the home page of the '
                            'product or company with https://, or use the other brand of this story')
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
