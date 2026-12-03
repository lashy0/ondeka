from typing import TypedDict

from litestar.datastructures import UploadFile


class FileUpload(TypedDict):
    """A single file uploaded in a multipart form."""

    file: UploadFile
