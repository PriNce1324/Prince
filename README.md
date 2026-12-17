# linktree-autopilot 🌿🛒

Daily automation for your **Linktree Amazon shop** — Linktree only, no social
media publishing:

1. **Tops up the catalog** from Amazon Best Sellers (12 departments → up to
   200 rows, deduped by ASIN, capped per run).
2. **Builds the day's button plan** — product-first: ⭐ featured collection →
   up to **25 product buttons** (every one tagged with *your* Associates tag)
   → collection buttons filling the leftover slots → social follow buttons —
   hard-capped at **30 buttons total**.
3. **Syncs the plan to `linktr.ee/amazonfi`** — adds missing buttons and
   renames changed ones, never deletes.
4. **Keeps state** on a `linktree-state` branch so GitHub's backup cron slots
   can never double-sync.

Runs unattended every day at **16:00–16:47 PKT** via GitHub Actions
(3 backup slots, same-day gate), like `pinterest-autopilot`.

> **No publishing:** this project deliberately does NOT post to Instagram,
> Facebook, or anywhere else. (A previous version did; it was removed.)

---

## Layout

| Path | Purpose |
|---|---|
| `linktree_autopilot.py` | CLI: `--mode plan \| rehearsal \| import \| auto`, rotation, state gate |
| `linktree_plan.py` | Pure logic: catalog + collections → ordered, capped Linktree buttons |
| `amazon_import.py` | Best Sellers → catalog importer (Playwright, challenge-aware) |
| `amazon_link.py` | ASIN/URL → Associates-tagged Amazon links (frozen short links untouched) |
| `linktree_admin.py` | Playwright automation of *your own* Linktree admin (add/rename only) |
| `bestsellers.json` | 12 Best Sellers departments mapped to Linktree collections |
| `catalog/products.csv` | Product source of truth (manual rows + auto-imported rows) |
| `collections.json` | Themed collections (title, emoji, Amazon search, hashtags) |
| `config.json` | Non-secret config: handle, tag, budgets, import limits |
| `.github/workflows/daily.yml` | Daily schedule + state branch + secrets |
| `tests/` | 26 unit tests over all the pure logic |

**Manage it from Sheets:** [Linktree Shop — Catalog & Queue](https://docs.google.com/spreadsheets/d/1cIlcO1GuALchT7XkP3agP3t6R4cmwx6z7mQWLKwqA0o/edit)
(Catalog / Collections / Setup tabs — export the Catalog tab to CSV when you
want the repo to pick up new products).

---

## Quick start (local)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# 1. validate everything — no writes anywhere, no network needed
.venv/bin/python linktree_autopilot.py --mode rehearsal

# 2. see today's exact plan
.venv/bin/python linktree_autopilot.py --mode plan

# 3. top up the catalog from Best Sellers (needs a browser + network)
.venv/bin/python linktree_autopilot.py --mode import

# 4. tests
.venv/bin/pytest -q
```

Exit codes: `0` ok · `2` plan/import/sync problem · `3` missing credentials.

---

## The 30-button budget (product-first)

```
1  ⭐ featured collection of the day     (rotates daily, date-based)
25 product buttons max                  featured collection's picks first,
                                         then round-robin across collections
N  collection buttons                   fill whatever slots are left
                                         (rotated daily — a changing slice)
0-5 social follow buttons               only if URLs are set in config.json
── total hard cap: 30 (schedule.max_total_buttons)
```

* Products **always** win slots over collections; collections win over socials
  (social slots are reserved when URLs exist).
* Every Amazon button carries `tag=topreview0a3e-20` (your
  `config.json → amazon.tag`). Auto mode refuses to run without a tag.
* Rotation is date-based (`day-of-year % count`), so backup cron slots the
  same day always see the same plan — nothing double-shifts.
* State (`state/rotation_state.json`) records `last_completed_date`; the
  16:23 / 16:47 PKT backup slots exit green once 16:03 succeeded.

---

## The Best Sellers importer

`bestsellers.json` maps 12 Amazon Best Sellers departments to your
collections (Home & Kitchen → living-room, Kitchen & Dining → kitchen,
Tools → tools, Beauty → beauty, Sports/Patio → outdoor, Toys → games,
Electronics/Computers/Office → tech, Health → fitness, Appliances → kitchen).

Per auto run (`--mode auto`, skip with `--no-import`):

* top **8** products per department (`import.limit_per_category`)
* appended as `status=publish, priority=50` — your manual rows (priority ≤ 8)
  always outrank imported ones
* ASINs already in the catalog are never re-imported
* catalog hard-stops at **200 rows** (`import.max_catalog_rows`)
* an Amazon robot-check page skips that department with a warning instead of
  importing garbage — the existing catalog still syncs

To see the result: `--mode import` (prints per-department counts, writes
`runs/import-latest.json`).

---

## GitHub Actions setup

Push this repo, then **Settings → Secrets and variables → Actions** and add:

| Secret | Required for | Value |
|---|---|---|
| `LINKTREE_EMAIL` | sync | your Linktree login email |
| `LINKTREE_PASSWORD` | sync | your Linktree login password |
| `LINKTREE_COOKIES_JSON` | optional | session cookies — Playwright JSON **or** Netscape `cookies.txt` (browser-extension export of one manual login; seeds CI past the login bot challenge) |
| `LINKTREE_HANDLE` | optional override | defaults to `amazonfi` from `config.json` |
| `AMAZON_AFFILIATE_TAG` | optional override | defaults to `topreview0a3e-20` |

That's the complete list — **no Meta/Facebook/Instagram secrets exist anymore.**

Then **Actions → `linktree-autopilot daily` → Run workflow**:

* `mode: rehearsal` — safe validation run (recommended first; needs no secrets)
* `mode: import` — only top up the catalog
* `mode: auto` — the real daily run: import + sync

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

## Adding products manually

Edit `catalog/products.csv` (or the Catalog tab in the Sheet, then re-export):

```csv
asin,url,title,collection,status,priority,image_url,note
B00006JSUA,,Lodge 10.25-inch Cast Iron Skillet,kitchen,publish,2,,Seasonal anchor
```

* `asin` **or** `url`. Frozen short links (`amzn.to`, `a.co`, `link.amazon`)
  are accepted as `url` — their tag is **baked in at creation and can never
  be changed**, so only paste a short link you generated yourself.
* `status` = `publish` to go live; anything else keeps it out of the plan.
* `priority` = lower shows first (imported rows are 50).

Social follow buttons: `config.json → social` — fill a URL and that button
appears at the bottom of every plan (empty URL = skipped).

---

## Compliance

* Put your Associates disclosure in the **Linktree bio itself**, e.g.
  *"As an Amazon Associate I earn from qualifying purchases."* — the profile
  is the site your links live on.
* Product links always carry **your** Associates tag. Never paste someone
  else's — that routes their commissions to their account.
* Frozen short links are never rewritten; verify a short link is *yours*
  before putting it in the catalog.

---

## Local auto run

```bash
export LINKTREE_EMAIL=... LINKTREE_PASSWORD=...
.venv/bin/python linktree_autopilot.py --mode auto            # import + sync
.venv/bin/python linktree_autopilot.py --mode auto --no-import
.venv/bin/python linktree_autopilot.py --mode auto --force    # ignore today's gate
```

First run needs a browser: `python -m playwright install --with-deps chromium`.
