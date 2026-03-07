# SLA Land Query

Interactive Singapore map with AI-powered SLA (Singapore Land Authority) agent for location-based land lot queries, amenity discovery, routing, and property information.

## Features

- **Foundry Agent Chat** – Multi-turn conversational AI via Azure AI Foundry Agent Service
- **Map Visualization** – Agent responses with coordinates are automatically plotted on the map (markers, routes, polygons)
- **SLA Survey Districts** – Toggle GeoJSON overlay of Singapore's Mukim (MK) and Town Subdivision (TS) boundaries
- **District Lookup** – Click anywhere on the map to identify the survey district
- **Interactive Map** – Leaflet.js with OneMap basemap, popups, and layer controls

## Architecture

### Data Flow

```mermaid
sequenceDiagram
    participant User
    participant Browser as Frontend (Leaflet.js)
    participant Flask as Flask Backend
    participant Foundry as Foundry Agent Service
    participant SLA as SLA Agent Tools

    User->>Browser: Types query in chat
    Browser->>Flask: POST /api/foundry-chat {message}
    Flask->>Flask: Build conversation history (session-based)
    Flask->>Foundry: responses.create(input=history, agent_reference)
    Foundry->>SLA: Invokes tools (search, lot info, routes, etc.)
    SLA-->>Foundry: Tool results
    Foundry-->>Flask: response.output_text
    Flask->>Flask: parse_foundry_response() — extract coordinates/JSON
    Flask-->>Browser: {response, action: {markers, routes, polygons}}
    Browser->>Browser: handleFoundryResult() — render on map
    Browser-->>User: Chat bubble + map markers/routes
```

### Component Architecture

```mermaid
graph TB
    subgraph Frontend
        Map[Leaflet Map + OneMap]
        Chat[Chat Assistant UI]
        Layers[Layer Controls]
    end

    subgraph Backend
        App[Flask app.py]
        History[Conversation History]
        Parser[Response Parser]
        SLADistricts[SLA Districts GeoJSON]
    end

    subgraph Azure
        Foundry[Foundry Agent Service]
        Agent[lot-query-agent v6]
        Cred[DefaultAzureCredential]
    end

    subgraph Agent Tools
        Search[search — geocoding]
        Theme[retrieve_theme — amenities]
        Route[route_walk_drive_cycle]
        Lot[retrieve_land_lot]
        MRT[get_nearby_mrt_stations]
        Bus[get_nearby_bus_stops]
        Ownership[retrieve_land_ownership]
    end

    Chat -->|POST /api/foundry-chat| App
    App --> History
    History -->|responses.create with agent_reference| Foundry
    Foundry --> Agent
    Agent --> Search & Theme & Route & Lot & MRT & Bus & Ownership
    App --> Parser
    Parser -->|{markers, routes, polygons}| Chat
    Chat -->|handleFoundryResult| Map
    Layers -->|toggle| Map
    App -->|GET /api/sla-districts| SLADistricts
    SLADistricts -->|GeoJSON overlay| Map
    App --> Cred
    Cred -->|token| Foundry
```

### Authentication Flow

```mermaid
flowchart LR
    A[App Startup] --> B[DefaultAzureCredential]
    B --> C{Environment?}
    C -->|Local Dev| D[az login — Azure CLI]
    C -->|Azure App Service| E[Managed Identity]
    C -->|CI/CD| F[Service Principal env vars]
    D --> G[AIProjectClient]
    E --> G
    F --> G
    G --> H[project_client.get_openai_client]
    H --> I[Ready to chat]
```

### Conversation Lifecycle

```mermaid
stateDiagram-v2
    [*] --> NoHistory: User opens app
    NoHistory --> HistoryCreated: First message sent
    HistoryCreated --> MessageAdded: User sends message
    MessageAdded --> AgentCalled: responses.create(history)
    AgentCalled --> ResponseStored: output_text appended to history
    ResponseStored --> MessageAdded: Follow-up question
    ResponseStored --> [*]: User resets conversation
```

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **Backend** | Flask (Python) |
| **Frontend** | Leaflet.js, Bootstrap 5 |
| **AI Agent** | Azure AI Foundry Agent Service |
| **Auth** | `DefaultAzureCredential` (identity-based, no API keys) |
| **Map Tiles** | OneMap Singapore (Grey basemap) |
| **Boundaries** | SLA Land Survey District GeoJSON |

## Setup

### Prerequisites

- Python 3.10+
- Azure CLI (`az`)
- An Azure AI Foundry project with `lot-query-agent` deployed

### 1. Clone & Create Virtual Environment

```bash
git clone https://github.com/linzele/jtc-building-explorer.git
cd jtc-building-explorer
python -m venv .venv

# macOS/Linux
source .venv/bin/activate

# Windows
.\.venv\Scripts\activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Authenticate with Azure

```bash
# Login to Azure CLI
az login

# Set the correct subscription (if you have multiple)
az account set --subscription "YOUR_SUBSCRIPTION_ID"

# Verify
az account show
```

> **Required RBAC**: Your identity needs `Azure AI Developer` or `Contributor` role on the Foundry project resource.

### 4. Configure Environment

```bash
cp .env.example .env
```

Edit `.env`:

```env
FOUNDRY_AGENT_ENDPOINT=https://your-resource.services.ai.azure.com/api/projects/your-project
FOUNDRY_AGENT_NAME=lot-query-agent
FOUNDRY_AGENT_VERSION=6
FLASK_SECRET_KEY=your-random-secret-key-here
```

### 5. Run Locally

```bash
python app.py
```

Open http://127.0.0.1:5000 in your browser.

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Main map interface |
| `/api/welcome` | GET | Welcome message |
| `/api/foundry-chat` | POST | Send message to Foundry Agent (multi-turn) |
| `/api/foundry-chat/reset` | POST | Reset conversation thread |
| `/api/sla-districts` | GET | SLA survey district boundaries (GeoJSON) |
| `/api/sla-districts/summary` | GET | Summary list of all districts |
| `/api/sla-districts/lookup` | GET | Find district for a coordinate (`?lon=&lat=`) |

## Usage Examples

**Ask what the agent can do:**
> "Tell me what you can help with"

**Find nearby amenities:**
> "What amenities are near postal code 528872?"

**Look up land lot information:**
> "Find lot information for Tampines"

**Get route information:**
> "Walking route from Tampines MRT to postal code 528872"

**Check land ownership:**
> "Who owns lot MK31-00123A?"

## Map Controls

| Control | Description |
|---------|-------------|
| **Show Survey Districts** | Toggle SLA district boundaries overlay |
| **Show Agent Results** | Toggle visibility of Foundry Agent map results |
| **Reset button** (↻) | Clear conversation and map results |
| **Click on map** | Look up survey district (when districts layer is on) |

## Project Structure

```
├── app.py                          # Flask backend + Foundry Agent integration
├── templates/
│   └── index.html                  # Map UI + chat + Foundry result rendering
├── static/
│   └── css/
│       └── theme.css               # Styling
├── SLALandSurveyDistrict.geojson   # SLA survey district boundaries
├── requirements.txt                # Python dependencies
├── .env.example                    # Environment variable template
├── Procfile                        # Gunicorn config for deployment
├── architecture.md                 # Architecture documentation
└── brainstorming.md                # Design notes & agent reference
```

## Deployment

### Azure App Service

1. Enable System Assigned Managed Identity on the App Service
2. Grant `Azure AI Developer` role on the Foundry project to the managed identity
3. Set environment variables in App Service Configuration:
   - `FOUNDRY_AGENT_ENDPOINT`
   - `FOUNDRY_AGENT_NAME`
   - `FOUNDRY_AGENT_VERSION`
   - `FLASK_SECRET_KEY`
4. Ensure `Procfile` is present for gunicorn
5. Push to GitHub and configure deployment

## Troubleshooting

| Error | Cause | Fix |
|-------|-------|-----|
| `DefaultAzureCredential failed` | Not logged in | Run `az login` |
| `403 Forbidden` | Missing RBAC role | Add `Azure AI Developer` role on Foundry project |
| `Resource not found` | Wrong endpoint or agent name | Verify `FOUNDRY_AGENT_ENDPOINT` and `FOUNDRY_AGENT_NAME` |
| `Agent run failed` | Agent issue | Check agent deployment in Foundry portal |

### Procfile

```
web: gunicorn app:app
```

## Data Sources

- **JTC Buildings**: [Data.gov.sg - JTC Building GeoJSON](https://data.gov.sg/datasets/d_db12567505086c5319ba8b95ff195ba2/view)
- **SLA Survey Districts**: Local GeoJSON file (`SLALandSurveyDistrict.geojson`)
- **Basemap**: OneMap Grey Tiles

## Architecture

For detailed documentation on map layers, data flow, Leaflet.js interactions, and the rendering pipeline, see [architecture.md](architecture.md).

## License

MIT
