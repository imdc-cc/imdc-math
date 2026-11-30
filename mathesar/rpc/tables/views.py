"""Named spreadsheet configurations private to the requesting user."""
from typing import TypedDict

from modernrpc.core import REQUEST_KEY

from mathesar.models.base import PrivateTableView
from mathesar.rpc.decorators import mathesar_rpc_method


class SavedView(TypedDict):
    name: str
    state: str


def _views(request, database_id, table_oid):
    return PrivateTableView.objects.filter(owner=request.user, database_id=database_id, table_oid=table_oid)


@mathesar_rpc_method(name="tables.views.list", auth="login")
def list_(*, database_id: int, table_oid: int, **kwargs) -> list[SavedView]:
    """Return only the caller's saved table views."""
    return list(_views(kwargs[REQUEST_KEY], database_id, table_oid).order_by("name").values("name", "state"))


@mathesar_rpc_method(name="tables.views.save", auth="login")
def save(*, database_id: int, table_oid: int, name: str, state: str, **kwargs) -> None:
    """Create or replace a named configuration within the caller's table scope."""
    name = name.strip()
    if not name or len(name) > 128 or not isinstance(state, str) or len(state) > 65536:
        raise ValueError("Invalid view name or configuration")
    PrivateTableView.objects.update_or_create(
        owner=kwargs[REQUEST_KEY].user, database_id=database_id, table_oid=table_oid, name=name,
        defaults={"state": state},
    )


@mathesar_rpc_method(name="tables.views.delete", auth="login")
def delete(*, database_id: int, table_oid: int, name: str, **kwargs) -> None:
    """Remove a named configuration from the caller's table scope."""
    _views(kwargs[REQUEST_KEY], database_id, table_oid).filter(name=name).delete()
