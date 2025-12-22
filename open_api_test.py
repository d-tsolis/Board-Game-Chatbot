from dotenv import load_dotenv
from openai import OpenAI
import os

load_dotenv()

client = OpenAI()
model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

resp = client.responses.create(
    model=model,
    input="Say hello in one sentence."
)

print(resp.output_text)
