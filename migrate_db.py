#!/usr/bin/env python3
"""
Database migration script to add the channel_join_bonus column to existing users table.
This fixes the "no such column: channel_join_bonus" error.
"""

import asyncio
import aiosqlite
import os

async def migrate_database():
    """Add channel_join_bonus column to users table if it doesn't exist."""
    db_path = "data/bot.db"
    
    if not os.path.exists(db_path):
        print(f"Database file {db_path} not found. Creating new database...")
        # If database doesn't exist, the regular connection will create it with the correct schema
        return
    
    print(f"Migrating database: {db_path}")
    
    conn = await aiosqlite.connect(db_path)
    
    try:
        # Check if column already exists
        cursor = await conn.execute("PRAGMA table_info(users)")
        columns = await cursor.fetchall()
        await cursor.close()
        
        column_names = [col[1] for col in columns]
        
        if 'channel_join_bonus' in column_names:
            print("[OK] Column 'channel_join_bonus' already exists. No migration needed.")
            return
        
        print("Adding 'channel_join_bonus' column to users table...")
        
        # Add the missing column
        await conn.execute("ALTER TABLE users ADD COLUMN channel_join_bonus INTEGER DEFAULT 0")
        await conn.commit()
        
        print("[OK] Successfully added 'channel_join_bonus' column.")
        
        # Verify the column was added
        cursor = await conn.execute("PRAGMA table_info(users)")
        columns = await cursor.fetchall()
        await cursor.close()
        
        print("\nCurrent table schema:")
        for col in columns:
            print(f"  - {col[1]} ({col[2]})")
            
    except Exception as e:
        print(f"[ERROR] Migration failed: {e}")
        raise
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(migrate_database())
