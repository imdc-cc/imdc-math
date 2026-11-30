"""Authenticated bridge between a Mathesar release grid and local Operations."""
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from mathesar.rpc.utils import connect
from mathesar.utils.imdc_endpoint import NoRedirect, TailnetTLS, local_endpoint


def identity(user, db_id, oid):
    with connect(db_id, user) as conn:
        row = conn.execute("""
            SELECT current_database(), session_user, current_user, n.nspname, c.relname, r.release_id
            FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
            CROSS JOIN release_meta.current_release r
            WHERE c.oid=%s AND c.relkind='r' AND n.nspname IN ('release_raw','release_staged')
              AND has_table_privilege(c.oid,'SELECT') AND has_schema_privilege(n.oid,'USAGE')
        """, (oid,)).fetchone()
    if not row or tuple(row[:3]) != ('studio_release', 'studio_release_reader', 'studio_release_reader'):
        raise PermissionError
    return dict(schema=row[3], table=row[4], release_id=row[5])


@never_cache
@require_POST
@csrf_protect
def calculation(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Sign in to Mathesar.'}, status=401)
    try:
        if (request.content_type != 'application/json'
                or not 0 < int(request.META.get('CONTENT_LENGTH') or 0) <= 32768):
            raise ValueError
        body = json.loads(request.body)
        db_id, oid = body['database_id'], body['table_oid']
        if type(db_id) is not int or type(oid) is not int or not 0 < oid < 2**32:
            raise ValueError
    except (ValueError, TypeError, KeyError, RecursionError):
        return JsonResponse({'error': 'Invalid calculation request.'}, status=400)
    if str(db_id) != os.environ.get('IMDC_RELEASE_DATABASE_ID'):
        return JsonResponse({'error': 'Choose the configured Studio release database.'}, status=403)
    try:
        context = identity(request.user, db_id, oid)
    except Exception:
        return JsonResponse({'error': 'The signed-in account needs the configured release reader.'}, status=403)
    if body.get('mode') == 'context':
        return JsonResponse(context)
    grid = body.get('grid')
    if not isinstance(grid, dict) or any(grid.get(k) != v for k, v in context.items()):
        return JsonResponse({'error': 'The table or release changed. Reopen the calculation.'}, status=409)
    try:
        url = local_endpoint()
        key = Path(os.environ['IMDC_OPERATIONS_KEY_FILE']).read_text().strip()
        if not key:
            raise ValueError
        payload = json.dumps({k: body.get(k) for k in ('mode', 'grid', 'prompt')}).encode()
        query = Request(url, data=payload, headers={'Content-Type': 'application/json', 'Authorization': 'Bearer '+key})
        opener = build_opener(ProxyHandler({}), NoRedirect(), TailnetTLS())
        try:
            response = opener.open(query, timeout=195)
        except HTTPError as exc:
            if exc.code not in (400, 409, 503):
                raise ValueError from None
            response = exc
        with response:
            raw = response.read(128 * 1024 + 1)
            if len(raw) > 128 * 1024:
                raise ValueError
            data = json.loads(raw)
            return JsonResponse(data, status=response.code)
    except (OSError, KeyError, ValueError, URLError):
        return JsonResponse({'error': 'The private Operations calculation service is unavailable.'}, status=503)
