# Tomorrow's You

**Prepare yourself for tomorrow.**

Every night, a voice note from your future self, who has already lived tomorrow. It reads your calendar, your reminders and the plans you tell it, researches tomorrow on the live web, puts real odds on what's uncertain, and tells you what to do: in your own cloned voice, and, with VEED, as a news anchor with your face.

![The channel page](docs/1_channel.png)

## What it does
- **Researches tomorrow** with Parallel: weather, train disruption, opening hours of the places you're going, live prices of things you're watching, links you paste, and local news.
- **Puts odds on it** with Parallel Decisions (rain, commute disruption, "will this get cheaper this week"). Each question is asked five times and the median is used.
- **Catches clashes**: a place that closes before your plan, a store page that disagrees with the search price.
- **Speaks as future you** in your cloned ElevenLabs voice; you can ask follow-up questions, or **call future you live** (ElevenLabs Agents).
- **Shows it like a TV channel**: anchor desk with a VEED Fabric avatar, Breaking cards, Forecast desk, Tomorrow's rundown, Newsroom with real headlines, a scrolling ticker.
- **Delivers it nightly** to your phone (ntfy) at a time you choose.

| | |
|---|---|
| ![Breaking and odds](docs/2_breaking_odds.png) | ![Rundown and newsroom](docs/3_rundown_newsroom.png) |
| ![Settings](docs/4_settings.png) | |

## Stack
| Piece | Used for |
|---|---|
| Parallel `/v1/search`, `/v1/shopping/search`, `/v1/places/search`, `/v1/extract` | weather, disruption, prices, opening hours, pasted links, headlines |
| Parallel `/v1/decisions` | the odds |
| Parallel `/v1/responses` | writes the script, answers questions, parses "what's on tomorrow" |
| ElevenLabs TTS, Scribe, Agents | cloned voice, spoken questions, live call |
| VEED Fabric 1.0 | the talking-head avatar (optional) |
| Calendar (Google iCal link or Apple Calendar), Apple Reminders | tomorrow's real schedule (macOS) |
| ntfy | push to your phone |
| Flask + one HTML page | the app |

## Run it
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                    # add PARALLEL_API_KEY and ELEVENLABS_API_KEY
cp profile.example.json profile.json    # your city, commute, things you're watching, favourite places
python check_setup.py                   # every line should say [ok]
python setup_voice.py my_voice.m4a      # optional: 1-2 min of you talking, clones your voice
python agent.py                         # optional: creates the live "call future you" agent
python app.py                           # open http://127.0.0.1:5050
```
Everything else is in the page's Settings (⚙): delivery time, connections and keys, the avatar render.

- **Avatar video:** Settings → Avatar video → Render avatar now. It uses `out/face_anchor.jpg` (or `face_news.jpg` / `face_new.jpg`) and the latest brief, costs VEED credit (about $0.08 per second at 480p), and uploads the photo and audio to tmpfiles.org for about an hour, because Fabric needs public URLs.
- **Nightly delivery:** switch it on in Settings; that creates a launchd job on macOS (`~/Library/LaunchAgents/com.tomorrowsyou.brief.plist`). The Mac must be awake at that time. Install the ntfy app and subscribe to `NTFY_TOPIC` from `.env`.
- **Calendar:** paste your Google Calendar "Secret address in iCal format" in Settings, or allow Calendar and Reminders access for Apple's apps.

## Files
- `brain.py`: gathers tomorrow in parallel threads (8 s cap, failed sources are skipped and listed), writes the brief
- `parallel_api.py`: Parallel wrappers
- `schedule.py`, `plans.py`: calendar, reminders and the plans you add
- `headlines.py`: Newsroom headlines (cached 20 min)
- `voice.py`, `setup_voice.py`, `agent.py`: ElevenLabs voice, cloning, live agent
- `make_video.py`: VEED Fabric avatar
- `notify.py`, `settings.py`: phone delivery and the nightly job
- `app.py`, `templates/index.html`: the channel page
- `make_demo.py`, `tools/capture_demo.py`: build the submission demo video

Built at Build Circuit 2026 by Team 79.
