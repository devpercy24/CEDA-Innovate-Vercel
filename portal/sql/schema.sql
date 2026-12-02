-- CEDA Innovate Corporate schema; generated from app/models.py

CREATE DATABASE IF NOT EXISTS `ceda_innovate_platform` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE `ceda_innovate_platform`;


CREATE TABLE contents (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	kind VARCHAR(30) NOT NULL, 
	title VARCHAR(255) NOT NULL, 
	body TEXT NOT NULL, 
	published BOOL NOT NULL, 
	PRIMARY KEY (id)
)

;


CREATE TABLE criteria (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(150) NOT NULL, 
	weight FLOAT NOT NULL, 
	is_active BOOL NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_criterion_weight CHECK (weight > 0 AND weight <= 100), 
	UNIQUE (name)
)

;


CREATE TABLE portal_assets (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	title VARCHAR(150) NOT NULL, 
	filename VARCHAR(255) NOT NULL, 
	storage_key VARCHAR(80) NOT NULL, 
	byte_size INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (storage_key)
)

;


CREATE TABLE rate_limits (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	`key` VARCHAR(120) NOT NULL, 
	count INTEGER NOT NULL, 
	window_start DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (`key`)
)

;


CREATE TABLE users (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	first_name VARCHAR(100) NOT NULL, 
	last_name VARCHAR(100) NOT NULL, 
	email VARCHAR(254) NOT NULL, 
	phone VARCHAR(32) NOT NULL, 
	address VARCHAR(255) NOT NULL, 
	avatar_key VARCHAR(80) NOT NULL, 
	is_super_admin BOOL NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	`role` VARCHAR(24) NOT NULL, 
	is_active BOOL NOT NULL, 
	verified BOOL NOT NULL, 
	force_password_change BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
)

;

CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE INDEX ix_users_role ON users (`role`);


CREATE TABLE agent_tasks (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	created_by INTEGER NOT NULL, 
	agent_id INTEGER NOT NULL, 
	subject VARCHAR(150) NOT NULL, 
	instructions TEXT NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(created_by) REFERENCES users (id), 
	FOREIGN KEY(agent_id) REFERENCES users (id)
)

;

CREATE INDEX ix_agent_tasks_agent_id ON agent_tasks (agent_id);

CREATE INDEX ix_agent_tasks_created_by ON agent_tasks (created_by);


CREATE TABLE audits (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER, 
	action VARCHAR(80) NOT NULL, 
	entity_type VARCHAR(50) NOT NULL, 
	entity_id INTEGER, 
	details TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE INDEX ix_audits_action ON audits (action);

CREATE INDEX ix_audits_user_id ON audits (user_id);


CREATE TABLE auth_tokens (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	token_hash VARCHAR(64) NOT NULL, 
	purpose VARCHAR(32) NOT NULL, 
	expires_at DATETIME NOT NULL, 
	used_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	UNIQUE (token_hash)
)

;

CREATE INDEX ix_auth_tokens_user_id ON auth_tokens (user_id);


CREATE TABLE chat_rooms (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	agent_id INTEGER, 
	state VARCHAR(24) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(agent_id) REFERENCES users (id)
)

;

CREATE INDEX ix_chat_rooms_user_id ON chat_rooms (user_id);


CREATE TABLE ideas (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	reference VARCHAR(32) NOT NULL, 
	owner_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	summary TEXT NOT NULL, 
	problem TEXT NOT NULL, 
	solution TEXT NOT NULL, 
	impact TEXT NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	version INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id)
)

;

CREATE INDEX ix_ideas_owner_id ON ideas (owner_id);

CREATE UNIQUE INDEX ix_ideas_reference ON ideas (reference);

CREATE INDEX ix_ideas_status ON ideas (status);


CREATE TABLE notifications (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	text TEXT NOT NULL, 
	link VARCHAR(255) NOT NULL, 
	read_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE INDEX ix_notifications_user_id ON notifications (user_id);


CREATE TABLE preferences (
	user_id INTEGER NOT NULL, 
	email_updates BOOL NOT NULL, 
	sms_updates BOOL NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;


CREATE TABLE sessions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	token_hash VARCHAR(64) NOT NULL, 
	user_id INTEGER NOT NULL, 
	expires_at DATETIME NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE UNIQUE INDEX ix_sessions_token_hash ON sessions (token_hash);

CREATE INDEX ix_sessions_user_id ON sessions (user_id);


CREATE TABLE assignments (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	idea_id INTEGER NOT NULL, 
	evaluator_id INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (idea_id, evaluator_id), 
	FOREIGN KEY(idea_id) REFERENCES ideas (id), 
	FOREIGN KEY(evaluator_id) REFERENCES users (id)
)

;

CREATE INDEX ix_assignments_evaluator_id ON assignments (evaluator_id);

CREATE INDEX ix_assignments_idea_id ON assignments (idea_id);


CREATE TABLE attachments (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	idea_id INTEGER NOT NULL, 
	uploader_id INTEGER NOT NULL, 
	filename VARCHAR(255) NOT NULL, 
	storage_key VARCHAR(80) NOT NULL, 
	content_type VARCHAR(100) NOT NULL, 
	byte_size INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(idea_id) REFERENCES ideas (id), 
	FOREIGN KEY(uploader_id) REFERENCES users (id), 
	UNIQUE (storage_key)
)

;

CREATE INDEX ix_attachments_idea_id ON attachments (idea_id);


CREATE TABLE chat_messages (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	room_id INTEGER NOT NULL, 
	sender_id INTEGER NOT NULL, 
	text TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(room_id) REFERENCES chat_rooms (id), 
	FOREIGN KEY(sender_id) REFERENCES users (id)
)

;

CREATE INDEX ix_chat_messages_room_id ON chat_messages (room_id);


CREATE TABLE chat_notices (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	room_id INTEGER NOT NULL, 
	text TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(room_id) REFERENCES chat_rooms (id)
)

;

CREATE INDEX ix_chat_notices_room_id ON chat_notices (room_id);


CREATE TABLE evaluation_reviews (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	idea_id INTEGER NOT NULL, 
	evaluator_id INTEGER NOT NULL, 
	recommendation VARCHAR(24) NOT NULL, 
	weighted_score FLOAT NOT NULL, 
	notes TEXT NOT NULL, 
	submitted_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (idea_id, evaluator_id), 
	FOREIGN KEY(idea_id) REFERENCES ideas (id), 
	FOREIGN KEY(evaluator_id) REFERENCES users (id)
)

;

CREATE INDEX ix_evaluation_reviews_idea_id ON evaluation_reviews (idea_id);

CREATE INDEX ix_evaluation_reviews_evaluator_id ON evaluation_reviews (evaluator_id);


CREATE TABLE feedback (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	idea_id INTEGER NOT NULL, 
	author_id INTEGER NOT NULL, 
	message TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(idea_id) REFERENCES ideas (id), 
	FOREIGN KEY(author_id) REFERENCES users (id)
)

;

CREATE INDEX ix_feedback_idea_id ON feedback (idea_id);


CREATE TABLE idea360_answers (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	idea_id INTEGER NOT NULL, 
	question_key VARCHAR(60) NOT NULL, 
	answer TEXT NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_idea360_answer UNIQUE (idea_id, question_key), 
	FOREIGN KEY(idea_id) REFERENCES ideas (id)
)

;

CREATE INDEX ix_idea360_answers_idea_id ON idea360_answers (idea_id);


CREATE TABLE idea360_notes (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	idea_id INTEGER NOT NULL, 
	author_id INTEGER NOT NULL, 
	level INTEGER NOT NULL, 
	visibility VARCHAR(12) NOT NULL, 
	message TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(idea_id) REFERENCES ideas (id), 
	FOREIGN KEY(author_id) REFERENCES users (id)
)

;

CREATE INDEX ix_idea360_notes_idea_id ON idea360_notes (idea_id);


CREATE TABLE idea360_profiles (
	idea_id INTEGER NOT NULL, 
	sector VARCHAR(40) NOT NULL, 
	revision INTEGER NOT NULL, 
	external_ai_consent BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (idea_id), 
	FOREIGN KEY(idea_id) REFERENCES ideas (id)
)

;


CREATE TABLE idea360_research (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	idea_id INTEGER NOT NULL, 
	idea_version INTEGER NOT NULL, 
	requested_by INTEGER NOT NULL, 
	model_name VARCHAR(150) NOT NULL, 
	response_text TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(idea_id) REFERENCES ideas (id), 
	FOREIGN KEY(requested_by) REFERENCES users (id)
)

;

CREATE INDEX ix_idea360_research_idea_id ON idea360_research (idea_id);


CREATE TABLE idea360_sites (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	idea_id INTEGER NOT NULL, 
	site_name VARCHAR(160) NOT NULL, 
	water_score INTEGER NOT NULL, 
	logistics_score INTEGER NOT NULL, 
	market_score INTEGER NOT NULL, 
	permissions_score INTEGER NOT NULL, 
	justification TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(idea_id) REFERENCES ideas (id)
)

;

CREATE INDEX ix_idea360_sites_idea_id ON idea360_sites (idea_id);


CREATE TABLE idea360_snapshots (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	idea_id INTEGER NOT NULL, 
	author_id INTEGER NOT NULL, 
	revision INTEGER NOT NULL, 
	idea_version INTEGER NOT NULL, 
	engine VARCHAR(30) NOT NULL, 
	report_json TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(idea_id) REFERENCES ideas (id), 
	FOREIGN KEY(author_id) REFERENCES users (id)
)

;

CREATE INDEX ix_idea360_snapshots_idea_id ON idea360_snapshots (idea_id);


CREATE TABLE idea_classifications (
	idea_id INTEGER NOT NULL, 
	innovation_area VARCHAR(64) NOT NULL, 
	priority VARCHAR(12) NOT NULL, 
	PRIMARY KEY (idea_id), 
	FOREIGN KEY(idea_id) REFERENCES ideas (id)
)

;


CREATE TABLE idea_journeys (
	idea_id INTEGER NOT NULL, 
	current_step INTEGER NOT NULL, 
	completed_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (idea_id), 
	FOREIGN KEY(idea_id) REFERENCES ideas (id)
)

;


CREATE TABLE scores (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	idea_id INTEGER NOT NULL, 
	evaluator_id INTEGER NOT NULL, 
	criterion_id INTEGER NOT NULL, 
	value INTEGER NOT NULL, 
	comment TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (idea_id, evaluator_id, criterion_id), 
	CONSTRAINT ck_score_range CHECK (value >= 0 AND value <= 10), 
	FOREIGN KEY(idea_id) REFERENCES ideas (id), 
	FOREIGN KEY(evaluator_id) REFERENCES users (id), 
	FOREIGN KEY(criterion_id) REFERENCES criteria (id)
)

;

CREATE INDEX ix_scores_idea_id ON scores (idea_id);

CREATE INDEX ix_scores_evaluator_id ON scores (evaluator_id);


CREATE TABLE status_events (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	idea_id INTEGER NOT NULL, 
	actor_id INTEGER NOT NULL, 
	from_status VARCHAR(32) NOT NULL, 
	to_status VARCHAR(32) NOT NULL, 
	note TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(idea_id) REFERENCES ideas (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
)

;

CREATE INDEX ix_status_events_idea_id ON status_events (idea_id);
