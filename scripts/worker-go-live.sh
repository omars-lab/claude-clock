#!/bin/sh
# worker-go-live.sh: every step of putting the claude-clock Worker online that needs the owner,
# in one run. It stops at the first problem, with the fix; run it again after fixing, and the
# steps already done are skipped or repeated harmlessly.
#
#   1. make the Cloudflare tokens in private-site (make tokens-apply; the secret store must be unlocked)
#   2. point this repo's .env at private-site's token file (CF_TOKENS_ENV)
#   3. the dry run (make worker-plan): token, Workers plan, Access app, firewall rule, build
#   4. ask, then deploy (make worker-apply): firewall rule first, then database, schema, Worker
#   5. make this Mac's secret and the clock's poll token (make worker-secrets); the poll URL goes
#      to the clipboard for the My Data app
#
# Usage: scripts/worker-go-live.sh <path of the private-site checkout>
# Never prints a secret: the token values stay in dotenvx files, the Keychain and the backup command.
set -eu

ts() { date -u +%Y-%m-%dT%H:%M:%SZ; }
log() { echo "$(ts) pid=$$ ev=$1${2:+ $2}"; }
stop() { log go_live_stop "step=$1"; echo "STOPPED at step $1: $2" >&2; exit 1; }

REPO=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
SITE=${1:-}
[ -n "$SITE" ] && [ -f "$SITE/infra/tokens/tokens.tf" ] ||
  stop 0 "give the private-site checkout's path, e.g. scripts/worker-go-live.sh ~/<path>/private-site"
TOKENS_ENV="$SITE/infra/tokens/.env"

log step_begin "step=1 what=tokens_apply"
if (cd "$SITE/infra/tokens" && dotenvx get CF_CLOCK_DEPLOY_TOKEN -f .env >/dev/null 2>&1); then
  log step_skip "step=1 why=deploy_token_present"
else
  make -s -C "$SITE" tokens-apply || stop 1 "make tokens-apply failed in private-site (is the secret store unlocked?)"
fi

log step_begin "step=2 what=tokens_env_setting"
cd "$REPO"
dotenvx set CF_TOKENS_ENV "$TOKENS_ENV" -f .env >/dev/null || stop 2 "could not write CF_TOKENS_ENV to .env"

log step_begin "step=3 what=plan"
make -s worker-plan || stop 3 "the dry run found a problem; its message above names the fix"

log step_begin "step=4 what=apply"
printf 'Deploy now? This puts the firewall rule on bytesofpurpose.com and opens https://clock.bytesofpurpose.com [y/N] '
read -r answer
[ "$answer" = "y" ] || stop 4 "not deployed (answer was not y); nothing changed"
make -s worker-apply || stop 4 "the deploy stopped; its message above names the fix"

log step_begin "step=5 what=secrets"
make -s worker-secrets || stop 5 "the secrets step stopped; its message above names the fix"

log go_live_done
echo "Done. Paste the clipboard into the My Data app's poll URL (Poll mode), then start the sender:"
echo "  uv run lametric push --to worker --loop"
