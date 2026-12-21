"""Collect exchange labels from a CSV of Etherscan page URLs."""

import argparse
import csv
from pathlib import Path
import time

from project_paths import PROCESSED_DATA_DIR, RAW_DATA_DIR


def scrape_addresses(link_file=RAW_DATA_DIR / "dex_links.csv",
                     out_file=PROCESSED_DATA_DIR / "dex_data.csv",
                     geckodriver=None):
    # Keep browser dependencies optional for the clustering CLI and --help.
    from bs4 import BeautifulSoup
    from selenium import webdriver
    from selenium.webdriver.firefox.service import Service

    link_file = Path(link_file)
    out_file = Path(out_file)
    with link_file.open(newline="") as csvfile:
        addr_links = [row[0] for row in csv.reader(csvfile)]

    print("Exchanges:", len(addr_links))
    out_file.parent.mkdir(parents=True, exist_ok=True)

    with out_file.open("w", newline="") as out:
        csvwriter = csv.writer(out)
        for url in addr_links:
            service = Service(executable_path=str(geckodriver)) if geckodriver else Service()
            driver = webdriver.Firefox(service=service)
            try:
                driver.get(url)
                time.sleep(3)

                soup = BeautifulSoup(driver.page_source, "html.parser")

                try:
                    address = soup.find(id="mainaddress")
                except:
                    address = "null"

                # Preserve the original page selectors and output fields.
                try:
                    add_type = soup.find_all("h1", {"class": "h5 mb-0"})[0]
                except:
                    add_type = "null"

                try:
                    result = soup.find_all('div', {"class": "d-flex align-items-center gap-1 mt-2"})
                    addr_name = result[0].get_text(strip=True)
                except:
                    addr_name = "null"

                csvwriter.writerow([addr_name[0:addr_name.rfind("(")], address.string,
                                    add_type.string.split()[0]])
            finally:
                driver.quit()

    print("Complete!")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--links", type=Path, default=RAW_DATA_DIR / "dex_links.csv",
                        help="CSV of page URLs (default: data/raw/dex_links.csv).")
    parser.add_argument("--output", type=Path, default=PROCESSED_DATA_DIR / "dex_data.csv",
                        help="Output CSV (default: data/processed/dex_data.csv).")
    parser.add_argument("--geckodriver", type=Path,
                        help="Optional Firefox driver path; otherwise use Selenium's driver discovery.")
    args = parser.parse_args(argv)
    scrape_addresses(args.links, args.output, args.geckodriver)


if __name__ == "__main__":
    main()
