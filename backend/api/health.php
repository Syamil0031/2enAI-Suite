<?php
/**
 * Endpoint: GET /api/health.php
 * Memeriksa status sambungan MySQL dan Python AI Microservice
 */

require_once __DIR__ . '/../config/cors.php';
require_once __DIR__ . '/../config/database.php';
require_once __DIR__ . '/../services/AIServiceClient.php';

$dbStatus = false;
try {
    $db = (new Database())->getConnection(true);
    $dbStatus = true;
} catch (Exception $e) {
    $dbStatus = false;
}

$aiClient = new AIServiceClient();
$aiStatus = $aiClient->checkHealth();

$overallStatus = ($dbStatus && $aiStatus) ? 'online' : 'partial';

sendJsonResponse(200, [
    'status'     => $overallStatus,
    'database'   => $dbStatus,
    'ai_service' => $aiStatus
]);
