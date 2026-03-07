### sample agent code that is deployed in azure 
# Before running the sample:
#    pip install --pre azure-ai-projects>=2.0.0b1
#    pip install azure-identity



This is the code snippet from AI foundry for the Foundry Agent service that i used.


```
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient

myEndpoint = "https://***********************-resource.services.ai.azure.com/api/projects/****"

project_client = AIProjectClient(
    endpoint=myEndpoint,
    credential=DefaultAzureCredential(),
)

myAgent = "lot-query-agent"
myVersion = "6"

openai_client = project_client.get_openai_client()

# Reference the agent to get a response
response = openai_client.responses.create(
    input=[{"role": "user", "content": "Tell me what you can help with."}],
    extra_body={"agent": {"name": myAgent, "version": myVersion, "type": "agent_reference"}},
)

print(f"Response output: {response.output_text}")




```
Decription of agent this is a **Singapore Land Autority Agent** that helps users with location-based queries about amenities, accessibility, and land lot information.

## What This Agent Does

The agent answers questions about:
1. **Amenities** - Finding nearby facilities (money changers, hospitals, schools, etc.)
2. **Accessibility** - Routing and barrier-free access information
3. **Location Services** - Converting addresses to postal codes and coordinates
4. **Land Lot Information** - Property lot details, ownership, and land registry data

It follows a structured workflow: clarify the request → resolve locations → gather relevant data → provide reasoning → give recommendations.

## Tools & Their Outputs

### Location & Search Tools

**`search`**
- Gets postal code and coordinates from a location name/address
- Output: Postal code, latitude/longitude (WGS84), full address

### Amenity Tools

**`get_all_themes_info`**
- Lists all available amenity categories/themes
- Output: List of theme names (e.g., "health", "education", "financial services")

**`retrieve_theme`**
- Finds amenities of a specific type near coordinates
- Output: List of amenities with names, addresses, distances from query point

### Transport & Accessibility Tools

**`route_walk_drive_cycle`**
- Calculates walking/driving/cycling routes between points
- Output: Distance (meters), travel time (minutes), route geometry, barrier-free status

**`route_public_transport`**
- Finds public transport routes between locations
- Output: Transit options, transfer points, total travel time, walking segments

**`get_nearby_mrt_stations`**
- Finds closest MRT stations to coordinates
- Output: Station names, distances, travel times

**`get_nearby_bus_stops`**
- Finds closest bus stops to coordinates
- Output: Bus stop codes, names, distances, available bus services

### Land Lot Tools

**`retrieve_lot_info_with_attributes`**
- Gets land lot details from postal code + house/block number
- Output: Lot number, mukim code, land area (sqm), land use type, tenure

**`retrieve_land_lot`**
- Gets land lot at specific coordinates (lat/long)
- Output: Lot number, mukim code, boundaries, area, land use classification

**`retrieve_lot_info_by_lot_key`**
- Looks up lot by its unique key (e.g., "TS23U000324L")
- Output: Full lot details, mukim, area, attributes

**`search_land_lots`**
- Searches lots by keyword or mukim code prefix (e.g., "MK26")
- Output: List of matching lot numbers with summary details

**`retrieve_land_ownership`**
- Gets ownership information for a lot number (e.g., "MK26-08092A")
- Output: Owner name/entity, tenure details (freehold/leasehold), lease expiry if applicable

The agent chains these tools together (e.g., address → postal code → coordinates → land lot → ownership) and always provides step-by-step reasoning before giving final answers in JSON format.