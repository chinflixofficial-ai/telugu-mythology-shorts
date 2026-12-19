# Telugu Mythology Shorts Autopilot

Prati roju okka **Telugu puranika katha** (Ramayanam, Mahabharatam, Bhagavatam, Puranalu) ni **Telugu voice + Telugu subtitles** tho YouTube Short ga tayaru chesi mee channel lo automatic ga post chestundi. Free ga GitHub Actions lo run avutundi.

**Pani chese vidhanam:** Agnes AI (free) Telugu lo puranika katha raastundi → [agnes-video-generator](https://github.com/lcy362/agnes-video-generator) 4 mythology-style AI video clips (vertical) tayaru chestundi → Edge TTS Telugu voice (narration) + Telugu subtitles + soft background music → ffmpeg tho 1080x1920 Short → YouTube upload (title, description, mula grantham, hashtags tho).

Time: prati roju **5:47 PM IST** (`.github/workflows/daily-short.yml` lo cron marchukovachu).

---

## Setup (okkasari matrame)

### 1. Agnes API key (free)
1. https://platform.agnes-ai.com lo sign up ayyi API key create cheyyandi.
2. GitHub repo → **Settings → Secrets and variables → Actions → New repository secret**
   - Name: `AGNES_API_KEY`, Value: mee key

### 2. YouTube upload permission (Google Cloud)
1. https://console.cloud.google.com lo kotha project create cheyyandi.
2. **APIs & Services → Library** lo **YouTube Data API v3** ni Enable cheyyandi.
3. **OAuth consent screen**: User type **External**, app name ivvandi, mee email add cheyyandi.
   - **Publishing status ni "In production" ki marchandi.** "Testing" lo unte token 7 rojullo expire ayipotundi. (Unverified app warning vastundi; mee sontha account kabatti "Advanced → Continue" nokkochu.)
4. **Credentials → Create credentials → OAuth client ID → Desktop app**. JSON download chesi `client_secret.json` ga save cheyyandi.
5. Mee computer lo:
   ```bash
   pip install google-auth-oauthlib
   python get_refresh_token.py client_secret.json
   ```
   Browser lo mee YouTube channel unna account tho login ayyi Allow nokkandi.
6. Print ayina moodu values ni GitHub Secrets ga add cheyyandi: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.

> ⚠️ Ee secrets ni chat lo, code lo, evvariki paste cheyyakandi.

### 3. Test run
GitHub → **Actions → Daily Telugu Mythology Short → Run workflow**
- `topic` box lo e katha kavalo raayochu (khali ga vadilesthe `topics.txt` nundi).
- Modati sari `dry_run = 1` pettandi → video tayaru avutundi kani upload avvadu. Run ayyaka **Artifacts** lo `short.mp4` download chesi chudandi.
- Bagunte `dry_run = 0`, `privacy = unlisted` tho okasari try cheyyandi.
- Taruvatha prati roju automatic ga public ga post avutundi.

---

## Important — "Private lock"
Google rules prakaram, **verify/audit avvani** Google Cloud project nundi upload chesina videos **private ga lock** avvochu. Ala aithe:
- [YouTube API Audit form](https://support.google.com/youtube/contact/yt_api_form) fill cheyyandi (free, konni vaaralu padutundi).
- Appati varaku videos private ga untayi.

Videos AI tho chesinavi kabatti upload lo `containsSyntheticMedia: true` (AI content label) set chesam — YouTube rules prakaram idi avasaram.

## Customize
| Emi marchali | Ekkada |
|---|---|
| Kathalu | `topics.txt` — okka line ki okka katha (20 kathalu add chesam). Aipothe AI ne kotha puranika katha select chestundi |
| Voice (male/female) | workflow lo `TTS_VOICE: te-IN-ShrutiNeural` add cheyyandi (default male `te-IN-MohanNeural`) |
| Post time | `daily-short.yml` lo `cron` (UTC time; IST − 5:30) |
| Clips sankhya | `NUM_CLIPS` env (default 4 × 10s) |

Posted videos list `state/history.json` lo save avutundi (repeat avvakunda).

## Gamanika
AI kathalu raasetappudu porapatlu cheyyochu. Upload ki mundu konni rojulu `privacy = unlisted` tho chusi, katha sariga undani confirm chesukunte manchidi.
