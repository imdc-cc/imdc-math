from mathesar.models.base import Database, Server
from mathesar.rpc.tables import views


def test_named_views_are_private_and_table_scoped(rf, user_alice, user_bob):
    server = Server.objects.create(host="example.test")
    first = Database.objects.create(name="first", server=server)
    second = Database.objects.create(name="second", server=server)
    request = rf.post("/api/rpc/v0/")
    request.user = user_alice
    scope = dict(database_id=first.pk, table_oid=101, request=request)
    views.save(**scope, name="Deliveries", state="alice-private")
    views.save(**scope, name="Deliveries", state="alice-updated")
    assert views.list_(**scope) == [{"name": "Deliveries", "state": "alice-updated"}]
    assert views.list_(**{**scope, "table_oid": 102}) == []
    assert views.list_(**{**scope, "database_id": second.pk}) == []
    request.user = user_bob
    assert views.list_(**scope) == []
    views.save(**scope, name="Deliveries", state="bob-private")
    views.delete(**scope, name="Deliveries")
    assert views.list_(**scope) == []
    request.user = user_alice
    assert views.list_(**scope) == [{"name": "Deliveries", "state": "alice-updated"}]
