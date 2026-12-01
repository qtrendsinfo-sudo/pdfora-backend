import re


def parse_page_selection(
    value: str | None,
    page_count: int,
    *,
    blank_means_all: bool = False,
) -> list[int]:
    if page_count < 0:
        raise ValueError("Page count cannot be negative.")

    selection = (value or "").strip()
    if not selection:
        return list(range(page_count)) if blank_means_all else []

    selected_pages = []
    seen_pages = set()
    for token in selection.split(","):
        match = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+))?\s*", token)
        if not match:
            raise ValueError("Enter pages as numbers or ranges, e.g. 1,3-5.")

        start = int(match.group(1))
        end = int(match.group(2) or start)
        if start < 1 or end < start or end > page_count:
            raise ValueError(
                f"Page range {token.strip()!r} is outside the document."
            )

        for page_number in range(start, end + 1):
            page_index = page_number - 1
            if page_index not in seen_pages:
                selected_pages.append(page_index)
                seen_pages.add(page_index)

    return selected_pages
