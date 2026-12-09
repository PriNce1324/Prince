# Amazon Affiliate Catalog Builder

Scrapes Amazon.com with delivery ZIP **10001**, collects **50 products per category**, and writes a
ready-to-use **Excel catalog** with:

| Column | Example |
|---|---|
| Category | Electronics |
| Rank | 1 |
| ASIN | B0C1234ABC |
| Product Name | SoundCore Wireless Earbuds… |
| Description | Long description + feature bullets (trimmed) |
| Price | 39.99 (numeric, sortable) |
| Price (as shown) | `$39.99` |
| Currency | USD |
| Rating / Reviews | 4.5 / 1234 |
| Image URL | `https://m.media-amazon.com/images/I/…jpg` |
| Product URL | `https://www.amazon.com/dp/B0C1234ABC` |
| **Affiliate URL** | `https://www.amazon.com/dp/B0C1234ABC?tag=YOURTAG-20&linkCode=ll1…` |
| Scraped At (UTC) | 2026-12-09T15:30:00Z |

The workbook also includes a **Summary** sheet (run stats, per-category counts, warnings) and a
**Categories** sheet. A CSV can be written alongside it with `--csv`.

---

## Quick start

### Windows (cmd / PowerShell)

Double-click **`setup.bat`** once, or run it from a terminal in the project folder:

```bat
C:\Users\you\Downloads\Prince> setup.bat
```

It creates a `.venv`, installs dependencies, and copies `config\config.example.yaml` to `config.yaml`.
Then **open `config.yaml` in Notepad and replace `CHANGE-ME-20` with your Associates tag** (`mytag-20`),
and start the run:

```bat
run.bat -v
```

`run.bat` handles everything: it uses the virtualenv if present, falls back to system Python, and
prints the exit code. Preview the workbook layout first (no scraping, no network):

```bat
run.bat --demo --tag demo-20 --limit 5
```

> **Common Windows mistakes**
> * `'cp' is not recognized` — `cp` is a Linux/macOS command. In cmd use
>   `copy config\config.example.yaml config.yaml` (or just run `setup.bat`, which does it for you). In PowerShell: `copy` works too, or `Copy-Item`.
> * `No module named 'amazon_catalog'` — you ran Python from a folder other than the project root.
>   Either `cd` into the project folder first, or launch through `run.py` / `run.bat`, which work from anywhere:
>   ```bat
>   python C:\Users\you\Downloads\Prince\run.py --demo --tag demo-20
>   ```
> * `python` opens the Microsoft Store — install Python 3.9+ from <https://www.python.org/downloads/>
>   and tick **"Add python.exe to PATH"**.

### macOS / Linux

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config/config.example.yaml config.yaml     # then set affiliate_tag: "yourtag-20"
python run.py -v
```

### Dependencies are mandatory

The scraper needs `beautifulsoup4`, `lxml`, `openpyxl`, `PyYAML` and `requests`. If you skip
installation and run plain `python -m amazon_catalog.cli`, Python raises
`ModuleNotFoundError: No module named 'bs4'`. Either install the requirements into **the same Python
you run**, or simply launch through `run.bat` / `python run.py`:

```bat
python -m pip install -r requirements.txt
```

`run.bat` now self-heals: if `.venv` or its packages are missing it creates/installs them on first
run, so the dependency error cannot occur when you launch through it. And if packages are still
missing, the CLI exits with a readable checklist (exit code 3) instead of a traceback.

That's it — the catalog lands in `output/amazon_catalog_<timestamp>.xlsx`.

**No config file?** Pass the tag directly instead:

```bat
run.bat --tag yourtag-20 --zip 10001 --limit 50
```

**Small live test** — one category, 10 products, before committing to the full run:

```bat
run.bat --tag yourtag-20 --limit 10 --categories Electronics -v
```

---

## How it works

```
CLI ──► config.yaml ──► Fetcher.prime()          open storefront, set ZIP 10001
                           │
                           ▼
                     Search pages  /s?k=<keyword>&page=N
                           │  parse cards: ASIN, title, price, image, rating
                           ▼
                     Product pages /dp/<ASIN>
                           │  parse: title, description, hi-res image, price
                           ▼
                     Product model ──► Excel (Catalog + Summary) + JSON checkpoint
```

* **Politeness:** 1.2 s base delay with jitter, exponential backoff on 4xx/5xx, configurable retries.
* **Concurrency:** product pages are fetched in a small thread pool (default 4) — search pages stay sequential.
* **Resilience:** a captcha/bot wall stops the run cleanly and still exports everything collected so far.
* **Checkpointing:** every finished category is saved to `<output>.state.json`; `--resume` skips completed
  categories and appends new results.

### ZIP 10001

`Fetcher.prime()` opens `https://www.amazon.com/?language=en_US`, grabs Amazon's CSRF token, then posts to
Amazon's location endpoints (`/portal-migration/hz/glow/address-change` and `/gp/delivery/ajax/address-change.html`)
and **verifies** the change by reading the location back from the glow API. The result is reported at the end of
every run:

```
ZIP      : 10001 (confirmed)
```

or, if Amazon declines the change for a signed-out session:

```
ZIP      : 10001 (Amazon rejected the location change (no signed-in session))
```

US list prices are national, so the catalog is still valid; only delivery estimates differ. If you need a hard
confirmation, export cookies from a browser where the ZIP is already set and pass `--cookies cookies.txt`.

---

## Configuration reference

| Key | Default | Notes |
|---|---|---|
| `affiliate_tag` | — | **Required.** Your Associates tracking id (`yourtag-20`) |
| `zip_code` | `10001` | 5-digit US ZIP |
| `products_per_category` | `50` | 1–500 |
| `marketplace` | `www.amazon.com` | Use `www.amazon.co.uk`, `.de`, `.ca`, … with matching currency |
| `currency` | `USD` | Fallback when a price has no symbol |
| `engine` | `requests` | `requests` · `browser` (Playwright) · `auto` |
| `max_pages_per_category` | `8` | Search pages crawled while hunting for 50 products |
| `detail_concurrency` | `4` | Parallel product-page fetches (1–16) |
| `request_delay` | `1.2` | Seconds between requests (jitter added) |
| `timeout` | `25.0` | Per-request timeout |
| `retries` | `3` | Attempts per request |
| `fetch_descriptions` | `true` | `false` = search-page data only (fast, but no descriptions) |
| `description_limit` | `1200` | Max characters saved per description |
| `include_sponsored` | `false` | Sponsored results are skipped by default |
| `sort` | `featured` | `price-asc` · `price-desc` · `rating` · `newest` |
| `user_agent` / `proxy_url` / `cookies_file` | empty | Session customisation |
| `output_path` | auto | Where the `.xlsx` goes |
| `categories` | 20 categories | Strings, or mappings with `name` + `keyword`/`id`/`url` |

### Adding categories

```yaml
categories:
  - name: Coffee Makers            # keyword search (most reliable)
    keyword: "drip coffee maker"

  - name: Electronics              # browse-node id
    id: "172282"

  - name: Best Sellers in Beauty   # explicit URL wins over keyword/id
    url: "https://www.amazon.com/Best-Sellers-Beauty/zgbs/beauty"
```

`--categories Electronics "Pet Supplies"` scrapes just those entries.

### CLI flags

```
--config/-c PATH   --tag TAG        --zip ZIP       --limit N
--categories ...   --output/-o PATH --csv           --engine {requests,browser,auto}
--delay SECONDS    --concurrency N  --no-descriptions --include-sponsored
--sort MODE        --proxy URL      --cookies FILE  --resume
--demo             --init-config    --verbose/-v    --version
```

Exit codes: `0` success · `1` nothing collected or Amazon blocked the run · `2` bad configuration.

---

## Getting your affiliate tag

1. Join **Amazon Associates** (<https://affiliate-program.amazon.com>).
2. Your tracking id appears under *Account settings → Manage tracking IDs* (US ids look like `yourtag-20`).
3. Put it in `config.yaml` as `affiliate_tag`.

Links are generated in the standard Associates format:

```
https://www.amazon.com/dp/<ASIN>?tag=<yourtag-20>&linkCode=ll1&language=en_US&ref_=as_li_ss_tl
```

> **Important:** Amazon's Operating Agreement requires the affiliate tag on every link you publish, and
> Associates links must be added through Amazon's tools. Using the tag directly as above is the standard
> practice for site builders and link generators. Keep your tag out of public repos — `config.yaml` is
> git-ignored for this reason.

---

## Compliance & practical notes

* **This is a public-site scraper, not an official API.** Amazon's Conditions of Use prohibit data mining
  and robots unless permitted; automated access can lead to IP blocks or account actions. Use it only for
  your **own** research and at a respectful rate, and review Amazon's Operating Agreement and the
  conditions for the Amazon Associates program (and any applicable Product Advertising API terms) before
  publishing scraped data at scale.
* **Prices and availability change constantly.** The `Scraped At` column records freshness; re-run before
  publishing if the catalog is more than a day old. Amazon also requires price displays to be current when
  shown to shoppers.
* **Images and descriptions are Amazon's content.** Use image URLs directly (don't re-host) and keep
  descriptions attributed to the product page.
* **Amazon throttles aggressively.** Signs of trouble: empty search pages, `503`s, captchas. Fixes: raise
  `request_delay` (e.g. `--delay 3`), lower `--concurrency`, run at off-peak hours, or switch to
  `--engine browser` for a real-Chromium session. A residential proxy (`--proxy`) helps if your IP is
  flagged.
* **Affiliate link format changes** occasionally. If links stop tracking, check the Associates dashboard's
  link generator and compare with `build_affiliate_url()` in `amazon_catalog/parsing.py`.

---

## Project layout

```
amazon_catalog/
  cli.py        argument parsing, orchestration, exit codes
  config.py     YAML loading + validation (fail fast with clear messages)
  _deps.py      import-time dependency check with a readable checklist
  net.py        requests session, throttling, retries, ZIP priming, bot-wall detection
  parsing.py    search + product page extractors (pure functions, easy to update)
  crawler.py    pagination, detail concurrency, checkpointing, resume
  exporter.py   Excel workbook (Catalog/Summary/Categories) and CSV
  browser.py    optional Playwright engine with real "Deliver to" dialog automation
  engines.py    engine factory (requests | browser | auto)
  demo.py       sample-data generator for previews
config/config.example.yaml   template config with 20 categories
run.py                       launcher that works from any directory
setup.bat / run.bat          Windows one-time setup and runner
scripts/smoke_test.py        end-to-end test against a local mock Amazon server
tests/                       45 pytest tests with saved HTML fixtures
```

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest -q                 # 51 tests, no network
python scripts/smoke_test.py        # full pipeline against a mock server
```

When Amazon changes its markup, save a real page into `tests/fixtures/`, point a test at it, and adjust
`amazon_catalog/parsing.py` until it passes. The selectors live in one file for exactly this reason.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Amazon served a bot wall…` | Wait, then `--delay 3 --concurrency 1`; try `--engine browser` or a proxy |
| `only N of 50 products…` | Raise `max_pages_per_category`, or the keyword has few results (status `partial` is expected for narrow niches) |
| Empty descriptions | Ensure `fetch_descriptions: true`; run with `-vv` to see per-ASIN detail errors |
| ZIP reports "rejected" | US prices are national — catalog is fine. For a hard confirmation, pass `--cookies` from a browser already set to 10001 |
| `'cp' is not recognized` (Windows) | Use `copy config\config.example.yaml config.yaml`, or run `setup.bat` |
| `No module named amazon_catalog` | You're in the wrong folder. Use `run.bat` / `python run.py` (work from anywhere), or `cd` to the project root |
| `No module named 'bs4'` (or `yaml`, `openpyxl`) | Dependencies aren't installed in the Python you're running. Use `run.bat` (auto-installs), or `pip install -r requirements.txt` |
| Playwright error | `pip install -r requirements-browser.txt && playwright install chromium` |
