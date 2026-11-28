# Tomorrow's You

**Prepare yourself for tomorrow.**

Every night I get a voice note from my future self, who has already lived tomorrow. It knows my plans, checks them against the live web, puts odds on the uncertain parts, and tells me what to do. It speaks in my own cloned voice, and with VEED it reads the news like an anchor.

![The channel page](docs/1_channel.png)

## What it does
- **What's on tomorrow.** I type or say a plan ("Build Circuit hackathon at Shoreditch Exchange 9am"). It turns that into a time, a title and a place for tomorrow.
- **Calendar and reminders.** It reads Google Calendar (paste the secret iCal link in Settings) or Apple Calendar, and Apple Reminders that are due.
- **Paste a link.** It reads any page I paste (Parallel Extract), like the organiser's slides or a deal, and tells me what to do about it.
- **Research.** Parallel searches the weather, train disruption on my route, opening hours of where I'm going, live prices of things I'm watching, and local news.
- **Odds.** Parallel Decisions answers "will it rain", "will my trains be disrupted", "will this get cheaper this week". It asks each question five times and uses the median.
- **Breaking cards.** It warns me when a place closes before my plan, the trains look bad, or a store page disagrees with the search price.
- **Newsroom.** Real headlines from the web for Kent, London, travel, weather, deals and tech.
- **Avatar or photo.** The anchor desk shows the VEED avatar video, or my photo, with a switch.
- **Call future me.** A live voice call with an ElevenLabs agent that knows tonight's brief. I can also type or hold to talk.
- **Settings.** Pick the delivery time, switch daily delivery on, and update keys and connections. Saved keys are never shown again.
- **Phone push.** Every night at my chosen time, the brief lands on my phone through ntfy.

| | |
|---|---|
| ![Breaking and odds](docs/2_breaking_odds.png) | ![Rundown and newsroom](docs/3_rundown_newsroom.png) |
| ![Settings](docs/4_settings.png) | ![The nightly voice note on my phone](docs/5_phone_push.jpg)<br>The nightly voice note on my phone |

## Stack
| Piece | What I use it for |
|---|---|
| Parallel Search, Shopping, Places, Extract | weather, disruption, prices, opening hours, pasted links, headlines |
| Parallel Decisions | the odds |
| Parallel Responses | writes the script, answers questions, reads "what's on tomorrow" |
| ElevenLabs voice, Scribe, Agents | my cloned voice, spoken input, the live call |
| VEED Fabric 1.0 | the talking avatar (optional) |
| Google Calendar iCal or Apple Calendar, Apple Reminders | tomorrow's schedule (macOS) |
| ntfy | the push to my phone |
| Flask and one HTML page | the app |

## Run it
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                    # add PARALLEL_API_KEY and ELEVENLABS_API_KEY
cp profile.example.json profile.json    # your city, commute, things you watch, favourite places
python check_setup.py                   # every line should say [ok]
python setup_voice.py my_voice.m4a      # optional: 1-2 minutes of you talking, clones your voice
python agent.py                         # optional: creates the live call agent
python app.py                           # open http://127.0.0.1:5050
```
Everything else is in Settings (the ⚙ button).

- **Avatar video.** Settings, Avatar video, Render avatar now. It uses `out/face_anchor.jpg` and the latest brief. It costs VEED credit (about $0.08 a second at 480p), and the photo and audio sit on tmpfiles.org for about an hour, because Fabric needs public links.
- **Daily delivery.** Turn it on in Settings. That adds a launchd job on the Mac (`~/Library/LaunchAgents/com.tomorrowsyou.brief.plist`). The Mac has to be awake then. Install the ntfy app and subscribe to `NTFY_TOPIC` from `.env`.
- **Demo video.** `python tools/capture_demo.py` takes the stills, then `python make_demo.py` builds `out/submission_demo.mp4` from `out/narration.mp3`.

## Files
- `brain.py`: gathers tomorrow in parallel (8 second cap, skipped sources are listed) and writes the brief
- `parallel_api.py`: Parallel calls
- `schedule.py`, `plans.py`: calendar, reminders and the plans I add
- `headlines.py`: the Newsroom, cached for 20 minutes
- `voice.py`, `setup_voice.py`, `agent.py`: voice, cloning and the live agent
- `make_video.py`: the VEED avatar
- `notify.py`, `settings.py`, `envfile.py`: phone push, the nightly job, Settings
- `app.py`, `templates/index.html`: the channel page
- `make_demo.py`, `tools/capture_demo.py`: the demo video

Built by Team 79 at Build Circuit 2026.
