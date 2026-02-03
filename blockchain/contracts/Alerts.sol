// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title Alerts
 * @notice Immutable storage of UEBA alerts on-chain. Each alert is append-only.
 *         Supports referencing off-chain data (e.g., IPFS/Arweave hash) while
 *         preserving core metadata on-chain. Owner can authorize ingesters.
 */
contract Alerts {
    struct Alert {
        uint256 timestamp;      // block timestamp when recorded
        string userId;          // user identifier (opaque string)
        string department;      // department/category
        uint256 riskScore;      // 0-100 normalized risk score
        string reason;          // short reason code (e.g., failed_login_spike)
        string uri;             // optional off-chain URI/hash (ipfs://..., ar://...)
    }

    address public owner;
    mapping(address => bool) public ingesters; // authorized writers

    Alert[] private alerts;

    event AlertIngested(uint256 indexed id, string userId, string department, uint256 riskScore, string reason, string uri);
    event IngesterUpdated(address indexed ingester, bool allowed);

    modifier onlyOwner() {
        require(msg.sender == owner, "not owner");
        _;
    }

    modifier onlyAuthorized() {
        require(msg.sender == owner || ingesters[msg.sender], "not authorized");
        _;
    }

    constructor() {
        owner = msg.sender;
    }

    /**
     * @notice Authorize or revoke an ingester address.
     */
    function setIngester(address ingester, bool allowed) external onlyOwner {
        ingesters[ingester] = allowed;
        emit IngesterUpdated(ingester, allowed);
    }

    /**
     * @notice Append a new alert; immutable once stored.
     * @param userId Opaque user identifier
     * @param department Department/category string
     * @param riskScore Normalized 0-100 risk (uint)
     * @param reason Short reason code
     * @param uri Optional off-chain reference (IPFS/Arweave/HTTPS)
     * @return id The index of the stored alert
     */
    function appendAlert(
        string calldata userId,
        string calldata department,
        uint256 riskScore,
        string calldata reason,
        string calldata uri
    ) external onlyAuthorized returns (uint256 id) {
        Alert memory a = Alert({
            timestamp: block.timestamp,
            userId: userId,
            department: department,
            riskScore: riskScore,
            reason: reason,
            uri: uri
        });
        alerts.push(a);
        id = alerts.length - 1;
        emit AlertIngested(id, userId, department, riskScore, reason, uri);
    }

    /**
     * @notice Get alert count.
     */
    function getAlertCount() external view returns (uint256) {
        return alerts.length;
    }

    /**
     * @notice Read an alert by id.
     */
    function getAlert(uint256 id) external view returns (
        uint256 timestamp,
        string memory userId,
        string memory department,
        uint256 riskScore,
        string memory reason,
        string memory uri
    ) {
        require(id < alerts.length, "invalid id");
        Alert memory a = alerts[id];
        return (a.timestamp, a.userId, a.department, a.riskScore, a.reason, a.uri);
    }

    /**
     * @notice Batch read alerts in [start, end) range.
     */
    function getAlerts(uint256 start, uint256 end) external view returns (Alert[] memory out) {
        require(start <= end && end <= alerts.length, "range");
        uint256 n = end - start;
        out = new Alert[](n);
        for (uint256 i = 0; i < n; i++) {
            out[i] = alerts[start + i];
        }
    }
}
