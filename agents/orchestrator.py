"""
orchestrator.py

In the Vapi-based architecture, the Orchestrator no longer manages
audio streams directly — Vapi handles STT, LLM routing, and TTS internally.

This module now acts as a lightweight helper that:
  - Holds the LLM agent for any server-side reasoning (optional)
  - Provides the ElevenLabs TTS client if needed for custom audio injection
  - Can be extended to coordinate multi-step booking flows
"""

from agents.llm import LLMAgent
from agents.tts import ElevenLabsTTS


class Orchestrator:
    """
    Lightweight coordinator for the AI Voice Booking System.

    In the Vapi architecture:
      • STT  → handled by Vapi (cloud-side)
      • LLM  → handled by Vapi (cloud-side, with tool calls routed to /api/vapi/tools)
      • TTS  → handled by Vapi (using the configured ElevenLabs voice)

    The Orchestrator is kept here for any server-side reasoning or
    custom audio-injection scenarios you may add later.
    """

    def __init__(self):
        self.llm = LLMAgent()
        self.tts = ElevenLabsTTS()

    async def get_llm_response(self, user_input: str) -> str:
        """
        Run a full (non-streaming) LLM call and return the complete response text.
        Useful for server-side logic that doesn't need streaming.
        """
        full_response = ""
        async for chunk in self.llm.get_response_stream(user_input):
            full_response += chunk
        return full_response

    async def stream_tts(self, text: str):
        """
        Yield raw audio bytes from ElevenLabs for the given text.
        Can be used for custom audio injection outside of Vapi if needed.
        """
        async def _text_gen():
            yield text

        async for audio_chunk in self.tts.stream_tts(_text_gen()):
            yield audio_chunk
