<?php
/**
 * Endpoint: GET /api/export_pdf.php?id={meeting_id}&mode={I|D}
 * Menjana dokumen PDF minit mesyuarat menggunakan TCPDF
 */

require_once __DIR__ . '/../config/database.php';
require_once __DIR__ . '/../services/PDFReportGenerator.php';

$meetingId = isset($_GET['id']) ? (int)$_GET['id'] : 0;
$mode = (isset($_GET['mode']) && strtoupper($_GET['mode']) === 'D') ? 'D' : 'I';

if ($meetingId <= 0) {
    http_response_code(400);
    echo "Ralat: Parameter ID mesyuarat tidak sah.";
    exit;
}

$db = (new Database())->getConnection();

try {
    // 1. Dapatkan maklumat mesyuarat
    $stmt = $db->prepare("SELECT * FROM meetings WHERE id = :id");
    $stmt->execute([':id' => $meetingId]);
    $meeting = $stmt->fetch();

    if (!$meeting) {
        http_response_code(404);
        echo "Ralat: Mesyuarat dengan ID {$meetingId} tidak ditemui.";
        exit;
    }

    // 2. Decode medan-medan JSON
    $meeting['key_discussion_points'] = json_decode($meeting['key_discussion_points'] ?? '[]', true) ?: [];
    $meeting['decisions_made'] = json_decode($meeting['decisions_made'] ?? '[]', true) ?: [];
    $meeting['segments'] = json_decode($meeting['segments'] ?? '[]', true) ?: [];

    // 3. Dapatkan senarai tindakan (action items)
    $itemStmt = $db->prepare("SELECT * FROM action_items WHERE meeting_id = :id ORDER BY id ASC");
    $itemStmt->execute([':id' => $meetingId]);
    $meeting['action_items'] = $itemStmt->fetchAll();

    // 4. Jana PDF
    $generator = new PDFReportGenerator();
    $generator->generateMeetingMinutes($meeting, $mode);

} catch (Exception $e) {
    http_response_code(500);
    echo "Ralat semasa menjana PDF: " . $e->getMessage();
}
