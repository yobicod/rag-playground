from contextlib import asynccontextmanager
from uuid import uuid4

from redis.exceptions import RedisError
from sqlalchemy import text

from .openrouter import ProviderConfigurationError, ProviderUnavailable


class Budget:
    def __init__(self, settings, engine, broker, lane):
        self.settings = settings
        self.engine = engine
        self.broker = broker
        self.lane = lane

    @asynccontextmanager
    async def attempt(self, path, guard):
        config = self.settings
        prices = {
            "embeddings": config.embedding_reserve_microusd,
            "rerank": config.rerank_reserve_microusd,
            "responses": config.vision_reserve_microusd,
            "chat/completions": config.generation_reserve_microusd,
        }
        size = prices[path]
        cap = getattr(config, f"{self.lane}_daily_budget_microusd")
        limit = getattr(config, f"{self.lane}_concurrency_limit")
        if size > cap:
            raise ProviderConfigurationError("Daily provider budget is unset or insufficient")
        key = f"provider-slots:{self.lane}"
        token = uuid4().hex
        try:
            acquired = await self.broker.eval("""
                local t = redis.call('TIME')
                local now = tonumber(t[1])
                redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now)
                if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then return 0 end
                redis.call('ZADD', KEYS[1], now + 150, ARGV[2])
                redis.call('EXPIRE', KEYS[1], 160)
                return 1
            """, 1, key, limit, token)
        except RedisError:
            raise ProviderUnavailable("Provider admission unavailable") from None
        if not acquired:
            raise ProviderUnavailable("Provider concurrency exhausted")
        try:
            await guard()
            async with self.engine.begin() as conn:
                accepted = await conn.scalar(text("""
                    INSERT INTO provider_budget (day, lane, reserved_microusd)
                    VALUES ((now() AT TIME ZONE 'UTC')::date, :lane, :size)
                    ON CONFLICT (day, lane) DO UPDATE
                        SET reserved_microusd=provider_budget.reserved_microusd+excluded.reserved_microusd
                        WHERE provider_budget.reserved_microusd+excluded.reserved_microusd<=:cap
                    RETURNING reserved_microusd
                """), {"lane": self.lane, "size": size, "cap": cap})
            if accepted is None:
                raise ProviderConfigurationError("Daily provider budget exhausted")
            # Recheck after admission and the reservation transaction.
            await guard()
            yield
        finally:
            try:
                await self.broker.zrem(key, token)
            except RedisError:
                pass  # Expiring admission slots recover if Redis or the client dies.
