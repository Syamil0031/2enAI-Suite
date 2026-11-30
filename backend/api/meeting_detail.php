<?php
/**
 * Endpoint: /api/meeting_detail.php
 * GET ?id={id}    -> Mendapatkan maklumat terperinci satu mesyuarat
 * DELETE ?id={id} -> Memadam mesyuarat dan fail audio fizikal
 */

require_once __DIR__ . '/../config/cors.php';
require_once __DIR__ . '/../config/database.php';

$method = $_SERVER['REQUEST_METHOD'];
$meetingId = isset($_GET['id']) ? (int)$_GET['id'] : 0;

if ($meetingId <= 0) {
    sendJsonResponse(400, ['status' => 'error', 'message' => 'Parameter ID mesyuarat diperlukan.']);
}

$db = (new Database())->getConnection();

if ($method === 'GET') {
    try {
        // Dapatkan data utama mesyuarat
        $stmt = $db->prepare("SELECT * FROM meetings WHERE id = :id");
        $stmt->execute([':id' => $meetingId]);
        $meeting = $stmt->fetch();

        if (!$meeting) {
            sendJsonResponse(404, ['status' => 'error', 'message' => 'Mesyuarat tidak ditemui.']);
        }

        // Decode medan-medan JSON
        $meeting['key_discussion_points'] = json_decode($meeting['key_discussion_points'] ?? '[]', true) ?: [];
        $meeting['decisions_made'] = json_decode($meeting['decisions_made'] ?? '[]', true) ?: [];
        $meeting['segments'] = json_decode($meeting['segments'] ?? '[]', true) ?: [];

        // Dapatkan semua tindakan (action items)
        $itemStmt = $db->prepare("SELECT * FROM action_items WHERE meeting_id = :id ORDER BY id ASC");
        $itemStmt->execute([':id' => $meetingId]);
        $meeting['action_items'] = $itemStmt->fetchAll();

        sendJsonResponse(200, [
            'status' => 'success',
            'data'   => $meeting
        ]);

    } catch (Exception $e) {
        sendJsonResponse(500, ['status' => 'error', 'message' => 'Ralat pangkalan data: ' . $e->getMessage()]);
    }

} elseif ($method === 'DELETE') {
    try {
        // Dapatkan maklumat fail sebelum dipadam
        $stmt = $db->prepare("SELECT audio_path FROM meetings WHERE id = :id");
        $stmt->execute([':id' => $meetingId]);
        $meeting = $stmt->fetch();

        if (!$meeting) {
            sendJsonResponse(404, ['status' => 'error', 'message' => 'Mesyuarat tidak ditemui.']);
        }

        // Padam rekod dari pangkalan data (action_items akan terpadam secara automatik melalui ON DELETE CASCADE)
        $delStmt = $db->prepare("DELETE FROM meetings WHERE id = :id");
        $delStmt->execute([':id' => $meetingId]);

        // Padam fail audio fizikal jika wujud dan merupakan fail sebenar dalam uploads/audio/
        if (!empty($meeting['audio_path'])) {
            $normalizedAudioPath = str_replace('\\', '/', trim((string)$meeting['audio_path']));
            if (strpos($normalizedAudioPath, '..') === false && strpos($normalizedAudioPath, 'uploads/audio/') === 0) {
                $baseDir = realpath(__DIR__ . '/../uploads/audio');
                $audioFullPath = realpath(__DIR__ . '/../' . $normalizedAudioPath);
                if (
                    $baseDir !== false
                    && $audioFullPath !== false
                    && strpos($audioFullPath, $baseDir . DIRECTORY_SEPARATOR) === 0
                    && is_file($audioFullPath)
                ) {
                    unlink($audioFullPath);
                }
            }
        }

        sendJsonResponse(200, [
            'status'  => 'success',
            'message' => 'Mesyuarat dan fail audio berjaya dipadam.'
        ]);

    } catch (Exception $e) {
        sendJsonResponse(500, ['status' => 'error', 'message' => 'Gagal memadam mesyuarat: ' . $e->getMessage()]);
    }

} else {
    sendJsonResponse(405, ['status' => 'error', 'message' => 'Kaedah HTTP tidak dibenarkan.']);
}
