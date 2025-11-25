"""
Name: Elias Kahn
CS230 Final Project
Data: Airports Around the World (airport-codes.csv)

Description:
Streamlit app to explore airport coverage by continent/country and type,
view an elevation histogram with a Top-N highest airports table, and find
airports within a user-chosen radius of a lat/lon point.

Run:
    streamlit run app.py
"""

import math
import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt

# Try pydeck for a bubble map (falls back to st.map if not available)
try:
    import pydeck as pdk
    HAVE_PYDECK = True
except:
    HAVE_PYDECK = False

CSV_PATH = "airport-codes.csv"

# ---------------- Helpers ----------------

def load_data(path):
    """
    Load CSV and prepare columns:
    - Prefer dedicated latitude/longitude columns if present
    - Else parse 'coordinates' as 'lat, lon'  (IMPORTANT: LAT FIRST, then LON)
    - Coerce 'elevation_ft' to numeric
    - Keep only the columns we need
    - Drop rows without coordinates
    """
    df = pd.read_csv(path)

    # Prefer explicit columns if they exist in your CSV
    if "latitude_deg" in df.columns and "longitude_deg" in df.columns:
        df["lat"] = pd.to_numeric(df["latitude_deg"], errors="coerce")
        df["lon"] = pd.to_numeric(df["longitude_deg"], errors="coerce")

    # If still missing, parse from 'coordinates' which is "lat, lon"
    if (("lat" not in df.columns) or ("lon" not in df.columns)) and ("coordinates" in df.columns):
        lats, lons = [], []
        for i in range(len(df)):
            s = df.loc[i, "coordinates"]
            if isinstance(s, str) and "," in s:
                parts = s.split(",")
                try:
                    # CSV is "lat, lon"
                    lat = float(parts[0].strip())
                    lon = float(parts[1].strip())
                except:
                    lat, lon = None, None
            else:
                lat, lon = None, None
            lats.append(lat)
            lons.append(lon)
        df["lat"] = lats
        df["lon"] = lons

    # Elevation numeric
    if "elevation_ft" in df.columns:
        df["elevation_ft"] = pd.to_numeric(df["elevation_ft"], errors="coerce")

    # Keep only what we use (include 'continent' for region filtering)
    keep = [c for c in ["name", "type", "iso_country", "continent", "lat", "lon", "elevation_ft"] if c in df.columns]
    df = df[keep].copy()

    # Drop rows without coordinates
    if "lat" in df.columns and "lon" in df.columns:
        df = df.dropna(subset=["lat", "lon"])

    return df

def continent_map():
    # Dataset uses continent codes: 'AF', 'NA', 'SA', 'AS', 'EU', 'OC'
    return {
        "AFRICA":   ["AF"],
        "AMERICAS": ["NA", "SA"],   # North + South America together
        "ASIA":     ["AS"],
        "EUROPE":   ["EU"],
        "OCEANIA":  ["OC"],
    }

def filter_by_continent(df, region_name):
    """Filter using the dataset's 'continent' column."""
    cmap = continent_map()
    if "continent" not in df.columns or region_name not in cmap:
        return df
    return df[df["continent"].isin(cmap[region_name])]

def apply_filters(df, countries, types):
    """Filter by optional country list and airport types. Return filtered df + counts by type."""
    df2 = df.copy()
    if countries:
        df2 = df2[df2["iso_country"].isin(countries)]
    if types:
        df2 = df2[df2["type"].isin(types)]
    counts = df2["type"].value_counts().sort_index() if "type" in df2.columns else pd.Series(dtype=int)
    return df2, counts

def haversine_km(lat1, lon1, lat2, lon2):
    # Simple planar approximation (good enough for this project)
    km_per_deg_lat = 111.0
    mean_lat = (lat1 + lat2) / 2.0
    km_per_deg_lon = 111.0 * math.cos(math.radians(mean_lat))

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    dy = dlat * km_per_deg_lat
    dx = dlon * km_per_deg_lon

    return (dx*dx + dy*dy) ** 0.5


def radius_search(df, center_lat, center_lon, radius_km):
    """Return airports within radius_km of (center_lat, center_lon)."""
    if df.empty:
        return df.assign(distance_km=[])
    dists = []
    i = 0
    while i < len(df):
        r = df.iloc[i]
        d = haversine_km(float(center_lat), float(center_lon), float(r["lat"]), float(r["lon"]))
        dists.append(d)
        i += 1
    out = df.copy()
    out["distance_km"] = dists
    out = out[out["distance_km"] <= float(radius_km)]
    out = out.sort_values("distance_km")
    return out

def draw_bar(series_counts):
    if series_counts.empty:
        st.write("(no data)")
        return
    st.bar_chart(series_counts)

def draw_hist(df):
    if "elevation_ft" not in df.columns or df["elevation_ft"].dropna().empty:
        st.write("(no elevation data)")
        return
    vals = df["elevation_ft"].dropna()
    fig, ax = plt.subplots()
    ax.hist(vals, bins=30)
    ax.set_title("Elevation (feet)")
    ax.set_xlabel("Feet")
    ax.set_ylabel("Count")
    st.pyplot(fig)

def draw_map(df):
    """Bubble map (no Mapbox token needed)."""
    if df.empty:
        st.info("No airports match the current filters.")
        return

    if HAVE_PYDECK:
        layer = pdk.Layer(
            "ScatterplotLayer",
            data=df,
            get_position="[lon, lat]",
            get_radius=6000,        # change 3000–12000 for size
            radius_min_pixels=2,
            radius_max_pixels=40,
            filled=True,
            stroked=False,
            get_fill_color=[220, 0, 0, 180],
            pickable=True,
        )
        tooltip = {
            "html": "<b>{name}</b><br/>Type: {type}<br/>Country: {iso_country}"
                    "<br/>Elev (ft): {elevation_ft}",
            "style": {"backgroundColor": "black", "color": "white"}
        }
        view = pdk.ViewState(
            latitude=float(df["lat"].mean()),
            longitude=float(df["lon"].mean()),
            zoom=3
        )
        # No map_style -> default free basemap
        st.pydeck_chart(pdk.Deck(layers=[layer], initial_view_state=view, tooltip=tooltip))
    else:
        st.map(df[["lat", "lon"]], zoom=3)

# ---------------- App ----------------

st.set_page_config(page_title="Airports Around the World", layout="wide")
st.title("Airports Around the World")

df = load_data(CSV_PATH)
if df.empty:
    st.error("No usable data. Make sure 'airport-codes.csv' is in this folder and columns match.")
    st.stop()

# Sidebar: continent-first filter, with optional country refinement
st.sidebar.header("Filters")

regions = list(continent_map().keys())
region_choice = st.sidebar.selectbox("Region (by continent)", options=regions, index=3)  # default EUROPE
df_region = filter_by_continent(df, region_choice)

all_countries = sorted(df["iso_country"].dropna().unique().tolist()) if "iso_country" in df.columns else []
sel_countries = st.sidebar.multiselect("(optional) Countries (ISO codes)", options=all_countries, default=[])

types_all = sorted(df["type"].dropna().unique().tolist()) if "type" in df.columns else []
sel_types = st.sidebar.multiselect("Airport types", types_all, default=types_all)

top_n = st.sidebar.slider("Top-N highest airports", 3, 50, 10, 1)

st.sidebar.subheader("Nearby (radius search)")
center_lat = st.sidebar.number_input("Latitude", value=40.7128, format="%.6f")
center_lon = st.sidebar.number_input("Longitude", value=-74.0060, format="%.6f")
radius_km = st.sidebar.slider("Radius (km)", 10, 500, 100, 10)

# Apply filters (continent → optional countries → types)
df_f, type_counts = apply_filters(df_region, sel_countries, sel_types)

# Map + counts
st.subheader("Coverage by Type")
c1, c2 = st.columns([2, 1])
with c1:
    st.markdown("**Map of filtered airports**")
    draw_map(df_f)
    st.caption("Map shows airports in the current selection. Hover markers for details.")
with c2:
    st.markdown("**Counts by airport type**")
    draw_bar(type_counts)
    st.caption("Number of airports by type for the current selection.")

# Elevation
st.subheader("Elevation Profile")
c3, c4 = st.columns(2)
with c3:
    st.markdown("**Elevation histogram (feet)**")
    draw_hist(df_f)
    st.caption("Distribution of airport elevation (feet).")
with c4:
    st.markdown(f"**Top {top_n} highest airports**")
    if "elevation_ft" in df_f.columns and df_f["elevation_ft"].notna().any():
        top_tbl = df_f.dropna(subset=["elevation_ft"]).sort_values("elevation_ft", ascending=False).head(top_n)
        show_cols = [c for c in ["name", "iso_country", "type", "elevation_ft", "lat", "lon"] if c in top_tbl.columns]
        st.dataframe(top_tbl[show_cols])
        st.caption("Highest airports by elevation (feet) in the selection.")
    else:
        st.write("(no elevation data)")

# Radius search (on ALL data so you can search anywhere; switch df→df_f if you want filtered radius)
st.subheader("Nearby Airports (by Radius)")
near_df = radius_search(df, center_lat, center_lon, radius_km)
if not near_df.empty:
    show_cols = [c for c in ["name", "iso_country", "type", "elevation_ft", "distance_km", "lat", "lon"] if c in near_df.columns]
    st.dataframe(near_df[show_cols].head(200))
    st.caption("Airports within the chosen radius, sorted by distance.")
else:
    st.info("No airports found within that radius.")
