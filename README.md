# linktree-autopilot 🌿🛒

Daily automation for your **Linktree Amazon shop** — the Pinterest-autopilot
pattern applied to your link-in-bio page:

1. **Builds the day's link plan** from `catalog/products.csv` +
   `collections.json` (featured collection rotates every day, products are
   budgeted, social buttons always sit at the bottom).
2. **Syncs the plan to your Linktree** (`linktr.ee/amazonfi`) —
   adds missing buttons and renames changed ones, never deletes.
3. **Publishes the daily promo** to **Instagram** and **Facebook** through the
   official Meta Graph API, with an Amazon Associates disclosure in every post.
4. **Keeps state** on a `linktree-state` branch so GitHub's backup cron slots
   can never double-post.

Everything runs unattended every day at **16:00–16:47 PKT** via GitHub Actions
(3 backup slots, same-day gate), exactly like `pinterest-autopilot`.

---

## Layout

| Path | Purpose |
|---|---|
| `linktree_autopilot.py` | CLI: `--mode plan \| rehearsal \| auto`, rotation, state gate |
| `linktree_plan.py` | Pure logic: catalog + collections → ordered Linktree buttons |
| `amazon_link.py` | ASIN/URL → Associates-tagged Amazon links |
| `social_captions.py` | Instagram (link-in-bio) & Facebook (clickable link) captions |
| `social_publish.py` | Meta Graph API publisher (IG two-step media publish, FB page feed) |
| `linktree_admin.py` | Playwright automation of *your own* Linktree admin (add/rename only) |
| `catalog/products.csv` | Product source of truth (asin or url, collection, status, priority) |
| `collections.json` | Themed collections (title, emoji, Amazon search, hashtags) |
| `config.json` | Non-secret config: handle, tag, social URLs, schedule |
| `.github/workflows/daily.yml` | Daily schedule + state branch + secrets |
| `tests/` | 20 unit tests over all the pure logic |
| `apps-script/linktree_dispatch_1600.gs` | Optional exact-minute dispatcher |

**Manage it from Sheets:** [Linktree Shop — Catalog & Queue](https://docs.google.com/spreadsheets/d/1cIlcO1GuALchT7XkP3agP3t6R4cmwx6z7mQWLKwqA0o/edit)
(Catalog / Collections / Social Queue / Setup tabs — export the Catalog tab to
CSV when you want the repo to pick up new products).

**Your current page:** `amazonfi` today has a single "Website" button
(`link.amazon/B0bOdRosF`). When I followed it, it landed on the **Amazon
homepage** — no product, and no tag visible in the landing URL. The sync
never deletes links, so that button will stay until you archive it by hand in
the Linktree admin; it's worth verifying first whether it carries *your* tag
(a short link that resolves to the homepage with no tag earns nothing).

---

## Quick start (local)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# 1. validate everything — no writes anywhere
.venv/bin/python linktree_autopilot.py --mode rehearsal

# 2. see today's exact plan
.venv/bin/python linktree_autopilot.py --mode plan

# 3. tests
.venv/bin/pytest -q
```

`rehearsal` prints the ordered buttons, runs validation (duplicate URLs,
untagged product links, title limits…), previews both captions and reports
which credentials are still missing. Exit code `2` = plan problem, `0` = ready.

Only `--mode auto` writes anything externally, and it requires credentials.

---

## Daily rotation

* Featured collection = `collections[day-of-year % count]` — **date-based**, so
  every backup cron slot the same day sees the same plan (no double shifts).
* Featured collection's products go right under the ⭐ button
  (`featured_products_per_day`, default 3), then all other collections, then
  remaining products up to `max_products_on_linktree` (default 8), then the
  Pinterest / Instagram / Facebook / TikTok / YouTube buttons.
* State (`state/rotation_state.json`) records `last_completed_date`; the
  schedule's backup slots (16:23, 16:47 PKT) exit green once 16:03 succeeded.

---

## GitHub Actions setup

Push this repo, then **Settings → Secrets and variables → Actions** and add:

| Secret | Required for | Value |
|---|---|---|
| `LINKTREE_EMAIL` | Linktree sync | your Linktree login email |
| `LINKTREE_PASSWORD` | Linktree sync | your Linktree login password |
| `LINKTREE_COOKIES_JSON` | optional | session cookies after first login (auto-saved locally) |
| `LINKTREE_HANDLE` | optional override | defaults to `amazonfi` from `config.json` |
| `AMAZON_AFFILIATE_TAG` | **required for auto** | **your own** Associates tag → `config.json → amazon.tag` (auto mode refuses to run without it) |
| `META_ACCESS_TOKEN` | social publishing | Meta app long-lived token |
| `META_PAGE_ID` | Facebook post | your Facebook Page ID |
| `META_IG_USER_ID` | Instagram post | your Instagram professional account ID |
| `META_GRAPH_VERSION` | optional | Graph API version (default `v21.0`, bump as Meta rotates) |

Then **Actions → `linktree-autopilot daily` → Run workflow**:

* `mode: rehearsal` — safe validation run (recommended first).
* `mode: auto, only: linktree` — first live Linktree sync, watch the artifact.
* `mode: auto` — the real daily run.

### Meta app (one-time)

1. Create an app at developers.facebook.com (Business type) and add the
   **Instagram Graph API** + **Facebook Login** products.
2. Convert your Instagram to a **professional (business/creator)** account
   linked to the Facebook Page.
3. Generate a **long-lived Page access token** with
   `pages_manage_posts`, `instagram_basic`, `instagram_content_publish`,
   `pages_read_engagement`.
4. Put the token + `page_id` + IG user id into the secrets above.

### Linktree notes

Linktree has **no public REST API** — its official programmatic surface is the
OAuth-protected [Linktree MCP server](https://mcp.linktr.ee/docs). This project
instead drives *your own* admin dashboard with Playwright (same approach as the
pinterest tool): it only **adds** missing buttons and **renames** matched ones —
it never deletes, and every action is best-effort with screenshots on error.
Run the first `auto` sync supervised; if Linktree changes its UI, the selectors
in `linktree_admin.py` are localized at the top of the file. Please keep the
run frequency to the daily schedule above.

---

## Adding products

Edit `catalog/products.csv` (or the Catalog tab in the Sheet, then re-export):

```csv
asin,url,title,collection,status,priority,image_url,note
B00006JSUA,,Lodge 10.25-inch Cast Iron Skillet,kitchen,publish,2,,Seasonal anchor
```

* `asin` **or** `url` (a direct Amazon / storefront link also works).
  Frozen short links (`amzn.to`, `a.co`, `link.amazon`) are accepted as `url`
  values too — but their tag is **baked in at creation and can never be
  changed**, so only paste a short link you generated yourself with SiteStripe
  or the Amazon app's "Copy Associates Link".
* `status` = `publish` to go live, anything else keeps it out of the plan.
* `priority` = lower shows first. `image_url` improves Instagram posts — when
  empty, the Linktree OG image is used as the fallback.

Add themed buttons in `collections.json` (id, title, emoji, Amazon `search`
query, hashtags). The daily featured rotation picks them up automatically.

Social follow buttons live in `config.json → social` — fill in your five URLs
(Pinterest / Instagram / Facebook / TikTok / YouTube) and they render at the
bottom of every plan. Empty URL = that button is skipped.

---

## Compliance

* Every generated post ends with **"As an Amazon Associate I earn from
  qualifying purchases."** (edit `disclosure` in `config.json`).
* Product links always carry **your** Associates tag (`config.json → amazon.tag`
  or the `AMAZON_AFFILIATE_TAG` secret). Never paste someone else's tag —
  that routes their commissions to their account, not yours.
* Frozen short links (`amzn.to`, `a.co`, `link.amazon`) are never rewritten:
  their tag is fixed at creation, so verify a short link is *yours* before
  putting it in the catalog.
* Instagram captions keep the CTA as **"link in bio"** (links aren't clickable
  there); Facebook posts include the full `https://linktr.ee/...` URL.

---

## Local auto run

```bash
export LINKTREE_EMAIL=... LINKTREE_PASSWORD=...
export META_ACCESS_TOKEN=... META_PAGE_ID=... META_IG_USER_ID=...
.venv/bin/python linktree_autopilot.py --mode auto            # both channels
.venv/bin/python linktree_autopilot.py --mode auto --only linktree
.venv/bin/python linktree_autopilot.py --mode auto --force    # ignore today's gate
```

First Linktree sync needs a browser: `python -m playwright install --with-deps chromium`.
Exit codes: `0` ok · `2` plan problem · `3` missing/failed credentials.
