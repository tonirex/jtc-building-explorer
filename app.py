"""
SLA Land Query - Flask backend with Foundry Agent integration.
"""
from flask import Flask, render_template, jsonify, request, session
import os
import re
import json
import uuid
from pathlib import Path
from dotenv import load_dotenv

# Foundry Agent SDK
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", os.urandom(24))

# ---- Foundry Agent Configuration ----
FOUNDRY_ENDPOINT = os.getenv("FOUNDRY_AGENT_ENDPOINT")
FOUNDRY_AGENT_NAME = os.getenv("FOUNDRY_AGENT_NAME", "lot-query-agent")
FOUNDRY_AGENT_VERSION = os.getenv("FOUNDRY_AGENT_VERSION", "6")

# Initialize Foundry Agent client
openai_client = None
if FOUNDRY_ENDPOINT:
    try:
        credential = DefaultAzureCredential()
        project_client = AIProjectClient(
            endpoint=FOUNDRY_ENDPOINT,
            credential=credential
        )
        openai_client = project_client.get_openai_client()
        print(f"[OK] Foundry Agent: {FOUNDRY_ENDPOINT}")
        print(f"[OK] Agent Name: {FOUNDRY_AGENT_NAME} v{FOUNDRY_AGENT_VERSION}")
    except Exception as e:
        print(f"[ERROR] Failed to initialize Foundry client: {e}")

# Conversation history for multi-turn conversations (session_id -> list of messages)
conversation_histories = {}


def send_message_to_agent(session_id: str, user_message: str) -> str:
    """Send message to Foundry Agent and get response."""
    # Get or initialize conversation history
    if session_id not in conversation_histories:
        conversation_histories[session_id] = []
    
    history = conversation_histories[session_id]
    
    # Add user message to history
    history.append({"role": "user", "content": user_message})
    
    # Call the agent via OpenAI Responses API
    response = openai_client.responses.create(
        input=history,
        extra_body={
            "agent_reference": {
                "name": FOUNDRY_AGENT_NAME,
                "version": FOUNDRY_AGENT_VERSION,
                "type": "agent_reference"
            }
        },
    )
    
    # output_text can be None if the agent only performed tool calls
    response_text = response.output_text
    
    # If no text output, check the raw output items for any content
    if not response_text:
        for item in response.output:
            if hasattr(item, 'content'):
                for block in item.content:
                    if hasattr(block, 'text') and block.text:
                        response_text = block.text
                        break
            if response_text:
                break
    
    if not response_text:
        response_text = "The agent processed your request but did not return a text response. Please try rephrasing your question."
        print(f"[WARN] No text in response. Output items: {response.output}")
    
    # Add assistant response to history for multi-turn context
    history.append({"role": "assistant", "content": response_text})
    
    return response_text


def parse_foundry_response(response_text: str) -> dict:
    """Extract geographic data from Foundry agent response for map display."""
    result = {
        "response": response_text,
        "action": None
    }
    
    markers = []
    routes = []
    polygons = []
    
    # Try to extract JSON blocks from response
    # The agent may embed JSON with coordinates, lot info, etc.
    json_pattern = r'\{[^{}]*(?:"latitude"|"longitude"|"lat"|"lng"|"coordinates")[^{}]*\}'
    json_matches = re.findall(json_pattern, response_text, re.IGNORECASE | re.DOTALL)
    
    for match in json_matches:
        try:
            data = json.loads(match)
            
            # Check for coordinate data
            lat = data.get("latitude") or data.get("lat")
            lng = data.get("longitude") or data.get("lng") or data.get("lon")
            
            if lat and lng:
                markers.append({
                    "lat": float(lat),
                    "lng": float(lng),
                    "label": data.get("name") or data.get("address") or data.get("description") or "Location",
                    "type": data.get("type") or data.get("theme") or "point",
                    "details": data
                })
        except (json.JSONDecodeError, ValueError, TypeError):
            continue
    
    # Also try to find coordinate patterns in plain text
    # Format: lat/lng pairs like "1.3521, 103.8198" or "latitude: 1.3521"
    coord_pattern = r'(?:latitude|lat)[:\s]*([0-9.]+)[,\s]+(?:longitude|lng|lon)[:\s]*([0-9.]+)'
    coord_matches = re.findall(coord_pattern, response_text, re.IGNORECASE)
    for lat_str, lng_str in coord_matches:
        try:
            lat, lng = float(lat_str), float(lng_str)
            # Validate Singapore coordinates
            if 1.1 <= lat <= 1.5 and 103.5 <= lng <= 104.1:
                # Avoid duplicates
                if not any(m["lat"] == lat and m["lng"] == lng for m in markers):
                    markers.append({
                        "lat": lat,
                        "lng": lng,
                        "label": "Location",
                        "type": "point"
                    })
        except ValueError:
            continue
    
    # Build action if we found geographic data
    if markers or routes or polygons:
        result["action"] = {
            "type": "foundry_result",
            "markers": markers,
            "routes": routes,
            "polygons": polygons
        }
    
    return result


# ---- SLA Land Survey Districts ----
_sla_districts_cache = None


def load_sla_districts():
    """Load SLA Land Survey Districts from GeoJSON file."""
    global _sla_districts_cache
    if _sla_districts_cache is not None:
        return _sla_districts_cache
    
    geojson_path = Path(__file__).parent / "SLALandSurveyDistrict.geojson"
    try:
        with open(geojson_path, 'r', encoding='utf-8') as f:
            _sla_districts_cache = json.load(f)
        print(f"[OK] Loaded {len(_sla_districts_cache.get('features', []))} SLA survey districts")
        return _sla_districts_cache
    except Exception as e:
        print(f"[ERROR] Failed to load SLA districts: {e}")
        return None


def parse_district_info(description: str) -> dict:
    """Parse district information from HTML description in GeoJSON."""
    info = {
        "survey_district": None,
        "inc_crc": None,
        "update_date": None
    }
    
    # Extract SURVEY_DISTRICT
    district_match = re.search(r'SURVEY_DISTRICT</th>\s*<td>([^<]+)', description)
    if district_match:
        info["survey_district"] = district_match.group(1).strip()
    
    # Extract INC_CRC
    crc_match = re.search(r'INC_CRC</th>\s*<td>([^<]+)', description)
    if crc_match:
        info["inc_crc"] = crc_match.group(1).strip()
    
    # Extract FMEL_UPD_D (update date)
    date_match = re.search(r'FMEL_UPD_D</th>\s*<td>([^<]+)', description)
    if date_match:
        info["update_date"] = date_match.group(1).strip()
    
    return info


def point_in_polygon(point: tuple, polygon: list) -> bool:
    """Check if a point (lon, lat) is inside a polygon using ray casting algorithm."""
    x, y = point
    n = len(polygon)
    inside = False
    
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i][0], polygon[i][1]
        xj, yj = polygon[j][0], polygon[j][1]
        
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    
    return inside


def find_district_for_point(lon: float, lat: float) -> dict:
    """Find which SLA survey district a point falls into."""
    districts = load_sla_districts()
    if not districts:
        return None
    
    point = (lon, lat)
    
    for feature in districts.get("features", []):
        geometry = feature.get("geometry", {})
        geom_type = geometry.get("type")
        
        if geom_type == "Polygon":
            coords = geometry.get("coordinates", [[]])[0]
            if point_in_polygon(point, coords):
                desc = feature.get("properties", {}).get("Description", "")
                return parse_district_info(desc)
        
        elif geom_type == "MultiPolygon":
            for polygon in geometry.get("coordinates", []):
                if polygon and point_in_polygon(point, polygon[0]):
                    desc = feature.get("properties", {}).get("Description", "")
                    return parse_district_info(desc)
    
    return None


def get_all_districts_summary() -> list:
    """Get a summary of all districts with their codes."""
    districts = load_sla_districts()
    if not districts:
        return []
    
    summary = []
    for feature in districts.get("features", []):
        desc = feature.get("properties", {}).get("Description", "")
        info = parse_district_info(desc)
        if info["survey_district"]:
            geometry = feature.get("geometry", {})
            coords = geometry.get("coordinates", [[]])[0] if geometry.get("type") == "Polygon" else []
            if coords:
                centroid_lon = sum(c[0] for c in coords) / len(coords)
                centroid_lat = sum(c[1] for c in coords) / len(coords)
                info["centroid"] = [centroid_lon, centroid_lat]
            summary.append(info)
    
    return summary


# ---- Routes ----

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/welcome')
def welcome():
    return jsonify({
        "message": "Welcome to SLA Land Query! Ask me about land lots, amenities, routes, or property information in Singapore."
    })


# ---- SLA Survey Districts API ----

@app.route('/api/sla-districts')
def sla_districts():
    """Return SLA Land Survey District boundaries as GeoJSON."""
    districts = load_sla_districts()
    if not districts:
        return jsonify({"error": "Failed to load SLA districts data"}), 500
    
    district_code = request.args.get("district", "").upper()
    district_codes = request.args.get("districts", "").upper()
    
    codes_to_filter = []
    if district_codes:
        codes_to_filter = [c.strip() for c in district_codes.split(",") if c.strip()]
    elif district_code:
        codes_to_filter = [district_code]
    
    if codes_to_filter:
        filtered_features = []
        for f in districts.get("features", []):
            desc = f.get("properties", {}).get("Description", "")
            info = parse_district_info(desc)
            if info["survey_district"]:
                for code in codes_to_filter:
                    if code in info["survey_district"].upper():
                        filtered_features.append(f)
                        break
        return jsonify({
            "type": "FeatureCollection",
            "features": filtered_features,
            "count": len(filtered_features),
            "filtered_by": codes_to_filter
        })
    
    return jsonify({
        "type": "FeatureCollection",
        "features": districts.get("features", []),
        "count": len(districts.get("features", []))
    })


@app.route('/api/sla-districts/summary')
def sla_districts_summary():
    """Return a summary list of all SLA survey districts."""
    summary = get_all_districts_summary()
    return jsonify({
        "districts": summary,
        "count": len(summary)
    })


@app.route('/api/sla-districts/lookup')
def sla_district_lookup():
    """Find which survey district a coordinate falls into."""
    try:
        lon = float(request.args.get("lon"))
        lat = float(request.args.get("lat"))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid coordinates. Provide lon and lat as numbers."}), 400
    
    district_info = find_district_for_point(lon, lat)
    
    if district_info:
        return jsonify({
            "found": True,
            "coordinates": {"lon": lon, "lat": lat},
            "district": district_info
        })
    else:
        return jsonify({
            "found": False,
            "coordinates": {"lon": lon, "lat": lat},
            "message": "No district found for this location"
        })


# ---- Foundry Agent Chat API ----

@app.route('/api/foundry-chat', methods=['POST'])
def foundry_chat():
    """Chat endpoint using Foundry Agent."""
    if not openai_client:
        return jsonify({"error": "Foundry Agent not configured. Check FOUNDRY_AGENT_ENDPOINT."}), 503
    
    data = request.get_json()
    message = data.get('message', '').strip()
    
    if not message:
        return jsonify({"error": "No message provided"}), 400
    
    # Get or create session ID
    if 'session_id' not in session:
        session['session_id'] = str(uuid.uuid4())
    
    session_id = session['session_id']
    
    try:
        response_text = send_message_to_agent(session_id, message)
        result = parse_foundry_response(response_text)
        return jsonify(result)
    except Exception as e:
        print(f"[ERROR] Foundry chat error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/foundry-chat/reset', methods=['POST'])
def reset_foundry_chat():
    """Reset conversation by clearing the history."""
    if 'session_id' in session:
        session_id = session['session_id']
        if session_id in conversation_histories:
            del conversation_histories[session_id]
            print(f"[RESET] Cleared history for session {session_id}")
    
    return jsonify({"status": "reset", "message": "Conversation has been reset."})


if __name__ == '__main__':
    print("=" * 50)
    print("SLA Land Query Server")
    print("=" * 50)
    print("URL: http://127.0.0.1:5000")
    print()
    app.run(host='127.0.0.1', port=5000, debug=False, threaded=True)
