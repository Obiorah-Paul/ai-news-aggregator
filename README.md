# AI News Aggregator

A Python project that collects the latest AI news in one place. Every day it will:

1. check a list of YouTube channels and AI blogs (OpenAI, Anthropic and others) for new content;
2. store what it finds in a database;
3. use Claude (Anthropic's AI model) to summarise each item and write a short daily digest, tailored to the topics you care about;
4. email that digest to you, with a link to every original source.

The project is being built step by step. Right now the **YouTube scraper** works; the other parts are planned (see [Project status](#project-status)).

---

## How it works

```
Collect  ──►  Store  ──►  Summarise  ──►  Digest  ──►  Email
(YouTube,     (Postgres     (Claude, one      (Claude, ranked     (Gmail,
 blogs)        database)     per article)      by your interests)  once a day)
```

| Step | What happens | Status |
|---|---|---|
| Collect | Find new YouTube videos and blog posts from the last 24 hours | YouTube ✅ · Blogs ⬜ |
| Store | Save sources and articles in a Postgres database | ⬜ planned |
| Summarise | Write a short summary of each new article | ⬜ planned |
| Digest | Pick the most relevant items and write the daily digest | ⬜ planned |
| Email | Send the digest to your inbox | ⬜ planned |

## Project status

- ✅ **YouTube scraper**: finds recent videos from a list of channels and can fetch their transcripts
- ⬜ Transcript service by video ID (next up)
- ⬜ Blog scraper (OpenAI, Anthropic, …)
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

### How the scraper works

All the code is in `app/scrapers/youtube.py`, split into small functions:

| Function | What it does |
|---|---|
| `resolve_channel_id` | Turns a handle or URL into the channel ID |
| `get_latest_videos` | Reads the channel's RSS feed and keeps the videos published within the last N hours |
| `get_transcript` | Downloads a video's transcript as plain text, using the [`youtube-transcript-api`](https://pypi.org/project/youtube-transcript-api/) package; returns nothing if there isn't one |
| `fetch_recent_videos` | Runs all of the above for every channel |

---

## Project structure

```
ai-news-aggregator/
├── app/
│   ├── scrapers/
│   │   └── youtube.py      # YouTube scraper (working)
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
- **Transcript rate limits.** YouTube blocks transcript requests if you make too many in a short time, and you'll see `no transcript for <id>: IpBlocked`. The block usually lifts after a few hours. Avoid using `--transcripts` with a long look-back window. Servers in the cloud get blocked more often than home connections.
- **Some transcripts aren't useful.** A video with only music comes back as `[music] [music] …`.
- **YouTube Shorts are included.** Their links contain `/shorts/`.

## Roadmap

1. **Transcript service**: get the transcript of any video from its video ID.
2. **Blog scraper**: collect new posts from AI blogs, through their RSS feed when they have one, and by reading the web page when they don't.
3. **Database**: a Postgres database running in a Docker container inside the project, with tables for sources, articles and digests.
4. **AI agent** (`app/agent/`): Claude summarises each new article, then writes the daily digest. A system prompt describes your interests, so the digest leads with what matters to you.
5. **Email**: send the digest to your inbox through Gmail.
6. **Deployment**: run the whole pipeline once a day on [Render](https://render.com).

---

## Notes


uv add alembic youtube-transcript-api   # migrations before deploying; video transcripts
uv add --dev ruff pytest                # linting and tests


In app/scrapers/youtube.py, running the file directly fails with:

TypeError: get_latest_videos() missing 1 required positional argument: 'client'

It's raised by the call at line 194 inside the `if __name__ == "__main__":` block:
    get_latest_videos(channel_id="UCXZCJLdBC09xxGZ6gcdrc6A", hours=24)

Please:
1. Read the get_latest_videos definition and find out what `client` is and where it's created elsewhere in the project.
2. Fix the __main__ block so it creates the client the same way the rest of the app does and passes it in. Don't change the function's signature unless the codebase clearly expects client to be optional.
3. Check for any other calls to get_latest_videos in the project that are also missing `client`, and fix those the same way.
4. Run `python app/scrapers/youtube.py` to confirm it finishes without errors.

Keep the changes minimal and show me the diff.


Great, perfect. This now works. What I now want to create is a surface inside the service folder where we can take a youtube video URL or a YouTube video ID. And then let's actually just do it for the video ID that's easier, And I want to get the transcript in text format that we're going to use the YouTube Transcript API for that. And let's try and implement a very clean and minimal version of this.
Example output
