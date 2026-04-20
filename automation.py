from __future__ import annotations

from typing import Optional

import pandas as pd
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import TimeoutException

PORTAL_URL = "https://example-portal.com"


def open_portal_session():
    service = Service(ChromeDriverManager().install())
    browser = webdriver.Chrome(service=service)
    browser.maximize_window()
    browser.get(PORTAL_URL)
    return browser


def safe_click(browser, by: By, selector: str, timeout: int = 10) -> None:
    element = WebDriverWait(browser, timeout).until(
        EC.element_to_be_clickable((by, selector))
    )
    element.click()


def open_link_in_new_tab(browser, link: str) -> str:
    current_window = browser.current_window_handle
    browser.execute_script("window.open(arguments[0], '_blank');", link)
    WebDriverWait(browser, 20).until(EC.number_of_windows_to_be(2))

    for handle in browser.window_handles:
        if handle != current_window:
            browser.switch_to.window(handle)
            return current_window

    raise RuntimeError("Unable to open a new browser tab.")


def close_current_tab_and_return(browser, original_window: str) -> None:
    browser.close()
    browser.switch_to.window(original_window)


def parse_currency(value: str) -> Optional[float]:
    if not value:
        return None

    cleaned = (
        value.replace(".", "")
        .replace(",", ".")
        .replace("€", "")
        .strip()
    )

    try:
        return float(cleaned)
    except ValueError:
        return None


def apply_vat(amount: float, vat_label: str) -> float:
    vat_map = {
        "4.00 %": 0.04,
        "10.00 %": 0.10,
        "22.00 %": 0.22,
        "0.00 %": 0.00,
    }

    vat_rate = vat_map.get(vat_label)
    if vat_rate is None:
        return amount

    return round(amount + (amount * vat_rate), 2)


def collect_report_dates(browser) -> pd.DataFrame:
    rows_buffer: list[dict[str, str]] = []

    tables = browser.find_elements(By.XPATH, "//table")
    for table in tables:
        headers = table.find_elements(By.XPATH, ".//th")
        for i, header in enumerate(headers):
            if "Data e ora rilevazione" in header.text:
                rows = table.find_elements(By.XPATH, ".//tr")
                for row in rows[1:]:
                    cells = row.find_elements(By.XPATH, ".//td")
                    if len(cells) + 1 > i:
                        rows_buffer.append({"Data": cells[i - 1].text})

    if rows_buffer:
        return pd.DataFrame(rows_buffer, columns=["Data"])

    return pd.DataFrame(columns=["Data"])


def fill_missing_days(df: pd.DataFrame) -> pd.DataFrame:
    df["Data"] = df["Data"].astype(str).str.split().str[0]
    df["Data"] = pd.to_datetime(df["Data"], format="%d/%m/%Y", errors="coerce")
    df = df.dropna(subset=["Data"])

    if df.empty:
        return df

    start_date = df["Data"].min().replace(day=1)
    end_date = df["Data"].max().replace(day=1) + pd.offsets.MonthEnd(1)
    date_range = pd.date_range(start_date, end_date, freq="D")

    existing_dates = set(df["Data"].dt.normalize().values)
    missing_dates = [d for d in date_range if d.to_datetime64() not in existing_dates]

    if missing_dates:
        missing_data = pd.DataFrame({"Data": missing_dates, "4.00%": 0})
        df = pd.concat([df, missing_data], ignore_index=True)

    df = df.sort_values("Data")
    return df.groupby("Data", as_index=False).sum(numeric_only=True)


def enrich_report_with_vat_details(browser, df: pd.DataFrame) -> pd.DataFrame:
    tables = browser.find_elements(By.XPATH, "//table")
    index = 0

    for table in tables:
        rows = table.find_elements(By.XPATH, ".//tr")
        for row in rows[1:]:
            links = row.find_elements(By.XPATH, './/td[@class="text-right btns-group"]/a')

            for link_element in links:
                try:
                    link = link_element.get_attribute("href")
                    if not link:
                        continue

                    original_window = open_link_in_new_tab(browser, link)

                    tables_detail = browser.find_elements(By.XPATH, "//table")
                    for detail_table in tables_detail:
                        headers = detail_table.find_elements(By.XPATH, ".//th")
                        vat_index = None

                        for idx, header in enumerate(headers):
                            if "Aliquota IVA" in header.text:
                                vat_index = idx
                                break

                        if vat_index is None:
                            continue

                        vat_rows = detail_table.find_elements(By.XPATH, ".//tbody/tr")
                        for vat_row in vat_rows:
                            cells = vat_row.find_elements(By.XPATH, ".//td")
                            if vat_index - 1 >= len(cells):
                                continue

                            vat_label = cells[vat_index - 1].text
                            if not vat_label:
                                continue

                            if vat_index >= len(cells):
                                continue

                            amount = parse_currency(cells[vat_index].text)
                            if amount is None:
                                continue

                            total = apply_vat(amount, vat_label)

                            if index < len(df):
                                normalized_label = vat_label.replace(" ", "")
                                df.loc[df.index[index], normalized_label] = total

                    close_current_tab_and_return(browser, original_window)
                    index += 1

                except Exception as error:
                    print(f"Unable to process row details: {error}")

    return df


def download_transaction_report(browser) -> pd.DataFrame:
    safe_click(
        browser,
        By.XPATH,
        '//button[@class="btn btn-primary ng-binding" and @type="submit"]',
        timeout=10,
    )

    WebDriverWait(browser, 20).until(
        EC.visibility_of_element_located(
            (By.XPATH, '//button[@class="btn btn-primary ng-binding" and @title="visualizza elenco"]')
        )
    )

    safe_click(
        browser,
        By.XPATH,
        '//button[@class="btn btn-primary ng-binding" and @title="visualizza elenco"]',
        timeout=10,
    )

    df = collect_report_dates(browser)
    df = enrich_report_with_vat_details(browser, df)
    df = fill_missing_days(df)

    df.to_excel("transaction-report.xlsx", index=False)
    return df


def download_documents(browser, button_text: str) -> None:
    rows = browser.find_elements(By.XPATH, "//tr")

    for row in rows[1:]:
        links = row.find_elements(By.XPATH, './/td[@class="text-right btns-group"]/a')

        for link_element in links:
            try:
                link = link_element.get_attribute("href")
                if not link:
                    continue

                original_window = open_link_in_new_tab(browser, link)

                try:
                    safe_click(
                        browser,
                        By.XPATH,
                        f'//button[text()="{button_text}"]',
                        timeout=10,
                    )
                except TimeoutException:
                    print("Download button not available on this page.")

                close_current_tab_and_return(browser, original_window)

            except Exception as error:
                print(f"Unable to process document link: {error}")


def download_received_documents(browser) -> None:
    download_documents(browser, "Download file fattura ")


def download_issued_documents(browser) -> None:
    download_documents(browser, "Download file fattura ")