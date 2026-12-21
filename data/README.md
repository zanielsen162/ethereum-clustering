# Data

| Directory | Contents |
| --- | --- |
| `examples/` | The original small transaction/miner exports, synthetic fixtures, and saved user-map examples formerly mixed with code in `Code-Files/`. |
| `reference/` | Exchange-address tables used by default, formerly in `Code-Files/data-collection/`. |
| `reference/legacy/` | The alternate exchange-table snapshots formerly in `Data/`, preserved separately because their headers differ. |
| `raw/` | The tracked `dex_links.csv` and `ex_links.csv` source lists, plus local external inputs. New files here are ignored by Git. |
| `processed/` | Newly collected transactions, miner lists, clustering results, and scraper outputs. New files here are ignored by Git. |

All 23 original CSV files are retained without changing their contents. Saved
`*_user_map.csv` examples include empty results; they are historical outputs,
not expected results for every future run. `test_user_map.csv` is a separate
address-list example retained from the original repository.

## Input formats

Transaction CSVs use these columns:

```text
Block Number,Sender,Receiver,Value,Type
```

`Block Number` is an integer. `Sender` and `Receiver` are addresses. The current
heuristic parses `Value` as a hexadecimal integer, and compares `Type` values
between transactions. The collection command preserves the API's value/type
representations.

Exchange tables must include the column ` address` (including its leading
space). The default is `reference/centralized_exchanges_data.csv`; provide
`--exchange-file` to the `csv` command to use another list. The `start` command
accepts an exchange file as its optional third positional argument.

Miner CSVs follow the existing `miners`-header layout shown in `examples/` and
emitted by the collection command. Existing file layouts and the heuristic's
interpretation of them are retained in this directory cleanup.

## Outputs

The `tx` and `start` commands write `<start>_to_<end>_transactions.csv` and
`<start>_to_<end>_miners.csv`. Clustering writes `<name>_user_map.csv`, with
addresses as column headers and their component IDs in one row.

Outputs default to this repository's `data/processed/`, independent of the
working directory. Use `--output-dir` on a clustering subcommand to choose
another destination. Explicit relative paths are resolved from the caller's
working directory; missing output directories are created automatically.

The exploratory notebook requires additional per-address feature CSVs under
`processed/time_series_data/`. Those external files are not bundled and are
different from the transaction CSVs used by the clustering CLI.
