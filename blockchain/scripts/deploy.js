const hre = require("hardhat");

async function main() {
  const Alerts = await hre.ethers.getContractFactory("Alerts");
  const alerts = await Alerts.deploy();
  await alerts.waitForDeployment();

  const address = alerts.target;
  console.log("Alerts deployed to:", address);

  // Persist address and artifact path for clients
  const fs = require("fs");
  const path = require("path");
  const outPath = path.join(__dirname, "..", "deployed.json");
  const artifactPath = path.join(
    __dirname,
    "..",
    "artifacts",
    "contracts",
    "Alerts.sol",
    "Alerts.json"
  );
  const payload = { address, artifactPath };
  fs.writeFileSync(outPath, JSON.stringify(payload, null, 2));
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
