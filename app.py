import os
import sqlite3
import pandas as pd
import streamlit as st
import plotly.express as px
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By

# ---------------------------------------------------------
# PAGE CONFIGURATION
# ---------------------------------------------------------
st.set_page_config(
    page_title="Senegal Auto Market — Data Collection & Analytics",
    page_icon="🚗",
    layout="wide",
)

DB_PATH = "Cars.db"
DAKAR_RAW_CSV = "dakar.csv"
GAARAAS_RAW_CSV = "gaaraas.csv"

GOOGLE_FORM_URL = (
    "https://docs.google.com/forms/d/e/"
    "1FAIpQLSfpbmaG4MDc1c1bTM1LIcj0WGRqs3a7RXiSSbOEnrSIMLqpwQ/"
    "viewform?usp=sharing&ouid=117381125265316789664"
)
KOBO_FORM_URL = "https://ee.kobotoolbox.org/x/k3R9aM11"


# ---------------------------------------------------------
# DATABASE INITIALIZATION & HELPERS
# ---------------------------------------------------------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """CREATE TABLE IF NOT EXISTS Dakar_auto_table(
            brand TEXT, model TEXT, year INTEGER, condition TEXT,
            price REAL, mileage REAL, transmission TEXT, fuel TEXT,
            owner TEXT, image_url TEXT, category TEXT
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS Gaaraas_table(
            brand TEXT, model TEXT, year INTEGER, price REAL,
            mileage REAL, gearbox TEXT, region TEXT
        )"""
    )
    conn.commit()
    conn.close()


def save_to_sqlite(df: pd.DataFrame, table_name: str, mode: str = "append"):
    conn = sqlite3.connect(DB_PATH)
    df.to_sql(table_name, conn, if_exists=mode, index=False)
    conn.close()


def load_from_sqlite(table_name: str) -> pd.DataFrame:
    if not os.path.exists(DB_PATH):
        return pd.DataFrame()
    conn = sqlite3.connect(DB_PATH)
    try:
        df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
    except Exception:
        df = pd.DataFrame()
    finally:
        conn.close()
    return df


# ---------------------------------------------------------
# SELENIUM DRIVER SETUP (LOCAL & STREAMLIT CLOUD COMPATIBLE)
# ---------------------------------------------------------
def get_chrome_driver():
    chrome_options = Options()
    chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1920,1080")

    # Use system chromium on Streamlit Cloud if present
    if os.path.exists("/usr/bin/chromium"):
        chrome_options.binary_location = "/usr/bin/chromium"
    elif os.path.exists("/usr/bin/chromium-browser"):
        chrome_options.binary_location = "/usr/bin/chromium-browser"

    if os.path.exists("/usr/bin/chromedriver"):
        service = Service("/usr/bin/chromedriver")
        return webdriver.Chrome(service=service, options=chrome_options)

    return webdriver.Chrome(options=chrome_options)


# ---------------------------------------------------------
# SCRAPING & CLEANING FUNCTIONS (SELENIUM ONLY)
# ---------------------------------------------------------
def clean_dakar_auto(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.copy()
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df["price"] = pd.to_numeric(df["price"], errors="coerce").astype("float64")
    df["mileage"] = pd.to_numeric(df["mileage"], errors="coerce")

    if df["year"].notna().any():
        df.fillna({"year": int(df["year"].mean())}, inplace=True)
    if df["mileage"].notna().any():
        df.fillna({"mileage": df["mileage"].mean()}, inplace=True)
    if df["price"].notna().any():
        df.fillna({"price": df["price"].mean()}, inplace=True)

    df["year"] = df["year"].astype("Int64")
    df.drop_duplicates(inplace=True)
    return df.reset_index(drop=True)


def scrape_dakar_auto(start_page: int, end_page: int, progress_bar) -> pd.DataFrame:
    driver = get_chrome_driver()
    all_data = []
    total_pages = end_page - start_page + 1

    try:
        for i, index_page in enumerate(range(start_page, end_page + 1), start=1):
            url = f"https://dakar-auto.com/senegal/voitures-4?&page={index_page}"
            driver.get(url)
            containers = driver.find_elements(By.CSS_SELECTOR, "[class = 'listing-card']")

            for container in containers:
                try:
                    title = container.find_element(By.TAG_NAME, "h2").text.split()
                    brand = title[0] if len(title) > 0 else None
                    model = title[1] if len(title) > 1 else None
                    year = title[-1] if len(title) > 2 else None

                    h4_text = container.find_element(By.TAG_NAME, "h4").text.split()
                    condition = h4_text[-1] if h4_text else None
                    category = " ".join(h4_text[:-1]) if len(h4_text) > 1 else None

                    price_parts = container.find_element(By.TAG_NAME, "h3").text.split()[:-2]
                    price = "".join(price_parts)

                    attributes = container.find_element(
                        By.CSS_SELECTOR,
                        "[class = 'listing-card__attribute-list list-inline mb-0']",
                    ).text.split()
                    mileage = attributes[2] if "km" in attributes and len(attributes) > 2 else None
                    transmission = attributes[-2] if len(attributes) >= 2 else None
                    fuel = attributes[-1] if len(attributes) >= 1 else None

                    owner_parts = container.find_element(
                        By.CSS_SELECTOR, "[class = 'time-author m-0']"
                    ).text.split()[1:]
                    owner = " ".join(owner_parts)

                    image_url = container.find_element(
                        By.CSS_SELECTOR, "[class = 'img-fluid']"
                    ).get_attribute("src")

                    all_data.append(
                        {
                            "brand": brand,
                            "model": model,
                            "year": year,
                            "condition": condition,
                            "price": price,
                            "mileage": mileage,
                            "transmission": transmission,
                            "fuel": fuel,
                            "owner": owner,
                            "image_url": image_url,
                            "category": category,
                        }
                    )
                except Exception:
                    continue

            progress_bar.progress(i / total_pages, text=f"Scraping Dakar-Auto: page {index_page}/{end_page}")
    finally:
        driver.quit()

    raw_df = pd.DataFrame(all_data)
    return clean_dakar_auto(raw_df)


def clean_gaaraas(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.copy()
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df["price"] = pd.to_numeric(df["price"], errors="coerce").astype("float64")
    df["mileage"] = pd.to_numeric(df["mileage"], errors="coerce").astype("float64")

    if df["year"].notna().any():
        df.fillna({"year": int(df["year"].mean())}, inplace=True)
    if df["price"].notna().any():
        df.fillna({"price": df["price"].mean()}, inplace=True)
    if df["mileage"].notna().any():
        df.fillna({"mileage": df["mileage"].mean()}, inplace=True)

    df["year"] = df["year"].astype("Int64")
    df.drop_duplicates(inplace=True)
    return df.reset_index(drop=True)


def scrape_gaaraas(start_page: int, end_page: int, progress_bar) -> pd.DataFrame:
    driver = get_chrome_driver()
    all_data = []
    total_pages = end_page - start_page + 1

    try:
        for i, index_page in enumerate(range(start_page, end_page + 1), start=1):
            url2 = f"https://www.gaaraas.com/fr/users/dakar-auto?page={index_page}"
            driver.get(url2)
            containers = driver.find_elements(By.CSS_SELECTOR, "[class = 'common-ad-card ']")

            for container in containers:
                brand = model = year = price = mileage = gearbox = region = None
                try:
                    title = container.find_element(
                        By.CSS_SELECTOR, "[class = 'specification-section']"
                    ).text.split()
                    year = title[0] if len(title) > 0 else None
                    brand = title[1] if len(title) > 1 else None
                    model = title[2] if len(title) > 2 else None
                except Exception:
                    pass

                try:
                    price = (
                        container.find_element(By.CLASS_NAME, "price")
                        .text.strip()
                        .replace(" ", "")
                        .replace("FCFA", "")
                        .replace("\u202f", "")
                    )
                except Exception:
                    pass

                try:
                    mileage = "".join(
                        container.find_element(By.CSS_SELECTOR, ".ad-vehicle-mileage .value")
                        .text.split()[:-1]
                    )
                except Exception:
                    pass

                try:
                    gearbox = container.find_element(
                        By.CSS_SELECTOR, "[class = 'transmission']"
                    ).text
                except Exception:
                    pass

                try:
                    region = container.find_element(
                        By.CSS_SELECTOR, "[class = 'location']"
                    ).text
                except Exception:
                    pass

                all_data.append(
                    {
                        "brand": brand,
                        "model": model,
                        "year": year,
                        "price": price,
                        "mileage": mileage,
                        "gearbox": gearbox,
                        "region": region,
                    }
                )

            progress_bar.progress(i / total_pages, text=f"Scraping Gaaraas: page {index_page}/{end_page}")
    finally:
        driver.quit()

    raw_df = pd.DataFrame(all_data)
    return clean_gaaraas(raw_df)


# ---------------------------------------------------------
# INITIALIZE DB ON STARTUP
# ---------------------------------------------------------
init_db()

# ---------------------------------------------------------
# SIDEBAR NAVIGATION
# ---------------------------------------------------------
st.sidebar.title("🚗 Car Data Scraper & App")
st.sidebar.markdown("**Final Exam Project — Data Collection**")

menu = st.sidebar.radio(
    "Navigation",
    [
        "1. Scrape Data (Selenium)",
        "2. Download Raw Data (Web Scraper)",
        "3. Cleaned Data Dashboard",
        "4. App Evaluation Forms",
    ],
)

st.sidebar.divider()
st.sidebar.subheader("Database Status (`Cars.db`)")
df_dakar_db = load_from_sqlite("Dakar_auto_table")
df_gaaraas_db = load_from_sqlite("Gaaraas_table")
st.sidebar.metric("Dakar-Auto Records", len(df_dakar_db))
st.sidebar.metric("Gaaraas Records", len(df_gaaraas_db))


# ---------------------------------------------------------
# SECTION 1: SCRAPE DATA ACROSS MULTIPLE PAGES (SELENIUM)
# ---------------------------------------------------------
if menu == "1. Scrape Data (Selenium)":
    st.title("🕷️ Live Web Scraping with Selenium & SQLite Storage")
    st.markdown(
        "Scrape and clean vehicle listings across multiple pages using **Selenium only**, "
        "then store the cleaned records directly into `Cars.db`."
    )

    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        source_choice = st.selectbox(
            "Select Data Source",
            ["Source 1: Dakar-Auto", "Source 2: Gaaraas"],
        )
    with col2:
        start_page = st.number_input("Start Page", min_value=1, max_value=200, value=1)
    with col3:
        end_page = st.number_input("End Page", min_value=1, max_value=200, value=2)

    save_mode = st.radio(
        "Database Save Mode",
        ["Append to existing table", "Replace existing table"],
        horizontal=True,
    )

    if st.button("🚀 Start Scraping & Save to SQLite", type="primary"):
        if end_page < start_page:
            st.error("End page must be greater than or equal to Start page.")
        else:
            progress = st.progress(0, text="Initializing Chrome WebDriver...")
            mode = "append" if "Append" in save_mode else "replace"

            try:
                if source_choice == "Source 1: Dakar-Auto":
                    scraped_df = scrape_dakar_auto(int(start_page), int(end_page), progress)
                    table_name = "Dakar_auto_table"
                else:
                    scraped_df = scrape_gaaraas(int(start_page), int(end_page), progress)
                    table_name = "Gaaraas_table"

                if not scraped_df.empty:
                    save_to_sqlite(scraped_df, table_name, mode=mode)
                    st.success(
                        f"Successfully scraped, cleaned, and saved **{len(scraped_df)}** records "
                        f"to `{table_name}` in `{DB_PATH}`."
                    )
                    st.dataframe(scraped_df, use_container_width=True)
                    st.download_button(
                        label="⬇️ Download Cleaned CSV",
                        data=scraped_df.to_csv(index=False).encode("utf-8"),
                        file_name=f"{table_name}_cleaned.csv",
                        mime="text/csv",
                    )
                else:
                    st.warning("No listings were extracted for the selected page range.")
            except Exception as e:
                st.error(f"Scraping error: {e}")


# ---------------------------------------------------------
# SECTION 2: DOWNLOAD RAW DATA (NO-CODE WEB SCRAPER)
# ---------------------------------------------------------
elif menu == "2. Download Raw Data (Web Scraper)":
    st.title("📥 Raw (Uncleaned) Data — Web Scraper Extension")
    st.markdown(
        "Inspect and download the raw, uncleaned datasets collected via the **Web Scraper** Chrome extension."
    )

    tab1, tab2 = st.tabs(["Source 1: Dakar-Auto (Raw)", "Source 2: Gaaraas (Raw)"])

    with tab1:
        st.subheader("Dakar-Auto Raw Listings")
        if os.path.exists(DAKAR_RAW_CSV):
            raw_dakar = pd.read_csv(DAKAR_RAW_CSV)
            st.write(f"**Rows:** {raw_dakar.shape[0]} | **Columns:** {raw_dakar.shape[1]}")
            st.dataframe(raw_dakar, use_container_width=True)
            st.download_button(
                label="⬇️ Download Dakar-Auto Raw CSV",
                data=raw_dakar.to_csv(index=False).encode("utf-8"),
                file_name="dakar_auto_raw.csv",
                mime="text/csv",
            )
        else:
            st.warning(f"File `{DAKAR_RAW_CSV}` not found in the repository root.")

    with tab2:
        st.subheader("Gaaraas Raw Listings")
        if os.path.exists(GAARAAS_RAW_CSV):
            raw_gaaraas = pd.read_csv(GAARAAS_RAW_CSV)
            st.write(f"**Rows:** {raw_gaaraas.shape[0]} | **Columns:** {raw_gaaraas.shape[1]}")
            st.dataframe(raw_gaaraas, use_container_width=True)
            st.download_button(
                label="⬇️ Download Gaaraas Raw CSV",
                data=raw_gaaraas.to_csv(index=False).encode("utf-8"),
                file_name="gaaraas_raw.csv",
                mime="text/csv",
            )
        else:
            st.warning(f"File `{GAARAAS_RAW_CSV}` not found in the repository root.")


# ---------------------------------------------------------
# SECTION 3: CLEANED DATA DASHBOARD
# ---------------------------------------------------------
elif menu == "3. Cleaned Data Dashboard":
    st.title("📊 Cleaned Vehicle Data Dashboard")
    st.markdown("Interactive visualizations of cleaned data stored in `Cars.db` (or uploaded CSV).")

    dashboard_source = st.radio(
        "Choose Dataset to Visualize",
        ["Dakar-Auto (`Dakar_auto_table`)", "Gaaraas (`Gaaraas_table`)"],
        horizontal=True,
    )

    if "Dakar-Auto" in dashboard_source:
        df = clean_dakar_auto(df_dakar_db)
        if df.empty:
            st.info(
                "No data in `Dakar_auto_table` yet. Run the scraper in Section 1 or upload your cleaned CSV below."
            )
            uploaded = st.file_uploader("Upload cleaned Dakar-Auto CSV", type=["csv"])
            if uploaded:
                df = clean_dakar_auto(pd.read_csv(uploaded))
                save_to_sqlite(df, "Dakar_auto_table", mode="replace")

        if not df.empty:
            # Sidebar Filters
            brands = sorted(df["brand"].dropna().unique().tolist())
            selected_brands = st.multiselect("Filter by Brand", brands, default=brands[:10] if len(brands) > 10 else brands)
            filtered = df[df["brand"].isin(selected_brands)] if selected_brands else df

            # KPI Metrics
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Total Vehicles", f"{len(filtered):,}")
            k2.metric("Average Price (FCFA)", f"{filtered['price'].mean():,.0f}")
            k3.metric("Median Mileage (km)", f"{filtered['mileage'].median():,.0f}")
            k4.metric("Unique Brands", filtered["brand"].nunique())

            # Charts
            c1, c2 = st.columns(2)
            with c1:
                top_brands = filtered["brand"].value_counts().head(10).reset_index()
                top_brands.columns = ["Brand", "Count"]
                fig1 = px.bar(
                    top_brands,
                    x="Brand",
                    y="Count",
                    title="Top 10 Car Brands on Dakar-Auto",
                    color="Count",
                )
                st.plotly_chart(fig1, use_container_width=True)

            with c2:
                fig2 = px.pie(
                    filtered,
                    names="fuel",
                    title="Distribution by Fuel Type",
                    hole=0.4,
                )
                st.plotly_chart(fig2, use_container_width=True)

            c3, c4 = st.columns(2)
            with c3:
                fig3 = px.box(
                    filtered,
                    x="transmission",
                    y="price",
                    color="transmission",
                    title="Price Distribution by Transmission",
                )
                st.plotly_chart(fig3, use_container_width=True)

            with c4:
                cat_price = (
                    filtered.groupby("category", as_index=False)["price"]
                    .mean()
                    .sort_values("price", ascending=False)
                )
                fig4 = px.bar(
                    cat_price,
                    x="category",
                    y="price",
                    title="Average Price by Vehicle Category (FCFA)",
                )
                st.plotly_chart(fig4, use_container_width=True)

            st.subheader("Cleaned Dataset Preview")
            st.dataframe(filtered, use_container_width=True)

    else:
        df2 = clean_gaaraas(df_gaaraas_db)
        if df2.empty:
            st.info(
                "No data in `Gaaraas_table` yet. Run the scraper in Section 1 or upload your cleaned CSV below."
            )
            uploaded2 = st.file_uploader("Upload cleaned Gaaraas CSV", type=["csv"])
            if uploaded2:
                df2 = clean_gaaraas(pd.read_csv(uploaded2))
                save_to_sqlite(df2, "Gaaraas_table", mode="replace")

        if not df2.empty:
            brands2 = sorted(df2["brand"].dropna().unique().tolist())
            selected_brands2 = st.multiselect("Filter by Brand", brands2, default=brands2[:10] if len(brands2) > 10 else brands2)
            filtered2 = df2[df2["brand"].isin(selected_brands2)] if selected_brands2 else df2

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Total Vehicles", f"{len(filtered2):,}")
            k2.metric("Average Price (FCFA)", f"{filtered2['price'].mean():,.0f}")
            k3.metric("Median Mileage (km)", f"{filtered2['mileage'].median():,.0f}")
            k4.metric("Regions Covered", filtered2["region"].nunique())

            c1, c2 = st.columns(2)
            with c1:
                top_brands2 = filtered2["brand"].value_counts().head(10).reset_index()
                top_brands2.columns = ["Brand", "Count"]
                fig1 = px.bar(
                    top_brands2,
                    x="Brand",
                    y="Count",
                    title="Top 10 Car Brands on Gaaraas",
                    color="Count",
                )
                st.plotly_chart(fig1, use_container_width=True)

            with c2:
                fig2 = px.pie(
                    filtered2,
                    names="gearbox",
                    title="Distribution by Gearbox Type",
                    hole=0.4,
                )
                st.plotly_chart(fig2, use_container_width=True)

            c3, c4 = st.columns(2)
            with c3:
                reg_counts = filtered2["region"].value_counts().reset_index()
                reg_counts.columns = ["Region", "Count"]
                fig3 = px.bar(
                    reg_counts,
                    x="Region",
                    y="Count",
                    title="Listings by Region of Sale",
                )
                st.plotly_chart(fig3, use_container_width=True)

            with c4:
                fig4 = px.scatter(
                    filtered2,
                    x="year",
                    y="price",
                    color="gearbox",
                    hover_data=["brand", "model", "mileage"],
                    title="Vehicle Price vs. Year of Manufacture",
                )
                st.plotly_chart(fig4, use_container_width=True)

            st.subheader("Cleaned Dataset Preview")
            st.dataframe(filtered2, use_container_width=True)


# ---------------------------------------------------------
# SECTION 4: APPLICATION EVALUATION FORMS
# ---------------------------------------------------------
elif menu == "4. App Evaluation Forms":
    st.title("📝 Application Evaluation Forms")
    st.markdown(
        "Please evaluate this application using either the **Google Forms** or **KoboToolbox** questionnaire below."
    )

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Option 1: Google Forms")
        st.link_button("🔗 Open Google Form in New Tab", GOOGLE_FORM_URL, use_container_width=True)

    with col2:
        st.subheader("Option 2: KoboToolbox")
        st.link_button("🔗 Open Kobo Form in New Tab", KOBO_FORM_URL, use_container_width=True)

    st.divider()
    form_embed = st.radio(
        "Preview Form Directly Inside the App:",
        ["Google Forms", "KoboToolbox"],
        horizontal=True,
    )

    if form_embed == "Google Forms":
        st.components.v1.iframe(GOOGLE_FORM_URL, height=850, scrolling=True)
    else:
        st.components.v1.iframe(KOBO_FORM_URL, height=850, scrolling=True)