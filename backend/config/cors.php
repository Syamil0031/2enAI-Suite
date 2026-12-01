<?php
/**
 * Header CORS & JSON Response Helper
 */

// Benarkan akses dari origin yang dibenarkan sahaja (konfigurasi melalui ALLOWED_ORIGINS)
$defaultAllowedOrigins = [
    'http://localhost',
    'http://127.0.0.1',
    'http://localhost:3080',
    'http://127.0.0.1:3080',
    'http://localhost:8000',
    'http://127.0.0.1:8000',
    'http://localhost:8001',
    'http://127.0.0.1:8001',
];
$envOriginsRaw = getenv('ALLOWED_ORIGINS');
$allowedOrigins = ($envOriginsRaw !== false && trim($envOriginsRaw) !== '')
    ? array_values(array_filter(array_map('trim', explode(',', $envOriginsRaw))))
    : $defaultAllowedOrigins;

$requestOrigin = $_SERVER['HTTP_ORIGIN'] ?? '';
if ($requestOrigin !== '' && in_array($requestOrigin, $allowedOrigins, true)) {
    header("Access-Control-Allow-Origin: " . $requestOrigin);
    header("Vary: Origin");
}
header("Access-Control-Allow-Methods: GET, POST, PUT, PATCH, DELETE, OPTIONS");
header("Access-Control-Allow-Headers: Content-Type, Authorization, X-Requested-With");
header("Content-Type: application/json; charset=UTF-8");

// Mengendalikan permintaan Preflight OPTIONS oleh pelayar
if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit;
}

function sendJsonResponse(int $statusCode, array $data): void {
    http_response_code($statusCode);
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT);
    exit;
}
