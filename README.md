# Scheme Assistant

A chatbot that answers questions about Indian government schemes. It turns each question into a Cypher query, runs it on a Neo4j graph, and shows the matching schemes. Questions can be typed or spoken, in English or Marathi.

Example questions:

- `schemes for farmers in Patna`
- `how many schemes are available in maharashtra`
- `list all schemes by health department`
- `schemes for minorities`

## How it works

```
Vue frontend (5173) → Flask API (5000) → Cypher query → Neo4j (7687)
```

1. Marathi questions are translated to English with Google Translate.
2. If [Ollama](https://ollama.com) is installed with the `qwen2.5-coder:7b` model, it writes the Cypher query.
3. If Ollama is missing or fails, a rule-based engine builds the query from the locations, departments and founders in the graph. **The app works without Ollama.**
4. The results are returned as a list. Spoken questions are also answered aloud, by the computer running the backend.

## Requirements

- Python 3.13
- Node.js 20.19+ or 22.12+
- Neo4j, running locally
- Optional: Ollama with `qwen2.5-coder:7b` (4.7 GB download, suits a GPU with 6 GB of memory)
- Internet access, for Marathi translation only

## Setup

Run these in PowerShell from the project folder.

**1. Backend**

```powershell
python -m venv backend\venv
backend\venv\Scripts\python -m pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
```

Edit `backend\.env` and enter your Neo4j password. Skip the copy if you already have a `.env`, because it would be overwritten.

**2. Frontend**

```powershell
npm --prefix frontend install
```

**3. Load the data** (once, with Neo4j running)

```powershell
backend\venv\Scripts\python backend\import_schemes.py
```

This loads the 500 schemes in `backend/dataset.csv`.

**4. Optional: enable the LLM**

```powershell
ollama pull qwen2.5-coder:7b
```

## Run

Start Neo4j first.

**In VS Code:** open the project folder and press `Ctrl+Shift+B`. This starts the backend and frontend in two terminals.

**Or manually,** in two terminals:

```powershell
backend\venv\Scripts\python backend\app.py
```

```powershell
npm --prefix frontend run dev
```

Then open <http://localhost:5173>.

## Settings

Backend settings go in `backend/.env`:

| Variable | Default | Purpose |
| --- | --- | --- |
| `NEO4J_URI` | `bolt://localhost:7687` | Neo4j address |
| `NEO4J_USERNAME` | `neo4j` | Neo4j user |
| `NEO4J_PASSWORD` | `password` | Neo4j password |
| `OLLAMA_MODEL` | `qwen2.5-coder:7b` | Model that writes the queries. Use `qwen2.5-coder:3b` on slower machines. |
| `PORT` | `5000` | API port |
| `FLASK_DEBUG` | `true` | Auto-reload and debugger |

To point the frontend at another API address, set `VITE_API_URL` in `frontend/.env`.

> The API listens on all network interfaces, with debug mode on by default. Set `FLASK_DEBUG=false` on shared networks and anywhere you deploy it.

## API

`POST /ask`

```json
{ "question": "schemes for farmers in Patna", "speech_lang": "en-IN" }
```

Use `mr-IN` for Marathi. Set `speech_mode` to `true` to have the answer read aloud. The response contains `answer`, `type` (`list` or `text`), `lang`, and the `cypher` that was run.

`GET /health` returns `{"status": "ok"}`.

## Graph model

Every relationship starts at a `Scheme` node, except `OF_LOCATION`.

| Relationship | Points to |
| --- | --- |
| `IS_UNDER` | `SchemeBy` (Central, State, District...) |
| `HAS_LOCATION` | `Location` |
| `LIES_UNDER` | `Department` |
| `FOUNDED_BY` | `Founder` |
| `BENEFITS` | `Beneficiary` |
| `HAS_OBJECTIVE` | `Objective` |
| `DETAILS` | `Description` (uses `text`, not `name`) |
| `HAS_TAG` | `Tag` |
| `OF_LOCATION` | `SchemeBy` → `Location` |

## Project structure

```
backend/
  app.py               Flask API
  chatbot.py           Translation and text-to-speech
  cypher_generator.py  Question to Cypher (LLM and rule-based)
  graph_query.py       Neo4j queries
  config.py            Neo4j and Ollama settings
  import_schemes.py    Loads dataset.csv into Neo4j
  examples.json        Example queries for the LLM prompt
frontend/
  src/components/Chat.vue   Chat interface
.vscode/tasks.json     "Run app" task
```

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `Gazetteer load attempt ... returned no data` | Start Neo4j, check `backend/.env`, and make sure the data is loaded. |
| `LLM Cypher generation failed` in the log | Expected without Ollama. The rule-based engine is used instead. |
| "Couldn't translate your question right now" | Google Translate is unreachable or rate-limiting. Wait, or ask in English. |
| The microphone does nothing | Use Chrome or Edge and allow microphone access. |
