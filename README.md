<div align="center">

# 🦥 SlothOS

### Your life admin, handled slowly, safely, and 100% offline.

**A privacy-first AI assistant that reads your bills and receipts, turns them into actionable tasks, and never sends a single byte to the cloud.**

<br/>

![Offline](https://img.shields.io/badge/100%25-Offline-2f6b3a?style=for-the-badge)
![Privacy First](https://img.shields.io/badge/Privacy-First-e08a2c?style=for-the-badge)
![Gemma 2B](https://img.shields.io/badge/LLM-Gemma%202B-f2c94c?style=for-the-badge&logoColor=black)
![Ollama](https://img.shields.io/badge/Runs%20on-Ollama-1f2937?style=for-the-badge)
![Hacktoberfest](https://img.shields.io/badge/Hacktoberfest-DEV%20Challenge-8b5cf6?style=for-the-badge)

![React](https://img.shields.io/badge/React-20232A?style=flat-square&logo=react&logoColor=61DAFB)
![Vite](https://img.shields.io/badge/Vite-646CFF?style=flat-square&logo=vite&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-38B2AC?style=flat-square&logo=tailwind-css&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=flat-square&logo=sqlite&logoColor=white)

[Features](#-the-6-core-features) · [Architecture](#-architecture--flowcharts) · [Hackathon Tracks](#-hackathon-track-qualifications) · [Getting Started](#-getting-started)

</div>

---

## 🌿 What is SlothOS?

Most "AI assistants" want your documents in *their* cloud. SlothOS flips that: it brings a small, open-weight model to **your** machine, reads your electricity bills, rent receipts and insurance letters, and turns them into a clean list of deadlines and amounts.

And it's deliberately **slow and steady**. When two documents disagree, SlothOS doesn't quietly pick a winner. It raises its hand, shows you the evidence, and lets *you* decide.

> *"A sloth never rushes, never drops the branch, and always checks twice."*

---

## 🔒 Why SlothOS? (The Privacy Problem)

Life-admin documents are among the most sensitive files you own: account numbers, addresses, balances, payment history. Yet the typical AI workflow looks like this:

| The usual way ☁️ | The SlothOS way 🦥 |
|---|---|
| Upload bills to a third-party server | Files never leave your machine |
| Opaque model, unclear data retention | Open-weight Gemma 2B running locally via Ollama |
| Confident answers, no proof | Every extraction cites a **verbatim quote** from the source |
| Silent auto-merge of conflicting data | Conflicts are flagged **"Needs Review"** for a human |
| Breaks when the internet drops | Works on a plane, in a cabin, or behind a firewall |

**Our principles**

- 🛡️ **Privacy by architecture, not by policy.** There is no cloud component to trust.
- 🧾 **Evidence over vibes.** If the AI can't quote it, it doesn't claim it.
- 🤝 **Human in the loop.** Automation proposes; you approve.
- 🪫 **Fail gracefully.** Missing dependency? You get instructions, not a stack trace.

---

## 🏗️ Architecture & Flowcharts

### System Architecture

```mermaid
flowchart LR
    U["👤 User"] --> FE["⚛️ React + Vite + Tailwind<br/>Frontend"]
    FE -- "REST / JSON" --> API["🐍 FastAPI<br/>Backend"]

    API --> DB[("🗄️ SQLite<br/>Documents, Tasks, Flags")]
    API --> OLL["🦙 Ollama<br/>gemma2:2b"]
    API --> GFY["🕸️ Graphify CLI<br/>graphifyy"]

    OLL -- "Extractions + verbatim quotes" --> API
    GFY -- "Knowledge graph" --> API
    GFY -. "Structured relationships" .-> OLL

    subgraph LOCAL["🔐 Your Machine, Zero Cloud Calls"]
        FE
        API
        DB
        OLL
        GFY
    end
```

### Cross-Doc Intelligence: Conflict Detection Flow

```mermaid
flowchart TD
    A["📄 New document uploaded"] --> B["🧠 Gemma 2B extracts<br/>deadline, amount, Account ID"]
    B --> C{"Every field backed by<br/>a verbatim quote?"}
    C -- "No" --> D["❌ Reject the unsupported claim<br/>No hallucinated data is saved"]
    C -- "Yes" --> E["💾 Save to SQLite with evidence"]
    E --> F{"Shared Account ID with<br/>an existing document?"}
    F -- "No" --> G["✅ Create task as normal"]
    F -- "Yes" --> H{"Do the records contradict?<br/>e.g. unpaid bill vs paid receipt"}
    H -- "No" --> G
    H -- "Yes" --> I["⚠️ Flag as NEEDS REVIEW<br/>Nothing is overwritten"]
    I --> J["👤 Human reviews both documents<br/>and quoted evidence"]
    J --> K["✅ User resolves the conflict"]
    K --> G
```

---

## ✨ The 6 Core Features

### 📄 1. Smart Document Extraction
Drop in PDFs or text files and local **Gemma 2B** (`gemma2:2b`) pulls out the things that matter: **deadlines**, **amounts due**, and **account identifiers**, and converts them straight into tasks.

### 🔍 2. Evidence-Grounded AI
Hallucinations are the enemy of anything touching money. SlothOS forces the model to back every extracted field with a **verbatim quote** from the uploaded document. Click any task and see the exact sentence it came from. No quote, no claim.

### ⚔️ 3. Cross-Doc Intelligence (Conflict Detection)
SlothOS links documents through shared **Account IDs** and compares them. Found an unpaid bill *and* a paid receipt for the same account? Instead of silently overwriting one with the other, it raises a **"Needs Review"** warning and puts both pieces of evidence side by side.

### 💬 4. Ask SlothOS (Offline Conversational AI)
A chat interface for your paperwork: *"When is my internet bill due?"*, *"Did I pay the January rent?"* Answers are generated locally and never touch the network.

### 🕸️ 5. Graphify Integration (Knowledge Graph)
SlothOS integrates the open-source **`graphifyy`** CLI to turn a pile of disconnected files into a **visual, interactive map** of how your documents relate. That structured graph data is then fed into **Ask SlothOS**, giving the model a much better grasp of relationships between accounts, bills and receipts.

### 🪂 6. Graceful Failures
If the local AI engine is off or the model isn't pulled, SlothOS doesn't crash. The backend catches the error and the UI shows **clean, step-by-step remediation** (e.g. *"Start Ollama with `ollama serve`"*) so you're back on track in seconds.

---

## 🏆 Hackathon Track Qualifications

SlothOS is submitted to the **Hacktoberfest DEV Challenge** and targets two tracks.

### 🥇 Best Local Agentic Tool / Edge AI

| Criterion | How SlothOS delivers |
|---|---|
| Runs entirely locally | Inference via **Ollama** with `gemma2:2b`. No API keys, no cloud endpoints. |
| Agentic behavior | Extracts, cross-references and flags conflicts across documents, then hands decisions to the user. |
| Edge-friendly | A 2B-parameter model runs on a typical laptop, no GPU required. |
| Verified offline | Ships with **3 offline benchmarks** (see [Benchmarks](#-offline-benchmarks)). |
| Robust at the edge | Graceful degradation when the local engine is unavailable. |

### 🥇 Best Open-Source AI Project

| Criterion | How SlothOS delivers |
|---|---|
| Open-weight model | **Gemma 2B**, run locally, fully inspectable setup. |
| Open-source tooling | **Graphify (`graphifyy`)** for knowledge-graph generation, plus FastAPI, React and SQLite. |
| Transparent AI | Evidence-grounded outputs make every AI decision auditable. |
| Contribution-ready | Clear architecture, simple local setup, and a modular backend. |

---

## 📊 Offline Benchmarks

> Replace the placeholders below with your measured results before submitting.

| # | Benchmark | What it measures | Result |
|---|---|---|---|
| 1 | _e.g. Extraction accuracy_ | Deadline / amount correctness on sample documents | `TBD` |
| 2 | _e.g. Evidence grounding_ | % of extracted fields with a valid verbatim quote | `TBD` |
| 3 | _e.g. Conflict detection_ | Correctly flagged bill-vs-receipt contradictions | `TBD` |

Run them with:

```bash
cd backend
python -m benchmarks.run_all   # adjust to match your actual script
```

---

## 🧰 Tech Stack

| Layer | Technology |
|---|---|
| 🎨 **Frontend** | React · Vite · Tailwind CSS (custom earthy palette: forest greens 🌲, warm oranges 🍊, yellows 🌼) |
| ⚙️ **Backend** | Python · FastAPI |
| 🗄️ **Database** | SQLite |
| 🧠 **Local LLM** | Ollama · Gemma 2B (`gemma2:2b`) |
| 🕸️ **Knowledge Graph** | Graphify CLI (`graphifyy`) |

---

## 🚀 Getting Started

### Prerequisites

- **Python** 3.10+
- **Node.js** 18+ and npm
- **[Ollama](https://ollama.com/download)** installed
- ~2 GB free disk space for the model

### 1. Clone the repository

```bash
git clone https://github.com/<your-username>/slothos.git
cd slothos
```

### 2. Start the local AI engine (Ollama)

```bash
# Pull the open-weight model (one-time download)
ollama pull gemma2:2b

# Start the Ollama server (skip if it's already running as a service)
ollama serve
```

### 3. Install Graphify

```bash
pip install graphifyy
```

### 4. Launch the backend (FastAPI)

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

uvicorn main:app --reload --port 8000
```

API docs will be live at **http://localhost:8000/docs**.

### 5. Launch the frontend (React + Vite)

Open a new terminal:

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** and drop in your first bill. 🦥

### Troubleshooting

| Symptom | Fix |
|---|---|
| UI shows "AI engine unavailable" | Run `ollama serve` and confirm with `ollama list` that `gemma2:2b` is present. |
| Model not found | Run `ollama pull gemma2:2b`. |
| Graph view is empty | Make sure `graphifyy` is installed in the same environment as the backend. |
| Port already in use | Change the port, e.g. `uvicorn main:app --port 8001`, and update the frontend API URL. |

---

## 🤝 Contributing

Contributions are welcome, especially during Hacktoberfest! 🎃

1. Fork the repo
2. Create a feature branch: `git checkout -b feat/amazing-idea`
3. Commit your changes: `git commit -m "feat: add amazing idea"`
4. Push and open a Pull Request

Good first areas: new document types, more conflict-detection rules, additional benchmarks, UI polish.

---

## 📜 License

Distributed under the MIT License. See `LICENSE` for details.

---

<div align="center">

**Built with 🌿 patience for the Hacktoberfest DEV Challenge**

*Slow. Steady. Private.* 🦥

</div>