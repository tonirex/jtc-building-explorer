# Architecture Documentation

This document explains how map layers are rendered and the data flow between frontend and backend in the JTC Building Explorer application.

## Frameworks & Libraries

| Layer | Technology | Purpose |
|-------|------------|---------|
| **Frontend** | [Leaflet.js](https://leafletjs.com/) v1.9.4 | Interactive map rendering |
| **UI** | Bootstrap 5.3 | Responsive layout and controls |
| **Backend** | Flask (Python) | REST API and data processing |
| **Basemap** | OneMap Singapore | Grey-styled tile layer |
| **AI** | Azure OpenAI + Azure AI Search | RAG-powered chat assistant |

---

## Map Layer Groups

The application manages three distinct layer groups:

```
┌──────────────────────────────────────────────────────────┐
│                     Leaflet Map                          │
├──────────────────────────────────────────────────────────┤
│  Layer Groups:                                           │
│  ├─ jtcBuildingsLayer   → Polygon features (buildings)   │
│  ├─ slaDistrictsLayer   → Polygon features (districts)   │
│  └─ demoParcelsLayer    → Point markers (land parcels)   │
└──────────────────────────────────────────────────────────┘
```

---

## Leaflet Interaction Flow

### 1. Map Initialization

```javascript
const map = L.map('map', { zoomControl: false }).setView([1.3521, 103.8198], 12);
```
- Creates a Leaflet map instance attached to the `#map` div
- Centers on Singapore coordinates with zoom level 12
- Adds OneMap grey tiles as the basemap

### 2. Layer Groups as Data Containers

```javascript
const jtcBuildingsLayer = L.layerGroup().addTo(map);
const slaDistrictsLayer = L.layerGroup().addTo(map);
const demoParcelsLayer = L.layerGroup().addTo(map);
```
Layer groups act as containers that can be cleared and repopulated without affecting other layers.

### 3. GeoJSON Rendering Pipeline

When data is fetched from Flask APIs, Leaflet's `L.geoJSON()` processes it:

```
┌──────────────────────────────────────────────────────────────────────────┐
│  fetch('/api/jtc-buildings')                                             │
│         │                                                                │
│         ▼                                                                │
│  L.geoJSON(data, {                                                       │
│      style: function(feature) { ... }     ← Dynamic polygon styling     │
│      onEachFeature: function(feature, layer) {                          │
│          layer.bindPopup(...)             ← Attach popup content        │
│          layer.on('mouseover', ...)       ← Bind hover events           │
│          layer.on('mouseout', ...)                                      │
│      }                                                                   │
│  }).addTo(jtcBuildingsLayer)              ← Add to layer group          │
└──────────────────────────────────────────────────────────────────────────┘
```

### 4. Style Function (Dynamic Coloring)

Leaflet calls the `style` function for each GeoJSON feature:

```javascript
style: function(feature) {
    const desc = feature.properties.Description || '';
    return {
        color: getBuildingColor(desc),  // Parses HTML to determine type
        weight: 2,
        fillOpacity: 0.5
    };
}
```

The `getBuildingColor()` function extracts building type from the embedded HTML description and returns the appropriate color.

### 5. onEachFeature (Popups & Events)

For each feature, Leaflet binds:

```javascript
onEachFeature: (feature, layer) => {
    // Parse HTML description to extract structured data
    const info = {
        type: desc.match(/JTC_BUILDING_TYPE<\/th>\s*<td>([^<]+)/)?.[1],
        postal: desc.match(/POSTAL_CODE<\/th>\s*<td>([^<]+)/)?.[1],
        ...
    };
    
    // Create popup HTML
    layer.bindPopup(`<div class="building-popup">...</div>`);
    
    // Hover effects
    layer.on('mouseover', function() { 
        this.setStyle({ weight: 4, fillOpacity: 0.7 }); 
    });
}
```

### 6. Map Click → District Lookup

```
┌─────────────┐   click event   ┌─────────────┐   GET /api/sla-   ┌─────────────┐
│  Leaflet    │ ───────────────→│  JavaScript │   districts/      │   Flask     │
│   Map       │                 │  Handler    │   lookup?lon&lat  │   API       │
│             │←── L.popup() ───│             │←── JSON ──────────│             │
└─────────────┘                 └─────────────┘                   └─────────────┘
```

The backend uses a **ray-casting algorithm** (`point_in_polygon()`) to determine which district polygon contains the clicked coordinates.

### 7. Custom Markers (Demo Parcels)

For point data, Leaflet creates custom div icons with CSS animations:

```javascript
const icon = L.divIcon({
    className: 'custom-marker',
    html: `<div style="animation: pulse 1s infinite; ..."></div>`,
    iconSize: [22, 22]
});
const marker = L.marker([lat, lon], { icon });
marker.bindPopup(popupContent);
marker.addTo(demoParcelsLayer);
```

### 8. Chat → Map Action Bridge

The frontend `handleChatAction()` receives action commands and calls Leaflet methods:

| Action | Leaflet Method Called |
|--------|----------------------|
| `show_buildings` | `loadJtcBuildings()` → `L.geoJSON().addTo()` |
| `highlight_districts` | `highlightDistricts()` → `L.geoJSON()` with red styling |
| `clear_map` | `layer.clearLayers()` on all layer groups |
| `highlight_postal_codes` | `loadDemoParcels()` → `L.marker().addTo()` |

---

## Layer 1: JTC Buildings

**Data Source:** Data.gov.sg API (real-time)  
**Geometry Type:** Polygon (GeoJSON)  
**Toggle:** "Show JTC Buildings" checkbox

### Data Flow

```
┌─────────────┐    HTTP GET     ┌─────────────────┐    HTTP GET    ┌─────────────────┐
│   Browser   │ ───────────────→│   Flask API     │ ──────────────→│  Data.gov.sg    │
│  (Leaflet)  │                 │ /api/jtc-       │                │  (JTC Dataset)  │
│             │←─ GeoJSON ──────│  buildings      │←── GeoJSON ────│                 │
└─────────────┘                 └─────────────────┘                └─────────────────┘
```

1. **Frontend Request:** `loadJtcBuildings()` calls `/api/jtc-buildings`
2. **Backend Processing:**
   - Fetches from Data.gov.sg API with 1-hour cache
   - Optionally filters by `building_type` query parameter
   - Returns GeoJSON FeatureCollection
3. **Frontend Rendering:**
   - `L.geoJSON()` renders polygons with dynamic styling
   - Color determined by `getBuildingColor(description)` based on building type
   - Popups display: Block No, Building Type, Status, Postal Code

### Building Type Colors

| Type | Color |
|------|-------|
| Factory Land Standard | Green (`#28a745`) |
| Terrace Factory | Orange (`#fd7e14`) |
| Flatted Factory | Purple (`#6f42c1`) |
| Stack-up Factory | Teal (`#20c997`) |
| Business Park | Blue (`#0d6efd`) |

---

## Layer 2: SLA Survey Districts

**Data Source:** Local GeoJSON file (`SLALandSurveyDistrict.geojson`)  
**Geometry Type:** Polygon/MultiPolygon  
**Toggle:** "Show Survey Districts" checkbox

### Data Flow

```
┌─────────────┐    HTTP GET     ┌─────────────────┐    File Read   ┌─────────────────┐
│   Browser   │ ───────────────→│   Flask API     │ ──────────────→│ SLALandSurvey   │
│  (Leaflet)  │                 │ /api/sla-       │                │ District.geojson│
│             │←─ GeoJSON ──────│  districts      │←── GeoJSON ────│                 │
└─────────────┘                 └─────────────────┘                └─────────────────┘
```

1. **Frontend Request:** `loadSlaDistricts()` calls `/api/sla-districts`
2. **Backend Processing:**
   - Loads GeoJSON from disk (cached in memory)
   - Parses HTML descriptions to extract district codes (MK/TS format)
   - Optionally filters by `district` or `districts` query parameters
3. **Frontend Rendering:**
   - Renders as dashed purple polygons (`dashArray: '5, 5'`)
   - Popups display: District Code, Type (Mukim/Town Subdivision), Update Date

### District Types

| Prefix | Type | Description |
|--------|------|-------------|
| MK | Mukim | Rural/suburban survey districts |
| TS | Town Subdivision | Urban/central area districts |

---

## Layer 3: Demo Land Parcels

**Data Source:** In-memory Python list (`LAND_PARCELS`)  
**Geometry Type:** Point (marker)  
**Visibility:** Shown only when triggered by chat queries

### Data Flow

```
┌─────────────┐    HTTP GET     ┌─────────────────┐
│   Browser   │ ───────────────→│   Flask API     │
│  (Leaflet)  │                 │ /api/demo-      │
│             │←─ GeoJSON ──────│  land-parcels   │
└─────────────┘                 └─────────────────┘
                                        │
                                        ▼
                               ┌─────────────────┐
                               │ Point-in-polygon│
                               │ lookup for SLA  │
                               │ district info   │
                               └─────────────────┘
```

1. **Trigger:** Chat queries containing keywords like "chemical processing", "single use factory"
2. **Frontend Request:** `loadDemoParcels(postalCodesToHighlight)` with postal code filter
3. **Backend Processing:**
   - Filters `LAND_PARCELS` by postal codes
   - Performs point-in-polygon lookup to determine survey district
   - Returns GeoJSON with enriched properties
4. **Frontend Rendering:**
   - Creates custom `L.divIcon` markers with pulsing animation
   - Red circles with yellow border indicate highlighted parcels
   - Map auto-fits to marker bounds

---

## Chat-Driven Map Actions

The AI chat assistant can trigger map layer updates via action commands:

```
┌─────────────┐   POST /api/    ┌─────────────────┐   Azure OpenAI  ┌─────────────────┐
│   Browser   │   chat-with-   │   Flask API     │   + AI Search   │  Azure OpenAI   │
│  (Chat UI)  │───tools ──────→│                 │────────────────→│    (RAG)        │
│             │                 │                 │←─ response ─────│                 │
│             │←─ JSON ─────────│                 │   + ACTION:CMD  │                 │
└─────────────┘                 └─────────────────┘                └─────────────────┘
       │
       ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│  handleChatAction(action)                                                        │
│  ├─ show_buildings      → Enable JTC layer, apply filter                        │
│  ├─ highlight_postal_codes → Show demo parcels at specific locations            │
│  ├─ highlight_districts → Highlight survey districts with red styling           │
│  ├─ document_generated  → Show download notification + highlight parcel         │
│  ├─ show_districts      → Enable SLA districts layer                            │
│  └─ clear_map           → Clear all layers and reset                            │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### Action Commands (embedded in AI response)

| Command | Example | Effect |
|---------|---------|--------|
| `ACTION:SHOW_ALL` | - | Display all JTC buildings |
| `ACTION:FILTER:<type>` | `ACTION:FILTER:flatted factory` | Filter to specific building type |
| `ACTION:POSTAL:<codes>` | `ACTION:POSTAL:528872,738339` | Highlight land parcels |
| `ACTION:DISTRICT:<codes>` | `ACTION:DISTRICT:MK31,TS01` | Highlight survey districts |
| `ACTION:CLEAR` | - | Clear all map layers |

---

## Rendering Pipeline Summary

```
┌────────────────────────────────────────────────────────────────────────────────┐
│                            DATA SOURCES                                        │
├────────────────────────────────────────────────────────────────────────────────┤
│  Data.gov.sg API    │    Local GeoJSON     │    Python Dict    │  Azure AI     │
│  (JTC Buildings)    │    (SLA Districts)   │    (Land Parcels) │  (RAG Chat)   │
└─────────┬───────────┴──────────┬───────────┴─────────┬─────────┴───────┬───────┘
          │                      │                     │                 │
          ▼                      ▼                     ▼                 ▼
┌────────────────────────────────────────────────────────────────────────────────┐
│                            FLASK BACKEND                                       │
│  Routes: /api/jtc-buildings, /api/sla-districts, /api/demo-land-parcels       │
│  Processing: Caching, Filtering, Point-in-Polygon, HTML Description Parsing   │
└────────────────────────────────────────────────────────────────────────────────┘
          │
          │  GeoJSON FeatureCollections
          ▼
┌────────────────────────────────────────────────────────────────────────────────┐
│                            LEAFLET.JS FRONTEND                                 │
│  L.geoJSON() → Style functions → onEachFeature (popups/events) → Layer Groups │
└────────────────────────────────────────────────────────────────────────────────┘
          │
          ▼
┌────────────────────────────────────────────────────────────────────────────────┐
│                            MAP DISPLAY                                         │
│  OneMap Grey Basemap + JTC Buildings + SLA Districts + Land Parcel Markers    │
└────────────────────────────────────────────────────────────────────────────────┘
```

---

## Data-to-Map Transformation Summary

```
API Response (GeoJSON) → L.geoJSON() parser → style() for each polygon
                                            → onEachFeature() for popups/events
                                            → addTo(layerGroup) for rendering
```

Leaflet handles all coordinate transformations, tile rendering, zoom/pan interactions, and event propagation—the application just needs to provide GeoJSON data and styling/popup configuration.
