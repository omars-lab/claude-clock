#!/bin/bash
# go-public: publish claude-clock as a fresh public repo with one clean commit, the way the
# workspace repo went public (docs/design/going-public.md). The owner runs it, once, after
# saying yes. Without --apply it only builds and checks the public copy and changes nothing on
# GitHub or in any checkout.
#
#   scripts/go-public.sh            dry run: build the copy, scan it, show what --apply would do
#   scripts/go-public.sh --apply    rename the private repo to claude-clock-private and archive it,
#                                   create the public omars-lab/claude-clock, push the copy, and
#                                   point the main checkout at it
#
# What the copy leaves out: the git history (its 79 commits carry a personal email, and its pull
# requests name the clock's address) and the page-comment threads (the owner's own notes). Both
# stay readable in the archived private repo, and the threads stay on this Mac, ignored by git.
#
# Never prints a secret. Logs ev= lines with UTC time. Stops at the first failed check.
set -euo pipefail

OWNER=omars-lab
NAME=claude-clock
OLD_NAME=claude-clock-private
MAIN_CHECKOUT="$HOME/Workspace/git/claude-clock"
NOREPLY="12354639+omars-lab@users.noreply.github.com"
DESCRIPTION="A highlight reel of your Claude Code work on a LaMetric TIME pixel clock"
TOPICS="claude-code,lametric,pixel-art,macos,cloudflare-workers"
APPLY=0
[ "${1:-}" = "--apply" ] && APPLY=1

log() { printf '%s pid=%s ev=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$$" "$*"; }
stop() { log "go_public_stopped msg=\"$1\""; exit 1; }

log "go_public_start apply=$APPLY"
cd "$MAIN_CHECKOUT"
git fetch -q origin
[ "$(git rev-parse --abbrev-ref HEAD)" = "main" ] || stop "the main checkout is not on main"

WORK="$(mktemp -d)"
COPY="$WORK/$NAME"
mkdir -p "$COPY"
log "copy_build dir=$COPY"
git archive origin/main | tar -x -C "$COPY"
find "$COPY/.page-comments/threads" -name '*.jsonl' -delete 2>/dev/null || true

log "copy_check_personal"
# Two greps: paths and names of tools match case-sensitively (an API path like /api/v2/users/me
# is not a home folder); the first name matches in any case.
if grep -rIlE 'omar_eid|@yahoo\.|/Users/[a-z]|192\.168\.1\.195|LastPass|lpass ' "$COPY" \
     --exclude-dir=.git --exclude=go-public.sh \
   || grep -rIliE '(^|[^a-z])omar([^a-z]|$)' "$COPY" --exclude-dir=.git --exclude=go-public.sh; then
  stop "the copy still holds a personal detail (files listed above)"
fi

log "copy_commit"
git -C "$COPY" init -q -b main
git -C "$COPY" config user.name "$OWNER"
git -C "$COPY" config user.email "$NOREPLY"
git -C "$COPY" add -A
git -C "$COPY" commit -q -m "claude-clock: first public version

A highlight reel of Claude Code work on a LaMetric TIME pixel clock. Earlier history stays in
the archived private repo."
# The machine-wide git template's gitleaks hook scans that commit; the full scan below checks again.
log "copy_secret_scan"
gitleaks git --redact --no-banner "$COPY" || stop "gitleaks found something in the public copy"
AUTHORS="$(git -C "$COPY" log --format=%ae | sort -u)"
[ "$AUTHORS" = "$NOREPLY" ] || stop "the copy's commit author is not the noreply address"
log "copy_ok files=$(git -C "$COPY" ls-files | wc -l | tr -d ' ') author=noreply"

if [ "$APPLY" = 0 ]; then
  log "dry_run_done copy=$COPY"
  cat <<EOF
Dry run: nothing changed on GitHub or in any checkout. --apply would:
  1. rename github.com/$OWNER/$NAME to $OLD_NAME and archive it (read-only, still private)
  2. create github.com/$OWNER/$NAME as PUBLIC from the copy above, with its description and topics
  3. turn on GitHub secret scanning and push protection for it
  4. point $MAIN_CHECKOUT at it (same folder, so the clock's background job keeps running),
     keeping the comment threads on disk
EOF
  exit 0
fi

log "github_rename from=$NAME to=$OLD_NAME"
gh repo rename "$OLD_NAME" --repo "$OWNER/$NAME" --yes
gh repo archive "$OWNER/$OLD_NAME" --yes
log "github_create name=$NAME visibility=public"
gh repo create "$OWNER/$NAME" --public --description "$DESCRIPTION" --source "$COPY" --remote origin --push
gh repo edit "$OWNER/$NAME" --add-topic "$TOPICS"
# GitHub's own layer on top of gitleaks: secret scanning, and push protection, which refuses a
# push that holds a known token shape.
log "github_secret_scanning name=$NAME"
gh api -X PATCH "repos/$OWNER/$NAME" --silent \
  -f 'security_and_analysis[secret_scanning][status]=enabled' \
  -f 'security_and_analysis[secret_scanning_push_protection][status]=enabled'

log "checkout_repoint dir=$MAIN_CHECKOUT"
# The comment threads are tracked in the old history and not in the new one, so the switch below
# would delete them from disk. Keep a copy and put them back; the new repo ignores them.
THREADS_KEEP="$WORK/threads-keep"
mkdir -p "$THREADS_KEEP"
cp -p .page-comments/threads/*.jsonl "$THREADS_KEEP/" 2>/dev/null || true
log "threads_kept n=$(ls "$THREADS_KEEP" | wc -l | tr -d ' ') dir=$THREADS_KEEP"
git remote rename origin private
# The old URL now names the NEW public repo (the old one was renamed): point "private" at the
# archived repo, or a push meant for it would land in public.
git remote set-url private "git@github.com:$OWNER/$OLD_NAME.git"
[ "$(git remote get-url private)" != "$(git remote get-url origin 2>/dev/null || true)" ] || stop "private and origin name the same repo"
git remote add origin "git@github.com:$OWNER/$NAME.git"
git fetch -q origin
git checkout -q -B main origin/main
cp -p "$THREADS_KEEP"/*.jsonl .page-comments/threads/ 2>/dev/null || true
[ "$(ls .page-comments/threads/*.jsonl 2>/dev/null | wc -l | tr -d ' ')" = "$(ls "$THREADS_KEEP" | wc -l | tr -d ' ')" ] \
  || stop "the comment threads did not all come back: copies are in $THREADS_KEEP"
[ -z "$(git status --porcelain .page-comments/threads)" ] || stop "the comment threads show up as changes: they should be ignored"
git branch -q --set-upstream-to=origin/main main
make -s install-hooks
log "go_public_done url=https://github.com/$OWNER/$NAME"
