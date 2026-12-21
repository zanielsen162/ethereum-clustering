"""Repository-relative locations shared by the scripts and notebook."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"
EXAMPLE_DATA_DIR = PROJECT_ROOT / "data" / "examples"
REFERENCE_DATA_DIR = PROJECT_ROOT / "data" / "reference"
PROCESSED_DATA_DIR = PROJECT_ROOT / "data" / "processed"
