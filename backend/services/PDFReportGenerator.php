<?php
/**
 * Servis Penjanaan Laporan PDF Minit Mesyuarat (TCPDF)
 */

require_once __DIR__ . '/../vendor/tcpdf/tcpdf.php';

class PlaudCustomPDF extends TCPDF {
    private string $meetingTitle;

    public function setCustomHeaderInfo(string $meetingTitle): void {
        $this->meetingTitle = $meetingTitle;
    }

    // Header Halaman
    public function Header(): void {
        $this->SetY(10);
        $this->SetFont('helvetica', 'B', 10);
        $this->SetTextColor(15, 23, 42); // #0f172a
        $this->Cell(0, 8, 'PLAUD NOTE  |  Minit Mesyuarat Eksekutif (AI Generated)', 0, 1, 'L');
        
        $this->SetY(17);
        $this->SetDrawColor(203, 213, 225); // #cbd5e1
        $this->SetLineWidth(0.3);
        $this->Line(15, 17, 195, 17);
    }

    // Footer Halaman
    public function Footer(): void {
        $this->SetY(-15);
        $this->SetFont('helvetica', 'I', 8);
        $this->SetTextColor(100, 116, 139); // #64748b
        
        // Garisan pembahagi footer
        $this->SetDrawColor(226, 232, 240);
        $this->Line(15, $this->GetY() - 2, 195, $this->GetY() - 2);

        $dateStr = date('d/m/Y H:i:s');
        $this->Cell(100, 10, "Dijana oleh PLAUD NOTE AI Self-Hosted System pada {$dateStr}", 0, 0, 'L');
        $this->Cell(80, 10, 'Halaman ' . $this->getAliasNumPage() . ' daripada ' . $this->getAliasNbPages(), 0, 0, 'R');
    }
}

class PDFReportGenerator {
    /**
     * Jana dokumen PDF dan paparkan ke pelayar (atau muat turun)
     *
     * @param array $meeting Maklumat penuh mesyuarat
     * @param string $outputMode 'I' = Inline (buka dalam browser), 'D' = Download terus
     */
    public function generateMeetingMinutes(array $meeting, string $outputMode = 'I'): ?string {
        $pdf = new PlaudCustomPDF(PDF_PAGE_ORIENTATION, PDF_UNIT, PDF_PAGE_FORMAT, true, 'UTF-8', false);

        $title = $meeting['title'] ?? 'Minit Mesyuarat';
        $pdf->setCustomHeaderInfo($title);

        // Metadata Dokumen
        $pdf->SetCreator('PLAUD NOTE AI System');
        $pdf->SetAuthor('AI Executive Secretary');
        $pdf->SetTitle("PLAUD_Minit_{$meeting['id']}_{$title}");
        $pdf->SetSubject('Minit Mesyuarat Eksekutif');

        // Margin & Auto Page Break
        $pdf->SetMargins(15, 24, 15);
        $pdf->SetHeaderMargin(10);
        $pdf->SetFooterMargin(15);
        $pdf->SetAutoPageBreak(TRUE, 20);
        $pdf->setImageScale(PDF_IMAGE_SCALE_RATIO);
        $pdf->SetFont('helvetica', '', 10);

        // Tambah Halaman Pertama
        $pdf->AddPage();

        // 1. Kotak Tajuk & Metadata Mesyuarat
        $durationFormatted = $this->formatSeconds($meeting['duration_seconds'] ?? 0);
        $dateFormatted = date('d F Y, h:i A', strtotime($meeting['created_at']));
        $language = strtoupper($meeting['language'] ?? 'AUTO');

        $headerHtml = <<<EOF
        <table cellpadding="6" cellspacing="0" style="width: 100%; background-color: #0f172a; color: #ffffff; border-radius: 6px;">
            <tr>
                <td style="font-size: 16pt; font-weight: bold; color: #10b981;">
                    {$this->escape($title)}
                </td>
            </tr>
            <tr>
                <td style="font-size: 9pt; color: #94a3b8; border-top: 1px solid #334155;">
                    <b>Tarikh:</b> {$dateFormatted} &nbsp;&nbsp;|&nbsp;&nbsp; 
                    <b>Tempoh Audio:</b> {$durationFormatted} &nbsp;&nbsp;|&nbsp;&nbsp; 
                    <b>Bahasa:</b> {$language}
                </td>
            </tr>
        </table>
        <br><br>
EOF;
        $pdf->writeHTML($headerHtml, true, false, true, false, '');

        // 2. Rumusan Eksekutif
        $executiveSummary = nl2br($this->escape($meeting['executive_summary'] ?? 'Tiada rumusan disediakan.'));
        $summaryHtml = <<<EOF
        <h3 style="color: #0f172a; font-size: 12pt; border-bottom: 2px solid #10b981; padding-bottom: 4px;">
            1. RUMUSAN EKSEKUTIF
        </h3>
        <table cellpadding="8" cellspacing="0" style="width: 100%; background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 4px;">
            <tr>
                <td style="font-size: 9.5pt; color: #334155; line-height: 1.6;">
                    {$executiveSummary}
                </td>
            </tr>
        </table>
        <br><br>
EOF;
        $pdf->writeHTML($summaryHtml, true, false, true, false, '');

        // 3. Perkara Penting & Keputusan Yang Dicapai (Side-by-side or stacked)
        $keyPoints = $meeting['key_discussion_points'] ?? [];
        $keyPointsList = '';
        if (!empty($keyPoints) && is_array($keyPoints)) {
            foreach ($keyPoints as $kp) {
                $keyPointsList .= '<li style="margin-bottom: 6px; color: #334155;">' . $this->escape($kp) . '</li>';
            }
        } else {
            $keyPointsList = '<li style="color: #94a3b8;">Tiada perkara khusus dicatatkan.</li>';
        }

        $decisions = $meeting['decisions_made'] ?? [];
        $decisionsList = '';
        if (!empty($decisions) && is_array($decisions)) {
            foreach ($decisions as $d) {
                $decisionsList .= '<li style="margin-bottom: 6px; color: #334155;">' . $this->escape($d) . '</li>';
            }
        } else {
            $decisionsList = '<li style="color: #94a3b8;">Tiada keputusan rasmi dicatatkan.</li>';
        }

        $discussionHtml = <<<EOF
        <table cellpadding="0" cellspacing="0" style="width: 100%;">
            <tr>
                <td style="width: 50%; vertical-align: top; padding-right: 10px;">
                    <h3 style="color: #0f172a; font-size: 11pt; border-bottom: 2px solid #06b6d4; padding-bottom: 4px;">
                        2. PERKARA DIBINCANGKAN
                    </h3>
                    <ul style="font-size: 9pt; line-height: 1.5; padding-left: 15px;">
                        {$keyPointsList}
                    </ul>
                </td>
                <td style="width: 50%; vertical-align: top; padding-left: 10px;">
                    <h3 style="color: #0f172a; font-size: 11pt; border-bottom: 2px solid #f59e0b; padding-bottom: 4px;">
                        3. KEPUTUSAN DICAPAI
                    </h3>
                    <ul style="font-size: 9pt; line-height: 1.5; padding-left: 15px;">
                        {$decisionsList}
                    </ul>
                </td>
            </tr>
        </table>
        <br><br>
EOF;
        $pdf->writeHTML($discussionHtml, true, false, true, false, '');

        // 4. Tindakan & Tugasan (Action Items Table)
        $actionItems = $meeting['action_items'] ?? [];
        $rowsHtml = '';

        if (!empty($actionItems) && is_array($actionItems)) {
            foreach ($actionItems as $item) {
                $isDone = ($item['status'] === 'completed');
                $statusBadge = $isDone 
                    ? '<span style="color: #16a34a; font-weight: bold;">[ SELESAI ]</span>' 
                    : '<span style="color: #ea580c; font-weight: bold;">[ BELUM SELESAI ]</span>';
                
                $taskText = $this->escape($item['task']);
                $assignee = $this->escape($item['assignee'] ?? 'Unassigned');
                $deadline = $this->escape($item['deadline'] ?? 'TBD');

                $rowsHtml .= <<<EOF
                <tr style="border-bottom: 1px solid #e2e8f0;">
                    <td style="width: 48%; padding: 6px; font-size: 9pt; color: #1e293b;">{$taskText}</td>
                    <td style="width: 22%; padding: 6px; font-size: 9pt; color: #475569;">{$assignee}</td>
                    <td style="width: 15%; padding: 6px; font-size: 9pt; color: #475569;">{$deadline}</td>
                    <td style="width: 15%; padding: 6px; font-size: 8.5pt; text-align: center;">{$statusBadge}</td>
                </tr>
EOF;
            }
        } else {
            $rowsHtml = '<tr><td colspan="4" style="text-align: center; color: #94a3b8; padding: 10px;">Tiada senarai tindakan direkodkan.</td></tr>';
        }

        $actionHtml = <<<EOF
        <h3 style="color: #0f172a; font-size: 11pt; border-bottom: 2px solid #6366f1; padding-bottom: 4px;">
            4. TINDAKAN & TUGASAN (ACTION ITEMS)
        </h3>
        <table cellpadding="6" cellspacing="0" border="1" style="width: 100%; border-collapse: collapse; border-color: #cbd5e1;">
            <thead>
                <tr style="background-color: #f1f5f9; font-weight: bold; font-size: 9pt; color: #0f172a;">
                    <th style="width: 48%;">Tugasan / Perkara Tindakan</th>
                    <th style="width: 22%;">Pegawai Bertanggungjawab</th>
                    <th style="width: 15%;">Tarikh Akhir</th>
                    <th style="width: 15%; text-align: center;">Status</th>
                </tr>
            </thead>
            <tbody>
                {$rowsHtml}
            </tbody>
        </table>
        <br><br>
EOF;
        $pdf->writeHTML($actionHtml, true, false, true, false, '');

        // 5. Lampiran: Transkrip Penuh Audio (Segmen)
        $segments = $meeting['segments'] ?? [];
        if (!empty($segments) && is_array($segments)) {
            // Tambah halaman baru khas untuk lampiran transkrip
            $pdf->AddPage();
            
            $segmentsRows = '';
            foreach ($segments as $seg) {
                $timeTag = sprintf('[%s - %s]', $this->formatSeconds($seg['start'] ?? 0), $this->formatSeconds($seg['end'] ?? 0));
                $segText = $this->escape($seg['text'] ?? '');

                $segmentsRows .= <<<EOF
                <tr style="border-bottom: 1px solid #f1f5f9;">
                    <td style="width: 20%; font-family: courier; font-size: 8.5pt; color: #0284c7; padding: 4px;">{$timeTag}</td>
                    <td style="width: 80%; font-size: 9pt; color: #334155; padding: 4px; line-height: 1.4;">{$segText}</td>
                </tr>
EOF;
            }

            $transcriptHtml = <<<EOF
            <h3 style="color: #0f172a; font-size: 11pt; border-bottom: 2px solid #64748b; padding-bottom: 4px;">
                LAMPIRAN: TRANSKRIP AUDIO PENUH (VERBATIM SEGMENTS)
            </h3>
            <table cellpadding="4" cellspacing="0" style="width: 100%;">
                <tbody>
                    {$segmentsRows}
                </tbody>
            </table>
EOF;
            $pdf->writeHTML($transcriptHtml, true, false, true, false, '');
        }

        // Hantar output ke browser atau return string
        $safeFilename = 'PLAUD_Minit_' . preg_replace('/[^A-Za-z0-9_\-]/', '_', $title) . '.pdf';
        return $pdf->Output($safeFilename, $outputMode);
    }

    private function formatSeconds($secs): string {
        $total = (int)$secs;
        $m = floor($total / 60);
        $s = $total % 60;
        return sprintf('%02d:%02d', $m, $s);
    }

    private function escape(string $str): string {
        return htmlspecialchars($str, ENT_QUOTES, 'UTF-8');
    }
}
