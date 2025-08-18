import requests
from langgraph.graph import StateGraph, END
from typing import TypedDict
from groq import Groq
import os
import json

# Load Groq client
os.environ["GROQ_API_KEY"] = os.getenv("GROQ_API_KEY", "your_api_key_here")
client = Groq(api_key=os.environ["GROQ_API_KEY"])

API_URL = "http://127.0.0.1:8000/analyze_pdfs"

class State(TypedDict):
    file_paths: list[str]
    analysis: str

def translate_to_hindi(text: str) -> str:
    """Uses Groq model to translate text to Hindi"""
    prompt = f"Translate the following text to Hindi:\n\n{text}"
    resp = client.chat.completions.create(
        model="gemma2-9b-it",  # smaller for translation
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3
    )
    return resp.choices[0].message.content

def analyze_files(state: State) -> State:
    files = [("files", (open(fp, "rb"))) for fp in state["file_paths"]]
    resp = requests.post(API_URL, files=files)
    data = resp.json()
    #print(data)
    messages = []
    for r in data:
        try:
            parsed = json.loads(r["analysis"])
            if parsed.get("investmentTags"):
                messages.append(
                    f"📌 {r['filename']} is a investment related  document\n"
                    f"investmenttag: {parsed['investmentTags']}\n"
                    f"Keywords: {parsed['keywords']}"
                )
            else:
                # Non-investment related → Translate raw text to Hindi
                hindi_text = translate_to_hindi(r["raw_text"])
                messages.append(
                    f"📌 {r['filename']} is NOT investment related document.\n"
                    f"📝 Hindi Translation:\n{hindi_text}"
                )
        except Exception:
            messages.append(f"⚠️ Could not parse analysis for {r['filename']}: {r['analysis']}")

    return {"file_paths": state["file_paths"], "analysis": "\n\n".join(messages)}

# Build LangGraph
graph = StateGraph(State)
graph.add_node("analyze", analyze_files)
graph.set_entry_point("analyze")
graph.add_edge("analyze", END)
app = graph.compile()

if __name__ == "__main__":
    input_state = {"file_paths": ["sample.pdf"]}
    result = app.invoke(input_state)
    print(result["analysis"])
