DROP DATABASE IF EXISTS dropout_predictor;

CREATE DATABASE dropout_predictor
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE dropout_predictor;

CREATE TABLE prediction_records (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    batch_id VARCHAR(80) NULL,
    student_identifier VARCHAR(64) NOT NULL,
    prediction_mode VARCHAR(16) NOT NULL DEFAULT 'enrol',
    predicted_outcome VARCHAR(32) NOT NULL,
    dropout_probability DOUBLE NOT NULL,
    risk_tier VARCHAR(16) NOT NULL,
    top_driver VARCHAR(255) NOT NULL,
    driver_details TEXT NOT NULL,
    driver_contributions JSON NULL,
    suggested_route VARCHAR(64) NOT NULL,
    assigned_route VARCHAR(64) NULL,
    intervention_status VARCHAR(32) NOT NULL DEFAULT 'Unassigned',
    verified_circumstances TEXT NULL,
    advisor_note TEXT NULL,
    urgency_level INT NOT NULL DEFAULT 1,
    priority_score DOUBLE NOT NULL DEFAULT 0,
    support_assigned TINYINT(1) NOT NULL DEFAULT 0,
    advisor_alert_sent TINYINT(1) NOT NULL DEFAULT 0,
    student_outreach_sent TINYINT(1) NOT NULL DEFAULT 0,
    demographic_group VARCHAR(255) NOT NULL DEFAULT 'Gender:Male|Scholarship:No|Age:<22',
    attendance TINYINT NULL,
    scholarship_holder TINYINT NULL,
    input_features JSON NULL,
    student_email VARCHAR(255) NULL,
    last_outreach_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    assigned_at DATETIME NULL,
    outreach_at DATETIME NULL,
    INDEX idx_pred_batch_id (batch_id),
    INDEX idx_pred_student_id (student_identifier),
    INDEX idx_pred_risk_tier (risk_tier),
    INDEX idx_pred_mode_rank (prediction_mode, dropout_probability, urgency_level, priority_score)
);

CREATE TABLE outreach_logs (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    student_id VARCHAR(64) NOT NULL,
    recipient_email VARCHAR(255) NOT NULL,
    channel VARCHAR(32) NOT NULL,
    subject VARCHAR(512) NOT NULL,
    message_body TEXT NOT NULL,
    preview_url TEXT NULL,
    sent_by_role VARCHAR(32) NOT NULL,
    status VARCHAR(32) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_outreach_student (student_id),
    INDEX idx_outreach_created (created_at)
);

CREATE TABLE colleges (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    college_code VARCHAR(64) NOT NULL UNIQUE,
    college_name VARCHAR(255) NOT NULL,
    coordinator_name VARCHAR(255) NOT NULL,
    coordinator_email VARCHAR(320) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_college_code (college_code)
);

CREATE TABLE scholarship_applications (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    student_identifier VARCHAR(64) NOT NULL,
    college_id BIGINT NOT NULL,
    scholarship_scheme VARCHAR(255) NOT NULL,
    eligibility_status VARCHAR(32) NOT NULL DEFAULT 'Pending',
    application_status VARCHAR(32) NOT NULL DEFAULT 'Pending',
    verification_status VARCHAR(32) NOT NULL DEFAULT 'Pending',
    email_status VARCHAR(32) NOT NULL DEFAULT 'Pending',
    email_sent_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_scholarship_college FOREIGN KEY (college_id) REFERENCES colleges(id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    INDEX idx_schol_student_id (student_identifier)
);

CREATE TABLE audit_events (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    actor VARCHAR(255) NOT NULL,
    role VARCHAR(32) NOT NULL,
    method VARCHAR(16) NOT NULL,
    path VARCHAR(255) NOT NULL,
    status_code INT NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_audit_actor (actor),
    INDEX idx_audit_created_at (created_at)
);