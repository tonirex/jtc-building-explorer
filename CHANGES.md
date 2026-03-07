# Changes & Design Objectives

This document tracks the changes made to the JTC Building Explorer application, formatted in a Behaviour Driven Design (BDD) style. Each feature section describes the goal, the context, and the expected behaviour.

---

## Design Objectives

| # | Objective | Status |
|---|-----------|--------|
| 1 | Replace Azure OpenAI + Azure AI Search (RAG) with an Azure AI Foundry Agent | ✅ Done |
| 2 | Replace the JTC Buildings data layer with SLA Survey Districts | ✅ Done |
| 3 | Replace the demo land parcels chat-driven layer with dynamic Foundry Agent result markers | ✅ Done |
| 4 | Support multi-turn conversations using persistent Foundry Agent threads | ✅ Done |
| 5 | Extract geographic coordinates from agent responses and display them on the map | ✅ Done |
| 6 | Simplify authentication to use `DefaultAzureCredential` (no API keys required) | ✅ Done |

---

## Feature: Foundry Agent Integration

**As a** developer,  
**I want to** replace the existing Azure OpenAI + Azure AI Search (RAG) chat backend  
**So that** the application uses an Azure AI Foundry Agent for answering land-related queries.

### Background

The original implementation used:
- `azure-openai` SDK with a direct API key to call GPT-4o
- Azure AI Search to implement Retrieval-Augmented Generation (RAG)
- Hardcoded system prompts and tool-calling logic in `app.py`

The new implementation uses:
- `azure-ai-projects` SDK to connect to an Azure AI Foundry project
- A pre-deployed agent (`lot-query-agent`) managed within AI Foundry
- `DefaultAzureCredential` for keyless, identity-based authentication

### Scenario: Initialise the Foundry Agent client on startup

```
Given the environment variable FOUNDRY_AGENT_ENDPOINT is set
When the Flask application starts
Then an AIProjectClient is created pointing to the Foundry project endpoint
And agents_client is set to project_client.agents
And a success message is printed confirming the endpoint and agent name
```

### Scenario: Handle missing Foundry configuration gracefully

```
Given the environment variable FOUNDRY_AGENT_ENDPOINT is NOT set
When the Flask application starts
Then agents_client remains None
And the /api/foundry-chat endpoint returns HTTP 503 when called
With the message "Foundry Agent not configured. Check FOUNDRY_AGENT_ENDPOINT."
```

### Components Removed

| Component | Reason |
|-----------|--------|
| `AZURE_OPENAI_ENDPOINT` / `AZURE_OPENAI_KEY` env vars | Replaced by `FOUNDRY_AGENT_ENDPOINT` + `DefaultAzureCredential` |
| `AZURE_SEARCH_ENDPOINT` / `AZURE_SEARCH_KEY` / `AZURE_SEARCH_INDEX` env vars | RAG functionality now handled inside the Foundry Agent |
| `AZURE_OPENAI_DEPLOYMENT` env var | Agent name is configured in Foundry, not here |
| `openai` Python package | Replaced by `azure-ai-projects` |
| `/api/chat-with-tools` route | Replaced by `/api/foundry-chat` |
| `/api/generate-agreement` route | Document generation removed from this use case |
| Hardcoded system prompt and tool definitions | Managed inside the deployed Foundry Agent |

### Components Added

| Component | Purpose |
|-----------|---------|
| `azure-ai-projects` Python package | SDK for Azure AI Foundry Agent Service |
| `azure-identity` Python package | `DefaultAzureCredential` for managed identity / CLI auth |
| `AIProjectClient` initialisation in `app.py` | Creates the connection to the Foundry project |
| `get_or_create_thread()` function | Creates a persistent thread per browser session |
| `send_message_to_agent()` function | Sends user messages and retrieves agent responses |
| `parse_foundry_response()` function | Extracts geographic coordinates from agent text responses |
| `/api/foundry-chat` POST route | Main chat endpoint for the new use case |
| `/api/foundry-chat/reset` POST route | Clears the conversation thread for a session |

---

## Feature: SLA Survey Districts Map Layer

**As a** user,  
**I want to** see Singapore Land Authority (SLA) survey district boundaries on the map  
**So that** I can understand which survey district a location belongs to.

### Background

The original map layers were:
- JTC Buildings (polygon GeoJSON from Data.gov.sg)
- Demo Land Parcels (point markers, hardcoded in Python)

The new map layer is:
- SLA Survey Districts (polygon GeoJSON from the local `SLALandSurveyDistrict.geojson` file)

### Scenario: Toggle the Survey Districts layer on

```
Given the user is viewing the SLA Land Query map
When the user enables the "Show Survey Districts" toggle
Then the SLA district polygon boundaries are loaded from /api/sla-districts
And each district is rendered as a dashed purple polygon on the map
And each district polygon has a popup showing the district code, type, and update date
```

### Scenario: Hover over a district polygon

```
Given the Survey Districts layer is visible
When the user hovers over a district polygon
Then the polygon border weight increases from 2 to 3
And the fill opacity increases from 0.1 to 0.25
When the user moves the cursor away
Then the polygon styling returns to its default state
```

### Scenario: Click on the map to look up a district

```
Given the Survey Districts layer toggle is enabled
When the user clicks anywhere on the map
Then the frontend calls /api/sla-districts/lookup?lon=<lng>&lat=<lat>
And the backend runs a ray-casting point-in-polygon algorithm
And a popup appears showing the district code, type (Mukim or Town Subdivision), and coordinates
```

### Scenario: Filter districts by code via the API

```
Given the /api/sla-districts endpoint
When the request includes a ?districts=MK26,TS01 query parameter
Then only features whose SURVEY_DISTRICT property matches one of those codes are returned
And the response includes a count and filtered_by array
```

### District Types

| Prefix | Type | Description |
|--------|------|-------------|
| MK | Mukim | Rural and suburban survey districts |
| TS | Town Subdivision | Urban and central area districts |

### Components Removed

| Component | Reason |
|-----------|--------|
| `JTC Buildings` layer (`/api/jtc-buildings`) | Not relevant to the SLA land query use case |
| `LAND_PARCELS` in-memory Python list | Replaced by dynamic Foundry Agent result markers |
| `/api/demo-land-parcels` route | Replaced by `/api/foundry-chat` results |
| Building type colour mapping and filter dropdown | Not applicable to the new use case |
| `jtcBuildingsLayer` and `demoParcelsLayer` Leaflet layer groups | Replaced by `foundryResultsLayer` |

### Components Added

| Component | Purpose |
|-----------|---------|
| `SLALandSurveyDistrict.geojson` (existing file, now primary data) | GeoJSON source for survey district boundaries |
| `load_sla_districts()` function | Loads and caches district GeoJSON from disk |
| `parse_district_info()` function | Parses HTML descriptions in GeoJSON to extract district codes |
| `point_in_polygon()` function | Ray-casting algorithm for coordinate-to-district lookup |
| `find_district_for_point()` function | Locates which district a coordinate falls inside |
| `/api/sla-districts` GET route | Returns district GeoJSON with optional code filtering |
| `/api/sla-districts/summary` GET route | Returns a flat list of all district codes with centroids |
| `/api/sla-districts/lookup` GET route | Returns the district for a given `lon`/`lat` query |

---

## Feature: Foundry Agent Chat UI

**As a** user,  
**I want to** type natural-language questions about Singapore land, amenities, and transport  
**So that** I can get answers from the Foundry Agent alongside visual map results.

### Scenario: Send a message to the agent

```
Given the chat panel is open
When the user types a question and presses Enter or clicks Send
Then the user message is displayed in the chat as a right-aligned bubble
And a "Thinking…" indicator appears
And a POST request is sent to /api/foundry-chat with the message
When the agent responds
Then the response text is displayed as a left-aligned assistant bubble
And any geographic coordinates in the response are plotted as markers on the map
```

### Scenario: View extracted location markers on the map

```
Given the agent returns a response containing latitude and longitude data
When parse_foundry_response() processes the response
Then marker objects are created for each coordinate pair
And the frontend renders a red circle marker at each location
And the map auto-fits to the bounds of all plotted markers
And the result count badge in the header updates accordingly
```

### Scenario: Reset the conversation

```
Given the user has an ongoing conversation
When the user clicks the reset button (↺) in the chat header
Then a POST request is sent to /api/foundry-chat/reset
And the server deletes the current conversation thread
And the chat messages panel is cleared
And the agent result markers are removed from the map
And a fresh greeting message appears in the chat
```

### Scenario: Toggle agent results layer visibility

```
Given the map shows agent result markers
When the user unchecks "Show Agent Results" in the layer control panel
Then the foundryResultsLayer is hidden from the map
When the user re-enables it
Then the markers are shown again
```

---

## Feature: Multi-Turn Conversation Management

**As a** user,  
**I want to** have a continuous conversation with the agent  
**So that** follow-up questions are answered in the context of earlier messages.

### Scenario: Thread creation on first message

```
Given a new browser session
When the user sends their first message
Then the backend generates a unique session_id and stores it in the Flask session cookie
And a new Foundry Agent thread is created via agents_client.threads.create()
And the thread ID is stored in the conversation_threads dictionary keyed by session_id
```

### Scenario: Reuse thread on subsequent messages

```
Given the user has already sent at least one message in the session
When the user sends a follow-up question
Then the backend looks up the existing thread ID from conversation_threads
And the follow-up message is added to the same thread
So the agent can reference previous messages when formulating its response
```

### Scenario: Thread is deleted on reset

```
Given an active conversation thread exists for the session
When the user triggers a conversation reset
Then the thread ID is removed from conversation_threads
And the next message from that session will create a brand-new thread
```

---

## Feature: Geographic Data Extraction & Map Visualisation

**As a** developer,  
**I want the** backend to automatically parse geographic coordinates from agent responses  
**So that** the frontend can render results on the map without additional API calls.

### Scenario: Extract coordinates from JSON blocks in the response

```
Given the agent returns text containing an embedded JSON object
When the JSON object contains "latitude" and "longitude" (or "lat"/"lng") keys
Then parse_foundry_response() extracts those coordinates
And creates a marker entry with label, type, and full details fields
And returns the markers list inside the "action" payload
```

### Scenario: Extract coordinates from plain-text patterns

```
Given the agent returns text with coordinate patterns like "latitude: 1.3521, longitude: 103.8198"
When parse_foundry_response() processes the text
Then the regex pattern matches and parses the coordinate values
And validates that the coordinates are within Singapore bounds (1.1–1.5 N, 103.5–104.1 E)
And adds a marker entry if no duplicate coordinate already exists
```

### Scenario: No geographic data in response

```
Given the agent returns a text-only response with no coordinate data
When parse_foundry_response() processes the text
Then the "action" field in the result is None
And the frontend displays only the text response without any map updates
```

---

## Authentication Changes

### Before (Azure OpenAI + AI Search)

```
Environment variables required:
  AZURE_OPENAI_ENDPOINT      → OpenAI resource URL
  AZURE_OPENAI_KEY           → API key (secret)
  AZURE_OPENAI_DEPLOYMENT    → Model deployment name
  AZURE_SEARCH_ENDPOINT      → AI Search resource URL
  AZURE_SEARCH_KEY           → Admin/query key (secret)
  AZURE_SEARCH_INDEX         → Index name
```

Authentication used: **API Key** (long-lived secrets stored in environment variables).

### After (Foundry Agent)

```
Environment variables required:
  FOUNDRY_AGENT_ENDPOINT     → AI Foundry project endpoint URL
  FOUNDRY_AGENT_NAME         → Deployed agent name (default: lot-query-agent)
  FLASK_SECRET_KEY           → Flask session signing key
```

Authentication used: **`DefaultAzureCredential`** — automatically resolves credentials in this order:
1. Environment variables (`AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`, `AZURE_TENANT_ID`)
2. Workload Identity (AKS)
3. Managed Identity (Azure App Service, VM, etc.)
4. Azure CLI (`az login`) — used for local development
5. Azure PowerShell / Developer CLI

No API keys need to be stored for the Foundry Agent connection. The only secret required is `FLASK_SECRET_KEY` for signing browser session cookies.

---

## Local Run Instructions

### Prerequisites

- Python 3.10 or higher
- Azure CLI installed and logged in (`az login`)
- An Azure AI Foundry project with the `lot-query-agent` deployed
- The `FOUNDRY_AGENT_ENDPOINT` for your project

### 1. Clone the Repository

```bash
git clone https://github.com/tonirex/jtc-building-explorer.git
cd jtc-building-explorer
```

### 2. Create a Virtual Environment

```bash
python -m venv .venv

# Windows
.\.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

Key packages installed:
- `flask` — web framework
- `azure-ai-projects` — Foundry Agent SDK
- `azure-identity` — `DefaultAzureCredential`
- `python-dotenv` — loads `.env` file

### 4. Configure Environment Variables

```bash
cp .env.example .env
```

Edit `.env` and set:

```env
FOUNDRY_AGENT_ENDPOINT=https://<your-resource>.services.ai.azure.com/api/projects/<your-project>
FOUNDRY_AGENT_NAME=lot-query-agent
FLASK_SECRET_KEY=<any-random-string>
```

### 5. Authenticate with Azure CLI (local development)

```bash
az login
```

`DefaultAzureCredential` will pick up your CLI credentials automatically. Ensure the logged-in account has the **Azure AI Developer** role on the AI Foundry project.

### 6. Run the Application

```bash
python app.py
```

Open **http://127.0.0.1:5000** in your browser.

### 7. Example Queries

| Query | Expected Behaviour |
|-------|--------------------|
| "What amenities are near Tampines MRT?" | Agent lists nearby amenities; coordinates plotted on map |
| "Find the land lot at 1.3521, 103.8198" | Agent returns lot details; location marked on map |
| "How do I walk from Raffles Place to Marina Bay Sands?" | Agent returns walking route details |
| "What is the land ownership of MK26-08092A?" | Agent returns ownership and tenure information |

---

## API Endpoint Summary

### Current Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Main map interface |
| `/api/welcome` | GET | Welcome message for the chat panel |
| `/api/sla-districts` | GET | SLA survey district GeoJSON (with optional `?district=` or `?districts=` filter) |
| `/api/sla-districts/summary` | GET | Flat list of all district codes with centroids |
| `/api/sla-districts/lookup` | GET | District lookup by `?lon=<lng>&lat=<lat>` coordinates |
| `/api/foundry-chat` | POST | Send a message to the Foundry Agent |
| `/api/foundry-chat/reset` | POST | Reset the current conversation thread |

### Removed Endpoints

| Endpoint | Reason Removed |
|----------|---------------|
| `GET /api/jtc-building-types` | JTC buildings layer removed from this use case |
| `GET /api/demo-land-parcels` | Demo parcels replaced by dynamic Foundry Agent results |
| `POST /api/chat-with-tools` | Replaced by `/api/foundry-chat` |
| `POST /api/generate-agreement` | Document generation not part of this use case |

---

## Task Tracking

| Task | Description | Status |
|------|-------------|--------|
| T-01 | Remove Azure OpenAI and AI Search dependencies from `app.py` | ✅ Done |
| T-02 | Add `azure-ai-projects` and `azure-identity` to `requirements.txt` | ✅ Done |
| T-03 | Implement `AIProjectClient` initialisation with `DefaultAzureCredential` | ✅ Done |
| T-04 | Implement `get_or_create_thread()` for session-based multi-turn conversations | ✅ Done |
| T-05 | Implement `send_message_to_agent()` to send messages and retrieve responses | ✅ Done |
| T-06 | Implement `parse_foundry_response()` to extract geographic data from agent text | ✅ Done |
| T-07 | Add `/api/foundry-chat` and `/api/foundry-chat/reset` routes | ✅ Done |
| T-08 | Remove JTC Buildings and demo land parcel routes | ✅ Done |
| T-09 | Update `.env.example` to reflect new environment variables only | ✅ Done |
| T-10 | Update `templates/index.html` to replace JTC layers with Foundry result markers | ✅ Done |
| T-11 | Update `templates/index.html` chat panel to call `/api/foundry-chat` | ✅ Done |
| T-12 | Update `README.md` to reflect the new use case and setup instructions | ⬜ Pending |
| T-13 | Write this BDD change documentation (`CHANGES.md`) | ✅ Done |
