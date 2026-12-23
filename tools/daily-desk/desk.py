#!/usr/bin/env python3
"""The news desk: publish the pieces our office wrote, or write one here when the office could not.

Runs on the Oracle server from a systemd user timer (see README.md). The writers only hand in text;
this script validates it and is the only part that commits.
"""
import argparse, datetime as dt, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import banner

HOME = Path.home()
ROOT = Path(os.environ.get('NEWS_DESK_ROOT', HOME / 's3dat-news'))
REPO = ROOT / 'repo'
DESK = REPO / 'tools/daily-desk'
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Safari/537.36 S3DATNewsDesk/1.0'
MODEL = os.environ.get('NEWS_DESK_MODEL', 'gpt-6.2-sol')
ALLOWED = {'.json', '.md', '.webp', '.png', '.jpg', '.jpeg', '.svg'}
now = lambda: dt.datetime.now(dt.timezone.utc)
iso = lambda t: t.strftime('%Y-%m-%dT%H:%M:%SZ')


class Stop(Exception):
    """This attempt cannot publish; the reason goes to the status page."""


class Quiet(Exception):
    """Nothing today is for our readers (EDITORIAL.md). A normal result, not a failure."""


def log(*words):
    print(iso(now()), *words, flush=True)


def git(*args, cwd=REPO, check=True):
    done = subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, timeout=300)
    if check and done.returncode:
        raise Stop(f"git {args[0]} failed: {done.stderr.strip()[-400:]}")
    return done.stdout


def codex(work, brief, name, minutes, effort='high', resume_images=False):
    """One Codex session. Its commands can write only in `work`, have no network and cannot read the
    login, the keys or the secrets; it reads the web through Codex's own search tool."""
    hidden = [HOME / '.codex', HOME / '.ssh', HOME / '.config', ROOT / 'state']
    denied = ','.join(f'{json.dumps(str(p))}="none"' for p in hidden)
    last = work.parent / f'{name}.last.txt'
    argv = ['codex', '--search', 'exec', '--skip-git-repo-check', '-C', str(work), '-m', MODEL,
            '-c', f'model_reasoning_effort="{effort}"', '-c', 'default_permissions="newsdesk"',
            '-c', 'permissions.newsdesk.extends=":workspace"', '-c', f'permissions.newsdesk.filesystem={{{denied}}}',
            '--json', '-o', str(last), '-']
    clean = {k: os.environ[k] for k in ('PATH', 'HOME', 'LANG', 'USER') if k in os.environ}
    started = time.time()
    with open(work.parent / f'{name}.jsonl', 'w') as out, open(work.parent / f'{name}.err', 'w') as err:
        try:
            done = subprocess.run(argv, input=brief, text=True, stdout=out, stderr=err, env=clean, timeout=minutes * 60)
        except subprocess.TimeoutExpired:
            raise Stop(f'{name}: Codex did not finish in {minutes} minutes')
    text = (work.parent / f'{name}.jsonl').read_text(errors='replace')
    thread = re.search(r'"thread_id":\s*"([0-9a-f-]{36})"', text)
    usage = re.findall(r'"usage":\s*(\{[^{}]*\})', text)
    log(name, f'{(time.time() - started) / 60:.1f} min', usage[-1] if usage else '')
    if done.returncode:
        errors = re.findall(r'"message":\s*"((?:[^"\\]|\\.){1,400})', text)
        raise Stop(f"{name}: Codex failed: {(errors[-1] if errors else (work.parent / f'{name}.err').read_text()[-300:])}")
    return thread.group(1) if thread else None


def pieces():
    """Every published piece, newest first."""
    rows = []
    for path in REPO.glob('stories/2*/*/*/*/story.json'):
        try:
            story = json.loads(path.read_text(encoding='utf-8'))
            spec = json.loads((path.parent / 'spec.json').read_text(encoding='utf-8')) if (path.parent / 'spec.json').is_file() else {}
        except (OSError, ValueError):
            continue
        rows.append({'publishedAt': story.get('publishedAt', ''), 'slug': story.get('slug'), 'kind': story.get('kind'),
                     'topic': story.get('topic'), 'title': story.get('title'), 'eventDate': story.get('eventDate'),
                     'template': spec.get('template'), 'headline': spec.get('headline'),
                     'hashtags': (story.get('social') or {}).get('hashtags'), 'hook': (story.get('social') or {}).get('hook')})
    return sorted(rows, key=lambda r: r['publishedAt'], reverse=True)


def prepare(job, today):
    """A copy of the guides, scripts and recent stories: no git history, no credentials."""
    work = job / 'work'
    shutil.rmtree(work, ignore_errors=True)
    (work / 'desk').mkdir(parents=True)
    (work / 'out/story').mkdir(parents=True)
    for name in ('EDITORIAL.md', 'SOCIAL.md', 'SCENES.md', 'CONCEPTS.md'):
        shutil.copy(REPO / name, work / name)
    shutil.copytree(REPO / 'scripts', work / 'scripts', ignore=shutil.ignore_patterns('__pycache__'))
    (work / 'tools/news-banner-v2').mkdir(parents=True)
    shutil.copy(REPO / 'tools/news-banner-v2/README.md', work / 'tools/news-banner-v2/README.md')
    (work / 'stories').mkdir()
    shutil.copy(REPO / 'stories/README.md', work / 'stories/README.md')
    recent = pieces()
    for row in recent[:12]:  # examples, and what validate.py compares new social copy with
        source = next(REPO.glob(f"stories/2*/*/*/{row['slug']}"), None)
        if source:
            target = work / source.relative_to(REPO)
            target.mkdir(parents=True, exist_ok=True)
            for name in ('story.json', 'spec.json', 'scene.md'):
                if (source / name).is_file():
                    shutil.copy(source / name, target / name)
    (work / 'desk/recent.json').write_text(json.dumps(recent[:60], ensure_ascii=False, indent=1), encoding='utf-8')
    (work / 'desk/icons.txt').write_text('\n'.join(sorted(icons())) + '\n')
    (work / 'desk/today.txt').write_text(f'Today is {today} (UTC). The time is {iso(now())}.\n')
    editor = REPO / f'editorial/{today}.md'
    if editor.is_file():
        (work / 'desk/editor.md').write_text(editor.read_text(encoding='utf-8')[:6000], encoding='utf-8')
    return work


def office(today):
    """What our office tool on this same server (NEWS_OFFICE_URL) has for today:
    `ready` with checked drafts, `wait` while somebody writes, `nothing` when no news is for our
    readers, `open` when nobody could write and the desk should."""
    address = os.environ.get('NEWS_OFFICE_URL', '')
    if not address.startswith('http://127.0.0.1:'):
        return {'state': 'open', 'drafts': []}
    try:
        with urllib.request.urlopen(f'{address}?day={today}', timeout=15) as answer:
            said = json.load(answer)
        if said['state'] not in ('ready', 'wait', 'nothing', 'open') or not isinstance(said['drafts'], list):
            raise ValueError('unexpected answer')
        return said
    except (OSError, ValueError, KeyError, TypeError) as error:
        log('the office could not be asked:', error)
        return {'state': 'open', 'drafts': []}


def nothing(work):
    """The writer may decide that today has no piece, but only with the candidates it looked at."""
    path = work / 'out/nothing.txt'
    if not path.is_file():
        return
    seen = work / 'out/candidates.md'
    links = set(re.findall(r'https://[^\s)>\]|]+', seen.read_text(encoding='utf-8'))) if seen.is_file() else set()
    if len(links) < 5:
        raise Stop(f'the writer found no news but looked at only {len(links)} candidates')
    raise Quiet(' '.join(path.read_text(encoding='utf-8').split())[:400] or 'no candidate is for our readers')


def icons():
    engine = REPO / 'tools/news-banner-v2'
    return {p.stem for p in (engine / 'logos').glob('*.svg')} | {p.stem for p in (engine / 'node_modules/simple-icons/icons').glob('*.svg')}


def draw(work, job):
    """Generate the cut-outs the writer asked for; on any failure use the image-free banner."""
    plan = work / 'out/images.json'
    story = work / 'out/story'
    if not plan.is_file():
        return
    try:
        from PIL import Image
        wanted = json.loads(plan.read_text())[:3]
        for i, item in enumerate(wanted):
            name = str(item['file'])
            if not re.fullmatch(r'[a-z0-9-]+\.webp', name):
                raise Stop(f'bad image name {name!r}')
            room = job / f'image-{i}'
            shutil.rmtree(room, ignore_errors=True)
            room.mkdir()
            thread = codex(room, 'Use your image generation tool once to make this image, with a real transparent background. '
                           'Do not run commands or write files. Image:\n' + str(item['prompt'])[:1500], f'image-{i}', 8, 'low')
            made = sorted((HOME / '.codex/generated_images' / (thread or 'none')).glob('*.png'), key=lambda p: p.stat().st_mtime)
            if not made:
                raise Stop('no image came back')
            picture = Image.open(made[-1]).convert('RGBA')
            alpha = picture.getchannel('A')
            clear = sum(alpha.histogram()[:16]) / (picture.width * picture.height)
            if not 0.12 < clear < 0.97:
                raise Stop(f'{name} has no transparent background')
            picture = picture.crop(alpha.getbbox())
            picture.thumbnail((1100, 1100))
            picture.save(story / name, 'WEBP', quality=85, method=6)
    except (Stop, OSError, ValueError, KeyError, TypeError) as error:
        log('image-free banner instead:', error)
        shutil.copy(work / 'out/spec.fallback.json', story / 'spec.json')
        for path in story.glob('*.webp'):
            path.unlink()


def problems_of(work, today, secrets, root=REPO, scene=True):
    """Everything a machine can check. Returns (story folder in `root`, list of problems)."""
    source, errors = work / 'out/story', []
    try:
        story = json.loads((source / 'story.json').read_text(encoding='utf-8'))
        spec = json.loads((source / 'spec.json').read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        return None, [f'story.json and spec.json must exist and be valid JSON: {error}']
    slug = str(story.get('slug', ''))
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug) or len(slug) > 90:
        return None, ['story.slug must be lowercase words joined by hyphens']
    today_folder = root / 'stories' / today.replace('-', '/') / slug
    if any(path != today_folder for path in REPO.glob(f'stories/2*/*/*/{slug}')):
        errors.append(f'slug {slug} was already used; this development may already be covered')
    story['publishedAt'] = iso(now())
    (source / 'story.json').write_text(json.dumps(story, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    names = {p.name for p in source.iterdir()}
    wanted = {'story.json', 'spec.json', 'scene.md'} | set(spec.get('sources') or {})
    for path in source.iterdir():  # drop anything the spec does not use
        if path.name not in wanted or path.suffix.lower() not in ALLOWED or path.is_symlink() or not path.is_file():
            path.unlink() if not path.is_dir() else shutil.rmtree(path)
    if scene and 'scene.md' not in names:
        errors.append('scene.md is missing')
    if spec.get('vibes'):
        errors.append('spec.vibes is not allowed')
    have = icons()
    for brand in spec.get('brands') or []:
        if isinstance(brand, dict) and 'icon' in brand and brand['icon'] not in have:
            errors.append(f"brand icon {brand['icon']!r} does not exist; choose one from desk/icons.txt")
    labels = {str(f.get('label', '')).strip().lower() for f in story.get('facts') or [] if isinstance(f, dict)}
    for label in ('Who can use it', 'Price'):
        if label.lower() not in labels:
            errors.append(f'facts must have the label "{label}" (EDITORIAL.md, "What every piece must answer")')
    last = pieces()[:1]
    if last and spec.get('template') == last[0]['template']:
        errors.append(f"template {spec.get('template')} was used by the previous story; choose another")
    text = ''.join(p.read_text(encoding='utf-8', errors='replace') for p in source.iterdir() if p.suffix.lower() in ('.json', '.md', '.svg'))
    if 'PRIVATE KEY' in text or any(value in text for value in secrets):
        raise Stop('the draft contains a secret; nothing was published')
    for path in source.glob('*.svg'):
        if re.search(r'<script|<foreignObject|\son\w+\s*=|(?:href|src)\s*=\s*["\'](?!#)', path.read_text(errors='replace'), re.I):
            errors.append(f'{path.name} must be a plain vector file without scripts or links')
    urls = [str(item.get('url', '')) if isinstance(item, dict) else '' for item in story.get('sources') or []][:8]
    with ThreadPoolExecutor(8) as pool:
        errors += [f'sources[{i}] {url} does not open: {state}' for i, (url, state) in enumerate(zip(urls, pool.map(reachable, urls))) if state]
    folder = today_folder
    shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(source, folder)
    done = subprocess.run([sys.executable, 'scripts/validate.py', '--spec-only', str(folder.relative_to(root))],
                          cwd=root, capture_output=True, text=True, timeout=120)
    if done.returncode:
        errors += [line for line in (done.stdout + done.stderr).splitlines() if line.strip()][:40]
    return folder, errors


def reachable(url):
    """Empty when the page exists. Sites that refuse servers (401, 403, 429, 5xx) count as existing."""
    if not banner.public(url):
        return 'not a public https address'
    for method in ('HEAD', 'GET'):
        try:
            urllib.request.urlopen(urllib.request.Request(url, method=method, headers={'User-Agent': UA, 'Accept': 'text/html,*/*'}), timeout=10).close()
            return ''
        except urllib.error.HTTPError as error:
            if error.code not in (404, 405, 410, 501):
                return ''
            problem = f'HTTP {error.code}'
        except (urllib.error.URLError, OSError, ValueError) as error:
            problem = str(getattr(error, 'reason', error))[:120]
            if 'timed out' in problem.lower():
                return ''
    return problem


def check(work, job, round_no):
    """A second session that did not write the story opens its sources and looks for errors."""
    room = job / 'checker'
    shutil.rmtree(room, ignore_errors=True)
    (room / 'check').mkdir(parents=True)
    (room / 'out').mkdir()
    shutil.copytree(work / 'desk', room / 'desk')
    for name in ('story.json', 'spec.json'):
        shutil.copy(work / 'out/story' / name, room / 'check' / name)
    codex(room, (DESK / 'CHECKER.md').read_text(), f'check-{round_no}', 20, 'medium')
    try:
        verdict = json.loads((room / 'out/verdict.json').read_text(encoding='utf-8'))
        found = [p for p in verdict.get('problems') or [] if isinstance(p, dict)]
        if verdict['ok'] is True and not found:
            log('checker ok:', verdict.get('checked'), 'facts.', str(verdict.get('notes', ''))[:300])
            return [], verdict
        return [f"{p.get('where')}: {p.get('problem')} Fix: {p.get('fix')} {p.get('url', '')}" for p in found] or ['the checker did not approve the story'], verdict
    except (OSError, ValueError, KeyError) as error:
        raise Stop(f'the checker wrote no usable verdict: {error}')


def published(today):
    for row in pieces():
        if row['publishedAt'].startswith(today):
            return row
    return None


def live(slug, minutes):
    end = time.time() + minutes * 60
    url = f'https://news.s3dat.com/stories/{slug}'
    while True:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=20) as page:
                if page.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            pass
        if time.time() > end:
            return False
        time.sleep(30)


def publish(folder):
    story = json.loads((folder / 'story.json').read_text(encoding='utf-8'))
    story['publishedAt'] = iso(now())
    (folder / 'story.json').write_text(json.dumps(story, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    path = str(folder.relative_to(REPO))
    git('add', '--', path)
    git('-c', 'user.name=S3DAT News Desk', '-c', 'user.email=desk@news.s3dat.com', 'commit', '-q', '-m', f"Publish: {story['title']}", '--', path)
    for attempt in range(3):
        if subprocess.run(['git', 'push', '-q', 'origin', 'HEAD:main'], cwd=REPO, capture_output=True, timeout=180).returncode == 0:
            return story
        git('fetch', '-q', 'origin', 'main')
        if git('ls-tree', '--name-only', 'origin/main', f'{path}/story.json').strip():
            raise Stop('this piece is already in the repository')
        git('-c', 'user.name=S3DAT News Desk', '-c', 'user.email=desk@news.s3dat.com', 'rebase', '-q', 'origin/main')
    raise Stop('could not push to GitHub after three tries')


def history():
    path = ROOT / 'state/history.jsonl'
    return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []


def report(status):
    """Put the result on the public `health` branch, where Makima and Sedat can read it."""
    (ROOT / 'state').mkdir(exist_ok=True)
    with (ROOT / 'state/history.jsonl').open('a') as out:
        out.write(json.dumps(status, ensure_ascii=False) + '\n')
    rows = history()[-20:]
    good = status['result'] in ('published', 'already published', 'no news')
    lines = [f"# S3DAT News desk: {'OK' if good else 'PROBLEM'}", '', f"Updated {status['at']}. Pieces are written in our office and published by the Oracle server (tools/daily-desk).", '',
             f"- Result: {status['result']}", f"- Piece: {status.get('title') or 'none'}", f"- Address: {status.get('url') or 'none'}"]
    if status.get('reason'):
        lines.append(f"- Reason: {status['reason']}")
    lines += ['', '| Time (UTC) | Result | Piece |', '| --- | --- | --- |'] + [f"| {r['at']} | {r['result']} | {(r.get('title') or r.get('reason') or '').replace('|', '/')[:120]} |" for r in reversed(rows)]
    room = ROOT / 'health'
    shutil.rmtree(room, ignore_errors=True)
    try:
        git('worktree', 'prune')
        git('fetch', '-q', 'origin', '+health:refs/remotes/origin/health')
        git('worktree', 'add', '-q', '--detach', str(room), 'origin/health')
        (room / 'HEALTH.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        (room / 'health.json').write_text(json.dumps(status, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        git('add', 'HEALTH.md', 'health.json', cwd=room)
        git('-c', 'user.name=S3DAT News Desk', '-c', 'user.email=desk@news.s3dat.com', 'commit', '-q', '-m', f"News desk: {status['result']}", cwd=room)
        git('push', '-q', 'origin', 'HEAD:health', cwd=room)
    except Stop as error:
        log('status page not updated:', error)
    finally:
        subprocess.run(['git', 'worktree', 'remove', '--force', str(room)], cwd=REPO, capture_output=True)


def complete(story):
    """A draft from the office leaves out what is the same in every story."""
    return {**story, 'format': 2, 'video': {'width': 1080, 'height': 608, 'titleInVideo': True}, 'corrections': []}


def check_draft(draft, today, secrets):
    """The machine checks for a draft from the office, without publishing it and without its pictures."""
    if not isinstance(draft.get('story'), dict) or not isinstance(draft.get('banner'), dict):
        return ['story and banner must be objects']
    with tempfile.TemporaryDirectory() as room:
        root = Path(room)
        shutil.copytree(REPO / 'scripts', root / 'scripts', ignore=shutil.ignore_patterns('__pycache__'))
        for path in REPO.glob('stories/2*/*/*/*/story.json'):
            target = root / path.relative_to(REPO)
            target.parent.mkdir(parents=True)
            shutil.copy(path, target)
        story = root / 'work/out/story'
        story.mkdir(parents=True)
        (story / 'story.json').write_text(json.dumps(complete(draft['story']), ensure_ascii=False), encoding='utf-8')
        found = banner.build(draft['banner'], story, icons(), pieces(), pictures=False)
        if found:
            (story / 'spec.json').write_text('{}')
        problems = problems_of(root / 'work', today, secrets, root, scene=False)[1]
        return found + [p for p in problems if not (found and 'spec' in p) and not p.startswith(('FAIL ', '0 passed'))]


def publish_draft(draft, job, today, secrets):
    """Draw, check and publish one piece the office wrote and checked."""
    room = job / draft['id']
    shutil.rmtree(room, ignore_errors=True)
    work = room / 'work'
    (work / 'desk').mkdir(parents=True)
    story = work / 'out/story'
    story.mkdir(parents=True)
    (work / 'desk/recent.json').write_text(json.dumps(pieces()[:60], ensure_ascii=False, indent=1), encoding='utf-8')
    (work / 'desk/today.txt').write_text(f'Today is {today} (UTC). The time is {iso(now())}.\n')
    (story / 'story.json').write_text(json.dumps(complete(draft['story']), ensure_ascii=False), encoding='utf-8')
    found = banner.build(draft['banner'], story, icons(), pieces())
    if not found:
        draw(work, room)
        folder, found = problems_of(work, today, secrets, scene=False)
    if not found and not draft.get('checked'):
        found = check(work, room, 1)[0]
    if found:
        raise Stop(f"the draft {draft['story'].get('slug')} does not pass: " + '; '.join(found)[:600])
    return publish(folder)


def write_here(job, today, secrets, draft_only):
    """The last resort: Codex on this server researches, writes and checks a piece."""
    work = prepare(job, today)
    brief = (DESK / 'WRITER.md').read_text()
    codex(work, brief, 'write', 45)
    nothing(work)
    draw(work, job)
    for round_no in range(1, 4):
        folder, found = problems_of(work, today, secrets)
        if not found:
            found, verdict = check(work, job, round_no)
            if not found:
                break
        log(f'round {round_no}:', len(found), 'problems:', ' | '.join(found)[:900])
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
        if round_no == 3:
            raise Stop('still not publishable after three rounds: ' + '; '.join(found)[:500])
        codex(work, brief + '\n\n# Revision\n\nA draft already exists in `out/`. Do not start over: fix exactly these '
              'problems in it, reopening the sources where a fact is questioned. If the topic itself is the problem, take the '
              'next candidate that passes and write it fully; when none passes, write out/nothing.txt. Leave existing image files alone.\n\n- ' + '\n- '.join(found), f'revise-{round_no}', 30)
        nothing(work)
        if (work / 'out/images.json').is_file() and not any((work / 'out/story').glob('*.webp')) \
           and json.loads((work / 'out/story/spec.json').read_text()).get('cutouts'):
            draw(work, job)
    if draft_only:
        log('draft kept in', work / 'out/story')
        shutil.rmtree(folder, ignore_errors=True)
        return None
    return publish(folder)


def finish(story, status):
    """Wait until the page opens and put the piece on the status page."""
    log('pushed', story['slug'])
    status.update(title=story['title'], url=f"https://news.s3dat.com/stories/{story['slug']}")
    if not live(story['slug'], 25):
        raise Stop(f"{story['slug']} was pushed but its page did not open within 25 minutes; check the Publish news stories run")
    status['result'] = 'published'


def secret_values():
    env_file = HOME / '.config/s3dat/secrets.env'
    found = [v.strip().strip('"\'') for v in re.findall(r'^[A-Z_]+=(.+)$', env_file.read_text(), re.M)] if env_file.is_file() else []
    return [v for v in found if len(v) > 11]


def attempt(today, job, work):
    """Run one piece of work and report how it ended. Returns whether it went well."""
    status = {'at': None, 'date': today, 'result': 'failed'}
    try:
        story = work()
        if story is None:
            return True
        finish(story, status)
    except Quiet as reason:
        status.update(result='no news', reason=str(reason)[:700])
        log('no news:', status['reason'])
    except (Stop, subprocess.SubprocessError, OSError, ValueError, KeyError) as error:
        status['reason'] = re.sub(r'\s+', ' ', str(error))[:700]
        log('FAILED:', status['reason'])
    status['at'] = iso(now())
    report(status)
    return status['result'] != 'failed'


def quiet(reason):
    raise Quiet(reason)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--draft', action='store_true', help='write a piece here and stop before publishing; keep it in the job folder')
    args = parser.parse_args()
    today = now().strftime('%Y-%m-%d')
    job = ROOT / 'jobs' / today
    job.mkdir(parents=True, exist_ok=True)
    secrets = secret_values()
    if args.draft:
        return 0 if attempt(today, job, lambda: write_here(job, today, secrets, True)) else 1
    said, ok = office(today), True
    tries = job / 'tries.json'
    tried = json.loads(tries.read_text()) if tries.is_file() else {}
    known = {row['slug'] for row in pieces()}
    for draft in said['drafts']:
        name = str(draft.get('id', ''))
        if not re.fullmatch(r'[A-Za-z0-9_]{5,40}', name) or draft['story'].get('slug') in known or tried.get(name, 0) >= 3:
            continue
        tried[name] = tried.get(name, 0) + 1
        tries.write_text(json.dumps(tried))
        ok = attempt(today, job, lambda: publish_draft(draft, job, today, secrets)) and ok
    mine = [row for row in history() if row.get('date') == today]
    if said['state'] == 'nothing' and not published(today) and not (mine and mine[-1]['result'] == 'no news'):
        attempt(today, job, lambda: quiet(said.get('nothing') or 'the office found nothing for our readers'))
    # Nobody in the office could write, its draft keeps failing, or a topic was set by hand: write here, three times a day at most.
    by_hand = (REPO / f'editorial/{today}.md').is_file()
    stuck = said['drafts'] and all(tried.get(str(d.get('id')), 0) >= 3 for d in said['drafts'])
    if (said['state'] == 'open' or stuck or by_hand) and now().hour >= (6 if by_hand else 8) and not published(today):
        if tried.get('here', 0) < 3 and time.time() - tried.get('here_at', 0) > 3 * 3600 and not (mine and mine[-1]['result'] == 'no news'):
            tried.update(here=tried.get('here', 0) + 1, here_at=time.time())
            tries.write_text(json.dumps(tried))
            ok = attempt(today, job, lambda: write_here(job, today, secrets, False)) and ok
    for old in sorted((ROOT / 'jobs').iterdir())[:-14]:
        shutil.rmtree(old, ignore_errors=True)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
