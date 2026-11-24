<?php
/**
 * Endpoint: GET /api/meetings.php
 * Mendapatkan senarai semua mesyuarat yang telah direkodkan
 */

require_once __DIR__ . '/../config/cors.php';
require_once __DIR__ . '/../config/database.php';

if ($_SERVER['REQUEST_METHOD'] !== 'GET') {
    sendJsonResponse(405, ['status' => 'error', 'message' => 'Kaedah HTTP tidak dibenarkan. Gunakan GET.']);
}

$db = (new Database())->getConnection();

$search = isset($_GET['q']) ? trim($_GET['q']) : '';
$limit = isset($_GET['limit']) ? max(1, min(100, (int)$_GET['limit'])) : 20;
$page = isset($_GET['page']) ? max(1, (int)$_GET['page']) : 1;
$offset = ($page - 1) * $limit;

try {
    $whereSql = '';
    $params = [];

    if ($search !== '') {
        $whereSql = "WHERE m.title LIKE :search OR m.executive_summary LIKE :search";
        $params[':search'] = "%{$search}%";
    }

    // Kira jumlah keseluruhan
    $countStmt = $db->prepare("SELECT COUNT(*) as total FROM meetings m {$whereSql}");
    $countStmt->execute($params);
    $totalRecords = (int)$countStmt->fetch()['total'];

    // Dapatkan senarai mesyuarat beserta jumlah action items
    $query = "
        SELECT 
            m.id,
            m.title,
            m.audio_filename,
            m.audio_path,
            m.duration_seconds,
            m.language,
            SUBSTRING(m.executive_summary, 1, 250) AS summary_preview,
            m.created_at,
            COUNT(a.id) AS total_action_items,
            SUM(CASE WHEN a.status = 'completed' THEN 1 ELSE 0 END) AS completed_action_items
        FROM meetings m
        LEFT JOIN action_items a ON m.id = a.meeting_id
        {$whereSql}
        GROUP BY m.id
        ORDER BY m.created_at DESC
        LIMIT :limit OFFSET :offset
    ";

    $stmt = $db->prepare($query);
    foreach ($params as $key => $val) {
        $stmt->bindValue($key, $val, PDO::PARAM_STR);
    }
    $stmt->bindValue(':limit', $limit, PDO::PARAM_INT);
    $stmt->bindValue(':offset', $offset, PDO::PARAM_INT);
    $stmt->execute();
    $meetings = $stmt->fetchAll();

    sendJsonResponse(200, [
        'status' => 'success',
        'pagination' => [
            'total'        => $totalRecords,
            'page'         => $page,
            'limit'        => $limit,
            'total_pages'  => ceil($totalRecords / $limit)
        ],
        'data' => $meetings
    ]);

} catch (Exception $e) {
    sendJsonResponse(500, [
        'status'  => 'error',
        'message' => 'Ralat semasa mendapatkan senarai mesyuarat: ' . $e->getMessage()
    ]);
}
