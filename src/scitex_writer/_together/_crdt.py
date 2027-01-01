"""The library that merges what several write (Yjs in Python). It is optional."""

try:
    from pycrdt import (
        Awareness,
        Decoder,
        Doc,
        Text,
        YMessageType,
        YSyncMessageType,
        create_awareness_message,
        create_sync_message,
        create_update_message,
        handle_sync_message,
        read_message,
        write_message,
        write_var_uint,
    )
except ImportError as error:
    raise ImportError(
        "Writing together needs pycrdt: pip install 'scitex-writer[all]'"
    ) from error

__all__ = [
    "Awareness",
    "Decoder",
    "Doc",
    "Text",
    "YMessageType",
    "YSyncMessageType",
    "create_awareness_message",
    "create_sync_message",
    "create_update_message",
    "handle_sync_message",
    "read_message",
    "write_message",
    "write_var_uint",
]
