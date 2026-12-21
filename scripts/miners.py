"""Collect block-miner addresses using a caller-supplied Etherscan API key."""

import requests as req


def get_miners(start_block, end_block, api_key):
    miners = set()

    for i in range(start_block, end_block + 1):
        temp_req = req.get("https://api.etherscan.io/v2/api" +
                            "?chainid=1&module=block" +
                           "&action=getblockreward" +
                           "&blockno=" + str(i) +
                           "&apikey=" + api_key)

        data = temp_req.json()

        if int(data['status']) == 1:
            miners.add(data["result"]["blockMiner"])
        else:
            print("Block", str(i), "is not ready")

    return miners
