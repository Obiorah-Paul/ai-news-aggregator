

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