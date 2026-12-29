// ==UserScript==
// @name         claude-clock: LaMetric developer helper
// @namespace    local.claude-clock
// @author       omars-lab
// @version      __VERSION__
// @description  A panel on developer.lametric.com that learns how the site's pages are built (never their text or values), copies an app's push URL and token to the clipboard when you press Copy, and runs setup steps Claude asks for once you press Run. Only your own press saves anything.
// @match        https://developer.lametric.com/*
// @icon         https://www.google.com/s2/favicons?sz=64&domain=lametric.com
// @updateURL    __INSTALL_URL__
// @downloadURL  __INSTALL_URL__
// @connect      127.0.0.1
// @grant        GM_xmlhttpRequest
// @grant        GM_openInTab
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_setClipboard
// @grant        GM_addValueChangeListener
// @grant        GM_getTab
// @grant        GM_saveTab
// @grant        GM_getTabs
// @grant        window.close
// @grant        window.focus
// @run-at       document-idle
// @noframes
// ==/UserScript==

// Served by script-manager's serve-userscript.mjs (`make userscript`), which fills in the
// version, the links and the two kits below. Reports go only to that server on 127.0.0.1, which
// keeps them in ~/.local/state/claude-clock/userscript (owner-only, outside the repo).
//
// What it sends: `start` (its version), and `shape` reports: the page's structure from the learn
// kit, with LaMetric's own words from SITE_WORDS, numbers as N, and every other text, id, name and
// link part as # and its length. This site shows the device key and each app's access token, so
// the script never sends a value, a text, the page itself or anything a person typed. The server
// refuses a shape line that looks like a key (checkShape in script-manager's reports.mjs).
//
// What it hears: notes from the Claude session (script-manager's companion: `make userscript-note`),
// shown at the top of the panel as text. GM storage keeps the last note seen, so a reload never
// shows one twice.
//
// Copy: on an app's page, when the person presses "Copy for the clock", it reads the push URL and
// the token from the two read-only fields the site shows them in, and puts them on the clipboard
// for `lametric device save-push`. They are never sent to the server, shown in the panel or logged.
//
// Plans (docs/issues/claude-drives-the-setup.md): a `plan` note from the session names a plan in
// PLANS below and gives its inputs. The person presses Run; each step is one named action on one
// named target. It never fills a password, sets an app public, or presses publish or delete. Save
// is the gate: only the person's own press of "Approve and save" presses the site's Save.

(function () {
    'use strict';

    const VERSION = '__VERSION__';
    const SERVER = '__SERVER__';
    const NAME = 'lametric-dev';
    const PANEL_ID = 'claude-clock-lametric-panel';
    const COMPANION_KEY = '__COMPANION_KEY__'; // filled in as it is served; never sent anywhere but the server on 127.0.0.1

    /* __USERSCRIPT_KIT__ */
    /* __USERSCRIPT_LEARN__ */
    /* __USERSCRIPT_COMPANION__ */

    // LaMetric's own words, as the site uses them for menus, headings, labels and buttons. A word
    // not here is sent as x. Add words from what the shapes show; never a name, a key or an id.
    const SITE_WORDS = ('lametric developer developers devices device apps app applications application my new create add edit delete save ' +
        'cancel publish published private public submit next back done copy show hide settings setting account profile sign in out log ' +
        'indicator button notification notifications push poll local url urls access token tokens api key keys communication type types ' +
        'name title description version icon icons frame frames text goal sparkline chart data user users home docs documentation help ' +
        'store market terms privacy contact search filter all none on off yes no ok status online offline wifi ip address model serial ' +
        'firmware os time sky core id ids widget update dev v1 v2 https http 4343 8080 test send preview channel channels category').split(' ');

    // The pages claude-clock must see before it can help, and how to show each one. `open` gives the
    // page's address for the Open button: fixed paths come from the shapes already sent; the others
    // are read from the site's own links at the press (never sent anywhere). null: no Open button.
    const CREATE = '/applications/create';
    const linkByText = (re, root = document) => [...root.querySelectorAll('a[href]')].find((a) => re.test(a.textContent.trim()));
    const VIEWS = [
        { id: 'devices', label: 'Your devices', how: 'Open Devices (the list of your clocks).', open: () => '/user/devices' },
        { id: 'apps', label: 'Your apps', how: 'Open My apps (the list of your apps).',
            open: () => { const a = linkByText(/^my apps$/i); return a ? a.getAttribute('href') : null; } },
        { id: 'new_app', label: 'A new app, before you pick a type', how: 'Press Create, and stop at the choice of app type.', open: () => CREATE },
        { id: 'indicator_form', label: 'The Indicator app form, empty', how: 'Pick Indicator app. Don\'t fill anything in or save.',
            open: () => {
                // On the create page: the link of the card titled "Indicator app". Elsewhere: go there first.
                const h = [...document.querySelectorAll('h3')].find((e) => /^indicator app$/i.test(e.textContent.trim()));
                const a = h && (h.closest('a[href]') || (h.parentElement && h.parentElement.querySelector('a[href]')));
                return a ? a.getAttribute('href') : CREATE;
            } },
        { id: 'app_page', label: 'An app\'s own page', how: 'Open one of your apps, where its push URL and token would show.', open: null },
    ];

    // The address for a view's Open button, only on this site; null when there is none.
    function openUrl(view) {
        const href = view.open && view.open();
        if (!href) { return null; }
        const u = new URL(href, location.origin);
        return u.origin === location.origin ? u : null;
    }

    const el = (tag, style, text) => {
        const n = document.createElement(tag);
        if (style) { n.style.cssText = style; }
        if (text !== undefined) { n.textContent = text; }
        return n;
    };
    const log = (msg, level = 'info') => console[level === 'error' ? 'error' : 'log'](`[${NAME} ${VERSION}] ${msg}`);

    function report(ev, fields) {
        return new Promise((done) => {
            GM_xmlhttpRequest({
                method: 'POST', url: `${SERVER}/report`, timeout: 15000,
                headers: { 'Content-Type': 'application/json' },
                data: JSON.stringify({ ev, version: VERSION, page: UserscriptLearn.pathShape(location.pathname, new Set(SITE_WORDS)).slice(0, 40), fields }),
                onload: (r) => done(r.status === 200 ? { ok: true } : { ok: false, why: `the server answered ${r.status}` }),
                onerror: () => done({ ok: false, why: 'claude-clock\'s server is not running (make userscript)' }),
                ontimeout: () => done({ ok: false, why: 'claude-clock\'s server did not answer' }),
            });
        });
    }

    const shapeNow = () => UserscriptLearn.shape(document.body, {
        words: SITE_WORDS, skip: document.getElementById(PANEL_ID), path: location.pathname, origin: location.origin });

    // ---------- the push URL and token, for the clock ----------

    // The same patterns save-push checks (lametric/device.py PUSH_PATH_RE, PUSH_TOKEN_RE).
    const PUSH_URL_RE = /\/api\/v1\/dev\/widget\/update\/com\.lametric\.[0-9a-f]{8,64}(?:\/\d{1,4})?/;
    const TOKEN_RE = /^[A-Za-z0-9+/=_-]{20,200}$/;
    // Fields a person can see but not edit: where the site shows an app's push URL and token.
    // Hidden fields (the form's own check value) are never read.
    const shownFields = () => [...document.querySelectorAll('input[type="text"], input:not([type]), textarea')]
        .filter((f) => (f.disabled || f.readOnly) && f.value.trim());
    function findPush() {
        const fields = shownFields();
        const urlFields = fields.filter((f) => PUSH_URL_RE.test(f.value));
        const urls = new Set(urlFields.map((f) => f.value.trim()));
        const tokens = new Set(fields.filter((f) => !urlFields.includes(f) && TOKEN_RE.test(f.value.trim())).map((f) => f.value.trim()));
        return { urls: [...urls], tokens: [...tokens] };
    }
    function copyPush() {
        const { urls, tokens } = findPush();
        if (urls.length !== 1 || tokens.length !== 1) {
            // Counts only: the fields' values never leave this page.
            report('copy_refused', { urls: urls.length, tokens: tokens.length });
            return say(urls.length !== 1
                ? `Found ${urls.length} push URLs on this page, not 1. Open your indicator app's own page, with Local push picked.`
                : `Found ${tokens.length} token-like fields on this page, not 1, so I can't tell which is the token. Claude has the counts.`, 'error');
        }
        GM_setClipboard(JSON.stringify({ url: urls[0], token: tokens[0] }), 'text');
        report('push_copied', {});
        say('Copied the push URL and token (not shown). In Terminal run: lametric device save-push. It checks them on the clock, saves them, then clears the clipboard.', 'success');
    }

    // ---------- plans: steps the session asks for, the person starts, and only the person saves ----------

    const PLAN_KEY = `${NAME}:plan`;
    const PLAN_TTL_MS = 15 * 60 * 1000;
    const MAX_STEPS = 12;
    const INPUT_RE = /^[^<>{}\u0000-\u001f]{1,120}$/; // plain words: no markup, no control characters
    const OPEN_PAGES = { create: CREATE };
    const FORBIDDEN_TEXT = /publish|delete|remove|store|public/i;

    // Named targets: each returns the matching elements; a step needs exactly one.
    const byText = (sel, re) => [...document.querySelectorAll(sel)].filter((e) => re.test(e.textContent.trim()));
    const TARGETS = {
        indicator_card: () => byText('h3', /^indicator app$/i)
            .map((h) => h.closest('a[href]') || (h.parentElement && h.parentElement.querySelector('a[href]'))).filter(Boolean),
        local_push_tab: () => byText('a', /^local push$/i),
        // The form is a wizard: the name, description, status and Save show only after Next.
        next_part: () => byText('a, button', /^next$/i),
        app_name: () => [...document.querySelectorAll('input[name="name"]')],
        app_description: () => [...document.querySelectorAll('textarea[name="description"]')],
        app_status: () => [...document.querySelectorAll('select[name="status"]')],
        save: () => byText('a, button, input[type="submit"]', /^save$/i),
    };
    const SAY_TARGET = { indicator_card: 'the Indicator app card', local_push_tab: 'the Local push tab', next_part: 'the form\'s Next button', app_name: 'the app name',
        app_description: 'the description', app_status: 'the app status', save: 'the Save button' };

    // The plans this helper knows. A note picks one by name and gives its inputs; it can't add a step.
    const PLANS = {
        indicator_app: {
            title: 'Set up an Indicator app for the clock',
            inputs: { name: true, description: true },
            steps: [
                { do: 'open', page: 'create' },
                { do: 'follow', target: 'indicator_card' },
                { do: 'tab', target: 'local_push_tab' },
                { do: 'next', target: 'next_part' },
                { do: 'fill', target: 'app_name', input: 'name' },
                { do: 'fill', target: 'app_description', input: 'description' },
                { do: 'private', target: 'app_status' },
                { do: 'gate', target: 'save' },
            ],
        },
        // The first live check: does the site keep a value the helper fills in? Fills the name, then sends the shape.
        fill_name_test: {
            title: 'Test: fill the app name only, then show Claude the page',
            inputs: { name: true },
            steps: [{ do: 'open', page: 'create' }, { do: 'follow', target: 'indicator_card' },
                { do: 'next', target: 'next_part' }, { do: 'fill', target: 'app_name', input: 'name' }, { do: 'shape' }],
        },
    };
    for (const k in PLANS) { if (PLANS[k].steps.length > MAX_STEPS) { throw new Error(`plan ${k} has too many steps`); } }

    function sayStep(s, values) {
        const t = SAY_TARGET[s.target];
        return { open: `Open the ${s.page} page`, follow: `Open ${t}`, tab: `Pick ${t}`, next: `Press ${t} (it moves to the form's second part; it saves nothing)`, fill: `Fill ${t} with "${values[s.input]}"`,
            private: `Check ${t} is private`, gate: 'Stop, and wait for you to approve the save', shape: 'Send Claude the page\'s structure' }[s.do];
    }

    const planState = () => { try { return JSON.parse(GM_getValue(PLAN_KEY, 'null')); } catch (e) { return null; } };
    const savePlan = (s) => GM_setValue(PLAN_KEY, JSON.stringify(s));
    const clearPlan = () => GM_setValue(PLAN_KEY, 'null');

    function refusePlan(reason, extra = {}) {
        report('plan_refused', { reason, ...extra });
        open = true;
        say(`Claude asked for a plan I won't run: ${reason}.`, 'error');
    }

    // A plan note: check the name and every input, then wait for the person's Run.
    function acceptPlan(n) {
        const plan = PLANS[n.text];
        if (!plan) { return refusePlan('unknown plan'); }
        let cur = planState();
        if (cur && Date.now() - cur.at > PLAN_TTL_MS) { clearPlan(); cur = null; }
        if (cur && (cur.status === 'running' || cur.status === 'gate')) { return refusePlan('another plan is still going'); }
        const values = {};
        for (const k of Object.keys(n.data || {})) { if (!plan.inputs[k]) { return refusePlan('an input the plan does not take', { input: k.slice(0, 30) }); } }
        for (const k of Object.keys(plan.inputs)) {
            const v = (n.data || {})[k];
            if (typeof v !== 'string' || !INPUT_RE.test(v.trim())) { return refusePlan('an input is missing or not plain words', { input: k }); }
            values[k] = v.trim();
        }
        savePlan({ plan: n.text, values, step: 0, status: 'ready', at: Date.now(), seq: n.seq });
        report('plan_ready', { plan: n.text });
        open = true;
        render();
    }

    async function waitForOne(target, ms = 10000) {
        const until = Date.now() + ms;
        for (;;) {
            const found = TARGETS[target]();
            if (found.length === 1 || Date.now() > until) { return found; }
            await new Promise((r) => setTimeout(r, 300));
        }
    }

    function setValue(e, value) {
        const proto = e instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : e instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
        Object.getOwnPropertyDescriptor(proto, 'value').set.call(e, value);
        e.dispatchEvent(new Event('input', { bubbles: true }));
        e.dispatchEvent(new Event('change', { bubbles: true }));
    }

    class StepError extends Error {}

    // A plan runs in the tab where the person pressed Run (a marker in this tab's sessionStorage),
    // and after its `follow` step only on the form it opened. Anywhere else it does nothing.
    const TAB_KEY = `${NAME}:run`;
    const samePath = (a, b) => a.replace(/\/$/, '') === b.replace(/\/$/, '');
    function whereRefused(st) {
        if (sessionStorage.getItem(TAB_KEY) !== st.runId) { return 'it is running in another tab'; }
        if (st.formPath && !samePath(location.pathname, st.formPath)) { return 'this is not the form it opened'; }
        return null;
    }
    const visible = (e) => e.offsetParent !== null || e.getClientRects().length > 0;
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

    // One step. Returns { r: 'next' } | { r: 'go', url, formPath? } (the page changes; saved first) | { r: 'gate' }.
    async function doStep(s, values) {
        if (s.do === 'open') {
            const path = OPEN_PAGES[s.page];
            if (samePath(location.pathname, path)) { return { r: 'next' }; }
            return { r: 'go', url: new URL(path, location.origin).href };
        }
        if (s.do === 'shape') {
            await sleep(1500); // let the site react to the fill first, so the shape shows what it kept
            await report('shape', { lines: shapeNow(), view: 'plan' });
            return { r: 'next' };
        }
        const found = await waitForOne(s.target);
        if (found.length !== 1) { throw new StepError(`found ${found.length} of ${SAY_TARGET[s.target]}, not 1`); }
        const e = found[0];
        if (FORBIDDEN_TEXT.test(e.textContent.trim()) && s.do !== 'private') { throw new StepError(`${SAY_TARGET[s.target]} looks like publish or delete`); }
        if (s.do === 'follow') {
            const u = new URL(e.getAttribute('href'), location.origin);
            if (u.origin !== location.origin) { throw new StepError(`${SAY_TARGET[s.target]} leads off this site`); }
            return { r: 'go', url: u.href, formPath: u.pathname };
        }
        if (!visible(e)) { throw new StepError(`${SAY_TARGET[s.target]} is not showing on the page`); }
        if (s.do === 'tab' || s.do === 'next') {
            const href = (e.getAttribute('href') || '').trim();
            const stays = !href || href.startsWith('#') || /^javascript:/i.test(href) || new URL(href, location.href).origin === location.origin;
            if (!stays) { throw new StepError(`${SAY_TARGET[s.target]} leads off this site`); }
            e.click(); // a tab or Next on the form: it shows a part of the form, it saves nothing
            await sleep(s.do === 'next' ? 1000 : 500);
            return { r: 'next' };
        }
        if (s.do === 'fill') {
            if (e.disabled || e.readOnly || e.type === 'password' || e.type === 'hidden') { throw new StepError(`${SAY_TARGET[s.target]} is not a field I may fill`); }
            setValue(e, values[s.input]);
            if (e.value !== values[s.input]) { throw new StepError(`the site did not keep ${SAY_TARGET[s.target]}`); }
            return { r: 'next' };
        }
        if (s.do === 'private') {
            const opt = [...e.options].find((o) => /^private$/i.test(o.textContent.trim()) || /^private$/i.test(o.value));
            if (!opt) { throw new StepError('there is no "private" choice'); }
            setValue(e, opt.value);
            if (!isPrivate(e)) { throw new StepError('the status did not stay private'); }
            return { r: 'next' };
        }
        if (s.do === 'gate') { return { r: 'gate' }; }
        throw new StepError(`unknown step ${s.do}`);
    }
    const isPrivate = (sel) => /^private$/i.test(sel.value) || (sel.selectedIndex >= 0 && /^private$/i.test(sel.options[sel.selectedIndex].textContent.trim()));

    let planBusy = false;
    async function runPlan() {
        if (planBusy) { return; }
        planBusy = true;
        try {
            for (;;) {
                const st = planState();
                if (!st || st.status !== 'running') { return; }
                const refused = whereRefused(st);
                if (refused) { return render(); } // drawPlan says why; nothing runs here
                if (Date.now() - st.at > PLAN_TTL_MS) { clearPlan(); report('plan_stopped', { reason: 'expired' }); return say('The plan ran out of time (15 minutes) and stopped. Nothing was saved.', 'error'); }
                const plan = PLANS[st.plan];
                const s = plan.steps[st.step];
                if (!s) { clearPlan(); report('plan_done', { plan: st.plan }); return say(`Done: ${plan.title}.`, 'success'); }
                render();
                let out;
                try { out = await doStep(s, st.values); } catch (e) {
                    if (!(e instanceof StepError)) { throw e; }
                    clearPlan();
                    report('plan_stopped', { plan: st.plan, step: st.step, action: s.do, reason: e.message.slice(0, 80) });
                    return say(`Stopped at step ${st.step + 1} (${sayStep(s, st.values)}): ${e.message}. Nothing was saved.`, 'error');
                }
                // The person may have pressed Stop while the step waited: then do nothing more.
                const now = planState();
                if (!now || now.status !== 'running' || now.runId !== st.runId || now.step !== st.step) { return render(); }
                report('plan_step', { plan: st.plan, step: st.step, action: s.do });
                if (out.r === 'gate') {
                    savePlan({ ...now, status: 'gate' });
                    await report('shape', { lines: shapeNow(), view: 'plan_gate' });
                    open = true;
                    return render();
                }
                savePlan({ ...now, step: now.step + 1, ...(out.formPath ? { formPath: out.formPath } : {}) });
                if (out.r === 'go') {
                    await sleep(250); // let Tampermonkey keep the step before the page goes
                    location.assign(out.url); // changes this tab's address; nothing on the site is clicked
                    return;
                }
            }
        } finally { planBusy = false; }
    }

    // Run and Approve take only a real press by the person: a script's click is refused.
    function personButton(label, onPress, primary) {
        const b = button(label, () => {}, primary);
        b.addEventListener('click', (e) => {
            if (!e.isTrusted) { say('That press did not come from you, so nothing happened.', 'error'); return; }
            Promise.resolve(onPress()).catch((err) => say(err.message, 'error'));
        }, true);
        return b;
    }

    function startRun(st) {
        const runId = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
        sessionStorage.setItem(TAB_KEY, runId);
        savePlan({ ...st, status: 'running', at: Date.now(), runId, formPath: null });
        report('plan_run', { plan: st.plan });
        return runPlan();
    }

    async function approveSave() {
        const st = planState();
        if (!st || st.status !== 'gate') { return; }
        const refused = whereRefused(st);
        if (refused) { return say(`Not here: ${refused}.`, 'error'); }
        const found = TARGETS.save();
        if (found.length !== 1 || !visible(found[0])) { return say(`Found ${found.length} Save buttons showing, not 1. Press the site's own Save if the form looks right.`, 'error'); }
        for (const [target, input] of [['app_name', 'name'], ['app_description', 'description']]) {
            if (st.values[input] === undefined) { continue; }
            const f = TARGETS[target]();
            const what = SAY_TARGET[target];
            if (f.length !== 1 || f[0].value !== st.values[input]) {
                return say(`${what[0].toUpperCase()}${what.slice(1)} changed since the plan filled it. Check the form, then press the site's own Save.`, 'error');
            }
            if (!visible(f[0])) { return say(`${what[0].toUpperCase()}${what.slice(1)} is not showing, so you can't check it. Show it, or press the site's own Save.`, 'error'); }
        }
        const status = TARGETS.app_status();
        if (status.length === 1 && !isPrivate(status[0])) { return say('The app is no longer set to private, so I won\'t save it.', 'error'); }
        clearPlan();
        sessionStorage.removeItem(TAB_KEY);
        report('plan_saved', { plan: st.plan });
        say('Saved by your press. Next: install the app on the clock from the LaMetric phone app, then press Copy for the clock on its page.', 'success');
        found[0].click(); // the one press on the site's Save, made because the person approved it
    }

    function drawPlan(box) {
        const st = planState();
        if (!st) { return; }
        const plan = PLANS[st.plan];
        if (!plan) { clearPlan(); return; }
        const wrap = el('div', 'margin-bottom:8px;padding:6px 8px;border:1px solid #1e40af;border-radius:6px;background:#eff6ff;');
        wrap.appendChild(el('div', 'font-weight:600;', st.status === 'gate' ? 'Ready to save: please check the form' : `Claude asks to: ${plan.title}`));
        const list = el('ol', 'margin:4px 0 4px 18px;padding:0;');
        plan.steps.forEach((s, i) => {
            const done = i < st.step || (st.status === 'gate' && i <= st.step);
            const li = el('li', done ? 'color:#166534;' : i === st.step && st.status === 'running' ? 'font-weight:600;' : '', `${done ? '✓ ' : ''}${sayStep(s, st.values)}`);
            list.appendChild(li);
        });
        wrap.appendChild(list);
        const refused = st.status !== 'ready' && whereRefused(st);
        if (refused) { wrap.appendChild(el('div', 'color:#b91c1c;', `Paused here: ${refused}. Go back to it, or press Stop.`)); }
        const actions = el('div', 'display:flex;flex-wrap:wrap;gap:4px;');
        if (st.status === 'ready') {
            actions.appendChild(personButton('Run', () => startRun(st), true));
            actions.appendChild(button('Dismiss', () => { clearPlan(); report('plan_stopped', { plan: st.plan, reason: 'dismissed' }); render(); }));
        } else if (st.status === 'gate' && !refused) {
            wrap.appendChild(el('div', 'color:#374151;', 'The form is filled in and set to private. Look it over, then approve. Nothing is saved until you press.'));
            actions.appendChild(personButton('Approve and save', approveSave, true));
            actions.appendChild(button('Stop', () => { clearPlan(); report('plan_stopped', { plan: st.plan, reason: 'stopped_at_gate' }); say('Stopped. Nothing was saved.'); }));
        } else {
            actions.appendChild(button('Stop', () => { clearPlan(); report('plan_stopped', { plan: st.plan, step: st.step, reason: 'stopped' }); say('Stopped. Nothing was saved.'); }));
        }
        wrap.appendChild(actions);
        box.appendChild(wrap);
    }

    // ---------- the panel ----------

    let side; let update; let open = false; let stopWatch = null;
    let message = { text: '', type: 'info' };
    let note = null; // the newest note from the Claude session: { kind, text, at }
    // Which views were sent, and when, kept in Tampermonkey's storage so the ticks survive the
    // page changes the Open buttons make. Only view ids and times: nothing from the site.
    const SENT_KEY = `${NAME}:sent`;
    function sentViews() {
        try { const s = JSON.parse(GM_getValue(SENT_KEY, '{}')); return s && typeof s === 'object' ? s : {}; } catch (e) { return {}; }
    }
    function markSent(id) {
        const s = sentViews();
        s[id] = new Date().toISOString();
        GM_setValue(SENT_KEY, JSON.stringify(s));
    }
    const when = (iso) => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? '' : d.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }); };

    function say(text, type = 'info') { message = { text, type }; render(); }

    function button(label, onClick, primary) {
        const b = el('button', `margin:2px 4px 2px 0;padding:4px 10px;border-radius:6px;cursor:pointer;font:inherit;border:1px solid #4b5563;${primary ? 'background:#1f2937;color:#fff;' : 'background:#fff;color:#111;'}`, label);
        b.type = 'button';
        b.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); Promise.resolve(onClick()).catch((err) => say(err.message, 'error')); });
        return b;
    }

    async function sendView(view) {
        const lines = shapeNow();
        const r = await report('shape', { lines, view: view.id });
        if (!r.ok) { return say(`Not sent: ${r.why}.`, 'error'); }
        markSent(view.id);
        say(`Sent the shape of "${view.label}" (${lines.length} lines, no text or values).`, 'success');
    }

    function watchToggle() {
        if (stopWatch) { stopWatch(); return; }
        let n = 0;
        stopWatch = UserscriptLearn.watch({
            snap: shapeNow,
            send: (lines) => { n++; report('shape', { lines }).then((r) => { if (!r.ok) { say(`Not sent: ${r.why}.`, 'error'); } }); },
            onEnd: (why) => { stopWatch = null; say(`Stopped watching (${why === 'stopped' ? 'you pressed Stop' : why === 'timeout' ? 'three minutes passed' : 'twenty pages sent'}): ${n} page shapes sent.`); },
        });
        say('Watching: each page you open is sent once it stops changing. Up to three minutes.');
    }

    function drawLearn(box) {
        drawPlan(box);
        if (findPush().urls.length) {
            const copy = el('div', 'margin-bottom:8px;padding:6px 8px;border:1px solid #166534;border-radius:6px;background:#f0fdf4;');
            copy.appendChild(el('div', 'font-weight:600;', 'This app has a push URL'));
            copy.appendChild(el('div', 'color:#374151;', 'Copy it and the token for the clock. They go only to your clipboard, never to claude-clock\'s server.'));
            copy.appendChild(button('Copy for the clock', copyPush, true));
            box.appendChild(copy);
        }
        box.appendChild(el('div', 'margin-bottom:6px;', 'Show claude-clock how this site is laid out. Open each page below, then press Send. Only the page\'s structure goes, to this Mac: never its text, your keys or tokens.'));
        const sent = sentViews();
        for (const v of VIEWS) {
            const row = el('div', 'border-top:1px solid #d1d5db;padding:6px 0;');
            const target = v.open ? openUrl(v) : null;
            const here = target && target.pathname.replace(/\/$/, '') === location.pathname.replace(/\/$/, '');
            row.appendChild(el('div', 'font-weight:600;', `${sent[v.id] ? '✓ ' : ''}${v.label}${here ? ' (you are here)' : ''}`));
            row.appendChild(el('div', 'color:#374151;', sent[v.id] ? `Sent ${when(sent[v.id])}. ${v.how}` : v.how));
            const actions = el('div', 'display:flex;flex-wrap:wrap;gap:4px;margin-top:2px;');
            actions.appendChild(button(sent[v.id] ? 'Send again' : 'Send this page', () => sendView(v), !sent[v.id]));
            if (v.open && !here) {
                // Changes this tab's address only: it never clicks anything on the site.
                actions.appendChild(button('Open', () => {
                    const u = openUrl(v);
                    if (!u) { return say(`Can't find the link for "${v.label}" on this page. ${v.how}`, 'error'); }
                    location.assign(u.href);
                }));
            }
            row.appendChild(actions);
            box.appendChild(row);
        }
        const more = el('div', 'border-top:2px solid #4b5563;margin-top:6px;padding-top:6px;');
        more.appendChild(button(stopWatch ? 'Stop watching' : 'Watch while I click around', watchToggle));
        box.appendChild(more);
    }

    function drawTab() {
        side.body.textContent = '';
        if (side.current() === 'update') { side.body.appendChild(update.view()); } else { drawLearn(side.body); }
    }

    function render() {
        let panel = document.getElementById(PANEL_ID);
        if (!panel) { panel = el('div'); panel.id = PANEL_ID; document.body.appendChild(panel); }
        panel.textContent = '';
        if (!open) {
            panel.style.cssText = 'position:fixed;right:12px;bottom:12px;z-index:2147483000;font:12px system-ui,sans-serif;';
            const pill = button('claude-clock' + (note ? ' (note from Claude)' : update.state().available ? ' (update available)' : ''), () => { open = true; render(); }, true);
            pill.style.borderRadius = '16px';
            panel.appendChild(pill);
            return;
        }
        panel.style.cssText = 'position:fixed;right:12px;bottom:12px;z-index:2147483000;width:min(440px,calc(100vw - 24px));box-sizing:border-box;max-height:80vh;' +
            'display:flex;flex-direction:column;background:#f9fafb;color:#111;border:1px solid #4b5563;border-radius:8px;padding:10px;' +
            'box-shadow:0 4px 16px rgba(0,0,0,.25);font:12px/1.4 system-ui,sans-serif;';
        const head = el('div', 'display:flex;justify-content:space-between;align-items:center;flex:none;');
        head.appendChild(el('div', 'font-weight:600;font-size:13px;', 'claude-clock'));
        head.appendChild(button('Hide', () => { open = false; render(); }));
        panel.appendChild(head);
        if (note) {
            const tone = { ask: ['#eff6ff', '#1e40af', 'Claude asks'], done: ['#f0fdf4', '#166534', 'Claude'], error: ['#fef2f2', '#b91c1c', 'Claude'], info: ['#f3f4f6', '#1f2937', 'Claude'] }[note.kind] || ['#f3f4f6', '#1f2937', 'Claude'];
            const box = el('div', `margin:6px 0 2px;padding:6px 8px;border-radius:6px;flex:none;background:${tone[0]};color:${tone[1]};`);
            box.setAttribute('role', 'status');
            box.appendChild(el('span', 'font-weight:600;', `${tone[2]}: `));
            box.appendChild(el('span', '', note.text)); // textContent: a note is text, never markup
            box.appendChild(button('OK', () => { note = null; render(); }));
            panel.appendChild(box);
        }
        const msg = el('div', 'margin:4px 0 6px;min-height:16px;flex:none;', message.text);
        msg.setAttribute('role', 'status');
        msg.style.color = message.type === 'error' ? '#b91c1c' : message.type === 'success' ? '#166534' : '#1f2937';
        panel.appendChild(msg);
        const sent = sentViews();
        const left = VIEWS.filter((v) => !sent[v.id]).length;
        side.setBadge('learn', left ? `${left} to show` : '');
        side.mount(panel);
        drawTab();
    }

    // ---------------------------------------------------------------- tabs
    // Claude can list the helper's tabs, ask them to close, or bring one to the front
    // (docs/issues/claude-drives-the-setup.md, "Tabs"). It names a kind of page (its shaped path, as in
    // the reports), never a URL or an element. Claude opens pages itself, with the Mac's `open`.
    // Closing is the one thing the helper does without the person's press, so a tab stays open when
    // it holds the plan or has typing that isn't saved; a closed tab comes back with Cmd-Shift-T.
    const TAB_COMMANDS = ['list_tabs', 'close_tabs', 'focus_tab'];
    const TAB_ASK_KEY = `${NAME}:tab-ask`;
    const TAB_ASK_TTL_MS = 30 * 1000;
    const PAGE_RE = /^[a-z0-9_#/-]{0,40}$/;
    const LOADED_AT = Date.now(); // an ask made before this page loaded is not for it (Claude may have just opened it)
    const tabId = (() => {
        let id = sessionStorage.getItem(`${NAME}:tab`);
        if (!id) { id = Math.random().toString(36).slice(2, 10); sessionStorage.setItem(`${NAME}:tab`, id); }
        return id;
    })();
    const pageShape = () => UserscriptLearn.pathShape(location.pathname, new Set(SITE_WORDS)).slice(0, 40);

    // Typing on the site's own form that isn't saved yet (the panel's own fields don't count).
    function hasUnsavedTyping() {
        const panel = document.getElementById(PANEL_ID);
        for (const e of document.querySelectorAll('input, textarea, select')) {
            if (panel && panel.contains(e)) { continue; }
            if (e.tagName === 'SELECT') {
                if ([...e.options].some((o) => o.selected !== o.defaultSelected)) { return true; }
            } else if (e.type === 'checkbox' || e.type === 'radio') {
                if (e.checked !== e.defaultChecked) { return true; }
            } else if (!['hidden', 'submit', 'button', 'file'].includes(e.type) && e.value !== e.defaultValue) {
                return true;
            }
        }
        return false;
    }

    function holdsPlan() {
        const st = planState();
        return !!(st && (st.status === 'running' || st.status === 'gate') && sessionStorage.getItem(TAB_KEY) === st.runId);
    }

    // One ask reaches every tab: the tab that got Claude's note puts it in Tampermonkey's storage,
    // and each tab (that one too) acts on it once.
    function passTabAsk(n) {
        const page = String((n.data || {}).page || '');
        if (!PAGE_RE.test(page)) { return report('tab_refused', { reason: 'page is not a shaped path', tab: tabId }); }
        GM_setValue(TAB_ASK_KEY, { cmd: n.text, page, id: n.seq, at: Date.now() });
    }

    async function onTabAsk(ask) {
        if (!ask || !TAB_COMMANDS.includes(ask.cmd) || ask.at < LOADED_AT || Date.now() - ask.at > TAB_ASK_TTL_MS) { return; }
        if (sessionStorage.getItem(`${NAME}:tab-ask-done`) === String(ask.id)) { return; }
        sessionStorage.setItem(`${NAME}:tab-ask-done`, String(ask.id));
        const here = pageShape();
        if (ask.cmd === 'list_tabs') {
            return report('tab_here', { tab: tabId, here, plan: holdsPlan() ? 'yes' : 'no', typing: hasUnsavedTyping() ? 'yes' : 'no' });
        }
        if (ask.cmd === 'focus_tab') {
            if (here !== ask.page) { return; }
            window.focus();
            return report('tab_focus_tried', { tab: tabId, here });
        }
        // close_tabs: every tab but the kept kind of page.
        if (ask.page && here === ask.page) { return report('tab_kept', { tab: tabId, here, reason: 'the page Claude keeps' }); }
        if (holdsPlan()) { open = true; say('Claude asked to close tabs. This one holds the plan, so it stays.', 'info'); return report('tab_kept', { tab: tabId, here, reason: 'holds the plan' }); }
        if (hasUnsavedTyping()) { open = true; say('Claude asked to close tabs. This one has typing that isn\'t saved, so it stays.', 'info'); return report('tab_kept', { tab: tabId, here, reason: 'unsaved typing' }); }
        await report('tab_closing', { tab: tabId, here });
        window.close();
        setTimeout(() => {
            open = true;
            say('Claude asked to close this tab, but the browser kept it open (it may be the last tab in its window). Close it yourself if you like.', 'error');
            report('tab_close_failed', { tab: tabId, here });
        }, 800);
    }

    function listenForTabAsks() {
        try { GM_saveTab({ tab: tabId, here: pageShape() }); } catch (e) { log(`GM_saveTab: ${e.message}`, 'error'); }
        GM_addValueChangeListener(TAB_ASK_KEY, (key, before, ask) => { onTabAsk(ask); });
    }

    function main() {
        if (typeof UserscriptKit === 'undefined' || typeof UserscriptLearn === 'undefined' || typeof UserscriptCompanion === 'undefined') {
            log('served without the kits: start it with make userscript, then install again', 'error');
            return;
        }
        if (document.documentElement.hasAttribute('data-claude-clock')) { return; } // one copy per page
        document.documentElement.setAttribute('data-claude-clock', VERSION);
        side = UserscriptKit.createSidebar({ id: PANEL_ID, tabs: [
            { id: 'learn', label: 'Learn', icon: 'learn' },
            { id: 'update', label: 'Update', icon: 'refresh' }] });
        side.root.style.flex = '1';
        side.root.style.minHeight = '0';
        side.body.style.overflow = 'auto';
        side.onShow(() => drawTab());
        // GM_openInTab, not a link on this site: the server refuses requests that come from another site.
        update = UserscriptKit.createUpdate({ current: VERSION, installUrl: `${SERVER}/${NAME}.user.js`,
            open: (url) => GM_openInTab(url, { active: true, setParent: false }),
            onChange: (u) => { side.setBadge('update', u.available ? 'New version available' : ''); render(); } });
        GM_xmlhttpRequest({ method: 'GET', url: `${SERVER}/${NAME}.version.json`, timeout: 10000,
            onload: (r) => { if (r.status === 200) { update.seen(JSON.parse(r.responseText).version); } } });
        render();
        report('start', {}).then((r) => { if (!r.ok) { say(`claude-clock can't hear this page: ${r.why}.`, 'error'); } });
        UserscriptCompanion.listen({ server: SERVER, script: NAME, key: COMPANION_KEY,
            onNote: (n) => {
                if (n.kind === 'plan' && TAB_COMMANDS.includes(n.text)) { return passTabAsk(n); }
                if (n.kind === 'plan') { return acceptPlan(n); }
                note = n; if (n.kind === 'ask' || n.kind === 'error') { open = true; } render();
            },
            onError: (e) => log(`companion: ${e.message}`, 'error') });
        listenForTabAsks();
        // A plan that was running when the page changed carries on here; one at the gate waits for a new press.
        const st = planState();
        if (st && (st.status === 'running' || st.status === 'gate')) { open = true; render(); runPlan(); }
        // The site redraws parts of the page as you move around: put the panel back if it goes.
        setInterval(() => { if (!document.getElementById(PANEL_ID)) { render(); } }, 3000);
    }

    window.addEventListener('error', (event) => {
        if (event.filename && event.filename.includes(NAME)) { log(`unhandled: ${event.message}`, 'error'); event.preventDefault(); }
    });

    try { main(); } catch (e) { log(`start failed: ${e && e.message}`, 'error'); }
})();
