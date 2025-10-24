from __future__ import annotations

import aiosqlite
from typing import Optional, List, Tuple


class Database:
    def __init__(self, path: str):
        self.path = path
        self._conn: Optional[aiosqlite.Connection] = None

    async def connect(self) -> None:
        self._conn = await aiosqlite.connect(self.path)
        await self._conn.execute("PRAGMA journal_mode=WAL;")
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                referrer_id INTEGER,
                joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                channel_join_bonus INTEGER DEFAULT 0
            )
            """
        )
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
            """
        )
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def ensure_user(
        self,
        id: int,
        username: Optional[str],
        first_name: Optional[str],
        last_name: Optional[str],
        referrer_id: Optional[int],
    ) -> bool:
        """
        Ensure a user exists; if not, insert with referrer_id.
        Returns True if the row was created.
        """
        assert self._conn is not None
        cur = await self._conn.execute("SELECT id, referrer_id FROM users WHERE id = ?", (id,))
        row = await cur.fetchone()
        await cur.close()
        if row:
            # Update profile fields
            await self._conn.execute(
                "UPDATE users SET username = ?, first_name = ?, last_name = ? WHERE id = ?",
                (username, first_name, last_name, id),
            )
            await self._conn.commit()
            return False
        else:
            await self._conn.execute(
                "INSERT INTO users (id, username, first_name, last_name, referrer_id) VALUES (?,?,?,?,?)",
                (id, username, first_name, last_name, referrer_id),
            )
            await self._conn.commit()
            return True

    async def get_referral_count(self, user_id: int) -> int:
        assert self._conn is not None
        cur = await self._conn.execute("SELECT COUNT(*) FROM users WHERE referrer_id = ?", (user_id,))
        row = await cur.fetchone()
        await cur.close()
        return int(row[0] if row and row[0] is not None else 0)

    async def get_total_points(self, user_id: int) -> int:
        """Get total points for a user (referrals + channel join bonus)"""
        assert self._conn is not None
        referral_count = await self.get_referral_count(user_id)
        cur = await self._conn.execute("SELECT channel_join_bonus FROM users WHERE id = ?", (user_id,))
        row = await cur.fetchone()
        await cur.close()
        channel_bonus = int(row[0] if row and row[0] is not None else 0)
        return referral_count + channel_bonus

    async def award_channel_join_bonus(self, user_id: int) -> bool:
        """Award channel join bonus if not already given. Returns True if bonus was awarded."""
        assert self._conn is not None
        cur = await self._conn.execute("SELECT channel_join_bonus FROM users WHERE id = ?", (user_id,))
        row = await cur.fetchone()
        await cur.close()
        
        if row and row[0] == 1:
            return False  # Already awarded
        
        await self._conn.execute(
            "UPDATE users SET channel_join_bonus = 1 WHERE id = ?",
            (user_id,)
        )
        await self._conn.commit()
        return True

    async def total_users(self) -> int:
        assert self._conn is not None
        cur = await self._conn.execute("SELECT COUNT(*) FROM users")
        row = await cur.fetchone()
        await cur.close()
        return int(row[0] if row and row[0] is not None else 0)

    async def new_users_last_24h(self) -> int:
        """
        Return the number of users who joined in the last 24 hours.
        """
        assert self._conn is not None
        cur = await self._conn.execute(
            "SELECT COUNT(*) FROM users WHERE joined_at >= datetime('now', '-1 day')"
        )
        row = await cur.fetchone()
        await cur.close()
        return int(row[0] if row and row[0] is not None else 0)
    async def get_top_referrers(self, limit: int = 20) -> List[Tuple[int, Optional[str], Optional[str], Optional[str], int]]:
        """
        Returns (user_id, username, first_name, last_name, total_points)
        """
        assert self._conn is not None
        sql = (
            """
            SELECT u2.id, u2.username, u2.first_name, u2.last_name, 
                   (COUNT(u1.id) + u2.channel_join_bonus) as total_points
            FROM users u2
            LEFT JOIN users u1 ON u2.id = u1.referrer_id
            GROUP BY u2.id
            HAVING total_points > 0
            ORDER BY total_points DESC
            LIMIT ?
            """
        )
        cur = await self._conn.execute(sql, (limit,))
        rows = await cur.fetchall()
        await cur.close()
        return [(int(r[0]), r[1], r[2], r[3], int(r[4])) for r in rows]

    async def get_all_user_ids(self) -> List[int]:
        assert self._conn is not None
        cur = await self._conn.execute("SELECT id FROM users")
        rows = await cur.fetchall()
        await cur.close()
        return [int(r[0]) for r in rows]

    async def get_setting(self, key: str) -> Optional[str]:
        assert self._conn is not None
        cur = await self._conn.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = await cur.fetchone()
        await cur.close()
        if row and row[0] is not None:
            return str(row[0])
        return None

    async def set_setting(self, key: str, value: str) -> None:
        assert self._conn is not None
        await self._conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?)\n             ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        await self._conn.commit()

    async def get_all_users_data(self) -> List[Tuple[int, Optional[str], Optional[str], Optional[str], Optional[int], str, int, int]]:
        """
        Returns all users data for export:
        (user_id, username, first_name, last_name, referrer_id, joined_at, referral_count, total_points)
        """
        assert self._conn is not None
        sql = """
            SELECT u2.id, u2.username, u2.first_name, u2.last_name, u2.referrer_id, u2.joined_at,
                   COUNT(u1.id) as referral_count,
                   (COUNT(u1.id) + u2.channel_join_bonus) as total_points
            FROM users u2
            LEFT JOIN users u1 ON u2.id = u1.referrer_id
            GROUP BY u2.id
            ORDER BY total_points DESC, u2.joined_at ASC
        """
        cur = await self._conn.execute(sql)
        rows = await cur.fetchall()
        await cur.close()
        return [(int(r[0]), r[1], r[2], r[3], int(r[4]) if r[4] else None, r[5], int(r[6]), int(r[7])) for r in rows]

    async def clear_user_points(self, user_id: int) -> bool:
        """Clear all points for a specific user (reset channel bonus and remove referrals)"""
        assert self._conn is not None
        try:
            # Reset channel join bonus
            await self._conn.execute(
                "UPDATE users SET channel_join_bonus = 0 WHERE id = ?",
                (user_id,)
            )
            # Remove all referrals where this user was the referrer
            await self._conn.execute(
                "UPDATE users SET referrer_id = NULL WHERE referrer_id = ?",
                (user_id,)
            )
            await self._conn.commit()
            return True
        except Exception:
            return False

