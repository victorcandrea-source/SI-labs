"""Serviciu demonstrativ pentru ocuparea simulată a camerelor."""
from datetime import datetime
from typing import Literal

from fastmcp import FastMCP
from pydantic import BaseModel, Field

from serviciu import run_http

Room = Literal["hol", "birou_1", "birou_2", "sala_sedinte", "laborator"]
PERSOANE = {"hol": 2, "birou_1": 3, "birou_2": 2, "sala_sedinte": 0, "laborator": 8}
CITIRE = {"readOnlyHint": True}
mcp = FastMCP("ro.usv.si/securitate", version="1.0.0", cache_ttl=60)


class Ocupare(BaseModel):
    camera: Room
    persoane: int = Field(ge=0)
    ocupata: bool


class StareCladire(BaseModel):
    gol: bool
    persoane_total: int = Field(ge=0)
    camere_ocupate: list[Room]


@mcp.tool(annotations=CITIRE)
def get_room_occupancy(room: Room) -> Ocupare:
    """Raportează numărul simulat de persoane din camera indicată."""
    persoane = PERSOANE[room] if 8 <= datetime.now().hour < 18 else 0
    return Ocupare(camera=room, persoane=persoane, ocupata=persoane > 0)


@mcp.tool(annotations=CITIRE)
def is_building_empty() -> StareCladire:
    """Arată dacă imobilul este gol și enumeră camerele ocupate."""
    ocupate = {camera: n for camera, n in PERSOANE.items() if n and 8 <= datetime.now().hour < 18}
    return StareCladire(gol=not ocupate, persoane_total=sum(ocupate.values()), camere_ocupate=list(ocupate))


@mcp.tool(annotations=CITIRE)
def get_status() -> dict:
    """Confirmă disponibilitatea serviciului de ocupare."""
    return {"serviciu": "securitate", "ok": True}


if __name__ == "__main__":
    run_http(mcp, 8003, "Ocuparea simulată a camerelor din clădire.", "Securitate clădire")
