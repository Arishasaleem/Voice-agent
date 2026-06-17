import os
import json
import base64
import asyncio
from fastapi import FastAPI, WebSocket, Response
from fastapi.responses import HTMLResponse
from config import Config
from agents.orchestrator import Orchestrator

app = FastAPI()

@app.api_route("/incoming-call", methods=["GET", "POST"])
async def incoming_call():
    """
    Twilio voice webhook endpoint. Returns TwiML instructions 
    directing Twilio to establish a WebSocket audio stream with us.
    """
    ngrok_url = Config.NGROK_URL or ""
    # Strip protocol prefix to get the hostname
    websocket_domain = ngrok_url.replace("https://", "").replace("http://", "")
    
    # Twilio requires a secure wss:// URL for WebSockets
    websocket_url = f"wss://{websocket_domain}/media-stream"
    
    twiml_response = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{websocket_url}" />
    </Connect>
</Response>
"""
    print(f"Incoming call webhook triggered. Streaming to: {websocket_url}")
    return Response(content=twiml_response, media_type="application/xml")

@app.websocket("/media-stream")
async def media_stream(websocket: WebSocket):
    """
    WebSocket handler for Twilio media stream. 
    Receives raw base64-encoded mulaw audio chunks from Twilio and passes them to the Orchestrator,
    and streams base64-encoded mulaw audio from ElevenLabs back to Twilio.
    """
    await websocket.accept()
    print("Twilio WebSocket connection established.")
    
    stream_sid = None
    orchestrator = None

    async def send_to_twilio(audio_bytes, clear=False):
        nonlocal stream_sid
        if not stream_sid:
            return
            
        try:
            if clear:
                # Tell Twilio to flush currently playing/buffered audio
                clear_msg = {
                    "event": "clear",
                    "streamSid": stream_sid
                }
                await websocket.send_json(clear_msg)
                print("Sent 'clear' buffer request to Twilio")
            elif audio_bytes:
                # Package and send audio payload to Twilio
                payload = base64.b64encode(audio_bytes).decode("utf-8")
                media_msg = {
                    "event": "media",
                    "streamSid": stream_sid,
                    "media": {
                        "payload": payload
                    }
                }
                await websocket.send_json(media_msg)
        except Exception as e:
            print(f"Error sending payload to Twilio: {e}")

    orchestrator = Orchestrator(send_to_twilio_cb=send_to_twilio)

    try:
        async for message in websocket.iter_text():
            data = json.loads(message)
            event = data.get("event")

            if event == "start":
                stream_sid = data["start"]["streamSid"]
                print(f"Media stream started. Stream SID: {stream_sid}")
                
                await orchestrator.start()
                
                # Instantly trigger initial Welcome Greeting from LLM -> TTS to welcome the caller
                orchestrator.speaking_task = asyncio.create_task(
                    orchestrator.respond("Hello! A caller has just connected. Please greet them warmly and ask how you can assist them.")
                )

            elif event == "media":
                payload = data["media"]["payload"]
                audio_chunk = base64.b64decode(payload)
                await orchestrator.handle_audio_chunk(audio_chunk)

            elif event == "stop":
                print(f"Media stream stopped. Stream SID: {stream_sid}")
                break
    except Exception as e:
        print(f"Error in media stream loop: {e}")
    finally:
        if orchestrator:
            await orchestrator.close()
        print("Twilio WebSocket connection closed.")

if __name__ == "__main__":
    import uvicorn
    # Use config port, default to 8000
    print(f"Starting server on port {Config.PORT}...")
    uvicorn.run(app, host="0.0.0.0", port=Config.PORT)
