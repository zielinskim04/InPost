# InPost Route Optimizer

## Author

- **Name:** [Miłosz Zieliński]
- **Email:** [zielim303@onet.pl]

## Overview

A small Streamlit app that helps a courier plan a delivery route between
InPost parcel lockers in a chosen city. It fetches operating lockers from the
public InPost points API, lets the user pick stops by clicking the map,
calculates a driving route via OSRM, and exports it to Google Maps.

## Demo & Description

**Demo video:** [https://youtu.be/YQn1_pj9oA8](https://youtu.be/YQn1_pj9oA8)

### Problem definition

The brief was intentionally vague — *do something meaningful with the InPost
API*. The interesting part of the task was therefore not the code but
choosing what to build. I started by exploring the API and asking what the
data could honestly support.

The `/v1/points` endpoint returns, per locker: name, coordinates, structured
address, operational status, and free-text location description. Filtering is
supported by `city`, `status`, with `page` / `per_page` pagination. That is
real, contractual data — no live capacity, no parcel-level info, no analytics,
no pricing.

Ideas I considered and rejected:

| Idea | Why I dropped it |
|---|---|
| Analytics dashboard | No historical data in the API; I would be inventing it. I did briefly consider mapping coverage gaps for new locker placements, but I suspect that's an obvious pick many candidates would make. |
| Locker availability monitor | The public API does not expose live capacity. |
| Locker recommender ("find me the closest one") | Reduces to a one-line distance calculation. Google Maps already does this. |

What I picked:

> A courier has a list of lockers to visit today. They need a fast way to pick
> the lockers from a city, plan the driving order, and hand the resulting route
> to their phone navigation.

This problem is small, concrete, and uses exactly the fields the API actually
returns. It also has a natural seam where a second free service (OSRM) can do
the routing without inventing infrastructure.

### How the app works

1. Type a city name and press **Pobierz Paczkomaty**. The app fetches all
   *operating* lockers from the InPost API, caches them for an hour, and
   renders them as red markers on a Folium map.
2. Click any marker to add it to the stop list. Selected lockers turn blue.
3. Switch the map into **"Ustawianie punktu startowego"** mode and click
   anywhere on the map to set the starting point.
4. Press **Optymalizuj i wyznacz trasę**. The app calls public OSRM, decodes
   the returned polyline geometry, draws it as a blue PolyLine, and fits the
   viewport to the route. **Once a route is drawn, non-selected lockers are
   hidden** so the route line stays visible.
5. Press **Otwórz w Google Maps** to hand the route to phone navigation.

Distance and driving time appear next to the export button.

### Architecture

```
.
├── app.py                  # Streamlit UI: sidebar, map, click handling, session state
├── services.py             # HTTP integration: InPost + OSRM (no UI imports, raises typed errors)
├── helpers.py              # Pure helpers (URL building, field extraction)
├── tests/
│   └── test_helpers.py     # Unit tests for the pure helpers (19 cases)
├── conftest.py             # Pytest root marker — adds project root to sys.path
├── requirements.txt
└── README.md
```

The split follows a single rule: **separate what can be tested in isolation
from what cannot.** `services.py` is pure Python — given a URL and inputs it
returns parsed data or raises a typed exception (`APITimeout`,
`APIConnectionError`, `APIHttpError`, `APIInvalidResponse`, all subclassing
`APIError`). The helpers are pure functions over plain dicts. Both are
unit-tested with vanilla `pytest`. `app.py` is tightly coupled to Streamlit
and catches the typed exceptions to render `st.error` / `st.warning`. This
keeps the UI as the single place that translates errors into messages.

I considered keeping everything in one file (~550 lines, still readable). I
split because (a) the API layer becomes trivially testable, and (b) the error
model becomes explicit. I did not split further — three top-level Python
files is the right amount of structure for this scope.

## Technologies

| Choice | Reason |
|---|---|
| **Python 3.10+** | Modern type hint syntax (`list[dict]`, `tuple[float, float]`) without `Optional[...]` everywhere. |
| **Streamlit** | Reactive UI in one file, no separate frontend, no build step. The right tool for a focused single-user tool, not a SaaS product. |
| **Folium + streamlit-folium** | Folium is a mature Leaflet wrapper with free OpenStreetMap tiles. `streamlit-folium` bridges marker and map clicks back into Streamlit's reactive model. |
| **OSRM public demo server** | Free, no API key, returns polyline-encoded geometry that Folium renders directly. Sufficient for a demo; production would need self-hosting or a paid provider with an SLA. |
| **`polyline`** | Standard Python implementation of Google's polyline algorithm. One function call, predictable output. |
| **`requests`** | Boring and reliable. No async; the use case does not need it. |
| **`pytest`** | Standard test runner. |
| **`@st.cache_data(ttl=3600)`** | Respects the InPost API. Streamlit's cache does not store exceptions, so transient API failures do not poison it. |

## How to run

### Prerequisites

- Python 3.10 or newer
- An internet connection (the app calls public InPost and OSRM APIs)

### Build & run

```bash
git clone https://github.com/zielinskim04/InPost.git
cd https://github.com/zielinskim04/InPost.git
pip install -r requirements.txt
streamlit run app.py
```

The app opens at `http://localhost:8501`.

## What I would do with more time

In priority order:

1. **`tests/test_services.py` with mocked HTTP** (using `responses` or
   `requests-mock`) — the API layer is already structured to make this
   straightforward. This is the most obvious next step and the cheapest win.
2. **List of lockers** - instead choosing lockers on map I could add an option to upload a list of lockers. Somehow to automate the process of choosing lockers.
3. **Richer locker filtering** — 24/7 access, parcel size, accessibility.
   The data is in the API, just not exposed in the UI yet.
4. **Mobile app** - I do not have an experience with mobile apps, but that is someting I would definitely try to develop.

## AI usage

Yes — I used Claude as a pair programmer throughout. It helped with:

- Initial scaffolding of `app.py` (Streamlit + Folium + the click handling
  for `st_folium`, which has a few non-obvious quirks around
  `last_clicked` vs `last_object_clicked`).
- Refactoring the single-file prototype into `services.py` / `helpers.py` /
  `tests/`, including the typed-exception design.
- Writing the unit-test cases (I reviewed each assertion and added edge
  cases I cared about).
- Drafts of this README, which I edited for tone, structure, and accuracy.

I verified everything by running it: every refactor was followed by `pytest`
and a manual smoke test in the browser. Suggestions that did not match what I
wanted (over-abstracted layers, extra files, features outside the scope) were
rejected. The product decisions — what to build, what to scope out, what to
leave were mine.

## Anything else?

The UI is in Polish (the user is a Polish courier) and this README is in
English (the readers are reviewers). I think that is the right split for the
audience and worth flagging explicitly so the language switch in the
screenshots / demo video is not a surprise.
