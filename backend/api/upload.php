<?php
/**
 * Endpoint: POST /api/upload.php
 * Menerima fail audio, menghantar ke Python AI Microservice, dan menyimpan ke MySQL
 */

// Naikkan had masa pelaksanaan PHP (UniServer default 30s -> 300s)
@set_time_limit(300);
@ini_set('max_execution_time', '300');
@ini_set('memory_limit', '512M');

require_once __DIR__ . '/../config/cors.php';
require_once __DIR__ . '/../config/database.php';
require_once __DIR__ . '/../services/AIServiceClient.php';
require_once __DIR__ . '/../services/VttParser.php';
require_once __DIR__ . '/../services/JsonTranscriptParser.php';

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    sendJsonResponse(405, ['status' => 'error', 'message' => 'Kaedah HTTP tidak dibenarkan. Gunakan POST.']);
}

// 1. Validasi muat naik fail
if (!isset($_FILES['audio']) || $_FILES['audio']['error'] !== UPLOAD_ERR_OK) {
    sendJsonResponse(400, [
        'status'  => 'error',
        'message' => 'Tiada fail yang sah diterima. Kod ralat: ' . ($_FILES['audio']['error'] ?? 'NONE')
    ]);
}

$uploadedFile = $_FILES['audio'];
$originalName = $uploadedFile['name'];
$tmpPath = $uploadedFile['tmp_name'];
$fileSize = $uploadedFile['size'];
$ext = strtolower(pathinfo($originalName, PATHINFO_EXTENSION));

$allowedExts = ['mp3', 'wav', 'm4a', 'webm', 'ogg', 'vtt', 'json'];
if (!in_array($ext, $allowedExts, true)) {
    sendJsonResponse(400, [
        'status'  => 'error',
        'message' => 'Format tidak disokong. Dibenarkan: ' . implode(', ', $allowedExts)
    ]);
}

// 2. Cipta folder uploads jika belum wujud
$uploadDir = __DIR__ . '/../uploads/audio/';
if (!is_dir($uploadDir)) {
    mkdir($uploadDir, 0777, true);
}

// Jana nama fail unik
$prefix = ($ext === 'vtt' ? 'vtt_' : ($ext === 'json' ? 'json_' : 'rec_'));
$newFilename = $prefix . date('Ymd_His') . '_' . bin2hex(random_bytes(4)) . '.' . $ext;
$targetPath = $uploadDir . $newFilename;

if (!move_uploaded_file($tmpPath, $targetPath)) {
    sendJsonResponse(500, [
        'status'  => 'error',
        'message' => 'Gagal memindahkan fail ke direktori storan server.'
    ]);
}

// 3. Panggil Python AI Microservice untuk transkripsi & rumusan LLM
$aiClient = new AIServiceClient();
$language = $_POST['language'] ?? 'ms';
$customTitle = !empty($_POST['custom_title']) ? trim($_POST['custom_title']) : null;
$isTranscriptOnly = in_array($ext, ['vtt', 'json'], true);

try {
    if ($ext === 'vtt') {
        $content = file_get_contents($targetPath);
        $parsedData = VttParser::parse($content);
        $aiResult = $aiClient->summarizeText($parsedData['transcript'], $parsedData['segments'], $customTitle);
        $aiResult['duration_seconds'] = $parsedData['duration'];
        $aiResult['language'] = $language ?: 'ms';
        if (is_file($targetPath)) unlink($targetPath);
    } elseif ($ext === 'json') {
        $content = file_get_contents($targetPath);
        $parsedData = JsonTranscriptParser::parse($content);
        $aiResult = $aiClient->summarizeText($parsedData['transcript'], $parsedData['segments'], $customTitle);
        $aiResult['duration_seconds'] = $parsedData['duration'];
        $aiResult['language'] = $language ?: 'ms';
        if (is_file($targetPath)) unlink($targetPath);
    } else {
        $finfo = finfo_open(FILEINFO_MIME_TYPE);
        $detectedMime = $finfo ? finfo_file($finfo, $targetPath) : '';
        if ($finfo) finfo_close($finfo);
        $mimeType = $detectedMime ?: ($uploadedFile['type'] ?: 'audio/mpeg');
        $aiResult = $aiClient->processAudio($targetPath, $mimeType, $language);
    }
} catch (Exception $e) {
    if (is_file($targetPath)) {
        unlink($targetPath);
    }
    sendJsonResponse(502, [
        'status'  => 'error',
        'message' => 'Ralat memproses fail dengan AI: ' . $e->getMessage()
    ]);
}

// 4. Ekstrak data daripada respons AI
$minutes = $aiResult['meeting_minutes'] ?? [];
$title = !empty($_POST['custom_title']) ? trim($_POST['custom_title']) : ($minutes['title'] ?? 'Mesyuarat Tanpa Tajuk');
$durationSeconds = $aiResult['duration_seconds'] ?? 0.0;
$detectedLanguage = $aiResult['language'] ?? 'auto';
$transcript = $aiResult['transcript'] ?? '';
$executiveSummary = $minutes['executive_summary'] ?? '';
$keyPointsJson = json_encode($minutes['key_discussion_points'] ?? [], JSON_UNESCAPED_UNICODE);
$decisionsJson = json_encode($minutes['decisions_made'] ?? [], JSON_UNESCAPED_UNICODE);
$segmentsJson = json_encode($aiResult['segments'] ?? [], JSON_UNESCAPED_UNICODE);
$actionItems = $minutes['action_items'] ?? [];

// 5. Simpan ke Pangkalan Data MySQL menggunakan PDO Transaction
$db = (new Database())->getConnection();

try {
    $db->beginTransaction();

    // Masukkan ke jadual meetings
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

    $relativeAudioPath = $isTranscriptOnly ? '' : ('uploads/audio/' . $newFilename);
    $stmt->execute([
        ':title'                 => $title,
        ':audio_filename'        => $originalName,
        ':audio_path'            => $relativeAudioPath,
        ':duration_seconds'      => $durationSeconds,
        ':language'              => $detectedLanguage,
        ':full_transcript'       => $transcript,
        ':executive_summary'     => $executiveSummary,
        ':key_discussion_points' => $keyPointsJson,
        ':decisions_made'        => $decisionsJson,
        ':segments'              => $segmentsJson
    ]);

    $meetingId = (int)$db->lastInsertId();

    // Masukkan senarai Action Items jika ada
    if (!empty($actionItems)) {
        $itemStmt = $db->prepare("
            INSERT INTO action_items (meeting_id, task, assignee, deadline, status)
            VALUES (:meeting_id, :task, :assignee, :deadline, 'pending')
        ");

        foreach ($actionItems as $item) {
            $task = $item['task'] ?? '';
            $assignee = $item['assignee'] ?? 'Unassigned';
            $deadline = $item['deadline'] ?? 'TBD';

            if (!empty($task)) {
                $itemStmt->execute([
                    ':meeting_id' => $meetingId,
                    ':task'       => $task,
                    ':assignee'   => $assignee,
                    ':deadline'   => $deadline
                ]);
            }
        }
    }

    $db->commit();

    sendJsonResponse(201, [
        'status'     => 'success',
        'message'    => 'Mesyuarat berjaya diproses dan disimpan.',
        'meeting_id' => $meetingId,
        'data'       => [
            'id'                => $meetingId,
            'title'             => $title,
            'duration_seconds'  => $durationSeconds,
            'language'          => $detectedLanguage,
            'audio_url'         => $relativeAudioPath,
            'executive_summary' => $executiveSummary,
            'action_items_count'=> count($actionItems)
        ]
    ]);

} catch (Exception $e) {
    $db->rollBack();
    if (!$isTranscriptOnly && is_file($targetPath)) {
        unlink($targetPath);
    }
    sendJsonResponse(500, [
        'status'  => 'error',
        'message' => 'Gagal menyimpan rekod ke MySQL: ' . $e->getMessage()
    ]);
}
