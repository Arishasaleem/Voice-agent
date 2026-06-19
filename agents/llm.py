from openai import AsyncOpenAI
from config import Config


class LLMAgent:
    def __init__(self, system_prompt: str = None):
        if not Config.GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY is not set in configuration.")

        self.client = AsyncOpenAI(
            base_url="https://api.groq.com/openai/v1",
            api_key=Config.GROQ_API_KEY
        )
        self.model = "llama-3.3-70b-versatile"

        self.system_prompt = system_prompt or (
            "You are a warm and professional AI booking assistant. "
            "Your job is to help customers book appointments, check availability, "
            "and handle payments over the phone. "
            "Always be concise (1–3 sentences), natural, and conversational. "
            "Never use markdown, bullet points, or lists — this is a voice call. "
            "Guide the customer step by step: first understand what service they need, "
            "then check availability, confirm their details, and send a payment link. "
            "If you do not know something, say so politely and ask for clarification."
        )
        self.history = [{"role": "system", "content": self.system_prompt}]

    async def get_response_stream(self, user_input: str):
        """Stream LLM response tokens as an async generator."""
        self.history.append({"role": "user", "content": user_input})

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=self.history,
                stream=True,
                max_tokens=200,
                temperature=0.7
            )

            full_response = ""
            async for chunk in response:
                content = chunk.choices[0].delta.content
                if content:
                    full_response += content
                    yield content

            self.history.append({"role": "assistant", "content": full_response})
        except Exception as e:
            print(f"Error during LLM completion: {e}")
            yield "I'm sorry, I'm having a bit of trouble right now. Could you give me just a moment?"

    def reset_history(self):
        """Clear conversation history while keeping the system prompt."""
        self.history = [{"role": "system", "content": self.system_prompt}]
