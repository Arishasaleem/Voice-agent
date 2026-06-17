import os
from dotenv import load_dotenv

# Load env variables from .env
load_dotenv(override=True)

class Config:
    TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
    TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
    TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER")
    
    DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")
    
    GROQ_API_KEY = os.getenv("GROQ_API_KEY")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    
    ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")
    _raw_voice = os.getenv("ELEVENLABS_VOICE_ID")
    ELEVENLABS_VOICE_ID = "pNInz6obpgDQGcFmaJgB" if (not _raw_voice or _raw_voice in ["your_voice_id", "inGcvmoPgbvKUk9uCvHu"]) else _raw_voice
    
    NGROK_URL = os.getenv("NGROK_URL")
    PORT = int(os.getenv("PORT", 8000))
