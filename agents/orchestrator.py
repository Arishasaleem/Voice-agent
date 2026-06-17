import asyncio
from agents.stt import DeepgramSTT
from agents.llm import LLMAgent
from agents.tts import ElevenLabsTTS

class Orchestrator:
    def __init__(self, send_to_twilio_cb):
        """
        send_to_twilio_cb: async function that accepts (audio_bytes, clear=False)
        """
        self.send_to_twilio_cb = send_to_twilio_cb
        self.llm = LLMAgent()
        self.stt = DeepgramSTT(callback=self.handle_transcript)
        self.tts = ElevenLabsTTS()
        
        self.transcript_buffer = []
        self.speaking_task = None
        self.is_speaking = False

    async def start(self):
        """Start the STT module"""
        await self.stt.connect()

    async def handle_audio_chunk(self, chunk: bytes):
        """Process incoming raw audio chunk from Twilio"""
        await self.stt.send_audio(chunk)

    async def handle_transcript(self, transcript: str, is_final: bool, speech_final: bool):
        """Callback from STT when user speech is transcribed"""
        # Interruption handling: if user interrupts while agent is speaking
        if self.is_speaking and transcript.strip():
            await self.handle_interruption()
            
        if is_final:
            self.transcript_buffer.append(transcript)
            
        # If user finishes the sentence, generate response
        if speech_final and self.transcript_buffer:
            user_input = " ".join(self.transcript_buffer).strip()
            self.transcript_buffer.clear()
            if user_input:
                print(f"User utterance finished: '{user_input}'")
                # Cancel previous speaking task if it's somehow still running
                if self.speaking_task and not self.speaking_task.done():
                    self.speaking_task.cancel()
                self.speaking_task = asyncio.create_task(self.respond(user_input))

    async def respond(self, user_input: str):
        self.is_speaking = True
        try:
            # Create a queue to pipe text chunks from LLM to TTS
            text_queue = asyncio.Queue()
            
            # Sub-task to run LLM streaming and push text chunks into the queue
            async def run_llm_stream():
                try:
                    async for text_chunk in self.llm.get_response_stream(user_input):
                        if not self.is_speaking:
                            break
                        await text_queue.put(text_chunk)
                except Exception as e:
                    print(f"Error streaming LLM to queue: {e}")
                finally:
                    await text_queue.put(None) # Sentinel to stop TTS generator

            llm_task = asyncio.create_task(run_llm_stream())

            # Generator to yield text from the queue
            async def text_generator():
                while True:
                    chunk = await text_queue.get()
                    if chunk is None:
                        break
                    yield chunk

            # Stream TTS audio chunks from ElevenLabs and send to Twilio
            async for audio_chunk in self.tts.stream_tts(text_generator()):
                if not self.is_speaking: # Interrupted during playback
                    break
                await self.send_to_twilio_cb(audio_chunk)

            await llm_task

        except asyncio.CancelledError:
            print("Response task was cancelled (interrupted).")
        except Exception as e:
            print(f"Orchestrator respond error: {e}")
        finally:
            self.is_speaking = False
            self.speaking_task = None

    async def handle_interruption(self):
        """Immediately stop the speaking task and tell Twilio to clear audio buffers"""
        print("Barge-in detected! Interrupting agent speech.")
        self.is_speaking = False
        if self.speaking_task and not self.speaking_task.done():
            self.speaking_task.cancel()
            self.speaking_task = None
        # Send clear command to Twilio
        await self.send_to_twilio_cb(None, clear=True)

    async def close(self):
        """Close connection handles"""
        if self.speaking_task and not self.speaking_task.done():
            self.speaking_task.cancel()
        await self.stt.close()
