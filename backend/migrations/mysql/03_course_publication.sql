-- Apply to existing MySQL installations as well as new installations.
ALTER TABLE course_resource MODIFY COLUMN content MEDIUMTEXT NOT NULL;

CREATE TABLE IF NOT EXISTS authored_course (
  id INT PRIMARY KEY AUTO_INCREMENT,
  owner_id INT NOT NULL,
  slug VARCHAR(64) NOT NULL UNIQUE,
  course_id INT UNIQUE,
  title VARCHAR(128) NOT NULL,
  subject VARCHAR(64) NOT NULL,
  draft JSON NOT NULL,
  revision INT NOT NULL DEFAULT 1,
  current_version INT,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_authored_owner FOREIGN KEY (owner_id) REFERENCES `user`(id),
  CONSTRAINT fk_authored_course FOREIGN KEY (course_id) REFERENCES course(id),
  INDEX ix_authored_course_owner_id (owner_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS course_publication (
  id INT PRIMARY KEY AUTO_INCREMENT,
  workspace_id INT NOT NULL,
  number INT NOT NULL,
  restored_from INT,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  snapshot JSON NOT NULL,
  summary JSON NOT NULL,
  bindings JSON NOT NULL,
  CONSTRAINT uq_publication_version UNIQUE (workspace_id, number),
  CONSTRAINT fk_publication_workspace FOREIGN KEY (workspace_id) REFERENCES authored_course(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS publication_item (
  id INT PRIMARY KEY AUTO_INCREMENT,
  workspace_id INT NOT NULL,
  kind VARCHAR(16) NOT NULL,
  item_key VARCHAR(96) NOT NULL,
  fingerprint VARCHAR(64) NOT NULL,
  object_id INT NOT NULL,
  active BOOLEAN NOT NULL DEFAULT TRUE,
  CONSTRAINT uq_publication_item UNIQUE (workspace_id, kind, item_key, fingerprint),
  CONSTRAINT fk_item_workspace FOREIGN KEY (workspace_id) REFERENCES authored_course(id),
  INDEX ix_publication_item_visibility (kind, object_id, active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS course_upload (
  id VARCHAR(32) PRIMARY KEY,
  owner_id INT NOT NULL,
  filename VARCHAR(255) NOT NULL,
  media_type VARCHAR(128) NOT NULL,
  content MEDIUMBLOB NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_course_upload_owner FOREIGN KEY (owner_id) REFERENCES `user`(id),
  INDEX ix_course_upload_owner_id (owner_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
