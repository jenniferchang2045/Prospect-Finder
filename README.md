# Netray Prospect Finder (Cloud v2)

Streamlit app to find warehouses & fulfillment centers via **Google Places API** and enrich with public emails/phones. Includes **login** and **secrets** support.

## Deploy (Streamlit Cloud)
1. Create a GitHub repo and upload these files.
2. In Streamlit Cloud: **New app** → choose your repo.
3. In **Advanced settings → Secrets**, paste:
```toml
GOOGLE_API_KEY = "your_google_places_api_key"
APP_USERNAME = "netray"
APP_PASSWORD = "ChangeThis123!"
```
4. Deploy and sign in with your credentials.

## Local run
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
export GOOGLE_API_KEY="your_key"  # Windows PowerShell: $env:GOOGLE_API_KEY="your_key"
export APP_USERNAME="netray"
export APP_PASSWORD="ChangeThis123!"
streamlit run app.py
```

## Security
- Keep keys in **Secrets** or env vars; do not commit real keys.
- In Google Cloud, restrict your key to **Places API** and optionally your server IP.
