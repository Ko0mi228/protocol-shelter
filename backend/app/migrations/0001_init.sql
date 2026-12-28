-- Комната целиком хранится снимком состояния. updated_at нужен для удаления
-- комнат без активности.
CREATE TABLE IF NOT EXISTS rooms (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  code CHAR(6) CHARACTER SET ascii NOT NULL,
  state LONGTEXT NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_rooms_code (code),
  KEY ix_rooms_updated (updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
