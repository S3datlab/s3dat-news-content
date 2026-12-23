# Daily news desk

Publishes one S3DAT News piece a day without anyone being awake. Set up on 23 December 2026, after
the site had stood still since 17 November: the only writer then worked from a cloud computer that
had lost its GitHub sign-in.

| Who | Does | Can publish |
| --- | --- | --- |
| The desk (Oracle server, Codex) | Researches, writes, checks and publishes the day's piece | Yes, the only one |
| Makima (editor) | May propose the day's topic in `editorial/YYYY-MM-DD.md`; reviews the piece after it is live | No |
| Asena and the other Grok bots | Send X signals with links to Makima | No |

## A run

1. `run.sh` takes a lock, updates its clone to the newest `main` and starts `desk.py`.
2. If a piece with today's date (UTC) is already in `main`, it stops: never two pieces a day.
3. **Writer** (`WRITER.md`): one Codex session in a throw-away folder. It reads the web through
   Codex's search tool. Its commands have no network and cannot read the sign-in, keys or secrets.
4. **Cut-outs:** made one by one with ChatGPT image generation when the banner needs them. If one
   fails, the writer's image-free banner is used.
5. **Machine checks:** `scripts/validate.py --spec-only`, every source address opens, brand icons
   exist, the template differs from the last one, no secrets, no scripts in SVG files.
6. **Checker** (`CHECKER.md`): a second session that did not write the story opens the sources and
   blocks unsupported facts. The writer gets up to two revisions; then the attempt ends unpublished.
7. `desk.py` (not a model) commits the story folder and pushes. `publish.yml` renders, publishes
   and shares as before. The desk waits until the page opens.
8. The result goes to `HEALTH.md` and `health.json` on the `health` branch.

The timer fires at 06:00 UTC and again at 08:00, 11:00 and 15:00; the later runs do nothing when the
piece is out. `.github/workflows/desk-watch.yml` checks from GitHub at 17:23 UTC and fails (GitHub
then e-mails the owner) when the day has no piece, so a dead server is noticed too.

## On the server

`~/s3dat-news/` (user `ubuntu`): `repo/` clone with the deploy key, `jobs/<date>/` drafts and logs
of the last 14 days, `state/history.jsonl`. Units: `s3dat-news-desk.timer` and `.service` (user).

```
systemctl --user list-timers s3dat-news-desk.timer      # next run
~/s3dat-news/repo/tools/daily-desk/run.sh --draft        # write a piece, publish nothing
~/s3dat-news/repo/tools/daily-desk/run.sh --publish-draft # publish today's kept draft
systemctl --user disable --now s3dat-news-desk.timer     # stop the desk
```
