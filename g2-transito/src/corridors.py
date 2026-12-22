"""
Modelagem geográfica dos corredores viários e transporte coletivo da Grande Natal (RN),
alinhada aos tenants e IDs de RoadSegment criados pelo seed do G1.

Tenants oficiais do G1: natal, parnamirim, saogoncalo, macaiba, extremoz.
Coordenadas GeoJSON: sempre [longitude, latitude].
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class StopSpec:
    stop_id: str
    code: str
    name: str
    municipality: str  # tenant oficial do G1
    lon: float
    lat: float


@dataclass(frozen=True)
class RouteSpec:
    route_id: str
    short_name: str
    name: str
    description: str
    operated_by: str
    owner_municipality: str  # tenant dono da linha/veículos
    is_intermunicipal: bool
    corridor: str
    route_color: str
    waypoints: list[tuple[float, float, str]]  # (lon, lat, tenant_do_ponto)


@dataclass(frozen=True)
class RoadSegmentSpec:
    segment_id: str
    road_segment_urn: str  # URN do RoadSegment publicado pelo G1 (ou extensão local)
    name: str
    corridor: str
    municipality: str  # tenant oficial do G1
    normal_speed_kmh: float
    normal_intensity: int
    coordinates: list[list[float]]  # GeoJSON LineString [[lon, lat], ...]
    midpoint: tuple[float, float]


# ---------------------------------------------------------------------------
# Paradas de ônibus (GtfsStop)
# ---------------------------------------------------------------------------
STOPS: list[StopSpec] = [
    StopSpec(
        stop_id="Parnamirim:terminal",
        code="PNM-01",
        name="Terminal Rodoviário de Parnamirim",
        municipality="parnamirim",
        lon=-35.2630,
        lat=-5.9155,
    ),
    StopSpec(
        stop_id="Parnamirim:cohabinal",
        code="PNM-02",
        name="BR-101 · Parada Cohabinal",
        municipality="parnamirim",
        lon=-35.2495,
        lat=-5.9010,
    ),
    StopSpec(
        stop_id="Parnamirim:passagem-areia",
        code="PNM-03",
        name="BR-101 · Passagem de Areia (Divisa)",
        municipality="parnamirim",
        lon=-35.2360,
        lat=-5.8865,
    ),
    StopSpec(
        stop_id="Natal:neopolis",
        code="NAT-101",
        name="BR-101 · Parada Neópolis",
        municipality="natal",
        lon=-35.2220,
        lat=-5.8650,
    ),
    StopSpec(
        stop_id="Natal:ufrn-arena",
        code="NAT-102",
        name="BR-101 · Passarela UFRN / Arena das Dunas",
        municipality="natal",
        lon=-35.2110,
        lat=-5.8265,
    ),
    StopSpec(
        stop_id="Natal:midway",
        code="NAT-103",
        name="Av. Bernardo Vieira · Midway Mall",
        municipality="natal",
        lon=-35.2055,
        lat=-5.8115,
    ),
    StopSpec(
        stop_id="Natal:prudente-lagoa-nova",
        code="NAT-201",
        name="Av. Prudente de Morais · Lagoa Nova",
        municipality="natal",
        lon=-35.2065,
        lat=-5.8150,
    ),
    StopSpec(
        stop_id="Natal:prudente-tirol",
        code="NAT-202",
        name="Av. Prudente de Morais · Tirol",
        municipality="natal",
        lon=-35.2028,
        lat=-5.7920,
    ),
    StopSpec(
        stop_id="SaoGoncalo:centro",
        code="SGA-01",
        name="Centro de São Gonçalo do Amarante",
        municipality="saogoncalo",
        lon=-35.3290,
        lat=-5.7830,
    ),
    StopSpec(
        stop_id="Natal:igapo",
        code="NAT-301",
        name="Av. Tomaz Landim · Igapó",
        municipality="natal",
        lon=-35.2680,
        lat=-5.7750,
    ),
    StopSpec(
        stop_id="Macaiba:centro",
        code="MCB-01",
        name="Terminal / Centro de Macaíba",
        municipality="macaiba",
        lon=-35.3540,
        lat=-5.8580,
    ),
    StopSpec(
        stop_id="Macaiba:ferreiro-torto",
        code="MCB-02",
        name="BR-304 · Ferreiro Torto",
        municipality="macaiba",
        lon=-35.3120,
        lat=-5.8620,
    ),
    StopSpec(
        stop_id="Extremoz:centro",
        code="EXT-01",
        name="Centro de Extremoz",
        municipality="extremoz",
        lon=-35.3070,
        lat=-5.7070,
    ),
    StopSpec(
        stop_id="Extremoz:estivas",
        code="EXT-02",
        name="RN-160 Norte · Acesso Estivas",
        municipality="extremoz",
        lon=-35.2860,
        lat=-5.7310,
    ),
]

# ---------------------------------------------------------------------------
# Linhas de ônibus (GtfsRoute)
# ---------------------------------------------------------------------------
ROUTES: list[RouteSpec] = [
    RouteSpec(
        route_id="Linha54:Parnamirim-Natal",
        short_name="54",
        name="Linha 54 · Parnamirim ↔ Natal (BR-101)",
        description="Linha intermunicipal ligando Parnamirim ao centro/Midway de Natal pela BR-101.",
        operated_by="ConsorcioMetropolitano-RN",
        owner_municipality="parnamirim",
        is_intermunicipal=True,
        corridor="BR-101",
        route_color="1D4ED8",
        waypoints=[
            (-35.2630, -5.9155, "parnamirim"),
            (-35.2560, -5.9080, "parnamirim"),
            (-35.2495, -5.9010, "parnamirim"),
            (-35.2425, -5.8935, "parnamirim"),
            (-35.2360, -5.8865, "parnamirim"),
            (-35.2290, -5.8755, "natal"),
            (-35.2220, -5.8650, "natal"),
            (-35.2165, -5.8455, "natal"),
            (-35.2110, -5.8265, "natal"),
            (-35.2055, -5.8115, "natal"),
        ],
    ),
    RouteSpec(
        route_id="LinhaN33:Natal-Prudente",
        short_name="N-33",
        name="Linha N-33 · Av. Prudente de Morais (Natal)",
        description="Linha intramunicipal no eixo Lagoa Nova – Tirol em Natal.",
        operated_by="STTU-Natal",
        owner_municipality="natal",
        is_intermunicipal=False,
        corridor="Av. Prudente de Morais",
        route_color="059669",
        waypoints=[
            (-35.2065, -5.8150, "natal"),
            (-35.2055, -5.8090, "natal"),
            (-35.2046, -5.8035, "natal"),
            (-35.2037, -5.7975, "natal"),
            (-35.2028, -5.7920, "natal"),
        ],
    ),
    RouteSpec(
        route_id="Linha120:SaoGoncalo-Natal",
        short_name="120",
        name="Linha 120 · São Gonçalo ↔ Natal (RN-160 / BR-101)",
        description="Linha intermunicipal ligando São Gonçalo do Amarante à Zona Norte de Natal.",
        operated_by="ConsorcioMetropolitano-RN",
        owner_municipality="saogoncalo",
        is_intermunicipal=True,
        corridor="RN-160",
        route_color="7C3AED",
        waypoints=[
            (-35.3290, -5.7830, "saogoncalo"),
            (-35.3110, -5.7805, "saogoncalo"),
            (-35.2910, -5.7785, "saogoncalo"),
            (-35.2790, -5.7765, "natal"),
            (-35.2680, -5.7750, "natal"),
        ],
    ),
    RouteSpec(
        route_id="LinhaM:Macaiba-Natal",
        short_name="M",
        name="Linha M · Macaíba ↔ Natal (BR-304)",
        description="Linha intermunicipal ligando Macaíba à capital pela BR-304.",
        operated_by="ConsorcioMetropolitano-RN",
        owner_municipality="macaiba",
        is_intermunicipal=True,
        corridor="BR-304",
        route_color="D97706",
        waypoints=[
            (-35.3540, -5.8580, "macaiba"),
            (-35.3330, -5.8600, "macaiba"),
            (-35.3120, -5.8620, "macaiba"),
            (-35.2890, -5.8685, "macaiba"),
            (-35.2680, -5.8750, "parnamirim"),
            (-35.2380, -5.8260, "natal"),
        ],
    ),
    RouteSpec(
        route_id="Linha122:Extremoz-Natal",
        short_name="122",
        name="Linha 122 · Extremoz ↔ Natal (RN-160 Norte)",
        description="Linha intermunicipal ligando Extremoz à Zona Norte de Natal pela RN-160 Norte.",
        operated_by="ConsorcioMetropolitano-RN",
        owner_municipality="extremoz",
        is_intermunicipal=True,
        corridor="RN-160 Norte",
        route_color="0891B2",
        waypoints=[
            (-35.3070, -5.7070, "extremoz"),
            (-35.2965, -5.7190, "extremoz"),
            (-35.2860, -5.7310, "extremoz"),
            (-35.2765, -5.7520, "natal"),
            (-35.2680, -5.7750, "natal"),
        ],
    ),
]

# ---------------------------------------------------------------------------
# Trechos viários monitorados (TrafficFlowObserved -> refRoadSegment do G1)
# Os URNs da BR-101 batem exatamente com os RoadSegment criados em g1-core/seed/app.py.
# ---------------------------------------------------------------------------
ROAD_SEGMENTS: list[RoadSegmentSpec] = [
    RoadSegmentSpec(
        segment_id="Parnamirim:BR101",
        road_segment_urn="urn:ngsi-ld:RoadSegment:Parnamirim:BR101",
        name="BR-101 · Trecho Parnamirim (Cohabinal → Divisa)",
        corridor="BR-101",
        municipality="parnamirim",
        normal_speed_kmh=58.0,
        normal_intensity=1450,
        coordinates=[
            [-35.2630, -5.9155],
            [-35.2495, -5.9010],
            [-35.2360, -5.8865],
        ],
        midpoint=(-35.2495, -5.9010),
    ),
    RoadSegmentSpec(
        segment_id="Natal:BR101",
        road_segment_urn="urn:ngsi-ld:RoadSegment:Natal:BR101",
        name="BR-101 · Trecho Natal (Divisa → Arena das Dunas)",
        corridor="BR-101",
        municipality="natal",
        normal_speed_kmh=54.0,
        normal_intensity=1820,
        coordinates=[
            [-35.2360, -5.8865],
            [-35.2220, -5.8650],
            [-35.2110, -5.8265],
        ],
        midpoint=(-35.2220, -5.8650),
    ),
    RoadSegmentSpec(
        segment_id="Natal:PrudenteDeMorais",
        road_segment_urn="urn:ngsi-ld:RoadSegment:Natal:PrudenteDeMorais",
        name="Av. Prudente de Morais · Lagoa Nova → Tirol",
        corridor="Av. Prudente de Morais",
        municipality="natal",
        normal_speed_kmh=42.0,
        normal_intensity=1100,
        coordinates=[
            [-35.2065, -5.8150],
            [-35.2046, -5.8035],
            [-35.2028, -5.7920],
        ],
        midpoint=(-35.2046, -5.8035),
    ),
    RoadSegmentSpec(
        segment_id="SaoGoncalo:BR101",
        road_segment_urn="urn:ngsi-ld:RoadSegment:SaoGoncalo:BR101",
        name="São Gonçalo · Corredor RN-160 / Acesso BR-101",
        corridor="RN-160",
        municipality="saogoncalo",
        normal_speed_kmh=50.0,
        normal_intensity=920,
        coordinates=[
            [-35.3290, -5.7830],
            [-35.2910, -5.7785],
            [-35.2680, -5.7750],
        ],
        midpoint=(-35.2910, -5.7785),
    ),
    RoadSegmentSpec(
        segment_id="Macaiba:BR101",
        road_segment_urn="urn:ngsi-ld:RoadSegment:Macaiba:BR101",
        name="Macaíba · Corredor BR-304 / Acesso BR-101",
        corridor="BR-304",
        municipality="macaiba",
        normal_speed_kmh=55.0,
        normal_intensity=880,
        coordinates=[
            [-35.3540, -5.8580],
            [-35.3120, -5.8620],
            [-35.2680, -5.8750],
        ],
        midpoint=(-35.3120, -5.8620),
    ),
    RoadSegmentSpec(
        segment_id="Extremoz:BR101",
        road_segment_urn="urn:ngsi-ld:RoadSegment:Extremoz:BR101",
        name="Extremoz · Corredor RN-160 Norte / Acesso BR-101",
        corridor="RN-160 Norte",
        municipality="extremoz",
        normal_speed_kmh=52.0,
        normal_intensity=790,
        coordinates=[
            [-35.3070, -5.7070],
            [-35.2860, -5.7310],
            [-35.2680, -5.7750],
        ],
        midpoint=(-35.2860, -5.7310),
    ),
]


@dataclass
class BusState:
    vehicle_id: str
    plate: str
    route: RouteSpec
    waypoint_index: int = 0
    direction: int = 1  # +1 ida, -1 volta
    speed_kmh: float = 40.0
    delay_seconds: int = 0
    occupancy_status: str = "normal"  # normal | high | crowded


def create_initial_fleet() -> list[BusState]:
    routes_by_id = {r.route_id: r for r in ROUTES}
    return [
        BusState(
            vehicle_id="Parnamirim:bus-54-01",
            plate="RGN-5401",
            route=routes_by_id["Linha54:Parnamirim-Natal"],
            waypoint_index=1,
            direction=1,
        ),
        BusState(
            vehicle_id="Parnamirim:bus-54-02",
            plate="RGN-5402",
            route=routes_by_id["Linha54:Parnamirim-Natal"],
            waypoint_index=6,
            direction=-1,
        ),
        BusState(
            vehicle_id="Natal:bus-n33-01",
            plate="NAT-3301",
            route=routes_by_id["LinhaN33:Natal-Prudente"],
            waypoint_index=1,
            direction=1,
        ),
        BusState(
            vehicle_id="SaoGoncalo:bus-120-01",
            plate="SGA-1201",
            route=routes_by_id["Linha120:SaoGoncalo-Natal"],
            waypoint_index=0,
            direction=1,
        ),
        BusState(
            vehicle_id="Macaiba:bus-m-01",
            plate="MCB-1001",
            route=routes_by_id["LinhaM:Macaiba-Natal"],
            waypoint_index=0,
            direction=1,
        ),
        BusState(
            vehicle_id="Extremoz:bus-122-01",
            plate="EXT-1221",
            route=routes_by_id["Linha122:Extremoz-Natal"],
            waypoint_index=0,
            direction=1,
        ),
    ]
