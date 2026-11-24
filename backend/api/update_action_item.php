<?php
/**
 * Endpoint: POST / PATCH /api/update_action_item.php
 * Mengemas kini status Action Item (pending <-> completed)
 */

require_once __DIR__ . '/../config/cors.php';
require_once __DIR__ . '/../config/database.php';

$rawInput = file_get_contents('php://input');
$data = json_decode($rawInput, true);

if (!$data) {
    $data = $_POST;
}

$itemId = isset($data['id']) ? (int)$data['id'] : 0;
$status = isset($data['status']) ? trim($data['status']) : '';

if ($itemId <= 0 || !in_array($status, ['pending', 'completed'], true)) {
    sendJsonResponse(400, [
        'status'  => 'error',
        'message' => 'Parameter id dan status (pending / completed) diperlukan.'
    ]);
}

$db = (new Database())->getConnection();

try {
    $checkStmt = $db->prepare("SELECT id FROM action_items WHERE id = :id");
    $checkStmt->execute([':id' => $itemId]);
    if (!$checkStmt->fetch()) {
        sendJsonResponse(404, ['status' => 'error', 'message' => 'Item tindakan tidak ditemui.']);
    }

    $stmt = $db->prepare("UPDATE action_items SET status = :status WHERE id = :id");
    $stmt->execute([
        ':status' => $status,
        ':id'     => $itemId
    ]);

    sendJsonResponse(200, [
        'status'  => 'success',
        'message' => 'Status tindakan berjaya dikemas kini.',
        'data'    => [
            'id'     => $itemId,
            'status' => $status
        ]
    ]);

} catch (Exception $e) {
    sendJsonResponse(500, [
        'status'  => 'error',
        'message' => 'Ralat mengemas kini tindakan: ' . $e->getMessage()
    ]);
}
