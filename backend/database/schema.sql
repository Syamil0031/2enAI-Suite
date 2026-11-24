-- ========================================================
-- PLAUD NOTE CLONE - DATABASE SCHEMA
-- Pangkalan Data: plaud_db
-- ========================================================

CREATE DATABASE IF NOT EXISTS `plaud_db` 
CHARACTER SET utf8mb4 
COLLATE utf8mb4_unicode_ci;

USE `plaud_db`;

-- 1. Jadual Mesyuarat / Rakaman (Meetings)
CREATE TABLE IF NOT EXISTS `meetings` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `title` VARCHAR(255) NOT NULL,
    `audio_filename` VARCHAR(255) NOT NULL,
    `audio_path` VARCHAR(500) NOT NULL,
    `duration_seconds` DECIMAL(8, 2) DEFAULT 0.00,
    `language` VARCHAR(10) DEFAULT 'auto',
    `full_transcript` LONGTEXT NOT NULL,
    `executive_summary` LONGTEXT NOT NULL,
    `key_discussion_points` JSON NULL,
    `decisions_made` JSON NULL,
    `segments` JSON NULL,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX `idx_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Jadual Tindakan / Tugasan (Action Items)
CREATE TABLE IF NOT EXISTS `action_items` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `meeting_id` INT NOT NULL,
    `task` TEXT NOT NULL,
    `assignee` VARCHAR(100) DEFAULT 'Unassigned',
    `deadline` VARCHAR(100) DEFAULT 'TBD',
    `status` ENUM('pending', 'completed') DEFAULT 'pending',
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX `idx_meeting_id` (`meeting_id`),
    INDEX `idx_status` (`status`),
    CONSTRAINT `fk_action_items_meeting` 
        FOREIGN KEY (`meeting_id`) 
        REFERENCES `meetings` (`id`) 
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
