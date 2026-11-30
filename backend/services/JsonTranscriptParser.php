<?php
/**
 * Servis Penghuraian Fail Transkrip JSON (.json)
 * Menyokong pelbagai format standard (Whisper, AssemblyAI, Deepgram, dsb.)
 */

class JsonTranscriptParser {
    /**
     * Parse kandungan fail JSON kepada struktur segmen & teks yang seragam
     *
     * @param string $jsonContent Kandungan fail JSON
     * @return array [ 'segments' => [...], 'transcript' => '...', 'duration' => float ]
     * @throws Exception Jika format JSON tidak sah
     */
    public static function parse(string $jsonContent): array {
        $data = json_decode($jsonContent, true);
        if ($data === null) {
            throw new Exception("Kandungan fail bukan JSON yang sah: " . json_last_error_msg());
        }

        if (!is_array($data)) {
            throw new Exception("Struktur fail JSON transkrip tidak sah. Format mestilah objek atau array.");
        }

        $segments = [];
        $transcript = '';
        $duration = 0.0;

        // Kes 1: Format biasa { text: "...", segments: [ ... ] }
        if (isset($data['segments']) && is_array($data['segments'])) {
            foreach ($data['segments'] as $item) {
                if (!is_array($item)) {
                    continue;
                }

                $start = isset($item['start']) ? (float)$item['start'] : (isset($item['startSeconds']) ? (float)$item['startSeconds'] : 0.0);
                $end = isset($item['end']) ? (float)$item['end'] : (isset($item['endSeconds']) ? (float)$item['endSeconds'] : 0.0);
                $text = trim((string)($item['text'] ?? ''));
                $speaker = isset($item['speaker']) ? (string)$item['speaker'] : null;

                // Tambah tag speaker jika ada (cth: "Speaker_1: Teks")
                $fullSegmentText = $speaker ? "{$speaker}: {$text}" : $text;

                if ($text !== '') {
                    $segments[] = [
                        'start' => round($start, 2),
                        'end'   => round($end, 2),
                        'text'  => $fullSegmentText
                    ];
                }
            }

            // Teks penuh
            if (!empty($data['text']) && is_string($data['text'])) {
                $transcript = trim($data['text']);
            } else {
                $transcript = implode("\n", array_column($segments, 'text'));
            }

        // Kes 2: Data adalah senarai array segmen langsung [ { start, end, text }, ... ]
        } elseif (isset($data[0]) && is_array($data[0]) && isset($data[0]['text'])) {
            foreach ($data as $item) {
                if (!is_array($item)) {
                    continue;
                }

                $start = (float)($item['start'] ?? 0.0);
                $end = (float)($item['end'] ?? 0.0);
                $text = trim((string)($item['text'] ?? ''));
                if ($text !== '') {
                    $segments[] = [
                        'start' => round($start, 2),
                        'end'   => round($end, 2),
                        'text'  => $text
                    ];
                }
            }
            $transcript = implode("\n", array_column($segments, 'text'));

        // Kes 3: Objek ringkas dengan medan 'text' atau 'transcript' sahaja
        } elseif (isset($data['text']) || isset($data['transcript'])) {
            $transcript = trim((string)($data['text'] ?? $data['transcript']));
            $segments[] = [
                'start' => 0.0,
                'end'   => 0.0,
                'text'  => $transcript
            ];
        } else {
            throw new Exception("Struktur fail JSON transkrip tidak dikenali. Tiada medan 'segments' atau 'text' dijumpai.");
        }

        // Kira durasi daripada segmen terakhir jika ada
        if (!empty($segments)) {
            $last = end($segments);
            $duration = (float)($last['end'] ?? 0.0);
        }

        return [
            'segments'   => $segments,
            'transcript' => $transcript,
            'duration'   => $duration
        ];
    }
}
