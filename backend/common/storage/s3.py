import logging
import mimetypes
import os
import re
import uuid
from datetime import datetime, timezone
from typing import BinaryIO, Iterable

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings

logger = logging.getLogger(__name__)


class S3StorageError(Exception):
    """Raised when file validation or AWS S3 operations fail."""


class S3StorageService:
    """
    Single production-grade reusable AWS S3 service for all Zepcart apps.
    Stores only object keys in MySQL and resolves public CDN or temporary presigned URLs on demand.
    """

    ALLOWED_IMAGE_TYPES = {
        "image/jpeg",
        "image/png",
        "image/webp",
    }
    ALLOWED_DOC_TYPES = {
        "application/pdf",
        "image/jpeg",
        "image/png",
    }
    MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

    def __init__(self) -> None:
        self._client = None

    @property
    def bucket_name(self) -> str:
        return settings.AWS_STORAGE_BUCKET_NAME

    @property
    def region_name(self) -> str:
        return settings.AWS_S3_REGION_NAME

    @property
    def custom_domain(self) -> str:
        return getattr(settings, "AWS_S3_CUSTOM_DOMAIN", "")

    @property
    def default_presign_expiry(self) -> int:
        return int(getattr(settings, "AWS_S3_PRESIGN_EXPIRY", 900))

    @property
    def client(self):
        if self._client is None:
            boto_config = Config(
                region_name=self.region_name,
                signature_version="s3v4",
                s3={"addressing_style": "virtual"},
                retries={"max_attempts": 3, "mode": "standard"},
                connect_timeout=5,
                read_timeout=15,
            )
            client_kwargs = {
                "service_name": "s3",
                "region_name": self.region_name,
                "config": boto_config,
            }
            access_key = getattr(settings, "AWS_ACCESS_KEY_ID", "")
            secret_key = getattr(settings, "AWS_SECRET_ACCESS_KEY", "")
            if access_key and secret_key:
                client_kwargs["aws_access_key_id"] = access_key
                client_kwargs["aws_secret_access_key"] = secret_key

            self._client = boto3.client(**client_kwargs)
        return self._client

    @staticmethod
    def _sanitize_filename(filename: str) -> str:
        base_name = os.path.basename(filename or "file")
        name, ext = os.path.splitext(base_name)
        safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "-", name).strip("-")[:60] or "asset"
        safe_ext = re.sub(r"[^a-zA-Z0-9.]+", "", ext).lower()[:10]
        return f"{safe_name}{safe_ext}"

    def build_object_key(self, folder: str, entity_id: int | str, filename: str) -> str:
        """
        Builds a partitioned, collision-free S3 key:
        e.g. seller-kyc/14/2026/12/9f8e7d6c5b4a_gst-cert.pdf
        """
        clean_folder = folder.strip("/")
        date_prefix = datetime.now(timezone.utc).strftime("%Y/%m")
        unique_prefix = uuid.uuid4().hex
        safe_filename = self._sanitize_filename(filename)
        return f"{clean_folder}/{entity_id}/{date_prefix}/{unique_prefix}_{safe_filename}"

    def validate_file(
        self,
        file_obj: BinaryIO,
        allowed_mime_types: set[str] | None = None,
        max_bytes: int | None = None,
    ) -> str:
        allowed = allowed_mime_types or self.ALLOWED_IMAGE_TYPES
        limit = max_bytes or self.MAX_UPLOAD_BYTES

        file_size = getattr(file_obj, "size", None)
        if file_size is None:
            pos = file_obj.tell()
            file_obj.seek(0, os.SEEK_END)
            file_size = file_obj.tell()
            file_obj.seek(pos)

        if file_size <= 0:
            raise S3StorageError("Uploaded file is empty.")
        if file_size > limit:
            raise S3StorageError(f"File exceeds maximum allowed size of {limit // (1024 * 1024)} MB.")

        content_type = getattr(file_obj, "content_type", None)
        if not content_type:
            guessed, _ = mimetypes.guess_type(getattr(file_obj, "name", ""))
            content_type = guessed or "application/octet-stream"

        if content_type not in allowed:
            raise S3StorageError(f"Unsupported file type: {content_type}.")

        return content_type

    def upload_fileobj(
        self,
        file_obj: BinaryIO,
        folder: str,
        entity_id: int | str,
        allowed_mime_types: set[str] | None = None,
        max_bytes: int | None = None,
        is_public: bool = True,
        cache_control: str = "public, max-age=31536000, immutable",
    ) -> str:
        """
        Validates and streams a file object to S3 with AES-256 encryption.
        Returns the generated S3 object key.
        """
        content_type = self.validate_file(
            file_obj=file_obj,
            allowed_mime_types=allowed_mime_types,
            max_bytes=max_bytes,
        )
        filename = getattr(file_obj, "name", "upload.bin")
        object_key = self.build_object_key(folder=folder, entity_id=entity_id, filename=filename)

        extra_args = {
            "ContentType": content_type,
            "ServerSideEncryption": "AES256",
        }
        if is_public and cache_control:
            extra_args["CacheControl"] = cache_control

        try:
            file_obj.seek(0)
            self.client.upload_fileobj(
                Fileobj=file_obj,
                Bucket=self.bucket_name,
                Key=object_key,
                ExtraArgs=extra_args,
            )
        except (ClientError, BotoCoreError) as exc:
            logger.exception("S3 upload failed for key=%s", object_key)
            raise S3StorageError("Failed to upload file to S3 storage.") from exc

        return object_key

    def generate_presigned_upload_url(
        self,
        folder: str,
        entity_id: int | str,
        filename: str,
        content_type: str,
        allowed_mime_types: set[str] | None = None,
        expires_in: int | None = None,
    ) -> dict[str, str]:
        allowed = allowed_mime_types or self.ALLOWED_IMAGE_TYPES
        if content_type not in allowed:
            raise S3StorageError(f"Unsupported content type for direct upload: {content_type}.")

        object_key = self.build_object_key(folder=folder, entity_id=entity_id, filename=filename)
        expiry = expires_in or self.default_presign_expiry

        try:
            upload_url = self.client.generate_presigned_url(
                ClientMethod="put_object",
                Params={
                    "Bucket": self.bucket_name,
                    "Key": object_key,
                    "ContentType": content_type,
                    "ServerSideEncryption": "AES256",
                },
                ExpiresIn=expiry,
                HttpMethod="PUT",
            )
        except (ClientError, BotoCoreError) as exc:
            logger.exception("Presigned PUT URL generation failed for key=%s", object_key)
            raise S3StorageError("Unable to initialize direct S3 upload.") from exc

        return {
            "object_key": object_key,
            "upload_url": upload_url,
            "expires_in": str(expiry),
        }

    def generate_presigned_download_url(self, object_key: str, expires_in: int | None = None) -> str:
        if not object_key:
            return ""
        expiry = expires_in or self.default_presign_expiry
        try:
            return self.client.generate_presigned_url(
                ClientMethod="get_object",
                Params={
                    "Bucket": self.bucket_name,
                    "Key": object_key,
                },
                ExpiresIn=expiry,
                HttpMethod="GET",
            )
        except (ClientError, BotoCoreError) as exc:
            logger.exception("Presigned GET URL generation failed for key=%s", object_key)
            raise S3StorageError("Unable to generate secure file link.") from exc

    def get_public_url(self, object_key: str | None) -> str | None:
        if not object_key:
            return None
        clean_key = object_key.lstrip("/")
        if self.custom_domain:
            return f"https://{self.custom_domain.rstrip('/')}/{clean_key}"
        return f"https://{self.bucket_name}.s3.{self.region_name}.amazonaws.com/{clean_key}"

    def delete_object(self, object_key: str | None) -> None:
        if not object_key:
            return
        try:
            self.client.delete_object(Bucket=self.bucket_name, Key=object_key)
        except (ClientError, BotoCoreError) as exc:
            logger.exception("S3 delete failed for key=%s", object_key)
            raise S3StorageError("Failed to delete file from S3 storage.") from exc

    def delete_objects(self, object_keys: Iterable[str]) -> None:
        keys = [{"Key": k} for k in object_keys if k]
        if not keys:
            return
        try:
            for idx in range(0, len(keys), 1000):
                batch = keys[idx : idx + 1000]
                self.client.delete_objects(
                    Bucket=self.bucket_name,
                    Delete={"Objects": batch, "Quiet": True},
                )
        except (ClientError, BotoCoreError) as exc:
            logger.exception("S3 batch delete failed for %d keys", len(keys))
            raise S3StorageError("Failed to delete files from S3 storage.") from exc


s3_service = S3StorageService()
