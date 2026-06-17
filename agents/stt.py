import asyncio
import json
import websockets
from config import Config

class DeepgramSTT:
    def __init__(self, callback):
        self.callback = callback
        self.ws = None
        # Deepgram stream options:
        # encoding: mulaw, sample_rate: 8000, channels: 1, model: nova-2-phonecall
        # interim_results: true, endpointing: 400 (marks end of speech automatically)
        self.uri = "wss://api.deepgram.com/v1/listen?model=nova-2-phonecall&encoding=mulaw&sample_rate=8000&channels=1&interim_results=true&endpointing=400&utterance_end_ms=1000"
        self.receiver_task = None

    async def connect(self):
        if not Config.DEEPGRAM_API_KEY:
            raise ValueError("DEEPGRAM_API_KEY is not set in configuration.")
            
        headers = {
            "Authorization": f"Token {Config.DEEPGRAM_API_KEY}"
        }
        print("Connecting to Deepgram STT websocket...")
        self.ws = await websockets.connect(self.uri, additional_headers=headers)
        print("Connected to Deepgram STT!")
        self.receiver_task = asyncio.create_task(self._receive_loop())

    async def send_audio(self, chunk: bytes):
        if self.ws:
            try:
                await self.ws.send(chunk)
            except Exception as e:
                print(f"Error sending audio to Deepgram: {e}")

    async def _receive_loop(self):
        try:
            async for message in self.ws:
                data = json.loads(message)
                
                # Extract transcript details
                channel = data.get("channel", {})
                alternatives = channel.get("alternatives", [{}])
                transcript = alternatives[0].get("transcript", "")
                
                # Check for finality indicators
                is_final = data.get("is_final", False)
                speech_final = data.get("speech_final", False)
                
                if transcript.strip():
                    await self.callback(transcript, is_final=is_final, speech_final=speech_final)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            print(f"Deepgram connection error in receive loop: {e}")

    async def close(self):
        print("Closing Deepgram STT connection...")
        if self.ws:
            try:
                await self.ws.send(json.dumps({"type": "CloseStream"}))
            except Exception:
                pass
            await self.ws.close()
            self.ws = None
        if self.receiver_task:
            self.receiver_task.cancel()
            try:
                await self.receiver_task
            except asyncio.CancelledError:
                pass
            self.receiver_task = None
