import os
from datetime import date, datetime
from typing import Dict, List, Optional

import httpx
from dotenv import load_dotenv
from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Security,
    APIRouter,
)
from fastapi.security import APIKeyHeader
from pydantic import BaseModel
from sqlmodel import Field, Session, SQLModel, create_engine, select

# ---------------------------------------------------------------------------
# Environment & Config
# ---------------------------------------------------------------------------

load_dotenv()

OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY")
GEOAPIFY_API_KEY = os.getenv("GEOAPIFY_API_KEY")
TICKETMASTER_API_KEY = os.getenv("TICKETMASTER_API_KEY")

# Simple access token for your API (set this in .env)
# Example line in .env file:
# API_ACCESS_TOKEN=supersecret123
API_ACCESS_TOKEN = os.getenv("API_ACCESS_TOKEN")

# ---------------------------------------------------------------------------
# Database setup (SQLite file travel.db next to main.py)
# ---------------------------------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "travel.db")
DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(DATABASE_URL, echo=False)


def create_db_and_tables() -> None:
    SQLModel.metadata.create_all(engine)


# Dependency to get a DB session
def get_session() -> Session:
    with Session(engine) as session:
        yield session


# ---------------------------------------------------------------------------
# Security – X-Access-Token header
# ---------------------------------------------------------------------------

api_key_header = APIKeyHeader(name="X-Access-Token", auto_error=False)


def require_token(api_key: Optional[str] = Security(api_key_header)):
    """
    Very simple access-token check.

    - If API_ACCESS_TOKEN is not set in .env -> security is disabled.
    - If set, client must send:  X-Access-Token: <token>
    """
    if not API_ACCESS_TOKEN:
        # No token configured -> API is open
        return

    if not api_key or api_key != API_ACCESS_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid or missing access token")


# ---------------------------------------------------------------------------
# Database models (SQLModel) – these become tables in SQLite
# ---------------------------------------------------------------------------

class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)  # auto-increment
    name: str
    email: str


class UserProfileDB(SQLModel, table=True):
    """
    Internal DB model for user profiles.
    - interests_raw is a comma-separated string (e.g. "museums,coffee,live-music")
    - Weather preferences flattened into columns.
    """
    userId: int = Field(primary_key=True, foreign_key="user.id")
    interests_raw: str = ""
    minTempC: Optional[float] = None
    maxTempC: Optional[float] = None
    avoidRain: bool = False


class Destination(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    city: str
    country: str
    lat: float
    lng: float


class Trip(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    userId: int = Field(foreign_key="user.id")
    destinationId: int = Field(foreign_key="destination.id")
    startDate: date
    endDate: date


# ---------------------------------------------------------------------------
# API Models (Pydantic style) – request/response schemas
# ---------------------------------------------------------------------------


class UserCreate(BaseModel):
    name: str
    email: str


class DestinationCreate(BaseModel):
    name: str
    city: str
    country: str
    lat: float
    lng: float


class TripCreate(BaseModel):
    userId: int
    destinationId: int
    startDate: date
    endDate: date


class WeatherPreferences(BaseModel):
    minTempC: Optional[float] = None
    maxTempC: Optional[float] = None
    avoidRain: bool = False


class UserProfile(BaseModel):
    userId: int
    interests: List[str] = []
    weatherPreferences: WeatherPreferences = WeatherPreferences()


class CurrentWeather(BaseModel):
    temperatureC: float
    feelsLikeC: float
    humidity: Optional[float] = None  # 0–1
    time: str
    summary: Optional[str] = None


class WeatherResponse(BaseModel):
    location: Dict[str, float]
    current: CurrentWeather
    source: str


class Recommendation(BaseModel):
    title: str
    type: str           # "indoor" or "outdoor"
    reason: str
    suggestedTime: Optional[str] = None


class Attraction(BaseModel):
    xid: str
    name: str
    kinds: Optional[str] = None
    lat: float
    lng: float


class ExploreResponse(BaseModel):
    location: Dict[str, float]
    radiusKm: float
    attractions: List[Attraction]


class Event(BaseModel):
    id: str
    name: str
    url: Optional[str] = None
    startDateTime: Optional[str] = None
    venue: Optional[str] = None


class EventsResponse(BaseModel):
    location: Dict[str, float]
    radiusKm: float
    events: List[Event]


# ---------------------------------------------------------------------------
# Helper functions to convert profile DB <-> API models
# ---------------------------------------------------------------------------

def profile_db_to_api(p: UserProfileDB) -> UserProfile:
    interests = [s for s in p.interests_raw.split(",") if s.strip()] if p.interests_raw else []
    return UserProfile(
        userId=p.userId,
        interests=interests,
        weatherPreferences=WeatherPreferences(
            minTempC=p.minTempC,
            maxTempC=p.maxTempC,
            avoidRain=p.avoidRain,
        ),
    )


def profile_api_to_db(profile: UserProfile) -> UserProfileDB:
    interests_raw = ",".join(profile.interests) if profile.interests else ""
    return UserProfileDB(
        userId=profile.userId,
        interests_raw=interests_raw,
        minTempC=profile.weatherPreferences.minTempC,
        maxTempC=profile.weatherPreferences.maxTempC,
        avoidRain=profile.weatherPreferences.avoidRain,
    )


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Travel Planner API",
    version="1.0.0",
    description="Backend for a smart travel planner (users, trips, weather, attractions and events).",
    docs_url="/docs",
    redoc_url="/redoc",
)


@app.on_event("startup")
def on_startup():
    create_db_and_tables()


# ---------------------------------------------------------------------------
# Routers – these give you categories in Swagger UI
# ---------------------------------------------------------------------------

users_router = APIRouter(
    prefix="/users",
    tags=["Users"],
    dependencies=[Depends(require_token)],
)

destinations_router = APIRouter(
    prefix="/destinations",
    tags=["Destinations"],
    dependencies=[Depends(require_token)],
)

trips_router = APIRouter(
    prefix="/trips",
    tags=["Trips"],
    dependencies=[Depends(require_token)],
)

weather_router = APIRouter(
    tags=["Weather"],
    dependencies=[Depends(require_token)],
)

attractions_router = APIRouter(
    tags=["Attractions"],
    dependencies=[Depends(require_token)],
)

events_router = APIRouter(
    tags=["Events"],
    dependencies=[Depends(require_token)],
)

recs_router = APIRouter(
    tags=["Recommendations"],
    dependencies=[Depends(require_token)],
)


# ---------------------------------------------------------------------------
# Root (unprotected)
# ---------------------------------------------------------------------------

@app.get("/", tags=["Root"])
def read_root():
    return {"message": "Travel Planner API is running with SQLite!"}


# ---------------------------------------------------------------------------
# Users endpoints
# ---------------------------------------------------------------------------

@users_router.post("", response_model=User)
def create_user(user_in: UserCreate, session: Session = Depends(get_session)):
    user = User(name=user_in.name, email=user_in.email)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


@users_router.get("", response_model=List[User])
def list_users(session: Session = Depends(get_session)):
    return session.exec(select(User)).all()


@users_router.get("/{user_id}", response_model=User)
def get_user(user_id: int, session: Session = Depends(get_session)):
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@users_router.put("/{user_id}/profile", response_model=UserProfile)
def upsert_profile(user_id: int, profile: UserProfile, session: Session = Depends(get_session)):
    # ensure user exists
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    profile.userId = user_id
    db_obj = session.get(UserProfileDB, user_id)
    db_new = profile_api_to_db(profile)

    if db_obj:
        db_obj.interests_raw = db_new.interests_raw
        db_obj.minTempC = db_new.minTempC
        db_obj.maxTempC = db_new.maxTempC
        db_obj.avoidRain = db_new.avoidRain
    else:
        session.add(db_new)

    session.commit()
    return profile


@users_router.get("/{user_id}/profile", response_model=UserProfile)
def get_profile(user_id: int, session: Session = Depends(get_session)):
    db_obj = session.get(UserProfileDB, user_id)
    if not db_obj:
        raise HTTPException(status_code=404, detail="Profile not found")
    return profile_db_to_api(db_obj)


# ---------------------------------------------------------------------------
# Destinations endpoints
# ---------------------------------------------------------------------------

@destinations_router.post("", response_model=Destination)
def create_destination(dest_in: DestinationCreate, session: Session = Depends(get_session)):
    dest = Destination(**dest_in.dict())
    session.add(dest)
    session.commit()
    session.refresh(dest)
    return dest


@destinations_router.get("", response_model=List[Destination])
def list_destinations(session: Session = Depends(get_session)):
    return session.exec(select(Destination)).all()


@destinations_router.get("/{dest_id}", response_model=Destination)
def get_destination(dest_id: int, session: Session = Depends(get_session)):
    dest = session.get(Destination, dest_id)
    if not dest:
        raise HTTPException(status_code=404, detail="Destination not found")
    return dest


# ---------------------------------------------------------------------------
# Trips endpoints
# ---------------------------------------------------------------------------

@trips_router.post("", response_model=Trip)
def create_trip(trip_in: TripCreate, session: Session = Depends(get_session)):
    # Check foreign keys
    if not session.get(User, trip_in.userId):
        raise HTTPException(status_code=400, detail="User does not exist")
    if not session.get(Destination, trip_in.destinationId):
        raise HTTPException(status_code=400, detail="Destination does not exist")

    trip = Trip(**trip_in.dict())
    session.add(trip)
    session.commit()
    session.refresh(trip)
    return trip


@trips_router.get("", response_model=List[Trip])
def list_trips(session: Session = Depends(get_session)):
    return session.exec(select(Trip)).all()


@trips_router.get("/{trip_id}", response_model=Trip)
def get_trip(trip_id: int, session: Session = Depends(get_session)):
    trip = session.get(Trip, trip_id)
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
    return trip


# ---------------------------------------------------------------------------
# Weather endpoint (OpenWeather)
# ---------------------------------------------------------------------------

@weather_router.get("/weather", response_model=WeatherResponse)
async def get_weather(lat: float, lng: float):
    if not OPENWEATHER_API_KEY:
        raise HTTPException(status_code=500, detail="OPENWEATHER_API_KEY is not configured")

    url = "https://api.openweathermap.org/data/2.5/weather"
    params = {
        "lat": lat,
        "lon": lng,
        "appid": OPENWEATHER_API_KEY,
        "units": "metric",
    }

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(url, params=params)

    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code,
                            detail=f"OpenWeather error: {resp.text}")

    data = resp.json()

    main = data.get("main", {})
    weather_list = data.get("weather") or []
    summary = weather_list[0]["description"] if weather_list else None
    humidity_raw = main.get("humidity")
    humidity_norm = humidity_raw / 100.0 if isinstance(humidity_raw, (int, float)) else None

    current = CurrentWeather(
        temperatureC=main.get("temp"),
        feelsLikeC=main.get("feels_like"),
        humidity=humidity_norm,
        time=datetime.utcfromtimestamp(data.get("dt")).isoformat() + "Z",
        summary=summary,
    )

    return WeatherResponse(
        location={"lat": lat, "lng": lng},
        current=current,
        source="openweather",
    )


# ---------------------------------------------------------------------------
# Attractions endpoint (Geoapify Places)
# ---------------------------------------------------------------------------

@attractions_router.get("/explore/attractions", response_model=ExploreResponse)
async def explore_attractions(
    lat: float,
    lng: float,
    radius_km: float = 3.0,
    categories: str = "tourism.attraction,tourism.sights,leisure.park",
):
    if not GEOAPIFY_API_KEY:
        raise HTTPException(status_code=500, detail="GEOAPIFY_API_KEY is not configured")

    radius_m = int(radius_km * 1000)

    url = "https://api.geoapify.com/v2/places"
    params = {
        "categories": categories,
        "filter": f"circle:{lng},{lat},{radius_m}",
        "limit": 20,
        "apiKey": GEOAPIFY_API_KEY,
    }

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(url, params=params)

    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code,
                            detail=f"Geoapify error: {resp.text}")

    data = resp.json()
    features = data.get("features", [])

    attractions: List[Attraction] = []
    for feature in features:
        props = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}
        coords = geometry.get("coordinates") or [lng, lat]

        cats = props.get("categories")
        if isinstance(cats, list):
            kinds = ",".join(cats)
        else:
            kinds = None

        attractions.append(
            Attraction(
                xid=str(props.get("place_id", "")),
                name=props.get("name") or props.get("address_line1") or "Unknown place",
                kinds=kinds,
                lat=coords[1],
                lng=coords[0],
            )
        )

    return ExploreResponse(
        location={"lat": lat, "lng": lng},
        radiusKm=radius_km,
        attractions=attractions,
    )


# ---------------------------------------------------------------------------
# Events endpoint (Ticketmaster + mock fallback)
# ---------------------------------------------------------------------------

@events_router.get("/events", response_model=EventsResponse)
async def get_events(
    lat: float,
    lng: float,
    radius_km: float = 10.0,
    keyword: Optional[str] = None,
):
    if not TICKETMASTER_API_KEY:
        raise HTTPException(status_code=500, detail="TICKETMASTER_API_KEY is not configured")

    url = "https://app.ticketmaster.com/discovery/v2/events.json"
    params = {
        "apikey": TICKETMASTER_API_KEY,
        "latlong": f"{lat},{lng}",
        "radius": radius_km,
        "unit": "km",
        "size": 20,
    }
    if keyword:
        params["keyword"] = keyword

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(url, params=params)

    # Fallback to mock events if API key is rejected
    if resp.status_code == 401:
        sample_events = [
            Event(
                id="mock1",
                name="Sample Live Music Night",
                url="https://example.com/event/1",
                startDateTime="2025-12-01T20:00:00Z",
                venue="Mock Arena",
            ),
            Event(
                id="mock2",
                name="Sample Theatre Show",
                url="https://example.com/event/2",
                startDateTime="2025-12-02T19:30:00Z",
                venue="Mock Theatre",
            ),
        ]
        return EventsResponse(
            location={"lat": lat, "lng": lng},
            radiusKm=radius_km,
            events=sample_events,
        )

    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code,
                            detail=f"Ticketmaster error: {resp.text}")

    data = resp.json()
    events_block = (data.get("_embedded") or {}).get("events") or []

    events: List[Event] = []
    for e in events_block:
        dates = e.get("dates", {})
        start = (dates.get("start") or {}).get("dateTime")

        venues_block = (e.get("_embedded") or {}).get("venues") or []
        venue_name = venues_block[0].get("name") if venues_block else None

        events.append(
            Event(
                id=e.get("id", ""),
                name=e.get("name", "Unnamed event"),
                url=e.get("url"),
                startDateTime=start,
                venue=venue_name,
            )
        )

    return EventsResponse(
        location={"lat": lat, "lng": lng},
        radiusKm=radius_km,
        events=events,
    )


# ---------------------------------------------------------------------------
# Recommendations endpoint (combines DB + APIs)
# ---------------------------------------------------------------------------

@recs_router.get("/trips/{trip_id}/recommendations", response_model=List[Recommendation])
async def get_recommendations(trip_id: int, session: Session = Depends(get_session)):
    # Load trip, profile, destination from DB
    trip = session.get(Trip, trip_id)
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")

    db_profile = session.get(UserProfileDB, trip.userId)
    if not db_profile:
        raise HTTPException(status_code=404, detail="User profile not found")
    profile = profile_db_to_api(db_profile)

    dest = session.get(Destination, trip.destinationId)
    if not dest:
        raise HTTPException(status_code=404, detail="Destination not found")

    lat = dest.lat
    lng = dest.lng

    current_temp: Optional[float] = None
    raining = False
    attractions: List[Attraction] = []
    events: List[Event] = []

    async with httpx.AsyncClient(timeout=10) as client:
        # Weather
        if OPENWEATHER_API_KEY:
            try:
                w_params = {
                    "lat": lat,
                    "lon": lng,
                    "appid": OPENWEATHER_API_KEY,
                    "units": "metric",
                }
                w_resp = await client.get(
                    "https://api.openweathermap.org/data/2.5/weather",
                    params=w_params,
                )
                if w_resp.status_code == 200:
                    w_data = w_resp.json()
                    main = w_data.get("main", {})
                    weather_list = w_data.get("weather") or []
                    current_temp = main.get("temp")
                    desc = (weather_list[0]["description"]
                            if weather_list else "").lower()
                    raining = "rain" in desc
            except Exception:
                pass

        # Attractions (Geoapify)
        if GEOAPIFY_API_KEY:
            try:
                radius_m = int(3.0 * 1000)
                a_params = {
                    "categories": "tourism.attraction,tourism.sights,leisure.park",
                    "filter": f"circle:{lng},{lat},{radius_m}",
                    "limit": 10,
                    "apiKey": GEOAPIFY_API_KEY,
                }
                a_resp = await client.get(
                    "https://api.geoapify.com/v2/places",
                    params=a_params,
                )
                if a_resp.status_code == 200:
                    a_data = a_resp.json()
                    features = a_data.get("features", [])
                    for feature in features:
                        props = feature.get("properties") or {}
                        geometry = feature.get("geometry") or {}
                        coords = geometry.get("coordinates") or [lng, lat]
                        cats = props.get("categories")
                        if isinstance(cats, list):
                            kinds = ",".join(cats)
                        else:
                            kinds = None

                        attractions.append(
                            Attraction(
                                xid=str(props.get("place_id", "")),
                                name=props.get("name")
                                     or props.get("address_line1")
                                     or "Unknown place",
                                kinds=kinds,
                                lat=coords[1],
                                lng=coords[0],
                            )
                        )
            except Exception:
                pass

        # Events (Ticketmaster + mock fallback)
        if TICKETMASTER_API_KEY:
            try:
                e_params = {
                    "apikey": TICKETMASTER_API_KEY,
                    "latlong": f"{lat},{lng}",
                    "radius": 10.0,
                    "unit": "km",
                    "size": 10,
                }
                e_resp = await client.get(
                    "https://app.ticketmaster.com/discovery/v2/events.json",
                    params=e_params,
                )
                if e_resp.status_code == 401:
                    events = [
                        Event(
                            id="mock1",
                            name="Sample Live Music Night",
                            url="https://example.com/event/1",
                            startDateTime="2025-12-01T20:00:00Z",
                            venue="Mock Arena",
                        ),
                        Event(
                            id="mock2",
                            name="Sample Theatre Show",
                            url="https://example.com/event/2",
                            startDateTime="2025-12-02T19:30:00Z",
                            venue="Mock Theatre",
                        ),
                    ]
                elif e_resp.status_code == 200:
                    e_data = e_resp.json()
                    events_block = (e_data.get("_embedded") or {}).get("events") or []
                    for e in events_block:
                        dates = e.get("dates", {})
                        start = (dates.get("start") or {}).get("dateTime")
                        venues_block = (e.get("_embedded") or {}).get("venues") or []
                        venue_name = venues_block[0].get("name") if venues_block else None
                        events.append(
                            Event(
                                id=e.get("id", ""),
                                name=e.get("name", "Unnamed event"),
                                url=e.get("url"),
                                startDateTime=start,
                                venue=venue_name,
                            )
                        )
            except Exception:
                pass

    # --- Build recommendations ---
    recs: List[Recommendation] = []

    if current_temp is not None:
        if raining or (
            profile.weatherPreferences.minTempC is not None
            and current_temp < profile.weatherPreferences.minTempC
        ):
            recs.append(
                Recommendation(
                    title="Indoor activities recommended",
                    type="indoor",
                    reason=f"It is around {current_temp:.1f}°C and possibly rainy in {dest.city}.",
                )
            )
        else:
            recs.append(
                Recommendation(
                    title=f"Explore {dest.city} outdoors",
                    type="outdoor",
                    reason=f"Weather (~{current_temp:.1f}°C) looks good for walks and sightseeing.",
                )
            )

    if attractions:
        top_attr = attractions[0]
        recs.append(
            Recommendation(
                title=f"Visit {top_attr.name}",
                type="outdoor",
                reason=f"A nearby attraction in {dest.city} (via Geoapify Places).",
            )
        )

    if events:
        top_event = events[0]
        recs.append(
            Recommendation(
                title=f"Go to: {top_event.name}",
                type="indoor",
                reason=f"Event at {top_event.venue or 'local venue'} (from Ticketmaster / mock data).",
                suggestedTime=top_event.startDateTime,
            )
        )

    if "live-music" in profile.interests:
        recs.append(
            Recommendation(
                title="Look for live music bars",
                type="indoor",
                reason="Matches your interest: live-music.",
            )
        )

    if "coffee" in profile.interests:
        recs.append(
            Recommendation(
                title="Visit a specialty coffee shop",
                type="indoor",
                reason="Matches your interest: coffee.",
            )
        )

    return recs



app.include_router(users_router)
app.include_router(destinations_router)
app.include_router(trips_router)
app.include_router(weather_router)
app.include_router(attractions_router)
app.include_router(events_router)
app.include_router(recs_router)
