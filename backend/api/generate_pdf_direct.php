<?php
/**
 * Endpoint: POST /api/generate_pdf_direct.php
 * Menerima data minit mesyuarat dalam format JSON dan terus menjana fail PDF
 */

require_once __DIR__ . '/../config/cors.php';
require_once __DIR__ . '/../services/PDFReportGenerator.php';

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    sendJsonResponse(405, ['status' => 'error', 'message' => 'Kaedah HTTP tidak dibenarkan. Gunakan POST.']);
}

$rawInput = file_get_contents('php://input');
$data = json_decode($rawInput, true);

if (!$data) {
    sendJsonResponse(400, ['status' => 'error', 'message' => 'Format JSON tidak sah atau tiada data diterima.']);
}

$pdfDir = __DIR__ . '/../uploads/pdf/';
if (!is_dir($pdfDir)) {
    mkdir($pdfDir, 0777, true);
}

$title = $data['title'] ?? 'Minit Mesyuarat Eksekutif';
$safeTitle = preg_replace('/[^A-Za-z0-9_\-]/', '_', $title);
$filename = 'PLAUD_Minit_' . date('Ymd_His') . '_' . $safeTitle . '.pdf';
$targetPath = $pdfDir . $filename;

$meetingData = [
    'id'                    => time(),
    'title'                 => $title,
    'created_at'            => date('Y-m-d H:i:s'),
    'duration_seconds'      => $data['duration_seconds'] ?? 0.0,
    'language'              => $data['language'] ?? 'ms',
    'executive_summary'     => $data['executive_summary'] ?? 'Tiada rumusan disediakan.',
    'key_discussion_points' => $data['key_discussion_points'] ?? [],
    'decisions_made'        => $data['decisions_made'] ?? [],
    'action_items'          => $data['action_items'] ?? [],
    'segments'              => $data['segments'] ?? []
];

try {
    $generator = new PDFReportGenerator();
    $pdfBinary = $generator->generateMeetingMinutes($meetingData, 'S');

    file_put_contents($targetPath, $pdfBinary);

    $protocol = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') ? "https://" : "http://";
    $host = $_SERVER['HTTP_HOST'] ?? 'localhost';
    $backendBase = dirname(dirname($_SERVER['SCRIPT_NAME'] ?? '/backend/api/generate_pdf_direct.php'));
    $backendBase = rtrim(str_replace('\\', '/', $backendBase), '/');
    $pathSegments = array_map('rawurlencode', explode('/', ltrim($backendBase, '/')));
    $encodedBackendBase = '/' . implode('/', $pathSegments);
    $downloadUrl = "{$protocol}{$host}{$encodedBackendBase}/uploads/pdf/{$filename}";

    sendJsonResponse(200, [
        'status'       => 'success',
        'message'      => 'Fail PDF minit mesyuarat berjaya dijana.',
        'filename'     => $filename,
        'pdf_url'      => $downloadUrl,
        'download_url' => $downloadUrl
    ]);

} catch (Exception $e) {
    sendJsonResponse(500, [
        'status'  => 'error',
        'message' => 'Gagal menjana PDF: ' . $e->getMessage()
    ]);
}
