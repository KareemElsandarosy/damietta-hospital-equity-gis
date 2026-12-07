"""
Phase 1: Spatial Equity & Accessibility Analysis of Hospitals in Damietta Governorate, Egypt
Run this script inside QGIS Desktop -> Python Console (Show Editor -> Run Script).

Workflow:
1. Add OpenStreetMap XYZ basemap to QGIS canvas.
2. Build accurate Damietta Governorate administrative centers (including New Damietta),
   verified hospital locations, and residential zones.
3. Reproject all layers to WGS 84 / UTM zone 36N (EPSG:32636).
4. Clip hospitals and residential areas to Damietta Governorate boundary (native:clip).
5. Create 2 km and 5 km hospital coverage buffers (native:buffer).
6. Calculate nearest-neighbor distance from residential centroids to nearest hospital.
7. Spatial join hospital counts & buffer coverage to districts and residential zones.
8. Identify & flag underserved residential areas outside the 5 km buffer.
9. Apply distinct QGIS symbology + zoom canvas to Damietta.
10. Export processed layers as EPSG:4326 GeoJSON files into ./data/.
"""

import os

from qgis.PyQt.QtCore import QVariant
from qgis.PyQt.QtGui import QColor
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsField,
    QgsGeometry,
    QgsGraduatedSymbolRenderer,
    QgsMarkerSymbol,
    QgsPalLayerSettings,
    QgsPointXY,
    QgsProject,
    QgsRasterLayer,
    QgsRendererRange,
    QgsSimpleMarkerSymbolLayer,
    QgsSingleSymbolRenderer,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorFileWriter,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
    QgsFillSymbol,
)
from qgis.utils import iface
import processing

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
PROJECT_DIR = r"D:\FCAI\4- Fourth year\1- First term\GIS\GIS Project 2"
DATA_DIR = os.path.join(PROJECT_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

CRS_WGS84 = QgsCoordinateReferenceSystem("EPSG:4326")
CRS_UTM36N = QgsCoordinateReferenceSystem("EPSG:32636")


# ---------------------------------------------------------------------------
# Data Builders (Aligned with Real OpenStreetMap Coordinates in Damietta)
# ---------------------------------------------------------------------------
def build_damietta_districts_layer():
    """Create polygon layer for Damietta Governorate centers (aligned with OSM)."""
    layer = QgsVectorLayer("Polygon?crs=EPSG:4326", "raw_damietta_districts", "memory")
    pr = layer.dataProvider()
    pr.addAttributes([
        QgsField("district_id", QVariant.String),
        QgsField("district_name", QVariant.String),
        QgsField("district_ar", QVariant.String),
        QgsField("population", QVariant.Int),
    ])
    layer.updateFields()

    # Contiguous polygons aligned to real city/markaz coordinates on OSM (lon, lat)
    districts = [
        (
            "DMT-01",
            "Damietta City",
            "دمياط",
            495000,
            [
                (31.76, 31.48), (31.89, 31.48), (31.92, 31.40),
                (31.87, 31.35), (31.77, 31.36), (31.76, 31.48),
            ],
        ),
        (
            "DMT-02",
            "Ras El-Bar",
            "رأس البر",
            58000,
            [
                (31.80, 31.54), (31.87, 31.54), (31.89, 31.48),
                (31.79, 31.48), (31.80, 31.54),
            ],
        ),
        (
            "DMT-03",
            "New Damietta",
            "دمياط الجديدة",
            185000,
            [
                (31.61, 31.47), (31.73, 31.47), (31.74, 31.40),
                (31.62, 31.40), (31.61, 31.47),
            ],
        ),
        (
            "DMT-04",
            "Kafr El-Battikh",
            "كفر البطيخ",
            145000,
            [
                (31.73, 31.47), (31.76, 31.48), (31.77, 31.36),
                (31.78, 31.31), (31.73, 31.31), (31.72, 31.40), (31.73, 31.47),
            ],
        ),
        (
            "DMT-05",
            "Kafr Saad",
            "كفر سعد",
            365000,
            [
                (31.52, 31.43), (31.62, 31.40), (31.74, 31.40),
                (31.72, 31.34), (31.65, 31.27), (31.53, 31.28), (31.52, 31.43),
            ],
        ),
        (
            "DMT-06",
            "Faraskour",
            "فارسكور",
            285000,
            [
                (31.65, 31.27), (31.72, 31.34), (31.73, 31.31),
                (31.78, 31.31), (31.77, 31.36), (31.87, 31.35), (31.83, 31.22),
                (31.68, 31.23), (31.65, 31.27),
            ],
        ),
        (
            "DMT-07",
            "Zarqa",
            "الزرقا",
            175000,
            [
                (31.55, 31.28), (31.65, 31.27), (31.68, 31.23),
                (31.83, 31.22), (31.78, 31.14), (31.57, 31.15), (31.55, 31.28),
            ],
        ),
    ]

    feats = []
    for d_id, name_en, name_ar, pop, coords in districts:
        feat = QgsFeature(layer.fields())
        ring = [QgsPointXY(lon, lat) for lon, lat in coords]
        feat.setGeometry(QgsGeometry.fromPolygonXY([ring]))
        feat.setAttributes([d_id, name_en, name_ar, pop])
        feats.append(feat)
    pr.addFeatures(feats)
    layer.updateExtents()
    return layer


def build_hospitals_layer():
    """Create point layer of verified hospitals in Damietta Governorate (User List)."""
    layer = QgsVectorLayer("Point?crs=EPSG:4326", "raw_hospitals", "memory")
    pr = layer.dataProvider()
    pr.addAttributes([
        QgsField("hosp_id", QVariant.String),
        QgsField("name", QVariant.String),
        QgsField("name_ar", QVariant.String),
        QgsField("type", QVariant.String),
        QgsField("source", QVariant.String),
    ])
    layer.updateFields()

    # Verified real-world coordinates (lon, lat) matching OpenStreetMap
    records = [
        # 1. Damietta City (7)
        ("H01", "Damietta General Hospital", "مستشفى دمياط العام", "General", 31.8132, 31.4175),
        ("H02", "El-Helal Health Insurance Hospital", "مستشفى الهلال للتأمين الصحي", "Insurance", 31.8155, 31.4148),
        ("H03", "Damietta Fever Hospital", "مستشفى الحميات", "Specialized", 31.8215, 31.4192),
        ("H04", "Damietta Chest Hospital", "مستشفى الصدر", "Specialized", 31.8190, 31.4165),
        ("H05", "Damietta Endemic Diseases Hospital", "مستشفى المتوطنة", "Specialized", 31.8202, 31.4178),
        ("H06", "Damietta Dermatology Hospital", "مستشفى الأمراض الجلدية", "Specialized", 31.8178, 31.4185),
        ("H07", "Damietta Ophthalmology Hospital", "مستشفى الرمد", "Specialized", 31.8112, 31.4130),
        # 2. Faraskour (1)
        ("H08", "Faraskour Central Hospital", "مستشفى فارسكور المركزي", "Central", 31.7147, 31.3297),
        # 3. Kafr El-Battikh (1)
        ("H09", "Kafr El-Battikh Central Hospital", "مستشفى كفر البطيخ المركزي", "Central", 31.7605, 31.3235),
        # 4. Kafr Saad (1)
        ("H10", "Kafr Saad Central Hospital", "مستشفى كفر سعد المركزي", "Central", 31.6855, 31.3585),
        # 5. New Damietta (2)
        ("H11", "Al-Azhar University Hospital (New Damietta)", "مستشفى جامعة الأزهر بدمياط الجديدة", "University", 31.6861, 31.4283),
        ("H12", "Damietta Military Hospital (New Damietta)", "المستشفى العسكري بدمياط الجديدة", "Military/General", 31.6914, 31.4403),
        # 6. Ras El-Bar (2)
        ("H13", "Ras El-Bar Central Hospital", "مستشفى رأس البر المركزي", "Central", 31.8395, 31.5095),
        ("H14", "Ras El-Bar Day Surgery Hospital", "مستشفى جراحات اليوم الواحد برأس البر", "Specialized", 31.8445, 31.5150),
        # 7. Zarqa (1)
        ("H15", "Zarqa Central Hospital", "مستشفى الزرقا المركزي", "Central", 31.6350, 31.2080),
    ]

    feats = []
    for h_id, name, name_ar, h_type, lon, lat in records:
        feat = QgsFeature(layer.fields())
        feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(lon, lat)))
        feat.setAttributes([h_id, name, name_ar, h_type, "Damietta Health Directorate / Verified List"])
        feats.append(feat)
    pr.addFeatures(feats)
    layer.updateExtents()
    return layer


def build_residential_layer():
    """Create polygon layer of residential zones across Damietta Governorate."""
    layer = QgsVectorLayer("Polygon?crs=EPSG:4326", "raw_residential", "memory")
    pr = layer.dataProvider()
    pr.addAttributes([
        QgsField("res_id", QVariant.String),
        QgsField("zone_name", QVariant.String),
        QgsField("est_pop", QVariant.Int),
    ])
    layer.updateFields()

    zones = [
        ("R01", "Damietta Downtown", 68000, 31.813, 31.417, 0.015),
        ("R02", "El-Aasar & El-Senania", 54000, 31.795, 31.412, 0.014),
        ("R03", "Shatt Gheit El-Nasara", 42000, 31.855, 31.405, 0.014),
        ("R04", "Ezbet El-Borg South", 39000, 31.870, 31.455, 0.013),
        ("R05", "Ras El-Bar West", 28000, 31.832, 31.505, 0.010),
        ("R06", "Ras El-Bar East", 19000, 31.852, 31.515, 0.010),
        ("R07", "New Damietta Districts 1-4", 64000, 31.675, 31.435, 0.016),
        ("R08", "New Damietta District 5 West", 28000, 31.640, 31.425, 0.013),
        ("R09", "Kafr El-Battikh Town", 46000, 31.758, 31.324, 0.014),
        ("R10", "El-Riyad Rural", 24000, 31.745, 31.395, 0.013),
        ("R11", "Kafr Saad Town", 48000, 31.686, 31.359, 0.014),
        ("R12", "Kafr El-Ghawabyn", 21000, 31.575, 31.385, 0.014),
        ("R13", "El-Tawfiqiya Rural", 26000, 31.545, 31.310, 0.015),
        ("R14", "Meet Abughaleb", 31000, 31.608, 31.335, 0.012),
        ("R15", "Faraskour Town", 51000, 31.715, 31.330, 0.014),
        ("R16", "El-Horani & Kafr El-Arab", 27000, 31.745, 31.295, 0.013),
        ("R17", "El-Roda", 33000, 31.792, 31.268, 0.013),
        ("R18", "Gheit El-Nasara South", 22000, 31.845, 31.280, 0.013),
        ("R19", "Zarqa Town", 41000, 31.635, 31.208, 0.014),
        ("R20", "El-Serw", 29000, 31.654, 31.242, 0.013),
        ("R21", "Daqahla & Sharamsah", 24500, 31.745, 31.180, 0.015),
        ("R22", "El-Bisharwa Rural", 17500, 31.795, 31.205, 0.013),
        ("R23", "Um El-Rezk", 16000, 31.595, 31.185, 0.014),
    ]

    feats = []
    for r_id, z_name, pop, cx, cy, half in zones:
        feat = QgsFeature(layer.fields())
        ring = [
            QgsPointXY(cx - half, cy - half * 0.8),
            QgsPointXY(cx + half, cy - half * 0.8),
            QgsPointXY(cx + half, cy + half * 0.8),
            QgsPointXY(cx - half, cy + half * 0.8),
            QgsPointXY(cx - half, cy - half * 0.8),
        ]
        feat.setGeometry(QgsGeometry.fromPolygonXY([ring]))
        feat.setAttributes([r_id, z_name, pop])
        feats.append(feat)
    pr.addFeatures(feats)
    layer.updateExtents()
    return layer


# ---------------------------------------------------------------------------
# Symbology Helpers
# ---------------------------------------------------------------------------
def style_districts(layer):
    symbol = QgsFillSymbol.createSimple({
        "color": "241,245,249,25",
        "outline_color": "30,41,59,230",
        "outline_width": "0.7",
    })
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))

    label_settings = QgsPalLayerSettings()
    label_settings.fieldName = "district_name"
    text_format = QgsTextFormat()
    text_format.setSize(9.5)
    text_format.setColor(QColor("#0f172a"))
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(1.2)
    buf.setColor(QColor("#ffffff"))
    text_format.setBuffer(buf)
    label_settings.setFormat(text_format)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(label_settings))
    layer.setLabelsEnabled(True)


def style_buffer(layer, fill_rgba, outline_rgba, dash=False):
    props = {
        "color": fill_rgba,
        "outline_color": outline_rgba,
        "outline_width": "0.55",
    }
    if dash:
        props["outline_style"] = "dash"
    symbol = QgsFillSymbol.createSimple(props)
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))


def style_hospitals(layer):
    symbol = QgsMarkerSymbol()
    bg = QgsSimpleMarkerSymbolLayer.create({
        "name": "circle",
        "size": "5.5",
        "color": "220,38,38,255",
        "outline_color": "255,255,255,255",
        "outline_width": "0.8",
    })
    cross = QgsSimpleMarkerSymbolLayer.create({
        "name": "cross_fill",
        "size": "3.4",
        "color": "255,255,255,255",
        "outline_color": "255,255,255,255",
        "outline_width": "0.2",
    })
    symbol.changeSymbolLayer(0, bg)
    symbol.appendSymbolLayer(cross)
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))


def style_underserved(layer):
    ranges = [
        ("Moderate Priority (5 - 6.5 km)", 5.0, 6.5, "#f59e0b"),
        ("High Priority (6.5 - 8.5 km)", 6.5, 8.5, "#ea580c"),
        ("Critical Priority (> 8.5 km)", 8.5, 50.0, "#b91c1c"),
    ]
    renderer_ranges = []
    for label, lower, upper, hex_color in ranges:
        sym = QgsFillSymbol.createSimple({
            "color": f"{QColor(hex_color).red()},{QColor(hex_color).green()},{QColor(hex_color).blue()},165",
            "outline_color": "127,29,29,255",
            "outline_width": "0.5",
        })
        renderer_ranges.append(QgsRendererRange(lower, upper, sym, label))
    renderer = QgsGraduatedSymbolRenderer("dist_km", renderer_ranges)
    renderer.setMode(QgsGraduatedSymbolRenderer.Custom)
    layer.setRenderer(renderer)


def export_geojson_wgs84(layer, filename):
    out_path = os.path.join(DATA_DIR, filename)
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = "GeoJSON"
    options.fileEncoding = "UTF-8"
    options.ct = QgsCoordinateTransform(layer.crs(), CRS_WGS84, QgsProject.instance())
    err, err_msg, _, _ = QgsVectorFileWriter.writeAsVectorFormatV3(
        layer, out_path, QgsProject.instance().transformContext(), options
    )
    if err != QgsVectorFileWriter.NoError:
        raise RuntimeError(f"Failed exporting {filename}: {err_msg}")
    print(f"[EXPORTED] {out_path}")


# ---------------------------------------------------------------------------
# Main Spatial Analysis Pipeline
# ---------------------------------------------------------------------------
def run_pipeline():
    project = QgsProject.instance()
    project.clear()
    project.setCrs(CRS_UTM36N)

    print("=== Step 0: Adding OpenStreetMap Basemap & Loading Damietta Layers ===")
    osm_uri = "type=xyz&url=https://tile.openstreetmap.org/{z}/{x}/{y}.png&zmax=19&zmin=0"
    osm_layer = QgsRasterLayer(osm_uri, "OpenStreetMap", "wms")
    if osm_layer.isValid():
        project.addMapLayer(osm_layer, False)
        print("[OK] OpenStreetMap basemap loaded.")
    else:
        print("[WARN] Could not load OpenStreetMap XYZ basemap.")

    raw_districts = build_damietta_districts_layer()
    raw_hospitals = build_hospitals_layer()
    raw_residential = build_residential_layer()

    print("=== Step 1: Reprojecting to EPSG:32636 (WGS 84 / UTM Zone 36N) ===")
    districts_utm = processing.run("native:reprojectlayer", {
        "INPUT": raw_districts,
        "TARGET_CRS": CRS_UTM36N,
        "OUTPUT": "memory:",
    })["OUTPUT"]
    districts_utm.setName("damietta_districts")

    hospitals_utm = processing.run("native:reprojectlayer", {
        "INPUT": raw_hospitals,
        "TARGET_CRS": CRS_UTM36N,
        "OUTPUT": "memory:",
    })["OUTPUT"]

    residential_utm = processing.run("native:reprojectlayer", {
        "INPUT": raw_residential,
        "TARGET_CRS": CRS_UTM36N,
        "OUTPUT": "memory:",
    })["OUTPUT"]

    print("=== Step 2: Clipping Hospitals & Residential Areas to Damietta Boundary ===")
    damietta_boundary = processing.run("native:dissolve", {
        "INPUT": districts_utm,
        "OUTPUT": "memory:",
    })["OUTPUT"]

    hospitals_clipped = processing.run("native:clip", {
        "INPUT": hospitals_utm,
        "OVERLAY": damietta_boundary,
        "OUTPUT": "memory:",
    })["OUTPUT"]
    hospitals_clipped.setName("hospitals")

    residential_clipped = processing.run("native:clip", {
        "INPUT": residential_utm,
        "OVERLAY": damietta_boundary,
        "OUTPUT": "memory:",
    })["OUTPUT"]

    print("=== Step 3: Creating 2 km and 5 km Hospital Buffers ===")
    buffer_2km = processing.run("native:buffer", {
        "INPUT": hospitals_clipped,
        "DISTANCE": 2000,
        "SEGMENTS": 24,
        "END_CAP_STYLE": 0,
        "JOIN_STYLE": 0,
        "MITER_LIMIT": 2,
        "DISSOLVE": True,
        "OUTPUT": "memory:",
    })["OUTPUT"]
    buffer_2km.setName("buffer_2km")

    buffer_5km = processing.run("native:buffer", {
        "INPUT": hospitals_clipped,
        "DISTANCE": 5000,
        "SEGMENTS": 24,
        "END_CAP_STYLE": 0,
        "JOIN_STYLE": 0,
        "MITER_LIMIT": 2,
        "DISSOLVE": True,
        "OUTPUT": "memory:",
    })["OUTPUT"]
    buffer_5km.setName("buffer_5km")

    print("=== Step 4: Nearest-Neighbor Distance Analysis (Centroids -> Hospitals) ===")
    res_centroids = processing.run("native:centroids", {
        "INPUT": residential_clipped,
        "ALL_PARTS": False,
        "OUTPUT": "memory:",
    })["OUTPUT"]

    try:
        nearest_hub = processing.run("qgis:distancetonearesthub", {
            "INPUT": res_centroids,
            "HUBS": hospitals_clipped,
            "FIELD": "name",
            "UNIT": 0,  # Meters
            "OUTPUT": "memory:",
            "OUTPUT_LINES": "memory:",
        })["OUTPUT"]
        dist_lookup = {}
        for f in nearest_hub.getFeatures():
            dist_m = float(f["HubDist"])
            dist_lookup[f["res_id"]] = (f["HubName"], round(dist_m, 1), round(dist_m / 1000.0, 2))
    except Exception:
        nearest_hub = processing.run("native:joinbynearest", {
            "INPUT": res_centroids,
            "INPUT_2": hospitals_clipped,
            "FIELDS_TO_COPY": ["name"],
            "DISCARD_NONMATCHING": False,
            "PREFIX": "hub_",
            "NEIGHBORS": 1,
            "MAX_DISTANCE": None,
            "OUTPUT": "memory:",
        })["OUTPUT"]
        dist_lookup = {}
        for f in nearest_hub.getFeatures():
            dist_m = float(f["distance"])
            dist_lookup[f["res_id"]] = (f["hub_name"], round(dist_m, 1), round(dist_m / 1000.0, 2))

    print("=== Step 5: Spatial Join (Districts, Hospital Counts & Buffer Coverage) ===")
    hospitals_joined = processing.run("native:joinattributesbylocation", {
        "INPUT": hospitals_clipped,
        "JOIN": districts_utm,
        "PREDICATE": [5],  # within
        "JOIN_FIELDS": ["district_name"],
        "METHOD": 1,
        "DISCARD_NONMATCHING": False,
        "OUTPUT": "memory:",
    })["OUTPUT"]
    hospitals_joined.setName("hospitals")

    res_with_dist = processing.run("native:joinattributesbylocation", {
        "INPUT": residential_clipped,
        "JOIN": districts_utm,
        "PREDICATE": [0],  # intersects
        "JOIN_FIELDS": ["district_name"],
        "METHOD": 1,
        "DISCARD_NONMATCHING": False,
        "OUTPUT": "memory:",
    })["OUTPUT"]

    buf2_geom = QgsGeometry.unaryUnion([f.geometry() for f in buffer_2km.getFeatures()])
    buf5_geom = QgsGeometry.unaryUnion([f.geometry() for f in buffer_5km.getFeatures()])

    pr_res = res_with_dist.dataProvider()
    pr_res.addAttributes([
        QgsField("nearest_hosp", QVariant.String),
        QgsField("dist_m", QVariant.Double),
        QgsField("dist_km", QVariant.Double),
        QgsField("in_2km", QVariant.Int),
        QgsField("in_5km", QVariant.Int),
        QgsField("priority_tier", QVariant.String),
    ])
    res_with_dist.updateFields()

    idx_nh = res_with_dist.fields().indexFromName("nearest_hosp")
    idx_dm = res_with_dist.fields().indexFromName("dist_m")
    idx_dk = res_with_dist.fields().indexFromName("dist_km")
    idx_2k = res_with_dist.fields().indexFromName("in_2km")
    idx_5k = res_with_dist.fields().indexFromName("in_5km")
    idx_pt = res_with_dist.fields().indexFromName("priority_tier")

    res_with_dist.startEditing()
    for feat in res_with_dist.getFeatures():
        r_id = feat["res_id"]
        h_name, d_m, d_km = dist_lookup.get(r_id, ("Unknown", 0.0, 0.0))
        centroid = feat.geometry().centroid()
        in_2 = 1 if buf2_geom.contains(centroid) else 0
        in_5 = 1 if buf5_geom.contains(centroid) else 0
        if in_5 == 1:
            tier = "Covered"
        elif d_km > 8.5:
            tier = "Critical"
        elif d_km > 6.5:
            tier = "High"
        else:
            tier = "Moderate"
        res_with_dist.changeAttributeValues(feat.id(), {
            idx_nh: h_name,
            idx_dm: d_m,
            idx_dk: d_km,
            idx_2k: in_2,
            idx_5k: in_5,
            idx_pt: tier,
        })
    res_with_dist.commitChanges()

    print("=== Step 6: Filtering Underserved Areas (Outside 5 km Buffer) ===")
    underserved = processing.run("native:extractbyexpression", {
        "INPUT": res_with_dist,
        "EXPRESSION": '"in_5km" = 0',
        "OUTPUT": "memory:",
    })["OUTPUT"]
    underserved.setName("underserved_areas")

    pr_d = districts_utm.dataProvider()
    pr_d.addAttributes([
        QgsField("hosp_count", QVariant.Int),
        QgsField("avg_dist_km", QVariant.Double),
        QgsField("pct_2km", QVariant.Double),
        QgsField("pct_5km", QVariant.Double),
    ])
    districts_utm.updateFields()

    idx_hc = districts_utm.fields().indexFromName("hosp_count")
    idx_ad = districts_utm.fields().indexFromName("avg_dist_km")
    idx_p2 = districts_utm.fields().indexFromName("pct_2km")
    idx_p5 = districts_utm.fields().indexFromName("pct_5km")

    districts_utm.startEditing()
    for d_feat in districts_utm.getFeatures():
        d_name = d_feat["district_name"]
        d_geom = d_feat.geometry()
        d_area = d_geom.area()
        h_count = sum(1 for h in hospitals_joined.getFeatures() if h["district_name"] == d_name)
        dists = [r["dist_km"] for r in res_with_dist.getFeatures() if r["district_name"] == d_name]
        avg_d = round(sum(dists) / len(dists), 2) if dists else 0.0
        cov2 = round((d_geom.intersection(buf2_geom).area() / d_area) * 100.0, 1) if d_area > 0 else 0.0
        cov5 = round((d_geom.intersection(buf5_geom).area() / d_area) * 100.0, 1) if d_area > 0 else 0.0
        districts_utm.changeAttributeValues(d_feat.id(), {
            idx_hc: h_count,
            idx_ad: avg_d,
            idx_p2: cov2,
            idx_p5: cov5,
        })
    districts_utm.commitChanges()

    print("=== Step 7: Applying QGIS Canvas Symbology ===")
    style_districts(districts_utm)
    style_buffer(buffer_5km, "245,158,11,55", "217,119,6,210", dash=True)
    style_buffer(buffer_2km, "16,185,129,75", "5,150,105,220", dash=False)
    style_underserved(underserved)
    style_hospitals(hospitals_joined)

    # Register layers without auto-legend, then append in exact top-to-bottom order
    for lyr in (hospitals_joined, underserved, buffer_2km, buffer_5km, districts_utm):
        project.addMapLayer(lyr, False)

    root = project.layerTreeRoot()
    root.addLayer(hospitals_joined)
    root.addLayer(underserved)
    root.addLayer(buffer_2km)
    root.addLayer(buffer_5km)
    root.addLayer(districts_utm)
    if osm_layer.isValid():
        root.addLayer(osm_layer)

    if iface is not None:
        ext = districts_utm.extent()
        ext.scale(1.1)
        iface.mapCanvas().setExtent(ext)
        iface.mapCanvas().refresh()

    print("=== Step 8: Exporting Layers as EPSG:4326 GeoJSON to ./data/ ===")
    export_geojson_wgs84(districts_utm, "damietta_districts.geojson")
    export_geojson_wgs84(buffer_2km, "buffer_2km.geojson")
    export_geojson_wgs84(buffer_5km, "buffer_5km.geojson")
    export_geojson_wgs84(underserved, "underserved_areas.geojson")
    export_geojson_wgs84(hospitals_joined, "hospitals.geojson")

    print("=== Phase 1 Complete! OpenStreetMap + all layers loaded in QGIS and exported to /data ===")


run_pipeline()
