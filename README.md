# AI News Aggregator

A Python project that collects the latest AI news in one place. Every day it will:

1. check a list of YouTube channels and AI blogs (OpenAI, Anthropic and others) for new content;
2. store what it finds in a database;
3. use Claude (Anthropic's AI model) to summarise each item and write a short daily digest, tailored to the topics you care about;
4. email that digest to you, with a link to every original source.

The project is being built step by step. Right now the **YouTube scraper** (including transcripts) and the **OpenAI news scraper** work; the other parts are planned (see [Project status](#project-status)).

---

## How it works

```
Collect  ──►  Store  ──►  Summarise  ──►  Digest  ──►  Email
(YouTube,     (Postgres     (Claude, one      (Claude, ranked     (Gmail,
 blogs)        database)     per article)      by your interests)  once a day)
```

| Step | What happens | Status |
|---|---|---|
| Collect | Find new YouTube videos and blog posts from the last 24 hours | YouTube ✅ · OpenAI ✅ · Anthropic ⬜ |
| Store | Save sources and articles in a Postgres database | ⬜ planned |
| Summarise | Write a short summary of each new article | ⬜ planned |
| Digest | Pick the most relevant items and write the daily digest | ⬜ planned |
| Email | Send the digest to your inbox | ⬜ planned |

## Project status

- ✅ **YouTube scraper**: finds recent videos from a list of channels and can fetch their transcripts
- ✅ **Video transcripts**: get the plain-text transcript of any video from its video ID (part of the YouTube scraper)
- ✅ **OpenAI news scraper**: finds recent posts on [openai.com/news](https://openai.com/news) through its RSS feed (title, link, date, description, category)
- ⬜ Full article text for OpenAI posts (the feed only has a one-line description)
- ⬜ Anthropic blog scraper
- ⬜ Database (Postgres running in Docker)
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
- **Docker** (later): it will run the database. It isn't needed yet.

## Getting started

```bash
git clone <this-repo-url>
cd ai-news-aggregator
uv sync
```

`uv sync` creates a virtual environment in `.venv/` and installs every package listed in `pyproject.toml`. That's all the setup needed for now.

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

---

## Project structure

```
ai-news-aggregator/
├── app/
│   ├── scrapers/
│   │   ├── youtube.py      # YouTubeScraper: recent videos and transcripts (working)
│   │   └── openai.py       # OpenAIScraper: recent posts from openai.com/news (working)
│   ├── sources.yaml        # the list of YouTube channels to follow
│   ├── db/                 # (planned) database models and setup
│   ├── services/           # (planned) the daily pipeline: collect, summarise, digest
│   ├── prompts/            # (planned) prompts for the AI agent
│   └── mailer/
│       └── templates/      # (planned) email sending and the digest's email template
├── docker/                 # (planned) Docker setup for the Postgres database
├── main.py                 # (planned) one entry point that runs the whole pipeline
├── pyproject.toml          # project settings and package list
└── uv.lock                 # exact package versions, managed by uv
```

## Known limitations

- **Only the 15 newest videos.** YouTube's RSS feed lists a channel's 15 most recent uploads. For a daily run that's plenty, but with a long look-back window (`--hours 168` or more) a busy channel can have older videos missing.
- **Transcript rate limits.** YouTube blocks transcript requests if you make too many in a short time, and you'll see `no transcript for <id>: IpBlocked`. The block usually lifts after a few hours. Avoid using `--transcripts` with a long look-back window. The same limit applies to `--video` and `get_transcript`. Servers in the cloud get blocked more often than home connections.
- **Some transcripts aren't useful.** A video with only music comes back as `[music] [music] …`.
- **YouTube Shorts are included.** Their links contain `/shorts/`.
- **OpenAI posts have no full text yet.** The feed gives only a one-line description of each post. Getting the article body means reading the post's web page, which is the next step.
- **The OpenAI feed is large.** It lists every post OpenAI has published (1,400+, about 900 KB), so each run downloads the whole feed and keeps only the recent posts.

## Roadmap

1. **Blog scrapers**: get the full text of OpenAI posts from their web pages, then add the Anthropic blog (RSS feed if it has one, the web page if not).
2. **Database**: a Postgres database running in a Docker container inside the project, with tables for sources, articles and digests.
3. **AI agent** (`app/agent/`): Claude summarises each new article, then writes the daily digest. A system prompt describes your interests, so the digest leads with what matters to you.
4. **Email**: send the digest to your inbox through Gmail.
5. **Deployment**: run the whole pipeline once a day on [Render](https://render.com).

---

## Notes
