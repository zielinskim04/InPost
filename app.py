"""
InPost Route Optimizer - Streamlit UI layer.

This module is responsible for:
  - Streamlit reactive UI (sidebar, map, click handling, session state).
  - Caching the InPost API call (Streamlit-specific concern, hence here).
  - Translating service-layer exceptions into user-facing messages.

The actual HTTP integration lives in `services.py`, and the pure data helpers
live in `helpers.py`. See README for the rationale.
"""

from __future__ import annotations

from typing import Optional

import folium
import polyline
import streamlit as st
from streamlit_folium import st_folium

import services
from helpers import build_google_maps_url, get_address, get_description


# ==================== CONFIGURATION ====================

DEFAULT_START = (52.2297, 21.0122)  # Warsaw, central
DEFAULT_CITY = "Warszawa"

MAP_HEIGHT = 620
COORD_TOLERANCE = 1e-4  # how close a click must be to a marker to count

MODE_STOPS = "Dodawanie przystanków (klik w marker)"
MODE_START = "Ustawianie punktu startowego (klik w dowolne miejsce)"


# ==================== CACHED API WRAPPERS ====================


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_paczkomaty_cached(city: str) -> list[dict]:
    """
    Cached wrapper around `services.fetch_paczkomaty`.

    Streamlit's `cache_data` does not cache exceptions, so transient API
    failures will not poison the cache; they re-raise on every call until the
    upstream recovers. Successful responses live for one hour.
    """
    return services.fetch_paczkomaty(city)


# ==================== SESSION STATE ====================


def init_session_state() -> None:
    """Initialize st.session_state with sensible defaults."""
    defaults = {
        "stops": [],
        "paczkomaty": [],
        "route_geometry": None,
        "route_info": None,
        "start_location": DEFAULT_START,
        "last_marker_click": None,
        "last_map_click": None,
        "current_city": DEFAULT_CITY,
        "map_mode": MODE_STOPS,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


# ==================== UI: SIDEBAR ====================


def render_sidebar() -> None:
    """Render the entire sidebar (config + state + actions)."""
    with st.sidebar:
        st.header("Konfiguracja")

        # ---------- City search ----------
        st.subheader("Wyszukaj miasto")
        city = st.text_input(
            "Nazwa miasta",
            value=st.session_state.current_city,
            help="Wpisz nazwę miasta po polsku, np. „Warszawa”.",
        )

        col_a, col_b = st.columns([3, 1])
        with col_a:
            search_clicked = st.button(
                "Pobierz Paczkomaty",
                use_container_width=True,
                type="secondary",
            )
        with col_b:
            if st.button("Reset", help="Wyczyść cache", use_container_width=True):
                fetch_paczkomaty_cached.clear()
                st.toast("Cache wyczyszczony")

        if search_clicked and city.strip():
            with st.spinner(f"Pobieranie punktów dla: {city}…"):
                points: list[dict] = []
                try:
                    points = fetch_paczkomaty_cached(city.strip())
                except services.APIError as exc:
                    st.error(str(exc))
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Nieoczekiwany błąd: {exc}")

                st.session_state.paczkomaty = points
                st.session_state.current_city = city.strip()
                st.session_state.stops = []
                st.session_state.route_geometry = None
                st.session_state.route_info = None
                st.session_state.last_marker_click = None
                st.session_state.last_map_click = None

                if points:
                    st.success(f"Znaleziono {len(points)} punktów.")
                elif not points and city.strip():
                    st.warning("Brak punktów do pokazania.")
            st.rerun()

        st.divider()

        # ---------- Map mode ----------
        st.subheader("Tryb pracy mapy")
        st.radio(
            label="Co robi kliknięcie w mapę?",
            options=[MODE_STOPS, MODE_START],
            key="map_mode",
            label_visibility="collapsed",
            help=(
                "W trybie „Dodawanie przystanków” liczą się tylko kliknięcia "
                "w markery Paczkomatów. W trybie „Ustawianie punktu startowego” "
                "kliknięcie w dowolne miejsce mapy ustawia start."
            ),
        )

        st.divider()

        # ---------- Start location ----------
        st.subheader("Punkt startowy")
        s_lat, s_lon = st.session_state.start_location
        st.code(f"{s_lat:.5f}, {s_lon:.5f}", language="text")
        st.caption(
            "Aby zmienić punkt startowy, przełącz tryb mapy na "
            "„Ustawianie punktu startowego” i kliknij w wybrane miejsce."
        )
        if st.button("Resetuj punkt startowy", use_container_width=True):
            st.session_state.start_location = DEFAULT_START
            st.session_state.route_geometry = None
            st.session_state.route_info = None
            st.rerun()

        st.divider()

        # ---------- Stops list ----------
        st.subheader(f"Lista przystanków ({len(st.session_state.stops)})")

        if st.session_state.stops:
            for i, stop in enumerate(st.session_state.stops):
                with st.container(border=True):
                    cc1, cc2 = st.columns([6, 1])
                    with cc1:
                        st.markdown(f"**{i + 1}. {stop['name']}**")
                        if stop.get("address"):
                            st.caption(stop["address"])
                    with cc2:
                        if st.button(
                            "Usuń",
                            key=f"del_{i}_{stop['name']}",
                            help="Usuń z listy",
                        ):
                            st.session_state.stops.pop(i)
                            st.session_state.route_geometry = None
                            st.session_state.route_info = None
                            st.rerun()

            if st.button("Wyczyść listę", use_container_width=True):
                st.session_state.stops = []
                st.session_state.route_geometry = None
                st.session_state.route_info = None
                st.rerun()
        else:
            st.info("Kliknij marker na mapie, aby dodać przystanek.")

        st.divider()

        # ---------- Route calculation ----------
        if st.button(
            "Optymalizuj i wyznacz trasę",
            disabled=len(st.session_state.stops) < 1,
            type="primary",
            use_container_width=True,
        ):
            with st.spinner("Wyznaczanie trasy przez OSRM…"):
                coords: list[tuple[float, float]] = [st.session_state.start_location]
                coords.extend((s["lat"], s["lon"]) for s in st.session_state.stops)

                try:
                    route = services.fetch_osrm_route(coords)
                    st.session_state.route_geometry = polyline.decode(route["geometry"])
                    st.session_state.route_info = {
                        "distance_km": route["distance"] / 1000.0,
                        "duration_min": route["duration"] / 60.0,
                        "stops_count": len(coords),
                    }
                    st.success("Trasa wyznaczona.")
                except services.APIError as exc:
                    st.error(str(exc))
                    st.session_state.route_geometry = None
                    st.session_state.route_info = None
                except ValueError as exc:
                    st.warning(str(exc))
                    st.session_state.route_geometry = None
                    st.session_state.route_info = None
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Nieoczekiwany błąd przy wyznaczaniu trasy: {exc}")
                    st.session_state.route_geometry = None
                    st.session_state.route_info = None
            st.rerun()

        # ---------- Route summary ----------
        if st.session_state.route_info:
            st.divider()
            st.subheader("Informacje o trasie")
            mc1, mc2 = st.columns(2)
            with mc1:
                st.metric(
                    "Dystans",
                    f"{st.session_state.route_info['distance_km']:.1f} km",
                )
            with mc2:
                st.metric(
                    "Czas jazdy",
                    f"{st.session_state.route_info['duration_min']:.0f} min",
                )

            coords = [st.session_state.start_location]
            coords.extend((s["lat"], s["lon"]) for s in st.session_state.stops)
            gmaps_url = build_google_maps_url(coords)

            st.markdown(
                f"""
                <a href="{gmaps_url}" target="_blank" style="text-decoration:none;">
                  <div style="
                      background-color:#4285F4;
                      color:white;
                      padding:10px 16px;
                      border-radius:6px;
                      text-align:center;
                      font-weight:600;
                      cursor:pointer;
                      margin-top:8px;">
                      Otwórz w Google Maps
                  </div>
                </a>
                """,
                unsafe_allow_html=True,
            )

            with st.expander("Pokaż surowy link"):
                st.code(gmaps_url, language="text")


# ==================== UI: MAP ====================


def build_map() -> folium.Map:
    """
    Build the Folium map with start, locker markers and (if any) the route.

    When a route is active, only the start and the selected (blue) lockers
    are rendered. Other markers are hidden so they do not cover the route line.
    """
    paczkomaty = st.session_state.paczkomaty
    route_active = st.session_state.route_geometry is not None

    if paczkomaty:
        lats = [
            p["location"]["latitude"]
            for p in paczkomaty
            if isinstance(p.get("location"), dict)
        ]
        lons = [
            p["location"]["longitude"]
            for p in paczkomaty
            if isinstance(p.get("location"), dict)
        ]
        if lats and lons:
            center = [sum(lats) / len(lats), sum(lons) / len(lons)]
            zoom = 12
        else:
            center = [52.0, 19.0]
            zoom = 6
    else:
        center = [52.0, 19.0]
        zoom = 6

    fmap = folium.Map(location=center, zoom_start=zoom, tiles="OpenStreetMap")

    # Start marker (always visible)
    folium.Marker(
        location=list(st.session_state.start_location),
        popup="<b>Punkt startowy</b>",
        tooltip="Punkt startowy",
        icon=folium.Icon(color="green", icon="play", prefix="fa"),
    ).add_to(fmap)

    # Locker markers
    selected_keys = {(s["lat"], s["lon"]) for s in st.session_state.stops}
    for point in paczkomaty:
        loc = point.get("location")
        if not isinstance(loc, dict):
            continue
        try:
            lat_p = float(loc["latitude"])
            lon_p = float(loc["longitude"])
        except (KeyError, TypeError, ValueError):
            continue

        is_selected = (lat_p, lon_p) in selected_keys

        # When a route is drawn, hide non-selected lockers so the route line
        # is clearly visible (this is the courier's primary concern at this
        # point; full locker browsing is for the planning phase).
        if route_active and not is_selected:
            continue

        name = point.get("name", "—")
        address = get_address(point)
        description = get_description(point)

        popup_html = (
            f"<div style='min-width:220px'>"
            f"<b>{name}</b><br>"
            f"{f'<small>{address}</small><br>' if address else ''}"
            f"{f'<small>{description}</small>' if description else ''}"
            f"</div>"
        )

        folium.Marker(
            location=[lat_p, lon_p],
            popup=folium.Popup(popup_html, max_width=320),
            tooltip=f"{'[wybrany] ' if is_selected else ''}{name}",
            icon=folium.Icon(
                color="blue" if is_selected else "red",
                icon="check" if is_selected else "inbox",
                prefix="fa",
            ),
        ).add_to(fmap)

    # Route polyline
    if st.session_state.route_geometry:
        folium.PolyLine(
            locations=st.session_state.route_geometry,
            color="blue",
            weight=5,
            opacity=0.8,
            tooltip="Wyznaczona trasa",
        ).add_to(fmap)

        lats_r = [p[0] for p in st.session_state.route_geometry]
        lons_r = [p[1] for p in st.session_state.route_geometry]
        fmap.fit_bounds(
            [[min(lats_r), min(lons_r)], [max(lats_r), max(lons_r)]],
            padding=(30, 30),
        )

    return fmap


# ==================== UI: CLICK HANDLING ====================


def handle_clicks(map_data: Optional[dict]) -> None:
    """Route map clicks based on the current map mode."""
    if not map_data:
        return

    if st.session_state.map_mode == MODE_START:
        _handle_start_click(map_data.get("last_clicked"))
    else:
        _handle_marker_click(map_data.get("last_object_clicked"))


def _handle_start_click(clicked: Optional[dict]) -> None:
    """In 'set start' mode any click on the map updates the starting point."""
    if not clicked:
        return
    lat_c = clicked.get("lat")
    lon_c = clicked.get("lng")
    if lat_c is None or lon_c is None:
        return

    click_key = (round(lat_c, 6), round(lon_c, 6))
    if st.session_state.last_map_click == click_key:
        return
    st.session_state.last_map_click = click_key

    st.session_state.start_location = (lat_c, lon_c)
    st.session_state.route_geometry = None
    st.session_state.route_info = None
    st.toast(f"Ustawiono start: {lat_c:.5f}, {lon_c:.5f}")
    st.rerun()


def _handle_marker_click(clicked: Optional[dict]) -> None:
    """In 'add stops' mode only marker clicks count, and they add to the list."""
    if not clicked:
        return
    lat_c = clicked.get("lat")
    lon_c = clicked.get("lng")
    if lat_c is None or lon_c is None:
        return

    click_key = (round(lat_c, 6), round(lon_c, 6))
    if st.session_state.last_marker_click == click_key:
        return
    st.session_state.last_marker_click = click_key

    # Skip the start marker
    s_lat, s_lon = st.session_state.start_location
    if abs(s_lat - lat_c) < COORD_TOLERANCE and abs(s_lon - lon_c) < COORD_TOLERANCE:
        st.toast("To jest punkt startowy, nie można go dodać jako przystanek.")
        return

    # Find the matching locker
    for point in st.session_state.paczkomaty:
        loc = point.get("location")
        if not isinstance(loc, dict):
            continue
        try:
            p_lat = float(loc["latitude"])
            p_lon = float(loc["longitude"])
        except (KeyError, TypeError, ValueError):
            continue

        if (
            abs(p_lat - lat_c) < COORD_TOLERANCE
            and abs(p_lon - lon_c) < COORD_TOLERANCE
        ):
            existing = {(s["lat"], s["lon"]) for s in st.session_state.stops}
            if (p_lat, p_lon) in existing:
                st.toast(f"{point.get('name', 'Punkt')} jest już na liście.")
                return

            st.session_state.stops.append({
                "name": point.get("name", "—"),
                "lat": p_lat,
                "lon": p_lon,
                "address": get_address(point),
            })
            st.session_state.route_geometry = None
            st.session_state.route_info = None
            st.toast(f"Dodano: {point.get('name', 'Punkt')}.")
            st.rerun()
            return


# ==================== ENTRY POINT ====================


def main() -> None:
    st.set_page_config(
        page_title="InPost Route Optimizer",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    init_session_state()

    st.title("InPost Route Optimizer")
    st.caption(
        "Wpisz miasto i pobierz Paczkomaty. Klikaj markery, aby dodawać "
        "przystanki. Punkt startowy ustawisz, przełączając tryb mapy "
        "i klikając w wybrane miejsce. Po wyznaczeniu trasy mapa "
        "ukrywa niewybrane Paczkomaty, by linia trasy była dobrze widoczna."
    )

    render_sidebar()

    fmap = build_map()
    map_data = st_folium(
        fmap,
        width=None,
        height=MAP_HEIGHT,
        returned_objects=["last_object_clicked", "last_clicked"],
        key="main_map",
    )

    handle_clicks(map_data)

    if not st.session_state.paczkomaty:
        st.info(
            "Wpisz nazwę miasta w pasku bocznym i kliknij "
            "„Pobierz Paczkomaty”, aby rozpocząć."
        )


if __name__ == "__main__":
    main()
