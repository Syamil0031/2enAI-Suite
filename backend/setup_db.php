<?php
/**
 * Skrip Automasi Setup Pangkalan Data MySQL
 * CLI sahaja: php setup_db.php
 */

if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit('Forbidden: CLI execution only.');
}

// Muat backend/.env tempatan jika pemboleh ubah persekitaran belum ditetapkan
$envPath = __DIR__ . DIRECTORY_SEPARATOR . '.env';
if (is_file($envPath) && is_readable($envPath)) {
    $envLines = @file($envPath, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES);
    if (is_array($envLines)) {
        foreach ($envLines as $line) {
            $trimmed = trim($line);
            if ($trimmed === '' || str_starts_with($trimmed, '#') || !str_contains($trimmed, '=')) {
                continue;
            }
            [$k, $v] = explode('=', $trimmed, 2);
            $k = trim($k);
            $v = trim($v, " \t\n\r\0\x0B\"'");
            if ($k !== '' && getenv($k) === false) {
                putenv("{$k}={$v}");
            }
        }
    }
}

$host = getenv('DB_HOST') ?: '127.0.0.1';
$user = getenv('DB_USER') ?: 'root';
$passEnv = getenv('DB_PASS');
$pass = ($passEnv !== false) ? $passEnv : '';
if ($passEnv === false) {
    fwrite(STDERR, "WARNING: DB_PASS environment variable is not set; using empty password.\n");
}

echo "========================================================\n";
echo "  Memulakan Konfigurasi Pangkalan Data PLAUD NOTE\n";
echo "========================================================\n\n";

try {
    echo "[1/3] Menyambung ke MySQL Server ({$host})...\n";
    $pdo = new PDO("mysql:host={$host}", $user, $pass, [
        PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION
    ]);
    echo "      Berjaya menyambung ke MySQL!\n\n";

    echo "[2/3] Membaca fail skema SQL (database/schema.sql)...\n";
    $sqlFile = __DIR__ . '/database/schema.sql';
    if (!file_exists($sqlFile)) {
        die("RALAT: Fail skema tidak ditemui di {$sqlFile}\n");
    }
    $sqlContent = file_get_contents($sqlFile);

    echo "[3/3] Melaksanakan arahan SQL skema...\n";
    $pdo->exec($sqlContent);
    echo "      Pangkalan data 'plaud_db' dan jadual-jadual berjaya dicipta!\n\n";

    echo "========================================================\n";
    echo "  STATUS: SELESAI DENGAN JAYANYA (DATABASE READY)!\n";
    echo "========================================================\n";

} catch (PDOException $e) {
    echo "\n[RALAT PDO]: " . $e->getMessage() . "\n";
    echo "Sila pastikan servis MySQL di UniServerZ / XAMPP telah dihidupkan (Status: Running).\n";
}
