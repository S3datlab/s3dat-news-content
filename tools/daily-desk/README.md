# News desk

Publishes S3DAT News without anyone being awake: usually one piece a day, more when a separate offer
deserves its own, and none on a day when nothing passes the test in `EDITORIAL.md`.

| Who | Does | Can publish |
| --- | --- | --- |
| Makima (editor) | Finds the topic, researches and writes, at 05:35, 10:35 and 14:35 UTC | No |
| Korkut (Grok bot) | Writes when Makima did not take the job within 80 minutes | No |
| Asena, then Umay (Grok bots) | Compare the text with its sources; correct it or reject it | No |
| The desk (this folder, on the Oracle server) | Checks the rules, draws the banner, publishes; writes by itself only when the office could not | Yes, the only one |

The office tool runs on the same server. It never touches this repository. It hands finished drafts
to the desk over a loopback address.

## From draft to page

1. A writer hands in one JSON object: `story` (without the fields that are the same in every story)
   and `banner`, a description of the banner in words.
2. The office asks `checkd.py` (`POST http://127.0.0.1:8791/check`) which rules the draft breaks:
   `scripts/validate.py --spec-only`, every source opens, the labels every piece needs, a logo for
   each brand, no secrets. The writer gets the list back at once and corrects the draft in the same
   session. `checkd.py` never publishes and changes nothing.
3. The checker opens the sources. Its corrections are exact replacements, each with the page that
   proves it, and go through the same rules again.
4. `run.sh` starts every 15 minutes, updates its clone to the newest `main` and starts `desk.py`,
   which asks the office (`NEWS_OFFICE_URL`, set in a drop-in of the service) for the day: `ready`
   with drafts, `wait`, `nothing`, or `open` when nobody could write.
5. For a ready draft, `banner.py` picks the template that was used longest ago, takes the logo from
   simple-icons, `logos/`, the brand's own site or its app (else its name in plain type), and lists
   the pictures. Codex draws them;
   when that fails, an image-free banner is used.
6. `desk.py` (not a model) checks everything once more, commits the story folder and pushes.
   `publish.yml` renders and publishes as before. The desk waits until the page opens.
7. The result goes to `HEALTH.md` and `health.json` on the `health` branch.

On `open` after 08:00 UTC, or with `editorial/YYYY-MM-DD.md` in `main`, the desk writes by itself:
one Codex session writes (`WRITER.md`), a second one checks (`CHECKER.md`), at most three rounds. A
draft from the office that no Grok bot could check goes through the same second session.

`.github/workflows/desk-watch.yml` checks from GitHub at 17:23 UTC and fails (GitHub then e-mails the
owner) when the day has no piece and the desk did not report `no news`, so a dead server is noticed.

## On the server

`~/s3dat-news/` (user `ubuntu`): `repo/` clone with the deploy key, `jobs/<date>/` drafts and logs
of the last 14 days, `state/history.jsonl`. User units: `s3dat-news-desk.timer`, `.service` and
`s3dat-news-check.service`. `install.sh` installs or updates them.

```
systemctl --user list-timers s3dat-news-desk.timer      # next run
systemctl --user status s3dat-news-check                # the rule checker
~/s3dat-news/repo/tools/daily-desk/run.sh --draft        # write a piece here, publish nothing
systemctl --user disable --now s3dat-news-desk.timer     # stop the desk
```
