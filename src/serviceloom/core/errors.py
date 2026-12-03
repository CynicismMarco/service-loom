"""Domain errors shared by ServiceLoom services."""


class ServiceLoomError(Exception):
    """Base class for expected service errors."""


class PathViolationError(ServiceLoomError):
    """Raised when a requested path escapes the configured workspace."""


class JobNotFoundError(ServiceLoomError):
    """Raised when a job name is not present in the allowlist."""


class JobParameterError(ServiceLoomError):
    """Raised when job parameters are missing or contain unsafe characters."""


class JobExecutionError(ServiceLoomError):
    """Raised when an allowlisted job fails to start or times out."""


class UploadNotFoundError(ServiceLoomError):
    """Raised when an upload session does not exist."""


class UploadChunkError(ServiceLoomError):
    """Raised when a chunk index or payload is invalid."""


class UploadIncompleteError(ServiceLoomError):
    """Raised when an upload is completed before all chunks arrive."""


class UploadTooLargeError(ServiceLoomError):
    """Raised when an upload exceeds the configured size limit."""


class DocumentNotFoundError(ServiceLoomError):
    """Raised when a document id cannot be updated."""


class DigestFormatError(ServiceLoomError):
    """Raised when the model output cannot be parsed into a digest."""
