# Voice Call Agent Project Documentation

## Project Overview

**Project Name**: Voice Call Agent  
**Description**: A real-time AI-powered voice agent that can receive and make phone calls. It listens to the caller (Speech-to-Text), understands intent using an LLM, responds intelligently (possibly using tools like calendar, database, CRM), and speaks back naturally (Text-to-Speech).

**Use Cases**:
- Customer support
- Appointment booking / scheduling
- Sales outreach / qualification
- Personal assistant
- Automated surveys or reminders

**Key Requirements**:
- Low-latency bidirectional audio streaming
- Natural conversation flow (handle interruptions, context, multi-turn)
- Tool/function calling integration
- Reliable telephony (inbound + outbound)
- Scalable and production-ready architecture

## High-Level Architecture

```
Caller (Phone) <--> Twilio (PSTN + Media Streams WebSocket)
                     |
                     v
               Backend Server (FastAPI / Node.js)
                     |
          +----------+----------+
          |                     |
       STT Engine           LLM Brain (with Tools)
          |                     |
          +----------+----------+
                     |
                  TTS Engine
                     |
                     v
               Audio back to Caller via Twilio
```

**Data Flow**:
1. Inbound call → Twilio webhook → Media Stream WebSocket
2. Audio chunks → Real-time STT → Transcript
3. Transcript → LLM (with conversation history + system prompt)
4. LLM decides response + tool calls (if any)
5. Text response → TTS → Audio stream back to Twilio
6. Handle hang-up, silence, interruptions

## Tech Stack (Recommended)

### Core Stack (Production-Friendly + Free Tier Available)

| Component          | Technology                          | Reason / Alternatives                          | Free Tier / Cost |
|--------------------|-------------------------------------|------------------------------------------------|------------------|
| **Telephony**      | Twilio (Phone Numbers + Media Streams) | Industry standard, easy WebSocket streaming | Trial credits + pay-per-minute |
| **STT**            | Deepgram (Live) or AssemblyAI       | Low latency, high accuracy                     | Deepgram $200 credit |
| **LLM**            | Groq (Llama 3.1) or OpenAI GPT-4o / Claude | Fast inference, tool calling                   | Groq generous free tier |
| **TTS**            | ElevenLabs or Deepgram TTS          | Most natural voices, streaming support         | ElevenLabs 10k chars/mo |
| **Backend**        | Python + FastAPI + WebSockets       | Async support, easy to scale                   | Free |
| **Orchestration**  | Custom or Pipecat / LiveKit Agents  | Handles streaming, VAD, interruptions          | Open-source |
| **Local Dev**      | Ollama + Faster-Whisper + Piper TTS | Zero cost for testing                          | Completely free |

### Alternative Fully Open-Source Stack
- **Telephony**: Asterisk / FreeSWITCH + SIP
- **Framework**: LiveKit Agents or Pipecat
- **STT**: Faster-Whisper (local)
- **LLM**: Ollama (Llama 3.1 8B/70B)
- **TTS**: Piper or Coqui TTS
- **Deployment**: Docker + VPS (Oracle Cloud Free Tier)

### Other Tools
- **Environment**: Python 3.10+, `dotenv`, `uvicorn`
- **State Management**: Redis (optional)
- **Vector Memory**: ChromaDB or LangChain (long-term memory)
- **Monitoring**: Logging + Sentry
- **Testing**: ngrok for local exposure

## Prerequisites

1. Basic Python knowledge
2. Accounts:
   - Twilio (phone number)
   - Deepgram / AssemblyAI
   - Groq / OpenAI / Anthropic
   - ElevenLabs
3. Tools: Git, VS Code, ngrok (local testing)

## Step-by-Step Implementation Guide

### 1. Project Setup
```bash
mkdir voice-call-agent && cd voice-call-agent
python -m venv venv
source venv/bin/activate
pip install fastapi uvicorn twilio websockets deepgram-sdk openai elevenlabs python-dotenv asyncio
```

Create `.env` file with all API keys.

### 2. Twilio Configuration
- Buy a phone number in Twilio Console
- Set Voice Webhook to your server URL `/incoming-call`
- Use ngrok for local development: `ngrok http 8000`

### 3. Basic Server (`app.py`)
(See detailed code in repository or below)

### 4. Core Pipeline
- WebSocket handler for Twilio Media Streams
- Real-time STT with Deepgram
- LLM conversation with history
- Streaming TTS response
- Audio playback back to caller

### 5. Key Code Snippets

**Basic Incoming Call Handler**:
```python
from fastapi import FastAPI, WebSocket
from twilio.twiml.voice_response import VoiceResponse, Connect

@app.get("/incoming-call")
async def incoming_call():
    response = VoiceResponse()
    connect = Connect()
    connect.stream(url="wss://your-ngrok-url/media-stream")
    response.append(connect)
    return str(response)
```

**Media Stream WebSocket** (skeleton):
```python
@app.websocket("/media-stream")
async def media_stream(websocket: WebSocket):
    await websocket.accept()
    # Initialize STT, LLM, TTS clients
    # Buffer audio, transcribe, generate response, send audio
    pass
```

## Free Resources Summary

- **Twilio**: Trial credits + free phone number
- **Deepgram**: $200 free credit
- **Groq**: Generous free Llama inference
- **ElevenLabs**: 10,000 characters/month
- **Ollama**: Local LLM (recommended for dev)
- **Pipecat / LiveKit**: Open-source frameworks

## Advanced Features

- Tool calling / Function calling (calendar, CRM, database)
- Voice activity detection (VAD) & interruption handling
- Outbound calls via Twilio REST API
- Conversation memory & personalization
- Call recording & analytics
- Multi-language support
- Voice cloning

## Deployment

- Platforms: Render, Fly.io, Railway, AWS
- Dockerize the application
- Use Redis for scaling
- Monitor costs (Twilio minutes + API usage)

## Security & Compliance

- Validate Twilio signatures
- GDPR / consent for recording
- Rate limiting
- Secure API keys

## Project Structure

```
voice-call-agent/
├── app.py                 # Main FastAPI server
├── config.py              # Settings & env
├── agents/
│   ├── stt.py
│   ├── llm.py
│   ├── tts.py
│   └── orchestrator.py
├── tools/                 # Function calling tools
├── utils/
├── .env
├── requirements.txt
└── README.md
```

## Next Steps After Voice Agent

1. WhatsApp Agent (Twilio WhatsApp)
2. Email Reader & Sender (Gmail API / IMAP + SMTP)
3. Unified multi-channel agent

## Resources & References

- Twilio Media Streams Docs
- Deepgram + Twilio examples
- ElevenLabs Voice AI guides
- Pipecat Framework (GitHub)
- LiveKit Agents

---

**Version**: 1.0  
**Date**: June 2026  
**Author**: Grok + User Collaboration

This document is designed to be self-contained so that any LLM (like Claude) can understand the full scope and help implement or extend the project.
```

