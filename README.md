# Reel Bot: automatic 2D educational YouTube Shorts with **Synaptic**, $0/month

Six times a day (every 4 hours), GitHub's servers wake this bot up. Each run:

1. **Picks a topic** from a rotating mix (history, body, space, animals, physics…) and avoids anything already in `data/history.json`.
2. **Writes a 45–55 second script** with Google Gemini (free tier) and plans every scene: background, props, info cards, pop-up words, and how Synaptic reacts.
3. **Fact-checks it** with a second Gemini pass, which fixes or rejects inaccurate claims.
4. **Records the voice** with Gemini's free text-to-speech (voice **Charon**), directed to act every line's emotion, then tightens pauses, removes background noise and sets YouTube loudness. If Gemini's free voice quota is used up, it falls back to Kokoro (free, open-source) so posting never stops.
5. **Animates it in flat 2D**: Synaptic (yellow hoodie, glasses, name tag) with 13 expressions, 15 poses and 17 costumes, plus 23 backgrounds, 50+ props (and any emoji), headline/stat/quote cards, pop-up words, effects (flood, rain, snow, explosions…) and word-by-word captions.
6. **Uploads it to YouTube Shorts**, marked as AI-generated (altered/synthetic content).

Your laptop can be off. Total cost: **$0**.

### Where things live
| Folder | What it is |
|---|---|
| `renderer/character.js` | Synaptic: expressions, poses, costumes |
| `renderer/backgrounds.js`, `renderer/props.js` | Scene library (add more here; the script writer picks them up automatically) |
| `renderer/scene.js`, `renderer/index.html` | Layout, cards, pop-ups, captions, animation |
| `reelbot/` | Script writing, voice, upload |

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

### 5. Test it
Repo → **Actions** tab → *Make & post reel* → **Run workflow** → untick "Upload" for a dry run → Run.
After about 5 minutes, open the finished run and download the video from **Artifacts**. If you like it, run again with Upload ticked.

From then on it runs by itself 6 times a day at **06:07, 10:07, 14:07, 18:07, 22:07 and 02:07 India time** (edit the `cron` lines in `.github/workflows/reels.yml` to change the times; they're in UTC).

---

## Customising (GitHub → Settings → Secrets and variables → Actions → Variables)
| Variable | Default | What it does |
|---|---|---|
| `YT_PRIVACY` | `private` | `public`, `unlisted` or `private` (missing/invalid = private) |
| `GEMINI_VOICE` | `Charon` | Gemini voice (e.g. `Orus`, `Algenib`, `Sadaltager`) |
| `VOICE_ENGINE` | `gemini` | `gemini` or `kokoro` |
| `KOKORO_VOICE` | `am_fenrir` | Kokoro voice, e.g. `am_puck`, `am_fenrir`, `bm_george` (run the workflow with mode `voice_samples` to hear them) |

To change the topics, edit `CATEGORIES` in `reelbot/config.py`. 
Run locally: `pip install -r requirements.txt`, install ffmpeg, then `python -m reelbot.main --no-upload` (or `--offline` to test the video pipeline without any keys).

---

## Things to know honestly
- **Variety**: scenes are built from a fixed library of backgrounds and props (plus emoji), so some scenes will repeat. Add new art to `renderer/` over time.
- **Monetisation**: YouTube's *inauthentic content* policy can block monetisation for mass-produced, template-style videos. Growth usually comes from your own touch: better topics, your own voice, editing the best ones. Treat this as a content engine, not a guaranteed money machine.
- **Accuracy**: there's an AI fact-check step, but AI can still be wrong. Skim the scripts (saved with each run's artifact) every now and then.
- **Free services can change**: Gemini's free tier limits may change without notice. If a run fails, the Actions tab shows the error, and GitHub emails you.
- **Quota**: YouTube allows about 6 uploads/day on the default free quota, and the bot uses all 6. If one fails, there's no spare quota to retry that day.
- GitHub pauses scheduled workflows in repos with no activity for 60 days; the bot's own history commits count as activity.
