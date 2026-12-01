<?php
/**
 * Skrip CLI / Pengimport Terus Fail .json
 * Cara guna: php import_json.php "C:\Users\user\Downloads\transcript.json"
 */

if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit('Forbidden: CLI execution only.');
}

require_once __DIR__ . '/config/database.php';
require_once __DIR__ . '/services/AIServiceClient.php';
require_once __DIR__ . '/services/JsonTranscriptParser.php';

$filePath = $argv[1] ?? 'C:\Users\user\Downloads\transcript.json';

if (!file_exists($filePath)) {
    die("[RALAT] Fail .json tidak ditemui di: {$filePath}\n");
}

echo "========================================================\n";
echo "      MENGIMPORT FAIL TRANSKRIP JSON (.JSON)            \n";
echo "========================================================\n\n";

echo "[1/4] Membaca & menghuraikan fail: {$filePath}...\n";
$content = file_get_contents($filePath);
$jsonData = JsonTranscriptParser::parse($content);

$totalSegs = count($jsonData['segments']);
$duration = $jsonData['duration'];
echo "      Jumlah segmen dikesan: {$totalSegs}\n";
echo "      Anggaran durasi: {$duration} saat\n";
echo "      Panjang teks: " . strlen($jsonData['transcript']) . " aksara\n\n";

echo "[2/4] Menghantar transkrip ke Ollama (Qwen 3) untuk dijana rumusan...\n";
$aiClient = new AIServiceClient();

try {
    $aiResult = $aiClient->summarizeText($jsonData['transcript'], $jsonData['segments']);
    echo "      Berjaya menerima minit mesyuarat daripada Qwen!\n\n";
} catch (Exception $e) {
    die("[RALAT AI]: " . $e->getMessage() . "\nPastikan pelayan Python FastAPI aktif (port 8000).\n");
}

echo "[3/4] Menyimpan ke pangkalan data MySQL (plaud_db)...\n";
$minutes = $aiResult['meeting_minutes'] ?? [];
$title = $minutes['title'] ?? 'Transkrip JSON: ' . basename($filePath);
$db = (new Database())->getConnection();

try {
    $db->beginTransaction();

    $stmt = $db->prepare("
        INSERT INTO meetings (
            title, audio_filename, audio_path, duration_seconds,
            language, full_transcript, executive_summary,
            key_discussion_points, decisions_made, segments
        ) VALUES (
            :title, :audio_filename, :audio_path, :duration_seconds,
            :language, :full_transcript, :executive_summary,
            :key_discussion_points, :decisions_made, :segments
        )
    ");

    $stmt->execute([
        ':title'                 => $title,
        ':audio_filename'        => basename($filePath),
        ':audio_path'            => '',
        ':duration_seconds'      => $duration,
        ':language'              => 'ms',
        ':full_transcript'       => $jsonData['transcript'],
        ':executive_summary'     => $minutes['executive_summary'] ?? '',
        ':key_discussion_points' => json_encode($minutes['key_discussion_points'] ?? [], JSON_UNESCAPED_UNICODE),
        ':decisions_made'        => json_encode($minutes['decisions_made'] ?? [], JSON_UNESCAPED_UNICODE),
        ':segments'              => json_encode($jsonData['segments'], JSON_UNESCAPED_UNICODE)
    ]);

    $meetingId = (int)$db->lastInsertId();

    if (!empty($minutes['action_items'])) {
        $itemStmt = $db->prepare("
            INSERT INTO action_items (meeting_id, task, assignee, deadline, status)
            VALUES (:meeting_id, :task, :assignee, :deadline, 'pending')
        ");
        foreach ($minutes['action_items'] as $item) {
            $itemStmt->execute([
                ':meeting_id' => $meetingId,
                ':task'       => $item['task'] ?? '',
                ':assignee'   => $item['assignee'] ?? 'Unassigned',
                ':deadline'   => $item['deadline'] ?? 'TBD'
            ]);
        }
    }

    $db->commit();
    echo "      Berjaya disimpan dengan ID Mesyuarat: {$meetingId}\n\n";

} catch (Exception $e) {
    $db->rollBack();
    die("[RALAT DATABASE]: " . $e->getMessage() . "\n");
}

echo "[4/4] SELESAI!\n";
echo "========================================================\n";
echo "Tajuk: {$title}\n";
echo "Rumusan: " . ($minutes['executive_summary'] ?? '') . "\n";
echo "========================================================\n\n";
$projectDir = basename(dirname(__DIR__));
$encodedProjectDir = rawurlencode($projectDir);
echo "Buka pelayar anda di: http://localhost/{$encodedProjectDir}/frontend/\n";
echo "atau eksport PDF di: http://localhost/{$encodedProjectDir}/backend/api/export_pdf.php?id={$meetingId}\n";
