import asyncio
import asyncpg
from config.settings import get_settings

async def main():
    s = get_settings()
    db = s.database
    dsn = f"postgresql://{db.user}:{db.password}@{db.host}:{db.port}/{db.name}"
    conn = await asyncpg.connect(dsn, ssl=db.ssl_mode or "require")
    
    print("Dropping existing call_transcripts table...")
    await conn.execute("DROP TABLE IF EXISTS call_transcripts")
    
    print("Creating new call_transcripts table...")
    await conn.execute("""
        CREATE TABLE call_transcripts (
            id          BIGSERIAL PRIMARY KEY,
            call_id     UUID NOT NULL REFERENCES calls(id) ON DELETE CASCADE UNIQUE,
            transcript  JSONB NOT NULL DEFAULT '[]',
            concise_transcript TEXT[] NOT NULL DEFAULT '{}',
            summary     TEXT,
            sentiment   TEXT,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    
    print("Creating index...")
    await conn.execute("CREATE INDEX idx_call_transcripts_call_id ON call_transcripts(call_id)")
    
    print("Migration complete.")
    await conn.close()

asyncio.run(main())
