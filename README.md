# RecallGuard
### AI-Powered Forensic Interview & Investigation Intelligence Platform
**Preserve Evidence. Understand Testimony. Strengthen Investigations.**

RecallGuard is an undergraduate Digital Forensics & Cyber Security application demonstrating how AI can assist investigators, forensic examiners, and legal reviewers in preserving digital evidence, analyzing interview questioning techniques, tracking cross-session memory provenance, evaluating documentation compliance (`CourtReadiness`), and generating verifiable PDF forensic reports.

---

## Key Features

1. **Forensic Dashboard** — Live database statistics, investigation status & evidence-type charts, verification status summary, pending analyst actions, and audit timeline.
2. **Case Management** — Full lifecycle CRUD for cases using pseudonymous witness identifiers, case history tracking, and archiving.
3. **Evidence Vault & Chain of Custody** — Upload validation (`MP3`, `WAV`, `M4A`, `MP4`, `PDF`, `TXT`, `CSV`, `JPG`, `PNG`), SHA-256 hashing, read-only original file preservation separate from derived artifacts, **Verify Evidence Integrity** hash re-computation, and full Chain of Custody logging.
4. **Audio Intelligence** — Audio playback synchronized with interactive waveform visualization, **Groq Whisper Large V3** speech-to-text (`auto`, `en`, `ur`, `pa`), non-destructive side-by-side transcript editor (preserving original AI output separately from analyst working copies), and technical signal quality observations (noise floor, SNR, silence, clipping, abrupt transitions).
5. **Interview Analysis** — Classifies interviewer questions across 9 forensic categories (`Open-ended`, `Closed`, `Leading`, `Suggestive`, `Multiple/compound`, `Repeated`, `Assumptive`, `Clarification`, `Follow-up`) and evaluates PEACE, Cognitive Interview, TED, and 5W+H alignment.
6. **Memory Integrity Analysis** — Compares multiple interviews for the same witness pseudonym, builds detail evolution timelines, flags potential post-interview contamination indicators without assuming dishonesty or coaching, allows manual classification overrides, and highlights statement discrepancies with contextual considerations.
7. **Voice Intelligence** — Acoustic speaker diarization (`pyannote/speaker-diarization-3.1` when configured, or genuine local MFCC/VAD clustering), speaker timeline, and preliminary two-recording technical comparison—with strict safeguards prohibiting biometric identity/NADRA/CNIC or deception claims.
8. **CourtReadiness** — Six-category documentation compliance checklist (A–F) with a configurable Pakistan legal framework registry (*Qanun-e-Shahadat Order, 1984* Art. 164/59/161; *CrPC, 1898* s.161/164) and permanent non-admissibility disclaimer.
9. **Investigation Strategy Recommender** — Lawful case-specific investigative leads strictly separating confirmed facts, allegations, AI hypotheses, missing information, and leads.
10. **PDF Forensic Reports** — ReportLab PDF exports for 6 report types, clearly distinguishing original evidence, AI analysis, human-verified observations, and unverified hypotheses.

---

## Technology Stack

- **Frontend:** React, Vite, Tailwind CSS, React Router, Lucide React, Recharts, Axios
- **Backend:** Python, FastAPI, Pydantic v2, Motor (Async MongoDB), PyJWT, Bcrypt, ReportLab, Librosa, SoundFile, Scikit-Learn, `imageio-ffmpeg`
- **AI Integration:** GroqCloud (`whisper-large-v3` STT & OpenAI-compatible structured JSON chat completions)
- **Database:** MongoDB (14 indexed collections) with optional volatile in-memory fallback for zero-friction local demos when `ALLOW_IN_MEMORY_FALLBACK=true`

---

## Folder Structure

```text
RecallGuard/
├── README.md
├── .gitignore
├── backend/
│   ├── .env
│   ├── .env.example
│   ├── requirements.txt
│   ├── storage/
│   │   ├── evidence/        # Immutable original uploaded files
│   │   ├── derived/         # Derived audio & temporary artifacts
│   │   └── reports/         # Generated ReportLab PDFs
│   ├── app/
│   │   ├── main.py
│   │   ├── core/            # Config, JWT/Bcrypt/RBAC security, SHA-256
│   │   ├── db/              # MongoDB async manager, indexes, memory fallback
│   │   ├── models/          # Pydantic request/response & AI schemas
│   │   ├── api/             # FastAPI route modules
│   │   └── services/
│   │       ├── ai/          # Groq client, Whisper STT, Interview, Memory, Strategy
│   │       ├── audio_processing.py
│   │       ├── audit.py
│   │       ├── court_readiness_service.py
│   │       ├── pdf_report_service.py
│   │       ├── seed.py
│   │       └── storage.py
│   └── tests/
│       └── test_recallguard.py
└── frontend/
    ├── package.json
    ├── vite.config.js
    ├── index.html
    └── src/
        ├── App.jsx
        ├── index.css
        ├── api/client.js
        ├── context/AppContext.jsx
        ├── components/      # Layout shell & ForensicUI primitives
        └── pages/           # 11 operational modules + Login
```

---

## Prerequisites

- **Python 3.11+** (tested on Python 3.14)
- **Node.js 20+** and **npm**
- **MongoDB Community Server** (recommended for persistent storage; if unavailable locally, `ALLOW_IN_MEMORY_FALLBACK=true` lets you explore the app in volatile session memory with a visible warning banner)
- **GroqCloud API Key** (free/developer key from https://console.groq.com/ for Whisper & LLM reasoning; without a key, offline deterministic fallbacks operate transparently)
- **Optional:** `HF_DIARIZATION_TOKEN` + `pyannote.audio` if you want neural Pyannote diarization instead of the built-in local MFCC/VAD speaker clustering.

---

## Environment Variables (`backend/.env`)

```env
GROQ_API_KEY=
GROQ_BASE_URL=https://api.groq.com/openai/v1
GROQ_CHAT_MODEL=openai/gpt-oss-120b
GROQ_STT_MODEL=whisper-large-v3

MONGODB_URI=mongodb://localhost:27017
MONGODB_DB_NAME=recallguard
ALLOW_IN_MEMORY_FALLBACK=true

APP_ENV=development
MAX_UPLOAD_SIZE_MB=25
JWT_SECRET_KEY=recallguard-dev-local-jwt-secret-key-2026
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

HF_DIARIZATION_TOKEN=
PYANNOTE_MODEL=pyannote/speaker-diarization-3.1
```

> **Security Note:** Never put `GROQ_API_KEY` or `HF_DIARIZATION_TOKEN` in `frontend/` files or store them in MongoDB. All AI calls execute strictly through the FastAPI backend.

---

## Setup & Running on Windows PowerShell

### 1. Backend Setup (Terminal 1)

```powershell
cd C:\Users\asc\.gemini\antigravity\scratch\RecallGuard\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env -ErrorAction SilentlyContinue
# Edit .env to add your GROQ_API_KEY and MONGODB_URI if using local MongoDB
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- **Backend API Base:** http://127.0.0.1:8000
- **FastAPI Swagger Docs:** http://127.0.0.1:8000/docs

### 2. Frontend Setup (Terminal 2)

```powershell
cd C:\Users\asc\.gemini\antigravity\scratch\RecallGuard\frontend
npm install
npm run dev
```

- **Frontend Application URL:** http://localhost:5173

---

## Default Fictional Laboratory Accounts

| Role | Username | Password |
| :--- | :--- | :--- |
| **Investigator** | `investigator` | `Investigator!2026` |
| **Forensic Analyst** | `analyst` | `Analyst!2026` |
| **Legal Reviewer** | `legal` | `Legal!2026` |
| **Administrator** | `admin` | `RecallGuard!2026` |

---

## Loading the Demonstration Case (`RG-2026-001`)

1. Sign in with any laboratory account (e.g. `investigator`).
2. On the **Dashboard** or **Case Management** page, click **Load Demonstration Case**.
3. This populates **Case RG-2026-001 — The Riverside Robbery** (`DEMO DATA — FICTIONAL SCENARIO`) with three synthetic witness interview transcripts demonstrating how an interviewer's suggestive question (*"could it have been red?"*) in Session 2 appears in Witness-A's Session 3 account.

---

## Running Backend Tests

```powershell
cd C:\Users\asc\.gemini\antigravity\scratch\RecallGuard\backend
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Troubleshooting & Limitations

- **MongoDB not installed locally:** Set `ALLOW_IN_MEMORY_FALLBACK=true` in `backend/.env` to evaluate all modules in session memory (data resets on server restart). Set `ALLOW_IN_MEMORY_FALLBACK=false` in production so missing MongoDB returns HTTP 503 cleanly.
- **Groq API quota or missing key:** RecallGuard never fabricates Groq results. When `GROQ_API_KEY` is empty or Groq returns HTTP 429/5xx, the platform switches to clearly labelled offline deterministic fallbacks.
- **Urdu / Punjabi / Mixed-language transcription:** Whisper Large V3 supports multilingual audio, but dialectal variations and noisy field recordings can introduce transcription errors; always verify the working transcript against the preserved original audio.
- **Legal & Biometric Scope:** RecallGuard does not determine court admissibility, witness truthfulness, deception, or biometric speaker identity.
