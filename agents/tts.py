import asyncio
import base64
import json
import websockets
from config import Config

class ElevenLabsTTS:
    def __init__(self):
        self.voice_id = Config.ELEVENLABS_VOICE_ID or "inGcvmoPgbvKUk9uCvHu"
        self.api_key = Config.ELEVENLABS_API_KEY
        # Use ulaw_8000 which is Twilio's native format to prevent transcoding latency
        self.uri = f"wss://api.elevenlabs.io/v1/text-to-speech/{self.voice_id}/stream-input?model_id=eleven_turbo_v2&output_format=ulaw_8000"

    async def stream_tts(self, text_generator):
        """
        Takes an async generator of text and yields raw mulaw audio bytes.
        """
        if not self.api_key:
            raise ValueError("ELEVENLABS_API_KEY is not set in configuration.")

        headers = {
            "xi-api-key": self.api_key
        }

        try:
            async with websockets.connect(self.uri, additional_headers=headers) as ws:
                # Send the initial configurations with xi_api_key inside the payload as well
                init_msg = {
                    "text": " ",
                    "voice_settings": {
                        "stability": 0.5,
                        "similarity_boost": 0.8
                    },
                    "generation_config": {
                        "chunk_length_schedule": [120, 160, 250, 290]
                    },
                    "xi_api_key": self.api_key
                }
                await ws.send(json.dumps(init_msg))

                # Queue to store incoming audio bytes from the receive loop
                audio_queue = asyncio.Queue()

                # Separate task to receive audio from ElevenLabs WebSocket
                async def receive_loop():
                    try:
                        async for message in ws:
                            data = json.loads(message)
                            audio_base64 = data.get("audio")
                            if audio_base64:
                                audio_bytes = base64.b64decode(audio_base64)
                                await audio_queue.put(audio_bytes)
                            if data.get("isFinal"):
                                break
                    except Exception as e:
                        print(f"ElevenLabs TTS receive error: {e}")
                    finally:
                        # Send sentinel to stop the generator
                        await audio_queue.put(None)

                receiver_task = asyncio.create_task(receive_loop())

                # Task to send LLM text chunks to ElevenLabs WebSocket
                try:
                    async for text_chunk in text_generator:
                        if text_chunk and text_chunk.strip():
                            send_msg = {
                                "text": text_chunk,
                                "try_trigger_generation": True
                            }
                            await ws.send(json.dumps(send_msg))
                    
                    # Notify ElevenLabs that the text stream is finished
                    end_msg = {"text": ""}
                    await ws.send(json.dumps(end_msg))
                except Exception as e:
                    print(f"ElevenLabs TTS send error: {e}")

                # Read and yield audio chunks as they are received
                while True:
                    audio_chunk = await audio_queue.get()
                    if audio_chunk is None:
                        break
                    yield audio_chunk

                await receiver_task

        except Exception as e:
            print(f"Failed to connect or stream from ElevenLabs: {e}")
