# IT Support Helpdesk Assistant — Oracle IAT

A local conversational IT support application built using Oracle IAT SDKs, Ollama and Oracle Database.

The assistant retrieves guidance from reviewed support documentation, answers with source references, records employee-reported troubleshooting outcomes and prepares escalation summaries.

This repository contains the complete learning application. It is separate from the four workshop repositories containing intentional defects.

## Project overview

Employees can ask about:

- Windows built-in VPN.
- Desktop application installation and repair.
- Microsoft Store applications.
- Microsoft work or school account access.

The assistant uses four tools:

| Tool | Purpose |
| --- | --- |
| `search_support_knowledge` | Search the indexed documentation for relevant passages and source references. |
| `get_support_document_section` | Read a complete reviewed page when additional context is needed. |
| `record_troubleshooting_outcome` | Record an employee-reported SUCCESS, FAILURE or SKIPPED outcome against a known step. |
| `prepare_escalation_summary` | Prepare a draft containing the issue, shared guidance, reported outcomes and unresolved questions. |

The application provides guidance and prepares drafts. It does not change device settings, reset accounts or submit helpdesk tickets.

## Architecture

```text
Knowledge preparation — run during initial setup
------------------------------------------------
Original PDFs + sources.json + reviewed page JSON
                         |
                         v
              IAT Ingestion SDK
       Custom parser + local embedding adapter
                         |
                         v
              Local Oracle Database
              Text + vectors + metadata


Interactive application
-----------------------
Browser frontend
       |
       | POST /chat
       v
IAT Service SDK
       |
       v
IAT Agent SDK <-----------------> Ollama: qwen3:4b
       |
       | Model selects tools
       |
       +-- search_support_knowledge
       |       |
       |       +-- Local query embedding
       |       +-- IAT Retrieval SDK
       |       +-- Local Oracle Database
       |
       +-- get_support_document_section
       |       |
       |       +-- Reviewed page JSON
       |
       +-- record_troubleshooting_outcome
       |       |
       |       +-- In-memory conversation records
       |
       +-- prepare_escalation_summary
               |
               +-- Draft from conversation records
```

The service passes messages to the native IAT agent workflow. The frontend does not choose tools, and the HTTP endpoint does not replace the agent with hardcoded question routing.

## Technology and versions

| Component | Configuration |
| --- | --- |
| Development platform | Windows and PowerShell in VS Code |
| Python | 3.12 |
| IAT Agent SDK | 2.6.3 |
| IAT RAG Ingestion SDK | 3.0.6 |
| IAT RAG Retrieval SDK | 1.1.22 |
| IAT Service SDK | 1.1.26 |
| IAT Common SDK | 1.7.3 |
| Local language model | `qwen3:4b` |
| Local embedding model | `qwen3-embedding:0.6b` |
| Embedding dimensions | 1024 |
| Database | Oracle Database with VECTOR support |
| Application database user | `IT_SUPPORT_APP` |
| Database service | `FREEPDB1` |
| Vector table | `IT_SUPPORT_EMBEDDINGS` |
| API port | 8001 |
| Ollama port | 11434 |

`requirements.txt` contains the full Python dependency baseline.

Evaluation SDK is not required for this application.

## Repository structure

```text
IT_SUPPORT_IAT/
├── .gitignore
├── README.md
├── requirements.txt
├── local_embeddings.py
├── create_ingestion_table.py
│
├── knowledge-base/
│   ├── sources.json
│   ├── *.pdf
│   └── cleaned/
│       ├── MS_WINDOWS_VPN_001.pages.json
│       ├── MS_WINDOWS_INSTALL_001.pages.json
│       ├── MS_STORE_APPS_001.pages.json
│       └── MS_WORK_ACCOUNT_001.pages.json
│
├── ingestion_pipeline/
│   ├── __init__.py
│   ├── ingestion_config.yaml
│   ├── helpdesk_pipeline.py
│   └── run_ingestion.py
│
├── retrieval_pipeline/
│   ├── __init__.py
│   ├── helpdesk_retrieval.py
│   ├── document_sections.py
│   └── test_retrieval.py
│
├── agent_pipeline/
│   ├── __init__.py
│   ├── agent_config.yaml
│   ├── helpdesk_tools.py
│   ├── helpdesk_session.py
│   └── run_agent.py
│
├── service_pipeline/
│   ├── __init__.py
│   └── app.py
│
└── frontend/
    └── index.html
```

Run the commands in this guide from the repository root.

## Prerequisites

Install or obtain access to:

1. Git.
2. Python 3.12.
3. VS Code with the Python extension.
4. Ollama for Windows.
5. Oracle Database with VECTOR support.
6. An Oracle administrative connection for creating the application user.
7. Access to the internal Oracle package registry for installing IAT SDKs.

For the optional database container setup, install Docker Desktop with Linux container support.

Allow sufficient memory and disk space for Oracle, the Python environment, Ollama and both downloaded models. The application has been exercised using CPU inference; a GPU is optional. CPU responses can take several minutes.

The Python environment, Oracle database and Ollama models are not included in Git.

## 1. Clone the repository

In the VS Code PowerShell terminal:

```powershell
git clone https://github.com/Jithendran-14/IT_SUPPORT_IAT.git
Set-Location .\IT_SUPPORT_IAT
code .
```

If working with an existing checkout, open that folder instead.

## 2. Create and activate the Python environment

For a new installation:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Confirm the interpreter:

```powershell
python --version
python -c "import sys; print(sys.executable)"
```

Expected:

- Python 3.12.
- An interpreter path inside the selected environment.

In VS Code:

1. Press **Ctrl+Shift+P**.
2. Select **Python: Select Interpreter**.
3. Select `.venv\Scripts\python.exe`.

If an existing compatible shared environment is being reused, activate and select that environment instead. Do not copy another project's `.venv` directory.

### PowerShell activation restriction

If PowerShell blocks `Activate.ps1`, a temporary setting for the current terminal is:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Use this only where your organization's device policy permits it.

## 3. Install Python dependencies

With the environment activated:

```powershell
python -m pip install --index-url "https://artifactory.oci.oraclecorp.com/api/pypi/global-release-pypi/simple" -r .\requirements.txt
```

Then check the environment:

```powershell
python -m pip check
```

Expected:

```text
No broken requirements found.
```

Confirm the IAT versions:

```powershell
@'
from importlib.metadata import version

packages = (
    "iat-agent-sdk",
    "iat-rag-ingestion-sdk",
    "iat-rag-retrieval-sdk",
    "iat-service-sdk",
    "iat-common-sdk",
)

for package in packages:
    print(package, version(package))
'@ | python -
```

Expected:

```text
iat-agent-sdk 2.6.3
iat-rag-ingestion-sdk 3.0.6
iat-rag-retrieval-sdk 1.1.22
iat-service-sdk 1.1.26
iat-common-sdk 1.7.3
```

If installation cannot reach the registry, check corporate network/VPN access, registry authorization and the organization's certificate configuration.

The private IAT packages are not bundled with this public repository.

## 4. Set up Ollama and the local models

Install Ollama using the official Windows installer:

- [Ollama Windows download](https://ollama.com/download/windows)
- [Ollama Windows documentation](https://docs.ollama.com/windows)

Start Ollama. On Windows it normally runs in the background and serves its API at `http://localhost:11434`.

Check:

```powershell
ollama --version
ollama list
```

If the models are absent:

```powershell
ollama pull qwen3:4b
ollama pull qwen3-embedding:0.6b
```

Do not re-pull or recreate an already prepared working model merely to restart the application.

If Ollama is not running, start its Windows application. For a standalone CLI installation, run this in a separate terminal:

```powershell
ollama serve
```

Check API availability:

```powershell
Invoke-RestMethod -Uri "http://localhost:11434/v1/models" |
    ConvertTo-Json -Depth 5
```

### Important: working Qwen template

The development setup used a locally adjusted Qwen chat template while keeping the model name `qwen3:4b`.

That adjusted model recipe is not currently included in this repository. A fresh `ollama pull qwen3:4b` downloads the model but does not necessarily reproduce the prepared development template.

For an identical setup on a new device, obtain the tested model recipe from the project maintainer. Successful HTTP connectivity alone does not establish reliable tool calling; run the agent tests later in this guide.

### Model configuration used by IAT

The language model settings are in:

```text
agent_pipeline/agent_config.yaml
```

The current local settings include:

```yaml
llm_type: OPENAI
model_id: qwen3:4b
service_endpoint: http://localhost:11434/v1
api_key: ollama
```

`OPENAI` selects the client protocol. Requests go to local Ollama, not an OpenAI cloud model. The `ollama` API key value is a local compatibility placeholder.

See [Ollama OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility).

Keep the supplied model parameters during initial setup. Changing temperature, generation limits or templates can change tool-calling behavior.

### Verify local embeddings

Run:

```powershell
$body = @{
    model = "qwen3-embedding:0.6b"
    input = @(
        "Connect to a Windows VPN."
        "Recover access to a work account."
    )
    truncate = $false
} | ConvertTo-Json -Depth 5

$embeddingReply = Invoke-RestMethod `
    -Uri "http://localhost:11434/api/embed" `
    -Method Post `
    -ContentType "application/json" `
    -Body $body `
    -TimeoutSec 300

"Vectors: $($embeddingReply.embeddings.Count)"
"Dimensions: $($embeddingReply.embeddings[0].Count)"
```

Expected:

```text
Vectors: 2
Dimensions: 1024
```

The production adapter in `local_embeddings.py` also checks vector dimensions and rejects invalid vectors.

## 5. Start Oracle Database

If a compatible local Oracle instance already provides `FREEPDB1` on port 1521, reuse it and proceed to user creation.

Otherwise, one optional installation route is Oracle Database Free in Docker. Oracle documents this container approach in its [local database setup guide](https://docs.oracle.com/en/database/oracle/agent-memory/26.6/guide/run-locally.html).

The following example creates a separate container and persistent volume. Use it only when port 1521 is available:

```powershell
docker pull container-registry.oracle.com/database/free:latest-lite
docker volume create it-support-oracle-data

$adminSecret = Read-Host "Choose the Oracle administrator password" -AsSecureString
$env:ORACLE_PWD = [System.Net.NetworkCredential]::new("", $adminSecret).Password

docker run -d `
    --name it-support-oracle `
    -p 127.0.0.1:1521:1521 `
    -e ORACLE_PWD `
    -v it-support-oracle-data:/opt/oracle/oradata `
    container-registry.oracle.com/database/free:latest-lite

Remove-Variable adminSecret
Remove-Item Env:ORACLE_PWD
```

Wait for database initialization:

```powershell
docker logs -f it-support-oracle
```

Continue after the log reports that the database is ready. Press Ctrl+C to stop following logs; this leaves the container running.

The `latest-lite` image follows Oracle's current release and is not a pinned copy of the original development database.

To restart this container on a later day:

```powershell
docker start it-support-oracle
```

If using another Oracle installation method, start that instance using its own service/container controls.

## 6. Create the application database user

Connect as an administrator to the **FREEPDB1** service.

Using a local SQL*Plus installation:

```powershell
sqlplus system@//localhost:1521/FREEPDB1
```

For the optional Docker container:

```powershell
docker exec -it it-support-oracle sqlplus system@FREEPDB1
```

Enter the administrator password when prompted.

Confirm the container:

```sql
SELECT SYS_CONTEXT('USERENV', 'CON_NAME') AS CONTAINER_NAME
FROM dual;
```

Expected:

```text
FREEPDB1
```

For a fresh setup, replace the password placeholder and execute:

```sql
SET DEFINE OFF;

CREATE USER IT_SUPPORT_APP
IDENTIFIED BY "REPLACE_WITH_YOUR_APPLICATION_PASSWORD"
DEFAULT TABLESPACE USERS
TEMPORARY TABLESPACE TEMP
QUOTA 100M ON USERS;

GRANT CREATE SESSION, CREATE TABLE, CREATE SEQUENCE
TO IT_SUPPORT_APP;
```

Use a different password from the administrator password.

If `IT_SUPPORT_APP` already exists for this application, reuse it. Do not drop and recreate an existing application schema.

This main application checks for the exact user `IT_SUPPORT_APP` and container `FREEPDB1`. The workshop user `IT_SUPPORT_WORKSHOP` is not the user for this repository.

## 7. Set application environment variables

In the activated VS Code terminal:

```powershell
$env:IAT_IT_USER = "IT_SUPPORT_APP"
$env:IAT_IT_DSN = "localhost:1521/FREEPDB1"
$env:OLLAMA_URL = "http://localhost:11434"

$appSecret = Read-Host "IT_SUPPORT_APP password" -AsSecureString
$env:IAT_IT_PASSWORD = [System.Net.NetworkCredential]::new("", $appSecret).Password
Remove-Variable appSecret
```

These values apply to the current terminal and processes started from it.

| Variable | Purpose |
| --- | --- |
| `IAT_IT_USER` | Oracle application username; must be `IT_SUPPORT_APP` |
| `IAT_IT_PASSWORD` | Application user's Oracle password |
| `IAT_IT_DSN` | Oracle host, listener port and service |
| `OLLAMA_URL` | Embedding adapter's Ollama base URL |

The LLM endpoint is configured separately in `agent_pipeline/agent_config.yaml`. Changing `OLLAMA_URL` does not change that YAML endpoint.

The current application reads process environment variables directly. Creating a `.env` file alone does not load them automatically.

Never commit actual passwords or tokens.

### Verify the database connection

```powershell
@'
import os
import oracledb

with oracledb.connect(
    user=os.environ["IAT_IT_USER"],
    password=os.environ["IAT_IT_PASSWORD"],
    dsn=os.environ["IAT_IT_DSN"],
) as connection:
    print("Oracle version:", connection.version)

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT USER, SYS_CONTEXT('USERENV', 'CON_NAME') FROM dual"
        )
        user, container = cursor.fetchone()
        print("Connected user:", user)
        print("Container:", container)

        cursor.execute(
            "SELECT VECTOR_DIMENSION_COUNT("
            "TO_VECTOR('[1,2,3]', 3, FLOAT32)) FROM dual"
        )
        print("Vector test dimensions:", cursor.fetchone()[0])
'@ | python -
```

Expected:

```text
Connected user: IT_SUPPORT_APP
Container: FREEPDB1
Vector test dimensions: 3
```

The three-dimensional vector is only a database capability test. Application embeddings use 1024 dimensions.

## 8. Create the ingestion table

Run:

```powershell
python .\create_ingestion_table.py
```

For a fresh schema, expect:

```text
Connected user: IT_SUPPORT_APP
Container: FREEPDB1
Created: IT_SUPPORT_EMBEDDINGS
Stored rows: 0
```

If the table already exists, the script leaves it unchanged and displays its row count.

The table contains:

| Column | Purpose |
| --- | --- |
| `ID` | Generated row identifier |
| `TEXT` | Document chunk |
| `PRESERVED_ORIGINAL_TEXT` | Original-text storage supported by the indexing path |
| `EMBEDDING` | `VECTOR(1024, FLOAT32)` |
| `METADATA` | JSON metadata stored in a CLOB |
| `CREATED_AT` | Creation timestamp |

Metadata preserves information such as document identity, original page, source URL and review information.

## 9. Run initial ingestion

The application ingests the four reviewed JSON documents registered in `knowledge-base/sources.json`.

Original PDFs remain available for source-hash checks and reference. Extra PDFs in the knowledge-base folder are not automatically ingested.

Current registered documents:

| Document ID | Topic | Expected chunks |
| --- | --- | ---: |
| `MS_WINDOWS_VPN_001` | Windows built-in VPN | 8 |
| `MS_WINDOWS_INSTALL_001` | Desktop installation/repair | 3 |
| `MS_STORE_APPS_001` | Microsoft Store applications | 2 |
| `MS_WORK_ACCOUNT_001` | Work/school account access | 3 |
| **Total** | | **16** |

Configuration:

- Recursive text chunking.
- Chunk size: 800 characters.
- Chunk overlap: 100 characters.
- Local embedding model: `qwen3-embedding:0.6b`.
- Vector dimensions: 1024.
- Indexing batch size: 8.

Run once against an empty application table:

```powershell
python -m ingestion_pipeline.run_ingestion
```

The runner validates the registered sources, executes ingestion and checks the stored data.

Expected final output includes:

```text
Database verification passed.
MS_WINDOWS_VPN_001: 8 chunks
MS_WINDOWS_INSTALL_001: 3 chunks
MS_STORE_APPS_001: 2 chunks
MS_WORK_ACCOUNT_001: 3 chunks
Total stored chunks: 16
Vector dimensions: 1024
```

### Existing data

This main application's ingestion runner is an initial-load runner. It requires an empty table and refuses to rerun when rows already exist.

Do not rerun ingestion every day, and do not delete stored data just to restart the application.

To verify the existing corpus without inserting documents:

```powershell
python -c "from ingestion_pipeline.helpdesk_pipeline import read_sources; from ingestion_pipeline.run_ingestion import verify_ingestion; verify_ingestion(read_sources())"
```

The main application does not provide the workshop repositories' `--check` or `--verify` ingestion CLI modes.

The supplied hash checks and expected chunk counts are tied to this frozen corpus. Adding documents or changing cleaned text requires a deliberate update to the register, hashes, ingestion expectations and stored index.

## 10. Test retrieval

Run:

```powershell
python -m retrieval_pipeline.test_retrieval "How do I connect to an existing VPN profile using Windows Settings?" --limit 3
```

Expected behavior:

- A local query embedding is generated.
- Its dimension is 1024.
- IAT Retrieval SDK searches Oracle.
- Candidate passages include document IDs, original pages, scores and source URLs.

Additional examples:

```powershell
python -m retrieval_pipeline.test_retrieval "What should I do if self-service password reset is unavailable for my work account?" --limit 3
```

```powershell
python -m retrieval_pipeline.test_retrieval "How do I repair an installed desktop application using Windows Settings?" --limit 3
```

Multiple candidates are retrieved evidence for the agent, not multiple final answers.

Ranking and scores may vary. Similarity scores are not guarantees that a passage answers the question.

## 11. Test the IAT agent from the terminal

Single question:

```powershell
python -m agent_pipeline.run_agent "I use Windows 11 and already have a Windows built-in VPN profile. How do I connect using Windows Settings?"
```

Expected behavior:

1. IAT builds the configured agent.
2. Qwen selects the search tool.
3. The tool retrieves passages through IAT Retrieval SDK.
4. The agent produces an answer with source information.
5. A numbered procedure receives an application-generated step ID.

Start an interactive conversation:

```powershell
python -m agent_pipeline.run_agent
```

Available commands:

| Command | Action |
| --- | --- |
| `/steps` | Display tracked procedures |
| `/outcomes` | Display employee-reported outcomes |
| `/summaries` | Display prepared escalation drafts |
| `/reset` | Clear the current CLI conversation and its records |
| `/exit` | Exit |

One complete numbered procedure is tracked as one step.

The last two exchanges are passed as dialogue history. Session records retain shared guidance, tracked steps, reported outcomes and drafts until reset or exit.

## 12. Start the full application

In the terminal where the environment is active and database variables are set:

```powershell
python -m uvicorn service_pipeline.app:app --host 127.0.0.1 --port 8001 --workers 1
```

Expected:

```text
Uvicorn running on http://127.0.0.1:8001
```

Use one worker because conversations are stored in process memory. The service also serializes local model runs.

Keep this terminal running.

### Check service health

In another PowerShell terminal:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8001/ping"
```

Expected:

```text
api
---
OK
```

`/ping` checks API availability. It does not establish that Oracle, Ollama or agent tool calling is working.

### Open the frontend

Visit:

```text
http://127.0.0.1:8001/ui/
```

API documentation is available at:

```text
http://127.0.0.1:8001/docs
```

Open the frontend through the service URL, not by double-clicking `index.html`.

No Node.js installation, frontend build or separate frontend server is required.

The page sends requests to `/chat` on the same host and port.

If port 8001 is occupied, choose another free port:

```powershell
python -m uvicorn service_pipeline.app:app --host 127.0.0.1 --port 8002 --workers 1
```

Then use `http://127.0.0.1:8002/ui/`.

## 13. Test the complete frontend flow

Keep one conversation for these four turns.

### Turn 1 — Retrieve guidance

Ask:

```text
I use Windows 11 and already have a Windows built-in VPN profile. How do I connect using Windows Settings?
```

Expected:

- `search_support_knowledge` appears in tool activity.
- Guidance describes opening Settings > Network & internet > VPN and selecting Connect.
- The answer references `MS_WINDOWS_VPN_001`, original page 4 and its source URL.
- A step ID is displayed for the procedure.

Save this connection procedure's step ID.

### Turn 2 — Read the complete page

Ask:

```text
Please read the complete reviewed page you cited and tell me how to verify that my VPN is connected.
```

Expected:

- `get_support_document_section` returns FOUND.
- The answer describes the Connected status below the VPN name and the blue shield shown for a recognized VPN connection.
- The answer includes the reviewed page reference.
- If the answer is a numbered procedure, it receives a separate step ID.

### Turn 3 — Record an outcome

Use the actual connection step ID from Turn 1:

```text
<connection-step-id>: SKIPPED
```

Replace the entire placeholder with the displayed ID, for example:

```text
step-abc123: SKIPPED
```

Expected:

- `record_troubleshooting_outcome` returns RECORDED.
- That step changes to SKIPPED.
- The outcome is identified as employee reported.
- Other steps are not marked completed automatically.

SKIPPED does not mean the issue was resolved or the procedure was attempted.

### Turn 4 — Prepare an escalation draft

Ask:

```text
Please prepare an escalation summary for my IT helpdesk. Include my VPN question, the connection procedure I reported as SKIPPED and any guidance with no reported outcome. Do not submit a ticket.
```

Expected:

- `prepare_escalation_summary` returns DRAFT_PREPARED.
- The frontend displays the saved draft.
- The draft includes the reported issue, shared guidance and source references.
- Skipped and unreported procedures remain distinct.
- The root cause is not presented as established.
- No ticket is submitted.

Use **New conversation** before testing an unrelated issue.

Answer wording, IDs, timings and the number of searches may vary. Confirm actual tool activity and stored records rather than relying only on the model saying an action occurred.

## 14. Chat API

### Request

```http
POST /chat
Content-Type: application/json
```

New conversation:

```json
{
  "message": "I need help connecting to a Windows built-in VPN."
}
```

Follow-up:

```json
{
  "conversation_id": "conv-returned-by-the-service",
  "message": "Please read the complete reviewed page you cited."
}
```

Omit `conversation_id` to start a new conversation.

### Response fields

| Field | Meaning |
| --- | --- |
| `status` | COMPLETE or ERROR |
| `conversation_id` | Conversation identifier |
| `request_id` | Identifier for this response |
| `answer` | Completed answer, or null on error |
| `tools` | Completed tool activity reported by the runner |
| `new_step_id` | Newly tracked procedure, if any |
| `steps` | Current tracked step records |
| `recorded_outcomes` | Employee-reported outcomes |
| `escalation_summary` | Latest saved draft, if available |
| `elapsed_seconds` | Agent-turn elapsed time |
| `error` | Error details, if the turn failed |

An agent error can be returned as HTTP 200 with `status: ERROR`. Clients must check the application status and error fields, not just the HTTP status.

Completed tool operations may remain recorded even if a later model call fails.

### PowerShell example

```powershell
$baseUrl = "http://127.0.0.1:8001"

$body = @{
    message = "I use Windows 11 and already have a Windows built-in VPN profile. How do I connect using Windows Settings?"
} | ConvertTo-Json

$reply = Invoke-RestMethod `
    -Uri "$baseUrl/chat" `
    -Method Post `
    -ContentType "application/json" `
    -Body $body `
    -TimeoutSec 600

$reply | ConvertTo-Json -Depth 20

$conversationId = $reply.conversation_id
$stepId = $reply.new_step_id
```

Record an outcome only when a valid step ID was returned:

```powershell
$body = @{
    conversation_id = $conversationId
    message = "${stepId}: SKIPPED"
} | ConvertTo-Json

$reply = Invoke-RestMethod `
    -Uri "$baseUrl/chat" `
    -Method Post `
    -ContentType "application/json" `
    -Body $body `
    -TimeoutSec 600

$reply | ConvertTo-Json -Depth 20
```

The long client timeout accommodates local CPU inference. It does not override the agent runner's own timeout.

## 15. Starting the application on another day

Initial dependency installation, user creation, table creation and ingestion do not need to be repeated.

1. Start the existing Oracle instance.
2. Start Ollama.
3. Open the repository in VS Code.
4. Activate the existing Python environment.
5. Set the database variables in the server terminal.
6. Start Uvicorn.
7. Open `/ui/`.

Example from the repository root:

```powershell
.\.venv\Scripts\Activate.ps1

$env:IAT_IT_USER = "IT_SUPPORT_APP"
$env:IAT_IT_DSN = "localhost:1521/FREEPDB1"
$env:OLLAMA_URL = "http://localhost:11434"

$appSecret = Read-Host "IT_SUPPORT_APP password" -AsSecureString
$env:IAT_IT_PASSWORD = [System.Net.NetworkCredential]::new("", $appSecret).Password
Remove-Variable appSecret

python -m uvicorn service_pipeline.app:app --host 127.0.0.1 --port 8001 --workers 1
```

Then open:

```text
http://127.0.0.1:8001/ui/
```

## How the SDKs are adapted for local execution

| SDK | SDK functionality used | Local application adaptation |
| --- | --- | --- |
| Ingestion | Loading, parsing/chunking processors and Oracle indexing | A reviewed-JSON parser and custom indexer supply local embeddings instead of constructing the default OCI embedding client. |
| Retrieval | `RetrievalQueryConfig`, `IATRAGRetriever`, `SearchResult` | The application generates the query vector locally, provides Oracle SQL and maps returned metadata. |
| Agent | Configuration, role prompt, lambdas/tools, REACT agent, graph and message state | The configured OpenAI-compatible client points to local Ollama; application tools implement helpdesk actions. |
| Service | `IATApp`, `IATRouter`, `IATRequest`, `IATResponse` | The application defines `/chat`, in-memory conversations and the response contract. |

The reviewed-page lookup and session bookkeeping are application code, not built-in SDK methods.

The ingestion adapter uses version-specific SDK internals, including pipeline component attributes. Keep the supplied versions pinned and review that adapter before upgrading.

SDK source files in `site-packages` should remain unchanged.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Missing `IAT_IT_USER` or another environment variable | Set the variables in the terminal that launches the CLI or Uvicorn. |
| Variables were set but the running server still fails | Stop and restart the server from the configured terminal. |
| Wrong database-user error | This repository requires `IT_SUPPORT_APP`, not a workshop user. |
| Oracle connection failure | Confirm Oracle is running, port 1521 is reachable, credentials are correct and the service is FREEPDB1. |
| VECTOR type/function unavailable | Confirm the Oracle installation supports vectors; an older database is insufficient. |
| Ingestion says the table already contains rows | Reuse and verify the existing corpus. This runner requires an empty table for initial ingestion. |
| Source/hash mismatch | Restore the supplied reviewed files or deliberately update and review the corpus; do not bypass the checks. |
| Ollama connection refused | Start Ollama and check `http://localhost:11434/v1/models`. |
| Embedding dimension mismatch | Use `qwen3-embedding:0.6b` with the existing 1024-dimensional schema and index. |
| Model describes a tool call without executing it | Check the actual tool trace, prepared Qwen template and supplied agent configuration. |
| Model reaches the generation limit | Inspect the diagnostic output; a local model still has per-request token and context limits. |
| Requests take a long time | CPU model inference and repeated model/tool turns can take minutes. Check the terminal trace before retrying. |
| `/ui/` returns 404 | Start `service_pipeline.app:app` from this repository and verify the frontend folder exists. |
| Port 8001 is already in use | Stop the relevant server or choose a different port and update the browser/API URL. |
| Unknown conversation ID | Start a new conversation; the previous server may have restarted. |
| Markdown symbols appear in the UI | The supplied frontend displays answer text directly rather than rendering Markdown. |

## Current limitations

- This is a local learning proof of concept, not a production helpdesk platform.
- The supplied knowledge base contains four reviewed documents.
- New documents require review and an intentional ingestion/index update.
- Source metadata records applicability; retrieval similarity alone does not establish applicability.
- The agent is prompted to respect evidence and support restrictions, but generated claims and citations still need review.
- Local model behavior and latency can vary.
- The adjusted development Qwen template is not currently bundled with the repository.
- Conversations, step records, outcomes and drafts are stored in memory only.
- Restarting the service loses conversation records but does not delete the Oracle document index.
- Use one service worker for this implementation.
- The frontend's New conversation button starts a new session on the next request; it does not delete previous server sessions.
- Escalation summaries are drafts for review. No ticket is created or submitted.
- There is no production authentication, durable conversation store or deployment configuration in this repository.

## Credential and source handling

Do not commit:

- Virtual environments.
- Database passwords or access tokens.
- Private keys or database wallets.
- Local environment files containing secrets.
- Logs containing private employee information.

Keep configuration files based on environment-variable references.

Do not enter passwords, verification codes or other authentication secrets into the assistant.

The knowledge-base documents originate from their respective publishers. Source URLs are recorded in `sources.json`. Review applicable redistribution permissions before publishing source PDFs; this repository does not grant rights to third-party content.
