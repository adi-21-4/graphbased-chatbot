# Scheme Assistant

A chatbot that answers questions about Indian government schemes. The schemes are stored in a Neo4j graph. The app works out what is being asked, with help from a local LLM when the question isn't plain, then searches the graph and replies from what it finds. No question data is sent to a cloud LLM.

- Ask by typing or speaking, in English or Marathi. Replies are in English.
- **Check your eligibility:** answer up to 6 questions and see the schemes that fit. See [Eligibility check](#eligibility-check).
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
1. Plan     Code plans plain questions; the LLM plans the rest, using the recent chat (JSON)
   ▼
2. Search   Code builds a read-only Cypher query from the plan and runs it on Neo4j
   ▼
3. Answer   Code writes a short reply from the rows; the schemes are listed under it
```

For `schemes for farmers in Bihar`, the plan is:

```json
{ "action": "search", "tags": ["Farmer"], "locations": ["Bihar"], "department": "", "run_by": "", "scheme_name": "", "group_by": "", "keywords": "" }
```

**Plain questions skip the LLM.** If the code understands every word, as in the example above, it makes the plan itself in well under a second. A question that is clearly close in meaning to some scheme, like "I want to buy a cow", skips it too and takes about 0.2 seconds. Numbers, follow-ups like "and for women?" and anything less clear go to the LLM, which takes 1-2 seconds more.

**Answers come from the graph, not the data files.** Those are only read by the import script. Scheme names and eligibility data are kept in memory after first use, so restart the backend after importing.

**The LLM never writes Cypher.** Tags, places and departments must be values that exist in the graph, so it can't search for something made up or change the data.

**Almost every reply is written by code, not the LLM.** That is instant, and a small model tends to invent details. Documents, eligibility, amounts and how to apply are copied from the scheme's own text, with its date and official link. The LLM only writes the reply to other questions about one scheme, and to small talk.

**Search by meaning finds other words for the same thing.** "I need money to buy a cow" also finds dairy and cattle schemes. A small model, embeddinggemma, turns each scheme's name and description into a vector when the data is imported. Neo4j then finds the vectors closest to the question's. It is used for questions that need the LLM, and when a plain search finds nothing. The reply says how many schemes were added this way. Without the model, search still works, by words and tags only.

**When the LLM isn't ready,** keyword search answers instead and the chat shows "Basic search". Loading the model can take 1-2 minutes, so it starts in the background with the app. It stays loaded for 30 minutes after the last question.

## Eligibility check

Press "Check my eligibility", or ask `which schemes am I eligible for`. The app asks for state, age, gender, social category, yearly family income and situation (farmer, student, widow and so on). Everything except the state can be skipped.

Code compares the answers with the rules in the graph. The LLM isn't involved. Each scheme ends up as one of:

| Result | Meaning |
| --- | --- |
| Best match | Every rule that was read fits, and the scheme is for people like them or has no other conditions |
| Needs checking | Something is unclear, was skipped, or couldn't be read. The scheme says what. |
| Not listed | A clear rule excludes the person, or the scheme is only for organisations |

Under each scheme, "Also in the rules" shows the conditions the code couldn't read, word for word. Up to 200 schemes are listed, closest first.

**Where the rules come from:** `rules.py` reads them from the eligibility text while the data is built. It only uses plain sentences such as "The applicant should be between 18 and 60 years of age". Anything with alternatives, relaxations or limits that differ by group is marked for checking instead.

**How far to trust it:** in two random samples (260 rules, read by hand), 10 were wrong, about 4%. Those kinds of mistake were then fixed, but others will remain. About half the schemes have at least one rule the code could read; the rest are always "needs checking".

## Requirements

- Python 3.13
- Node.js 20.19+ or 22.12+
- Neo4j 5 or later, running locally (tested on 2025.08)
- Optional: [Ollama](https://ollama.com) with `qwen2.5-coder:7b` (4.7 GB download, suits a GPU with 6 GB of memory) and `embeddinggemma` (621 MB, for search by meaning)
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

```powershell
ollama pull embeddinggemma
```

If you add embeddinggemma after loading the data, run `import_schemes.py` again. The first time takes about 8 minutes more, to make the vectors. They are saved in `backend/data/`, so later runs only make the changed ones.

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
| `rules` | Age, income, gender, category and group rules read by `rules.py`, and the conditions it couldn't read |
| `machine_criteria` | The same kind of limits read by the source's software. Not loaded into the graph. |

### Known limits

- **Amounts and rules may be out of date.** For example, myScheme showed ₹400 for Bihar's old-age pension when the state site said ₹1,100.
- **Exclusions are missing** for all but the schemes in `corrections.json`. The bot says so when asked who is eligible.
- **`machine_criteria` can be wrong**, for example where rural and urban income limits differ. The eligibility check only uses it to notice when `rules.py` may have missed something.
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
| `HAS_RULES` | `Scheme` → `Eligibility`, one per scheme | `rules` |
| `FOR_GENDER` | `Eligibility` → `Gender` | `rules.gender` |
| `FOR_CATEGORY` | `Eligibility` → `Category` (SC, ST, OBC, DNT, General) | `rules.categories` |
| `FOR_GROUP` | `Eligibility` → `Group` (Farmer, Student, Widow...) | `rules.groups` |
| `AIMED_AT`, `AIMED_AT_CATEGORY` | `Eligibility` → `Group`, `Category` | from `tags`, when no sentence says it clearly |

- **`Eligibility` nodes hold the limits:** `age_min`, `age_max`, and yearly income as `income_sure` (fits everywhere) and `income_max` (above this nobody fits). They differ when rural and urban limits do. `check` lists unclear topics and `other` the unread conditions.
- **`FOR_GROUP` has a `condition` number:** a person needs one group from each number.
- **Places form a tree:** Bihar → National. A search for Bihar counts nationwide schemes separately. The real data has no schemes below state level.
- **Tags include the broader group:** a scheme for widows is also tagged `Women`.
- **A full-text index** on the scheme text finds words no tag covers, such as "boat motor".
- **A vector index** on `Scheme.vector` finds schemes by meaning.
- A uniqueness constraint on each label prevents duplicates and speeds up lookups.

To see it in Neo4j Browser:

```cypher
MATCH (s:Scheme)-[:HAS_TAG]->(:Tag {name: "Farmer"})
MATCH (s)-[r]->(n)
RETURN s, r, n LIMIT 50
```

Schemes a 65-year-old widow could fit:

```cypher
MATCH (s:Scheme)-[r1:HAS_RULES]->(e:Eligibility)-[r2:FOR_GROUP]->(g:Group {name: "Widow"})
WHERE coalesce(e.age_min, 0) <= 65 <= coalesce(e.age_max, 200)
RETURN s, r1, e, r2, g LIMIT 50
```

## Settings

Backend settings go in `backend/.env`:

| Variable | Default | Purpose |
| --- | --- | --- |
| `NEO4J_URI` | `bolt://localhost:7687` | Neo4j address |
| `NEO4J_USERNAME` | `neo4j` | Neo4j user |
| `NEO4J_PASSWORD` | `password` | Neo4j password |
| `OLLAMA_MODEL` | `qwen2.5-coder:7b` | Model that plans searches and writes answers. Try `qwen2.5-coder:3b` on slower machines. |
| `OLLAMA_ALL_ON_GPU` | `yes` | Puts the whole model on the graphics card, which is faster. Use `no` if the card has less than 6 GB. |
| `EMBED_MODEL` | `embeddinggemma` | Model for search by meaning. Import again after changing it. |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Ollama address |
| `PORT` | `5000` | API port |
| `FLASK_DEBUG` | `false` | Set to `true` for auto-reload and the debugger. Otherwise the API runs on waitress |

To point the frontend at another API address, set `VITE_API_URL` in `frontend/.env`.

> The API listens on all network interfaces. Only turn on `FLASK_DEBUG` on a network you trust.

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

`start_check` is `true` when the question asks what the person is eligible for, so the app should show the questions. `check_answers` then holds the answers already known, such as `{"state": "Bihar"}`.

### `/eligibility`

`GET` returns the choices for `states`, `genders`, `categories` and `groups`. `POST` takes the answers:

```json
{ "state": "Bihar", "age": 68, "gender": "Female", "category": "SC", "income": 60000, "groups": ["Widow"] }
```

Only `state` is required. Leave out skipped answers; `"groups": []` means "none of these". It returns `answer`, `counts` (`checked`, `likely`, `check`) and `schemes`, each with `fit` (`likely` or `check`), `matches`, `to_check`, `conditions` and `more_conditions`. A bad answer returns status 400.

### `GET /health`

Returns `{"status": "ok"}`.

## Accuracy tests

The [accuracy report](evaluation/accuracy_report.pdf) compares Scheme Assistant with text search in a CSV file. A [second report](evaluation/meaning_report.pdf) tests search by meaning, which was added later. Results were marked by AI judges, and a person checked 50 of the marks behind the accuracy report, agreeing with 37.

| Questions | Scheme Assistant | Ranked CSV search | Basic CSV search |
| --- | --- | --- | --- |
| Accuracy report, 50 new questions | 46 answered well (34 before fixes) | 25 | 22 |
| Search by meaning, 40 new questions | 30 answered well (20 without it) | 12 | 12 |

The two sets have a different mix of questions, so compare the systems within a row, not between rows. The second has more everyday wording, which is the hardest type.

The questions, results, judgements and scripts are in `evaluation/`.

## Project structure

```
backend/
  app.py               Flask API
  assistant.py         Plans the search (LLM or keywords), runs it and writes the answer
  llm.py               Ollama client, loads the model in the background
  meaning.py           Search by meaning: makes the vectors and compares them
  graph_query.py       Neo4j connection and queries
  chatbot.py           Translation and text-to-speech
  config.py            Settings from .env
  build_schemes.py     Makes schemes.json from the published source
  corrections.json     Facts checked by hand against official sites
  rules.py             Reads who can apply from the eligibility text
  eligibility.py       Compares a person's answers with those rules
  import_schemes.py    Loads and checks the data
  places.py            Finds the state for a city or district
  tests/               Run with: python -m unittest discover tests (from backend)
frontend/
  src/style.css             Colours for light and dark mode (change the theme here)
  src/api.js                Backend address
  src/theme.js              Switches and remembers light or dark mode
  src/reach.js              Works out if a scheme is local, state or national
  src/dataset.js            How many schemes there are and when they were collected
  src/seedScene.js          Draws the seed head in 3D with three.js: one point for each scheme
  src/components/
    Chat.vue                Main screen: sends questions, saves chats
    SeedHead.vue            Shows the seed head: it ripples while listening, sends out a ring while searching
    BrandMark.vue           The app's mark, a small seed head
    ChatSidebar.vue         Chat list
    ChatMessage.vue         One question or reply
    Composer.vue            Question box
    EligibilityForm.vue     The eligibility questions
    SchemeList.vue          Schemes in an answer, with filters
    Skeleton.vue            Placeholder while schemes load
    RenameInput.vue         Field for renaming a chat
    Icon.vue                Icons
.vscode/tasks.json     "Run app" task
brains.txt             How everything works, in detail
```

## Troubleshooting

| Problem | Fix |
| --- | --- |
| "Basic search" under every answer | Check Ollama is running and the model is downloaded (`ollama list`). If it is, close other apps to free memory or use `qwen2.5-coder:3b`. |
| "Can't reach the scheme database" | Start Neo4j and check `backend/.env`. |
| `Neo4j has no schemes` | Run `import_schemes.py`. |
| "Couldn't translate your question right now" | Google Translate is unreachable or rate-limiting. Wait, or ask in English. |
| The microphone does nothing | Use Chrome or Edge and allow microphone access. |
