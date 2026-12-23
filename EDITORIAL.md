# S3DAT News editorial guide

Read this before every run. It applies to every story, banner and pull request in this repository.

## What we cover

**AI news that a normal person can use** (Sedat's decision, 23 December 2026). One test decides:

> Can an ordinary user or a small company use this, get it, try it or apply for it now?

If the answer is no, it is not our news, however big the name is.

| News | Not news |
| --- | --- |
| A new model, app or feature that people can open today: chat, coding, image, video, music, voice, translation and anything like them | Chip sales, factories, data centres |
| Something free, discounted or unusually cheap, with its end date | Funding, mergers, share prices, appointments |
| Usage limits that go up, go down or are reset; a promotion on a plan | Lawsuits, bills and rules that change nothing for a user today |
| A price or plan change; a tool people use that is closing | Products sold only to large companies, hospitals, banks or governments |
| Early access, credits, grants and programmes that a person or a small company can apply to | Papers, benchmark scores, demos nobody can try, rumours |
| A strong tool from a small or unknown team, from any country | Release notes a user would never notice; huge open weights with no app or cheap API to try them |

"Nvidia sold chips to X" is not our news. "Nvidia opened a video generator, first month free" is. A
tool from an unknown team that people can try today beats a small update from a famous company.

## Cadence

- **Usually one piece a day, and none when nothing passes the test.** A day without a piece is a
  normal day. Never fill it with an analysis, an explainer or a story that fails the test.
- **A second piece on the same day is for a separate offer or novelty that readers would be sorry to
  miss** (Sedat's decision, 23 December 2026). It is its own story, never the same development twice.
- Makima writes. Our office tool asks her at 05:35, 10:35 and 14:35 UTC; each time she may answer
  that there is nothing (new). When she does not take the job in time, a Grok bot writes. Another
  Grok bot, never the writer, compares every fact with the sources and corrects or rejects the text.
- The news desk on our server publishes (`tools/daily-desk/README.md`). It is the only publisher:
  nobody else commits stories to `main`. When nobody in the office could write by 08:00 UTC, it
  writes a piece itself. To set a topic by hand, commit `editorial/YYYY-MM-DD.md` before 06:00 UTC.
- Among the candidates that pass, take the one that gives the most people the most concrete
  benefit. An offer that ends soon goes first.
- Never publish twice about the same development unless something new happened; check the last
  published pieces before choosing.
- Never present an old announcement as new. Put the announcement date in `eventDate`. A `story` is
  at most two days old. The one exception is an offer or an application that is still open: up to
  14 days after its announcement, with an `Ends` fact that carries the full date ("3 January 2027").
- Set `social.priority` honestly.

## What every piece must answer

The reader wants to know whether to do something today. Answer these near the top:

1. What can I do now that I could not do yesterday, or what do I get?
2. Who can use it: which plan, which countries, which devices? Say so when a country list exists.
3. What does it cost, and is there a free way to try it?
4. Where do I get it: the exact page, app or menu?
5. Until when, and what is the catch?

The spec sheet always has a fact labelled `Who can use it` and one labelled `Price`; an offer also
has `Ends`. The builder's note is the action: what to open, press or apply for, and by when.

## Kinds

There are no briefs. `story` is the normal piece.

| Kind | Use it for |
| --- | --- |
| `story` | One thing people can use, get or apply for: what it is, for whom, the price, how it compares with what they use now, how to get it, and a claim check. 450–900 words. |
| `analysis` | The same, when readers have to choose: a new tool against its closest alternatives in a comparison table, with prices and limits, and our read. |
| `explained` | Only for a hand-set topic. Never to fill a day. |

## Sources

- Every fact in the lede, spec sheet and body must be traceable to a source in `sources`.
  Prefer primary sources: the company's post, paper, filing, documentation, release notes,
  court docket. Give each source its `date`.
- Disputes and `versus` stories cite both sides or a neutral record (for example the court
  docket), never only one party's blog.
- Numbers (benchmarks, prices, parameters, funding) come with who measured or claimed them.
- Company claims stay attributed ("Mistral says", "Google reports"); they are not our findings.
- The claim check sorts the key claims: `confirmed` when a primary document shows it (link it),
  `claimed` when only the company says so, `unclear` when it is not established. Put the
  uncertainty there, once, so the prose can speak plainly.

## Writing: the S3DAT voice

We write like a friend who tests these tools for a living and tells you what is worth your time:
plain, specific, numerate, a little dry. English only. The validator rejects copy that breaks the rules below.

1. **Lead with the news.** The lede's first sentence says who did what, and when. The second
   says what the reader gets from it. No scene-setting.
2. **Specific beats general.** Names, versions, dates, prices, limits, counts, with units.
   Not "much faster" but "2.3 times faster on SWE-bench, Google says".
3. **Short sentences.** 15–22 words on average, never 40. One idea per paragraph. Active voice.
4. **Say it once.** Caveats belong in the claim check. Do not hedge every sentence, and do not
   stack "rather than", "not X but Y", "not just" (three at most per story).
5. **No research notes in the copy.** "Checked October 31", "comparison as of" and similar go
   in the sources' dates, never in the text.
6. **No generated-sounding words.** delve, landscape, notably, worth noting, robust, seamless,
   leverage, unlock, crucial, pivotal, game-changer, paves the way, underscores, in today's,
   the future of, moreover, furthermore, in conclusion, and the rest of the list in
   `scripts/validate.py`. No hype, no clickbait, no rhetorical questions.
7. **Headlines** have a concrete subject and an active verb, a number when there is one, at
   most 90 characters, no question, and never "X, but Y". Vary their shape from story to story.
   `title` and the banner headline in `spec.json` say the same thing.
8. **The spec sheet** is what a reader would put in a table: who, what, when, price, limits,
   status. Values are short and exact; at least one is a number.
9. **The body reports; the boxes advise.** Body paragraphs explain what happened and what it
   means. Recommendations ("we would", "teams should") belong in the builder's note and our
   read; the body may carry at most two.
10. **The builder's note** gives an action or a number: "migrate before 1 December", "costs
   about $1,100 a month at 50,000 searches a day", "test it on the target phone". Never generic
   advice such as "teams should evaluate carefully".
11. **Our read** takes a position in one paragraph, says "we", and ends with what would change
    our mind. The site labels it as opinion.
12. **Paraphrase.** Never copy paragraphs from sources. At most one short quote per story, in
    quotation marks, attributed. No invented quotes, people, numbers, dates or links.
13. S3DAT's own products appear only when genuinely relevant, and the link is disclosed.

The social copy in `story.json` (`social`) follows `SOCIAL.md`: read it every run too. On social
media we also say what we think: every post carries a `hook`, our `take` and the `keyFacts`
people save, and about half carry a real `question`.

Before and after:

- Before: "That is a product-design tradeoff, not a universal accuracy ranking; the reported tests
  ran on a Mac, not an iPhone." After: "The creator tested both engines on a Mac. There are no
  iPhone numbers yet."
- Before: "Comparison checked October 31: OpenAI's documentation separates GPTBot from
  OAI-SearchBot." After: "OpenAI already runs two crawlers: GPTBot for training and
  OAI-SearchBot for search."

## Banners

Follow `tools/news-banner-v2/README.md`. Every story gets one banner from engine 2, rendered by
GitHub Actions. The big headline is the only text in it; the real logo, the brand colours and an
illustrated cut-out make the subject clear at a glance. No video models and no stock media. Real
people appear only as clearly illustrated caricatures, never photorealistic. Logos are never
generated.

## Workflow (approved for publishing on 31 October 2026)

Committing a story to `main` publishes it to news.s3dat.com automatically.

1. Research, compare the candidates (see Cadence), pick the best one, verify sources and dates.
   When no candidate passes the test in "What we cover", publish nothing.
2. Write `story.json` and `spec.json` (engine 2), choose a template that differs from the last
   published story, generate the cut-outs (and art for `cinematic`), and if you can, preview with
   `render.mjs --frames` and run `python3 scripts/validate.py --spec-only <folder>`.
3. Set `publishedAt` to the current time in UTC.
4. Commit `story.json`, `spec.json` and the asset files named in `spec.json` to `main` in
   `stories/YYYY/MM/DD/<slug>/`, one commit per story, message `Publish: <title>`. Never commit
   `banner.mp4`, `poster.webp` or sheets: GitHub Actions renders them.
5. Check that the "Publish news stories" run for your commit succeeds and that the story opens at
   `https://news.s3dat.com/stories/<slug>`. If the run fails, read the log, fix and commit again.
   The rendered banner is in the run artifact `banners-<run id>` and on the story page; use it for
   the daily social delivery.
6. Never change or remove someone else's story. Withdrawing a story is Sedat's decision.

## Corrections

If a published fact turns out wrong, open a pull request that fixes the story and adds an entry
to `corrections` with the date and what changed. Never silently rewrite a published story.

## Scene plan for the video (from 2026-11-05)
Every story commit also carries `scene.md` in the story folder, written by the rules in
`SCENES.md`: first the visual concept (one of the twelve in `CONCEPTS.md`, rotated), then the stake, a physical real-world scene already in motion, the cast, one or two
attention ingredients, the logo surface, the banner moment, and for priority 4-5 the four reel
moments. It goes in the same commit as story.json and spec.json. Learn from the `health`
branch's METRICS.md which concepts, scenes and ingredients get watched, and vary them.
