from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from .config import Settings


class Database:
    def __init__(self) -> None:
        self.client: AsyncIOMotorClient | None = None
        self.database: AsyncIOMotorDatabase | None = None

    async def connect(self, settings: Settings) -> None:
        if not settings.mongodb_uri or not settings.mongodb_database:
            return
        self.client = AsyncIOMotorClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000)
        await self.client.admin.command("ping")
        self.database = self.client[settings.mongodb_database]
        await self.database.analyses.create_index("created_at")
        await self.database.analyses.create_index("url")
        await self.database.analyses.create_index([("url", 1), ("created_at", -1)])
        await self.database.issues.create_index([("url", 1), ("issue_id", 1)], unique=True)
        await self.database.monthly_reports.create_index([("site_url", 1), ("month", 1)], unique=True)

    async def close(self) -> None:
        if self.client:
            self.client.close()
        self.client = None
        self.database = None

    @property
    def ready(self) -> bool:
        return self.database is not None


database = Database()
