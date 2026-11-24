<?php
/**
 * Klien HTTP untuk berkomunikasi dengan Python FastAPI Microservice
 */

@set_time_limit(300);
@ini_set('max_execution_time', '300');

class AIServiceClient {
    private string $baseUrl;
    private int $timeout;

    public function __construct(string $baseUrl = 'http://localhost:8000', int $timeout = 300) {
        $this->baseUrl = rtrim($baseUrl, '/');
        $this->timeout = $timeout; // 5 minit untuk audio panjang
    }

    /**
     * Hantar fail audio ke FastAPI untuk transkripsi & ringkasan
     * 
     * @param string $filePath Laluan mutlak fail audio di server
     * @param string $mimeType Mime type fail (cth: audio/mpeg, audio/wav)
     * @param string|null $language Kod bahasa (cth: 'en', 'ms' atau null)
     * @return array Data JSON respons dari Python
     * @throws Exception Jika berlaku ralat cURL atau pelayan AI tidak aktif
     */
    public function processAudio(string $filePath, string $mimeType = 'audio/mpeg', ?string $language = null): array {
        if (!file_exists($filePath)) {
            throw new Exception("Fail audio tidak ditemui: {$filePath}");
        }

        $this->ensureServerRunning();

        $url = "{$this->baseUrl}/api/v1/process-audio";
        if ($language) {
            $url .= "?language=" . urlencode($language);
        }

        $cfile = new CURLFile($filePath, $mimeType, basename($filePath));
        $postData = ['file' => $cfile];

        $ch = curl_init();
        curl_setopt_array($ch, [
            CURLOPT_URL            => $url,
            CURLOPT_POST           => true,
            CURLOPT_POSTFIELDS     => $postData,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT        => $this->timeout,
            CURLOPT_HTTPHEADER     => [
                'Accept: application/json',
            ],
        ]);

        $response = curl_exec($ch);
        $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $curlError = curl_error($ch);
        curl_close($ch);

        if ($curlError) {
            throw new Exception("Gagal menyambung ke Python AI Microservice: {$curlError}. Sila pastikan pelayan FastAPI aktif pada port 8000.");
        }

        $decoded = json_decode($response, true);
        if ($httpCode !== 200) {
            $errMsg = $decoded['detail'] ?? "Ralat AI Microservice (Kod HTTP {$httpCode})";
            throw new Exception($errMsg);
        }

        if (!is_array($decoded)) {
            throw new Exception("Format respons dari AI Microservice tidak sah.");
        }

        return $decoded;
    }

    /**
     * Hantar teks transkrip terus ke Ollama Qwen tanpa perlu transkripsi audio
     * 
     * @param string $transcript Teks penuh
     * @param array $segments Senarai segmen (jika ada dari VTT)
     * @param string|null $meetingTitle Cadangan tajuk mesyuarat
     * @return array Data JSON respons dari Python & Ollama
     */
    public function summarizeText(string $transcript, array $segments = [], ?string $meetingTitle = null): array {
        $this->ensureServerRunning();

        $url = "{$this->baseUrl}/api/v1/summarize-text";
        $payloadData = [
            'transcript' => $transcript,
            'segments'   => $segments
        ];
        if (!empty($meetingTitle)) {
            $payloadData['meeting_title'] = $meetingTitle;
        }
        $payload = json_encode($payloadData);

        $ch = curl_init();
        curl_setopt_array($ch, [
            CURLOPT_URL            => $url,
            CURLOPT_POST           => true,
            CURLOPT_POSTFIELDS     => $payload,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT        => $this->timeout,
            CURLOPT_HTTPHEADER     => [
                'Content-Type: application/json',
                'Accept: application/json'
            ],
        ]);

        $response = curl_exec($ch);
        $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $curlError = curl_error($ch);
        curl_close($ch);

        if ($curlError) {
            throw new Exception("Gagal menyambung ke Python AI Microservice: {$curlError}. Sila pastikan pelayan FastAPI aktif pada port 8000.");
        }

        $decoded = json_decode($response, true);
        if ($httpCode !== 200) {
            $errMsg = $decoded['detail'] ?? "Ralat AI Microservice (Kod HTTP {$httpCode})";
            throw new Exception($errMsg);
        }

        return $decoded;
    }

    /**
     * Memastikan pelayan FastAPI aktif, jika tidak, cuba hidupkan secara automatik (Auto-Wakeup)
     */
    private function ensureServerRunning(): void {
        if ($this->checkHealth()) {
            return;
        }

        $aiServiceDir = realpath(__DIR__ . '/../../ai-service');
        $scriptPath = $aiServiceDir ? $aiServiceDir . DIRECTORY_SEPARATOR . 'start.bat' : '';

        if ($scriptPath && is_file($scriptPath)) {
            $cmd = sprintf('start "PLAUD AI Service" /D "%s" /MIN cmd /c start.bat', $aiServiceDir);
            pclose(popen($cmd, "r"));

            // Tunggu sehingga 8 saat untuk pelayan bersedia
            for ($i = 0; $i < 8; $i++) {
                sleep(1);
                if ($this->checkHealth()) {
                    return;
                }
            }
        }
    }

    /**
     * Semak status kesihatan Python AI Microservice
     */
    public function checkHealth(): bool {
        $ch = curl_init("{$this->baseUrl}/health");
        curl_setopt_array($ch, [
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT        => 5,
        ]);
        $response = curl_exec($ch);
        $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        curl_close($ch);

        return ($httpCode === 200);
    }
}
