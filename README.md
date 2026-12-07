# Damietta Hospital Spatial Equity & Accessibility GIS

Spatial equity and healthcare accessibility analysis across **Damietta Governorate, Egypt** (7 administrative centers, 15 hospitals, and 23 residential zones), combining **QGIS Desktop (`PyQGIS`)** geoprocessing with an interactive **Web GIS Dashboard**.

## Project Structure

- `qgis_damietta_analysis.py` — PyQGIS script for QGIS Desktop (`EPSG:32636` reprojection, `native:clip`, `2 km` & `5 km` `native:buffer`, `qgis:distancetonearesthub`, `native:joinattributesbylocation`, underserved zone extraction, symbology, and `EPSG:4326` GeoJSON export).
- `data/` — Exported GeoJSON layers (`damietta_districts.geojson`, `hospitals.geojson`, `buffer_2km.geojson`, `buffer_5km.geojson`, `underserved_areas.geojson`).
- `index.html`, `styles.css`, `app.js` — Interactive Web GIS Dashboard built with **Leaflet.js**, **Tailwind CSS**, and **Chart.js**.
- `docs/` — Project documentation in Arabic (`Damietta_GIS_Study_Guide_AR.pdf`) and English (`Damietta_Hospital_Spatial_Equity_Report_EN.pdf`).

## Running Locally

1. Start a local HTTP server in the project directory:
   ```bash
   python -m http.server 8000
   ```
2. Open `http://localhost:8000` in your browser.
