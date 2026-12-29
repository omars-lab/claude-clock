# claude-clock goes public and gets featured

Status: in progress (2026-12-29). Asked by the owner: carve the clock out into a repo worth
featuring, key-free and public; draw an animation of the clock for the README and the portfolio
card; improve the shared tools for animations, GIFs and "before you show off a repo" checks; make
sure every repo we set up has the gitleaks hooks.

## Goals, and when to stop

Done when all of these hold:

1. A stranger can read the public repo and find no secret, personal email, home path, password
   manager name, the clock's address or real usage numbers, in the files or the history.
2. The README shows the clock working (the animated SVG), says what it is in one line, and gives a
   quick start a stranger can follow.
3. `check-readme.mjs --repo omars-lab/claude-clock` passes (public, licence, description, topics,
   no dead links or broken pictures).
4. CI runs the same gitleaks scan and tests as the git hooks.
5. The portfolio has what it needs to put the animation on a card. Which card the clock replaces
   is the owner's choice.

Anything past these is a backlog line.

## 1. "Carve it out": it already is its own repo

`omars-lab/claude-clock` has been its own repo from the start, separate from the workspace repo.
The real question was whether it can be public. One more split was considered:

| Option | Pros | Cons | Leads to |
|---|---|---|---|
| **Keep the LaMetric client inside claude-clock (chosen)** | One repo to feature, install and test; nothing else uses the client today | The device code (`lametric/device.py`) can't be installed on its own | Split it when a second app needs it |
| Split `lametric/device.py` into its own package | Reusable by other clock apps | Two repos, two releases, for one user | More upkeep now, for no user yet |

## 2. What the audit found

| Check | Result | Fix |
|---|---|---|
| gitleaks over all 106 commits | No secrets | CI now runs it too (`.github/workflows/checks.yml`) |
| Commit authors | 79 of 107 commits carry a personal email | A fresh history (section 3) |
| Pull requests and issues | 30 pull requests; their bodies name the clock's LAN address and the owner, and one first commit shows a real 30-day total | A fresh repo leaves them behind (section 3) |
| Password manager named in code and docs | `lpass` was called directly to keep second copies | `lametric/backup.py`: an optional backup command the person chooses; this Mac's points at the password manager from `~/.config/claude-clock/backup`, outside the repo. Docs say "the password manager" |
| The owner's name | 2 docs and the userscript header | "the owner"; the GitHub handle |
| The clock's address | in 11 test lines | a made-up address |
| Real usage numbers | the preview's data and README | sample numbers (merged in pull request #31) |
| A stranger can run it | `save-key` failed without the password manager's CLI | the backup is optional; tests cover no backup, a backup, a bad path and a failing one |
| `.gitleaks.toml` | still had the setup template's `{{name}}` placeholders | filled in |
| Licence | none | MIT |

## 3. How it goes public

| Option | Pros | Cons | Leads to |
|---|---|---|---|
| **A fresh public repo with one clean commit (recommended)** | No old emails, pull requests or numbers; the same path the workspace repo took; the old repo stays, archived and private | Old pull request links and commit ids don't carry over | Old history readable in `claude-clock-private` |
| Flip this repo to public after rewriting history | Keeps the repo's URL and issues | Every pull request body and diff becomes public, rewritten or not; a force push breaks every worktree | Exposes the clock's address and the owner's notes |
| Flip as it is | One click | Publishes the email on 79 commits and everything above | Not acceptable under the repo's own rule |

`scripts/go-public.sh` does option A. Without `--apply` it builds the copy, scans it with gitleaks,
checks for personal details and that the only author is the noreply address, and changes nothing.
With `--apply` it renames the private repo to `claude-clock-private` and archives it, creates the
public repo, pushes the copy, adds a description and topics, and points the main checkout at it.
The main checkout stays in the same folder, so the clock's background job keeps running.

Left out of the copy: the page-comment threads (the owner's own notes; they stay in the archived
repo). New threads stay on this Mac: `.page-comments/threads/*.jsonl` is ignored and comments are
signed "owner". `--apply` keeps the local thread files through the switch to the new history.

Secrets, three layers: the commit hook (the config-manager plugin's scan, or plain gitleaks in a
clone without the plugin), CI's full-history gitleaks scan, and GitHub's own secret scanning with
push protection, which `--apply` turns on.

The repo shows a fan-made pixel drawing of Anthropic's Claude character, and names LaMetric's
device. The README says it is unofficial and not affiliated with either. A store release would
need the character's owner's permission (GitHub issue #19).

## 4. The drawn clock

`scripts/clock-svg.mjs` draws `docs/media/clock.svg`: the clock's body, its 37 x 8 square pixels,
each icon's frames and the scrolling text, playing a 36-second reel with sample numbers.

- **One home for the art.** It reads the hub preview's own icons (`preview/art.js`) and font
  (`preview/font.js`), so the drawing can't drift from the preview. Timing follows
  `preview/reel.js`.
- **Taller text.** The owner asked for text one pixel taller in the animation. `FONT_TALL` is the
  clock font with a sixth row, used only by the drawing, because the real clock's font is fixed.
- **Works where it is shown.** No script and no outside font, so it plays inside an `<img>` (GitHub
  README, the portfolio card). The first frame is a still, and `prefers-reduced-motion` stops it
  there. 90 KB.
- **Kept current.** `make clock-svg` draws it; `make clock-svg-check` runs before each push and in
  CI and fails when the icons, font or drawing code changed without a new drawing.
- **How it was checked.** Viewed through `<img>` at 900 and 270 px, as frames at fixed times, and
  with reduced motion on.

## 5. The portfolio card

From the portfolio session (2026-12-29):

- A card today is a 32 px icon, a title, one or two sentences and links. It has no picture field,
  so showing the animation needs a small portfolio change.
- Card art: one animated SVG in an `<img>`, readable at about 270 px wide, transparent outside the
  clock, under about 100 KB, first frame a still, reduced motion honoured. `clock.svg` meets all of
  these.
- The file's home is this repo (`docs/media/`). The portfolio keeps its own copy, added only after
  the repo is public, because the portfolio's `public/` goes live on its next deploy.
- The grid holds exactly six cards. Adding the clock means the owner picks one to swap out.

Order: the owner says yes to going public; `scripts/go-public.sh --apply`; the repo passes
`check-readme.mjs --repo`; the owner picks the card to swap; the portfolio change.

## 6. Shared tools (marketplace)

- **Animations and GIFs.** A pixel-animation skill in the public plugin repo
  (`omars-lab/claude-code-plugins`): text grids and a palette to a GIF with a fixed palette and
  transparency, an animated SVG like `clock.svg`, and a contact sheet of frames. It lifts what
  this repo proved (`lametric/art.py`'s GIF writer, `scripts/clock-svg.mjs`) into a general tool.
- **Before you show off a repo.** New checks on the existing `improve-readme` skill rather than a
  second skill: gitleaks in CI, personal emails in the history, pull requests and issues that would
  go public with the repo, homepage and social preview. New checks start as "should", so the
  portfolio's six current cards keep passing.
- **Every repo we set up gets the secret scan in CI.** `config-manager:setup-repo` already adds
  the gitleaks hooks; it also adds the CI job this repo now has. The public plugin repo gets the
  same.
