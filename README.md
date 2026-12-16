# AI News Aggregator

A Python project that collects the latest AI news in one place. Every day it will:

1. check a list of YouTube channels and AI blogs (OpenAI, Anthropic and others) for new content;
2. store what it finds in a database;
3. use Claude (Anthropic's AI model) to summarise each item and write a short daily digest, tailored to the topics you care about;
4. email that digest to you, with a link to every original source.

The project is being built step by step. Right now the **YouTube**, **OpenAI** and **Anthropic** scrapers work, and `main.py` runs them all at once and saves the results in a **Postgres database**; the other parts are planned (see [Project status](#project-status)).

---

## How it works

```
Collect  ──►  Store  ──►  Summarise  ──►  Digest  ──►  Email
(YouTube,     (Postgres     (Claude, one      (Claude, ranked     (Gmail,
 blogs)        database)     per article)      by your interests)  once a day)
```

| Step | What happens | Status |
|---|---|---|
| Collect | Find new YouTube videos and blog posts from the last 24 hours | YouTube ✅ · OpenAI ✅ · Anthropic ✅ |
| Store | Save videos and articles in a Postgres database | ✅ |
| Summarise | Write a short summary of each new article | ⬜ planned |
| Digest | Pick the most relevant items and write the daily digest | ⬜ planned |
| Email | Send the digest to your inbox | ⬜ planned |

## Project status

- ✅ **YouTube scraper**: finds recent videos from a list of channels and can fetch their transcripts
- ✅ **Video transcripts**: get the plain-text transcript of any video from its video ID (part of the YouTube scraper)
- ✅ **OpenAI news scraper**: finds recent posts on [openai.com/news](https://openai.com/news) through its RSS feed (title, link, date, description, category)
- ✅ **Article to Markdown**: turn any OpenAI post's web page into Markdown text, with [Docling](https://github.com/docling-project/docling)
- ✅ **Anthropic scraper**: finds recent posts from Anthropic's News, Engineering and Research pages, reading the community RSS feeds and anthropic.com side by side, and their full text as Markdown
- ✅ **Runner**: `uv run python main.py` runs every scraper for the last 24 hours (or `--hours N`), fetches the YouTube transcripts, and saves everything in the database
- ✅ **Database**: Postgres running in Docker, with a table per source and a repository to read and write them
- ⬜ Content step: fetch missing transcripts and article text for stored items, retrying ones that failed
- ⬜ AI agent: summaries and daily digest with Claude
- ⬜ Email delivery
- ⬜ Daily schedule on Render

---

## Requirements

- **Python 3.13**
- **[uv](https://docs.astral.sh/uv/)**, the tool this project uses to manage Python and its packages. Install it with:
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```
- **[Docker Desktop](https://www.docker.com/products/docker-desktop/)**: it runs the Postgres database. Open it before starting the database.

## Getting started

```bash
git clone <this-repo-url>
cd ai-news-aggregator
uv sync
```

`uv sync` creates a virtual environment in `.venv/` and installs every package listed in `pyproject.toml`.

Then set up the database (Docker Desktop must be open):

```bash
# 1. Create your settings file from the example (in the docker/ folder)
cp docker/.env.example docker/.env

# 2. Start Postgres in the background
cd docker && docker compose up -d && cd ..

# 3. Create the tables
uv run python -m app.database.create_tables
```

Step 3 should print `Tables ready in 'ai_news' on localhost:5432: anthropic_articles, openai_articles, youtube_videos`. See [The database](#the-database) for more.

---

## The database

The project stores everything in a **Postgres** database that runs in a Docker container on your own computer. Nothing outside the project is needed.

### Settings

The database's name, user and password live in `docker/.env`, which you create by copying `docker/.env.example`. Both Docker (to create the database) and the app (to connect to it) read that same file, so they always agree. `docker/.env` is in `.gitignore`, so it's never committed.

| Setting | Default |
|---|---|
| `POSTGRES_USER` | `ai_news` |
| `POSTGRES_PASSWORD` | `ai_news_password` |
| `POSTGRES_DB` | `ai_news` |
| `POSTGRES_HOST` | `localhost` |
| `POSTGRES_PORT` | `5432` |

### Starting and stopping

Run these from inside the `docker/` folder:

```bash
docker compose up -d      # start the database in the background
docker compose ps         # check it's running: the status should say "healthy"
docker compose down       # stop it (your data is kept)
docker compose down -v    # stop it AND delete all the data
```

The data is kept in a Docker volume (`ai-news-aggregator_pgdata`), so it survives restarts.

### Tables

One table per source. `uv run python -m app.database.create_tables` creates them; running it again is safe (existing tables are left alone).

| Table | One row per | Duplicates spotted by |
|---|---|---|
| `youtube_videos` | YouTube video | `video_id` |
| `openai_articles` | OpenAI post | `url` |
| `anthropic_articles` | Anthropic post | `url` |

Each table has the same fields as its scraper's model (see the scraper sections below), plus:

| Column | What it holds |
|---|---|
| `id` | A number the database gives each row |
| `content` | The full text: a video's transcript, or an article's Markdown. Empty until it has been fetched |
| `content_attempts` | How many times fetching the content has been tried (for the planned content step) |
| `created_at` | When the row was saved |

**Why `content` can be empty:** saving an item and fetching its full text are two separate steps. Saving is quick and rarely fails. Fetching the text is slow and can fail (YouTube rate limits, captions that aren't ready yet), so a planned content step will fill in the empty ones later and retry failures, up to 3 attempts. For now, YouTube transcripts are fetched during the run, so videos usually arrive with their `content` already filled in.

### Reading and writing from code: the repository

All database access goes through one class, `Repository`, in `app/database/repository.py`:

```python
from app.database.connection import SessionLocal
from app.database.models import OpenAIArticleRecord
from app.database.repository import Repository

with SessionLocal() as session:
    repo = Repository(session)
    recent = repo.list_recent(OpenAIArticleRecord, hours=24)
    for article in recent:
        print(article.title, article.url)
```

| Method | What it does |
|---|---|
| `save_youtube_videos(videos)` | Saves scraped videos; returns how many were new |
| `save_openai_articles(articles)` | Saves scraped OpenAI posts; returns how many were new |
| `save_anthropic_articles(articles)` | Saves scraped Anthropic posts; returns how many were new |
| `get(Table, id)` | One row by its `id` |
| `list_recent(Table, hours)` | Rows published in the last N hours, newest first |
| `list_without_content(Table)` | Rows whose `content` is still empty (and that haven't failed 3 times) |
| `set_content(row, text)` | Saves a row's content and counts the attempt (pass `None` for a failed attempt) |
| `delete(row)` | Deletes a row |

`Table` is one of `YouTubeVideoRecord`, `OpenAIArticleRecord` or `AnthropicArticleRecord` from `app/database/models.py`. The save methods skip items that are already stored, so saving the same item twice is harmless.

### Looking inside the database

To open a SQL prompt inside the container:

```bash
docker exec -it ai-news-postgres psql -U ai_news -d ai_news
```

Then, for example, `SELECT title, published_at FROM openai_articles ORDER BY published_at DESC LIMIT 5;`. Type `\q` to leave.

---

## Usage: running everything at once

`main.py` runs every scraper in one go, saves the results in the database, and lists them. The database must be running and its tables created (see [Getting started](#getting-started)).

```bash
# Everything from the last 24 hours (the default)
uv run python main.py

# A different look-back window, in hours
uv run python main.py --hours 48
```

Example output (shortened):

```
Last 24 hours:
- YouTube   | Google DeepMind | Proving passive 3D quantum memory with Gemini 4 and Lean
  https://www.youtube.com/watch?v=gDcIGyv1BKI
- OpenAI    | How Brex is testing Daybreak to speed up security reviews
  https://openai.com/business/customer-stories/brex-daybreak-security-reviews
- Anthropic | Advancing the Model Hardware Standard with Arm
  https://www.anthropic.com/news/model-hardware-standard-arm

Found: 11 YouTube, 2 OpenAI, 6 Anthropic
New in the database: 11 YouTube, 2 OpenAI, 6 Anthropic
```

"Found" is what the scrapers returned; "New in the database" is how many of those weren't stored yet. Run it twice in a row and the second run shows `New in the database: 0 …`, because everything is already saved.

**Where things are set:**

| What | Where |
|---|---|
| Which YouTube channels to follow | `app/sources.yaml` (see [Adding or removing channels](#adding-or-removing-channels)) |
| OpenAI and Anthropic sources | Fixed inside their scrapers; nothing to set |
| How far back to look | `DEFAULT_HOURS = 24` in `app/runner.py`, or `--hours` for a single run |

If one scraper fails (for example, a site is down), the runner prints `[runner] OpenAI failed: …` and carries on with the others. Each run also downloads the transcript of every new YouTube video (`with_transcripts=True` in `app/runner.py`); a video without one keeps `transcript = None`. To skip transcripts, for example if YouTube is blocking you, set it to `False`. Full article text for OpenAI and Anthropic isn't fetched during a run; the planned content step will fill it in for stored articles, so each article is only fetched once.

From your own code:

```python
from app.runner import run

result = run(hours=24)        # a RunResult (Pydantic model)
result.youtube                # list of ChannelVideo
result.openai                 # list of OpenAIArticle
result.anthropic              # list of AnthropicArticle
result.new                    # how many were new to the database, e.g. {"youtube": 3, "openai": 0, "anthropic": 1}
```

---

## Usage: the YouTube scraper

The scraper reads the list of channels in `app/sources.yaml`, finds each channel's recent videos, and prints them. Run every command from the project's root folder.

```bash
# Videos published in the last 24 hours (the default)
uv run python -m app.scrapers.youtube

# A different look-back window, in hours (168 = 7 days)
uv run python -m app.scrapers.youtube --hours 168

# Also download each video's transcript
uv run python -m app.scrapers.youtube --transcripts

# Print the transcript of one video (see "Getting a video's transcript" below)
uv run python -m app.scrapers.youtube --video 8Goad9DKtM0

# Show all options
uv run python -m app.scrapers.youtube --help
```

Example output:

```
[youtube] @OpenAI (UCXZCJLdBC09xxGZ6gcdrc6A): 2 new video(s)
[youtube] @anthropic-ai (UCrDwWp7EBBv4NwvScIpBDOA): 0 new video(s)
[youtube] @googledeepmind (UCP7jMXSY2xbc3KCAE0MHQ-A): 0 new video(s)

2 video(s) in the last 24 hours

- 2026-12-10 19:07 UTC | OpenAI | You & Dot
  https://www.youtube.com/watch?v=yMjaeaVdmm8
- 2026-12-10 17:00 UTC | OpenAI | Getting started with ChatGPT Space
  https://www.youtube.com/watch?v=2JThQ9PPw7s
```

An empty list is normal: it just means none of the channels posted within the window.

### Adding or removing channels

Edit `app/sources.yaml`. A channel can be written in any of these three ways:

```yaml
youtube:
  - channel: "@OpenAI"                                                    # the channel's handle
  - channel: "https://www.youtube.com/@anthropic-ai"                      # the channel's URL
  - channel: "UCP7jMXSY2xbc3KCAE0MHQ-A"                                   # the channel ID
```

**What's a channel ID?** Every YouTube channel has a permanent ID that starts with `UC` and is 24 characters long. YouTube's RSS feed, which is how the scraper finds new videos, only accepts this ID. You don't need to look it up: the scraper works it out from the handle or the URL.

If a channel can't be found (for example, a typo in the handle), the scraper prints `skipping <channel>: ...` and carries on with the others.

### Using the scraper from your own code

All the YouTube code is in one class, `YouTubeScraper`, in `app/scrapers/youtube.py`:

```python
from app.scrapers.youtube import YouTubeScraper

with YouTubeScraper() as scraper:                     # uses the channels in sources.yaml
    videos = scraper.fetch_recent_videos(hours=24)    # list of ChannelVideo objects
    for video in videos:
        print(video.title, video.url)
```

Use it with `with`, as above, so the network connection is closed when you're done. To use different channels than `sources.yaml`, pass them in: `YouTubeScraper(channels=["@OpenAI"])`.

| Method | What it does |
|---|---|
| `resolve_channel_id(channel)` | Turns a handle or URL into the channel ID |
| `get_latest_videos(channel_id, hours)` | Reads the channel's RSS feed and keeps the videos published within the last N hours |
| `get_transcript(video_id)` | Downloads one video's transcript and returns it as a `Transcript` (see below) |
| `fetch_recent_videos(hours, with_transcripts)` | Runs all of the above for every channel; a channel or transcript that fails is skipped, not fatal |

### The data models

The scraper returns [Pydantic](https://docs.pydantic.dev/) models, so the shape of the data is always clear and checked:

| Model | Fields |
|---|---|
| `ChannelVideo` | `video_id`, `title`, `url`, `channel_id`, `channel_name`, `published_at` (in UTC), `description`, `transcript` |
| `Transcript` | `text`: the whole transcript as plain text, one caption line per line |

A video's `transcript` is `None` unless you asked for transcripts (or that video had none). To turn a model into a plain dictionary, for example before saving it, use `video.model_dump()`.

---

## Usage: getting a video's transcript

The scraper can also fetch the transcript of any single video, as plain text, from its video ID.

**What's a video ID?** It's the 11 characters after `watch?v=` in a video's URL:

```
https://www.youtube.com/watch?v=8Goad9DKtM0   →   8Goad9DKtM0
```

Run it from the project's root folder:

```bash
uv run python -m app.scrapers.youtube --video 8Goad9DKtM0
```

Example output (the first few lines):

```
Decisions API is all about making the best decision
with the highest confidence you can
as quickly as possible.
Take support.
Is this request about billing,
```

### Using it from your own code

```python
from app.scrapers.youtube import YouTubeScraper

with YouTubeScraper() as scraper:
    transcript = scraper.get_transcript("8Goad9DKtM0")   # a Transcript model
print(transcript.text)
```

`get_transcript` uses the [`youtube-transcript-api`](https://pypi.org/project/youtube-transcript-api/) package and fetches the English transcript by default. If a video has no transcript, it raises an error instead of returning text, so your code can decide what to do. Common errors:

| Error | Meaning |
|---|---|
| `TranscriptsDisabled` | The video's owner turned captions off |
| `NoTranscriptFound` | There's no transcript in the requested language |
| `VideoUnavailable` | The ID is wrong, or the video is private or deleted |
| `IpBlocked` / `RequestBlocked` | YouTube is temporarily blocking your requests (see [Known limitations](#known-limitations)) |

---

## Usage: the OpenAI news scraper

This scraper reads OpenAI's news feed, [openai.com/news/rss.xml](https://openai.com/news/rss.xml), and lists the posts published in a time window. It needs no setup.

Run it from the project's root folder:

```bash
# Posts published in the last 24 hours (the default)
uv run python -m app.scrapers.openai

# A different look-back window, in hours (168 = 7 days)
uv run python -m app.scrapers.openai --hours 168
```

Example output:

```
3 article(s) in the last 24 hours

- 2026-12-15 08:00 UTC | - | How Meesho lets AI clear low-risk pull requests
  https://openai.com/business/customer-stories/meesho-code-review-codex
- 2026-12-15 06:00 UTC | Company | AI use is accelerating. So is the gap between companies.
  https://openai.com/index/enterprise-ai-in-2027
```

The second column is the post's category (`Product`, `Company`, …), or `-` when the post has none.

### Using it from your own code

```python
from app.scrapers.openai import OpenAIScraper

articles = OpenAIScraper().get_articles(hours=24)   # list of OpenAIArticle, newest first
for article in articles:
    print(article.title, article.url)
```

Each article is an `OpenAIArticle` (a Pydantic model) with these fields:

| Field | What it holds |
|---|---|
| `title` | The post's title |
| `url` | Link to the post |
| `description` | A one-line summary of the post (not the full text) |
| `published_at` | When it was published, in UTC |
| `category` | `Product`, `Company`, `Research`… or `None` |

### Getting an article's full text as Markdown

The feed only has a one-line description of each post. To get the whole post, the scraper downloads its web page and converts it to Markdown with [Docling](https://github.com/docling-project/docling):

```bash
uv run python -m app.scrapers.openai --url https://openai.com/index/enterprise-ai-in-2027
```

From your own code:

```python
from app.scrapers.openai import OpenAIScraper

scraper = OpenAIScraper()
for article in scraper.get_articles(hours=24):
    markdown = scraper.get_article_markdown(article.url)
    print(markdown[:500])
```

---

## Usage: the Anthropic scraper

Anthropic doesn't publish an official RSS feed, so this scraper reads **two sources side by side** on every run and merges them into one list:

1. **The community feeds** (`feed`) from [github.com/Olshansk/rss-feeds](https://github.com/Olshansk/rss-feeds), a project that regenerates RSS feeds from anthropic.com.
2. **The website itself** (`website`): the scraper reads the three anthropic.com pages directly.

| Category | Feed | Web page |
|---|---|---|
| `News` | [feed_anthropic_news.xml](https://github.com/Olshansk/rss-feeds/blob/main/feeds/feed_anthropic_news.xml) | [anthropic.com/news](https://www.anthropic.com/news) |
| `Engineering` | [feed_anthropic_engineering.xml](https://github.com/Olshansk/rss-feeds/blob/main/feeds/feed_anthropic_engineering.xml) | [anthropic.com/engineering](https://www.anthropic.com/engineering) |
| `Research` | [feed_anthropic_research.xml](https://github.com/Olshansk/rss-feeds/blob/main/feeds/feed_anthropic_research.xml) | [anthropic.com/research](https://www.anthropic.com/research) |

**Why two sources?** Each one covers the other's failures:

| What happens | What the scraper does |
|---|---|
| Both sources work | Merges them; a post found by both appears once, marked `[feed + website]` |
| The feed is behind (the website has a recent post the feed doesn't) | Prints `the feed is missing <url> (it may be behind)` and keeps the post |
| One source fails (feed down, website blocked, page redesigned) | Prints `[anthropic] feed failed: …` or `website failed: …` and uses the other |
| Both sources fail | Stops with an error, instead of quietly returning an empty list |

Two details make the merging work:

- **URLs are cleaned before they're compared**, so the same post isn't counted twice: `anthropic.com/news/x/?utm_source=a` and `/news/x` both become `https://www.anthropic.com/news/x`. Posts that also appear in two categories (for example News and Research) are kept once.
- **Only anthropic.com links are kept** (including subdomains such as `institute.anthropic.com`). The feeds are someone else's data, so a link to any other site is ignored.

**How the website is read:** every post on the three pages has a date (an HTML `<time>` tag) next to a heading that links to the post. The scraper starts from each date and takes the nearest heading and its link. It doesn't use the pages' CSS class names, because those are machine-generated and change whenever Anthropic updates the site. If a page gives **zero** posts, the scraper treats that as an error (the layout has probably changed), not as a quiet day.

Run it from the project's root folder:

```bash
# Posts from today and yesterday (the default, see the note below)
uv run python -m app.scrapers.anthropic

# A longer look-back window, in hours (168 = 7 days)
uv run python -m app.scrapers.anthropic --hours 168
```

Example output:

```
5 article(s) in the last 24 hours

- 2026-12-15 | News | Policy principles for embedding independent evaluators in frontier AI companies  [feed + website]
  https://www.anthropic.com/news/policy-principles-embedded-evaluators
- 2026-12-15 | Research | Anthropic Economic Index report: Undercurrents  [feed + website]
  https://www.anthropic.com/research/economic-index-december-2026-report
```

The part in `[ ]` shows which source found the post.

**Why "today and yesterday"?** Neither source gives a post's time, only its day, so every post is stamped midnight. A post from yesterday afternoon would already look more than 24 hours old. To avoid missing it, the scraper rounds the start of the window down to midnight. With the default 24 hours you get today's and yesterday's posts, so two daily runs can return the same post. Once the database exists, posts already saved will be skipped.

### Using it from your own code

```python
from app.scrapers.anthropic import AnthropicScraper

articles = AnthropicScraper().get_articles(hours=24)   # list of AnthropicArticle, newest first
for article in articles:
    print(article.category, article.title, article.url)
```

Each article is an `AnthropicArticle` (a Pydantic model) with these fields:

| Field | What it holds |
|---|---|
| `title` | The post's title |
| `url` | Link to the post, cleaned (see above) |
| `description` | A one-line summary, not the full text. Empty if only the website found the post and it showed no summary |
| `published_at` | The day it was published, in UTC, always at midnight |
| `category` | `News`, `Engineering` or `Research` |
| `found_by` | Which sources found it: `["feed"]`, `["website"]` or `["feed", "website"]` |

### Getting an article's full text as Markdown

As with OpenAI, the scraper can download a post and convert it to Markdown with Docling:

```bash
uv run python -m app.scrapers.anthropic --url https://www.anthropic.com/news/risk-report-updates
```

```python
scraper = AnthropicScraper()
for article in scraper.get_articles(hours=24):
    markdown = scraper.get_article_markdown(article.url)
```

It converts only the post itself (the page's `<article>` part), so the site's menu and footer are left out. One Docling detail matters here: Docling treats text that comes before a page's first heading as page decoration ("furniture") and drops it. On Anthropic's pages that's the introduction, which can be half the post. The scraper tells Docling to keep it. The post's title isn't always in the Markdown; use `article.title` for it.

---

## Project structure

```
ai-news-aggregator/
├── app/
│   ├── scrapers/
│   │   ├── youtube.py      # YouTubeScraper: recent videos and transcripts (working)
│   │   ├── openai.py       # OpenAIScraper: recent posts from openai.com/news, and their text as Markdown (working)
│   │   └── anthropic.py    # AnthropicScraper: recent News, Engineering and Research posts, from the feeds and the website, and their text as Markdown (working)
│   ├── database/
│   │   ├── connection.py   # reads docker/.env and connects to Postgres
│   │   ├── models.py       # the tables: youtube_videos, openai_articles, anthropic_articles
│   │   ├── create_tables.py  # creates the tables (run once)
│   │   └── repository.py   # Repository: save, read, update and delete rows
│   ├── runner.py           # run(): runs every scraper and saves the results in the database (working)
│   ├── sources.yaml        # the list of YouTube channels to follow
│   ├── services/           # (planned) the daily pipeline: collect, summarise, digest
│   ├── prompts/            # (planned) prompts for the AI agent
│   └── mailer/
│       └── templates/      # (planned) email sending and the digest's email template
├── docker/
│   ├── docker-compose.yml  # the Postgres database container
│   ├── .env.example        # example database settings: copy to docker/.env
│   └── .env                # your settings (you create it; never committed)
├── main.py                 # the entry point: runs everything (for now, scrape and save)
├── pyproject.toml          # project settings and package list
└── uv.lock                 # exact package versions, managed by uv
```

## Known limitations

- **Only the 15 newest videos.** YouTube's RSS feed lists a channel's 15 most recent uploads. For a daily run that's plenty, but with a long look-back window (`--hours 168` or more) a busy channel can have older videos missing.
- **Transcript rate limits.** YouTube blocks transcript requests if you make too many in a short time, and you'll see `no transcript for <id>: IpBlocked`. The block usually lifts after a few hours. Avoid using `--transcripts` with a long look-back window. The same limit applies to `--video` and `get_transcript`. Servers in the cloud get blocked more often than home connections.
- **Some transcripts aren't useful.** A video with only music comes back as `[music] [music] …`.
- **YouTube Shorts are included.** Their links contain `/shorts/`.
- **The OpenAI feed has no full text.** It gives only a one-line description of each post; use `get_article_markdown` (or `--url`) to get the whole post. Docling converts the entire page, so the Markdown may include some page extras, such as navigation links, around the article.
- **The OpenAI feed is large.** It lists every post OpenAI has published (1,400+, about 900 KB), so each run downloads the whole feed and keeps only the recent posts.
- **The Anthropic feeds are unofficial**, and the website can change its layout. That's why the scraper reads both. If the website reports `no posts found … the page layout may have changed`, the website part needs updating; the feed keeps the scraper working in the meantime. Neither source has a time of day (see [Why "today and yesterday"?](#usage-the-anthropic-scraper)).
- **anthropic.com may block servers in the cloud.** It works from a home connection; it hasn't been tried from Render yet. If it's blocked there, the scraper falls back to the feed alone.

## Roadmap

1. **Content step**: for stored items with no `content`, fetch the transcript or the article's Markdown, retrying failures up to 3 times. Then the runner can stop fetching transcripts during the scrape.
2. **AI agent** (`app/agent/`): Claude summarises each new article, then writes the daily digest. A system prompt describes your interests, so the digest leads with what matters to you.
3. **Email**: send the digest to your inbox through Gmail.
4. **Digests table**: keep a record of each digest sent.
5. **Deployment**: run the whole pipeline once a day on [Render](https://render.com).

---

## Notes
