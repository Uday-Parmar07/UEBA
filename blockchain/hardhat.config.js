const path = require("path");
require("dotenv").config({ path: path.join(__dirname, ".env") });
require("@nomicfoundation/hardhat-toolbox");

const {
  AZURE_HARDHAT_RPC_URL,
  AZURE_PRIVATE_KEY,
  AZURE_CHAIN_ID,
} = process.env;

module.exports = {
  solidity: {
    version: "0.8.20",
    settings: {
      optimizer: { enabled: true, runs: 200 },
    },
  },
  paths: {
    sources: path.join(__dirname, "contracts"),
    tests: path.join(__dirname, "test"),
    cache: path.join(__dirname, "cache"),
    artifacts: path.join(__dirname, "artifacts"),
    scripts: path.join(__dirname, "scripts"),
  },
  networks: {
    hardhat: {},
    localhost: {
      url: "http://127.0.0.1:8545",
    },
    localhostAlt: {
      url: "http://127.0.0.1:8546",
    },
    azureVm: {
      url: AZURE_HARDHAT_RPC_URL || "http://127.0.0.1:8545",
      chainId: AZURE_CHAIN_ID ? Number(AZURE_CHAIN_ID) : 31337,
      accounts: AZURE_PRIVATE_KEY ? [AZURE_PRIVATE_KEY] : undefined,
    },
  },
};