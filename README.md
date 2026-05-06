# InPost Route Optimizer

A small Streamlit application that helps a courier plan a delivery route between
InPost parcel lockers in a chosen city, using real data from the public InPost
points API and free OSRM driving directions.

**Demo:** [https://youtu.be/YQn1_pj9oA8](https://youtu.be/YQn1_pj9oA8)

---

## Running it

Requires Python 3.10+ and an internet connection.

```bash
pip install -r requirements.txt
streamlit run app.py
```

---


### What the data actually gives you

The `/v1/points` endpoint returns, per locker:

- a name, coordinates, structured address, operational status, free-text
  location description.

Filtering is supported by `city`, `status`, with `page` / `per_page` pagination.

That is all real, stable, contractual data. No live capacity, no parcel-level
information, no analytics, no pricing.

### Ideas I considered and rejected

| Idea | Why I dropped it |
|---|---|
| Analytics dashboard | No historical data in the API; I would be inventing it. I did briefly consider mapping coverage gaps for new locker placements, but I suspect that's an obvious pick many candidates would make.|
| Locker availability monitor | The public API does not expose live capacity.  |
| Locker recommender ("find me the closest one") | Reduces to a one-line distance calculation. Google Maps already does this. |


### What I picked

> A courier has a list of lockers to visit today. They need a fast way to pick
> the lockers from a city, plan the driving order, and hand the resulting route
> to their phone navigation.

This problem is small, concrete, and uses exactly the fields the API actually
returns. It also has a natural seam where a second free service (OSRM) can do
the routing without inventing infrastructure.

---

## How it works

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

---

## Stack and decisions

| Choice | Reason |
|---|---|
| **Python + Streamlit** | The deliverable is a focused tool one person uses, not a SaaS product. Streamlit gives a real reactive UI in one file with no separate frontend, no build step, no auth scaffolding. The right tool for the scope. |
| **Folium + streamlit-folium** | Folium is mature, renders OpenStreetMap tiles for free, and supports the click events I need. `streamlit-folium` bridges marker and map clicks back into Streamlit's reactive model. |
| **OSRM public demo server** | Free, no API key, returns polyline-encoded geometry that Folium renders directly. Sufficient for a demo; production would need self-hosting or a paid provider with an SLA. |
| **`polyline` package** | The standard Python implementation of Google's polyline algorithm. |
| **`requests`** | Boring and reliable. No async; the use case does not need it. |
| **`@st.cache_data(ttl=3600)`** | Respects the InPost API. Streamlit's cache does not store exceptions, so transient API failures do not poison it. |

---

## Project structure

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

The split follows a single rule: **separate what you can test in isolation
from what you cannot.** `services.py` is pure Python — given a URL and inputs
it returns parsed data or raises a typed exception. The helpers are pure
functions over plain dicts. Both can be tested with vanilla `pytest`.
`app.py` is tightly coupled to Streamlit and would only be testable through
end-to-end browser automation, which is out of scope.

I considered keeping everything in one file. At ~550 lines it would still be
readable. I split it because (a) the API layer becomes trivially testable, and
(b) the error model becomes explicit — typed exceptions in `services.py`,
translated to UI messages in `app.py`. I did not split further; three
top-level Python files for a tool of this scope is the right amount of
structure.

---

## Error handling

Errors are split between layers:

- **`services.py`** raises typed exceptions: `APITimeout`, `APIConnectionError`,
  `APIHttpError`, `APIInvalidResponse`, all subclassing `APIError`. Each
  carries a UI-friendly message.
- **`app.py`** catches them and renders `st.error` / `st.warning`.

This separation keeps the service functions pure and testable, and the UI
gets one consistent place to translate errors. The app stays usable after any
failure — there is no global crash path.

---

