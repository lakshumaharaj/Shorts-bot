# Reel Bot: automatic educational YouTube Shorts, $0/month

Three times a day, GitHub's servers wake this bot up. Each run:

1. **Picks a topic** from a rotating mix of categories (body, space, history, animals, physics…) and avoids anything already in `data/history.json`.
2. **Writes a 35–50 second script** with a "what happens if…" hook, using Google Gemini (free tier).
3. **Fact-checks it** with a second Gemini pass, which fixes or rejects inaccurate claims.
4. **Generates one 3D-style image per scene** (Pollinations, free with no key; or Cloudflare Workers AI, free daily allowance).
5. **Records a voiceover** with Microsoft Edge neural voices (free).
6. **Builds a 1080×1920 video** with slow zoom/pan motion and big word-by-word captions.
7. **Uploads it to YouTube Shorts**, marked as AI-generated (altered/synthetic content).

Your laptop can be off. Total cost: **$0**.

---

## One-time setup (about 30–40 minutes)

### 1. Put this code on GitHub
1. Make a free account at github.com, then create a **new repository** (Public gives unlimited free run minutes; Private gives 2,000 free minutes/month, which is still enough for about 3 reels a day).
2. Upload every file in this folder to it (or ask Claude to push it for you).

### 2. Get a free Gemini key (writes the scripts)
1. Go to **aistudio.google.com** → *Get API key* → *Create API key*.
2. In your GitHub repo: **Settings → Secrets and variables → Actions → New repository secret**
   - Name: `GEMINI_API_KEY`, Value: the key.

> Free-tier note: Google may use free-tier prompts to improve its products. That's fine for public trivia scripts.

### 3. Connect your YouTube channel
1. Go to **console.cloud.google.com** → create a project (any name).
2. **APIs & Services → Library** → search **YouTube Data API v3** → *Enable*.
3. **APIs & Services → OAuth consent screen** → User type **External** → fill in an app name and your email → add yourself as a test user → save.
   Then click **Publish app → In production**. ⚠️ If you skip this, the login expires after 7 days and uploads stop.
4. **APIs & Services → Credentials → Create credentials → OAuth client ID → Desktop app** → download the JSON file.
5. On your own computer (needs Python):
   ```
   pip install google-auth-oauthlib
   python scripts/get_youtube_token.py client_secret_XXXX.json
   ```
   Sign in, choose your channel, and click through the "unverified app" warning (it's your own app).
6. Add the three printed values as GitHub secrets: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.

### ⚠️ Important: YouTube keeps uploads private until you pass a free audit
YouTube makes **every video uploaded through the API from a new, unaudited project private**. To post publicly on autopilot:
- Fill in Google's free **"YouTube API Services – Audit and Quota Extension Form"** (search that name). Describe it honestly: *"Personal tool that uploads my own AI-assisted educational Shorts to my own channel, 3 per day."* Approval can take days to weeks.
- **Until then**, set the GitHub variable `YT_PRIVACY` = `private` (Settings → Secrets and variables → Actions → *Variables* tab). Videos still upload every day; open YouTube Studio when you wake up and switch them to Public (it takes about 10 seconds each).

### 4. (Optional, recommended) Better images with Cloudflare, free
Pollinations is free but sometimes slow or down; then the bot uses Cloudflare, and as a last resort a plain color background.
1. Make a free account at dash.cloudflare.com → **AI → Workers AI** → *Use REST API* → create an API token.
2. Add the secrets `CF_ACCOUNT_ID` and `CF_API_TOKEN`.

### 5. Test it
Repo → **Actions** tab → *Make & post reel* → **Run workflow** → untick "Upload" for a dry run → Run.
After about 5 minutes, open the finished run and download the video from **Artifacts**. If you like it, run again with Upload ticked.

From then on it runs by itself at **08:07, 15:07 and 21:07 India time** (edit the `cron` lines in `.github/workflows/reels.yml` to change the times; they're in UTC).

---

## Customising (GitHub → Settings → Secrets and variables → Actions → Variables)
| Variable | Default | What it does |
|---|---|---|
| `YT_PRIVACY` | `public` | `public`, `unlisted` or `private` |
| `TTS_VOICE` | `en-US-AndrewMultilingualNeural` | Any Edge voice, e.g. `en-US-GuyNeural`, `en-GB-RyanNeural`, `en-IN-PrabhatNeural` |

To change the topics, edit `CATEGORIES` in `reelbot/config.py`. For background music, add royalty-free MP3s to `assets/music/`.

Run locally: `pip install -r requirements.txt`, install ffmpeg, then `python -m reelbot.main --no-upload` (or `--offline` to test the video pipeline without any keys).

---

## Things to know honestly
- **Quality**: these are AI stills with motion, not custom 3D animation like Zack D Films. They look good for a free pipeline, but they won't match that channel's quality.
- **Monetisation**: YouTube's *inauthentic content* policy can block monetisation for mass-produced, template-style videos. Growth usually comes from your own touch: better topics, your own voice, editing the best ones. Treat this as a content engine, not a guaranteed money machine.
- **Accuracy**: there's an AI fact-check step, but AI can still be wrong. Skim the scripts (saved with each run's artifact) every now and then.
- **Free services can change**: Edge voices (unofficial use), Pollinations and free-tier limits may change without notice. If a run fails, the Actions tab shows the error, and GitHub emails you.
- **Quota**: YouTube allows about 6 uploads/day on the default free quota, so 3/day is safe.
- GitHub pauses scheduled workflows in repos with no activity for 60 days; the bot's own history commits count as activity.
