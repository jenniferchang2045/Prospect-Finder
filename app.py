import os
import re
import time
import requests
import streamlit as st
import pandas as pd
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

def get_secret(name: str, default: str = "") -> str:
    try:
        if "secrets" in dir(st) and name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return os.getenv(name, default)

APP_USERNAME = get_secret("APP_USERNAME", "netray")
APP_PASSWORD = get_secret("APP_PASSWORD", "")
GOOGLE_API_KEY = get_secret("GOOGLE_API_KEY", "").strip()

def login_ui():
    st.set_page_config(page_title="Netray Prospect Finder", layout="wide")
    st.title("🔐 Sign in to Netray Prospect Finder")
    with st.form("login"):
        u = st.text_input("Username")
        p = st.text_input("Password", type="password")
        ok = st.form_submit_button("Sign in")
        if ok:
            if u == APP_USERNAME and p == APP_PASSWORD and p != "":
                st.session_state["auth"] = True
                st.success("Signed in. Loading app…")
                st.rerun()
            else:
                st.error("Invalid username or password.")

if not st.session_state.get("auth"):
    login_ui()
    st.stop()

st.title("📦 Netray Prospect Finder")
st.caption("Find warehouses & fulfillment centers, enrich with public contact info.")

if st.sidebar.button("Sign out"):
    st.session_state.clear()
    st.rerun()

TEXT_SEARCH_URL = "https://maps.googleapis.com/maps/api/place/textsearch/json"
DETAILS_URL = "https://maps.googleapis.com/maps/api/place/details/json"

DEFAULT_KEYWORDS = [
    "fulfillment center",
    "ecommerce fulfillment",
    "3PL",
    "3PL logistics",
    "logistics warehouse",
    "distribution center",
    "bonded warehouse",
    "sorting center",
    "parcel hub",
    "cold chain warehouse"
]

EMAIL_REGEX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_REGEX = re.compile(r"(\+?\d[\d\-\s().]{6,}\d)")
HEADERS = {"User-Agent": "Mozilla/5.0 (NetrayProspectFinder/1.0)"}

with st.expander("🔑 Setup", expanded=True):
    key_in = st.text_input("Google Maps API Key", value=GOOGLE_API_KEY, type="password")
    if key_in and key_in != GOOGLE_API_KEY:
        os.environ["GOOGLE_API_KEY"] = key_in
        GOOGLE_API_KEY = key_in

col1, col2, col3 = st.columns([1.6,1,1])
with col1:
    country = st.text_input("Country (name or ISO code)", value="Philippines")
with col2:
    city_hint = st.text_input("Optional city/region hint", value="")
with col3:
    max_results = st.number_input("Max results", min_value=10, max_value=500, value=100, step=10)

with st.expander("Keywords (searches run per keyword)", expanded=True):
    kw = st.multiselect("Pick or add keywords", DEFAULT_KEYWORDS, default=["fulfillment center", "3PL logistics", "logistics warehouse"])

run = st.button("🔍 Search Google Places")

@st.cache_data(ttl=3600, show_spinner=False)
def text_search(query, api_key, pagetoken=None):
    params = {"query": query, "key": api_key}
    if pagetoken:
        params["pagetoken"] = pagetoken
    r = requests.get(TEXT_SEARCH_URL, params=params, timeout=30)
    r.raise_for_status()
    return r.json()

@st.cache_data(ttl=3600, show_spinner=False)
def place_details(place_id, api_key):
    fields = ",".join(["place_id","name","formatted_address","formatted_phone_number","international_phone_number","website","geometry/location","url","types"])
    params = {"place_id": place_id, "fields": fields, "key": api_key}
    r = requests.get(DETAILS_URL, params=params, timeout=30)
    r.raise_for_status()
    return r.json()

def crawl_for_contacts(root_url: str, max_pages: int = 3):
    if not root_url:
        return [], []
    to_visit = [root_url] + [urljoin(root_url, p) for p in ["/contact","/contact-us","/contacts","/about","/about-us"]]
    seen = set(); emails=set(); phones=set()
    for url in to_visit:
        if url in seen: continue
        seen.add(url)
        try:
            r = requests.get(url, headers=HEADERS, timeout=20, allow_redirects=True)
            if r.status_code != 200 or "text/html" not in r.headers.get("Content-Type",""):
                continue
            for m in EMAIL_REGEX.findall(r.text):
                emails.add(m)
            for m in PHONE_REGEX.findall(r.text):
                p = re.sub(r"[^\d+]", "", m)
                if len(p) >= 7:
                    phones.add(m.strip())
        except requests.RequestException:
            continue
        if len(seen) >= max_pages:
            break
    return sorted(emails), sorted(phones)

def dedupe_df(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty: return df
    for col in ["name","website"]:
        if col not in df.columns: df[col]=""
    return df.sort_values("name").drop_duplicates(subset=["name","website"], keep="first")

if run:
    if not GOOGLE_API_KEY:
        st.error("Please provide a Google Maps API key.")
        st.stop()

    results = []
    status = st.empty()
    progress = st.progress(0.0)
    total = 0
    terms = kw if kw else DEFAULT_KEYWORDS
    per_term_goal = max_results // max(1, len(terms))

    for term in terms:
        if total >= max_results: break
        q = f"{term} in {country}" if not city_hint else f"{term} in {city_hint}, {country}"
        status.info(f"Searching: {q}")
        data = text_search(q, GOOGLE_API_KEY)
        pages = 0
        while True:
            for item in data.get("results", []):
                results.append({"place_id": item.get("place_id",""), "name": item.get("name",""), "formatted_address": item.get("formatted_address",""), "types": ",".join(item.get("types",[]))})
                total += 1
                progress.progress(min(1.0, total/max_results))
                if total >= max_results: break
            if total >= max_results: break
            token = data.get("next_page_token")
            if token:
                time.sleep(2)
                data = text_search(q, GOOGLE_API_KEY, pagetoken=token)
                pages += 1
                if pages >= 3: break
            else:
                break

    st.success(f"Found {len(results)} candidates. Fetching details…")
    rows = []
    for i, r in enumerate(results, start=1):
        try:
            d = place_details(r["place_id"], GOOGLE_API_KEY).get("result", {})
            website = d.get("website","")
            intl_phone = d.get("international_phone_number","") or d.get("formatted_phone_number","")
            emails, phones = crawl_for_contacts(website, 3) if website else ([], [])
            rows.append({
                "name": d.get("name",""),
                "formatted_address": d.get("formatted_address",""),
                "types": ",".join(d.get("types",[])),
                "lat": d.get("geometry",{}).get("location",{}).get("lat"),
                "lng": d.get("geometry",{}).get("location",{}).get("lng"),
                "google_maps_url": d.get("url",""),
                "website": website,
                "phone_google": intl_phone,
                "emails_found": ", ".join(emails),
                "phones_found": ", ".join(phones),
            })
        except Exception:
            pass
        if i % 5 == 0:
            progress.progress(min(1.0, i/max(1,len(results))))

    df = pd.DataFrame(rows)
    if not df.empty:
        df = dedupe_df(df)

    st.subheader("Results")
    if df.empty:
        st.warning("No results. Try different keywords/country.")
    else:
        st.dataframe(df, use_container_width=True, hide_index=True)
        st.download_button("⬇️ Download CSV", df.to_csv(index=False).encode("utf-8"), "netray_prospects.csv", "text/csv")

st.markdown("---")
st.caption("Configure GOOGLE_API_KEY, APP_USERNAME, APP_PASSWORD via Streamlit Secrets or environment variables. Restrict key to Places API.")
