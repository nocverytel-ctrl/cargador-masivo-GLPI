"""
glpi_client.py
All communication with the GLPI REST API lives here.
No credentials are hardcoded — everything comes from the caller.
"""

import httpx
import re
from typing import Optional

PREDIAG_RULES = [
    (re.compile(r"router\s*sin\s*conexi", re.I), 20, "ROUTER NO RESPONDE"),
    (re.compile(r"streams\s*off", re.I), 12, "FALLA EN SERVICIOS XTAM VIDEO"),
    (re.compile(r"xtam\s*sin\s*conexi", re.I), 24, "XTAM VIDEO NO RESPONDE"),
    (re.compile(r"router\s*no\s*responde", re.I), 20, "ROUTER NO RESPONDE"),
    (re.compile(r"xtam\s*(video\s*)?no\s*responde", re.I), 24, "XTAM VIDEO NO RESPONDE"),
    (re.compile(r"bajos\s*niveles", re.I), 1, "BAJOS NIVELES DE SEÑAL"),
    (re.compile(r"camara.*falla.*privado", re.I), 2, "CAMARA EN FALLA DEL PRIVADO"),
    (re.compile(r"camaras.*visual\s*interna", re.I), 3, "CAMARAS CON VISUAL INTERNAS"),
    (re.compile(r"desconex.*fisica", re.I), 4, "DESCONEXION FISICA DE LOS EQUIPOS"),
    (re.compile(r"falla.*boton\s*disuasivo", re.I), 5, "FALLA DE BOTON DISUASIVO"),
    (re.compile(r"falla.*conectividad\s*lte", re.I), 6, "FALLA DE CONECTIVIDAD LTE"),
    (re.compile(r"falla.*radio\s*telo", re.I), 7, "FALLA DE RADIO TELO"),
    (re.compile(r"falla.*sim\s*card", re.I), 8, "FALLA DE SIM CARD"),
    (re.compile(r"falla.*disco\s*duro", re.I), 9, "FALLA EN DISCO DURO XTAM VIDEO"),
    (re.compile(r"falla.*switch", re.I), 10, "FALLA EN EL SWITCH"),
    (re.compile(r"falla.*calidad.*imagen", re.I), 11, "FALLA EN LA CALIDAD DE LA IMAGEN"),
    (re.compile(r"falla.*servicios\s*xtam", re.I), 12, "FALLA EN SERVICIOS XTAM VIDEO"),
    (re.compile(r"falla.*ups", re.I), 13, "FALLA LA UPS"),
    (re.compile(r"falla.*suministro", re.I), 14, "FALLA SUMINISTRO ELECTRICO"),
    (re.compile(r"falla.*xtam\s*alarm", re.I), 15, "FALLA XTAM ALARM"),
    (re.compile(r"instalaci", re.I), 25, "INSTALACION"),
    (re.compile(r"mantenimiento\s*predictivo", re.I), 16, "MANTENIMIENTO PREDICTIVO"),
    (re.compile(r"mantenimiento\s*preventivo", re.I), 17, "MANTENIMIENTO PREVENTIVO"),
    (re.compile(r"miot\s*no\s*responde", re.I), 27, "MIOT NO RESPONDE"),
    (re.compile(r"privado\s*en\s*mantenimiento", re.I), 18, "PRIVADO EN MANTENIMIENTO"),
    (re.compile(r"requerimiento\s*masivo", re.I), 26, "REQUERIMIENTO MASIVO"),
    (re.compile(r"retiro\s*de\s*equipos", re.I), 19, "RETIRO DE EQUIPOS"),
    (re.compile(r"sin\s*acceso.*dvr", re.I), 21, "SIN ACCESO AL DVR DEL PRIVADO"),
    (re.compile(r"site\s*survey", re.I), 22, "SITE SURVEY"),
    (re.compile(r"vandalismo", re.I), 23, "VANDALISMO"),
]

DIAG_RULES = [
    (re.compile(r"solucion\s*remota\s*-?\s*sms", re.I), 6, "FALLA DE CONECTIVIDAD LTE"),
    (re.compile(r"solucion\s*remota\s*-?\s*direcc", re.I), 32, "FALLA EN LA CONFIGURACION DE RED"),
    (re.compile(r"solucion\s*remota\s*-?\s*reinicio", re.I), 12, "FALLA EN SERVICIOS XTAM VIDEO"),
    (re.compile(r"solucion\s*remota", re.I), 12, "FALLA EN SERVICIOS XTAM VIDEO"),
    (re.compile(r"router\s*no\s*responde", re.I), 20, "ROUTER NO RESPONDE"),
    (re.compile(r"sin\s*acceso.*dvr|credenciales", re.I), 21, "SIN ACCESO AL DVR DEL PRIVADO"),
    (re.compile(r"cctv\s*mantenimiento", re.I), 18, "PRIVADO EN MANTENIMIENTO"),
    (re.compile(r"retiro\s*de\s*equipos", re.I), 19, "RETIRO DE EQUIPOS"),
    (re.compile(r"falla.*luz|suministro|electricidad", re.I), 14, "FALLA SUMINISTRO ELECTRICO"),
    (re.compile(r"xtam\s*no\s*responde|cambio\s*de\s*xtam", re.I), 24, "XTAM VIDEO NO RESPONDE"),
    (re.compile(r"xtam\s*(video\s*)?no\s*responde", re.I), 24, "XTAM VIDEO NO RESPONDE"),
    (re.compile(r"bajos\s*niveles", re.I), 1, "BAJOS NIVELES DE SEÑAL"),
    (re.compile(r"camara.*falla.*privado", re.I), 2, "CAMARA EN FALLA DEL PRIVADO"),
    (re.compile(r"desconex.*fisica", re.I), 4, "DESCONEXION FISICA DE LOS EQUIPOS"),
    (re.compile(r"falla.*conectividad\s*lte", re.I), 6, "FALLA DE CONECTIVIDAD LTE"),
    (re.compile(r"falla.*sim\s*card", re.I), 8, "FALLA DE SIM CARD"),
    (re.compile(r"falla.*switch", re.I), 10, "FALLA EN EL SWITCH"),
    (re.compile(r"falla.*calidad.*imagen", re.I), 11, "FALLA EN LA CALIDAD DE LA IMAGEN"),
    (re.compile(r"falla.*servicios\s*xtam", re.I), 12, "FALLA EN SERVICIOS XTAM VIDEO"),
    (re.compile(r"falla.*ups", re.I), 13, "FALLA LA UPS"),
    (re.compile(r"falla.*suministro", re.I), 14, "FALLA SUMINISTRO ELECTRICO"),
    (re.compile(r"mantenimiento\s*predictivo", re.I), 16, "MANTENIMIENTO PREDICTIVO"),
    (re.compile(r"mantenimiento\s*preventivo", re.I), 17, "MANTENIMIENTO PREVENTIVO"),
    (re.compile(r"privado\s*en\s*mantenimiento", re.I), 18, "PRIVADO EN MANTENIMIENTO"),
    (re.compile(r"miot.*falla", re.I), 31, "MIOT EN FALLA"),
    (re.compile(r"miot\s*no\s*responde", re.I), 27, "MIOT NO RESPONDE"),
    (re.compile(r"reubicaci", re.I), 33, "REUBICACION DE EQUIPOS"),
    (re.compile(r"site\s*survey", re.I), 22, "SITE SURVEY"),
    (re.compile(r"vandalismo", re.I), 23, "VANDALISMO"),
    (re.compile(r"cambio\s*de\s*canales", re.I), 28, "CAMBIO DE CANALES DEL PRIVADO"),
    (re.compile(r"falla.*conexi.*fisica", re.I), 29, "FALLA EN LA CONEXIÓN FÍSICA DE LOS EQUIPOS"),
    (re.compile(r"falla.*equipos.*red", re.I), 30, "FALLO EN LOS EQUIPOS O RED DEL PRIVADO"),
    (re.compile(r"falla.*configuraci.*red", re.I), 32, "FALLA EN LA CONFIGURACION DE RED"),
]

def match_rule(rules, value: str) -> Optional[dict]:
    if not value or value.strip() == "" or value == "#N/A":
        return None
    for pattern, rule_id, name in rules:
        if pattern.search(value):
            return {"id": rule_id, "name": name}
    return None


class GLPIClient:
    def __init__(self, base_url: str, app_token: str):
        self.base_url = base_url.rstrip("/") + "/apirest.php"
        self.app_token = app_token
        self.session_token: Optional[str] = None
        self.logged_user_id: Optional[int] = None
        self.logged_user_name: str = ""
        self._client = httpx.AsyncClient(timeout=30.0)

    def _headers(self) -> dict:
        h = {
            "Content-Type": "application/json",
            "App-Token": self.app_token,
        }
        if self.session_token:
            h["Session-Token"] = self.session_token
        return h

    async def request(self, method: str, path: str, **kwargs):
        url = self.base_url + path
        # Merge caller-supplied headers with auth headers (auth takes precedence)
        extra_headers = kwargs.pop("headers", {})
        merged_headers = {**self._headers(), **extra_headers}
        resp = await self._client.request(method, url, headers=merged_headers, **kwargs)
        text = resp.text
        if text.strip():
            try:
                data = resp.json()
            except Exception:
                if not resp.is_success:
                    raise RuntimeError(f"HTTP {resp.status_code}: {text[:200]}")
                return {}
        else:
            data = {}
        if not resp.is_success:
            msg = data[1] if isinstance(data, list) and len(data) > 1 else (
                data.get("message") if isinstance(data, dict) else f"HTTP {resp.status_code}"
            )
            raise RuntimeError(str(msg))
        return data

    async def init_session(self, username: str, password: str):
        import base64
        creds = base64.b64encode(f"{username}:{password}".encode()).decode()
        # Pass Authorization via extra headers; request() will merge them
        data = await self.request(
            "GET", "/initSession",
            headers={"Authorization": f"Basic {creds}"}
        )
        self.session_token = data["session_token"]
        # Get user info
        try:
            session = await self.request("GET", "/getFullSession")
            s = session.get("session", {})
            self.logged_user_id = s.get("glpiID")
            self.logged_user_name = s.get("glpifriendlyname") or s.get("glpiname") or username
        except Exception:
            self.logged_user_name = username
        return {
            "session_token": self.session_token,
            "user_id": self.logged_user_id,
            "user_name": self.logged_user_name,
        }

    async def kill_session(self):
        try:
            await self.request("GET", "/killSession")
        except Exception:
            pass
        self.session_token = None

    async def get_locations(self, entity_id: int) -> dict:
        """Download all locations for entity. Returns name→{id,name} map."""
        all_locs = []
        page, page_size = 0, 200
        while True:
            start = page * page_size
            end = start + page_size - 1
            path = (
                f"/Location?criteria[0][field]=80&criteria[0][searchtype]=equals"
                f"&criteria[0][value]={entity_id}"
                f"&range={start}-{end}"
                f"&forcedisplay[0]=1&forcedisplay[1]=2&forcedisplay[2]=3"
            )
            items = await self.request("GET", path)
            if not isinstance(items, list):
                break
            all_locs.extend(items)
            if len(items) < page_size:
                break
            page += 1

        loc_map = {}
        for loc in all_locs:
            short = (loc.get("name") or "").strip().upper()
            if short:
                loc_map[short] = {"id": loc["id"], "name": loc.get("completename") or loc["name"]}
        return loc_map

    def find_location(self, site_name: str, loc_map: dict) -> Optional[dict]:
        """Find best matching location from the downloaded map."""
        clean = site_name.split("//")[0].strip().upper().replace(r"\s+", " ")
        if clean in loc_map:
            return loc_map[clean]
        for key, val in loc_map.items():
            if clean in key or key in clean:
                return val
        return None

    async def load_xtam_inventory(self) -> dict:
        """
        Download the full PluginGenericobjectXtamvideo inventory.
        Confirmed table: glpi_plugin_genericobject_xtamvideos
        - name        = serial (e.g. XTAM0518)
        - locations_id = FK to glpi_locations

        Returns dict: location_id (int) -> serial (str)
        """
        inventory: dict = {}

        # ── Strategy 1: direct GET (returns list with all columns) ────────
        try:
            page, page_size = 0, 500
            while True:
                start = page * page_size
                end   = start + page_size - 1
                res = await self.request(
                    "GET",
                    f"/PluginGenericobjectXtamvideo?range={start}-{end}"
                )
                items = res if isinstance(res, list) else []
                if page == 0:
                    print(f"[XTAM] direct GET sample keys: {list(items[0].keys()) if items else 'empty'}")
                for row in items:
                    loc_id  = row.get("locations_id") or row.get("location_id")
                    serial  = row.get("name") or row.get("serial")
                    item_id = row.get("id")  # GLPI object ID — needed as FK
                    if loc_id and serial:
                        sv = str(serial).strip()
                        if sv and sv not in ("0", "null", "None"):
                            inventory[int(loc_id)] = {
                                "serial":  sv,
                                "item_id": int(item_id) if item_id else None
                            }
                if len(items) < page_size:
                    break
                page += 1
            if inventory:
                print(f"[XTAM] inventory loaded via direct GET: {len(inventory)} serials")
                return inventory
        except Exception as e:
            print(f"[XTAM] direct GET failed: {e}")

        # Strategy 2 removed: search field "3" returns completename string, not locations_id int.
        # The raw GET (Strategy 1) works correctly and returns all 1192 items.
        print("[XTAM] WARNING: inventory empty after raw GET")
        return inventory

    def get_xtam_info_from_inventory(self, inventory: dict, location_id: Optional[int]) -> dict:
        """Returns {serial, item_id} or empty dict. No API call."""
        if not location_id or not inventory:
            return {}
        entry = inventory.get(int(location_id))
        if not entry:
            return {}
        if isinstance(entry, dict):
            return entry
        # Legacy string format
        return {"serial": str(entry), "item_id": None}

    def get_xtam_serial_from_inventory(self, inventory: dict, location_id: Optional[int]) -> Optional[str]:
        """Backwards compat — returns serial string only."""
        info = self.get_xtam_info_from_inventory(inventory, location_id)
        return info.get("serial")

    async def get_xtam_serial_from_last_ticket(self, site_name: str, entity_id: int) -> Optional[str]:
        """Legacy stub kept for API compatibility."""
        return None

    async def check_duplicate(
        self, site_name: str, entity_id: int, color: str, location_id: Optional[int]
    ) -> Optional[dict]:
        """Returns duplicate ticket info or None."""
        from datetime import date
        today = date.today().isoformat()
        name_q = site_name.replace(" ", "+")

        try:
            if color == "green":
                url = (
                    f"/search/Ticket"
                    f"?criteria[0][field]=1&criteria[0][searchtype]=contains&criteria[0][value]={name_q}"
                    f"&criteria[1][link]=AND&criteria[1][field]=15&criteria[1][searchtype]=morethan&criteria[1][value]={today} 00:00:00"
                    f"&criteria[2][link]=AND&criteria[2][field]=80&criteria[2][searchtype]=equals&criteria[2][value]={entity_id}"
                    f"&forcedisplay[0]=2&forcedisplay[1]=1&forcedisplay[2]=12&forcedisplay[3]=15&range=0-10"
                )
            elif location_id:
                url = (
                    f"/search/Ticket"
                    f"?criteria[0][field]=83&criteria[0][searchtype]=equals&criteria[0][value]={location_id}"
                    f"&criteria[1][link]=AND&criteria[1][field]=80&criteria[1][searchtype]=equals&criteria[1][value]={entity_id}"
                    f"&forcedisplay[0]=2&forcedisplay[1]=1&forcedisplay[2]=12&forcedisplay[3]=83&range=0-20"
                )
            else:
                url = (
                    f"/search/Ticket"
                    f"?criteria[0][field]=1&criteria[0][searchtype]=contains&criteria[0][value]={name_q}"
                    f"&criteria[1][link]=AND&criteria[1][field]=80&criteria[1][searchtype]=equals&criteria[1][value]={entity_id}"
                    f"&forcedisplay[0]=2&forcedisplay[1]=1&forcedisplay[2]=12&range=0-20"
                )
            res = await self.request("GET", url)
            items = res.get("data") or []

            norm = lambda v: str(v).strip().upper().replace(r"\s+", " ")
            if color == "green":
                items = [t for t in items if norm(t.get("1", "")) == norm(site_name)]
            else:
                items = [t for t in items if 1 <= int(t.get("12") or 0) <= 4]
                if not location_id:
                    items = [t for t in items if norm(t.get("1", "")) == norm(site_name)]

            if items:
                m = items[0]
                return {
                    "is_duplicate": True,
                    "ticket_id": m.get("2") or m.get("id"),
                    "ticket_name": m.get("1") or site_name,
                    "ticket_status": m.get("12"),
                    "ticket_date": m.get("15", ""),
                }
        except Exception as e:
            print(f"[DUP] check failed for '{site_name}': {e}")
        return None

    async def create_ticket(self, ticket_data: dict) -> dict:
        """
        Create a ticket and save plugin fields.

        Confirmed field names from PluginFieldsTicketfieldsticket row:
          plugin_fields_prediagnosticofielddropdowns_id  → int (dropdown ID)
          plugin_fields_diagnosticofielddropdowns_id     → int (dropdown ID)
          plugin_genericobject_xtamvideos_id_serialxt384802099 → int (xtamvideo object ID)

        Endpoint: PUT /PluginFieldsTicketfieldsticket/{row_id}
        The row is auto-created by GLPI when the ticket is created (container_id=5).
        We find it via GET /PluginFieldsTicketfieldsticket?searchText[items_id]={ticket_id}
        """
        prediag_id   = ticket_data.pop("_prediag_id",   None)
        diag_id      = ticket_data.pop("_diag_id",      None)
        xtam_serial  = ticket_data.pop("_xtam_serial",  None)
        xtam_item_id = ticket_data.pop("_xtam_item_id", None)  # GLPI object ID of xtamvideo

        # ── Step 1: Create ticket ────────────────────────────────────────
        # Send prediag in both possible field name formats for compatibility
        create_payload = dict(ticket_data)
        if prediag_id:
            create_payload["plugin_fields_fieldsticket_prediagnosticofield"] = prediag_id
            create_payload["plugin_fields_prediagnosticofielddropdowns_id"] = [int(prediag_id)]
        if diag_id:
            create_payload["plugin_fields_fieldsticket_diagnosticofield"] = diag_id
            create_payload["plugin_fields_diagnosticofielddropdowns_id"] = int(diag_id)
        if xtam_item_id:
            create_payload["plugin_genericobject_xtamvideos_id_serialxt384802099"] = int(xtam_item_id)
        result = await self.request("POST", "/Ticket", json={"input": create_payload})
        ticket_id = result.get("id")
        if not ticket_id:
            raise RuntimeError("Ticket created but no ID returned")

        plugin_saved = "no_fields"
        if not (prediag_id or diag_id or xtam_item_id):
            print(f"[ticket] #{ticket_id} created (no plugin fields)")
            return {"id": ticket_id, "plugin_saved": plugin_saved}

        # ── Step 2: Save plugin fields via POST to PluginFieldsTicketfieldsticket ─
        # From curl data: this is the only reliable method. POST creates a new row
        # with all fields. If a row already exists, we need PUT instead.
        import asyncio, re

        # Check if row already exists (from auto-creation by GLPI)
        total = None
        try:
            await self.request("GET", "/PluginFieldsTicketfieldsticket?range=99999-99999")
        except Exception as e:
            m = re.search(r"total count of data: (\d+)", str(e))
            if m:
                total = int(m.group(1))
                print(f"[plugin] table total={total}")

        row_id = None
        if total:
            try:
                rows = await self.request(
                    "GET", f"/PluginFieldsTicketfieldsticket?range={max(0,total-80)}-{total-1}"
                )
                if isinstance(rows, list):
                    for row in rows:
                        if int(row.get("items_id", -1)) == int(ticket_id):
                            row_id = row.get("id")
                            print(f"[plugin] found existing row={row_id}")
                            break
            except Exception as e:
                print(f"[plugin] scan error: {e}")

        # Build payload with CORRECT field names (from curl debug)
        payload = {}
        if prediag_id:
            payload["plugin_fields_prediagnosticofielddropdowns_id"] = [int(prediag_id)]
        if diag_id:
            payload["plugin_fields_diagnosticofielddropdowns_id"] = int(diag_id)
        if xtam_item_id:
            payload["plugin_genericobject_xtamvideos_id_serialxt384802099"] = int(xtam_item_id)

        if row_id:
            # Row exists — PUT to update it
            try:
                await self.request(
                    "PUT", f"/PluginFieldsTicketfieldsticket/{row_id}",
                    json={"input": payload}
                )
                plugin_saved = f"put:row={row_id}"
                print(f"[plugin] PUT row={row_id} ok")
            except Exception as e:
                print(f"[plugin] PUT failed: {e}")
                plugin_saved = f"put_failed:{str(e)[:80]}"
        else:
            # Create new row with POST
            try:
                post_data = dict(payload)
                post_data.update({
                    "items_id": ticket_id,
                    "itemtype": "Ticket",
                    "plugin_fields_containers_id": 5,
                })
                r = await self.request(
                    "POST", "/PluginFieldsTicketfieldsticket",
                    json={"input": post_data}
                )
                new_id = r.get("id") if isinstance(r, dict) else None
                plugin_saved = f"post:row={new_id}"
                print(f"[plugin] POST ok new_row={new_id} response={repr(r)[:100]}")
            except Exception as e:
                print(f"[plugin] POST failed: {e}")
                plugin_saved = f"post_failed:{str(e)[:80]}"
        print(f"[ticket] #{ticket_id} created, plugin_saved={plugin_saved}")
        return {"id": ticket_id, "plugin_saved": plugin_saved}
