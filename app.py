import os
import csv
import io
import time
import re
import requests
from flask import Flask, request, jsonify, send_file, render_template_string
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")

PLACES_SEARCH_URL = "https://maps.googleapis.com/maps/api/place/textsearch/json"
PLACE_DETAILS_URL = "https://maps.googleapis.com/maps/api/place/details/json"


def search_dental_offices(county: str, state: str):
    query = f"dental office {county} County {state}"
    results = []
    params = {
        "query": query,
        "type": "dentist",
        "key": GOOGLE_API_KEY,
    }

    while True:
        resp = requests.get(PLACES_SEARCH_URL, params=params, timeout=10)
        data = resp.json()
        results.extend(data.get("results", []))
        next_token = data.get("next_page_token")
        if not next_token:
            break
        time.sleep(2)
        params = {"pagetoken": next_token, "key": GOOGLE_API_KEY}

    return results


def get_place_details(place_id: str):
    params = {
        "place_id": place_id,
        "fields": "name,formatted_address,formatted_phone_number,website,rating,user_ratings_total",
        "key": GOOGLE_API_KEY,
    }
    resp = requests.get(PLACE_DETAILS_URL, params=params, timeout=10)
    return resp.json().get("result", {})


def extract_email_from_website(url: str) -> str:
    if not url:
        return ""
    try:
        resp = requests.get(url, timeout=6, headers={"User-Agent": "Mozilla/5.0"})
        emails = re.findall(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", resp.text)
        # Filter out common false positives
        filtered = [
            e for e in emails
            if not any(skip in e.lower() for skip in ["example", "sentry", "wixpress", "schema", "png", "jpg", "svg"])
        ]
        return filtered[0] if filtered else ""
    except Exception:
        return ""


HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Dental Office Finder</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f5f7fa; color: #1a1a2e; }
  header { background: #2563eb; color: white; padding: 20px 32px; }
  header h1 { font-size: 1.4rem; font-weight: 600; }
  header p { font-size: 0.85rem; opacity: 0.85; margin-top: 2px; }
  main { max-width: 1100px; margin: 32px auto; padding: 0 16px; }
  .card { background: white; border-radius: 10px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); padding: 24px; margin-bottom: 24px; }
  .form-row { display: flex; gap: 12px; flex-wrap: wrap; align-items: flex-end; }
  label { display: block; font-size: 0.8rem; font-weight: 600; color: #555; margin-bottom: 6px; text-transform: uppercase; letter-spacing: .04em; }
  input, select { border: 1.5px solid #d1d5db; border-radius: 6px; padding: 9px 12px; font-size: 0.95rem; outline: none; transition: border-color .2s; }
  input:focus, select:focus { border-color: #2563eb; }
  .flex-grow { flex: 1; min-width: 180px; }
  button { padding: 10px 22px; border: none; border-radius: 6px; font-size: 0.95rem; font-weight: 600; cursor: pointer; transition: background .15s; }
  .btn-primary { background: #2563eb; color: white; }
  .btn-primary:hover { background: #1d4ed8; }
  .btn-primary:disabled { background: #93c5fd; cursor: not-allowed; }
  .btn-secondary { background: #f3f4f6; color: #374151; border: 1.5px solid #d1d5db; }
  .btn-secondary:hover { background: #e5e7eb; }
  .btn-secondary:disabled { opacity: 0.5; cursor: not-allowed; }
  #status { font-size: 0.9rem; color: #6b7280; margin-top: 12px; min-height: 20px; }
  #status.error { color: #dc2626; }
  table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
  thead { background: #f9fafb; }
  th { text-align: left; padding: 10px 12px; font-weight: 600; color: #374151; border-bottom: 2px solid #e5e7eb; font-size: 0.78rem; text-transform: uppercase; letter-spacing: .05em; }
  td { padding: 10px 12px; border-bottom: 1px solid #f3f4f6; vertical-align: top; }
  tr:hover td { background: #f9fafb; }
  a { color: #2563eb; text-decoration: none; }
  a:hover { text-decoration: underline; }
  .badge { display: inline-block; background: #dbeafe; color: #1d4ed8; border-radius: 4px; padding: 1px 6px; font-size: 0.75rem; font-weight: 600; }
  .results-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
  .results-header h2 { font-size: 1rem; font-weight: 600; }
  #results-section { display: none; }
  .spinner { display: inline-block; width: 14px; height: 14px; border: 2px solid #ffffff40; border-top-color: white; border-radius: 50%; animation: spin .6s linear infinite; margin-right: 6px; vertical-align: middle; }
  @keyframes spin { to { transform: rotate(360deg); } }
  .email-cell { color: #059669; }
  .note { font-size: 0.78rem; color: #9ca3af; margin-top: 8px; }
</style>
</head>
<body>
<header>
  <h1>Dental Office Finder</h1>
  <p>Find dental offices in any US county for outreach</p>
</header>
<main>
  <div class="card">
    <div class="form-row">
      <div class="flex-grow">
        <label for="county">County Name</label>
        <input id="county" type="text" placeholder="e.g. Travis" style="width:100%">
      </div>
      <div>
        <label for="state">State</label>
        <select id="state" style="width:100%">
          <option value="">-- State --</option>
          <option>Alabama</option><option>Alaska</option><option>Arizona</option><option>Arkansas</option>
          <option>California</option><option>Colorado</option><option>Connecticut</option><option>Delaware</option>
          <option>Florida</option><option>Georgia</option><option>Hawaii</option><option>Idaho</option>
          <option>Illinois</option><option>Indiana</option><option>Iowa</option><option>Kansas</option>
          <option>Kentucky</option><option>Louisiana</option><option>Maine</option><option>Maryland</option>
          <option>Massachusetts</option><option>Michigan</option><option>Minnesota</option><option>Mississippi</option>
          <option>Missouri</option><option>Montana</option><option>Nebraska</option><option>Nevada</option>
          <option>New Hampshire</option><option>New Jersey</option><option>New Mexico</option><option>New York</option>
          <option>North Carolina</option><option>North Dakota</option><option>Ohio</option><option>Oklahoma</option>
          <option>Oregon</option><option>Pennsylvania</option><option>Rhode Island</option><option>South Carolina</option>
          <option>South Dakota</option><option>Tennessee</option><option>Texas</option><option>Utah</option>
          <option>Vermont</option><option>Virginia</option><option>Washington</option><option>West Virginia</option>
          <option>Wisconsin</option><option>Wyoming</option>
        </select>
      </div>
      <div>
        <label>&nbsp;</label>
        <button class="btn-primary" id="search-btn" onclick="runSearch()">Search</button>
      </div>
      <div>
        <label>&nbsp;</label>
        <button class="btn-secondary" id="export-btn" onclick="exportCSV()" disabled>Export CSV</button>
      </div>
    </div>
    <div id="status"></div>
    <p class="note">Email extraction crawls each office's website — this can take 1-3 minutes for large result sets.</p>
  </div>

  <div class="card" id="results-section">
    <div class="results-header">
      <h2 id="results-title">Results</h2>
    </div>
    <div style="overflow-x:auto">
      <table id="results-table">
        <thead>
          <tr>
            <th>#</th>
            <th>Name</th>
            <th>Address</th>
            <th>Phone</th>
            <th>Email</th>
            <th>Website</th>
            <th>Rating</th>
          </tr>
        </thead>
        <tbody id="results-body"></tbody>
      </table>
    </div>
  </div>
</main>

<script>
let currentData = [];

async function runSearch() {
  const county = document.getElementById('county').value.trim();
  const state = document.getElementById('state').value;
  if (!county || !state) { setStatus('Please enter a county and select a state.', true); return; }

  const btn = document.getElementById('search-btn');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span>Searching...';
  document.getElementById('export-btn').disabled = true;
  document.getElementById('results-section').style.display = 'none';
  document.getElementById('results-body').innerHTML = '';
  currentData = [];

  setStatus('Searching Google Places...');

  try {
    const resp = await fetch('/search', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({county, state})
    });
    const data = await resp.json();

    if (data.error) { setStatus(data.error, true); return; }

    currentData = data.results;
    renderTable(currentData);
    document.getElementById('results-title').textContent = `${currentData.length} dental offices found in ${county} County, ${state}`;
    document.getElementById('results-section').style.display = 'block';
    document.getElementById('export-btn').disabled = false;
    setStatus(`Done. Found ${currentData.length} offices.`);
  } catch (e) {
    setStatus('Request failed: ' + e.message, true);
  } finally {
    btn.disabled = false;
    btn.innerHTML = 'Search';
  }
}

function renderTable(rows) {
  const tbody = document.getElementById('results-body');
  tbody.innerHTML = rows.map((r, i) => `
    <tr>
      <td>${i + 1}</td>
      <td><strong>${esc(r.name)}</strong></td>
      <td>${esc(r.address)}</td>
      <td>${r.phone ? `<a href="tel:${r.phone}">${esc(r.phone)}</a>` : '—'}</td>
      <td class="email-cell">${r.email ? `<a href="mailto:${r.email}">${esc(r.email)}</a>` : '—'}</td>
      <td>${r.website ? `<a href="${esc(r.website)}" target="_blank">Visit</a>` : '—'}</td>
      <td>${r.rating ? `<span class="badge">${r.rating} ★ (${r.reviews})</span>` : '—'}</td>
    </tr>
  `).join('');
}

function exportCSV() {
  if (!currentData.length) return;
  fetch('/export', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({results: currentData})
  }).then(r => r.blob()).then(blob => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'dental_offices.csv';
    a.click();
  });
}

function setStatus(msg, isError = false) {
  const el = document.getElementById('status');
  el.textContent = msg;
  el.className = isError ? 'error' : '';
}

function esc(s) {
  return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

document.getElementById('county').addEventListener('keydown', e => { if (e.key === 'Enter') runSearch(); });
</script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/search", methods=["POST"])
def search():
    if not GOOGLE_API_KEY:
        return jsonify({"error": "GOOGLE_API_KEY is not set. Add it to your .env file."}), 400

    body = request.get_json()
    county = body.get("county", "").strip()
    state = body.get("state", "").strip()
    if not county or not state:
        return jsonify({"error": "County and state are required."}), 400

    places = search_dental_offices(county, state)

    results = []
    for place in places:
        details = get_place_details(place["place_id"])
        website = details.get("website", "")
        email = extract_email_from_website(website)
        results.append({
            "name": details.get("name", place.get("name", "")),
            "address": details.get("formatted_address", place.get("formatted_address", "")),
            "phone": details.get("formatted_phone_number", ""),
            "website": website,
            "email": email,
            "rating": details.get("rating", ""),
            "reviews": details.get("user_ratings_total", ""),
        })

    return jsonify({"results": results})


@app.route("/export", methods=["POST"])
def export():
    body = request.get_json()
    rows = body.get("results", [])

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["name", "address", "phone", "email", "website", "rating", "reviews"])
    writer.writeheader()
    writer.writerows(rows)

    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode()),
        mimetype="text/csv",
        as_attachment=True,
        download_name="dental_offices.csv",
    )


if __name__ == "__main__":
    app.run(debug=True, port=5050)
