from fastapi import APIRouter, Depends, Response

from app.deps import ADMIN_ROLES, current_user, get_app_settings, get_db, require_roles
from app.users import service
from app.users.schemas import UserCreate, UserOut

router = APIRouter(prefix="/api/users", tags=["users"])


@router.post("", status_code=201, response_model=UserOut)
def create_user(body: UserCreate, actor=Depends(require_roles(*ADMIN_ROLES)),
                db=Depends(get_db), s=Depends(get_app_settings)):
    return service.create_user(db, s.knowledge_root, actor, body.user_id, body.display_name, body.role)


@router.get("", response_model=list[UserOut])
def list_users(actor=Depends(require_roles(*ADMIN_ROLES)), db=Depends(get_db)):
    return service.list_users(db, actor)


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: str, actor=Depends(current_user), db=Depends(get_db)):
    return service.get_user(db, actor, user_id)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: str, actor=Depends(require_roles(*ADMIN_ROLES)),
                db=Depends(get_db), s=Depends(get_app_settings)):
    service.delete_user(db, s.knowledge_root, actor, user_id)
    return Response(status_code=204)
