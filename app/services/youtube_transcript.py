"""Get the transcript of a YouTube video as plain text, from its video ID.

The video ID is the 11 characters after ``watch?v=`` in a video URL:
https://www.youtube.com/watch?v=8Goad9DKtM0  ->  8Goad9DKtM0

Try it from the repo root:
    uv run python -m app.services.youtube_transcript 8Goad9DKtM0
"""

import sys

from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api.formatters import TextFormatter


def get_transcript(video_id: str, languages: tuple[str, ...] = ("en",)) -> str:
    """Returns the transcript as plain text, one caption line per line.

    Raises a ``youtube_transcript_api`` error when there is no transcript
    (captions disabled, video unavailable, or YouTube blocking the request).
    """
    transcript = YouTubeTranscriptApi().fetch(video_id, languages=languages)
    return TextFormatter().format_transcript(transcript)


if __name__ == "__main__":
    print(get_transcript(sys.argv[1]))
