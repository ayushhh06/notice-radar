"""Screenshot storage: S3 (private, presigned links) when deployed, a local folder otherwise."""
import os

BUCKET = os.environ.get("MEDIA_BUCKET")
LOCAL = os.path.join(os.environ.get("LOCAL_DIR", "."), "local_uploads")
_s3 = None


def _client():
    global _s3
    if _s3 is None:
        import boto3
        from botocore.config import Config
        region = os.environ.get("AWS_REGION")
        kw = {"region_name": region} if region else {}
        if region:
            kw["endpoint_url"] = f"https://s3.{region}.amazonaws.com"
        _s3 = boto3.client("s3", config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}), **kw)
    return _s3


def put(notice_id, data, fmt):
    key = f"notices/{notice_id}.{fmt}"
    if BUCKET:
        _client().put_object(Bucket=BUCKET, Key=key, Body=data, ContentType=f"image/{fmt}")
    else:
        os.makedirs(LOCAL, exist_ok=True)
        with open(os.path.join(LOCAL, f"{notice_id}.{fmt}"), "wb") as f:
            f.write(data)
    return key


def url(key):
    if not key:
        return None
    if BUCKET:
        return _client().generate_presigned_url(
            "get_object", Params={"Bucket": BUCKET, "Key": key}, ExpiresIn=3600)
    return "/uploads/" + os.path.basename(key)
