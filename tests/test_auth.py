from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from fastapi import HTTPException

from apps.api.auth import AUDIENCE, ISSUER, decode


@pytest.mark.parametrize("fault", ["exp", "signature", "issuer", "audience"])
def test_invalid_tokens_rejected(fault):
    secret = "a" * 32
    user, session = uuid4(), uuid4()
    claims = {"iss": ISSUER, "aud": AUDIENCE, "sub": str(user), "sid": str(session),
              "exp": datetime.now(timezone.utc) + timedelta(minutes=2)}
    valid = jwt.encode(claims, secret, algorithm="HS256")
    assert decode(valid, secret) == (user, session)
    if fault == "exp":
        claims["exp"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    if fault == "issuer":
        claims["iss"] = "foreign"
    if fault == "audience":
        claims["aud"] = "foreign"
    invalid = jwt.encode(claims, "b" * 32 if fault == "signature" else secret, algorithm="HS256")
    with pytest.raises(HTTPException) as error:
        decode(invalid, secret)
    assert error.value.status_code == 401
