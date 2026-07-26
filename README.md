# London Bike Trains

An opinionated map of London rail services where you can take a **full-size bicycle off-peak without reserving a cycle space in advance**.

The map is positive-only: unavailable deep-level Tube sections, trams, reservation-only services and other no-bike routes are omitted rather than shown as background noise.

## Run locally

The site has no build step. Serve the directory with any static file server:

```sh
python3 -m http.server 8000
```

Then open <http://localhost:8000>.

## Refresh the network data

Route geometry and station locations are a checked-in snapshot built from the [TfL Unified API](https://api.tfl.gov.uk). The allow-list and links to the official operator cycle policies live in [`scripts/build_network.py`](scripts/build_network.py).

```sh
python3 scripts/build_network.py
```

Review policy changes before rebuilding: fresh route data does not guarantee that an operator's bike policy is unchanged.

## Inclusion rule

A line or service is shown only when:

1. a standard non-folding bicycle is permitted during the operator's off-peak period;
2. no advance cycle reservation is required; and
3. it provides a useful journey within the London map extent.

Bike spaces remain subject to availability and staff instructions. Rail replacement buses generally do not carry full-size bikes.

## Data and attribution

- Rail geometry and station locations: Transport for London, licensed under the [Open Government Licence](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)
- Basemap: © OpenStreetMap contributors, © CARTO
- Cycle rules: linked official TfL and train operator policies
