"""python3 -m unittest tools/daily-desk/test_desk.py   (no network, publishes nothing)"""
import datetime as dt, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOM = tempfile.TemporaryDirectory()
os.environ['NEWS_DESK_ROOT'] = ROOM.name
(Path(ROOM.name) / 'repo').mkdir()
sys.path.insert(0, str(Path(__file__).resolve().parent))
import banner, desk

ICONS = {'nvidia', 'suno'}
WISH = {'headline': ['Kling AI', 'Free for a month'], 'accent': 1, 'mood': 'up', 'brands': [{'name': 'Suno'}], 'hero': 'A camera.', 'props': ['A ticket.']}


class Banner(unittest.TestCase):
    def build(self, wish, recent=(), pictures=True):
        with tempfile.TemporaryDirectory() as room:
            story = Path(room) / 'story'
            story.mkdir()
            problems = banner.build(wish, story, ICONS, list(recent), pictures)
            read = lambda p: json.loads(p.read_text()) if p.is_file() else None
            return problems, read(story / 'spec.json'), read(Path(room) / 'spec.fallback.json'), read(Path(room) / 'images.json')

    def test_pictures_and_a_spare_without_them(self):
        problems, spec, spare, images = self.build(WISH, [{'template': 'collage'}, {'template': 'paper'}])
        self.assertEqual(problems, [])
        self.assertNotEqual(spec['template'], 'collage')
        self.assertIn(spec['template'], banner.WITH_HERO)
        self.assertNotIn(spare['template'], ('collage', *banner.WITH_HERO))
        self.assertEqual([c['src'] for c in spec['cutouts']], [i['file'] for i in images])
        self.assertEqual(spec['brands'], [{'name': 'Suno', 'icon': 'suno'}])
        self.assertNotIn('cutouts', spare)

    def test_no_pictures_while_only_checking(self):
        _, spec, spare, images = self.build(WISH, pictures=False)
        self.assertIn(spec['template'], banner.PLAIN)
        self.assertIsNone(images)

    def test_names_every_problem(self):
        problems, spec, *_ = self.build({'headline': ['x' * 30], 'mood': 'angry', 'brands': [{'name': 'Zz', 'site': 'http://127.0.0.1'}], 'stat': {'value': 'many'}})
        self.assertIsNone(spec)
        self.assertEqual(len(problems), 4)

    def test_a_maker_without_a_logo_gets_its_name_in_plain_type(self):
        try:
            from PIL import Image
        except ModuleNotFoundError:
            self.skipTest('Pillow is not installed')
        with tempfile.TemporaryDirectory() as room, mock.patch.object(banner, 'public', lambda url: True), mock.patch.object(banner, 'fetch', side_effect=OSError('403')):
            self.assertEqual(banner.logo('https://example.com', 'Some Very Long Name', Path(room), 'logo-1.png'), ('logo-1.png', 'generated'))
            self.assertEqual(Image.open(Path(room) / 'logo-1.png').size, (400, 400))

    def test_another_product_of_the_maker_does_not_lend_its_icon(self):
        app = lambda name, seller, site: {'trackName': name, 'sellerName': seller, 'sellerUrl': site, 'artworkUrl512': name}
        store = json.dumps({'results': [app('Grok Build', 'X Corp.', 'https://grok.com/build'), app('Grok Bot', 'X Corp.', 'https://x.ai/bot'),
                                        app('Pika - AI Video', 'Pika Labs', 'https://pika.art'), app('Suno', 'Somebody else', 'https://suno.example')]}).encode()
        with mock.patch.object(banner, 'fetch', return_value=(store, '')):
            self.assertEqual(banner.in_store('https://grok.com/product/bot', 'Grok Bot'), ['Grok Bot'])
            self.assertEqual(banner.in_store('https://pika.art', 'Pika AI'), ['Pika - AI Video'])
            self.assertEqual(banner.in_store('https://grok.com', 'Grok'), [])
            self.assertEqual(banner.in_store('https://suno.com', 'Suno'), [])

    def test_never_opens_our_own_machines(self):
        for url in ('https://127.0.0.1/x', 'https://localhost', 'https://169.254.169.254/', 'http://example.com', 'https://[::1]/', 'https://10.0.0.1', 'https://a:b@example.com', 'https://example.com:8788/', 'file:///etc/passwd', ''):
            self.assertFalse(banner.public(url), url)


class Day(unittest.TestCase):
    def setUp(self):
        self.done, self.result, self.live = [], [], []
        def attempt(today, job, work):
            try:
                self.live.append(work())
                self.result.append('published')
            except desk.Quiet:
                self.result.append('no news')
            except desk.Stop:
                self.result.append('failed')
            return self.result[-1] != 'failed'
        def draft(draft, job, today, secrets):
            if draft['story']['slug'] == 'bad':
                raise desk.Stop('bad')
            return draft['story']['slug']
        for name, value in {'attempt': attempt, 'publish_draft': draft, 'write_here': lambda *a: 'own', 'secret_values': lambda: [],
                            'pieces': lambda: [{'slug': s, 'publishedAt': self.day} for s in self.live],
                            'history': lambda: [{'date': self.day, 'result': r} for r in self.result], 'now': lambda: self.at}.items():
            patch = mock.patch.object(desk, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.at = dt.datetime(2027, 1, 1 + len(list(Path(ROOM.name).glob('jobs/*'))), 9, tzinfo=dt.timezone.utc)
        self.day = self.at.strftime('%Y-%m-%d')

    def run_desk(self, state, *slugs, **more):
        said = {'state': state, 'drafts': [{'id': f'nws_{s}', 'story': {'slug': s}, 'banner': {}} for s in slugs], **more}
        with mock.patch.object(desk, 'office', lambda today: said), mock.patch.object(sys, 'argv', ['desk.py']):
            return desk.main()

    def test_publishes_every_finished_piece_once(self):
        self.assertEqual(self.run_desk('ready', 'one', 'two'), 0)
        self.run_desk('ready', 'one', 'two')
        self.assertEqual(self.live, ['one', 'two'])

    def test_one_bad_draft_does_not_stop_the_other_and_is_not_tried_for_ever(self):
        self.assertEqual(self.run_desk('ready', 'bad', 'two'), 1)
        for _ in range(5):
            self.run_desk('ready', 'bad')
        self.assertEqual(self.result, ['failed', 'published', 'failed', 'failed'])

    def test_writes_by_itself_when_a_draft_keeps_failing(self):
        for _ in range(5):
            self.run_desk('ready', 'bad')
        self.assertEqual(self.result, ['failed'] * 3 + ['published'])

    def test_waits_in_silence(self):
        self.assertEqual(self.run_desk('wait'), 0)
        self.assertEqual(self.result, [])

    def test_says_no_news_once_and_still_publishes_later(self):
        self.run_desk('nothing', nothing='x')
        self.run_desk('nothing', nothing='x')
        self.run_desk('ready', 'late')
        self.assertEqual(self.result, ['no news', 'published'])

    def test_writes_by_itself_only_when_nobody_else_could(self):
        self.at = self.at.replace(hour=7)
        self.run_desk('open')
        self.assertEqual(self.live, [])
        self.at = self.at.replace(hour=8)
        self.run_desk('open')
        self.run_desk('open')
        self.assertEqual(self.live, ['own'])


if __name__ == '__main__':
    unittest.main()
