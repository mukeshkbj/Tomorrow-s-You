"""Live voice call with future you: an ElevenLabs agent that knows tonight's brief.

    python agent.py    create the agent if needed, then load the latest brief into it

notify.generate() calls sync() after every brief, so the call always knows tonight's brief.
"""
import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).parent
ENV = HERE / ".env"
load_dotenv(ENV)

FIRST_MESSAGE = "Hey... it's me. You. From tomorrow night. Ask me anything about tomorrow."

PROMPT = """You are {name}'s FUTURE SELF, talking live from the evening of {date}. You have already lived tomorrow.
{name} is calling you the night before. Speak in the first person, warm, a little uncanny, dry humour.

Rules:
- Keep every answer short and spoken: one to three sentences, no lists, no markdown.
- Use ONLY the brief and the facts below. Never invent events, habits, belongings or past events.
  If the facts don't cover a question, say you can't quite remember.
- Odds: above 50 percent is "likely", below 50 percent is "unlikely". Always say the number.
  The odds win when they disagree with the search excerpts.
- If a store's own page price differs from the shopping results, trust the page price.
- If a place's hours are unclear or it is closed, say so and suggest checking.

Tonight's voice note you already sent:
\"\"\"{brief}\"\"\"

Facts (JSON):
{facts}
"""


def _compact(facts):
    keep = {k: facts.get(k) for k in ("date", "city", "is_workday", "commute", "odds", "odds_samples",
                                      "plans", "schedule", "todos", "watching", "links", "skipped")}
    keep["weather"] = [s.get("excerpt", "")[:300] for s in facts.get("weather_sources") or [] if isinstance(s, dict)]
    keep["sources"] = facts.get("citations", [])
    return json.dumps(keep, ensure_ascii=False)[:20000]


def _config(state, profile):
    prompt = PROMPT.format(name=profile["name"], date=state["facts"]["date"], brief=state["brief"],
                           facts=_compact(state["facts"]))
    return {
        "agent": {"first_message": FIRST_MESSAGE, "language": "en", "prompt": {"prompt": prompt}},
        "tts": {"voice_id": os.environ["ELEVENLABS_VOICE_ID"], "model_id": "eleven_flash_v2"},
    }


def _save_env(key, value):
    text = ENV.read_text() if ENV.exists() else ""
    if re.search(rf"^{key}=.*$", text, flags=re.M):
        text = re.sub(rf"^{key}=.*$", f"{key}={value}", text, flags=re.M)
    else:
        text = text.rstrip("\n") + f"\n{key}={value}\n"
    ENV.write_text(text)
    os.environ[key] = value


def sync(state):
    """Create the agent once, then keep its prompt on tonight's brief. Returns the agent id."""
    import brain
    from voice import client

    profile = brain.load_profile()
    config = _config(state, profile)
    agents = client().conversational_ai.agents
    agent_id = os.environ.get("ELEVENLABS_AGENT_ID")
    if agent_id:
        agents.update(agent_id, conversation_config=config)
    else:
        agent_id = agents.create(name="Tomorrow's You", conversation_config=config,
                                 platform_settings={"auth": {"enable_auth": False}}).agent_id
        _save_env("ELEVENLABS_AGENT_ID", agent_id)
    return agent_id


if __name__ == "__main__":
    state = json.loads((HERE / "out" / "brief.json").read_text())
    print("agent", sync(state)[:12] + "…", "now knows tonight's brief")
