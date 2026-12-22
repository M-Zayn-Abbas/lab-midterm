-- Runs automatically ONLY the first time the database starts with an empty data volume
-- (the official postgres image executes every file in /docker-entrypoint-initdb.d/).

CREATE TABLE IF NOT EXISTS tasks (
    id         SERIAL PRIMARY KEY,
    title      VARCHAR(200) NOT NULL,
    priority   VARCHAR(10)  NOT NULL DEFAULT 'Medium',
    category   VARCHAR(20)  NOT NULL DEFAULT 'Study',
    due_date   DATE,
    done       BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP    NOT NULL DEFAULT NOW()
);

-- A few sample rows so the app is not empty on first start
INSERT INTO tasks (title, priority, category, due_date, done) VALUES
    ('Prepare DevOps viva',              'High',   'Exam',       CURRENT_DATE + 1, FALSE),
    ('Write Kubernetes manifests',       'High',   'Project',    CURRENT_DATE + 2, FALSE),
    ('Submit Software Testing assignment','Medium', 'Assignment', CURRENT_DATE - 1, FALSE),
    ('Revise Docker networking notes',   'Low',    'Study',      NULL,             TRUE);
