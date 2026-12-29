## Introduction

This document lists only found bugs in AI module.

## Removing the document and user can still query the info from the document
**Reproducing steps**
- login as bob
- bob uploads and embeds document sucessfully.
- bob can query and get answer from the document.
- bob deletes the document
- bob ask the same question again.
- found: AI still answers the same info. 
- expect: AI doesn't know the answer as the document is removed.
