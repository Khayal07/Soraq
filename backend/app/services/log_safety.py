import re

_IDENTIFIER = re.compile(r"[a-z0-9_.]{1,40}")


def is_identifier(value: object) -> bool:
    """Whether a value from the LLM API can be logged: a short code such as "invalid_api_key".

    Free text can't, because it may repeat the person's query or a part of the API key.
    """
    return isinstance(value, str) and _IDENTIFIER.fullmatch(value) is not None
