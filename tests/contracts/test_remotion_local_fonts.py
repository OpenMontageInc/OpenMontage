"""Bundled Remotion fonts must ship valid WOFF2 files and register latin + latin-ext."""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
LOCAL_FONTS_TS = REPO_ROOT / "remotion-composer" / "src" / "lib" / "localFonts.ts"

EXPECTED_SUBSETS = {
    "../fonts/SpaceGrotesk-latin.woff2": "LATIN",
    "../fonts/SpaceGrotesk-latin-ext.woff2": "LATIN_EXT",
    "../fonts/PlayfairDisplay-latin.woff2": "LATIN",
    "../fonts/PlayfairDisplay-latin-ext.woff2": "LATIN_EXT",
    "../fonts/PlayfairDisplay-Italic-latin.woff2": "LATIN",
    "../fonts/PlayfairDisplay-Italic-latin-ext.woff2": "LATIN_EXT",
}


def _parse_woff2_imports(ts_source: str) -> dict[str, str]:
    """Return {identifier: relative_woff2_path} for every WOFF2 import."""
    matches = re.findall(
        r'import\s+([A-Za-z_]\w*)\s+from\s+"([^"]+\.woff2)"\s*;', ts_source
    )
    assert len(matches) == len(set(matches)), f"Duplicate WOFF2 imports: {matches}"
    return dict(matches)


def _extract_range_constant(ts_source: str, name: str) -> str:
    match = re.search(rf'const\s+{name}\s*=\s*"([^"]+)"\s*;', ts_source)
    assert match, f"Missing unicode range constant {name} in localFonts.ts"
    return match.group(1)


def _parse_unicode_ranges(range_str: str) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    for start_hex, end_hex in re.findall(r"U\+([0-9A-Fa-f]+)(?:-([0-9A-Fa-f]+))?", range_str):
        start = int(start_hex, 16)
        end = int(end_hex, 16) if end_hex else start
        ranges.append((start, end))
    return ranges


def test_expected_six_woff2_subsets_exist_and_are_valid():
    source = LOCAL_FONTS_TS.read_text(encoding="utf-8")
    imports = _parse_woff2_imports(source)
    imported_paths = list(imports.values())
    assert len(imported_paths) == len(set(imported_paths)), f"Duplicate font paths: {imported_paths}"
    assert set(imported_paths) == set(EXPECTED_SUBSETS.keys())

    for rel_path in imported_paths:
        font_file = (LOCAL_FONTS_TS.parent / rel_path).resolve()
        assert font_file.is_file(), f"Missing bundled font file: {font_file}"
        header = font_file.read_bytes()[:4]
        assert header == b"wOF2", f"Invalid WOFF2 header in {font_file.name}: {header!r}"


def test_each_imported_subset_is_registered_with_its_expected_range():
    source = LOCAL_FONTS_TS.read_text(encoding="utf-8")
    imports = _parse_woff2_imports(source)
    ident_for_path = {rel_path: ident for ident, rel_path in imports.items()}

    # Verify each loader registers the matching family's latin and latin-ext pairs.
    space_block = re.search(
        r'export const loadSpaceGrotesk\b.*?register\(\s*"Space Grotesk"\s*,(.+?)\)\s*,?\s*\}\s*\)\s*;',
        source,
        re.DOTALL,
    )
    assert space_block, "Could not locate loadSpaceGrotesk register() call"
    space_pairs = set(
        re.findall(r"\[\s*([A-Za-z_]\w*)\s*,\s*(LATIN_EXT|LATIN)\s*\]", space_block.group(1))
    )
    assert space_pairs == {
        (ident_for_path["../fonts/SpaceGrotesk-latin.woff2"], "LATIN"),
        (ident_for_path["../fonts/SpaceGrotesk-latin-ext.woff2"], "LATIN_EXT"),
    }

    playfair_block = re.search(
        r'export const loadPlayfair\b.*?register\(\s*"Playfair Display"\s*,(.+?)\)\s*,?\s*\}\s*\)\s*;',
        source,
        re.DOTALL,
    )
    assert playfair_block, "Could not locate loadPlayfair register() call"
    playfair_pairs = set(
        re.findall(r"\[\s*([A-Za-z_]\w*)\s*,\s*(LATIN_EXT|LATIN)\s*\]", playfair_block.group(1))
    )
    assert playfair_pairs == {
        (ident_for_path["../fonts/PlayfairDisplay-latin.woff2"], "LATIN"),
        (ident_for_path["../fonts/PlayfairDisplay-latin-ext.woff2"], "LATIN_EXT"),
        (ident_for_path["../fonts/PlayfairDisplay-Italic-latin.woff2"], "LATIN"),
        (ident_for_path["../fonts/PlayfairDisplay-Italic-latin-ext.woff2"], "LATIN_EXT"),
    }


def test_registered_ranges_cover_turkish_and_latin_ext():
    source = LOCAL_FONTS_TS.read_text(encoding="utf-8")
    latin_ranges = _parse_unicode_ranges(_extract_range_constant(source, "LATIN"))
    latin_ext_ranges = _parse_unicode_ranges(_extract_range_constant(source, "LATIN_EXT"))

    # Turkish extended letters and currency sign must come from LATIN_EXT specifically.
    ext_required = "ĞğİŞş₺ŁłČčŘřŐőŰű"
    missing_ext = [
        ch for ch in ext_required if not any(lo <= ord(ch) <= hi for lo, hi in latin_ext_ranges)
    ]
    assert not missing_ext, f"Missing Unicode coverage in LATIN_EXT: {missing_ext}"

    combined = latin_ranges + latin_ext_ranges
    turkish_all = "ÇçĞğİıÖöŞşÜü₺"
    missing_all = [
        ch for ch in turkish_all if not any(lo <= ord(ch) <= hi for lo, hi in combined)
    ]
    assert not missing_all, f"Missing Turkish coverage across LATIN + LATIN_EXT: {missing_all}"
