import os
from dotenv import load_dotenv

# Load env variables from .env
load_dotenv(override=True)

class Config:
    # ── Supabase ────────────────────────────────────────────────────────────
    SUPABASE_URL = os.getenv("SUPABASE_URL", "")
    SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")

    # ── Stripe ──────────────────────────────────────────────────────────────
    STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "")

    # ── Vapi ────────────────────────────────────────────────────────────────
    VAPI_API_KEY = os.getenv("VAPI_API_KEY", "")

    # ── ElevenLabs (TTS – kept intact) ──────────────────────────────────────
    ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
    _raw_voice = os.getenv("ELEVENLABS_VOICE_ID", "")
    ELEVENLABS_VOICE_ID = (
        "pNInz6obpgDQGcFmaJgB"
        if (not _raw_voice or _raw_voice in ["your_voice_id", "inGcvmoPgbvKUk9uCvHu"])
        else _raw_voice
    )

    # ── LLM (optional – kept for future use) ────────────────────────────────
    GROQ_API_KEY   = os.getenv("GROQ_API_KEY", "")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

    # ── Server ──────────────────────────────────────────────────────────────
    PORT     = int(os.getenv("PORT", 8000))
    BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
