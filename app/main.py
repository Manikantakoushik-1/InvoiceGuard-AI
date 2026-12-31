from contextlib import asynccontextmanager
from hashlib import sha256

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import review, sessions
from .extract import Invoice, inspect_pdf


@asynccontextmanager
async def lifespan(app):
    review.initialize()
    yield


app = FastAPI(title='InvoiceGuard AI', lifespan=lifespan)


@app.get('/health')
def health():
    return {'status':'ok'}


@app.get('/version')
def version():
    return {'application':'InvoiceGuard AI','version':'0.2.1'}


@app.post('/invoices/inspect')
def inspect(file: UploadFile):
    data = file.file.read(10 * 1024**2 + 1)
    if len(data) > 10 * 1024**2:
        raise HTTPException(413, 'Maximum size is 10 MB.')
    try:
        result = inspect_pdf(data)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    result['source_sha256'] = sha256(data).hexdigest()
    fields = Invoice(**result['fields'])
    source = sessions.Source(fields, result['method'] != 'PDF text', result['notices'], [])
    result['review'] = sessions.compare(fields, source)
    source.initial = result['review']['checks'].copy()
    result['inspection_id'] = sessions.register(source)
    return result


class Draft(BaseModel):
    fields: Invoice
    inspection_id: str
    confirm_edits: bool = False


@app.post('/invoices/check')
def check(draft: Draft):
    source = sessions.lookup(draft.inspection_id)
    if source is None:
        raise HTTPException(409, 'Inspection expired. Reopen the PDF and repeat your changes.')
    return sessions.compare(draft.fields, source)


@app.post('/invoices/reference', status_code=201)
def reference(draft: Draft):
    result = check(draft)
    if not result['can_record']:
        raise HTTPException(409, 'Resolve active warnings before recording a reference.')
    if result['edited'] and not draft.confirm_edits:
        raise HTTPException(409, 'Compare edits with the original and confirm the corrected draft.')
    try:
        review.remember(draft.fields)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {'status':'recorded'}


app.mount('/examples', StaticFiles(directory=review.ROOT.parent / 'examples'))
app.mount('/', StaticFiles(directory=review.ROOT / 'web', html=True))
