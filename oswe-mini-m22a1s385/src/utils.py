def mask_sensitive(value: str, left: int = 3, right: int = 2, mask_char: str = '*') -> str:
    if not value or len(value) <= left + right:
        return mask_char * len(value)
    return value[:left] + (mask_char * (len(value) - left - right)) + value[-right:]
