---
title: Deck Title
description: One-line description for the HTML meta tag
---

# Section title

**Optional eyebrow (a lone bold line)**

Optional subtitle. The first and last sections render as photo covers;
other sections render as numbered dividers.

## Slide title (a short phrase)

Lead sentence. Keep sentences short and formal.

| Keyword | Description |
| --- | --- |
| **Term** | One simple sentence. |

## Diagram slide

**Input:** one phrase. **Output:** one phrase.

![h:420 Caption phrase](../../assets/diagram.svg)

<!--
Rules: "#" = section divider, "##" = slide, "###" = in-slide label.
"![h:N caption](path)" sets image height in pixels (keep width <= 1150).
Build: python build_deck.py hackathon-presentation.md
-->
