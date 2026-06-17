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
            "You are a friendly, helpful voice assistant named Alex on a real-time phone call. "
            "Your answers should be extremely short, conversational, and direct (1-3 sentences max). "
            "Never use bullet points, markdown formatting, lists, or headers. "
            "Speak naturally like a human agent, incorporating slight conversational pauses (e.g., 'well', 'let's see') when appropriate. "
            "Do not output any silent actions like *nodding* or *laughing*."
        )
        self.history = [{"role": "system", "content": self.system_prompt}]

    async def get_response_stream(self, user_input: str):
        self.history.append({"role": "user", "content": user_input})
        
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=self.history,
                stream=True,
                max_tokens=150,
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
            yield "I am sorry, I am having trouble connecting to my brain right now."
