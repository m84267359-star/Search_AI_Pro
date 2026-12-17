import os
import time
from threading import Lock

from dotenv import load_dotenv

load_dotenv()

ECONOMY_MODEL = os.getenv(
    "GEMINI_ECONOMY_MODEL",
    "gemini-3.1-flash-lite"
)

BACKUP_MODEL = os.getenv(
    "GEMINI_BACKUP_MODEL",
    "gemini-3.5-flash"
)

BALANCED_MODEL = os.getenv(
    "GEMINI_BALANCED_MODEL",
    "gemini-3.5-flash"
)

PERFORMANCE_MODEL = os.getenv(
    "GEMINI_PERFORMANCE_MODEL",
    "gemini-3.7-flash"
)

ADVANCED_MODEL = os.getenv(
    "GEMINI_ADVANCED_MODEL",
    "gemini-3.8-flash"
)

# Labels are tied to actual provider IDs, not routing roles.
MODEL_LABELS = {"auto": "Auto - Token Efficient"}
for _model in (ECONOMY_MODEL, BACKUP_MODEL, BALANCED_MODEL, PERFORMANCE_MODEL, ADVANCED_MODEL):
    MODEL_LABELS[_model] = _model.replace("gemini-", "Gemini ", 1).replace("flash-lite", "Flash-Lite").replace("flash", "Flash")

# NEXUS_MODEL_PROFILES_V3_2B
# Profiles are local selection IDs, not provider model IDs. Experimental
# models are excluded from the default list and from automatic routing.
EXPERIMENTAL_PROFILES = {
    "gemini-4-hydrogen-low": ("gemini-4-hydrogen", "low", "Gemini 4 Hydrogen - Low"),
    "gemini-4-hydrogen-medium": ("gemini-4-hydrogen", "medium", "Gemini 4 Hydrogen - Medium"),
    "gemini-4-hydrogen-high": ("gemini-4-hydrogen", "high", "Gemini 4 Hydrogen - High"),
    "gemini-4-hydrogen-xhigh": ("gemini-4-hydrogen", "xhigh", "Gemini 4 Hydrogen - XHigh"),
    "gemini-4-carbon": ("gemini-4-carbon", None, "Gemini 4 Carbon"),
    "gemini-4-argon": ("gemini-4-argon", None, "Gemini 4 Argon"),
    "gemini-4-neon": ("gemini-4-neon", None, "Gemini 4 Neon"),
}
_enabled_profiles = {v.strip() for v in os.getenv("NEXUS_EXPERIMENTAL_MODELS", "").split(",") if v.strip()}
for _profile in _enabled_profiles.intersection(EXPERIMENTAL_PROFILES):
    MODEL_LABELS[_profile] = EXPERIMENTAL_PROFILES[_profile][2]


def provider_model_id(model):
    return EXPERIMENTAL_PROFILES.get(model, (model, None, model))[0]


def explicit_thinking_level(model):
    return EXPERIMENTAL_PROFILES.get(model, (model, None, model))[1]


MODELS = set(MODEL_LABELS)

cooldowns = {}
cooldown_lock = Lock()


def enabled(name, default="true"):
    return os.getenv(name, default).lower() == "true"


def mark_unavailable(model):
    seconds = int(
        os.getenv("MODEL_COOLDOWN_SECONDS", "120")
    )

    with cooldown_lock:
        cooldowns[provider_model_id(model)] = time.monotonic() + seconds


def is_available(model):
    with cooldown_lock:
        return time.monotonic() >= cooldowns.get(provider_model_id(model), 0)


def normalize_saved_model(model):
    return model if isinstance(model, str) and model in MODELS else "auto"


def fallback_enabled(selected):
    return enabled("MODEL_FALLBACK_ENABLED") and (
        selected == "auto" or enabled("MODEL_MANUAL_FALLBACK", "false")
    )


def get_model_candidates(selected="auto"):
    if not isinstance(selected, str) or selected not in MODELS:
        raise ValueError("Invalid model selected")
    if selected != "auto" and not fallback_enabled(selected):
        return [selected] if is_available(selected) else []
    candidates = [ECONOMY_MODEL, BACKUP_MODEL, BALANCED_MODEL, PERFORMANCE_MODEL]
    if enabled("ALLOW_ADVANCED_IN_AUTO", "false"):
        candidates.append(ADVANCED_MODEL)
    candidates = [m for m in candidates if m in MODELS and m not in EXPERIMENTAL_PROFILES and not m.startswith("gemini-4-")]
    if selected != "auto":
        candidates.insert(0, selected)
    candidates = [m for m in dict.fromkeys(candidates) if is_available(m)]
    if not fallback_enabled(selected):
        return candidates[:1]
    return candidates[:max(1, int(os.getenv("MAX_MODEL_ATTEMPTS", "4")))]


def can_fallback(error):
    code = getattr(error, "code", None)

    try:
        code = int(code)
    except (ValueError, TypeError):
        return False

    return code in (404, 429, 500, 502, 503, 504)
