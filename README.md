# Ethereum Address Clustering

This project implements the deposit address reuse heuristic described by
Friedhelm Victor in *Address Clustering Heuristics for Ethereum*. It collects
transaction data through the [Etherscan API](https://docs.etherscan.io/introduction)
or reads existing CSVs, builds candidate transaction paths through deposit
addresses, and groups connected addresses into user entities.

## Repository layout

| Path | Purpose |
| --- | --- |
| `scripts/` | Clustering CLI, collection helpers, configuration, and shared paths. |
| `data/examples/` | Bundled transaction/miner samples, synthetic fixtures, and historical outputs. |
| `data/reference/` | Exchange-address lists, including preserved alternate snapshots under `legacy/`. |
| `data/raw/` | Source-link lists and local external inputs. |
| `data/processed/` | Generated datasets and clustering results. |
| `notebooks/` | Exploratory Eros-distance notebook. |
| `docs/references/` | The three reference papers previously in `Reference-Papers/`. |
| `tests/` | Offline workflow regression tests. |

See [data/README.md](data/README.md) for file formats and dataset locations.
The original CSVs and reference PDFs are preserved without content changes.

## Setup

```bash
git clone https://github.com/zanielsen162/ethereum-clustering.git
cd ethereum-clustering
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 scripts/deposit_addr_reuse.py --help
```

The scripts run directly from `scripts/`; installing this repository as a
Python package is not required. The base requirements cover clustering and the
notebook's numerical imports. Browser scraping has separate optional dependencies.

## Try the bundled data

From the repository root, run a small clustering example without an API key:

```bash
python3 scripts/deposit_addr_reuse.py csv \
  data/examples/test_tx.csv data/examples/miner_test.csv \
  --exchange-file data/examples/test_ex.csv --no-plot
```

The command writes `data/processed/test_tx_user_map.csv`. The exchange file,
amount threshold, and block threshold can now be supplied as CLI options
instead of interactive prompts:

```bash
python3 scripts/deposit_addr_reuse.py csv \
  data/examples/1000000_to_1000100_transactions.csv \
  data/examples/1000000_to_1000100_miners.csv \
  --amount-difference 0.01 --block-difference 3200 \
  --output-dir data/processed/example-run --no-plot
```

The default exchange list is `data/reference/centralized_exchanges_data.csv`.
Omit `--no-plot` to display the bar chart when clusters are found.

## Collect live transaction data

Live collection reads the `ETHERSCAN_API_KEY` environment variable. Supply your
own key in the shell before running `tx` or `start`; the offline `csv` command
does not require one. Configuration lives in `scripts/config.py` and no longer
contains an embedded key.

The collection URLs use [Etherscan API V2](https://docs.etherscan.io/api-reference/endpoint/ethgetblockbynumber)
with Ethereum's `chainid=1`. Access and rate limits depend on your API account.

```bash
# Collect data only; the upper block bound is exclusive.
python3 scripts/deposit_addr_reuse.py tx 1000000 1000010

# Collect data, then run clustering with the default exchange list.
python3 scripts/deposit_addr_reuse.py start 1000000 1000010 --no-plot

# Optional positional arguments: exchange file, amount threshold, block threshold.
python3 scripts/deposit_addr_reuse.py start 1000000 1000010 \
  data/reference/centralized_exchanges_data.csv 0.01 3200 \
  --output-dir data/processed/live-run --no-plot
```

All generated CSVs default to this repository's `data/processed/`, even when
the CLI is launched from another working directory. Explicit input and output
paths are used as supplied. Missing output directories are created automatically.
New files under `data/raw/` and `data/processed/` are ignored by Git; existing
tracked source-link lists remain versioned.

## Collection helpers

`scripts/miners.py` exposes `get_miners(start_block, end_block, api_key)` for
collecting miner addresses over an inclusive range.

`scripts/scrape.py` reads exchange-page links and writes collected labels. To
use it, install the optional packages and have Firefox available locally:

```bash
python3 -m pip install -r requirements-scraping.txt
python3 scripts/scrape.py --links data/raw/dex_links.csv \
  --output data/processed/dex_data.csv
```

Use `--geckodriver /path/to/geckodriver` if an explicit driver path is needed;
otherwise Selenium discovers the driver. Importing the helper or requesting
`--help` does not launch a browser. Scraped rows retain the original output
format; add the appropriate header before using a new table as a CLI exchange
list. The scraper still depends on the external site's page structure.

## Notebook and references

Open [notebooks/eros.ipynb](notebooks/eros.ipynb) in Jupyter using the same Python
environment. Its setup cell works from the repository root or `notebooks/`.
The notebook expects external feature CSVs in `data/processed/time_series_data/`;
its saved outputs are historical and have not been recomputed by this cleanup.

The original reference PDFs are in [docs/references/](docs/references/):

- [EthereumHeuristics.pdf](docs/references/EthereumHeuristics.pdf)
- [ClusteringUsers.pdf](docs/references/ClusteringUsers.pdf)
- [ClusteringThesis.pdf](docs/references/ClusteringThesis.pdf)

The centralized exchange list was originally sourced from
[etherclust](https://github.com/etherclust/etherclust/blob/master/data/exchanges.csv)
and expanded with Etherscan data. The decentralized exchange list was sourced
from Etherscan. Both versions of the existing tables are retained in `data/reference/`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Tests run offline using bundled samples, temporary output directories, and
mocked collection responses. Live API collection and browser scraping require
their external services and are not exercised by the test suite.
