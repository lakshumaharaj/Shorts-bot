"""The Shorts pipeline as six agents, run in order for every video:

1. ideation  - Topic & Hook: plans 6 distinct ideas per batch (one per daily slot), then writes the chosen idea's
               hook, lines, visual cues and music mood as structured JSON, within the pacing and word limits.
2. audit     - Script & Statement Audit: inspects every line and every bold claim before anything is rendered
               (rhythm, flow, clarity, repetition, facts, music). Approves, or sends targeted rewrite notes back to
               ideation - at most 2 rewrites, so it can never loop forever.
3. assets    - Asset & Voice: turns the approved lines into the voice-over, drawn objects and sound design, and
               logs the exact timestamp of every line and word.
4. assembly  - Assembly & Captions: renders the 1080x1920 video with cuts aligned to the lines and burned-in
               captions, balances loudness, and writes the final mp4 plus manifest.json.
5. qa        - Pre-publish QA: file exists, non-zero duration, 1080x1920, audio present, captions aligned.
               Broken renders are quarantined instead of uploaded.
6. publish   - Metadata & Upload: clean title, description and tags from the approved script; private upload
               through the YouTube Data API.
"""
