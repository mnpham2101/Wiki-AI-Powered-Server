from app.chunking import Chunk


def make_chunk(doc_id="docA", index=0, text="some text", chunk_type="text", process_id="SWE.1",
               requirement_ids=None, heading=("Doc", "Section"), workspace_id="ws1") -> Chunk:
    return Chunk(
        chunk_type=chunk_type, text=text, heading_path=list(heading),
        chunk_id=f"{doc_id}:{index:04d}", chunk_index=index, doc_id=doc_id,
        requirement_ids=list(requirement_ids or []), workspace_id=workspace_id,
        process_id=process_id, source_filename=f"{doc_id}.md", source_format="markdown",
    )
