---
title: AstraLearn AI Study Dashboard
emoji: 🎓
colorFrom: blue
colorTo: indigo
sdk: gradio
sdk_version: "5.0.0"
python_version: "3.11"
app_file: app.py
pinned: false
---

# AstraLearn AI Study Dashboard

An AI-powered academic companion that helps students learn faster with topic explanations, study notes, quizzes, exam prep, PDF Q&A, study planning, and progress tracking.

**Developed by SYED SANIYA** | **Powered by Llama 3.1 & Hugging Face**

---

## Features

| Feature | Description |
|---------|-------------|
| **Topic Explanation** | Clear, structured explanations with examples and real-world applications |
| **Study Notes** | Detailed notes with glossary, core concepts, and exam cheat-sheet points |
| **Quiz Generator** | Interactive 5-question MCQ quizzes with revealable answers |
| **Exam Questions** | Short-answer and long-form exam-style questions with marking guides |
| **Revision Sheets** | One-page cheat sheets with formulas, key facts, and exam tips |
| **PDF Q&A** | Upload textbooks or notes and ask questions about the content |
| **Study Planner** | Personalized day-by-day study schedules based on your timeline |
| **Progress Tracker** | Study time logs, topic counts, and daily streak tracking |
| **History System** | Reload and re-download previously generated materials |
| **Daily Motivation** | AI-generated motivational quotes and focus tips for exam prep |

---

## Tech Stack

- **Python 3.10+**
- **Gradio** — Web UI
- **Hugging Face Inference API** — AI model hosting
- **Llama 3.1 8B Instruct** — Language model
- **FPDF2** — PDF export for study materials
- **PyPDF** — PDF text extraction for document Q&A

---

## Setup (Local)

### 1. Clone or download the project

```bash
cd "AstraLearn AI"
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure your Hugging Face token

Create a `.env` file (copy from `.env.example`):

```env
HF_TOKEN=hf_your_actual_token_here
```

Get a free token at [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens).

### 4. Run the app

```bash
python app.py
```

Open the URL shown in the terminal (typically `http://127.0.0.1:7860`).

---

## Deploy to Hugging Face Spaces

1. Create a new Space at [huggingface.co/new-space](https://huggingface.co/new-space)
   - **SDK:** Gradio
   - **Hardware:** CPU Basic (free tier works)

2. Clone the Space repository locally or upload these files directly:
   - `app.py`
   - `requirements.txt`
   - `README.md`
   - `.gitignore` (keeps your local `data/` private)

3. Add your API token as a **Space Secret**:
   - Go to Space **Settings → Repository secrets**
   - Add: `HF_TOKEN` = your Hugging Face token

4. **Private Storage Note**: Local study logs and stats stored in the `data/` folder are automatically git-ignored via `.gitignore` to prevent committing private information. When deployed, the app will automatically create a fresh empty history.
   
5. The Space will build automatically. Your live URL will look like:

   ```
   https://yourusername-astralelearn-ai.hf.space
   ```

---

## Usage Guide

### Learn & Revise
1. Enter a subject (optional) and topic (e.g., *Binary Trees*, *Photosynthesis*)
2. Click **Explain Topic**, **Study Notes**, **Practice Quiz**, **Exam Questions**, or **Revision Sheet**
3. View the generated content and download the PDF from the Download Center

### Document Hub
1. Upload a `.pdf` or `.txt` file
2. Ask questions in the chat — answers are grounded in your document

### Study Planner
1. Enter your exam/subject, days remaining, daily hours, and learning style
2. Click **Generate My Study Plan** and download the PDF schedule

### Progress Tracker
- Automatically logs study sessions when you generate materials
- Click **Refresh Progress Data** to update stats and streaks

---

## Project Structure

```
AstraLearn AI/
├── app.py              # Main Gradio application
├── requirements.txt    # Python dependencies
├── .env.example        # Environment variable template
├── README.md           # This file
└── data/
    ├── progress.json   # Study session logs
    ├── history.json    # Generation history
    └── downloads/      # Generated PDF files
```

---

## Demo Checklist (for submission)

Record a 2–3 minute demo showing:

- [ ] Explain a topic (e.g., Binary Trees)
- [ ] Generate a practice quiz
- [ ] Upload a PDF and ask a question
- [ ] Create a study plan
- [ ] View the progress tracker
- [ ] Generate daily motivation
- [ ] Download a PDF from the Download Center

---

## License

Built as an academic / internship project by **SYED SANIYA**.
