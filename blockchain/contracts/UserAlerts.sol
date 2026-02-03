// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title UserAlerts
 * @notice Stores UEBA alerts per user and escalates severity to "critical"
 *         automatically if the same user is flagged multiple times.
 *         Emits events for off-chain indexing and provides read helpers.
 */
contract UserAlerts {
    enum Severity { Unknown, Low, Medium, High, Critical }

    struct Alert {
        uint256 timestamp;
        string userId;
        string department;
        uint256 riskScore; // 0-100
        Severity severity;
        string reason;      // short code (e.g., failed_login_spike)
        string uri;         // optional off-chain reference
    }

    address public owner;
    mapping(address => bool) public ingesters;

    // Per-user alert counts to drive auto-escalation
    mapping(string => uint256) public userAlertCount;

    Alert[] private alerts;

    event AlertRecorded(
        uint256 indexed id,
        string userId,
        string department,
        uint256 riskScore,
        Severity severity,
        string reason,
        string uri
    );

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

    function setIngester(address ingester, bool allowed) external onlyOwner {
        ingesters[ingester] = allowed;
        emit IngesterUpdated(ingester, allowed);
    }

    /**
     * @notice Append a new alert. If the user has prior alerts, severity escalates to Critical.
     * @param userId opaque user identifier
     * @param department text department/category
     * @param riskScore normalized 0-100
     * @param severity initial severity suggestion (Low/Medium/High)
     * @param reason short reason code
     * @param uri optional off-chain reference
     */
    function appendUserAlert(
        string calldata userId,
        string calldata department,
        uint256 riskScore,
        Severity severity,
        string calldata reason,
        string calldata uri
    ) external onlyAuthorized returns (uint256 id) {
        // Auto-escalation: if user already has an alert, mark as Critical
        if (userAlertCount[userId] > 0) {
            severity = Severity.Critical;
        }

        Alert memory a = Alert({
            timestamp: block.timestamp,
            userId: userId,
            department: department,
            riskScore: riskScore,
            severity: severity,
            reason: reason,
            uri: uri
        });
        alerts.push(a);
        userAlertCount[userId] += 1;

        id = alerts.length - 1;
        emit AlertRecorded(id, userId, department, riskScore, severity, reason, uri);
    }

    function getAlertCount() external view returns (uint256) {
        return alerts.length;
    }

    function getAlert(uint256 id) external view returns (
        uint256 timestamp,
        string memory userId,
        string memory department,
        uint256 riskScore,
        Severity severity,
        string memory reason,
        string memory uri
    ) {
        require(id < alerts.length, "invalid id");
        Alert memory a = alerts[id];
        return (a.timestamp, a.userId, a.department, a.riskScore, a.severity, a.reason, a.uri);
    }

    function getAlerts(uint256 start, uint256 end) external view returns (Alert[] memory out) {
        require(start <= end && end <= alerts.length, "range");
        uint256 n = end - start;
        out = new Alert[](n);
        for (uint256 i = 0; i < n; i++) {
            out[i] = alerts[start + i];
        }
    }

    function getUserAlertCount(string calldata userId) external view returns (uint256) {
        return userAlertCount[userId];
    }
}
