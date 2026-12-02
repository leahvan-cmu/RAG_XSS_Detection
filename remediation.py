from pathlib import Path
import difflib


def create_patch(original_code, fixed_code):
    """Create a unified diff showing the proposed change."""

    original_lines = original_code.splitlines(
        keepends=True
    )

    fixed_lines = fixed_code.splitlines(
        keepends=True
    )

    patch = difflib.unified_diff(
        original_lines,
        fixed_lines,
        fromfile="original",
        tofile="proposed_fix"
    )

    return "".join(patch)


def save_proposed_fix(
    original_code,
    fixed_code,
    output_path
):
    """
    Save a proposed fix to a separate file.
    Does not overwrite the original source.
    """

    output_path = Path(output_path)

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    output_path.write_text(
        fixed_code,
        encoding="utf-8"
    )

    return output_path


def review_fix(original_code, fixed_code):
    """Return a diff for reviewing the proposed fix."""

    return create_patch(
        original_code,
        fixed_code
    )