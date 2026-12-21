import csv
import argparse
from pathlib import Path
import httpx
import requests as req
import pandas as pd
import asyncio
import aiometer
import matplotlib.pyplot as plt
from collections import Counter
import time
from config import api_key
from functools import partial
from project_paths import PROCESSED_DATA_DIR, REFERENCE_DATA_DIR

API_KEY = api_key
DEFAULT_EXCHANGES = REFERENCE_DATA_DIR / "centralized_exchanges_data.csv"

# this is an edge of the graph
class Transaction:
    def __init__(self, block, sender, receiver, value, type):
        self.block = block
        self.sender = sender
        self.receiver = receiver
        self.value = value
        self.type = type

# parts of the graph we are interested in
class TripleEdge:
    def __init__(self, tx1, tx2):
        self.sender = tx1['Sender']
        self.deposit = tx1['Receiver']
        self.exchange = tx2['Receiver']
        self.value_1 = int(tx1['Value'], 16)
        self.value_2 = int(tx2['Value'], 16)
        self.type_1 = tx1['Type']
        self.type_2 = tx2['Type']
        self.block_1 = int(tx1['Block Number'])
        self.block_2 = int(tx2['Block Number'])

    def __str__(self):
        return self.sender + ' -> ' + self.deposit + ' -> ' + self.exchange

    def __repr__(self):
        return 'Starting Address:\t' + self.sender + '\nDeposit Address:\t' + self.deposit + '\nExchange Address:\t' + self.exchange

semaphore = asyncio.Semaphore(4)

async def process_api_request(client, block_num, api_key=API_KEY):
    print(block_num)
    url = f"https://api.etherscan.io/v2/api?chainid=1&module=proxy&action=eth_getBlockByNumber&tag={hex(block_num)}&boolean=true&apikey={api_key}"
    response = await client.get(url)

    return response.json()

async def run_concurrent_requests(min_block, max_block, client, api_key=API_KEY):
    jobs = [partial(process_api_request, client, block_num, api_key) for block_num in range(min_block, max_block)]
    tasks = await aiometer.run_all(jobs, max_at_once=1, max_per_second=4)

    return tasks

    
async def generate_transaction_data(min_block, max_block, api_key=API_KEY,
                                    output_dir=PROCESSED_DATA_DIR):
    async with httpx.AsyncClient() as client:
        tasks = await run_concurrent_requests(min_block, max_block, client, api_key)
    print('ran tasks', len(tasks))

    transactions = []
    miners = []

    for block_result, index in zip(tasks, range(min_block, max_block)):
        if isinstance(block_result, Exception):
            print("Error")
            print(block_result)
            continue
        
        try:
            miners.append(block_result["result"]["miner"])
        except:
            print("Error")
            print(block_result)

        for transaction in block_result['result']['transactions']:
            receiver = transaction['to']
            sender = transaction['from']
            amount = transaction['value']
            type_tx = transaction['type']
            temp_row = [index, sender, receiver, amount, type_tx]
            transactions.append(temp_row)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    transactions_file = output_dir / f"{min_block}_to_{max_block}_transactions.csv"
    miners_file = output_dir / f"{min_block}_to_{max_block}_miners.csv"

    with transactions_file.open('w', newline='') as out_file:
        write = csv.writer(out_file)
        write.writerow(['Block Number', "Sender", "Receiver", "Value", "Type"])
        write.writerows(transactions)
    
    with miners_file.open('w', newline='') as out_file:
        write = csv.writer(out_file)
        write.writerow(['miners'])
        write.writerow(miners)

    return str(transactions_file), str(miners_file)


def generate_triple_paths(transactions_file, exchange_file, miner_file):
    # import and filter data
    addr_exchanges = pd.read_csv(exchange_file)[' address'].str.lower()
    addr_miners = pd.read_csv(miner_file)
    tx_df = pd.read_csv(transactions_file, dtype={"Value": str})

    # identify possible deposits
    tx_df['Sender'] = tx_df['Sender'].str.lower()
    tx_df['Receiver'] = tx_df['Receiver'].str.lower()

    possible_deposit_tx = tx_df[~tx_df['Sender'].isin(addr_exchanges) & tx_df['Receiver'].isin(addr_exchanges)]
    possible_deposits = possible_deposit_tx['Sender']

    # possible starting points are not exchanges or miners and send to a deposit
    starting_transactions = tx_df[~tx_df['Sender'].isin(addr_exchanges) & ~tx_df['Sender'].isin(addr_miners) & tx_df['Receiver'].isin(possible_deposits)]

    edge_set = []

    # loop through the possible starting addresses to determine which go to possible deposit addresses and use those transactions to construct an edge
    for index, start_tx in starting_transactions.iterrows():
        # identify transactions that start at that deposit address
        to_deposit_tx = possible_deposit_tx[possible_deposit_tx['Sender'] == start_tx['Receiver']]
        for index, deposit_tx in to_deposit_tx.iterrows():
            tempObj = TripleEdge(start_tx, deposit_tx)
            edge_set.append(tempObj)

    return edge_set, possible_deposits

# dictionary based dfs
def wcc(G):
    visited = dict.fromkeys(G.keys(), False)
    components = dict.fromkeys(G.keys(), None)
    comp_num = 0

    def explore(node):
        visited[node] = True
        for adj_node in G[node]:
            if not visited[adj_node]:
                components[adj_node] = comp_num
                explore(adj_node)

    for node in G.keys():
        if not visited[node]:
            components[node] = comp_num
            explore(node)
            comp_num += 1
    
    return comp_num, components
    
    
def dar_heuristic_alg(edges, deposit_addr_list, a_max=1, t_max=10000):
    exchange_entities = {}
    user_entities = {}

    for edge in edges:
        if edge.type_1 == edge.type_2 and edge.value_1 - edge.value_2 <= a_max and edge.block_2 - edge.block_1 <= t_max:
            exchange_entities.setdefault(edge.deposit, []).append(edge.exchange)
            exchange_entities.setdefault(edge.exchange, []).append(edge.deposit)
            user_entities.setdefault(edge.sender, []).append(edge.deposit)
            user_entities.setdefault(edge.deposit, []).append(edge.sender)
    
    num_exchange, exchange_map = wcc(exchange_entities)
    num_user, user_map = wcc(user_entities)
    user_map = {key: value for key, value in user_map.items() if key not in deposit_addr_list}

    return num_exchange, exchange_map, num_user, user_map

def generate_bar_chart(user_dict):
    entities = Counter(list(user_dict.values()))

    plt.bar(range(len(list(entities.keys()))), list(entities.values()), tick_label=list(entities.keys()), label="Entities")
    plt.legend()
    plt.show()

def save_user_map(user_map, output_file):
    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with output_file.open('w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=user_map.keys())
        writer.writeheader()
        writer.writerow(user_map)


def start_complete(block_start, block_end, exchanges=DEFAULT_EXCHANGES,
                   amount_diff=0.01, block_diff=3200,
                   output_dir=PROCESSED_DATA_DIR, show_plot=True):
    start_time = time.time()
    
    transactions, miners = asyncio.run(generate_transaction_data(block_start, block_end, output_dir=output_dir))
    print("Data retrieved. Building graph...")

    edges, deposit_addr_list = generate_triple_paths(transactions, exchanges, miners)
    print('Graph generated. Running deposit address reuse heuristic...')

    num_ex, exchange_out, num_users, user_out = dar_heuristic_alg(edges, deposit_addr_list, amount_diff, block_diff)

    print("Exchanges identified: ", num_ex)
    print("Users identified: ", num_users)
    
    fileout = Path(output_dir) / f"{block_start}_to_{block_end}_user_map.csv"
    save_user_map(user_out, fileout)

    print("User map saved to", fileout)
    if num_users > 0 and show_plot:
        generate_bar_chart(user_out)
    end_time = time.time()

    print("Runtime:", end_time - start_time)

def sync_gather_val_api(addr, api_key=API_KEY):
    url = f"https://api.etherscan.io/v2/api?chainid=1&module=account&action=balance&address={addr}&tag=latest&apikey={api_key}"
    call = req.get(url)
    return float(call.json().get('result'))

async def gather_val_api(client, addr, api_key=API_KEY):
    url = f"https://api.etherscan.io/v2/api?chainid=1&module=account&action=balance&address={addr}&tag=latest&apikey={api_key}"
    call = await client.get(url)
    return float(call.json().get('result'))

async def run_requests(client, label, df, api_key=API_KEY):
    jobs = [partial(gather_val_api, client, addr) for addr in df[label]]
    tasks = await aiometer.run_all(jobs, max_per_second=5)
    return tasks

async def gather_user(start_addr, user_map_file, api_key=API_KEY):
    df = pd.read_csv(user_map_file)
    value = 0

    # if we find that user in a column, sum the column value and return
    for label in df.columns:
        if (df[label] == start_addr).any():
            async with httpx.AsyncClient() as client:
                tasks = await run_requests(client, label, df)
            value = sum(tasks)
            return value

    # if not found, just return the value of that one account
    value += sync_gather_val_api(start_addr)
    return value

def start_from_csv(transactions, miners, exchanges=DEFAULT_EXCHANGES,
                   amount_diff=0.01, block_diff=3200,
                   output_dir=PROCESSED_DATA_DIR, show_plot=True):
    start_time = time.time()

    edges, deposit_addr_list = generate_triple_paths(transactions, exchanges, miners)
    print('Graph generated. Running deposit address reuse heuristic...')

    num_ex, exchange_out, num_users, user_out = dar_heuristic_alg(edges, deposit_addr_list, amount_diff, block_diff)

    print("Exchanges identified: ", num_ex)
    print("Users identified: ", num_users)
    
    name = Path(transactions).stem.removesuffix('_transactions')
    fileout = Path(output_dir) / f"{name}_user_map.csv"
    save_user_map(user_out, fileout)

    print("User map saved to", fileout)
    if num_users > 0 and show_plot:
        generate_bar_chart(user_out)
    end_time = time.time()

    print("Runtime:", end_time - start_time)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Cluster Ethereum addresses using deposit address reuse.")
    commands = parser.add_subparsers(dest="command", required=True)

    start_parser = commands.add_parser("start", help="Collect blocks and run the clustering heuristic.")
    start_parser.add_argument("min_block", type=int)
    start_parser.add_argument("max_block", type=int, help="Exclusive upper block bound.")
    start_parser.add_argument("exchange_file", nargs="?", type=Path, default=DEFAULT_EXCHANGES)
    start_parser.add_argument("amount_difference", nargs="?", type=float, default=0.01)
    start_parser.add_argument("block_difference", nargs="?", type=int, default=3200)

    csv_parser = commands.add_parser("csv", help="Cluster existing transaction CSVs without API access.")
    csv_parser.add_argument("transaction_file", type=Path)
    csv_parser.add_argument("miner_file", type=Path)
    csv_parser.add_argument("--exchange-file", type=Path, default=DEFAULT_EXCHANGES)
    csv_parser.add_argument("--amount-difference", type=float, default=0.01)
    csv_parser.add_argument("--block-difference", type=int, default=3200)

    tx_parser = commands.add_parser("tx", help="Collect transaction and miner CSVs for a block range.")
    tx_parser.add_argument("min_block", type=int)
    tx_parser.add_argument("max_block", type=int, help="Exclusive upper block bound.")

    for command_parser in (start_parser, csv_parser, tx_parser):
        command_parser.add_argument("--output-dir", type=Path, default=PROCESSED_DATA_DIR,
                                    help="Output directory (default: this repository's data/processed).")
    for command_parser in (start_parser, csv_parser):
        command_parser.add_argument("--no-plot", action="store_true", help="Skip the interactive bar chart.")

    args = parser.parse_args(argv)
    if args.command in ("start", "tx"):
        if args.min_block < 0 or args.max_block <= args.min_block:
            parser.error("Use a nonnegative min_block and a max_block greater than min_block.")
        if not API_KEY:
            parser.error("Set ETHERSCAN_API_KEY before collecting live data.")

    if args.command == "csv":
        start_from_csv(args.transaction_file, args.miner_file, args.exchange_file,
                       args.amount_difference, args.block_difference,
                       output_dir=args.output_dir, show_plot=not args.no_plot)
    elif args.command == "start":
        start_complete(args.min_block, args.max_block, args.exchange_file,
                       args.amount_difference, args.block_difference,
                       output_dir=args.output_dir, show_plot=not args.no_plot)
    else:
        transactions, miners = asyncio.run(generate_transaction_data(
            args.min_block, args.max_block, output_dir=args.output_dir))
        print("Transaction data saved to", transactions)
        print("Miner data saved to", miners)


if __name__ == "__main__":
    main()
