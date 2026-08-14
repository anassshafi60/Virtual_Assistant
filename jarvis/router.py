import ast
import datetime
import json
import random
import re
from typing import Any

from jarvis.core.logger import setup_logger
from jarvis.skills.app_launcher import is_known_app, open_app
from jarvis.skills.doc_search import open_doc, reindex, search_docs

OPEN_RE = re.compile(r"^(?:open|launch)\s+(.+)$", re.IGNORECASE)
SEARCH_RE = re.compile(r"^(?:find|search(?:\s+for)?)\s+(.+)$", re.IGNORECASE)

SLEEP_COMMANDS = {
    "sleep",
    "go sleep",
    "go to sleep",
    "time to sleep",
    "goodnight",
    "good night",
    "shutdown",
}

INTERESTING_FACTS = [
    "Octopuses have three hearts, and two of them stop beating while they swim.",
    "Honey never spoils. Archaeologists have found 3,000-year-old honey that is still edible.",
    "The Eiffel Tower grows about 6 inches taller in summer because heat expands the iron.",
    "Bananas are berries, but strawberries are not.",
    "A single bolt of lightning is about five times hotter than the surface of the Sun.",
    "Sharks existed on Earth before trees did — by about 50 million years.",
    "Your brain uses about 20% of your body's energy while only taking up 2% of its weight.",
    "Cows have best friends and get stressed when they are separated from them.",
    "Wombat poop is cube-shaped, so it doesn't roll away.",
    "There are more possible chess games than there are atoms in the observable universe.",
]

FUNNY_LINES = [
    "If at first you don't succeed, then skydiving is not for you.",
    "I'm not saying I'm old, but my back goes out more than I do.",
    "I used to play piano by ear, but now I use my hands.",
    "I asked the treadmill if it wanted to hang out. It said no — it's flat-out busy.",
    "My favorite exercise? Running my mouth.",
    "I'm not lazy, I'm on energy-saving mode.",
    "A clear conscience is usually the sign of a bad memory.",
    "I told my dog it's time to go. It said, 'Oh, so you want me to stay?'",
    "I'm in shape. Round is a shape.",
]

SYSTEM_PROMPT = (
    "You are Jarvis, a personal desktop assistant. Classify the user's text into "
    "STRICT JSON only, using exactly this schema: "
    '{"action": "open_app" | "search_docs" | "chat", '
    '"target": "<app name or search term, or null>", '
    '"reply": "<a short, friendly answer to the user\'s message>", '
    '"confidence": 0.0-1.0}. '
    "Use open_app for anything that names a program to launch (including bare app "
    "names like 'notepad' or 'spotify'). Use chat for questions, greetings, and "
    "small talk - write a genuinely helpful answer in the reply. "
    "Do not output any text outside the JSON object."
)

_logger = None


def _log():
    global _logger
    if _logger is None:
        _logger = setup_logger()
    return _logger


def _get_llm(config) -> dict:
    """Return a normalized llm config dict, deriving base_url from provider.

    Recognizes the openrouter / openai / custom providers and fills in a
    sensible default base_url when one isn't set. Returns {} when the
    config carries no llm section at all.
    """
    llm = (
        config.get("llm")
        if isinstance(config, dict)
        else getattr(config, "llm", None)
    )
    if llm is None:
        return {}
    if not isinstance(llm, dict):
        llm = vars(llm)
    base_url = (llm.get("base_url") or "").strip()
    provider = (llm.get("provider") or "").strip().lower()
    if not base_url and provider == "openrouter":
        base_url = "https://openrouter.ai/api/v1"
    elif not base_url and provider in {"openai", "custom"}:
        base_url = "https://api.openai.com/v1"
    llm["base_url"] = base_url
    return llm


class IntentRouter:
    """Route user text to the right skill.

    Fast-path regexes handle "open <app>" and "find <files>"; literal
    commands (sleep, reindex) and local answers handle chit-chat offline;
    anything else is classified by the LLM when configured, else a graceful
    fallback reply is returned.
    """

    def __init__(self, config) -> None:
        self.config = config

    def route(self, text: str) -> dict[str, Any]:
        """Resolve one user command to a result dict.

        Returns {"action": str, "response": str} where action is one of
        "open_app", "open_doc", "search_docs", "reindex", "sleep", or
        "chat". Routing never raises; unexpected input yields a chat reply.
        """
        text = text.strip()
        if not text:
            return {"action": "chat", "response": "I didn't understand that command."}

        match = OPEN_RE.match(text)
        if match:
            return self._open_app(match.group(1).strip())

        match = SEARCH_RE.match(text)
        if match:
            return self._search_docs(match.group(1).strip())

        if text.lower() == "reindex":
            return {"action": "reindex", "response": reindex(self.config)}

        if text.lower() in SLEEP_COMMANDS:
            return {
                "action": "sleep",
                "response": "Goodnight. Jarvis is going to sleep.",
            }

        local = self._local_answer(text)
        if local is not None:
            return local

        if is_known_app(text, self.config):
            return self._open_app(text)

        return self._llm_or_fallback(text)

    def _local_answer(self, text: str) -> dict[str, Any] | None:
        """Answer common questions locally so Jarvis works even offline.

        Handles greetings, identity, help, time/date, math, and thanks.
        Returns a chat result dict, or None when the text is not a
        recognized local pattern.
        """
        lower = text.strip().lower().rstrip("?!")

        now = datetime.datetime.now()

        greetings = {
            "hello",
            "hi",
            "hey",
            "yo",
            "hi jarvis",
            "hello jarvis",
            "good morning",
            "good afternoon",
            "good evening",
            "sup",
        }
        if lower in greetings:
            hour = now.hour
            if hour < 12:
                part = "morning"
            elif hour < 18:
                part = "afternoon"
            else:
                part = "evening"
            return {
                "action": "chat",
                "response": f"Hello! Good {part}. How can I help you?",
            }

        identity = {"who are you", "what are you", "introduce yourself"}
        if lower in identity:
            return {
                "action": "chat",
                "response": "I'm Jarvis, your personal desktop assistant. Ask me "
                "to open an app, search your files, or ask me anything.",
            }

        if lower in {"what can you do", "help", "help me", "commands"}:
            return {
                "action": "chat",
                "response": "I can open apps (say the app name or 'open <app>'), "
                "search your documents ('find <term>'), answer questions, and "
                "go to sleep ('go sleep').",
            }

        if lower in {
            "what time is it",
            "what's the time",
            "what is the time",
            "time",
        }:
            return {
                "action": "chat",
                "response": f"It's {now.strftime('%I:%M %p')}.",
            }

        if lower in {
            "what day is it",
            "what's today",
            "what is today",
            "what's the date",
            "what is the date",
            "what date is it",
            "date",
        }:
            return {
                "action": "chat",
                "response": f"Today is {now.strftime('%A, %B %d, %Y')}.",
            }

        if lower in {"how are you", "how are you doing"}:
            return {
                "action": "chat",
                "response": "Running smoothly, thanks for asking! How can I help?",
            }

        if lower in {"thank you", "thanks", "thx", "thank you jarvis"}:
            return {"action": "chat", "response": "You're welcome!"}

        entertainment = self._entertain(text)
        if entertainment is not None:
            return {"action": "chat", "response": entertainment}

        math_result = self._try_math(text)
        if math_result is not None:
            return {"action": "chat", "response": math_result}

        return None

    def _entertain(self, text: str) -> str | None:
        """Serve a random fact or joke for "tell me something ..." requests.

        Returns a chat-ready string when `text` asks for entertainment, or
        None when it doesn't. Tracks the last pick so the same line isn't
        repeated back-to-back.
        """
        lower = text.strip().lower().rstrip("?!")
        wants_funny = any(
            word in lower for word in ("joke", "funny", "make me laugh", "laugh")
        )
        wants_fact = any(
            word in lower for word in ("fact", "interesting", "learn")
        )
        wants_something = any(
            phrase in lower
            for phrase in (
                "tell me something",
                "say something",
                "tell me anything",
                "entertain me",
            )
        )

        if wants_funny:
            return self._pick_unique(FUNNY_LINES, "_last_funny")
        if wants_fact:
            return self._pick_unique(INTERESTING_FACTS, "_last_fact")
        if wants_something:
            bucket = FUNNY_LINES if random.random() < 0.5 else INTERESTING_FACTS
            attr = "_last_funny" if bucket is FUNNY_LINES else "_last_fact"
            return self._pick_unique(bucket, attr)
        return None

    def _pick_unique(self, bucket: list[str], state_attr: str) -> str:
        """Pick a random line from `bucket`, avoiding the previous pick.

        Stores the chosen index on `self` under `state_attr` so consecutive
        calls don't return the same line.
        """
        if len(bucket) < 2:
            return random.choice(bucket)
        previous = getattr(self, state_attr, None)
        index = random.choice([i for i in range(len(bucket)) if i != previous])
        setattr(self, state_attr, index)
        return bucket[index]

    @staticmethod
    def _try_math(text: str) -> str | None:
        """Evaluate simple arithmetic in `text`, returning "expr = value" or None.

        Only numeric literals and +, -, *, /, %, () nodes are allowed, so
        this never executes arbitrary code.
        """
        expr = text.replace(" ", "").replace("?", "")
        if not re.fullmatch(r"[0-9+\-*/().%]+", expr):
            return None
        if not any(c in expr for c in "+-*/%"):
            return None
        try:
            node = ast.parse(expr, mode="eval")
            # Only allow number and arithmetic nodes.
            for n in ast.walk(node):
                if not isinstance(
                    n, (ast.Expression, ast.Constant, ast.BinOp, ast.UnaryOp,
                        ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod)
                ):
                    return None
                if isinstance(n, ast.Constant) and not isinstance(n.value, (int, float)):
                    return None
            result = eval(compile(node, "<string>", "eval"), {"__builtins__": {}}, {})  # noqa: S307
            if isinstance(result, (int, float)):
                return f"{expr} = {result:g}"
        except Exception:
            return None
        return None

    def _open_app(self, target: str) -> dict[str, Any]:
        """Open `target` via the app launcher, or fall back to a document match.

        Tries the app launcher first, then the document index, then a bare
        launch attempt. Returns the resulting action/response dict.
        """
        if is_known_app(target, self.config):
            result = open_app(target, self.config)
            _log().info("Opening app %r: %s", target, result["message"])
            return {"action": "open_app", "response": result["message"]}

        doc = open_doc(target)
        if doc["success"]:
            _log().info("Opening doc for %r: %s", target, doc["message"])
            return {"action": "open_doc", "response": doc["message"]}

        result = open_app(target, self.config)
        if result["success"]:
            _log().info("Opening app %r (bare): %s", target, result["message"])
            return {"action": "open_app", "response": result["message"]}
        _log().warning("Nothing found to open for %r.", target)
        return {
            "action": "chat",
            "response": f"I couldn't find an app or file called '{target}'.",
        }

    def _search_docs(self, target: str) -> dict[str, Any]:
        results = search_docs(target)
        _log().info("Search docs %r: %d match(es).", target, len(results))
        return {"action": "search_docs", "response": self._format_results(results)}

    @staticmethod
    def _format_results(results: list[dict]) -> str:
        """Render up to five search results as a short newline-joined list."""
        if not results:
            return "No matching files found."
        lines = [f"- {item['filename']}  ({item['path']})" for item in results[:5]]
        return "\n".join(lines)

    def _llm_or_fallback(self, text: str) -> dict[str, Any]:
        """Classify `text` with the LLM, or return a graceful fallback reply.

        Falls back to a chat message when the model isn't configured or a
        call fails, so Jarvis never errors out to the user.
        """
        llm = _get_llm(self.config)
        api_key = (llm.get("api_key") or "").strip()
        base_url = (llm.get("base_url") or "").strip()
        model = (llm.get("model") or "").strip()
        if not api_key or not base_url or not model:
            return {"action": "chat", "response": "I didn't understand that command."}
        try:
            decision = self._classify_with_llm(text, base_url, model, api_key)
        except Exception as exc:
            _log().warning("LLM classify failed for %r: %r", text, exc)
            return {"action": "chat", "response": "I'm not sure what you mean."}
        return self._execute_decision(decision)

    def _classify_with_llm(
        self, text: str, base_url: str, model: str, api_key: str
    ) -> dict:
        """Ask the OpenAI-compatible endpoint to classify `text` as JSON.

        Raises on HTTP/parse errors so the caller can fall back gracefully.
        """
        import requests

        url = base_url.rstrip("/") + "/chat/completions"
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
        }
        response = requests.post(
            url,
            json=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=30,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return self._parse_decision(content)

    @staticmethod
    def _parse_decision(content: str) -> dict:
        """Parse the classifier's JSON reply, tolerating fenced code blocks."""
        cleaned = content.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        parsed = json.loads(cleaned)
        if not isinstance(parsed, dict):
            raise ValueError("Classifier returned a non-object JSON value")
        return parsed

    def _execute_decision(self, decision: dict) -> dict[str, Any]:
        """Turn a classifier decision dict into a real action/response result."""
        action = decision.get("action")
        target = decision.get("target")

        if action == "open_app" and isinstance(target, str) and target.strip():
            return self._open_app(target.strip())

        if action == "search_docs" and isinstance(target, str) and target.strip():
            return self._search_docs(target.strip())

        if action == "reindex":
            return {"action": "reindex", "response": reindex(self.config)}

        reply = decision.get("reply")
        if isinstance(reply, str) and reply.strip():
            return {"action": "chat", "response": reply.strip()}

        return {"action": "chat", "response": "I'm not sure what you mean."}