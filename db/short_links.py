from db import engine
from sqlalchemy import text

def create_short_links_table():
    with engine.connect() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS short_links (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT,
                original_url TEXT NOT NULL,
                short_code VARCHAR(16) NOT NULL UNIQUE,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS short_link_clicks (
                id INT AUTO_INCREMENT PRIMARY KEY,
                short_code VARCHAR(16) NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                ip VARCHAR(64),
                user_agent TEXT,
                device_type VARCHAR(16),
                location VARCHAR(128)
            )
        """))
       
        def column_exists(table, column):
            result = conn.execute(
                text(f"SHOW COLUMNS FROM `{table}` LIKE :col"),
                {"col": column}
            ).fetchone()
            return result is not None

        for _ in range(2):
            for col, ddl in [
                ("referer", "ALTER TABLE short_link_clicks ADD COLUMN referer VARCHAR(256)"),
            ]:
                if not column_exists("short_link_clicks", col):
                    try:
                        conn.execute(text(ddl))
                    except Exception:
                        pass
            conn.commit()

def insert_short_link(user_id, url, short_code):
    try:
        with engine.connect() as conn:
            conn.execute(
                text("INSERT INTO short_links (user_id, original_url, short_code) VALUES (:user_id, :url, :short_code)"),
                {"user_id": user_id, "url": url, "short_code": short_code}
            )
            conn.commit()
        return {"success": True, "link_id": short_code}
    except Exception as e:
        return {"success": False, "error": str(e)}

def get_short_link(short_code):
    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT * FROM short_links WHERE short_code = :short_code"),
            {"short_code": short_code}
        )
        row = result.mappings().first()
        return dict(row) if row else None

def insert_link_click(short_code, ip, user_agent, device_type, location, referer):
    with engine.connect() as conn:
        def column_exists(table, column):
            result = conn.execute(
                text(f"SHOW COLUMNS FROM `{table}` LIKE :col"),
                {"col": column}
            ).fetchone()
            return result is not None
        for col, ddl in [
            ("referer", "ALTER TABLE short_link_clicks ADD COLUMN referer VARCHAR(256)"),
        ]:
            if not column_exists("short_link_clicks", col):
                try:
                    conn.execute(text(ddl))
                except Exception:
                    pass
        conn.execute(
            text(
                "INSERT INTO short_link_clicks (short_code, ip, user_agent, device_type, location, referer) "
                "VALUES (:short_code, :ip, :user_agent, :device_type, :location, :referer)"
            ),
            {
                "short_code": short_code,
                "ip": ip,
                "user_agent": user_agent,
                "device_type": device_type,
                "location": location,
                "referer": referer
            }
        )
        conn.commit()

def get_link_clicks(short_code):
    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT * FROM short_link_clicks WHERE short_code = :short_code ORDER BY timestamp DESC"),
            {"short_code": short_code}
        )
        rows = result.mappings().all()
        return [dict(row) for row in rows]

