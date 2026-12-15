CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY, title TEXT, created INTEGER, path TEXT, format TEXT,
  stamps INTEGER, source TEXT, state TEXT, shared INTEGER DEFAULT 0,
  duration INTEGER DEFAULT 0, error TEXT DEFAULT '', backend TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS entries (
  seq INTEGER PRIMARY KEY, session TEXT REFERENCES sessions(id) ON DELETE CASCADE,
  start INTEGER, end INTEGER, kind TEXT, text TEXT);
CREATE INDEX IF NOT EXISTS idx_entries ON entries(session,seq);
CREATE TABLE IF NOT EXISTS memory (
  session TEXT REFERENCES sessions(id) ON DELETE CASCADE,
  seq INTEGER REFERENCES entries(seq) ON DELETE CASCADE,
  pos INTEGER,size INTEGER,port INTEGER,model TEXT,vector BLOB,
  PRIMARY KEY(session,seq,pos));
CREATE INDEX IF NOT EXISTS idx_mem_model ON memory(port,model);
CREATE TABLE IF NOT EXISTS preferences (name TEXT PRIMARY KEY, value TEXT);
