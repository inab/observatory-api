from fastapi import APIRouter, HTTPException, Request
import json
from fastapi.responses import JSONResponse, StreamingResponse
from app.helpers.utils import prepareToolMetadata, prepare_sources_labels, prepareMetadataForEvaluation, prepareListsIds, keep_first_label, hydrate_fairsoft, hydrate_documentation_availability, clean_edam_terms
from app.helpers.makejson import build_json_ld
from app.helpers.makecff import create_cff
from app.helpers.database import connect_DB
from app.routes.search import _hydrate_publications
from bson import ObjectId

router = APIRouter()

tools_collection, stats, pubs_collection, availability_collection = connect_DB()



@router.get('/names_type_labels', tags=["tools"])
async def names_type_labels():
    tools = list(tools_collection.find({'source': {'$ne': ['galaxy_metadata']}}, {
        '_id': 0,
        'data.label': 1,
        'data.type': 1,
        'data.name': 1
    }))

    resp = [keep_first_label(tool) for tool in tools]
    return JSONResponse(content=resp)

@router.get('', tags=["tools"])
async def tool_metadata(name: str = None, id: str = None, documentation_status: bool = False):
    if not name and not id:
        raise HTTPException(status_code=400, detail="No tool name or id provided")
    if id:
        if not ObjectId.is_valid(id):
            raise HTTPException(status_code=400, detail="Invalid id format")
        tool = tools_collection.find_one({'_id': ObjectId(id)})
    else:
        tool = tools_collection.find_one({'data.name': name})
    '''
    if tool:
        pub_ids_raw = tool['data'].get("publication", [])
        if pub_ids_raw:
            def to_object_id(x):
                if isinstance(x, ObjectId):
                    return x
                if isinstance(x, str) and ObjectId.is_valid(x):
                    return ObjectId(x)
                return x  # leave as-is; you can also choose to drop/raise
            pub_ids = [to_object_id(x) for x in pub_ids_raw]

            # 2) Use the proper handle for the publications collection
            pubs = list(
                pubs_collection.find(
                    {"_id": {"$in": pub_ids}},
                    {"data": 1}  # _id is included by default unless excluded
                    )
            )
            print(pubs)
            # build order index from the pub_ids array
            idx = {pid: i for i, pid in enumerate(pub_ids)}
            # reorder pubs according to that index
            pubs.sort(key=lambda p: idx.get(p["_id"], 10**9))

            # replace with just the 'data' dicts
            tool['data']["publication"] = [p["data"] for p in pubs]
        '''

    if not tool:
        raise HTTPException(status_code=404, detail="Tool not found")
    tool_id = str(tool['_id'])
    last_updated_at = tool.get('last_updated_at')
    tool = tool['data']
    if tool:
        tool['id'] = tool_id
        # Sent back by the front end to POST /tools/jsonld (schema:dateModified)
        if last_updated_at is not None:
            tool['last_updated_at'] = str(last_updated_at)
        clean_edam_terms(tool)
        hydrate_fairsoft([tool], stats)
        if documentation_status:
            hydrate_documentation_availability(tool, availability_collection)
        tool = prepare_sources_labels(tool)
        tool = prepareToolMetadata(tool)
        tool = prepareListsIds(tool)
        return JSONResponse(content=tool)
    else:
        raise HTTPException(status_code=400, detail="Something went wrong :(")


# Tools per Mongo batch / publication lookup while streaming /tools/all.
ALL_TOOLS_BATCH_SIZE = 500


def _iter_all_tools_json():
    """Yield /tools/all as JSON chunks, one batch of tools at a time.

    The collection is far too big (~50k tools, ~150 MB before resolving publications) to
    build as a single in-memory list + JSONResponse, so it is streamed instead. Each batch's
    `data.publication` ids are resolved with one `$in` query against pubs_collection.
    This is a sync generator on purpose: Starlette iterates it in a threadpool, so the
    blocking pymongo calls do not stall the event loop.
    """
    cursor = tools_collection.find(
        {}, projection={'_id': 1, 'source': 1, 'data': 1}, batch_size=ALL_TOOLS_BATCH_SIZE
    )
    yield '{"message": {"tools": ['
    first = True
    batch = []
    try:
        for entry in cursor:
            batch.append(entry)
            if len(batch) >= ALL_TOOLS_BATCH_SIZE:
                yield _serialize_tools_batch(batch, first)
                first = False
                batch = []
        if batch:
            yield _serialize_tools_batch(batch, first)
    finally:
        cursor.close()
    yield ']}, "code": "SUCCESS"}'


def _serialize_tools_batch(batch, first):
    _hydrate_publications([entry['data'] for entry in batch if entry.get('data')], pubs_collection)
    # Top-level string `id` (same value GET /tools?id= accepts) instead of the raw ObjectId.
    body = ','.join(
        json.dumps({'id': str(entry['_id']), 'source': entry.get('source'), 'data': entry.get('data')}, default=str)
        for entry in batch
    )
    return body if first else ',' + body


@router.get('/all', tags=["tools"])
async def get_all_tools():
    # Headers are sent before the body, so a failure mid-stream cannot become a 4xx/5xx; it
    # aborts the connection and the client gets truncated (invalid) JSON instead.
    return StreamingResponse(
        _iter_all_tools_json(),
        media_type='application/json',
        headers={'Content-Disposition': 'attachment; filename="tools.json"'},
    )


@router.post('/jsonld', tags=["tools"])
async def tool_jsonld(request: Request):
    body = await request.json()
    tool = body['data']
    if not tool.get('last_updated_at') and body.get('last_updated_at'):
        tool['last_updated_at'] = body['last_updated_at']
    try:
        tool = prepareMetadataForEvaluation(tool)
        tool = build_json_ld(tool)
    except:
        raise HTTPException(status_code=400, detail="Something went wrong when building the JSON-LD :(")
    return JSONResponse(content=tool)

@router.post('/cff', tags=["tools"])
async def tool_cff(request: Request):
    tool = await request.json()
    tool = tool['data']
    try:
        tool = prepareMetadataForEvaluation(tool)
        cff = create_cff(tool)
    except:
        raise HTTPException(status_code=400, detail="Something went wrong when building the CFF :(")
    return JSONResponse(content=cff)
