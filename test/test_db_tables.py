import asyncio
from sqlalchemy import text
from db.session import AsyncSessionLocal, init_db

async def main():
    await init_db()
    async with AsyncSessionLocal() as session:
        res = await session.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name;"))
        tables = [row[0] for row in res.fetchall()]
        print("Active tables:", tables)

if __name__ == "__main__":
    asyncio.run(main())
