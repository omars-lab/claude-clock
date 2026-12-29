# Claude drives the setup through the helper, with the person's approval before any save

Decided 2026-12-27 (the owner): "can claude also nudge the companion to redirect the page / work with it to
autonomously set things up", "then ask for final approval to validate before publish". He chose this over
Claude driving Chrome directly (Claude in Chrome) and over guide-only notes, so that it works in his Firefox
and the app's token never reaches Claude.

## What changes

Until now the helper never clicked, typed or saved on developer.lametric.com. From this change it may, but
only in a closed set of ways, written in the helper's own code:

- **Plans live in the helper, not in the note.** A note from the session (kind `plan`) names one plan the
  helper already has, and gives values for that plan's declared inputs. A note can't add a step, name an
  element, or carry a selector.
- **Each step is one named action** from a fixed list: open one of the site's fixed pages, follow a named link
  (the Indicator app card), pick a named tab (Local push), fill a named field, choose a named option.
- **Each target resolves to exactly one element** on the page, or the step stops and reports the counts.
- **Never:** fill a password field, set the app public, press anything that publishes, deletes or opens the
  store, or read a hidden field.
- **Saving is its own step, the gate.** The runner stops, says what will be saved, and waits. Only the
  person's press of "Approve and save" in the panel (a real press: `event.isTrusted`) presses the site's
  Save, and only if the filled fields are unchanged and showing, and the app is still private. No note
  can approve it.
- **One tab, one form.** A plan runs only in the tab where Run was pressed (a marker in that tab's
  sessionStorage), and after it opens the form, only on that form. Another tab or page shows it paused.
- **Only what the person can see.** A field or button that isn't showing is never filled or pressed.
- **The person starts it.** A plan note shows the steps in the panel; nothing runs until the person presses Run.
  Stop ends it at any point.
- **Claude watches each step.** Each step is reported by name (never a value). At the gate, and in a plan's
  `shape` step, the helper also sends the page's structure, so the session sees what the site kept.
- **A plan survives page loads.** Opening a page reloads it, so the plan, its values and the step reached live
  in Tampermonkey's storage, with at most 12 steps and a 15-minute expiry.

## The transport

script-manager's companion carried text notes only (script, kind, text, at most 500 characters). A plan needs
a small structured part, so the companion gets a `plan` kind with a `data` object: at most 10 string values of
at most 200 characters each. script-manager knows nothing about what a plan means; the helper checks the plan
name and its inputs. This lands on the unmerged `script-manager/userscript-companion` branch.

## The first plan: `indicator_app`

From the Indicator app form's shape (sent 2026-12-27):

1. Open the create page (`/applications/create`).
2. Follow the "Indicator app" card's link.
3. Pick "Local push" as the communication type (a tab on the form, not a save).
3b. Press the form's "Next". The form is a wizard (found live, 2026-12-28): the name, description, status and
   Save sit in its second part, hidden until Next. Next only shows that part; it saves nothing.
4. Fill the app name (`name="name"`) and description (`name="description"`).
5. Check the app status is private (`name="status"`); refuse if it would be public.
6. Gate: show the name and description, and wait for "Approve and save".

Afterwards the person installs the app on the clock from the LaMetric phone app (no web step can do that),
then presses "Copy for the clock" and runs `lametric device save-push`.

## Tabs (2026-12-27)

The owner asked whether the helper could switch tabs, then: "claude can tell it what tabs to close ... and
it opens" pages with the Mac's `open`. A userscript can't pick another tab, so each tab acts for itself:

- **Claude opens pages**, with `make userscript-open PAGE=/applications/create` (the open-link skill:
  Firefox, the Personal profile, where Tampermonkey is). The new tab comes to the front. Its `start`
  report proves it loaded.
- **Claude asks; each tab decides.** `list_tabs`, `close_tabs` and `focus_tab` travel as plan notes with
  reserved names (no change to script-manager's companion). The tab that gets the note passes it to
  every helper tab through Tampermonkey's storage (`GM_addValueChangeListener`), because the
  companion's shared "last note seen" number lets a tab between polls miss a note. A tab ignores an ask
  made before it loaded (so a page Claude has just opened is never closed by it) or older than 30 s.
- **Pages are named by their shaped path** (`applications/create`, `applications/#5/#5`), as the
  reports give them: never a URL or an element.
- **Closing is the one thing done without the person's press.** A tab stays open when it is the page
  Claude keeps, holds the plan, or has typing that isn't saved, and says why in its panel. A closed tab
  comes back with Cmd-Shift-T. If the browser refuses (the last tab in a window), the tab reports
  `tab_close_failed` and says so.
- **Order:** close first, read the `tab_closing` / `tab_kept` reports, then open, so the new tab isn't
  closed too.
- **Bringing a tab forward** uses `window.focus()` (`@grant window.focus`). Tampermonkey's page says it
  "brings the window to the front"; whether Firefox also switches to the tab is unproven until the
  first live try.
- A plan left at the gate now expires after 15 minutes like a running one, so a closed or abandoned
  tab can't block the next plan.

## Checked before it is trusted

A made-up page proves the steps and the gate, not that the real site accepts a fill made by a script (some sites
ignore a value set without key events). So the first live run (`fill_name_test`) opens an empty form, fills the name only, waits a moment and sends the shape; Claude checks the
returned shape's `value-len` against what it sent before the full plan runs.

The first live run (2026-12-28) stopped at the fill: "the app name is not showing on the page". The page's shape
showed why: the name field is in the wizard's hidden second part. The visibility check did its job (nothing was
filled into a field the person couldn't see). Both plans now press Next first.
