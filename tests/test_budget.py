import pytest

from apps.api.budget import Budget
from apps.api.config import Settings
from apps.api.openrouter import ProviderConfigurationError


@pytest.mark.asyncio
async def test_zero_budget_denies_before_acquiring_capacity():
    config = Settings(
        database_url="postgresql+psycopg://unused:unused@postgres/unused",
        minio_root_user="test", minio_root_password="test-only", jwt_secret="x" * 32,
    )

    async def guard():
        pytest.fail("No outbound attempt or guard should run for an exhausted budget")

    budget = Budget(config, None, None, "query")
    with pytest.raises(ProviderConfigurationError):
        async with budget.attempt("embeddings", guard):
            pytest.fail("Unexpected admission")
