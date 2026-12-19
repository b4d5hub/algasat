"""Object storage for raw NetCDF and processed outputs: MinIO in Docker/production,
a local folder in development and tests. Same key layout for both."""
import hashlib
import re
import shutil
from pathlib import Path

from django.conf import settings


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def variable_set_hash(variables):
    """Canonical hash: SHA-256 of sorted variable names joined with commas."""
    return hashlib.sha256(",".join(sorted(variables)).encode()).hexdigest()


def safe_segment(value):
    """Object-key segment valid on every file system (Windows forbids : * ? " < > | and more)."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", str(value)) or "_"


def raw_key(dataset_id, dataset_version, day, aoi_id, variables, sha256):
    dataset_id, dataset_version = safe_segment(dataset_id), safe_segment(dataset_version)
    return (f"raw/copernicus/{dataset_id}/{dataset_version}/{day:%Y-%m-%d}/"
            f"{aoi_id}/{variable_set_hash(variables)}/{sha256}.nc")


def processed_prefix(detector_version, aoi_id, day, run_id):
    return f"processed/{detector_version}/{aoi_id}/{day:%Y-%m-%d}/{run_id}/"


def baseline_key(aoi_id, layer, version_key, name):
    return f"baseline/{aoi_id}/{layer}/{version_key}/{name}.nc"


def report_prefix(report_id):
    return f"reports/{report_id}/"


class IntegrityError(RuntimeError):
    pass


class LocalStore:
    def __init__(self, root, bucket):
        self.bucket = bucket
        self.root = Path(root) / bucket

    def _path(self, key):
        path = (self.root / key).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError("key escapes the store")
        return path

    def put_file(self, key, path, content_type="application/octet-stream"):
        target = self._path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)

    def get_file(self, key, path):
        shutil.copyfile(self._path(key), path)

    def exists(self, key):
        return self._path(key).exists()

    def open(self, key):
        return open(self._path(key), "rb")


class MinioStore:
    def __init__(self, conf):
        from minio import Minio
        self.bucket = conf["bucket"]
        self.client = Minio(conf["minio_endpoint"], access_key=conf["minio_access_key"],
                            secret_key=conf["minio_secret_key"], secure=conf["minio_secure"])

    def put_file(self, key, path, content_type="application/octet-stream"):
        self.client.fput_object(self.bucket, key, str(path), content_type=content_type)

    def get_file(self, key, path):
        self.client.fget_object(self.bucket, key, str(path))

    def exists(self, key):
        from minio.error import S3Error
        try:
            self.client.stat_object(self.bucket, key)
            return True
        except S3Error:
            return False

    def open(self, key):
        return self.client.get_object(self.bucket, key)


def store():
    conf = settings.STORAGE
    if conf["backend"] == "minio":
        return MinioStore(conf)
    return LocalStore(conf["local_root"], conf["bucket"])


def fetch_verified(st, key, sha256, path):
    """Download an object and check its SHA-256 against the catalogue."""
    st.get_file(key, path)
    actual = sha256_file(path)
    if actual != sha256:
        raise IntegrityError(f"checksum mismatch for {key}: {actual} != {sha256}")
