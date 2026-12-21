"""Configuration for commands that access Etherscan."""

import os

api_key = os.environ.get("ETHERSCAN_API_KEY", "")
