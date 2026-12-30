"""Parse source paths while preserving the original rename expression."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedPath:
    raw_path: str
    current_path: str
    previous_path: str | None


def parse_source_path(raw_path: str) -> ParsedPath:
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("Source path must be a non-empty string.")

    if "=>" not in raw_path:
        return ParsedPath(raw_path, raw_path, None)

    if raw_path.count("=>") != 1:
        raise ValueError("Ambiguous rename expression.")

    if "{" in raw_path or "}" in raw_path:
        match = re.fullmatch(
            r"([^{}]*)\{([^{}]*?) => ([^{}]*?)\}([^{}]*)",
            raw_path,
        )
        if match is None:
            raise ValueError("Invalid braced rename expression.")

        prefix, old_part, new_part, suffix = match.groups()
        # An empty brace side can leave adjacent separators at the join, e.g.
        # rx/{util => }/functions -> rx//functions. Keep raw_path verbatim but
        # reconstruct the actual path with a single directory separator.
        previous_path = re.sub(r"/{2,}", "/", prefix + old_part + suffix)
        current_path = re.sub(r"/{2,}", "/", prefix + new_part + suffix)
    else:
        parts = raw_path.split(" => ")
        if len(parts) != 2:
            raise ValueError("Invalid plain rename expression.")

        previous_path, current_path = parts

    if not previous_path.strip() or not current_path.strip():
        raise ValueError("Rename paths must not be empty.")

    if previous_path == current_path:
        raise ValueError("Rename paths must differ.")

    return ParsedPath(raw_path, current_path, previous_path)
