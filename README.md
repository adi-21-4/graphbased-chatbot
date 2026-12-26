# Scheme Assistant

A chatbot that answers questions about Indian government schemes. The schemes are stored in a Neo4j graph. A local LLM works out what is being asked, the app searches the graph, and the LLM writes a reply from what was found. No question data is sent to a cloud LLM.

- Ask by typing or speaking, in English or Marathi. Replies are in English.
- Ask follow-ups: `tell me about the first one`, `what about Gujarat?`
- Keep several chats and rename them: use the pencil icon or double-click a name. Chats are saved in the browser.
- Light and dark mode: use the moon or sun button at the top. It follows your computer's setting until you choose.
- Works without the LLM too, using a simpler keyword search.

> **Confirm on the official page before applying.** The 4,687 schemes are real, but they were collected in July 2026 and only 4 have been checked by hand since. See [Dataset](#dataset).

Example questions:

| Type | Example |
| --- | --- |
| Find schemes | `schemes for farmers in Bihar` |
| Describe yourself | `I'm a widow and need money` |
| Count | `how many schemes are available in maharashtra` |
| Compare | `compare farmer schemes in bihar and maharashtra` |
| Rank | `which department has the most schemes` |
| One scheme | `what documents do I need for the second one` |

## How it works

```
Question
   │  Marathi is translated to English
   ▼
1. Plan     LLM turns the question + recent chat into a search plan (JSON)
   ▼
2. Search   Code builds a read-only Cypher query from the plan and runs it on Neo4j
   ▼
3. Answer   LLM writes a short reply from the rows; the schemes are listed under it
```

For `schemes for farmers in Bihar`, the plan is:

```json
{ "action": "search", "tags": ["Farmer"], "locations": ["Bihar"], "department": "", "run_by": "", "scheme_name": "", "group_by": "", "keywords": "" }
```

**Answers come from the graph, not the data files.** Those are only read by the import script. The LLM sees just the few rows Neo4j returns.

**The LLM never writes Cypher.** Tags, places and departments must be values that exist in the graph, so it can't search for something made up or change the data.

**Some replies are written by code, not the LLM,** because a small model tends to invent details in these cases:

- Nothing matched.
- The question asks for documents, eligibility, amounts or how to apply. The scheme's own text is copied, with its date and official link.
- Schemes only match part of the question. The closest are listed first, with a count for each part.
- The question is not about schemes.

**When the LLM isn't ready,** keyword search answers instead and the chat shows "Basic search". Loading the model can take 1-2 minutes, so it starts in the background with the app. It stays loaded for 30 minutes after the last question.

## Requirements

- Python 3.13
- Node.js 20.19+ or 22.12+
- Neo4j 5 or later, running locally (tested on 2025.08)
- Optional: [Ollama](https://ollama.com) with `qwen2.5-coder:7b` (4.7 GB download, suits a GPU with 6 GB of memory)
- Internet access, for Marathi translation only

## Setup

Run these in PowerShell from the project folder.

**1. Backend**

```powershell
python -m venv backend\venv
```

```powershell
backend\venv\Scripts\python -m pip install -r backend\requirements.txt
```

Create the settings file. Skip this if you already have `backend\.env`, because it would be overwritten.

```powershell
Copy-Item backend\.env.example backend\.env
```

Then enter your Neo4j password in `backend\.env`.

**2. Frontend**

```powershell
npm --prefix frontend install
```

**3. Build the data.** The first run downloads 17 MB.

```powershell
backend\venv\Scripts\python backend\build_schemes.py
```

**4. Load the data,** with Neo4j running

```powershell
backend\venv\Scripts\python backend\import_schemes.py
```

**5. Optional: download the LLM**

```powershell
ollama pull qwen2.5-coder:7b
```

## Run

Start Neo4j first, and Ollama if you use it.

**In VS Code:** open the project folder and press `Ctrl+Shift+B`. This starts the backend and frontend in two terminals.

**Or manually,** in two terminals:

```powershell
backend\venv\Scripts\python backend\app.py
```

```powershell
npm --prefix frontend run dev
```

Then open <http://localhost:5173>.

## Dataset

`build_schemes.py` makes `backend/schemes.json`: 4,687 schemes, 680 central and 4,007 from 36 states and union territories.

**Source:** [Indian Government Schemes Dataset 2026](https://huggingface.co/datasets/smartduketech/indian-government-schemes-2025) by SmartDuke Technologies ([schemefit.com](https://schemefit.com)), licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). They collected it from [myscheme.gov.in](https://www.myscheme.gov.in) in July 2026. Changes made here: tidied text, new tags, repeats removed and the corrections below.

| Field | Example |
| --- | --- |
| `name`, `objective` | Pradhan Mantri Kisan Samman Nidhi (PM-KISAN) |
| `level`, `location` | `Central` and `National`, or `State` and `Bihar` |
| `government`, `department` | Government of Bihar, Social Welfare Department |
| `eligibility`, `benefits`, `documents`, `apply` | Copied from the source |
| `link`, `source`, `collected` | Official link, myScheme page, date collected |
| `tags` | Assigned by rule from a fixed list in `build_schemes.py` |
| `exclusions`, `note`, `verified`, `verified_source` | Only for schemes in `corrections.json` |
| `machine_criteria` | Age, income, gender and caste limits read by the source's software. Not loaded into the graph. |

### Known limits

- **Amounts and rules may be out of date.** For example, myScheme showed ₹400 for Bihar's old-age pension when the state site said ₹1,100.
- **Exclusions are missing** for all but the schemes in `corrections.json`. The bot says so when asked who is eligible.
- **`machine_criteria` can be wrong**, for example where rural and urban income limits differ. Don't decide eligibility from it without checking.
- It has no deadlines or phone numbers.
- myScheme's terms restrict automated copying of its site. Check with them before publishing or selling something built on this data.

### Correcting a scheme

Add it to `backend/corrections.json` under its `id`, with the official page you checked in `verified_source` and the date in `verified`. Then build and import again, and restart the backend.

### Updating the data

To get a newer copy of the source, delete `backend/data/smartduke/Schemes.csv` before building.

Importing makes the graph match the file, so anything no longer in the file is deleted from the graph. If a load fails part-way, the graph is left as it was.

To compare the graph with the file without changing anything:

```powershell
backend\venv\Scripts\python backend\import_schemes.py --check
```

## Graph model

A `Scheme` node holds the scheme's text: objective, eligibility, benefits, documents, how to apply and links. Everything searches filter on is a separate, shared node:

| Relationship | From → to | Field |
| --- | --- | --- |
| `HAS_TAG` | `Scheme` → `Tag`, one per tag | `tags` |
| `HAS_LOCATION` | `Scheme` → `Location` | `location` |
| `PART_OF` | `Location` → `Location` | `location` |
| `LIES_UNDER` | `Scheme` → `Department` | `department` |
| `IS_UNDER` | `Scheme` → `SchemeBy` | `level` |
| `FOUNDED_BY` | `Scheme` → `Founder` | `government` |
| `BENEFITS` | `Scheme` → `Beneficiary` | `beneficiaries` |

- **Places form a tree:** Bihar → National. A search for Bihar counts nationwide schemes separately. The real data has no schemes below state level.
- **Tags include the broader group:** a scheme for widows is also tagged `Women`.
- **A full-text index** on the scheme text finds words no tag covers, such as "boat motor".
- A uniqueness constraint on each label prevents duplicates and speeds up lookups.

To see it in Neo4j Browser:

```cypher
MATCH (s:Scheme)-[:HAS_TAG]->(:Tag {name: "Farmer"})
MATCH (s)-[r]->(n)
RETURN s, r, n LIMIT 50
```

## Settings

Backend settings go in `backend/.env`:

| Variable | Default | Purpose |
| --- | --- | --- |
| `NEO4J_URI` | `bolt://localhost:7687` | Neo4j address |
| `NEO4J_USERNAME` | `neo4j` | Neo4j user |
| `NEO4J_PASSWORD` | `password` | Neo4j password |
| `OLLAMA_MODEL` | `qwen2.5-coder:7b` | Model that plans searches and writes answers. Try `qwen2.5-coder:3b` on slower machines. |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Ollama address |
| `PORT` | `5000` | API port |
| `FLASK_DEBUG` | `true` | Auto-reload and debugger |

To point the frontend at another API address, set `VITE_API_URL` in `frontend/.env`.

> The API listens on all network interfaces, with debug mode on by default. Set `FLASK_DEBUG=false` on shared networks and anywhere you deploy it.

## API

### `POST /ask`

```json
{
  "question": "tell me about the first one",
  "speech_lang": "en-IN",
  "speech_mode": false,
  "history": [
    { "question": "schemes for farmers in Bihar", "answer": "...", "schemes": ["scheme name", "scheme name"] }
  ]
}
```

Only `question` is required. Use `mr-IN` for Marathi. `speech_mode` reads the answer aloud on the computer running the backend. The last three `history` items are used.

| Response field | Meaning |
| --- | --- |
| `answer` | The reply text |
| `schemes` | Matching schemes (up to 200) with their objective, department and location |
| `mode` | `llm`, or `basic` for keyword search |
| `cypher` | The query that was run, empty if there was none |
| `question`, `lang`, `type` | The original question, its language, and always `text` |

Errors return `{"error": "..."}` with status 400 (empty question), 503 (Neo4j or translation unavailable) or 500.

### `GET /health`

Returns `{"status": "ok"}`.

## Project structure

```
backend/
  app.py               Flask API
  assistant.py         Plans the search (LLM or keywords), runs it and writes the answer
  llm.py               Ollama client, loads the model in the background
  graph_query.py       Neo4j connection and queries
  chatbot.py           Translation and text-to-speech
  config.py            Settings from .env
  build_schemes.py     Makes schemes.json from the published source
  corrections.json     Facts checked by hand against official sites
  import_schemes.py    Loads and checks the data
  places.py            Finds the state for a city or district
  tests/               Run with: python -m unittest discover tests (from backend)
frontend/
  src/style.css             Colours for light and dark mode (change the theme here)
  src/theme.js              Switches and remembers light or dark mode
  src/reach.js              Works out if a scheme is local, state or national
  src/components/
    Chat.vue                Main screen: sends questions, saves chats
    ChatSidebar.vue         Chat list
    ChatMessage.vue         One question or reply
    Composer.vue            Question box
    SchemeList.vue          Schemes in an answer, with filters
    Skeleton.vue            Placeholder while schemes load
    RenameInput.vue         Field for renaming a chat
    Icon.vue                Icons
.vscode/tasks.json     "Run app" task
```

## Troubleshooting

| Problem | Fix |
| --- | --- |
| "Basic search" under every answer | Check Ollama is running and the model is downloaded (`ollama list`). If it is, close other apps to free memory or use `qwen2.5-coder:3b`. |
| "Can't reach the scheme database" | Start Neo4j and check `backend/.env`. |
| `Neo4j has no schemes` | Run `import_schemes.py`. |
| "Couldn't translate your question right now" | Google Translate is unreachable or rate-limiting. Wait, or ask in English. |
| The microphone does nothing | Use Chrome or Edge and allow microphone access. |
