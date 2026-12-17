CREATE TABLE IF NOT EXISTS spaces(id text primary key, password text);
CREATE TABLE IF NOT EXISTS sessions(token text primary key, space text references spaces, role text, expires timestamptz default now()+interval '1 day');
CREATE TABLE IF NOT EXISTS snapshots(space text references spaces, seq int, label text, graph jsonb not null, created timestamptz default now(), primary key(space,seq));
CREATE TABLE IF NOT EXISTS jobs(id text primary key, space text, actor text, kind text, seq int, payload jsonb, status text default 'PENDING', result jsonb, created timestamptz default now(), foreign key(space,seq) references snapshots(space,seq));
CREATE TABLE IF NOT EXISTS audit(space text references spaces, actor text, action text, created timestamptz default now());
CREATE TABLE IF NOT EXISTS invitations(token text primary key, space text references spaces, role text, expires timestamptz default now()+interval '30 minutes');
