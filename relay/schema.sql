CREATE TABLE IF NOT EXISTS pairs(id TEXT PRIMARY KEY, face TEXT NOT NULL, device TEXT UNIQUE, code TEXT UNIQUE, until INTEGER, agent TEXT UNIQUE, watch TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS limits(bucket TEXT PRIMARY KEY, n INTEGER, until INTEGER);
CREATE TABLE IF NOT EXISTS watches(pair TEXT PRIMARY KEY, seen INTEGER, level INTEGER, express INTEGER, sequence INTEGER, branches INTEGER, reactions INTEGER);
CREATE TABLE IF NOT EXISTS looks(pair TEXT PRIMARY KEY, name TEXT, at INTEGER);
CREATE TABLE IF NOT EXISTS visits(pair TEXT PRIMARY KEY, told TEXT);
CREATE TABLE IF NOT EXISTS greetings(pair TEXT PRIMARY KEY, rev INTEGER, at INTEGER);
CREATE TABLE IF NOT EXISTS moods(pair TEXT PRIMARY KEY, plan TEXT, started INTEGER, expires INTEGER);
CREATE TABLE IF NOT EXISTS acts(pair TEXT, request TEXT, body TEXT, receipt TEXT, PRIMARY KEY(pair,request));
CREATE TABLE IF NOT EXISTS cues(id TEXT PRIMARY KEY, pair TEXT, request TEXT, body TEXT, ttl INTEGER, answer_window INTEGER, created INTEGER, expires INTEGER, seen INTEGER, views INTEGER DEFAULT 0, closed INTEGER, replaced INTEGER, read_at INTEGER, idx INTEGER, answered INTEGER, ack INTEGER, UNIQUE(pair,request));
CREATE INDEX IF NOT EXISTS cues_by_pair ON cues(pair, created);
CREATE TABLE IF NOT EXISTS displays(cue TEXT, view TEXT, shown INTEGER, hidden INTEGER, PRIMARY KEY(cue,view));
CREATE TRIGGER IF NOT EXISTS one_message AFTER INSERT ON cues BEGIN
 UPDATE cues SET replaced=NEW.created WHERE pair=NEW.pair AND id<>NEW.id AND idx IS NULL AND closed IS NULL AND replaced IS NULL AND expires>NEW.created;
END;
