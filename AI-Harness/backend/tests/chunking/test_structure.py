from app.chunking import split_by_structure

from .sample_markdown import SAMPLE


def test_document_metadata():
    meta, _ = split_by_structure(SAMPLE)
    assert meta.title == "Requirements on Demo Driver"
    assert (meta.release, meta.status, meta.document_id) == ("R25-11", "published", "1100")
    assert meta.entities == ["Demo Driver module"]


def test_sections_in_order_with_numbers_and_levels():
    _, sections = split_by_structure(SAMPLE)
    assert [(s.level, s.number, s.title) for s in sections] == [
        (1, "", "Requirements on Demo Driver"),
        (2, "", "Scope"),
        (2, "2", "Conventions"),
        (3, "2.1", "Document Conventions"),
        (3, "2.2", "Empty Section"),
        (2, "3", "Acronyms"),
        (2, "4", "Requirements"),
    ]


def test_heading_path_includes_ancestors_and_resets_on_sibling():
    _, sections = split_by_structure(SAMPLE)
    by_title = {s.title: s for s in sections}
    assert by_title["Document Conventions"].heading_path == [
        "Requirements on Demo Driver", "2 Conventions", "2.1 Document Conventions"]
    assert by_title["Empty Section"].heading_path[-2:] == ["2 Conventions", "2.2 Empty Section"]
    assert by_title["Acronyms"].heading_path == ["Requirements on Demo Driver", "3 Acronyms"]


def test_empty_section_kept_with_empty_body():
    _, sections = split_by_structure(SAMPLE)
    assert next(s for s in sections if s.title == "Empty Section").body == ""


def test_version_line_is_not_part_of_any_body():
    _, sections = split_by_structure(SAMPLE)
    assert not any("Release R25-11" in s.body for s in sections)


def test_hash_inside_plantuml_fence_is_not_a_heading():
    _, sections = split_by_structure(SAMPLE)
    body = next(s for s in sections if s.title == "Requirements").body
    assert "# not a heading" in body
    assert not any(s.title == "not a heading" for s in sections)


def test_letter_numbered_appendix_heading():
    _, sections = split_by_structure("# T\n\n## A Change history\n\n### A.1 Item history\n\ntext\n")
    assert [(s.number, s.title) for s in sections[1:]] == [("A", "Change history"), ("A.1", "Item history")]
