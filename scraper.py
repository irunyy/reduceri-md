"""
scraper.py — Обновляет данные о скидках из mooldo.com и croco.md
Запускается автоматически каждый понедельник через GitHub Actions
"""
import re
import json
import requests
from bs4 import BeautifulSoup
from datetime import datetime, date

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept-Language": "ro-RO,ro;q=0.9"
}

STORE_MAP = {
    "linella":          {"id":"linella",    "color":"#00A550","emoji":"🛒"},
    "kaufland":         {"id":"kaufland",   "color":"#E30613","emoji":"🛒"},
    "metro":            {"id":"metro",      "color":"#003F8A","emoji":"🏪"},
    "cip market":       {"id":"cip",        "color":"#14b8a6","emoji":"🏬"},
    "nr1":              {"id":"nr1",        "color":"#FF6B00","emoji":"🛍️"},
    "local discounter": {"id":"local",      "color":"#9333ea","emoji":"💰"},
    "bonus":            {"id":"bonus",      "color":"#0ea5e9","emoji":"🏷️"},
    "rogob":            {"id":"rogob",      "color":"#f43f5e","emoji":"🛒"},
    "maximum":          {"id":"maximum",    "color":"#f97316","emoji":"🏪"},
    "jardi":            {"id":"jardi",      "color":"#84cc16","emoji":"🌿"},
    "alvi market":      {"id":"alvimarket","color":"#6366f1","emoji":"🛒"},
    "jysk":             {"id":"jysk",       "color":"#ca8a04","emoji":"🛋️"},
    "alcomarket":       {"id":"alcomarket","color":"#b45309","emoji":"🍾"},
    "dulcinella":       {"id":"dulcinella","color":"#db2777","emoji":"🍰"},
    "fourchette":       {"id":"fourchette","color":"#ec4899","emoji":"🍽️"},
    "fidesco":          {"id":"fidesco",   "color":"#10b981","emoji":"🛒"},
    "slavena":          {"id":"slavena",   "color":"#8b5cf6","emoji":"🏪"},
    "family market":    {"id":"family",    "color":"#ef4444","emoji":"👨‍👩‍👧"},
    "primul discounter":{"id":"primul",   "color":"#f59e0b","emoji":"💰"},
    "farmacia familiei":{"id":"farmacia", "color":"#16a34a","emoji":"💊"},
}

CAT_KEYWORDS = {
    "food":        ["alimentar","proaspet","legume","fructe","pâine","panificaţ","panificati","conserve","dulciuri","snack"],
    "meat":        ["carne","mezeluri","șuncă","sunca","pui","porc","vită","vita","salam","cârnați","carnati"],
    "dairy":       ["lapte","lactate","brânz","branz","iaurt","smântân","smantana","unt","ouă","oua","caşcaval","cascaval"],
    "cleaning":    ["curăţ","curati","detergen","chimie","sapun","spălare","spalare","capsule","tablete","parfum rufe"],
    "personal":    ["igien","cosmet","îngrijire","ingrijire","par","hair","deodorant","farmacie"],
    "electronics": ["electronic","electrocasnic","tv","telefon","laptop","frigider","plită","plita","aspirator","racire","climatiz"],
    "alcohol":     ["vin","bere","alcool","whisky","cognac","vodcă","vodca","spirtoase","șampanie","sampanie"],
    "garden":      ["gradina","grădina","seminte","semințe","plante","unelte"],
    "home":        ["mobila","mobilă","textile","lenjerie","perda","jaluzele","dormitor"],
    "pharmacy":    ["farmacie","medicamente","supliment","vitamine","kids","copii"],
}

def guess_categories(text):
    text_lower = text.lower()
    cats = []
    for cat, keywords in CAT_KEYWORDS.items():
        if any(k in text_lower for k in keywords):
            cats.append(cat)
    return cats or ["food"]

def parse_date_range(text):
    """Parse dates like '28 mai - 03 iunie 2026' or '22 - 31 mai 2026'"""
    months = {"ian":1,"feb":2,"mar":3,"apr":4,"mai":5,"iun":6,
              "iul":7,"aug":8,"sep":9,"oct":10,"noi":11,"dec":12}
    text = text.lower().strip()
    year = datetime.now().year
    m = re.search(r'(\d+)\s+(\w+)\s*[-–]\s*(\d+)\s+(\w+)\s*(\d{4})?', text)
    if m:
        d1, mo1, d2, mo2, yr = m.groups()
        if yr: year = int(yr)
        start = date(year, months.get(mo1[:3], 1), int(d1))
        end   = date(year, months.get(mo2[:3], 1), int(d2))
        return str(start), str(end)
    m = re.search(r'(\d+)\s*[-–]\s*(\d+)\s+(\w+)\s*(\d{4})?', text)
    if m:
        d1, d2, mo, yr = m.groups()
        if yr: year = int(yr)
        mon = months.get(mo[:3], datetime.now().month)
        start = date(year, mon, int(d1))
        end   = date(year, mon, int(d2))
        return str(start), str(end)
    today = date.today()
    return str(today), str(today)

def fetch_mooldo_catalogs():
    print("📥 Fetching mooldo.com/ro ...")
    try:
        resp = requests.get("https://mooldo.com/ro", headers=HEADERS, timeout=20)
        soup = BeautifulSoup(resp.text, "html.parser")
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return []

    catalogs = []
    catalog_id = 1

    # Find catalog links and their info
    links = soup.find_all("a", href=re.compile(r"/ro/catalog/"))
    seen = set()
    for link in links:
        href = link.get("href","")
        if href in seen: continue
        seen.add(href)

        text = link.get_text(" ", strip=True)
        if not text or len(text) < 5: continue

        # Extract store name from URL: /ro/catalog/kaufland/...
        parts = href.split("/")
        store_slug = parts[3] if len(parts) > 3 else ""
        store_info = STORE_MAP.get(store_slug.replace("-"," "), None)
        if not store_info:
            # Try partial match
            for k,v in STORE_MAP.items():
                if k in store_slug.replace("-"," "):
                    store_info = v
                    break
        if not store_info:
            store_info = {"id": store_slug, "color":"#888", "emoji":"🏪"}

        # Extract dates from text
        date_match = re.search(r'\d+\s+\w+\s*[-–]\s*\d+\s+\w+\s*\d{4}', text)
        date_match2 = re.search(r'\d+\s*[-–]\s*\d+\s+\w+\s*\d{4}', text)
        date_text = (date_match or date_match2)
        start, end = parse_date_range(date_text.group() if date_text else "")

        # Skip expired
        if date(*(int(x) for x in end.split("-"))) < date.today():
            continue

        # Extract page count
        pages_m = re.search(r'Pagini:\s*(\d+)', text)
        pages = int(pages_m.group(1)) if pages_m else 0

        # Title = everything before the date
        title = re.sub(r'\d+\s+\w+\s*[-–].*', '', text).strip()
        title = re.sub(r'\s+', ' ', title).strip()
        if not title: title = text[:60]

        cats = guess_categories(title + " " + store_slug)
        full_url = f"https://mooldo.com{href}"

        catalogs.append({
            "id": catalog_id,
            "store": store_info["id"],
            "title": title,
            "start": start,
            "end": end,
            "pages": pages,
            "mooldo": full_url,
            "croco": f"https://croco.md/ro/store/{store_slug}",
            "categories": cats
        })
        catalog_id += 1

    print(f"  ✅ Found {len(catalogs)} catalogs on mooldo.com")
    return catalogs

def fetch_croco_deals():
    print("📥 Fetching croco.md/ro ...")
    try:
        resp = requests.get("https://croco.md/ro", headers=HEADERS, timeout=20)
        soup = BeautifulSoup(resp.text, "html.parser")
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return []

    deals = []
    # Look for product items with discount percentages
    # croco.md shows products with prices and discount %
    product_blocks = soup.find_all(string=re.compile(r'-\d+%'))

    for block in product_blocks:
        parent = block.find_parent()
        if not parent: continue
        container = parent.find_parent()
        if not container: continue

        text = container.get_text(" ", strip=True)

        # Extract discount %
        disc_m = re.search(r'-(\d+)%', text)
        if not disc_m: continue
        discount = int(disc_m.group(1))
        if discount < 10 or discount > 90: continue

        # Extract prices (format: XX.XX L)
        prices = re.findall(r'(\d+[\.,]\d+)\s*L', text)
        if len(prices) < 2: continue

        price = float(prices[0].replace(',','.'))
        was   = float(prices[1].replace(',','.'))
        if was <= price: was, price = price, was
        if was == 0 or price == 0: continue

        # Extract product name (first meaningful text)
        name_parts = [s.strip() for s in text.split() if len(s.strip()) > 2]
        name = ' '.join(name_parts[:8])
        name = re.sub(r'-\d+%.*', '', name).strip()
        name = re.sub(r'\d+[\.,]\d+\s*L.*', '', name).strip()
        if not name or len(name) < 5: continue

        # Days left
        days_m = re.search(r'Expiră în (\d+) zil', text)
        days_left = int(days_m.group(1)) if days_m else 7

        cats = guess_categories(name)
        deals.append({
            "name": name[:80],
            "cat": cats[0] if cats else "food",
            "discount": discount,
            "price": round(price, 2),
            "was": round(was, 2),
            "store": "kaufland",
            "daysLeft": days_left,
            "croco": "https://croco.md/ro/produse"
        })

    # Deduplicate by name
    seen = set()
    unique = []
    for d in deals:
        if d["name"] not in seen:
            seen.add(d["name"])
            unique.append(d)

    unique.sort(key=lambda x: -x["discount"])
    print(f"  ✅ Found {len(unique)} hot deals on croco.md")
    return unique[:20]

def generate_js_data(catalogs, deals):
    today_str = datetime.now().strftime("%d.%m.%Y %H:%M")
    catalogs_json = json.dumps(catalogs, ensure_ascii=False, indent=2)
    deals_json    = json.dumps(deals,    ensure_ascii=False, indent=2)
    return f"""// AUTO-GENERATED by scraper.py on {today_str}
let CATALOGS = {catalogs_json};
const HOT_DEALS = {deals_json};"""

def update_html(js_data):
    with open("index.html", "r", encoding="utf-8") as f:
        html = f.read()

    # Replace the data block between markers
    pattern = r"// AUTO-GENERATED.*?const HOT_DEALS = \[.*?\];"
    new_html = re.sub(pattern, js_data, html, flags=re.DOTALL)

    if new_html == html:
        # First run: inject after STORES closing ];
        marker = "// ====== STATE ======"
        new_html = html.replace(marker, js_data + "\n\n" + marker)

    with open("index.html", "w", encoding="utf-8") as f:
        f.write(new_html)
    print("✅ index.html updated!")

if __name__ == "__main__":
    print(f"\n🇲🇩 Reduceri Moldova Scraper — {datetime.now().strftime('%d %B %Y %H:%M')}")
    print("=" * 50)

    catalogs = fetch_mooldo_catalogs()
    deals    = fetch_croco_deals()

    if not catalogs:
        print("⚠️  No catalogs found, keeping existing data")
    else:
        js_data = generate_js_data(catalogs, deals)
        update_html(js_data)

    print("\n✨ Done!")
