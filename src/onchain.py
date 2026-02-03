import json
import os
from typing import Any, Dict

from web3 import Web3


def _load_deployment(blockchain_dir: str) -> Dict[str, Any]:
    deployed_path = os.path.join(blockchain_dir, "deployed.json")
    with open(deployed_path, "r") as f:
        data = json.load(f)
    with open(data["artifactPath"], "r") as f:
        artifact = json.load(f)
    return {
        "address": data["address"],
        "abi": artifact["abi"],
    }


def get_contract(web3: Web3, blockchain_dir: str) -> Any:
    meta = _load_deployment(blockchain_dir)
    return web3.eth.contract(address=Web3.to_checksum_address(meta["address"]), abi=meta["abi"])


def append_alert(
    rpc_url: str,
    private_key: str,
    blockchain_dir: str,
    user_id: str,
    department: str,
    score: int,
    severity: str,
    metadata_json: str,
):
    web3 = Web3(Web3.HTTPProvider(rpc_url))
    acct = web3.eth.account.from_key(private_key)
    contract = get_contract(web3, blockchain_dir)

    nonce = web3.eth.get_transaction_count(acct.address)
    tx = contract.functions.appendAlert(user_id, department, int(score), severity, metadata_json).build_transaction({
        "from": acct.address,
        "nonce": nonce,
        "gas": 1_000_000,
        "maxFeePerGas": web3.to_wei("20", "gwei"),
        "maxPriorityFeePerGas": web3.to_wei("1", "gwei"),
    })

    signed = acct.sign_transaction(tx)
    # web3.py v6 uses `raw_transaction` instead of `rawTransaction`
    tx_hash = web3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = web3.eth.wait_for_transaction_receipt(tx_hash)
    return receipt.transactionHash.hex()
