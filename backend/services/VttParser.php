<?php
/**
 * Servis Penghuraian Fail WebVTT (.vtt)
 */

class VttParser {
    /**
     * Parse kandungan fail .vtt kepada struktur data segmen dan transkrip penuh
     *
     * @param string $vttContent Kandungan fail .vtt
     * @return array [ 'segments' => [...], 'transcript' => '...', 'duration' => float ]
     */
    public static function parse(string $vttContent): array {
        $lines = preg_split('/\r\n|\r|\n/', trim($vttContent));
        $segments = [];
        $transcriptParts = [];

        $i = 0;
        $totalLines = count($lines);

        // Langkau baris pembuka "WEBVTT"
        while ($i < $totalLines && strpos($lines[$i], '-->') === false) {
            $i++;
        }

        while ($i < $totalLines) {
            $line = trim($lines[$i]);

            if (strpos($line, '-->') !== false) {
                // Padankan timestamp: 00:00:00.000 --> 00:00:03.240
                if (preg_match('/(\d+:\d+:\d+[\.,]\d+|\d+:\d+[\.,]\d+)\s*-->\s*(\d+:\d+:\d+[\.,]\d+|\d+:\d+[\.,]\d+)/', $line, $matches)) {
                    $startSec = self::timestampToSeconds($matches[1]);
                    $endSec = self::timestampToSeconds($matches[2]);

                    $i++;
                    $textLines = [];
                    while ($i < $totalLines && trim($lines[$i]) !== '' && strpos($lines[$i], '-->') === false) {
                        // Bersihkan tag WebVTT sambil mengekalkan nama penutur (<v Nama Penutur>)
                        if (preg_match('/<v(?:\.[\w\-]+)?\s+([^>]+)>(.*)/i', $lines[$i], $vm)) {
                            $spk = trim($vm[1]);
                            $rest = trim(preg_replace('/<[^>]*>/', '', $vm[2]));
                            $cleanLine = "{$spk}: {$rest}";
                        } else {
                            $cleanLine = trim(preg_replace('/<[^>]*>/', '', $lines[$i]));
                        }
                        $textLines[] = $cleanLine;
                        $i++;
                    }

                    $text = implode(' ', $textLines);
                    if ($text !== '') {
                        $segments[] = [
                            'start' => round($startSec, 2),
                            'end'   => round($endSec, 2),
                            'text'  => $text
                        ];
                        $transcriptParts[] = $text;
                    }
                    continue;
                }
            }
            $i++;
        }

        $duration = 0.0;
        if (!empty($segments)) {
            $lastSeg = end($segments);
            $duration = (float)($lastSeg['end'] ?? 0.0);
        }

        return [
            'segments'   => $segments,
            'transcript' => implode("\n", $transcriptParts),
            'duration'   => $duration
        ];
    }

    private static function timestampToSeconds(string $timeStr): float {
        $timeStr = str_replace(',', '.', $timeStr);
        $parts = explode(':', $timeStr);

        if (count($parts) === 3) {
            return ((float)$parts[0] * 3600) + ((float)$parts[1] * 60) + (float)$parts[2];
        } elseif (count($parts) === 2) {
            return ((float)$parts[0] * 60) + (float)$parts[1];
        }
        return 0.0;
    }
}
