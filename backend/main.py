"""
main.py
FastAPI backend for the GLPI Bulk Ticket Loader.
Serves the frontend and exposes REST endpoints for all GLPI operations.
"""

from fastapi import FastAPI, UploadFile, File, HTTPException, Body
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional, List
import uvicorn
from pathlib import Path
import sys

# Ensure the backend package is importable when run directly
sys.path.insert(0, str(Path(__file__).parent))

from config import load_config, save_config
from glpi_client import GLPIClient, PREDIAG_RULES, DIAG_RULES, match_rule
from excel_parser import parse_excel

ROOT      = Path(__file__).parent.parent
FRONTEND  = ROOT / "frontend"

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

app = FastAPI(title="XTAM Loader", version="7.0")

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    print(f"[VALIDATION ERROR] {request.url}: {exc.errors()}")
    return JSONResponse(status_code=422, content={"detail": str(exc.errors())})

# ── Serve frontend ────────────────────────────────────────────────────────
app.mount("/static", StaticFiles(directory=str(FRONTEND)), name="static")

@app.get("/")
async def root():
    return FileResponse(str(FRONTEND / "index.html"))

# ── Active sessions store (in-memory; single-user NOC tool) ──────────────
_sessions: dict[str, GLPIClient] = {}

def get_client(session_id: str) -> GLPIClient:
    if session_id not in _sessions:
        raise HTTPException(status_code=401, detail="Session not found. Please reconnect.")
    return _sessions[session_id]

# ── Models ────────────────────────────────────────────────────────────────
class ConnectRequest(BaseModel):
    username: str
    password: str

class CreateTicketsRequest(BaseModel):
    session_id: str
    entity_id: int
    entity_name: str
    tickets: list

class FetchXtamItem(BaseModel):
    site: str
    location_id: Optional[int] = None

class FetchXtamRequest(BaseModel):
    session_id: str
    entity_id: int
    items: List[FetchXtamItem]

# ── Config endpoints ──────────────────────────────────────────────────────
@app.get("/api/config")
async def get_config():
    cfg = load_config()
    # Never expose credentials to frontend — only entities
    return {
        "entities": cfg.get("entities", []),
        "glpi_url": cfg.get("glpi_url", ""),
        # app_token intentionally omitted from frontend response
    }

@app.post("/api/config")
async def update_config(body: dict = Body(...)):
    cfg = load_config()
    if "glpi_url" in body:
        cfg["glpi_url"] = body["glpi_url"]
    if "app_token" in body:
        cfg["app_token"] = body["app_token"]
    if "entities" in body:
        cfg["entities"] = body["entities"]
    save_config(cfg)
    return {"ok": True}

# ── Auth ──────────────────────────────────────────────────────────────────
@app.post("/api/connect")
async def connect(req: ConnectRequest):
    cfg = load_config()
    client = GLPIClient(cfg["glpi_url"], cfg["app_token"])
    try:
        info = await client.init_session(req.username, req.password)
    except Exception as e:
        raise HTTPException(status_code=401, detail=str(e))
    session_id = info["session_token"]
    _sessions[session_id] = client
    return {
        "session_id": session_id,
        "user_id": info["user_id"],
        "user_name": info["user_name"],
    }

@app.post("/api/disconnect")
async def disconnect(body: dict = Body(...)):
    sid = body.get("session_id", "")
    if sid in _sessions:
        await _sessions[sid].kill_session()
        del _sessions[sid]
    return {"ok": True}

# ── Locations ─────────────────────────────────────────────────────────────
@app.get("/api/locations/{entity_id}")
async def get_locations(entity_id: int, session_id: str):
    client = get_client(session_id)
    try:
        loc_map = await client.get_locations(entity_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"locations": loc_map, "count": len(loc_map)}

# ── Excel upload ──────────────────────────────────────────────────────────
@app.post("/api/parse-excel")
async def parse_excel_endpoint(file: UploadFile = File(...)):
    if not file.filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="File must be .xlsx")
    content = await file.read()
    try:
        result = parse_excel(content, file.filename)
    except Exception as e:
        raise HTTPException(status_code=422, detail=str(e))

    # Apply rule matching on the backend
    def enrich(site: dict):
        pm = match_rule(PREDIAG_RULES, site["prediag"])
        dm = match_rule(DIAG_RULES, site["diag"])
        site["prediag_id"]   = pm["id"]   if pm else None
        site["prediag_name"] = pm["name"] if pm else None
        site["diag_id"]      = dm["id"]   if dm else None
        site["diag_name"]    = dm["name"] if dm else None
        return site

    result["green"]  = [enrich(s) for s in result["green"]]
    result["yellow"] = [enrich(s) for s in result["yellow"]]
    result["red"]    = [enrich(s) for s in result["red"]]
    return result

# ── XTAM Inventory (full download, one call) ─────────────────────────────
@app.get("/api/xtam-inventory")
async def get_xtam_inventory(session_id: str):
    """
    Downloads the complete PluginGenericobjectXtamvideo inventory once.
    Returns { location_id: serial } map — used by frontend for instant matching.
    """
    client = get_client(session_id)
    try:
        inventory = await client.load_xtam_inventory()
        return {"inventory": inventory, "count": len(inventory)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── XTAM Serial batch fetch (legacy kept for compatibility) ───────────────
@app.post("/api/fetch-xtam-serials")
async def fetch_xtam_serials(req: FetchXtamRequest):
    """
    Local match: receives site→location_id pairs and an inventory dict,
    returns site_name→serial using the pre-loaded inventory.
    No additional GLPI calls needed.
    """
    client = get_client(req.session_id)
    # Load fresh inventory if not cached
    inventory = await client.load_xtam_inventory()
    result = {}
    for item in req.items:
        serial = client.get_xtam_serial_from_inventory(inventory, item.location_id)
        result[item.site] = serial
    return result

# ── Duplicate check ───────────────────────────────────────────────────────
class DupCheckItem(BaseModel):
    site: str
    color: str
    location_id: Optional[int] = None

class DupCheckRequest(BaseModel):
    session_id: str
    entity_id: int
    items: List[DupCheckItem]

@app.post("/api/check-duplicates")
async def check_duplicates(req: DupCheckRequest):
    client = get_client(req.session_id)
    results = {}
    for item in req.items:
        dup = await client.check_duplicate(
            item.site, req.entity_id, item.color, item.location_id
        )
        results[item.site] = dup
    return results

# ── Create tickets ────────────────────────────────────────────────────────
@app.post("/api/create-tickets")
async def create_tickets(req: CreateTicketsRequest):
    client = get_client(req.session_id)
    created = []
    failed  = []

    for t in req.tickets:
        try:
            result = await client.create_ticket(dict(t))
            created.append({"site": t.get("name", "?"), "id": result["id"], "plugin_saved": result["plugin_saved"]})
        except Exception as e:
            failed.append({"site": t.get("name", "?"), "error": str(e)})

    # Session is NOT killed here — frontend calls /api/disconnect when fully done.
    # Killing here would break subsequent ticket calls in the same batch.
    return {"created": created, "failed": failed}

# ── Diagnostic: deep field discovery ─────────────────────────────────────
@app.get("/api/diagnose-ticket/{ticket_id}")
async def diagnose_ticket(ticket_id: int, session_id: str):
    client = get_client(session_id)
    results = {}

    # 1. Raw ticket
    try:
        ticket = await client.request("GET", f"/Ticket/{ticket_id}")
        results["ticket_keys"] = list(ticket.keys())
        results["ticket_serial_fields"] = {k: v for k, v in ticket.items()
            if any(x in str(k).lower() for x in ["serial","xtam","plugin","field","custom"])}
    except Exception as e:
        results["ticket_error"] = str(e)

    # 2. Try every known plugin fields endpoint variant
    plugin_attempts = {}
    for endpoint in [
        f"/PluginFieldsFieldsticket?criteria[0][field]=3&criteria[0][searchtype]=equals&criteria[0][value]={ticket_id}",
        f"/PluginFieldsField?criteria[0][field]=3&criteria[0][searchtype]=equals&criteria[0][value]={ticket_id}",
        f"/plugin_fields_fieldsticket?items_id={ticket_id}",
    ]:
        try:
            res = await client.request("GET", endpoint)
            plugin_attempts[endpoint] = res
        except Exception as e:
            plugin_attempts[endpoint] = str(e)
    results["plugin_attempts"] = plugin_attempts

    # 3. Try to list available API endpoints (getApiClient)
    try:
        api_list = await client.request("GET", "/listSearchOptions/Ticket")
        # Find fields related to serial/xtam
        serial_options = {}
        if isinstance(api_list, dict):
            for fid, fdata in api_list.items():
                if isinstance(fdata, dict):
                    fname = str(fdata.get("name","")).lower()
                    ftable = str(fdata.get("table","")).lower()
                    if any(x in fname+ftable for x in ["serial","xtam","plugin_fields","custom"]):
                        serial_options[fid] = fdata
        results["search_options_serial"] = serial_options
    except Exception as e:
        results["search_options_error"] = str(e)

    # 4. listSearchOptions — find ALL fields including plugin fields
    try:
        opts = await client.request("GET", "/listSearchOptions/Ticket")
        # Find anything related to serial, xtam, plugin
        found = {}
        if isinstance(opts, dict):
            for fid, fdata in opts.items():
                if not isinstance(fdata, dict):
                    continue
                fname  = str(fdata.get("name","")).lower()
                ftable = str(fdata.get("table","")).lower()
                ffield = str(fdata.get("field","")).lower()
                combined = fname + ftable + ffield
                if any(x in combined for x in ["serial","xtam","plugin_fields","custom","prediag","diagn"]):
                    found[fid] = {"name": fdata.get("name"), "table": fdata.get("table"), "field": fdata.get("field")}
        results["plugin_search_options"] = found
        # Also grab options 150-300 regardless of name (plugin fields live here)
        range_opts = {}
        for fid, fdata in opts.items():
            try:
                if 150 <= int(fid) <= 350:
                    range_opts[fid] = {"name": fdata.get("name") if isinstance(fdata,dict) else fdata,
                                       "table": fdata.get("table","") if isinstance(fdata,dict) else "",
                                       "field": fdata.get("field","") if isinstance(fdata,dict) else ""}
            except: pass
        results["options_150_to_350"] = range_opts
    except Exception as e:
        results["search_options_error"] = str(e)

    # 5. Try direct search on Ticket with forced display of fields 150-350
    try:
        force = "&".join([f"forcedisplay[{i}]={150+i}" for i in range(200)])
        res = await client.request("GET",
            f"/search/Ticket?criteria[0][field]=2&criteria[0][searchtype]=equals"
            f"&criteria[0][value]={ticket_id}&{force}&range=0-1")
        data = res.get("data") or []
        results["search_forced_fields"] = data[0] if data else {}
    except Exception as e:
        results["search_forced_error"] = str(e)

    return results

# ── Debug plugin fields row lookup ──────────────────────────────────────
@app.get("/api/debug-plugin-row/{ticket_id}")
async def debug_plugin_row(ticket_id: int, session_id: str):
    """Find correct plugin row for ticket — try all lookup strategies."""
    client = get_client(session_id)
    results = {}

    # Strategy A: criteria field=2 (we think this is items_id but might be id)
    try:
        r = await client.request("GET",
            f"/PluginFieldsTicketfieldsticket"
            f"?criteria[0][field]=2&criteria[0][searchtype]=equals"
            f"&criteria[0][value]={ticket_id}&range=0-3")
        results["criteria_field2"] = r
    except Exception as e:
        results["criteria_field2_err"] = str(e)

    # Strategy B: criteria field=1 (might be items_id)
    try:
        r = await client.request("GET",
            f"/PluginFieldsTicketfieldsticket"
            f"?criteria[0][field]=1&criteria[0][searchtype]=equals"
            f"&criteria[0][value]={ticket_id}&range=0-3")
        results["criteria_field1"] = r
    except Exception as e:
        results["criteria_field1_err"] = str(e)

    # Strategy C: listSearchOptions for PluginFieldsTicketfieldsticket
    try:
        opts = await client.request("GET",
            "/listSearchOptions/PluginFieldsTicketfieldsticket")
        results["search_options"] = {k: {"name": v.get("name"), "field": v.get("field"), "table": v.get("table")}
                                    for k, v in opts.items() if isinstance(v, dict)}
    except Exception as e:
        results["search_options_err"] = str(e)

    # Strategy D: get first 5 rows to see structure
    try:
        r = await client.request("GET",
            "/PluginFieldsTicketfieldsticket?range=0-4")
        results["first_5_rows"] = r
    except Exception as e:
        results["first_5_rows_err"] = str(e)

    # Strategy E: get specific row for known ticket (look for items_id matching)
    # Try reading row where items_id = ticket_id by scanning
    try:
        # Get last 5 rows (newest tickets should be at end)
        r = await client.request("GET",
            "/PluginFieldsTicketfieldsticket?range=4300-4310")
        results["rows_4300_4310"] = r
    except Exception as e:
        results["rows_4300_err"] = str(e)

    return results

# ── Debug XTAM inventory raw data ────────────────────────────────────────
@app.get("/api/debug-xtam")
async def debug_xtam(session_id: str):
    """Show raw XTAM inventory data to verify field names."""
    client = get_client(session_id)
    results = {}

    # Raw GET — first 3 items with ALL fields
    try:
        raw = await client.request("GET", "/PluginGenericobjectXtamvideo?range=0-2")
        results["raw_sample"] = raw[:3] if isinstance(raw, list) else raw
        results["raw_keys"] = list(raw[0].keys()) if isinstance(raw, list) and raw else []
    except Exception as e:
        results["raw_error"] = str(e)

    # Search with all display fields
    try:
        s = await client.request(
            "GET",
            "/search/PluginGenericobjectXtamvideo"
            "?forcedisplay[0]=2&forcedisplay[1]=1&forcedisplay[2]=3"
            "&forcedisplay[3]=4&forcedisplay[4]=5&forcedisplay[5]=6"
            "&forcedisplay[6]=7&forcedisplay[7]=8&range=0-2"
        )
        results["search_sample"] = (s.get("data") or [])[:3]
        results["search_totalcount"] = s.get("totalcount")
    except Exception as e:
        results["search_error"] = str(e)

    # List search options for XtamVideo to find location field ID
    try:
        opts = await client.request("GET", "/listSearchOptions/PluginGenericobjectXtamvideo")
        loc_opts = {k: v for k, v in opts.items()
                   if isinstance(v, dict) and "location" in str(v.get("name","")).lower()+str(v.get("field","")).lower()}
        results["location_search_options"] = loc_opts
        results["all_search_option_keys"] = {k: {"name": v.get("name"), "field": v.get("field"), "table": v.get("table")}
                                             for k, v in opts.items() if isinstance(v, dict)}
    except Exception as e:
        results["search_options_error"] = str(e)

    # Check what the current inventory build returns
    try:
        inv = await client.load_xtam_inventory()
        results["inventory_count"] = len(inv)
        results["inventory_sample"] = dict(list(inv.items())[:5])
    except Exception as e:
        results["inventory_error"] = str(e)

    return results

# ── Find plugin fields container for Ticket itemtype ─────────────────────
@app.get("/api/plugin-fields-row/{ticket_id}")
async def get_plugin_fields_row(ticket_id: int, session_id: str):
    client = get_client(session_id)
    results = {}

    # 1. Find ALL containers — look for the one linked to Ticket itemtype
    try:
        containers = await client.request("GET", "/PluginFieldsContainer?range=0-50")
        results["all_containers"] = containers if isinstance(containers, list) else []
        # Find Ticket containers
        ticket_containers = [c for c in (containers if isinstance(containers, list) else [])
                            if str(c.get("itemtype","")).lower() in ("ticket","glpi_tickets")]
        results["ticket_containers"] = ticket_containers
    except Exception as e:
        results["containers_error"] = str(e)

    # 2. Get ALL fields (not just container 1)
    try:
        all_fields = await client.request("GET", "/PluginFieldsField?range=0-100")
        results["all_fields_count"] = len(all_fields) if isinstance(all_fields, list) else 0
        # Find fields related to prediag/diag/serial/xtam
        relevant = [f for f in (all_fields if isinstance(all_fields,list) else [])
                   if any(x in str(f.get("name","")).lower()+str(f.get("label","")).lower()
                         for x in ["prediag","diagn","serial","xtam","video"])]
        results["relevant_fields"] = relevant
    except Exception as e:
        results["fields_error"] = str(e)

    # 3. Try reading the actual plugin data row for this ticket
    # The table is glpi_plugin_fields_ticketfieldstickets (from search options)
    # Try multiple container IDs
    for cid in range(1, 10):
        try:
            r = await client.request(
                "GET",
                f"/PluginFieldsTicketfieldsticketsField"
                f"?criteria[0][field]=2&criteria[0][searchtype]=equals"
                f"&criteria[0][value]={ticket_id}"
                f"&criteria[1][link]=AND&criteria[1][field]=3"
                f"&criteria[1][searchtype]=equals&criteria[1][value]={cid}&range=0-1"
            )
            if r and r != [] and not (isinstance(r, list) and len(r)==0):
                results[f"container_{cid}_data"] = r
        except Exception as e:
            pass  # silently skip non-existing containers

    # 4. Direct read of the plugin table row using items_id
    for endpoint in [
        f"/PluginFieldsTicketfieldsticketsField?searchText[items_id]={ticket_id}&range=0-1",
        f"/PluginFieldsTicketfieldsticket?searchText[items_id]={ticket_id}&range=0-1",
    ]:
        try:
            r = await client.request("GET", endpoint)
            key = endpoint.split("/")[1].split("?")[0]
            results[key] = r
        except Exception as e:
            key = endpoint.split("/")[1].split("?")[0]
            results[key] = str(e)[:100]

    # 5. Check ticket_with_plugin fields via search (field IDs confirmed)
    try:
        res = await client.request(
            "GET",
            f"/search/Ticket?criteria[0][field]=2&criteria[0][searchtype]=equals"
            f"&criteria[0][value]={ticket_id}"
            f"&forcedisplay[0]=2&forcedisplay[1]=76697"
            f"&forcedisplay[2]=76701&forcedisplay[3]=76706&range=0-1"
        )
        results["ticket_plugin_search"] = (res.get("data") or [{}])[0]
    except Exception as e:
        results["ticket_plugin_search_error"] = str(e)

    return results

# ── Entry point ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 60)
    print("  XTAM Loader · NOC Bogotá — NOC Internal Tool")
    print("  http://localhost:8000")
    print("=" * 60)
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
