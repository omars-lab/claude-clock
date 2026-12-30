.DEFAULT_GOAL := help

help: ## List the make targets
	@grep -E '^[a-zA-Z_.-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-16s %s\n", $$1, $$2}'

install-hooks: ## Switch on the committed git hooks in .githooks
	@.claude/hooks/ensure-git-hooks.sh

pre-commit: ## What the pre-commit hook runs: the shared secret scan, then this repo's own checks
	@sh .githooks/secret-scan

pre-push: test worker-test userscript-test clock-svg-check ## What the pre-push hook runs: the Python, Worker and userscript checks, and the drawn clock is current

test: ## Run the unit tests (no network, no clock)
	@uv run --group dev pytest -q

clock-svg: ## Draw the clock playing a sample reel as docs/media/clock.svg (README, project card)
	@node scripts/clock-svg.mjs

clock-svg-check: ## Fail if docs/media/clock.svg is older than the icons, font or drawing code
	@node scripts/clock-svg.mjs --check

worker-test: ## Type-check and test the Cloudflare Worker (Node 22.18+; installs pinned deps if missing)
	@cd worker && ../scripts/node22 sh -c '[ -d node_modules ] || npm ci --silent; npx tsc --noEmit && npm test --silent'

# The developer.lametric.com helper (userscript/lametric-dev.user.js), served by script-manager's
# server so Tampermonkey installs and updates it from a local link. It needs script-manager 1.6.0
# or later (the learn kit and the companion), merged on the marketplace's main on 2026-12-27.
SCRIPT_MANAGER ?= $(HOME)/Workspace/git/oeid-claude-plugin-marketplace/plugins/script-manager
USERSCRIPT_PORT ?= 4793
USERSCRIPT_STATE := $(HOME)/.local/state/claude-clock/userscript
COMPANION := $(SCRIPT_MANAGER)/skills/tampermonkey-develop/scripts/companion.mjs
NEED_COMPANION = @test -f "$(COMPANION)" || { echo "the companion is missing in $(SCRIPT_MANAGER): script-manager 1.6.0 or later is needed; run with SCRIPT_MANAGER=<its plugins/script-manager folder>"; exit 2; }
SITE := https://developer.lametric.com

userscript: ## Serve the developer.lametric.com helper; install once in Firefox from http://127.0.0.1:4793/lametric-dev.user.js
	@test -f "$(SCRIPT_MANAGER)/shared/scripts/userscript-companion.js" || { echo "the companion is missing: script-manager 1.6.0 or later is needed; run with SCRIPT_MANAGER=<its plugins/script-manager folder>"; exit 2; }
	@install -d -m 700 "$(USERSCRIPT_STATE)"
	@scripts/node22 node "$(SCRIPT_MANAGER)/skills/tampermonkey-install/scripts/serve-userscript.mjs" userscript --port $(USERSCRIPT_PORT) --state "$(USERSCRIPT_STATE)"

userscript-shapes: ## The helper's last shape reports (structure only), newest last; N=10 for more
	@scripts/node22 node scripts/userscript-shapes.mjs "$(USERSCRIPT_STATE)" $(or $(N),5)

userscript-note: ## Show a note in the helper's panel: make userscript-note TEXT="..." [KIND=info|ask|done|error]
	@test -n "$(TEXT)" || { echo 'give the words: make userscript-note TEXT="..." [KIND=ask]'; exit 2; }
	$(NEED_COMPANION)
	@scripts/node22 node "$(COMPANION)" note --state "$(USERSCRIPT_STATE)" --port $(USERSCRIPT_PORT) --script lametric-dev --kind $(or $(KIND),info) --text "$(TEXT)"

userscript-plan: ## Ask the helper to run one of its plans (the person presses Run): make userscript-plan PLAN=indicator_app DATA='{"name":"...","description":"..."}'
	@test -n "$(PLAN)" || { echo "give the plan: make userscript-plan PLAN=indicator_app|fill_name_test DATA='{...}'"; exit 2; }
	$(NEED_COMPANION)
	@scripts/node22 node "$(COMPANION)" note --state "$(USERSCRIPT_STATE)" --port $(USERSCRIPT_PORT) --script lametric-dev --kind plan --text "$(PLAN)" --data '$(or $(DATA),{})'

# Tabs (docs/issues/claude-drives-the-setup.md, "Tabs"). PAGE is a page's shaped path as the reports
# give it (applications/create, user/devices, applications/#5/#5), or for userscript-open the site path.
userscript-tabs: ## Ask each helper tab to report where it is (tab_here reports; read them with userscript-wait)
	$(NEED_COMPANION)
	@scripts/node22 node "$(COMPANION)" note --state "$(USERSCRIPT_STATE)" --port $(USERSCRIPT_PORT) --script lametric-dev --kind plan --text list_tabs

userscript-close: ## Ask helper tabs to close, but not KEEP=<shaped path>, one holding the plan, or one with unsaved typing
	$(NEED_COMPANION)
	@scripts/node22 node "$(COMPANION)" note --state "$(USERSCRIPT_STATE)" --port $(USERSCRIPT_PORT) --script lametric-dev --kind plan --text close_tabs --data '{"page":"$(KEEP)"}'

userscript-focus: ## Ask the helper tab on PAGE=<shaped path> to come to the front (window.focus)
	@test -n "$(PAGE)" || { echo "give the page: make userscript-focus PAGE=applications/create"; exit 2; }
	$(NEED_COMPANION)
	@scripts/node22 node "$(COMPANION)" note --state "$(USERSCRIPT_STATE)" --port $(USERSCRIPT_PORT) --script lametric-dev --kind plan --text focus_tab --data '{"page":"$(PAGE)"}'

userscript-open: ## Open a developer.lametric.com page in Firefox (Personal profile, where the helper is): PAGE=/applications/create
	@case "$(PAGE)" in /*) ;; *) echo "give the site path: make userscript-open PAGE=/applications/create"; exit 2;; esac
	@test -x "$(HOME)/.claude/skills/open-link/scripts/open-link.sh" || { echo "the open-link skill is missing: open $(SITE)$(PAGE) in Firefox yourself"; exit 2; }
	@"$(HOME)/.claude/skills/open-link/scripts/open-link.sh" "$(SITE)$(PAGE)"

userscript-wait: ## Wait for the helper's next report (fixed fields only); FROM=<n> from a report number, TIMEOUT=<s>
	$(NEED_COMPANION)
	@scripts/node22 node "$(COMPANION)" wait --state "$(USERSCRIPT_STATE)" $(if $(FROM),--from $(FROM)) --timeout $(or $(TIMEOUT),600)

userscript-test: ## Check the helper's syntax
	@scripts/node22 node --check userscript/lametric-dev.user.js

worker-plan: ## Dry run of the Worker deploy: token, Workers plan, Access, firewall rule, build. Changes nothing
	uv run python scripts/worker-deploy.py plan

worker-apply: ## Deploy the Worker: firewall rule first, then D1, schema and code, then a live check (the owner's yes first)
	uv run python scripts/worker-deploy.py apply

worker-secrets: ## The owner runs this: make this Mac's secret and the clock's poll token; only their hashes go to Cloudflare
	uv run python scripts/worker-deploy.py secrets

pusher-plan: ## Dry run: print the launch agent file the pusher would run under
	python3 scripts/pusher-agent.py

pusher-install: ## Run the pusher in the background (launch agent; starts at log-in, restarts if it stops)
	python3 scripts/pusher-agent.py --apply

pusher-status: ## Is the background pusher running? (pid, last exit code)
	python3 scripts/pusher-agent.py --status

pusher-remove: ## Stop the background pusher and delete its launch agent file
	python3 scripts/pusher-agent.py --remove

# The camera check (docs/design/camera-check.md). It needs OpenCV, so it has its own uv group and
# is not part of `make test` or pre-push. The synthetic set and its scores go in the state folder
# (CLAUDE_CLOCK_STATE/camera/synth), never in the repo.
CAMERA_RUN := uv run --group camera --group dev

camera-synth: ## Make the synthetic set (N=2000 images per mode, SEED=1) in the state folder and score it; fails on a missed target
	@$(CAMERA_RUN) python -m camera.cli synth --n $(or $(N),2000) --seed $(or $(SEED),1)

camera-test: ## The camera unit tests, then the 200-image scoring run (needs the camera group: uv sync --group camera)
	@$(CAMERA_RUN) pytest -q camera/tests
	@$(CAMERA_RUN) python -m camera.cli synth --n 200 --seed 1

camera-diagnose: ## Which finder step missed, on a set camera-synth already made (N, SEED as there)
	@$(CAMERA_RUN) python -m camera.cli diagnose --n $(or $(N),2000) --seed $(or $(SEED),1)

camera-devices: ## The cameras macOS lists, with the name and id to pick one by
	@$(CAMERA_RUN) python -m camera.cli devices

camera-snap: ## A burst of pictures (CAMERA=name or id, N=3, DIM=0..100 dims the clock meanwhile) into the state folder
	@$(CAMERA_RUN) python -m camera.cli snap --n $(or $(N),3) $(if $(CAMERA),--camera "$(CAMERA)") $(if $(DIM),--dim $(DIM))

camera-sweep: ## The dip at several clock brightness levels (LEVELS=5,10,20,40,75 CAMERA= CORNERS= CALIBRATE=1); changes the live clock, then puts it back
	@$(CAMERA_RUN) python -m camera.cli sweep --levels $(or $(LEVELS),5,10,20,40,75) $(if $(CAMERA),--camera "$(CAMERA)") $(if $(CORNERS),--corners $(CORNERS)) $(if $(CALIBRATE),--calibrate)

camera-record: ## A video of SECONDS (CAMERA=name or id) into the state folder
	@$(CAMERA_RUN) python -m camera.cli record --seconds $(or $(SECONDS),$(error SECONDS=<n> is needed)) $(if $(CAMERA),--camera "$(CAMERA)")

camera-split: ## One frame every EVERY seconds (default 0.2) of VIDEO=<file>
	@$(CAMERA_RUN) python -m camera.cli split "$(or $(VIDEO),$(error VIDEO=<file> is needed))" --every-s $(or $(EVERY),0.2)

camera-dip: ## The dip between lit neighbours on a real picture: IMAGE=<file> CORNERS=x1,y1,...,x4,y4
	@$(CAMERA_RUN) python -m camera.cli dip "$(or $(IMAGE),$(error IMAGE=<file> is needed))" --corners "$(or $(CORNERS),$(error CORNERS=x1,y1,x2,y2,x3,y3,x4,y4 is needed))"

camera-clean: ## Delete every picture and video the camera commands kept (camera/captures and camera/debug in the state folder)
	@$(CAMERA_RUN) python -m camera.cli clean

secret-scan: ## Scan the whole git history for secrets
	@command -v gitleaks >/dev/null 2>&1 || { echo "gitleaks is not installed: brew install gitleaks"; exit 1; }
	@gitleaks git --redact --no-banner

.PHONY: clock-svg clock-svg-check help install-hooks pre-commit pre-push pusher-plan pusher-install pusher-status pusher-remove secret-scan test camera-synth camera-test camera-diagnose camera-devices camera-snap camera-sweep camera-record camera-split camera-dip camera-clean userscript userscript-shapes userscript-note userscript-plan userscript-tabs userscript-close userscript-focus userscript-open userscript-wait userscript-test worker-plan worker-apply worker-secrets

# page-comments:begin
.PHONY: comments
comments:  ## Serve the pages with the comment button (development-manager)
	@.page-comments/run serve --root preview --port 8769
# page-comments:end
