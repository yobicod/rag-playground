from minio import Minio
from urllib3 import PoolManager, Timeout

from .config import Settings


def storage(config: Settings) -> Minio:
    return Minio(
        config.minio_endpoint,
        access_key=config.minio_root_user,
        secret_key=config.minio_root_password.get_secret_value(),
        secure=False,
        http_client=PoolManager(timeout=Timeout(connect=3, read=8), retries=False),
    )


def ensure_bucket(client: Minio, bucket: str):
    from minio.error import S3Error

    if not client.bucket_exists(bucket):
        try:
            client.make_bucket(bucket)
        except S3Error as error:
            if error.code != "BucketAlreadyOwnedByYou":
                raise
