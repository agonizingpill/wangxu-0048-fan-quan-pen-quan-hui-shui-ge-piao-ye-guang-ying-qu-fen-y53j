"""Expose inspection batches and polarimeter orientation approval."""
from fastapi import APIRouter,Depends
from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain import batches
from domain.circuits import Ref

router=APIRouter(tags=["Inspection batches"])


@router.post("/circuits/{code}/batches/{batch_code}",status_code=201)
def start(code:str,batch_code:Ref,actor=Depends(allow("admin","operator"))):
    with transaction() as conn:
        return batches.open_batch(conn,code,batch_code,actor["username"])


@router.post("/circuits/{code}/batch/orientation",status_code=201)
def orient(code:str,form:batches.OrientationInput,actor=Depends(allow("admin"))):
    with transaction() as conn:
        return batches.approve(conn,code,form,actor["username"])


@router.get("/circuits/{code}/batch")
def status(code:str,_actor=Depends(allow())):
    with transaction() as conn:
        row=batches.open_for_circuit(conn,code) or batches.latest_for_circuit(conn,code)
        if not row:
            raise DomainError(404,"No inspection batch for this circuit")
        return row
