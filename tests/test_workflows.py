"""Offline regressions for the relocated command-line workflows."""

import csv
import io
import os
from contextlib import redirect_stdout
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch, sentinel


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
EXAMPLES_DIR = PROJECT_ROOT / "data" / "examples"
sys.path.insert(0, str(SCRIPTS_DIR))

import deposit_addr_reuse as workflow


class WorkflowTests(unittest.TestCase):
    def assert_fixture_partition(self, output_file):
        with output_file.open(newline="") as source:
            rows = list(csv.DictReader(source))
        self.assertEqual(len(rows), 1, "The user map must contain one label row.")
        user_map = rows[0]
        expected_groups = {
            frozenset({"0x1"}),
            frozenset({"0x2", "0x3", "0x4"}),
            frozenset({"0x5", "0x6"}),
        }
        groups = {}
        for address in set().union(*expected_groups):
            self.assertIn(address, user_map)
            self.assertRegex(user_map[address], r"^\d+$")
            groups.setdefault(user_map[address], set()).add(address)
        # Component numbers are arbitrary. Check the original senders' groups
        # without changing the legacy heuristic's treatment of deposit nodes.
        self.assertEqual(
            {frozenset(group) for group in groups.values()}, expected_groups
        )

    def run_csv_cli(self, script, working_directory, *options):
        environment = os.environ.copy()
        environment.pop("ETHERSCAN_API_KEY", None)
        environment["MPLBACKEND"] = "Agg"
        environment["MPLCONFIGDIR"] = str(working_directory.parent / "matplotlib")
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        result = subprocess.run(
            [
                sys.executable,
                str(script),
                "csv",
                str(EXAMPLES_DIR / "test_tx.csv"),
                str(EXAMPLES_DIR / "miner_test.csv"),
                "--no-plot",
                *map(str, options),
            ],
            cwd=working_directory,
            env=environment,
            input="",
            text=True,
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def fixture_api_block(self):
        with (EXAMPLES_DIR / "test_tx.csv").open(newline="") as source:
            transactions = [
                {
                    "from": row["Sender"],
                    "to": row["Receiver"],
                    "value": row["Value"],
                    "type": row["Type"],
                }
                for row in csv.DictReader(source)
            ]
        with (EXAMPLES_DIR / "miner_test.csv").open(newline="") as source:
            miner = next(csv.DictReader(source))["miners"]
        return {"result": {"miner": miner, "transactions": transactions}}

    def test_csv_cli_routes_output_to_explicit_directory(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            caller = root / "unrelated-cwd"
            caller.mkdir()
            output_directory = root / "custom" / "nested-output"
            self.run_csv_cli(
                SCRIPTS_DIR / "deposit_addr_reuse.py",
                caller,
                "--exchange-file",
                EXAMPLES_DIR / "test_ex.csv",
                "--output-dir",
                output_directory,
                "--amount-difference",
                "0.01",
                "--block-difference",
                "3200",
            )
            self.assert_fixture_partition(output_directory / "test_tx_user_map.csv")
            self.assertEqual(list(caller.iterdir()), [])

    def test_default_reference_and_output_paths_follow_project_location(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            relocated = root / "relocated-project"
            scripts = relocated / "scripts"
            scripts.mkdir(parents=True)
            for filename in ("deposit_addr_reuse.py", "config.py", "project_paths.py"):
                shutil.copy2(SCRIPTS_DIR / filename, scripts / filename)
            reference = relocated / "data" / "reference"
            reference.mkdir(parents=True)
            shutil.copy2(
                EXAMPLES_DIR / "test_ex.csv",
                reference / "centralized_exchanges_data.csv",
            )
            caller = root / "unrelated-cwd"
            caller.mkdir()

            self.run_csv_cli(scripts / "deposit_addr_reuse.py", caller)

            self.assert_fixture_partition(
                relocated / "data" / "processed" / "test_tx_user_map.csv"
            )
            self.assertEqual(list(caller.iterdir()), [])

    def test_tx_cli_awaits_collection_and_writes_both_csvs(self):
        fixture = self.fixture_api_block()["result"]
        blocks = [
            {"result": {"miner": fixture["miner"], "transactions": [transaction]}}
            for transaction in fixture["transactions"][:2]
        ]
        collector = AsyncMock(return_value=blocks)
        with TemporaryDirectory() as temporary:
            output_directory = Path(temporary) / "nested" / "output"
            with (
                patch.object(workflow, "API_KEY", "test-api-key"),
                patch.object(workflow, "run_concurrent_requests", collector),
                patch.object(workflow.httpx, "AsyncClient") as client_factory,
                redirect_stdout(io.StringIO()),
            ):
                client_factory.return_value.__aenter__.return_value = sentinel.client
                workflow.main(["tx", "20", "22", "--output-dir", str(output_directory)])

            collector.assert_awaited_once()
            self.assertEqual(collector.await_args.args[:2], (20, 22))
            self.assertIs(collector.await_args.args[2], sentinel.client)
            with (output_directory / "20_to_22_transactions.csv").open(newline="") as source:
                rows = list(csv.DictReader(source))
            self.assertEqual(
                rows,
                [
                    {
                        "Block Number": str(block),
                        "Sender": transaction["from"],
                        "Receiver": transaction["to"],
                        "Value": transaction["value"],
                        "Type": transaction["type"],
                    }
                    for block, transaction in zip((20, 21), fixture["transactions"])
                ],
            )
            with (output_directory / "20_to_22_miners.csv").open(newline="") as source:
                self.assertEqual(
                    list(csv.reader(source)),
                    [["miners"], [fixture["miner"], fixture["miner"]]],
                )

    def test_start_cli_saves_nonempty_user_map_after_collection(self):
        collector = AsyncMock(return_value=[self.fixture_api_block()])
        with TemporaryDirectory() as temporary:
            output_directory = Path(temporary) / "nested" / "output"
            with (
                patch.object(workflow, "API_KEY", "test-api-key"),
                patch.object(workflow, "run_concurrent_requests", collector),
                patch.object(workflow.httpx, "AsyncClient") as client_factory,
                patch.object(workflow, "generate_bar_chart") as plot,
                redirect_stdout(io.StringIO()),
            ):
                client_factory.return_value.__aenter__.return_value = sentinel.client
                workflow.main(
                    [
                        "start",
                        "1",
                        "2",
                        str(EXAMPLES_DIR / "test_ex.csv"),
                        "--output-dir",
                        str(output_directory),
                        "--no-plot",
                    ]
                )

            collector.assert_awaited_once()
            plot.assert_not_called()
            self.assertTrue((output_directory / "1_to_2_transactions.csv").is_file())
            self.assertTrue((output_directory / "1_to_2_miners.csv").is_file())
            self.assert_fixture_partition(output_directory / "1_to_2_user_map.csv")


if __name__ == "__main__":
    unittest.main()
