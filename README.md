# Scheme Assistant

A chatbot that answers questions about Indian government schemes. The schemes are stored in a Neo4j graph. A local LLM works out what is being asked, the app searches the graph, and the LLM writes a reply from what was found. No question data is sent to a cloud LLM.

- Ask by typing or speaking, in English or Marathi. Replies are in English.
- Ask follow-ups: `tell me about the first one`, `what about Gujarat?`
- Keep several chats and rename them: use the pencil icon or double-click a name. Chats are saved in the browser.
- Light and dark mode: use the moon or sun button at the top. It follows your computer's setting until you choose.
- Works without the LLM too, using a simpler keyword search.

> **The dataset is sample data.** Don't use it to decide whether someone qualifies for a scheme. See [Dataset](#dataset).

Example questions:

| Type | Example |
| --- | --- |
| Find schemes | `schemes for farmers in Patna` |
| Describe yourself | `I'm a widow and need money` |
| Count | `how many schemes are available in maharashtra` |
| Compare | `compare farmer schemes in bihar and maharashtra` |
| Rank | `which department has the most schemes` |
| One scheme | `who founded the second one` |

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

For `schemes for farmers in Patna`, the plan is:

```json
{ "action": "search", "tags": ["Farmer"], "locations": ["Patna"], "department": "", "run_by": "", "scheme_name": "", "group_by": "", "keywords": "" }
```

**Answers come from the graph, not the CSV.** The CSV is only read by the import script. The LLM sees just the few rows Neo4j returns.

**The LLM never writes Cypher.** Tags, places and departments must be values that exist in the graph, so it can't search for something made up or change the data.

**Some replies are written by code, not the LLM,** because a small model tends to invent details in these cases:

- Nothing matched.
- The question asks for something the data lacks, such as documents or eligibility.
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

**3. Load the data,** with Neo4j running

```powershell
backend\venv\Scripts\python backend\import_schemes.py
```

**4. Optional: download the LLM**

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

`backend/dataset.csv` has 453 schemes, one per row:

| Column | Example |
| --- | --- |
| `schemeName` | National Youth Apprenticeship Scheme (must be unique) |
| `schemeBy` | Central, State, District, Municipal, Taluka or Private |
| `schemeLocation` | `National`, `Bihar` or `Patna, Bihar` |
| `foundedBy` | Ministry of Education |
| `departmentName` | Education Department |
| `Beneficiary` | Individual, Family, or Individual / Group |
| `schemeObjective` | To encourage meritorious students to continue their education |
| `description` | Free text |
| `tags` | `Merit, Student, Scholarship, Urban` |

### Known limits

The fields agree with each other, but it is still sample data that hasn't been checked against real schemes:

- **It has no eligibility rules, benefit amounts, documents, deadlines or links.** The bot says so when asked.
- Ministries, departments and aims were assigned by rule from each scheme's topic, not looked up.
- Descriptions are built from the other columns, so they add no new facts.

The original 500-row file had many contradictions, such as fishing schemes under the Ministry of Education. It is still in the git history. 47 rows that became repeats after the corrections were merged.

Replacing it with verified data would improve answers more than a larger model would.

### Updating the data

Edit `dataset.csv`, run the import again, then restart the backend:

```powershell
backend\venv\Scripts\python backend\import_schemes.py
```

Each scheme's links are rebuilt from its row. If the load fails part-way, the graph's data is left as it was.

Schemes no longer in the CSV are relabelled `RetiredScheme`, which the app ignores. To delete them for good, along with nodes nothing links to, add `--prune`.

To compare the graph with the CSV without changing anything:

```powershell
backend\venv\Scripts\python backend\import_schemes.py --check
```

## Graph model

A `Scheme` node holds its `name`, `objective` and `description`. Everything searches filter on is a separate, shared node:

| Relationship | From → to | CSV column |
| --- | --- | --- |
| `HAS_TAG` | `Scheme` → `Tag`, one per tag | `tags` |
| `HAS_LOCATION` | `Scheme` → `Location` | `schemeLocation` |
| `PART_OF` | `Location` → `Location` | `schemeLocation` |
| `LIES_UNDER` | `Scheme` → `Department` | `departmentName` |
| `IS_UNDER` | `Scheme` → `SchemeBy` | `schemeBy` |
| `FOUNDED_BY` | `Scheme` → `Founder` | `foundedBy` |
| `BENEFITS` | `Scheme` → `Beneficiary` | `Beneficiary` |

- **Places form a tree:** Patna → Bihar → National. A search for Patna also finds schemes covering all of Bihar, and counts nationwide ones separately.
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
    { "question": "schemes for farmers in Patna", "answer": "...", "schemes": ["scheme name", "scheme name"] }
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
  import_schemes.py    Loads and checks the data
  dataset.csv          The schemes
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
