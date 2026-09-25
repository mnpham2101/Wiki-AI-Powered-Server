from app.chunking import segment_blocks, split_by_structure

from .sample_markdown import SAMPLE


def _body(title: str) -> str:
    _, sections = split_by_structure(SAMPLE)
    return next(s.body for s in sections if s.title == title)


def test_table_with_caption_is_its_own_block():
    blocks = segment_blocks(_body("Acronyms"))
    assert [b.kind for b in blocks] == ["table"]
    table = blocks[0]
    assert table.caption == "Table 3.1: Acronyms used in this document"
    assert table.table_id == "3.1"
    assert table.header == ["Abbreviation:", "Description:"]
    assert table.rows == [["SCL", "Serial Clock"], ["SDA", "Serial Data"]]
    assert table.raw.splitlines()[1] == "| --- | --- |"


def test_lead_in_stays_with_its_bullets():
    blocks = segment_blocks(_body("Document Conventions"))
    assert [b.kind for b in blocks] == ["text"]
    units = [u.text for u in blocks[0].units]
    assert units == [
        "The verbal forms for the expression of obligation shall be used.",
        "Functional Requirements:\n\n- Configuration.\n\n- Initialization.",
    ]


def test_requirement_is_one_unit_with_nested_table_inside():
    blocks = segment_blocks(_body("Requirements"))
    assert [b.kind for b in blocks] == ["text", "diagram"]
    units = blocks[0].units
    assert [u.requirement_id for u in units] == ["CP_RS_DEMO_00001", "CP_RS_DEMO_00002"]
    assert units[0].text.startswith("[CP_RS_DEMO_00001] Demo Driver Setup ⌈")
    assert units[0].text.endswith("⌋")
    assert "| Description: | The driver shall provide a setup service. |" in units[0].text


def test_diagram_block_takes_image_plantuml_and_caption():
    diagram = segment_blocks(_body("Requirements"))[1]
    assert (diagram.figure_id, diagram.svg_path) == ("4.1", "demo-figure-4.1.svg")
    assert diagram.caption == "Figure 4.1: Driver overview"
    assert diagram.plantuml == "@startuml\n' Diagram-ID: 4.1\n# not a heading\nrectangle \"Driver\" as n1\n@enduml\n"


def test_diagram_caption_before_the_image_is_also_found():
    body = "Figure 2.3: Before caption\n\n![Figure 2.3](f.svg)\n\n```plantuml\n@startuml\n@enduml\n```\n"
    blocks = segment_blocks(body)
    assert [b.kind for b in blocks] == ["diagram"]
    assert blocks[0].caption == "Figure 2.3: Before caption"


def test_diagram_without_exported_svg():
    body = "[Figure 7.1 - SVG not exported]\n\n```plantuml\n@startuml\n@enduml\n```\n\nFigure 7.1: Sequence"
    diagram = segment_blocks(body)[0]
    assert (diagram.figure_id, diagram.svg_path, diagram.caption) == ("7.1", "", "Figure 7.1: Sequence")


def test_text_around_table_is_split_into_separate_blocks():
    body = "Before.\n\n| a | b |\n| --- | --- |\n| 1 | 2 |\n\nAfter."
    assert [b.kind for b in segment_blocks(body)] == ["text", "table", "text"]


def test_escaped_pipe_stays_inside_its_cell():
    body = "| h1 | h2 |\n| --- | --- |\n| a \\| b | c |"
    assert segment_blocks(body)[0].rows == [["a \\| b", "c"]]


def test_empty_body_gives_no_blocks():
    assert segment_blocks("") == []
