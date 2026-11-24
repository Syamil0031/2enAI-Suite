<?php
/**
 * Skrip Automasi Setup Pangkalan Data MySQL
 * Boleh dijalankan melalui pelayar (browser) atau CLI: php setup_db.php
 */

header('Content-Type: text/plain; charset=utf-8');

$host = getenv('DB_HOST') ?: '127.0.0.1';
$user = getenv('DB_USER') ?: 'root';
$passEnv = getenv('DB_PASS');
$pass = ($passEnv !== false && $passEnv !== '') ? $passEnv : '8080';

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
