"""Small hand-written Markdown in the exact shape build_markdown emits."""

SAMPLE = """# Requirements on Demo Driver

*Release R25-11 - published - Document ID 1100*

## Scope

This document specifies requirements on the Demo Driver module.

Entities: Demo Driver module

## 2 Conventions

### 2.1 Document Conventions

The verbal forms for the expression of obligation shall be used.

Functional Requirements:

- Configuration.

- Initialization.

### 2.2 Empty Section

## 3 Acronyms

Table 3.1: Acronyms used in this document

| Abbreviation: | Description: |
| --- | --- |
| SCL | Serial Clock |
| SDA | Serial Data |

## 4 Requirements

[CP_RS_DEMO_00001] Demo Driver Setup ⌈

| Description: | The driver shall provide a setup service. |
| --- | --- |
| Rationale: | To prepare a fault free transmission. |

⌋

[CP_RS_DEMO_00002] Demo Driver Speed ⌈

| Description: | The driver shall support Fast-mode. |
| --- | --- |
| Rationale: | – |

⌋

![Figure 4.1](demo-figure-4.1.svg)

```plantuml
@startuml
' Diagram-ID: 4.1
# not a heading
rectangle "Driver" as n1
@enduml
```

Figure 4.1: Driver overview
"""
