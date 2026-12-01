<?php
/**
 * Konfigurasi Sambungan Pangkalan Data MySQL (PDO)
 */

class Database {
    private string $host;
    private string $db_name;
    private string $username;
    private string $password;
    private string $charset = 'utf8mb4';
    private ?PDO $conn = null;

    private static function loadLocalEnv(): void {
        $envPath = dirname(__DIR__) . DIRECTORY_SEPARATOR . '.env';
        if (!is_file($envPath) || !is_readable($envPath)) {
            return;
        }
        $lines = @file($envPath, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES);
        if (!is_array($lines)) {
            return;
        }
        foreach ($lines as $line) {
            $trimmed = trim($line);
            if ($trimmed === '' || str_starts_with($trimmed, '#') || !str_contains($trimmed, '=')) {
                continue;
            }
            [$k, $v] = explode('=', $trimmed, 2);
            $k = trim($k);
            $v = trim($v, " \t\n\r\0\x0B\"'");
            if ($k !== '' && getenv($k) === false) {
                putenv("{$k}={$v}");
                $_ENV[$k] = $v;
            }
        }
    }

    public function __construct() {
        self::loadLocalEnv();
        $this->host = getenv('DB_HOST') ?: '127.0.0.1';
        $this->db_name = getenv('DB_NAME') ?: 'plaud_db';
        $this->username = getenv('DB_USER') ?: 'root';
        $passEnv = getenv('DB_PASS');
        $this->password = ($passEnv !== false) ? $passEnv : '';
        if ($passEnv === false) {
            error_log('WARNING: DB_PASS environment variable is not set; using empty password.');
        }
    }

    public function getConnection(bool $throwOnError = false): PDO {
        if ($this->conn !== null) {
            return $this->conn;
        }

        $dsn = "mysql:host={$this->host};dbname={$this->db_name};charset={$this->charset}";
        $options = [
            PDO::ATTR_ERRMODE            => PDO::ERRMODE_EXCEPTION,
            PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
            PDO::ATTR_EMULATE_PREPARES   => false,
        ];

        try {
            $this->conn = new PDO($dsn, $this->username, $this->password, $options);
            return $this->conn;
        } catch (PDOException $e) {
            error_log("Gagal menyambung ke pangkalan data MySQL: " . $e->getMessage());
            if ($throwOnError) {
                throw $e;
            }
            http_response_code(500);
            echo json_encode([
                'status'  => 'error',
                'message' => 'Gagal menyambung ke pangkalan data MySQL. Sila pastikan pelayan pangkalan data aktif.'
            ]);
            exit;
        }
    }
}
