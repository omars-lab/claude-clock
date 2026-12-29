# The old indicator app can't take local pushes; use My Data (DIY)

**Date:** 2026-12-28

## What was tried

The plan for the first working version was to push frames from this Mac to the owner's existing
developer indicator app, the one already on the clock, over the home network:

1. On developer.lametric.com, the helper's "Copy for the clock" button copied the app's push URL
   and token. It found exactly one of each.
2. `lametric device save-push` posted one test frame to
   `/api/v1/dev/widget/update/com.lametric.<id>` on the clock with that token.

## What happened

- The clock answered `401 {"errors":[{"message":"Wrong api key"}]}`, both with the copied token in
  `X-Access-Token` and with the device key as Basic auth.
- The app dates from 2021. Its sign-in settings use OAuth2 with a token URL on the Cognito login
  that was retired in December 2026. That domain no longer resolves (a DNS lookup returns nothing).
  The app was built for a different, cloud-side flow and was never set up for local push.
- LaMetric no longer offers Local Push to new indicator apps. It points people to its own
  My Data (DIY) app instead.

## What replaced it

`push_frames` now sends to the My Data (DIY) app when no old push URL is set:

- `POST https://<clock>:4343/api/v2/widget/update/com.lametric.diy.devwidget/<widget id>`
- Basic auth `dev:<device key>`. The key is already in the Keychain and never leaves the home network.
- The widget id is read from `GET /api/v2/device/apps` on each push, so a reinstalled app can't
  leave a stale id that the clock would answer "ok" to while drawing nothing.
- Every frame carries `index`; without it the DIY app shows only the first frame.

Setup is one step on the phone: add **My Data (DIY)** from the LaMetric Market and set it to
**Local Push**. The old path (a push URL plus token) still works for an app that has one.

The old app's OAuth settings and its stale Cognito URL stay as they are. The app is not used, and
deleting it is the owner's call.
