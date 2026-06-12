import os
import re
import json
import datetime
from pathlib import Path
from dotenv import load_dotenv
import traceback

# Load environment variables from a local .env file if present
load_dotenv()

import gradio as gr
from huggingface_hub import InferenceClient
from pypdf import PdfReader
from fpdf import FPDF

# =====================================
# Load Environment Variables & Paths
# =====================================

HF_TOKEN = os.getenv("HF_TOKEN")

DATA_DIR = Path("data")
DOWNLOADS_DIR = DATA_DIR / "downloads"
DATA_DIR.mkdir(exist_ok=True)
DOWNLOADS_DIR.mkdir(exist_ok=True)

PROGRESS_FILE = DATA_DIR / "progress.json"
HISTORY_FILE = DATA_DIR / "history.json"

# =====================================
# Hugging Face Setup & Model Constants
# =====================================
DEFAULT_MODEL = "meta-llama/Llama-3.1-8B-Instruct"
FALLBACK_MODEL = "meta-llama/Llama-3.1-8B-Instruct"

# =====================================
# Startup Diagnostics
# =====================================
print("=" * 40)
print("AstraLearn AI Startup Diagnostics")
print("=" * 40)
token_loaded = "YES" if HF_TOKEN and HF_TOKEN != "hf_your_token_here" else "NO"
print(f"HF_TOKEN loaded: {token_loaded}")
print(f"Model name: {DEFAULT_MODEL}")
client_init = "NO"
if HF_TOKEN and HF_TOKEN != "hf_your_token_here":
    try:
        test_client = InferenceClient(api_key=HF_TOKEN)
        client_init = "YES"
    except Exception as e:
        client_init = f"NO (Error: {e})"
print(f"Inference client initialized successfully: {client_init}")
print("=" * 40)

def get_hf_token():
    """Load the HF token from environment or return empty string."""
    return HF_TOKEN or ""

# =====================================
# Helper Database Logs functions
# =====================================
def load_json_file(file_path, default_value):
    if not file_path.exists():
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(default_value, f, indent=4)
        return default_value
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default_value

def save_json_file(file_path, data):
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

def save_progress_log(subject, topic, duration, activity_type):
    logs = load_json_file(PROGRESS_FILE, [])
    logs.append({
        "date": datetime.date.today().isoformat(),
        "subject": subject,
        "topic": topic,
        "duration": float(duration) if duration else 0.0,
        "activity": activity_type
    })
    save_json_file(PROGRESS_FILE, logs)

def load_progress_stats():
    logs = load_json_file(PROGRESS_FILE, [])
    if not logs:
        return 0, 0, 0, []
    
    total_hours = sum(log.get("duration", 0) for log in logs) / 60.0
    unique_topics = len(set(log.get("topic", "").lower() for log in logs if log.get("topic")))
    
    # Calculate streak
    dates = sorted(list(set(log.get("date") for log in logs)))
    streak = 0
    if dates:
        today = datetime.date.today()
        current_check = today
        # Check if they studied today or yesterday to continue the streak
        if dates[-1] == today.isoformat() or dates[-1] == (today - datetime.timedelta(days=1)).isoformat():
            streak = 1
            idx = len(dates) - 1
            while idx > 0:
                d1 = datetime.date.fromisoformat(dates[idx])
                d2 = datetime.date.fromisoformat(dates[idx - 1])
                if (d1 - d2).days == 1:
                    streak += 1
                    idx -= 1
                elif (d1 - d2).days == 0:
                    idx -= 1
                else:
                    break
                    
    # Format table logs
    table_data = []
    for log in reversed(logs):
        table_data.append([
            log.get("date"),
            log.get("subject"),
            log.get("topic"),
            f"{int(log.get('duration', 0))} mins",
            log.get("activity")
        ])
    return round(total_hours, 1), unique_topics, streak, table_data

def save_history_log(topic, category, content, pdf_path):
    history = load_json_file(HISTORY_FILE, [])
    # Limit history list size to 30
    if len(history) >= 30:
        history.pop(0)
    history.append({
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "topic": topic,
        "category": category,
        "content": content,
        "pdf_path": str(pdf_path) if pdf_path else ""
    })
    save_json_file(HISTORY_FILE, history)

def load_history_dropdown():
    history = load_json_file(HISTORY_FILE, [])
    options = []
    for idx, item in enumerate(reversed(history)):
        options.append((f"[{item.get('timestamp')}] {item.get('category')} - {item.get('topic')}", len(history) - 1 - idx))
    return options

# =====================================
# PDF Generation Helper (Styled FPDF)
# =====================================
class PDF(FPDF):
    pdf_title = "AstraLearn AI Document"
    
    def header(self):
        self.set_font('Helvetica', 'B', 15)
        self.set_text_color(30, 41, 59) # Slate 800
        self.cell(0, 10, self.pdf_title, border=0, ln=1, align='C')
        self.set_draw_color(226, 232, 240) # Slate 200
        self.line(10, 22, 200, 22)
        self.ln(8)
        
    def footer(self):
        self.set_y(-15)
        self.set_font('Helvetica', 'I', 8)
        self.set_text_color(148, 163, 184) # Slate 400
        self.cell(0, 10, f'Page {self.page_no()}/{{nb}} | AstraLearn AI Study Companion', 0, 0, 'C')

def sanitize_for_pdf(text):
    """Replace common unicode markers and emojis with safe ASCII characters to avoid PDF errors."""
    replacements = {
        "📖": "Book: ", "📝": "Notes: ", "❓": "Quiz: ", "🎯": "Goal: ",
        "⚡": "Revision: ", "❌": "Error: ", "✔": "Check: ", "✅": "Check: ",
        "⭐": "*", "🎓": "Graduation: ", "💡": "Tip: ", "⚠️": "Warning: ",
        "📚": "Library: ", "📌": "Note: ", "🔍": "Search: ", "🚀": "Boost: ",
        "💻": "Code: ", "🎨": "Design: ", "📊": "Stats: ", "📅": "Date: ",
        "🔒": "Secure: ", "🔑": "Key: ", "🔊": "Sound: ", "🎤": "Mic: ",
        "🧠": "Mind: ", "✨": "*", "👉": "->", "🔥": "Focus: ", "📋": "Form: ",
        "\u201d": '"', "\u201c": '"', "\u2019": "'", "\u2018": "'",
        "\u2014": "-", "\u2013": "-", "\u2022": "*", "\u2026": "...",
        "<details>": "", "</details>": "", "<summary>": "[ANS] ", "</summary>": "",
        "👁️": "", "👁": ""
    }
    for char, repl in replacements.items():
        text = text.replace(char, repl)
    return text.encode('latin-1', 'replace').decode('latin-1')

def create_pdf_from_text(text, filename, title):
    try:
        filepath = DOWNLOADS_DIR / filename
        pdf = PDF()
        pdf.pdf_title = title
        pdf.alias_nb_pages()
        pdf.add_page()
        pdf.set_font("Helvetica", size=10)
        pdf.set_text_color(51, 65, 85) # Slate 700
        
        clean_text = sanitize_for_pdf(text)
        lines = clean_text.split("\n")
        
        for line in lines:
            line_strip = line.strip()
            if not line_strip:
                pdf.ln(4)
                continue
            
            # Formatted headers
            if line_strip.startswith("# "):
                pdf.ln(4)
                pdf.set_font("Helvetica", "B", 14)
                pdf.set_text_color(29, 78, 216) # Primary blue
                pdf.multi_cell(0, 8, line_strip[2:])
                pdf.set_text_color(51, 65, 85)
                pdf.set_font("Helvetica", size=10)
            elif line_strip.startswith("## "):
                pdf.ln(3)
                pdf.set_font("Helvetica", "B", 12)
                pdf.set_text_color(30, 58, 138) # Dark blue
                pdf.multi_cell(0, 7, line_strip[3:])
                pdf.set_text_color(51, 65, 85)
                pdf.set_font("Helvetica", size=10)
            elif line_strip.startswith("### "):
                pdf.ln(2)
                pdf.set_font("Helvetica", "B", 11)
                pdf.set_text_color(79, 70, 229) # Indigo
                pdf.multi_cell(0, 6, line_strip[4:])
                pdf.set_text_color(51, 65, 85)
                pdf.set_font("Helvetica", size=10)
            elif line_strip.startswith("- ") or line_strip.startswith("* "):
                pdf.set_x(15)
                pdf.multi_cell(0, 5, "- " + line_strip[2:])
            else:
                pdf.multi_cell(0, 5, line_strip)
                
        pdf.output(str(filepath))
        return str(filepath)
    except Exception as e:
        print(f"Error rendering PDF: {e}")
        return ""

# =====================================
# Document Processing Hub (Parsing/RAG)
# =====================================
active_document_chunks = []

def process_uploaded_document(file_obj):
    global active_document_chunks
    if file_obj is None:
        active_document_chunks = []
        return "❌ No file uploaded."
    
    try:
        file_path = Path(file_obj.name)
        text = ""
        
        if file_path.suffix.lower() == ".pdf":
            reader = PdfReader(str(file_path))
            for page in reader.pages:
                extracted = page.extract_text()
                if extracted:
                    text += extracted + "\n"
        else:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
                
        if not text.strip():
            active_document_chunks = []
            return "❌ No readable text could be extracted from this document."
            
        # Segment text into overlapping chunks
        words = text.split()
        chunks = []
        chunk_size = 180  # words per chunk (~900 chars)
        overlap = 40
        
        for i in range(0, len(words), chunk_size - overlap):
            chunk = " ".join(words[i:i + chunk_size])
            if chunk.strip():
                chunks.append(chunk)
                
        active_document_chunks = chunks
        return f"✅ Document successfully parsed! Indexed {len(chunks)} text chunks for Q&A."
    except Exception as e:
        active_document_chunks = []
        return f"❌ Error parsing document: {str(e)}"

def search_chunks(query, chunks, top_k=3):
    """Simple term-frequency matching to retrieve relevant chunks."""
    query_words = set(re.findall(r'\w+', query.lower()))
    if not query_words:
        return chunks[:top_k]
        
    scored = []
    for chunk in chunks:
        chunk_words = re.findall(r'\w+', chunk.lower())
        score = sum(1 for w in query_words if w in chunk_words)
        scored.append((score, chunk))
        
    scored.sort(key=lambda x: x[0], reverse=True)
    return [chunk for score, chunk in scored[:top_k]]

# =====================================
# Inference Helpers
# =====================================
def get_inference_client(token_override):
    token = token_override.strip() if token_override else get_hf_token()
    if not token or token == "hf_your_token_here":
        return None, "⚠️ Hugging Face API key is missing. Please check your HF_TOKEN configuration."
    
    try:
        # Route requests through the modern stable router endpoint to bypass api-inference DNS failures
        client = InferenceClient(base_url="https://router.huggingface.co/v1", api_key=token)
        return client, ""
    except Exception as e:
        print("❌ Failed to initialize HF Inference Client:")
        traceback.print_exc()
        return None, f"❌ Failed to initialize HF Inference Client: {str(e)}"

def generate_ai_completion(prompt, system_prompt, token_override):
    client, err_msg = get_inference_client(token_override)
    if err_msg:
        return err_msg
        
    print(f"--- Inference request started ---")
    print(f"Model: {DEFAULT_MODEL}")
    
    try:
        # Primary Model Try
        try:
            completion = client.chat.completions.create(
                model=DEFAULT_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=1800,
                temperature=0.6
            )
            return completion.choices[0].message.content
        except Exception as api_err:
            print(f"Primary model failure: {api_err}. Trying fallback model...")
            traceback.print_exc()
            
            # Fallback Model Try
            completion = client.chat.completions.create(
                model=FALLBACK_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=1800,
                temperature=0.6
            )
            return completion.choices[0].message.content
            
    except Exception as e:
        print("❌ Inference request failed completely:")
        traceback.print_exc()
        return f"❌ AI Inference Error: {str(e)}\n\n(Tip: Check if your HF_TOKEN has correct permissions and network limits)"

def test_inference_connection():
    """Simple test function that sends 'Hello' and returns model response for debugging."""
    try:
        # We test with a model supported on the router
        print("Testing inference connection with Qwen/Qwen2.5-72B-Instruct...")
        response = generate_ai_completion("Hello", "You are a helpful assistant.", "")
        print(f"Test connection response: {response}")
        return response
    except Exception as e:
        print(f"Test connection failed: {e}")
        traceback.print_exc()
        return str(e)

# =====================================
# Feature Operations
# =====================================
def run_explain(topic, token_override, subject):
    system = "You are AstraLearn's Senior Academic Explainer. Explain topics clearly, professionally, and in a format easy for college/university students to absorb. Use markup headings, tables, bullet points, and code boxes where appropriate."
    prompt = f"""Explain the topic '{topic}' in a student-friendly format.
Include:
- Executive Summary / Introduction
- Core Technical Concepts (with detailed explanations)
- Practical Real-world Examples
- Practical Applications & Visual Analogies
"""
    response = generate_ai_completion(prompt, system, token_override)
    pdf_path = ""
    if not response.startswith("❌") and not response.startswith("⚠️"):
        # Log to stats (default 20 minutes for explanation)
        save_progress_log(subject or "General", topic, 20, "Topic Explanation")
        # Generate PDF
        pdf_path = create_pdf_from_text(response, f"{topic.replace(' ', '_')}_Explanation.pdf", f"Explain: {topic}")
        save_history_log(topic, "Topic Explanation", response, pdf_path)
        
    return response, gr.update(value=pdf_path if pdf_path else None, visible=bool(pdf_path))

def run_notes(topic, token_override, subject):
    system = "You are an AI Academic Summarizer. Create detailed, structured, clean, and publication-grade study notes. Focus on clarity, formatting, and high density of useful details."
    prompt = f"""Create detailed study notes on the topic: '{topic}'
Structure:
- Overview & Background
- Essential Glossary & Key Definitions
- Main Core Concepts (Explained in detail)
- Quick Revision summary table
- Essential Exam Cheat-Sheet points
"""
    response = generate_ai_completion(prompt, system, token_override)
    pdf_path = ""
    if not response.startswith("❌") and not response.startswith("⚠️"):
        save_progress_log(subject or "General", topic, 30, "Notes Generation")
        pdf_path = create_pdf_from_text(response, f"{topic.replace(' ', '_')}_Study_Notes.pdf", f"Study Notes: {topic}")
        save_history_log(topic, "Study Notes", response, pdf_path)
        
    return response, gr.update(value=pdf_path if pdf_path else None, visible=bool(pdf_path))

def run_quiz(topic, token_override, subject):
    system = """You are AstraLearn's Exam Examiner. Generate clean academic quizzes.
Important: Structure answers inside HTML details elements so the user can interactively test themselves. 
Format questions exactly like this:
Question X: [Question text]
A) [Option A]
B) [Option B]
C) [Option C]
D) [Option D]

<details>
<summary>👁️ Reveal Correct Answer</summary>
**Correct Answer: [Option letter]**
*Explanation: [Detailed academic explanation]*
</details>"""

    prompt = f"""Generate an interactive quiz with exactly 5 multiple choice questions (MCQs) for the topic: '{topic}'
Provide 4 options for each question. Follow the interactive styling format using HTML details tags."""
    
    response = generate_ai_completion(prompt, system, token_override)
    pdf_path = ""
    if not response.startswith("❌") and not response.startswith("⚠️"):
        save_progress_log(subject or "General", topic, 15, "Quiz Challenge")
        pdf_path = create_pdf_from_text(response, f"{topic.replace(' ', '_')}_Quiz.pdf", f"Interactive Quiz: {topic}")
        save_history_log(topic, "Topic Quiz", response, pdf_path)
        
    return response, gr.update(value=pdf_path if pdf_path else None, visible=bool(pdf_path))

def run_questions(topic, token_override, subject):
    system = "You are an elite University Professor preparing an exam script. Generate realistic, high-quality exam questions with marking guides."
    prompt = f"""Generate a set of important exam questions on the topic: '{topic}'
Include:
- 5 Short-answer questions (with recommended length and key points to hit)
- 3 Long-form design or analytical questions (with model answer outlines)
- Common exam traps and how to avoid them
"""
    response = generate_ai_completion(prompt, system, token_override)
    pdf_path = ""
    if not response.startswith("❌") and not response.startswith("⚠️"):
        save_progress_log(subject or "General", topic, 25, "Exam Questions")
        pdf_path = create_pdf_from_text(response, f"{topic.replace(' ', '_')}_Exam_Questions.pdf", f"Exam Questions: {topic}")
        save_history_log(topic, "Exam Questions", response, pdf_path)
        
    return response, gr.update(value=pdf_path if pdf_path else None, visible=bool(pdf_path))

def run_revision(topic, token_override, subject):
    system = "You are a speed-learning expert. Design concise, visual, high-impact revision/cheat sheets."
    prompt = f"""Create a one-page revision sheet for: '{topic}'
Requirements:
- Core Equations, Formulas, or Syntax rules
- Quick-Reference Key Points
- 3 Key Facts to memorize
- Essential Tips to score high in exams
"""
    response = generate_ai_completion(prompt, system, token_override)
    pdf_path = ""
    if not response.startswith("❌") and not response.startswith("⚠️"):
        save_progress_log(subject or "General", topic, 15, "Revision Sheet")
        pdf_path = create_pdf_from_text(response, f"{topic.replace(' ', '_')}_Revision_Sheet.pdf", f"Revision Sheet: {topic}")
        save_history_log(topic, "Revision Sheet", response, pdf_path)
        
    return response, gr.update(value=pdf_path if pdf_path else None, visible=bool(pdf_path))

# =====================================
# AI Study Planner Generator
# =====================================
def run_planner(subject, exam_days, daily_hours, skill_level, style, token_override):
    if not subject:
        return "❌ Please enter a Subject/Exam name.", gr.update(visible=False)
        
    system = "You are an expert AI Academic Coach. Design ultra-realistic, custom study plans adapted to user timeline, knowledge level, and learning style."
    prompt = f"""Design a custom study calendar/schedule for: '{subject}'
User Constraints:
- Days left: {exam_days}
- Daily Study Limit: {daily_hours} hours
- Initial Level: {skill_level}
- Learning Style: {style}

Provide:
1. Daily schedule block breakdowns (e.g. Day 1, Day 2, etc.)
2. Resource recommendations tailored to style (e.g., active recall, practical coding, diagrams)
3. Milestones to track readiness
4. Expert schedule execution tips
"""
    response = generate_ai_completion(prompt, system, token_override)
    pdf_path = ""
    if not response.startswith("❌") and not response.startswith("⚠️"):
        save_progress_log(subject, "Generated Study Plan", float(daily_hours) * 60, "Study Planning")
        pdf_path = create_pdf_from_text(response, f"{subject.replace(' ', '_')}_Study_Plan.pdf", f"Study Plan: {subject}")
        save_history_log(subject, "Study Planner", response, pdf_path)
        
    return response, gr.update(value=pdf_path if pdf_path else None, visible=bool(pdf_path))

# =====================================
# Document Chatbot Helper
# =====================================
def run_document_chat(user_message, chat_history, token_override):
    global active_document_chunks
    if not user_message.strip():
        return "", chat_history
        
    if chat_history is None:
        chat_history = []

    if not active_document_chunks:
        chat_history.append({"role": "user", "content": user_message})
        chat_history.append({"role": "assistant", "content": "⚠️ No document uploaded or parsed yet. Please upload a PDF or Text file in the sidebar first."})
        return "", chat_history
        
    # Search for top matches
    relevant = search_chunks(user_message, active_document_chunks, top_k=3)
    context_str = "\n\n---\n\n".join(relevant)
    
    system = "You are AstraLearn's Intelligent Document Assistant. Answer questions based on the document context provided. Be precise, refer to page contents when possible, and write clear summaries."
    
    prompt = f"""Document Context chunks:
{context_str}

User Question: {user_message}

Using the context above, write a detailed and factual answer. If the answer cannot be found in the context, use your academic knowledge but clearly flag that it is not explicitly stated in the uploaded document."""

    response = generate_ai_completion(prompt, system, token_override)
    chat_history.append({"role": "user", "content": user_message})
    chat_history.append({"role": "assistant", "content": response})
    
    # Save progress log for chat QA
    save_progress_log("Document Hub", "Q&A on Uploaded Doc", 10, "Document QA")
    
    return "", chat_history

# =====================================
# History & Loading Operations
# =====================================
def reload_history_item(history_idx):
    if history_idx is None:
        return "", gr.update(visible=False)
    history = load_json_file(HISTORY_FILE, [])
    try:
        item = history[int(history_idx)]
        pdf_path = item.get("pdf_path", "")
        # Check if PDF still exists
        has_pdf = pdf_path and Path(pdf_path).exists()
        return item.get("content", ""), gr.update(value=pdf_path if has_pdf else None, visible=has_pdf)
    except Exception:
        return "❌ Error loading history item.", gr.update(visible=False)

def refresh_history_drop():
    options = load_history_dropdown()
    return gr.update(choices=options, value=options[0][1] if options else None)

def show_loading_message(message):
    return f"<div class='loading-text'>{message}</div>"

LOADING_EXPLAIN = show_loading_message("⏳ Generating topic explanation... Llama 3.1 is analyzing your topic.")
LOADING_NOTES = show_loading_message("⏳ Creating detailed study notes... This may take a moment.")
LOADING_QUIZ = show_loading_message("⏳ Building your practice quiz... Preparing 5 MCQs.")
LOADING_EXAM = show_loading_message("⏳ Drafting exam questions... Professor mode activated.")
LOADING_REVISION = show_loading_message("⏳ Compiling revision sheet... Distilling key facts.")
LOADING_PLANNER = show_loading_message("⏳ Designing your personalized study plan...")
LOADING_MOTIVATION = show_loading_message("⏳ Fetching your daily dose of motivation...")
LOADING_DOC_QA = show_loading_message("⏳ Searching document and generating answer...")

def run_motivation(token_override):
    system = "You are an inspiring academic coach who motivates students with warmth, clarity, and genuine encouragement."
    prompt = """Give me a motivational message for a student preparing for exams.
Include:
- One powerful motivational quote (from a well-known figure)
- A short 2–3 sentence personal encouragement tailored to exam preparation
- One practical tip to stay focused today
Keep the tone uplifting and student-friendly."""
    response = generate_ai_completion(prompt, system, token_override)
    if not response.startswith("❌") and not response.startswith("⚠️"):
        save_progress_log("Motivation", "Daily Inspiration", 2, "Daily Motivation")
    return response

def update_statistics():
    hours, topics, streak, logs = load_progress_stats()
    # Format metrics HTML
    metrics_html = f"""
    <div style='display: flex; gap: 20px; justify-content: space-around; margin-bottom: 20px;'>
        <div style='background: rgba(30, 41, 59, 0.5); padding: 15px; border-radius: 12px; text-align: center; border: 1px solid rgba(59, 130, 246, 0.2); flex: 1;'>
            <span style='font-size: 24px; font-weight: bold; color: #3b82f6;'>⏱️ {hours:.1f} hrs</span><br/>
            <span style='font-size: 12px; color: #94a3b8;'>Total Study Time</span>
        </div>
        <div style='background: rgba(30, 41, 59, 0.5); padding: 15px; border-radius: 12px; text-align: center; border: 1px solid rgba(59, 130, 246, 0.2); flex: 1;'>
            <span style='font-size: 24px; font-weight: bold; color: #10b981;'>🧠 {topics}</span><br/>
            <span style='font-size: 12px; color: #94a3b8;'>Unique Topics Mastery</span>
        </div>
        <div style='background: rgba(30, 41, 59, 0.5); padding: 15px; border-radius: 12px; text-align: center; border: 1px solid rgba(59, 130, 246, 0.2); flex: 1;'>
            <span style='font-size: 24px; font-weight: bold; color: #f59e0b;'>🔥 {streak} Days</span><br/>
            <span style='font-size: 12px; color: #94a3b8;'>Current Study Streak</span>
        </div>
    </div>
    """
    return metrics_html, logs

# =====================================
# Custom Premium Design Layout
# =====================================
custom_css = """
.gradio-container {
    background: radial-gradient(circle at 10% 20%, rgb(15, 23, 42) 0%, rgb(30, 41, 59) 90.1%) !important;
    font-family: 'Outfit', 'Inter', -apple-system, sans-serif !important;
    color: #e2e8f0 !important;
}

/* Glassmorphic Cards & Accordions */
.glass-panel {
    background: rgba(30, 41, 59, 0.45) !important;
    backdrop-filter: blur(10px) !important;
    border: 1px solid rgba(255, 255, 255, 0.08) !important;
    border-radius: 16px !important;
    padding: 20px !important;
    box-shadow: 0 10px 30px -10px rgba(0, 0, 0, 0.3) !important;
}

.title-section {
    text-align: center;
    margin-bottom: 25px;
    padding: 20px;
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.15) 0%, rgba(147, 51, 234, 0.15) 100%);
    border-radius: 16px;
    border: 1px solid rgba(59, 130, 246, 0.2);
}

h1 {
    font-size: 2.5em !important;
    font-weight: 800 !important;
    background: linear-gradient(to right, #3b82f6, #8b5cf6, #ec4899);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    margin-bottom: 5px !important;
    text-shadow: 0 0 30px rgba(99, 102, 241, 0.2);
}

.subtitle {
    color: #94a3b8;
    font-size: 1.1em;
}

/* Tab buttons active/inactive styles */
div.tabs button.selected {
    background: linear-gradient(135deg, #2563eb 0%, #4f46e5 100%) !important;
    color: white !important;
    border-color: transparent !important;
    box-shadow: 0 4px 14px 0 rgba(79, 70, 229, 0.3) !important;
}

/* Form controls & inputs styling */
input, textarea, select {
    background-color: rgba(15, 23, 42, 0.8) !important;
    border: 1px solid rgba(148, 163, 184, 0.2) !important;
    color: #e2e8f0 !important;
    border-radius: 8px !important;
}
input:focus, textarea:focus, select:focus {
    border-color: #3b82f6 !important;
    box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.25) !important;
}

/* Beautiful custom detail tag styling for interactive quiz */
details {
    background: rgba(15, 23, 42, 0.6);
    border: 1px solid rgba(59, 130, 246, 0.2);
    border-radius: 8px;
    padding: 10px 15px;
    margin: 12px 0;
    transition: all 0.3s ease;
}
details[open] {
    border-color: #10b981;
}
summary {
    cursor: pointer;
    font-weight: bold;
    color: #3b82f6;
    outline: none;
    user-select: none;
}
details[open] summary {
    color: #10b981;
    margin-bottom: 8px;
}

/* Clean Custom buttons styling */
.action-btn {
    font-weight: 600 !important;
    transition: transform 0.2s, box-shadow 0.2s !important;
}
.action-btn:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 8px 20px -6px rgba(59, 130, 246, 0.4) !important;
}

@keyframes pulse-glow {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.45; }
}
.loading-text {
    animation: pulse-glow 1.5s ease-in-out infinite;
    color: #93c5fd;
    font-size: 1.05em;
    padding: 20px;
    text-align: center;
}

.app-footer {
    text-align: center;
    padding: 24px 16px;
    margin-top: 30px;
    border-top: 1px solid rgba(148, 163, 184, 0.15);
    background: rgba(15, 23, 42, 0.4);
    border-radius: 0 0 16px 16px;
}
.app-footer p {
    margin: 4px 0;
    color: #94a3b8;
    font-size: 0.95em;
}
.app-footer strong {
    color: #e2e8f0;
    letter-spacing: 0.5px;
}

footer {
    display: none !important;
}
"""

theme_obj = gr.themes.Soft(
    primary_hue="blue",
    secondary_hue="indigo"
)

with gr.Blocks(theme=theme_obj, css=custom_css) as demo:

    with gr.Column(elem_classes="glass-panel"):
        
        # Header banner
        with gr.Column(elem_classes="title-section"):
            gr.Markdown(
                """
                # 🎓 AstraLearn AI Study Dashboard
                <span class='subtitle'>Your Premium Academic Companion powered by Llama 3.1 & Hugging Face</span>
                """
            )
            
        # HF token state (uses server-side secret only)
        token_input = gr.State("")

        with gr.Tabs(elem_id="dashboard-tabs"):
            
            # TAB 1: LEARN & REVISE
            with gr.TabItem("📚 Learn & Revise", id=0):
                gr.Markdown("### Generate High-Quality Study Material from any Topic")
                
                with gr.Row():
                    with gr.Column(scale=2):
                        subject_input = gr.Textbox(
                            label="Subject / Domain (Optional)",
                            placeholder="Example: Computer Science, Mathematics, Biology..."
                        )
                        topic_input = gr.Textbox(
                            label="Enter Study Topic",
                            placeholder="Example: Quick Sort Algorithm, Photosynthesis, Bayes Theorem..."
                        )
                        
                        gr.Markdown("Select Study Material Type:")
                        with gr.Row():
                            explain_btn = gr.Button("📖 Explain Topic", variant="primary", elem_classes="action-btn")
                            notes_btn = gr.Button("📝 Study Notes", variant="primary", elem_classes="action-btn")
                            quiz_btn = gr.Button("❓ Practice Quiz", variant="primary", elem_classes="action-btn")
                        
                        with gr.Row():
                            imp_btn = gr.Button("🎯 Exam Questions", variant="secondary", elem_classes="action-btn")
                            revision_btn = gr.Button("⚡ Revision Sheet", variant="secondary", elem_classes="action-btn")
                            
                    with gr.Column(scale=1):
                        gr.Markdown("### 📥 Download Center")
                        gr.Markdown(
                            "*PDF downloads appear here after Notes, Quiz, Exam Questions, or Revision Sheet generation completes.*"
                        )
                        pdf_download = gr.File(
                            label="⬇️ Download Study Material (PDF)",
                            visible=False,
                            interactive=False
                        )
                        
                gr.Markdown("---")
                output_viewer = gr.Markdown(
                    value="*Select a topic and click one of the generator buttons above to get started.*",
                    label="Output Viewer"
                )
                
            # TAB 2: DOCUMENT QA
            with gr.TabItem("📁 Document Hub (Q&A)", id=1):
                gr.Markdown("### Upload Textbooks, Research Papers, or Notes and Ask Questions")
                
                with gr.Row():
                    with gr.Column(scale=1):
                        file_uploader = gr.File(
                            label="Upload PDF or Text File",
                            file_types=[".pdf", ".txt"]
                        )
                        upload_status = gr.Textbox(
                            label="Status",
                            interactive=False,
                            value="Waiting for upload..."
                        )
                        
                    with gr.Column(scale=2):
                        qa_chatbot = gr.Chatbot(
                            label="Document Chatbot Assistant",
                            value=[],
                            type="messages"
                        )
                        with gr.Row():
                            qa_input = gr.Textbox(
                                label="Ask a question about the document",
                                placeholder="E.g., What are the key findings of this report?",
                                scale=4
                            )
                            send_qa_btn = gr.Button("💬 Ask", variant="primary", scale=1)
                            clear_qa_btn = gr.Button("🔄 Clear", variant="secondary", scale=1)

            # TAB 3: STUDY PLANNER
            with gr.TabItem("🗓️ AI Study Planner", id=2):
                gr.Markdown("### Create a customized Day-by-Day preparation roadmap")
                
                with gr.Row():
                    with gr.Column(scale=1):
                        plan_subject = gr.Textbox(
                            label="Subject / Exam Target",
                            placeholder="E.g., Calculus Midterm, Java Programming Finals"
                        )
                        plan_days = gr.Slider(
                            minimum=1,
                            maximum=90,
                            value=7,
                            step=1,
                            label="Days until Exam/Goal"
                        )
                        plan_hours = gr.Slider(
                            minimum=1,
                            maximum=12,
                            value=3,
                            step=1,
                            label="Daily Study Hours"
                        )
                        plan_level = gr.Radio(
                            choices=["Complete Beginner", "Intermediate", "Advanced Revision"],
                            value="Intermediate",
                            label="Current Mastery Level"
                        )
                        plan_style = gr.Dropdown(
                            choices=["Visual & Diagrams", "Practical Exercises & Code", "Reading & Summaries", "Active Recall & Quizzes"],
                            value="Active Recall & Quizzes",
                            label="Preferred Learning Style"
                        )
                        generate_plan_btn = gr.Button("🚀 Generate My Study Plan", variant="primary", elem_classes="action-btn")
                        
                    with gr.Column(scale=2):
                        plan_pdf_download = gr.File(
                            label="Download Study Plan PDF",
                            visible=False,
                            interactive=False
                        )
                        plan_output = gr.Markdown(
                            value="*Specify details and click generate to view your personalized timeline.*"
                        )

            # TAB 4: PROGRESS TRACKER
            with gr.TabItem("📊 Progress Tracker", id=3):
                gr.Markdown("### Monitor Your Study Session Logs and Streaks")
                
                stats_html_block = gr.HTML()
                
                gr.Markdown("### 📜 Detailed Study Log Book")
                progress_table = gr.Dataframe(
                    headers=["Date", "Subject", "Topic", "Duration", "Activity"],
                    datatype=["str", "str", "str", "str", "str"],
                    col_count=(5, "fixed"),
                    interactive=False
                )
                refresh_stats_btn = gr.Button("🔄 Refresh Progress Data", variant="secondary")

            # TAB 5: DAILY MOTIVATION
            with gr.TabItem("🎯 Daily Motivation", id=4):
                gr.Markdown("### Start Your Study Session with Inspiration")
                gr.Markdown(
                    "Need a boost before diving into notes or quizzes? "
                    "Generate a fresh motivational message tailored for exam preparation."
                )
                motivation_btn = gr.Button(
                    "✨ Generate Study Motivation",
                    variant="primary",
                    elem_classes="action-btn"
                )
                motivation_output = gr.Markdown(
                    value="*Click the button above to receive your daily motivation.*"
                )

            # TAB 6: STUDY HISTORY
            with gr.TabItem("📜 History", id=5):
                gr.Markdown("### Load and Download Previous Study Material Generations")
                
                with gr.Row():
                    with gr.Column(scale=1):
                        history_dropdown = gr.Dropdown(
                            label="Select Past Generation Item",
                            choices=[]
                        )
                        load_history_btn = gr.Button("📂 Load Material", variant="primary")
                        refresh_history_btn = gr.Button("🔄 Refresh History List", variant="secondary")
                        
                    with gr.Column(scale=2):
                        history_download = gr.File(
                            label="Download Selected PDF",
                            visible=False,
                            interactive=False
                        )
                        history_viewer = gr.Markdown(
                            value="*Select a history item from the list and load it.*"
                        )

        gr.HTML(
            """
            <div class="app-footer">
                <p>Developed by <strong>SYED SANIYA</strong></p>
                <p>Powered by Llama 3.1 &amp; Hugging Face</p>
            </div>
            """
        )

    # =====================================
    # UI Interactions Wiring
    # =====================================
    
    # Explain Topic Button
    explain_btn.click(
        fn=lambda: LOADING_EXPLAIN,
        outputs=output_viewer
    ).then(
        fn=run_explain,
        inputs=[topic_input, token_input, subject_input],
        outputs=[output_viewer, pdf_download],
        show_progress=True
    )

    # Study Notes Button
    notes_btn.click(
        fn=lambda: LOADING_NOTES,
        outputs=output_viewer
    ).then(
        fn=run_notes,
        inputs=[topic_input, token_input, subject_input],
        outputs=[output_viewer, pdf_download],
        show_progress=True
    )

    # Practice Quiz Button
    quiz_btn.click(
        fn=lambda: LOADING_QUIZ,
        outputs=output_viewer
    ).then(
        fn=run_quiz,
        inputs=[topic_input, token_input, subject_input],
        outputs=[output_viewer, pdf_download],
        show_progress=True
    )

    # Exam Questions Button
    imp_btn.click(
        fn=lambda: LOADING_EXAM,
        outputs=output_viewer
    ).then(
        fn=run_questions,
        inputs=[topic_input, token_input, subject_input],
        outputs=[output_viewer, pdf_download],
        show_progress=True
    )

    # Revision Sheet Button
    revision_btn.click(
        fn=lambda: LOADING_REVISION,
        outputs=output_viewer
    ).then(
        fn=run_revision,
        inputs=[topic_input, token_input, subject_input],
        outputs=[output_viewer, pdf_download],
        show_progress=True
    )

    # Planner Button
    generate_plan_btn.click(
        fn=lambda: LOADING_PLANNER,
        outputs=plan_output
    ).then(
        fn=run_planner,
        inputs=[plan_subject, plan_days, plan_hours, plan_level, plan_style, token_input],
        outputs=[plan_output, plan_pdf_download],
        show_progress=True
    )

    # Daily Motivation Button
    motivation_btn.click(
        fn=lambda: LOADING_MOTIVATION,
        outputs=motivation_output
    ).then(
        fn=run_motivation,
        inputs=[token_input],
        outputs=motivation_output,
        show_progress=True
    )

    # Document upload trigger
    file_uploader.upload(
        fn=process_uploaded_document,
        inputs=file_uploader,
        outputs=upload_status
    )

    def run_document_chat_with_loading(user_message, chat_history, token_override):
        if not user_message.strip():
            return "", chat_history
        if chat_history is None:
            chat_history = []
        loading_history = list(chat_history)
        loading_history.append({"role": "user", "content": user_message})
        loading_history.append({"role": "assistant", "content": LOADING_DOC_QA})
        yield "", loading_history
        _, final_history = run_document_chat(user_message, list(chat_history), token_override)
        yield "", final_history

    # Document QA interactions
    send_qa_btn.click(
        fn=run_document_chat_with_loading,
        inputs=[qa_input, qa_chatbot, token_input],
        outputs=[qa_input, qa_chatbot],
        show_progress=True
    )
    
    qa_input.submit(
        fn=run_document_chat_with_loading,
        inputs=[qa_input, qa_chatbot, token_input],
        outputs=[qa_input, qa_chatbot],
        show_progress=True
    )
    
    clear_qa_btn.click(
        fn=lambda: (None, []),
        inputs=[],
        outputs=[file_uploader, qa_chatbot]
    )

    # Progress stats refresh
    refresh_stats_btn.click(
        fn=update_statistics,
        inputs=[],
        outputs=[stats_html_block, progress_table]
    )

    # Load History Actions
    load_history_btn.click(
        fn=reload_history_item,
        inputs=[history_dropdown],
        outputs=[history_viewer, history_download]
    )

    refresh_history_btn.click(
        fn=refresh_history_drop,
        inputs=[],
        outputs=[history_dropdown]
    )

    # Initialize statistics and history list on block load
    demo.load(
        fn=update_statistics,
        inputs=[],
        outputs=[stats_html_block, progress_table]
    )
    
    demo.load(
        fn=refresh_history_drop,
        inputs=[],
        outputs=[history_dropdown]
    )

# =====================================
# Launch App
# =====================================
if __name__ == "__main__":
    test_inference_connection()
    demo.launch()
