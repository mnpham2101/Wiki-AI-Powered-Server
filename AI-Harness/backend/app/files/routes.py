import mimetypes

from fastapi import APIRouter, Depends, File, Response, UploadFile

from app.deps import current_user, get_app_settings, get_db
from app.files import service
from app.files.schemas import DocumentOut

router = APIRouter(prefix="/api/files", tags=["files"])


def _max_bytes(s) -> int:
    return s.max_upload_mb * 1024 * 1024


@router.post("", status_code=201, response_model=DocumentOut)
async def upload_file(file: UploadFile = File(...), user=Depends(current_user),
                      db=Depends(get_db), s=Depends(get_app_settings)):
    data = await file.read()
    return service.upload(db, s.knowledge_root, user, file.filename or "", data, _max_bytes(s))


@router.get("", response_model=list[DocumentOut])
def list_files(user=Depends(current_user), db=Depends(get_db)):
    return service.list_files(db, user)


@router.get("/{doc_id}", response_model=DocumentOut)
def get_file(doc_id: str, user=Depends(current_user), db=Depends(get_db)):
    return service.get_file(db, user, doc_id)


@router.get("/{doc_id}/content")
def get_content(doc_id: str, user=Depends(current_user), db=Depends(get_db), s=Depends(get_app_settings)):
    """Owner only. The AI service calls this with X-User-Id = owner_id (acting for the owner)."""
    doc, data = service.read_content(db, s.knowledge_root, user, doc_id)
    media_type = mimetypes.guess_type(doc["filename"])[0] or "application/octet-stream"
    return Response(content=data, media_type=media_type, headers={
        "X-Doc-Version": str(doc["version"]),
        "Content-Disposition": f'inline; filename="{doc["filename"]}"',
        "X-Content-Type-Options": "nosniff",
    })


@router.put("/{doc_id}", response_model=DocumentOut)
async def replace_file(doc_id: str, file: UploadFile = File(...), user=Depends(current_user),
                       db=Depends(get_db), s=Depends(get_app_settings)):
    data = await file.read()
    return service.replace(db, s.knowledge_root, user, doc_id, file.filename or "", data, _max_bytes(s))


@router.delete("/{doc_id}", status_code=204)
def delete_file(doc_id: str, user=Depends(current_user), db=Depends(get_db), s=Depends(get_app_settings)):
    service.delete(db, s.knowledge_root, user, doc_id)
    return Response(status_code=204)
