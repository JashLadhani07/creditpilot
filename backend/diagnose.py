"""Run: python diagnose.py   Shows why the assistant would fall back to offline answers."""
import os
from pathlib import Path
from dotenv import load_dotenv
env = Path(__file__).resolve().parent / ".env"
before = os.getenv("GEMINI_API_KEY")
load_dotenv(env)
import assistant, rag

print(".env found:", env.exists(), f"({env})")
print("API key configured:", bool(os.getenv("GEMINI_API_KEY")), "| set in the terminal (overrides .env):", before is not None)
found = rag.search("how do I dispute")
print("Retrieval:", found["method"], "| chunks:", len(found["results"]), "| vector error:", found["error"])
if os.getenv("GEMINI_API_KEY"):
    try:
        reply = assistant.call_gemini([{"role": "user", "parts": [{"text": "Use the overview tool."}]}])
        print("Gemini request OK. Model:", assistant.call_gemini.model, "| tool requested:", any("functionCall" in p for p in reply["parts"]))
    except Exception as e:
        print("Gemini request FAILED:", assistant.explain(e))
